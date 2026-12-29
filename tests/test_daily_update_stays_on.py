"""KI-491: the build stops when the base's daily update timer is not switched on. Updates come only through uupd.timer, which one link in the base's /etc switches
on. A base without the link would end the updates of every PC on which nobody changed it, without a notice. build.sh's own lines run here, in an image tree under
tmp_path, with the real systemctl where it is installed and else with the stand-in of test_boot_success_timer."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_boot_success_timer import stand_in

REPO = Path(__file__).resolve().parents[1]
BUILD = REPO / "image/build/build.sh"
SOURCES = REPO / "evidence/fixes/updates-status/sources"                       # the two units as Universal Blue ships them
OWN = [p.name for p in (REPO / "image/files/usr/lib/systemd/system/uupd.service.d").iterdir()]
TIMER, SERVICE = (SOURCES / "uupd.timer").read_text(), (SOURCES / "uupd.service").read_text()


def build_check():
    m = re.search(r"\n(# Updates come by themselves only because the base switches uupd\.timer on:.*?uupd's part for the system is switched off[^\n]*\n)", BUILD.read_text(), re.S)
    assert m and m.group(1).count("(KI-491)\" >&2; exit 1; }") == 5
    return m.group(1)


def tree(root):
    units, etc = root / "usr/lib/systemd/system", root / "etc/systemd/system"
    (units / "uupd.service.d").mkdir(parents=True)
    for name in OWN:
        (units / "uupd.service.d" / name).write_text("[Service]\n")
    (etc / "timers.target.wants").mkdir(parents=True)
    (units / "uupd.timer").write_text(TIMER)
    (units / "uupd.service").write_text(SERVICE)
    (etc / "timers.target.wants/uupd.timer").symlink_to("/usr/lib/systemd/system/uupd.timer")
    return units, etc


def change(root, case):
    units, etc = root / "usr/lib/systemd/system", root / "etc/systemd/system"
    link = etc / "timers.target.wants/uupd.timer"
    if case == "no-link":
        link.unlink()
    elif case == "masked":
        link.unlink()
        (etc / "uupd.timer").symlink_to("/dev/null")
    elif case == "renamed":
        link.unlink()
        (units / "uupd.timer").rename(units / "ublue-update.timer")
        (etc / "timers.target.wants/ublue-update.timer").symlink_to("/usr/lib/systemd/system/ublue-update.timer")
    elif case == "another-service":
        (units / "uupd.timer").write_text(TIMER.replace("[Timer]\n", "[Timer]\nUnit=ublue-update.service\n"))
    elif case == "names-its-service":
        (units / "uupd.timer").write_text(TIMER.replace("[Timer]\n", "[Timer]\nUnit=uupd.service\n"))
    elif case == "timer-drop-in":
        (units / "uupd.timer.d").mkdir()
        (units / "uupd.timer.d/10-base.conf").write_text("[Timer]\nOnCalendar=\n")
    elif case == "service-drop-in":
        (units / "uupd.service.d/10-base.conf").write_text("[Service]\nExecStart=\nExecStart=/usr/libexec/other-updater\n")
    elif case == "service-drop-in-in-etc":
        (etc / "uupd.service.d").mkdir()
        (etc / "uupd.service.d/10-base.conf").write_text("[Unit]\nConditionPathExists=/nowhere\n")
    elif case == "masked-service":
        (etc / "uupd.service").symlink_to("/dev/null")
    elif case == "timer-in-etc":
        (etc / "uupd.timer").write_text(TIMER.replace("04:00:00", "05:00:00"))
    elif case == "without-the-system":
        (units / "uupd.service").write_text(SERVICE.replace("/usr/bin/uupd ", "/usr/bin/uupd --disable-module-system "))
    elif case == "no-time":
        (units / "uupd.timer").write_text(TIMER.replace("OnCalendar=*-*-* 04:00:00\n", ""))
    elif case == "weekly":
        (units / "uupd.timer").write_text(TIMER.replace("*-*-* 04:00:00", "weekly"))
    elif case == "twice-a-day":
        (units / "uupd.timer").write_text(TIMER.replace("[Timer]\n", "[Timer]\nOnCalendar=*-*-* 16:00:00\n"))
    elif case == "not-made-up-for":
        (units / "uupd.timer").write_text(TIMER.replace("Persistent=true\n", ""))
    elif case == "at-each-start-too":
        (units / "uupd.timer").write_text(TIMER.replace("[Timer]\n", "[Timer]\nOnBootSec=20min\n"))
    elif case == "another-updater":
        (units / "uupd.service").write_text(SERVICE.replace("/usr/bin/uupd ", "/usr/bin/ublue-update "))
    elif case == "no-service":
        (units / "uupd.service").unlink()


OFF, ODD, RUNS = "uupd.timer is not enabled", "does not run once a day at 4 a.m., does not make up for that when the PC was off then, or starts something other", "uupd.service does not run /usr/bin/uupd"
ELSE, PART = "changes the daily update's units in another place", "uupd's part for the system is switched off"


@pytest.mark.parametrize("case, says", [
    ("as-built", None), ("names-its-service", None), ("no-link", OFF), ("masked", OFF), ("renamed", OFF), ("another-service", ODD),
    ("no-time", ODD), ("weekly", ODD), ("twice-a-day", ODD), ("at-each-start-too", ODD), ("not-made-up-for", ODD), ("another-updater", RUNS), ("no-service", RUNS), ("timer-drop-in", ELSE), ("service-drop-in", ELSE), ("service-drop-in-in-etc", ELSE), ("masked-service", ELSE),
    ("timer-in-etc", ELSE), ("without-the-system", PART), ("config-without-the-system", PART), ("config-of-another-form", PART)])
def test_the_build_stops_when_no_update_would_come(tmp_path, case, says):
    root = tmp_path / "root"
    tree(root)
    change(root, case)
    systemctl = shutil.which("systemctl") or stand_in(tmp_path)
    # Only the places of units move: /usr/bin/uupd is a word in the service, and in the pattern for it.
    moved = build_check().replace("/usr/lib/systemd/", f"{root}/usr/lib/systemd/").replace("/etc/systemd/", f"{root}/etc/systemd/")
    said = {"config-without-the-system": '{"modules": {"system": {"disable": true}}}', "config-of-another-form": '{"system": {"disable": false}}'}.get(case, '{"modules": {"system": {"disable": false}}}')
    script = f"set -euo pipefail\nuupd() {{ [[ $1 == config-dump ]] && echo '{said}'; }}\n" + moved.replace("systemctl --root=/ ", f"{systemctl} --root={root} ") + "echo went-on\n"
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert (r.returncode == 0 and r.stdout == "went-on\n") == (says is None), r.stdout + r.stderr
    if says:
        assert r.returncode == 1 and says in r.stderr and "(KI-491)" in r.stderr, r.stderr


def test_the_check_stands_where_the_image_is_complete():
    text = BUILD.read_text()
    assert text.index("# --- 3. system files") < text.index(build_check()) < text.index("# --- 7c. TGOS's own initramfs")
