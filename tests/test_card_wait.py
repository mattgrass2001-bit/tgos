"""An SD card, and a disk named "steamgames", waits until the PC is unlocked (KI-318, D-271): the program that waits, and the build's step that puts it into the base's script."""
import hashlib
import importlib.util
import os
import re
import subprocess
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
WAITS, OPEN = REPO / "image/files/usr/libexec/tgos/tgos-wait-for-unlock", REPO / "image/files/usr/libexec/tgos/tgos-screen-open"
spec = importlib.util.spec_from_file_location("card_wait", REPO / "image/build/card-wait.py")
cw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cw)
RULES = "usr/lib/udev/rules.d/"

# The base's block-device-event.sh (45.20261221), without its comments and what comes after
EVENT = '''#!/usr/bin/bash
set -euo pipefail
. /usr/libexec/hwsupport/common-functions
do_add()
{
    detected_us=$(make_dbus_udisks_call get-property data t "${drive}" Drive TimeMediaDetected)
    if (( detected_us / 1000000 + 30 < current_time )); then
        exit 0
    fi

    /usr/libexec/hwsupport/steamos-automount.sh add "${DEVBASE}"
}
do_remove()
{
    /usr/libexec/hwsupport/steamos-automount.sh remove "${DEVBASE}"
}
'''
WAITING = "/dev/mmcblk0p1 is mounted when somebody has logged in or unlocked the screen\n"


