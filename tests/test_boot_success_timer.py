"""KI-117, D-113 (E-227): Fedora's grub-boot-success.timer must not end greenboot's count of starts.

Fedora's grub2-tools ships a user timer that runs `grub2-set-bootflag boot_success` two minutes into any ordinary user's login. In TGOS's
boot menu the one reader of boot_success is greenboot's count (08_greenboot.cfg), which skips a start after one that says 1. TGOS's
drop-in keeps Fedora's service from running where greenboot's program is, so that only greenboot's check ends a count.
"""
import os
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from test_unfinalized_trigger import grub

REPO = Path(__file__).resolve().parents[1]
DROPIN = REPO / "image/files/usr/lib/systemd/user/grub-boot-success.service.d/20-tgos-greenboot.conf"
GREENBOOT = "/usr/libexec/greenboot/greenboot"
SOURCES = REPO / "evidence/fixes/boot-counting/sources"
FEDORA_UNITS = REPO / "evidence/fixes/count-starts/vm-e204/grub-boot-success-units.txt"
BUILD = REPO / "image/build/build.sh"


def fedora_units():
    """The two units as E-204 read them from the image (cat of the files, after a line `### <path>` each)."""
    units, name = {}, None
    for line in FEDORA_UNITS.read_text().splitlines():
        if line.startswith("### "):
            name = line[4:]
            units[name] = ""
        elif name and not line.startswith("grub2-tools-"):
            units[name] += line + "\n"
    return units


def settings(text):
    return [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]


def test_fedoras_units_are_as_the_decision_reads_them():
    units = fedora_units()
    timer = settings(units["/usr/lib/systemd/user/grub-boot-success.timer"])
    service = settings(units["/usr/lib/systemd/user/grub-boot-success.service"])
    assert "ConditionUser=!@system" in timer and "OnActiveSec=2min" in timer and "WantedBy=timers.target" in timer
    assert not any(s.startswith("Unit=") for s in timer)                     # the timer starts the service of its own name
    assert "ExecStart=/usr/sbin/grub2-set-bootflag boot_success" in service and not any(s.startswith("Condition") for s in service)


def test_the_drop_in_keeps_the_service_from_running_where_greenboot_is():
    assert settings(DROPIN.read_text()) == ["[Unit]", f"ConditionPathExists=!{GREENBOOT}"]
    assert sorted(p.name for p in DROPIN.parent.iterdir()) == [DROPIN.name]


@pytest.mark.parametrize("tag", ["v0.16.4", "v0.16.6", "v0.16.7"])
def test_the_path_is_greenboots_own_program(tag):
    """Every greenboot the build accepts (0.16.4 to 0.16.7; 0.16.5 was not saved) runs its check and its trigger from that path."""
    assert f"ExecStart={GREENBOOT} health-check" in (SOURCES / f"{tag}-greenboot-healthcheck.service").read_text().splitlines()
    assert f"ExecStop={GREENBOOT} set-rollback-trigger" in (SOURCES / f"{tag}-greenboot-set-rollback-trigger.service").read_text().splitlines()
    assert ' 0.16.4 0.16.5 0.16.6 0.16.7 ' in BUILD.read_text()


