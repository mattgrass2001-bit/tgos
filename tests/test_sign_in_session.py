"""The script that starts every desktop and every sign-in screen (KI-638): a late signal of the console does not end the desktop, and a new sign-in screen waits for the end of the last one."""
import importlib.util
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("sign_in_session", REPO / "image/build/sign-in-session.py")
session = importlib.util.module_from_spec(spec)
spec.loader.exec_module(session)
CLEAR = REPO / "image/files/usr/libexec/tgos/tgos-clear-sign-in"
# as in the base: a login shell runs the script a second time, and the last line becomes the desktop
KDES = """#!/usr/bin/sh
# wayland-session - run as user
case $SHELL in
  */bash)
    [ -z "$BASH" ] && exec $SHELL --login $0 "$@"
    shopt -q login_shell || exec $SHELL --login $0 "$@"
    ;;
esac

exec $@
"""


@pytest.fixture
def root(tmp_path):
    (tmp_path / "etc/plasmalogin").mkdir(parents=True)
    (tmp_path / session.SCRIPT).write_text(KDES)
    (tmp_path / "desktop").write_text("#!/bin/bash\nkill -$1 $$\nsleep 0.1\necho the desktop goes on\n")
    (tmp_path / "desktop").chmod(0o755)
    return tmp_path


def desktop(root, signal, shell):
    return subprocess.run(["sh", root / session.SCRIPT, root / "desktop", str(signal)], env={"PATH": os.environ["PATH"], "SHELL": shell, "HOME": str(root)}, capture_output=True, text=True)


@pytest.mark.parametrize("shell", ["/bin/bash", "/bin/sh"])
@pytest.mark.parametrize("signal", [63, 64])
def test_a_late_signal_of_the_console_no_longer_ends_the_desktop(root, signal, shell):
    assert desktop(root, signal, shell).returncode == -signal, "without the repair the desktop is gone, as in the lab"
    session.edit(root)
    ran = desktop(root, signal, shell)
    assert (ran.returncode, ran.stdout) == (0, "the desktop goes on\n"), ran.stderr


def test_every_other_signal_still_ends_it(root):
    session.edit(root)
    assert desktop(root, 15, "/bin/bash").returncode == -15


def test_twice_is_once_and_a_script_that_kde_has_changed_stops_the_build(root):
    session.edit(root)
    once = (root / session.SCRIPT).read_text()
    session.edit(root)
    assert (root / session.SCRIPT).read_text() == once and once.replace(session.IGNORE, "").replace(session.CLEAR, "\n") .replace("\n\n\n", "\n\n") == KDES
    for other in (KDES.replace("exec $@", 'exec "$@"'), KDES.replace("#!/usr/bin/sh", "#!/bin/bash"), KDES.replace("# wayland", "trap '' 63\n# wayland")):
        (root / session.SCRIPT).write_text(other)
        with pytest.raises(SystemExit, match="is not the script that was read"):
            session.edit(root)


@pytest.mark.parametrize("starts, cleared", [("/usr/bin/startplasma-login-wayland", 1), ("/usr/bin/plasma-dbus-run-session-if-needed /usr/bin/startplasma-wayland", 0)])
def test_only_a_sign_in_screen_clears_the_last_one_away(root, starts, cleared):
    (root / "clear").write_text(f"#!/bin/sh\necho cleared >>{root}/did\n")
    (root / "clear").chmod(0o755)
    session.edit(root)
    text = (root / session.SCRIPT).read_text().replace("/usr/libexec/tgos/tgos-clear-sign-in", str(root / "clear")).replace("\nexec $@", "\necho $@")
    ran = subprocess.run(["sh", "-c", text, "wayland-session", *starts.split()], env={"PATH": os.environ["PATH"], "SHELL": "/usr/sbin/nologin", "HOME": str(root)}, capture_output=True, text=True)
    assert ran.stdout.strip() == starts and (root / "did").exists() == bool(cleared)


@pytest.mark.parametrize("old, hangs, did", [
    (0, False, ["stop"]), (3, False, ["sleep"] * 3 + ["stop"]), (99, False, ["sleep"] * 40 + ["stop"]), (0, True, ["stop", "kill", "stop"]),
])
def test_what_is_left_of_the_old_screen_goes_and_nothing_waits_for_ever(tmp_path, old, hangs, did):
    (tmp_path / "old").write_text("x" * old)
    for name, does in {"pgrep": f"[ -s {tmp_path}/old ]", "sleep": f"echo sleep >>{tmp_path}/did; truncate -s -1 {tmp_path}/old", "timeout": 'shift; exec "$@"',
                       "systemctl": f'echo $2 >>{tmp_path}/did; [ "$2" != stop ] || {str(not hangs).lower()}'}.items():
        (tmp_path / name).write_text(f"#!/bin/sh\n{does}\n")
        (tmp_path / name).chmod(0o755)
    assert subprocess.run(["sh", CLEAR], env={"PATH": f"{tmp_path}:{os.environ['PATH']}"}).returncode == 0
    assert (tmp_path / "did").read_text().split() == did


def test_the_build_makes_the_repair_and_the_program_is_there():
    build = (REPO / "image/build/build.sh").read_text()
    assert "build/sign-in-session.py" in build and "sh -n /etc/plasmalogin/wayland-session" in build
    assert os.access(CLEAR, os.X_OK) and re.search(r"/usr/libexec/tgos/tgos-clear-sign-in", session.CLEAR)