@pytest.fixture
def pc(tmp_path):
    """The program with a loginctl and a pgrep of our own and a folder in the place of /dev. The file `state` says what loginctl answers, `locks` with which exit code pgrep ends."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "dev").mkdir()
    (tmp_path / "dev/mmcblk0p1").touch()
    (tmp_path / "bin/loginctl").write_text(f'''#!/bin/bash
[[ $(head -1 {tmp_path}/state) == hangs ]] && exec sleep 60
[[ -s {tmp_path}/state ]] || exit 1
case "$*" in
  "show-seat seat0 -p ActiveSession --value") head -1 {tmp_path}/state;;
  "show-session 7 -p Class -p State -p LockedHint -p User") [[ $(sed -n 2p {tmp_path}/state) == hangs ]] && exec sleep 60; tail -n +2 {tmp_path}/state;;
  *) echo "asked: $*" >&2; exit 2;;
esac
''')
    (tmp_path / "bin/pgrep").write_text(f'''#!/bin/bash
[[ "$*" == "-u 1000 -x kscreenlocker_g" ]] || exit 2
[[ $(< {tmp_path}/locks) == hangs ]] && exec sleep 60
exit $(< {tmp_path}/locks)
''')
    for name in ("loginctl", "pgrep"):
        (tmp_path / "bin" / name).chmod(0o755)
    for program, changes in ((OPEN, ((r"\btimeout 10 ", "timeout 0.3 ", 3),)),
                             (WAITS, ((r"-b /dev/\$name", f"-e {tmp_path}/dev/$name", 1), (r"^  sleep 2$", "  sleep 0.05", 1), ("/usr/libexec/tgos/tgos-screen-open", f"bash {tmp_path}/tgos-screen-open", 1)))):
        text = program.read_text()
        for old, new, times in changes:
            text, n = re.subn(old, new, text, flags=re.M)
            assert n == times, old
        (tmp_path / program.name).write_text(text)

    def says(state: str, locks="1"):
        for name, what in (("locks", locks), ("state", state)):
            (tmp_path / "new").write_text(what)
            (tmp_path / "new").rename(tmp_path / name)

    def start(state: str, locks="1"):
        says(state, locks)
        return subprocess.Popen(["bash", tmp_path / WAITS.name, "mmcblk0p1"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "PATH": f"{tmp_path}/bin:{os.environ['PATH']}"})
    start.folder, start.says = tmp_path, says
    return start


def session(kind="user", locked="no", state="active"):
    return f"7\nLockedHint={locked}\nUser=1000\nClass={kind}\nState={state}\n"      # loginctl prints them in an order of its own


@pytest.mark.parametrize("kind", ["user", "user-light", "user-early", "user-early-light"])
def test_with_the_screen_open_nothing_waits(pc, kind):
    p = pc(session(kind))
    assert p.wait(10) == 0 and p.stdout.read() == ""


@pytest.mark.parametrize("state, locks", [
    (session(locked="yes"), "1"), (session("greeter"), "1"), (session("user-incomplete"), "1"), (session("lock-screen"), "1"), (session("manager"), "1"), (session("superuser"), "1"),
    (session(state="online"), "1"), (session(state="closing"), "1"), ("\n", "1"), ("", "1"), ("7\n", "1"), ("7\nClass=user\n", "1"), (session() + "X=1\n", "1"), ("7\nA=1\n" + session()[2:], "1"),
    ("hangs\n", "1"), ("7\nhangs\n", "1"), (session(), "0"), (session(), "2"), (session(), "hangs")],
    ids=["locked", "login screen", "half a login", "a lock screen", "no person", "an unknown class", "another session is in front", "the session is ending", "nobody at the screen", "loginctl fails",
         "no answer about the session", "half an answer", "more than was asked", "something in front of the answer", "no answer in time", "no answer about the session in time",
         "logind forgot that the screen is locked", "pgrep fails", "pgrep doesn't end"])
def test_it_waits_until_the_screen_is_open(pc, state, locks):
    p = pc(state, locks)
    time.sleep(1)
    assert p.poll() is None
    pc.says(session())
    assert p.wait(10) == 0
    assert p.stdout.read() == WAITING                                             # once, however long it waits


def test_it_ends_when_the_disk_goes(pc):
    p = pc(session(locked="yes"))
    time.sleep(0.4)
    assert p.poll() is None
    (pc.folder / "dev/mmcblk0p1").unlink()
    assert p.wait(10) == 1 and p.stdout.read() == WAITING + "/dev/mmcblk0p1 is gone\n"


def test_without_a_name_it_says_so():
    assert subprocess.run(["bash", WAITS], capture_output=True).returncode not in (0, None)


@pytest.fixture
def base(tmp_path, monkeypatch):
    put(tmp_path, cw.EVENT, EVENT)
    put(tmp_path, cw.MOUNTS, "# steamos-automount.sh add NAME\n")
    put(tmp_path, "usr/libexec/hwsupport/common-functions", "create_lock_file() { :; }\n")
    for name in cw.AS_READ:
        if name.endswith(".rules"):
            put(tmp_path, name, 'ACTION=="add", RUN+="/usr/bin/systemd-run --no-block --collect /usr/libexec/hwsupport/block-device-event.sh add %k"\n')
    put(tmp_path, RULES + "99-systemd.rules", 'SUBSYSTEM=="module", KERNEL=="fuse", TAG+="systemd", ENV{SYSTEMD_WANTS}+="sys-fs-fuse-connections.mount"\n')
    put(tmp_path, RULES + "60-persistent-storage.rules", '# RUN: mount nothing here\nENV{ID_FS_USAGE}=="filesystem", SYMLINK+="disk/by-uuid/$env{ID_FS_UUID_ENC}"\n')
    monkeypatch.setattr(cw, "AS_READ", {name: hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() for name in cw.AS_READ})
    return tmp_path


def put(root, name, text):
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(text)


def test_the_build_puts_the_wait_between_the_check_and_the_mount(base):
    assert cw.main(base) is None
    lines = (base / cw.EVENT).read_text().splitlines()
    at = lines.index('    /usr/libexec/tgos/tgos-wait-for-unlock "$DEVBASE" || exit 0')
    assert lines[at + 1] == '    /usr/libexec/hwsupport/steamos-automount.sh add "${DEVBASE}"' and lines[:at] + lines[at + 1:] == EVENT.splitlines()
    assert subprocess.run(["bash", "-n", base / cw.EVENT]).returncode == 0
    assert "has changed" in cw.main(base)                                          # not twice


@pytest.mark.parametrize("name", list(cw.AS_READ))
def test_the_build_stops_when_a_file_of_the_base_changed_or_is_gone(base, name):
    text = (base / name).read_text()
    (base / name).write_text(text + "# more\n")
    assert f"/{name} has changed" in cw.main(base)
    (base / name).unlink()
    assert f"/{name} is not there" in cw.main(base)
    assert name == cw.EVENT or (base / cw.EVENT).read_text() == EVENT


@pytest.mark.parametrize("name", ["etc/systemd/system/x@.service", "usr/lib/systemd/system/x@.service", "usr/lib/udev/x.sh", "usr/libexec/x", "usr/bin/x", "usr/share/ublue-os/just/x.just",
                                  "usr/share/applications/x.desktop", "usr/share/dbus-1/system-services/x.service", "usr/share/polkit-1/actions/x.policy", "etc/xdg/autostart/x.desktop"])
@pytest.mark.parametrize("script", [cw.EVENT, cw.MOUNTS])
def test_the_build_stops_when_something_else_starts_one_of_the_scripts(base, name, script):
    put(base, name, f"ExecStart=/{script} add %i\n")
    assert name in cw.main(base) and (base / cw.EVENT).read_text() == EVENT


def test_a_link_to_one_of_the_scripts_counts_and_other_links_do_not(base):
    (base / "usr/bin").mkdir(parents=True)
    (base / "usr/bin/x").symlink_to("../lib/udev/rules.d/99-steamos-automount.rules")
    (base / "usr/bin/gone").symlink_to("nowhere")
    assert cw.main(base) is None
    put(base, cw.EVENT, EVENT)
    (base / "usr/bin/mount-it").symlink_to("../libexec/hwsupport/steamos-automount.sh")
    assert "usr/bin/mount-it" in cw.main(base)


@pytest.mark.parametrize("rule", ['ACTION=="add", RUN+="/usr/bin/systemd-mount --no-block $devnode"', 'KERNEL=="sd*", RUN{program}+="/usr/bin/udisksctl mount -b $devnode"',
                                  'KERNEL=="sd*", ENV{SYSTEMD_WANTS}+="usb-mount@%k.service"', 'KERNEL=="sd*", RUN+="/usr/bin/systemd-run --no-block \\\n  /usr/bin/mount $devnode /mnt"',
                                  'KERNEL=="sd*", RUN+="/usr/bin/busctl call org.freedesktop.UDisks2 $env{X} org.freedesktop.UDisks2.Filesystem Mount a{sv} 0"',
                                  'KERNEL=="sd*", ENV{SYSTEMD_USER_WANTS}+="usb-mount@%k.service"', 'KERNEL=="sd*", PROGRAM="/usr/bin/mount $devnode /mnt"',
                                  'KERNEL=="sd*", IMPORT{program}="/usr/bin/mount $devnode /mnt"', 'KERNEL=="sd*", ENV{SYSTEMD_WANTS}+="sys-fs-fuse-connections.mount"'])
@pytest.mark.parametrize("folder", ["etc/udev/rules.d/", "usr/lib/udev/rules.d/"])
def test_the_build_stops_when_another_rule_mounts(base, folder, rule):
    put(base, folder + "90-x.rules", rule + "\n")
    assert "another udev rule names a mount" in cw.main(base) and (base / cw.EVENT).read_text() == EVENT


def test_the_image_has_both():
    build = (REPO / "image/build/build.sh").read_text()
    assert build.count('python3 "$CTX/image/build/card-wait.py"\n') == 1
    assert build.index('install -m "$mode" "$CTX/image/files/$f"') < build.index("card-wait.py")
    assert "; type loginctl pgrep gdbus >/dev/null\n" in build and "bash -n /usr/libexec/tgos/tgos-screen-open" in build


def test_no_file_of_tgos_names_the_scripts():
    """card-wait.py runs after TGOS's files are in place, and would stop at one."""
    assert not [f for f in (REPO / "image/files").rglob("*") if cw.names_a_script(f)]