def test_in_tgoss_boot_menu_only_greenboots_lines_name_the_flags():
    """Writers (VIRTUAL): every GRUB command that the lab's event logs of TGOS measured (0.1.0 to 0.1.10) and that names one of the flags
    Fedora's scripts use is one of the lines of greenboot's fragment. Its two lines that count are measured since 0.1.9, which arms the
    count for each next start (D-135, D-176); no log of an older version has them. Its last line has two forms, by the greenboot
    that the PC was installed with: up to 0.16.5 the fragment had no line end, and bootupd's next line is glued to it (E-177). The PC of 0.1.10's release run was installed with
    0.1.9, which has 0.16.6, and is the first with the whole line. (The Fedora Cloud VMs of M6, before TGOS, have Fedora's own menu-hiding lines:
    the control.) Readers (THEORETICAL): GRUB measures a condition with its variables already expanded (`[ -n  -a 1 = 0 ]`), so the logs
    cannot name a reader. The reader is read in the sources: greenboot's fragment reads boot_success, and bootupd's static start of
    grub.cfg does not name it. The fragments bootupd adds after it, user.cfg and custom.cfg are not read here."""
    flags = re.compile(r"boot_success|boot_indeterminate|menu_hide_ok|menu_auto_hide|menu_show_once|boot_counter")
    counting = {"decrement boot_counter", "save_env boot_counter"}
    glued, whole = "save_env boot_success### END 08_greenboot.cfg", "save_env boot_success"
    seen, other, logs, counted, whole_in = set(), set(), 0, set(), set()
    for p in sorted((REPO / "evidence").rglob("*")):
        if p.suffix not in (".json", ".yaml") or not p.is_file():
            continue
        text = p.read_text(errors="replace")
        if "grub_cmd: " not in text:
            continue
        cmds = {c.replace("\\0", "") for c in re.findall(r'grub_cmd: ([^"\n]*)', text)}
        if "ostree=" in text:
            logs += 1
            seen |= {c for c in cmds if flags.search(c)}
            assert not {glued, whole} <= cmds, p
            if whole in cmds:
                whole_in.add(p.relative_to(REPO / "evidence").as_posix())
            if cmds & counting:
                counted.add(p.relative_to(REPO / "evidence").as_posix())
        else:
            other |= {c for c in cmds if flags.search(c)}
    assert logs >= 80
    assert seen == {"set boot_success=0", glued, whole} | counting
    assert whole_in and not [p for p in whole_in if re.search(r"0\.1\.[0-8](?!\d)", p)], sorted(whole_in)
    assert counted and not [p for p in counted if re.search(r"0\.1\.[0-8](?!\d)", p)], sorted(counted)
    assert "set menu_hide_ok=0" in other
    for tag in ("v0.16.4", "v0.16.6", "v0.16.7"):                            # greenboot's fragment, which reads it (and writes it)
        fragment = (SOURCES / f"{tag}-08_greenboot.cfg").read_text()
        assert 'if [ -n "${boot_counter}" -a "${boot_success}" = "0" ]; then' in fragment
        assert counting <= {line.strip() for line in fragment.splitlines()}
    assert "boot_success" not in (SOURCES / "bootupd-main-grub-static-pre.cfg").read_text()


@pytest.mark.parametrize("saves_success", [True, False], ids=["grub-saves", "glued-line"])
@pytest.mark.parametrize("logins", ["none", "first", "every"])
def test_a_login_before_the_check_stops_the_count(saves_success, logins):
    """THEORETICAL, the model of 08_greenboot.cfg that E-224's tests use. `arm` leaves a count of 4 and boot_success=0; the new version
    hangs in every start before greenboot's check has passed. Where Fedora's service writes 1 in a start ("first": one login of two
    minutes; "every": in each start), GRUB skips the next start's count. On PCs with the glued line (E-177, fact 2) GRUB never writes 0,
    so one login ends the count for good. With TGOS's drop-in nothing writes 1 before the check: the case "none"."""
    env = {"boot_counter": "4", "boot_success": "0"}
    entries = []
    for start in range(10):
        entries.append(grub(env, saves_success))
        if entries[-1] == 0 and (logins == "every" or (logins == "first" and start == 0)):
            env["boot_success"] = "1"                                         # grub2-set-bootflag boot_success
    back = entries.index(1) + 1 if 1 in entries else None
    assert back == {"none": 5, "first": 6 if saves_success else None, "every": None}[logins]


def analyze(units, *args):
    env = os.environ | {"SYSTEMD_UNIT_PATH": f"{units}:", "XDG_RUNTIME_DIR": str(units.parent / "run")}
    (units.parent / "run").mkdir(exist_ok=True)
    return subprocess.run(["systemd-analyze", "--user", *args], capture_output=True, text=True, env=env)


@pytest.mark.skipif(not shutil.which("systemd-analyze"), reason="systemd-analyze is not installed")
@pytest.mark.parametrize("greenboot", [True, False])
def test_systemd_reads_the_drop_in_with_fedoras_unit(tmp_path, greenboot):
    """systemd itself loads Fedora's unit (E-204's copy) with TGOS's drop-in and evaluates its conditions: with greenboot's program the
    service is skipped, without it the service runs. The program's path is moved into tmp_path; the drop-in is otherwise the file itself."""
    units = tmp_path / "user"
    (units / "grub-boot-success.service.d").mkdir(parents=True)
    (units / "grub-boot-success.service").write_text(fedora_units()["/usr/lib/systemd/user/grub-boot-success.service"])
    program = tmp_path / "usr/libexec/greenboot/greenboot"
    text = DROPIN.read_text()
    assert text.count(GREENBOOT) == 1
    (units / "grub-boot-success.service.d" / DROPIN.name).write_text(text.replace(GREENBOOT, str(program)))
    if greenboot:
        program.parent.mkdir(parents=True)
        program.write_text("#!/bin/sh\n")
        program.chmod(0o755)
    r = analyze(units, "condition", "--unit=grub-boot-success.service")
    assert r.returncode == (1 if greenboot else 0), r.stdout + r.stderr
    assert f"ConditionPathExists=!{program} {'failed' if greenboot else 'succeeded'}" in r.stdout + r.stderr
    # The control: without the drop-in Fedora's service has no condition, and runs whether greenboot is there or not.
    (units / "grub-boot-success.service.d" / DROPIN.name).unlink()
    r = analyze(units, "condition", "--unit=grub-boot-success.service")
    assert r.returncode == 0 and "ConditionPathExists" not in r.stdout + r.stderr, r.stdout + r.stderr


