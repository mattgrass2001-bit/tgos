"""Sunshine's virtual display is not on the network (KI-347, D-301): the build's step, and the base's two scripts after it."""
import hashlib
import importlib.util
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("virtual_monitor", REPO / "image/build/virtual-monitor.py")
vm = importlib.util.module_from_spec(spec)
spec.loader.exec_module(vm)

# The base's two scripts (45.20261221), without what they do to the other displays and to Sunshine's settings
START = '''#!/usr/bin/env bash
RES="${SUNSHINE_CLIENT_WIDTH:-1920}x${SUNSHINE_CLIENT_HEIGHT:-1080}"
NAME="sunshine-vmon"
echo "Creating virtual display with resolution: $RES"
krfb-virtualmonitor --resolution "$RES" --name "$NAME" --password "one-for-all" --port 5905 &
echo $! > /tmp/sunshine-vmon.pid

# Wait for KDE to register the new display
sleep 3
'''
STOP = '''#!/usr/bin/env bash
# Kill virtual display
if [ -f /tmp/sunshine-vmon.pid ]; then
  kill "$(cat /tmp/sunshine-vmon.pid)" 2>/dev/null || true
  rm -f /tmp/sunshine-vmon.pid
fi
'''


def put(root, name, text):
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(text)


@pytest.fixture
def base(tmp_path, monkeypatch):
    root = tmp_path / "root"
    put(root, vm.START, START)
    put(root, vm.STOP, STOP)
    put(root, "usr/share/applications/org.kde.krfb.virtualmonitor.desktop", "Exec=/usr/bin/krfb-virtualmonitor\n")
    put(root, "usr/bin/krfb-virtualmonitor", "krfb-virtualmonitor itself\n")
    monkeypatch.setattr(vm, "AS_READ", {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in vm.AS_READ})
    return root


