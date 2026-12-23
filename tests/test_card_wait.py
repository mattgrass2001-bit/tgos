"""An SD card, and a disk named "steamgames", waits until the PC is unlocked (KI-318, D-271): the program that waits, and the build's step that puts it into the base's script."""
import importlib.util
import os
import subprocess
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
WAITS = REPO / "image/files/usr/libexec/tgos/tgos-wait-for-unlock"
spec = importlib.util.spec_from_file_location("card_wait", REPO / "image/build/card-wait.py")
cw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cw)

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


@pytest.fixture
def pc(tmp_path):
    """The program with a loginctl of our own and a folder in the place of /dev. The file `state` says what loginctl answers."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "dev").mkdir()
    (tmp_path / "dev/mmcblk0p1").touch()
    (tmp_path / "state").write_text("")
    (tmp_path / "bin/loginctl").write_text(f'''#!/bin/bash
[[ -s {tmp_path}/state ]] || exit 1
case "$*" in
  "show-seat seat0 -p ActiveSession --value") head -1 {tmp_path}/state;;
  "show-session 7 -p Class -p Active -p LockedHint") tail -n +2 {tmp_path}/state;;
  *) echo "asked: $*" >&2; exit 2;;
esac
''')
    (tmp_path / "bin/loginctl").chmod(0o755)
    text = WAITS.read_text()
    assert text.count("-b /dev/$name") == 1 and text.count("sleep 2") == 1
    (tmp_path / "waits").write_text(text.replace("-b /dev/$name", f"-e {tmp_path}/dev/$name").replace("sleep 2", "sleep 0.05"))

    def start(state: str):
        (tmp_path / "state").write_text(state)
        return subprocess.Popen(["bash", tmp_path / "waits", "mmcblk0p1"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "PATH": f"{tmp_path}/bin:{os.environ['PATH']}"})
    start.folder = tmp_path
    return start


def session(kind="user", locked="no", active="yes"):
    return f"7\nLockedHint={locked}\nClass={kind}\nActive={active}\n"          # loginctl prints them in an order of its own


@pytest.mark.parametrize("kind", ["user", "user-light", "user-early"])
def test_with_the_screen_open_nothing_waits(pc, kind):
    p = pc(session(kind))
    assert p.wait(10) == 0 and p.stdout.read() == ""


@pytest.mark.parametrize("state", [session(locked="yes"), session("greeter"), session("user-incomplete"), session("lock-screen"), session("manager"), session(active="no"), "\n", "", "7\n", "7\nClass=user\n"],
                         ids=["locked", "login screen", "half a login", "a lock screen", "no person", "another session is in front", "nobody at the screen", "loginctl fails", "no answer about the session", "half an answer"])
def test_it_waits_until_the_screen_is_open(pc, state):
    p = pc(state)
    time.sleep(0.7)
    assert p.poll() is None
    (pc.folder / "new").write_text(session())
    (pc.folder / "new").rename(pc.folder / "state")
    assert p.wait(10) == 0
    assert p.stdout.read() == "/dev/mmcblk0p1 is mounted when somebody has logged in or unlocked the screen\n"       # once, however long it waits


def test_it_ends_when_the_disk_goes(pc):
    p = pc(session(locked="yes"))
    time.sleep(0.4)
    assert p.poll() is None
    (pc.folder / "dev/mmcblk0p1").unlink()
    assert p.wait(10) == 1 and "/dev/mmcblk0p1 is gone" in p.stdout.read()


def test_without_a_name_it_says_so():
    assert subprocess.run(["bash", WAITS], capture_output=True).returncode not in (0, None)


@pytest.fixture
def base(tmp_path):
    (tmp_path / cw.EVENT).parent.mkdir(parents=True)
    (tmp_path / cw.EVENT).write_text(EVENT)
    (tmp_path / "usr/libexec/hwsupport/steamos-automount.sh").write_text("# steamos-automount.sh add NAME\n")
    (tmp_path / "usr/lib/udev/rules.d").mkdir(parents=True)
    (tmp_path / "usr/lib/udev/rules.d/99-steamos-automount.rules").write_text('ACTION=="add", RUN+="/usr/bin/systemd-run --no-block --collect /usr/libexec/hwsupport/block-device-event.sh add %k"\n')
    return tmp_path


def test_the_build_puts_the_wait_between_the_check_and_the_mount(base):
    assert cw.main(base) is None
    lines = (base / cw.EVENT).read_text().splitlines()
    at = lines.index('    /usr/libexec/tgos/tgos-wait-for-unlock "$DEVBASE" || exit 0')
    assert lines[at + 1] == '    /usr/libexec/hwsupport/steamos-automount.sh add "${DEVBASE}"' and lines[:at] + lines[at + 1:] == EVENT.splitlines()
    assert subprocess.run(["bash", "-n", base / cw.EVENT]).returncode == 0
    assert "has changed" in cw.main(base)                                          # not twice


@pytest.mark.parametrize("old, new", [
    ('steamos-automount.sh add "${DEVBASE}"', 'steamos-automount.sh add "$1"'),
    ('    /usr/libexec/hwsupport/steamos-automount.sh add "${DEVBASE}"', '    /usr/libexec/hwsupport/steamos-automount.sh add "${DEVBASE}"\n' * 2),
    ("do_remove()\n{", 'do_remove()\n{\n    steamos-automount.sh add "$x"'),
    ("TimeMediaDetected", "Something"),
], ids=["another call", "two calls", "a second way", "no check of the time before it"])
def test_the_build_stops_when_the_bases_script_changed(base, old, new):
    (base / cw.EVENT).write_text(EVENT.replace(old, new))
    assert "has changed" in cw.main(base)


def test_the_build_stops_when_the_script_is_gone_or_something_else_mounts(base):
    (base / "usr/lib/systemd/system").mkdir(parents=True)
    (base / "usr/lib/systemd/system/steamos-automount@.service").write_text("[Service]\nExecStart=/usr/libexec/hwsupport/steamos-automount.sh add %i\n")
    assert "usr/lib/systemd/system/steamos-automount@.service" in cw.main(base)
    (base / cw.EVENT).unlink()
    assert "is not there" in cw.main(base)


def test_the_image_has_both():
    build = (REPO / "image/build/build.sh").read_text()
    assert build.count('python3 "$CTX/image/build/card-wait.py"\n') == 1
    assert build.index('install -m "$mode" "$CTX/image/files/$f"') < build.index("card-wait.py")