def build_check():
    """The lines of build.sh that check the drop-in (from its comment to the drop-in check)."""
    text = BUILD.read_text()
    m = re.search(r"\n(# Only greenboot's check may end its count of starts \(KI-117, D-113\)\..*?"
                  r'read it for 20-tgos-greenboot\.conf \(D-113\)" >&2; exit 1; \}\n)', text, re.S)
    assert m and m.group(1).count("\n") == 12
    return m.group(1)


def fake_root(root):
    """An image as the build sees it at its checks: greenboot's program and its check, enabled; Fedora's two user units, the timer enabled
    for every user, and Fedora's system unit grub-boot-indeterminate.service (it runs grub2-editenv); the drop-in installed by step 3."""
    prog = root / GREENBOOT.lstrip("/")
    prog.parent.mkdir(parents=True)
    prog.write_text("#!/bin/sh\n")
    prog.chmod(0o755)
    user = root / "usr/lib/systemd/user"
    (user / "grub-boot-success.service.d").mkdir(parents=True)
    for path, text in fedora_units().items():
        (root / path.lstrip("/")).write_text(text)
    shutil.copy(DROPIN, user / "grub-boot-success.service.d" / DROPIN.name)
    (root / "usr/lib/systemd/system").mkdir(parents=True)
    (root / "usr/lib/systemd/system/greenboot-healthcheck.service").write_text((SOURCES / "v0.16.7-greenboot-healthcheck.service").read_text())
    (root / "etc/systemd/system/multi-user.target.wants").mkdir(parents=True)                # as in the image (evidence/M4/0.1.8, 6b-image.txt)
    (root / "etc/systemd/system/multi-user.target.wants/greenboot-healthcheck.service").symlink_to("/usr/lib/systemd/system/greenboot-healthcheck.service")
    (root / "usr/lib/systemd/system/grub-boot-indeterminate.service").write_text(
        (REPO / "evidence/fixes/boot-success-timer/sources/fedora-45-grub-boot-indeterminate.service").read_text())
    wants = root / "etc/systemd/user/timers.target.wants"
    wants.mkdir(parents=True)
    (wants / "grub-boot-success.timer").symlink_to("/usr/lib/systemd/user/grub-boot-success.timer")


def change(root, case):
    user, system = root / "usr/lib/systemd/user", root / "usr/lib/systemd/system"
    if case == "no-greenboot":
        (root / GREENBOOT.lstrip("/")).unlink()
    elif case == "greenboot-not-executable":
        (root / GREENBOOT.lstrip("/")).chmod(0o644)
    elif case == "fedora-drops-the-units":
        for name in ("grub-boot-success.service", "grub-boot-success.timer"):
            (user / name).unlink()
    elif case == "renamed-unit":
        (user / "grub-boot-success.service").rename(user / "grub-boot-ok.service")
    elif case == "second-user-unit":
        (user / "boot-ok.service").write_text("[Service]\nExecStart=-/usr/sbin/grub2-set-bootflag boot_success\n")
    elif case == "system-unit":
        (system / "boot-ok.service").write_text("[Service]\nExecStartPost=/usr/sbin/grub2-set-bootflag boot_success\n")
    elif case == "etc-user-unit":
        (root / "etc/systemd/user/boot-ok.service").write_text("[Service]\nExecStart=/usr/bin/env grub2-set-bootflag boot_success\n")
    elif case == "indented":
        (user / "boot-ok.service").write_text("[Service]\n  ExecStart=/usr/sbin/grub2-set-bootflag boot_success\n")
    elif case == "continued-line":
        (user / "boot-ok.service").write_text("[Service]\nExecStart=/usr/bin/env \\\n  /usr/sbin/grub2-set-bootflag boot_success\n")
    elif case == "first-word":
        (user / "boot-ok.service").write_text("[Service]\nExecStart=/usr/bin/env \\\ngrub2-set-bootflag boot_success\n")
    elif case == "usr-local":
        (root / "usr/local/lib/systemd/user").mkdir(parents=True)
        (root / "usr/local/lib/systemd/user/boot-ok.service").write_text("[Service]\nExecStart=/usr/sbin/grub2-set-bootflag boot_success\n")
    elif case == "check-disabled":
        (root / "etc/systemd/system/multi-user.target.wants/greenboot-healthcheck.service").unlink()
    elif case == "check-masked":
        (root / "etc/systemd/system/greenboot-healthcheck.service").symlink_to("/dev/null")
    elif case == "comment-only":
        (system / "notes.service").write_text("[Service]\n# grub2-set-bootflag is Fedora's\n  ; grub2-set-bootflag\nExecStart=/usr/bin/true\n")
    elif case == "another-drop-in":
        (user / "grub-boot-success.service.d/30-base.conf").write_text("[Unit]\nConditionPathExists=\n")
    elif case == "etc-drop-in":
        (root / "etc/systemd/user/grub-boot-success.service.d").mkdir()
    elif case == "no-drop-in":
        (user / "grub-boot-success.service.d" / DROPIN.name).unlink()