@pytest.fixture
def pc(base, tmp_path):
    """Runs one of the changed scripts with stand-ins: a krfb-virtualmonitor that writes down what it is told and which network it is on, and an unshare that can be missing its right."""
    assert vm.main(base) is None
    (tmp_path / "bin").mkdir()
    (tmp_path / "run").mkdir()
    put(tmp_path, "bin/krfb-virtualmonitor", f'#!/bin/bash\n(echo "$@"; readlink /proc/self/ns/net) >{tmp_path}/told.new; mv {tmp_path}/told.new {tmp_path}/told; exec sleep 60\n')
    put(tmp_path, "bin/sleep", '#!/bin/bash\n[[ $1 == 3 ]] && exec /bin/sleep 0.3; exec /bin/sleep "$@"\n')

    def run(name, unshare=None):
        if unshare is not None:
            put(tmp_path, "bin/unshare", f"#!/bin/bash\n{unshare}\n")
        for f in (tmp_path / "bin").iterdir():
            f.chmod(0o755)
        subprocess.run(["bash", base / name], check=True, timeout=30, stdout=(out := (tmp_path / "said").open("w+")), env={"PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "XDG_RUNTIME_DIR": str(tmp_path / "run"), "SUNSHINE_CLIENT_WIDTH": "1280", "SUNSHINE_CLIENT_HEIGHT": "720"})
        told = (tmp_path / "told").read_text().splitlines()
        run.said = Path(out.name).read_text()
        return told[0], told[1]
    run.number = tmp_path / "run/sunshine-vmon.pid"
    yield run
    if run.number.exists():
        subprocess.run(["kill", run.number.read_text().strip()], stderr=subprocess.DEVNULL)


PASSWORD = re.compile(r"--resolution 1280x720 --name sunshine-vmon --password (\S{8}) --port 5905")


@pytest.mark.parametrize("name", list(vm.AS_READ))
def test_the_scripts_can_be_read(base, name):
    assert vm.main(base) is None and subprocess.run(["bash", "-n", base / name]).returncode == 0
    text = (base / name).read_text()
    assert "one-for-all" not in text and "/tmp/" not in text


def test_the_display_gets_a_network_that_leads_nowhere(pc):
    if subprocess.run(["unshare", "--map-current-user", "--net", "true"], stderr=subprocess.DEVNULL).returncode:
        told, network = pc(vm.START, 'touch "$XDG_RUNTIME_DIR/asked"; [[ "$1 $2 $3" == "--map-current-user --net --" ]] || exit 2; shift 3; [[ $1 == true ]] && exit; echo "net:[lab]" >"$XDG_RUNTIME_DIR/net"; exec "$@"')
        assert (pc.number.parent / "net").exists()                                  # a machine that does not allow it: at least the script asks for it
    else:
        told, network = pc(vm.START)
        assert network.startswith("net:[") and network != os.readlink("/proc/self/ns/net")
    assert PASSWORD.fullmatch(told) and "only a new password" not in pc.said


def test_without_the_right_to_that_it_starts_all_the_same(pc):
    told, network = pc(vm.START, "exit 1")
    assert PASSWORD.fullmatch(told) and network == os.readlink("/proc/self/ns/net") and "only a new password protects it" in pc.said


def test_each_start_has_another_password(pc):
    seen = set()
    for _ in range(3):
        seen.add(PASSWORD.fullmatch(pc(vm.START, "exit 1")[0])[1])
        subprocess.run(["kill", pc.number.read_text().strip()], check=True)
    assert len(seen) == 3


def test_the_end_of_the_stream_ends_the_display(pc):
    pc(vm.START, 'shift 3; exec "$@"')
    number = int(pc.number.read_text())
    assert b"sleep" in Path(f"/proc/{number}/cmdline").read_bytes()                  # it is the program's own number, not that of a shell around it
    pc(vm.STOP)
    assert not pc.number.exists()
    for _ in range(50):
        if not Path(f"/proc/{number}").exists() or Path(f"/proc/{number}/stat").read_text().split()[2] == "Z":
            break
        subprocess.run(["/bin/sleep", "0.1"])
    else:
        pytest.fail("the display is still there")


@pytest.mark.parametrize("name", list(vm.AS_READ))
def test_the_build_stops_when_a_file_of_the_base_changed_or_is_gone(base, name):
    text = (base / name).read_text()
    (base / name).write_text(text + "# more\n")
    assert f"/{name} has changed" in vm.main(base)
    (base / name).unlink()
    assert f"/{name} is not there" in vm.main(base)


@pytest.mark.parametrize("name, text", [(vm.START, START.replace("5905", "5906")), (vm.START, START.replace("/tmp/", "/run/")), (vm.STOP, STOP.replace("rm -f /tmp/sunshine-vmon.pid", "true")), (vm.STOP, STOP.replace('"$(cat', "$(cat").replace(')"', ")"))])
def test_the_build_stops_when_the_lines_are_others(base, name, text, monkeypatch):
    (base / name).write_text(text)
    monkeypatch.setattr(vm, "AS_READ", {n: hashlib.sha256((base / n).read_bytes()).hexdigest() for n in vm.AS_READ})
    assert "does not have the lines" in vm.main(base) and (base / name).read_text() == text


@pytest.mark.parametrize("name", ["etc/xdg/autostart/x.desktop", "usr/bin/x", "usr/lib/systemd/user/x.service", "usr/libexec/x", "usr/share/applications/x.desktop", "usr/share/dbus-1/services/x.service", "usr/share/ublue-os/just/x.just"])
def test_the_build_stops_when_something_else_starts_the_program(base, name):
    put(base, name, "Exec=krfb-virtualmonitor --password x\n")
    assert name in vm.main(base) and "one-for-all" in (base / vm.START).read_text()


def test_the_image_has_it():
    build = (REPO / "image/build/build.sh").read_text()
    assert build.count('python3 "$CTX/image/build/virtual-monitor.py"\n') == 1
    assert "bash -n /usr/libexec/sunshine-start-vmon; bash -n /usr/libexec/sunshine-stop-vmon; type unshare krfb-virtualmonitor >/dev/null" in build