@pytest.mark.parametrize("case, says", [
    ("as-built", None), ("fedora-drops-the-units", None), ("comment-only", None),
    ("no-greenboot", "greenboot's program is not"), ("greenboot-not-executable", "greenboot's program is not"),
    ("renamed-unit", "files that run grub2-set-bootflag"), ("second-user-unit", "files that run grub2-set-bootflag"),
    ("system-unit", "files that run grub2-set-bootflag"), ("etc-user-unit", "files that run grub2-set-bootflag"),
    ("indented", "files that run grub2-set-bootflag"), ("continued-line", "files that run grub2-set-bootflag"),
    ("first-word", "files that run grub2-set-bootflag"), ("usr-local", "files that run grub2-set-bootflag"),
    ("check-disabled", "greenboot's health check is not enabled"), ("check-masked", "greenboot's health check is not enabled"),
    ("another-drop-in", "another drop-in changes grub-boot-success.service"), ("etc-drop-in", "another drop-in changes"),
    ("no-drop-in", "another drop-in changes"),
])
def test_the_build_stops_where_the_drop_in_would_not_work(tmp_path, case, says):
    """build.sh's own lines, run by bash in an image tree under tmp_path (every /usr/ and /etc/ path moved there). The real systemctl
    answers `is-enabled` where it is installed; elsewhere (CI's container has none) a stand-in that reads the same links, which the next
    test compares with the real one."""
    root = tmp_path / "root"
    fake_root(root)
    change(root, case)
    check = build_check()
    assert check.count("systemctl --root=/ ") == 1
    systemctl = shutil.which("systemctl") or stand_in(tmp_path)
    moved = check.replace("/usr/", f"{root}/usr/").replace("/etc/", f"{root}/etc/")      # first: systemctl's own path stays as it is
    script = "set -euo pipefail\n" + moved.replace("systemctl --root=/ ", f"{systemctl} --root={root} ")
    r = subprocess.run(["bash", "-c", script], capture_output=True, text=True)
    assert (r.returncode == 0) == (says is None), r.stdout + r.stderr
    if says:
        assert says in r.stderr and "(D-113)" in r.stderr, r.stderr


def stand_in(tmp_path):
    """`systemctl --root=ROOT is-enabled UNIT` for the cases above, read from the links as systemctl does offline."""
    prog = tmp_path / "bin/systemctl"
    prog.parent.mkdir(parents=True, exist_ok=True)
    prog.write_text('#!/bin/sh\nroot=${1#--root=}; unit=$3\n'
                    '[ "$(readlink "$root/etc/systemd/system/$unit")" = /dev/null ] && { echo masked; exit 1; }\n'
                    'for d in "$root"/etc/systemd/system/*.wants "$root"/usr/lib/systemd/system/*.wants; do\n'
                    '  [ -L "$d/$unit" ] && { echo enabled; exit 0; }\ndone\necho disabled; exit 1\n')
    prog.chmod(0o755)
    return str(prog)


@pytest.mark.skipif(not shutil.which("systemctl"), reason="systemctl is not installed")
@pytest.mark.parametrize("case", ["as-built", "check-disabled", "check-masked"])
def test_the_stand_in_answers_as_systemctl_does(tmp_path, case):
    root = tmp_path / "root"
    fake_root(root)
    change(root, case)
    real, fake = (subprocess.run([prog, f"--root={root}", "is-enabled", "greenboot-healthcheck.service"], capture_output=True, text=True)
                  for prog in (shutil.which("systemctl"), stand_in(tmp_path)))
    assert (real.stdout.strip(), real.returncode == 0) == (fake.stdout.strip(), fake.returncode == 0) == (
        {"as-built": "enabled", "check-disabled": "disabled", "check-masked": "masked"}[case], case == "as-built")


def test_the_check_runs_after_step_3_installs_the_drop_in():
    text = BUILD.read_text()
    assert text.index("# --- 3. system files") < text.index(build_check()) and text.count(build_check()) == 1
