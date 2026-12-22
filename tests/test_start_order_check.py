"""E-321: the image build stops when the start of the image holds an ordering cycle. systemd breaks a cycle by leaving jobs out of the start (NetworkManager, tuned and
greenboot's check among them in the recorded case), and `systemd-analyze verify` exits with 0 all the same. UNIT: build.sh's own lines are run by bash with a stand-in for
systemd-analyze that prints what the image's real one (262.2) printed (evidence/fixes/start-order/planted-cycles.txt)."""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
BUILD = REPO / "image/build/build.sh"
RECORD = REPO / "evidence/fixes/start-order/planted-cycles.txt"
NO_IPV6 = "Binding to IPv6 address not available since kernel does not support IPv6."
RECORDED = [line for line in RECORD.read_text().splitlines() if "Found ordering cycle" in line]
OWN = next(line for line in RECORDED if "tgos-planted.service" in line)                         # the cycle that build.sh plants itself
TARGETS = "graphical.target reboot.target poweroff.target suspend.target rescue.target emergency.target"
LAST = "the check of the start's order does not work here\" >&2; exit 1\nfi\n"


def build_lines() -> str:
    text = BUILD.read_text()
    start = text.index("units=/tmp/tgos-start-order")
    return text[start:text.index(LAST, start) + len(LAST)]


def run(tmp_path: Path, printed: str, *, code: int = 0, sees_the_planted_one: bool = True) -> subprocess.CompletedProcess:
    bindir, units = tmp_path / "bin", tmp_path / "units"
    bindir.mkdir()
    (tmp_path / "printed").write_text(printed)
    # The stand-in answers only for the start, the ways to end it and the two rescue shells, and only if the image's own unit folders are read after the made-up one (the colon at the end).
    (bindir / "systemd-analyze").write_text(f'''#!/bin/bash
[[ "$*" == "verify --man=no {TARGETS}" && $SYSTEMD_UNIT_PATH == {units}: ]] || {{ echo "Failed to initialize manager: asked wrongly ($*)"; exit 1; }}
[ -e {tmp_path}/seen ] || cp -r {units} {tmp_path}/seen
cat {tmp_path}/printed >&2
[[ -e {units}/tgos-planted.service && {int(sees_the_planted_one)} = 1 ]] && printf '%s\\n' "{OWN}" >&2
exit {code}
''')
    (bindir / "systemd-analyze").chmod(0o755)
    return subprocess.run(["bash", "-c", "set -euo pipefail\n" + build_lines().replace("/tmp/tgos-start-order", str(units)) + "\necho went-on\n"], capture_output=True, text=True,
                          env=os.environ | {"PATH": f"{bindir}:{os.environ['PATH']}"})


@pytest.mark.parametrize("code", [0, 1], ids=["exit-0", "exit-1"])
@pytest.mark.parametrize("printed", ["", NO_IPV6 + "\n"], ids=["nothing", "a-line-about-the-machine"])
def test_a_start_without_a_cycle_passes_and_leaves_nothing_behind(tmp_path, printed, code):
    """An exit code alone does not stop the build: a unit of the base that names a missing program gives 1 as well."""
    r = run(tmp_path, printed, code=code)
    assert r.returncode == 0 and "went-on" in r.stdout, r.stdout + r.stderr
    assert not (tmp_path / "units").exists()


def test_the_mounts_of_an_installed_pc_take_part_in_the_first_look(tmp_path):
    """As systemd-fstab-generator writes them; nothing planted is there yet."""
    run(tmp_path, "")
    seen = tmp_path / "seen"
    assert sorted(p.name for p in seen.iterdir()) == ["boot-efi.mount", "boot.mount", "local-fs.target.requires", "var.mount"]
    fsck = "Requires=systemd-fsck@dev-tgos.service\nAfter=systemd-fsck@dev-tgos.service\n"
    for unit, where, kind, check in (("boot.mount", "/boot", "ext4", fsck), ("boot-efi.mount", "/boot/efi", "vfat", fsck), ("var.mount", "/var", "btrfs", "")):
        assert (seen / unit).read_text() == f"[Unit]\nBefore=local-fs.target\n{check}[Mount]\nWhat=/dev/tgos\nWhere={where}\nType={kind}\n"
        assert os.readlink(seen / "local-fs.target.requires" / unit) == f"../{unit}"


@pytest.mark.parametrize("line", [line for line in RECORDED if line != OWN][:3] + [line for line in RECORDED if "boot.mount/start" in line and line != OWN])
def test_every_recorded_line_about_a_cycle_stops_the_build(tmp_path, line):
    r = run(tmp_path, f"{NO_IPV6}\n{line}\n")
    assert r.returncode == 1 and "went-on" not in r.stdout and "has an ordering cycle" in r.stderr and line in r.stderr


def test_a_check_that_could_not_look_stops_the_build(tmp_path):
    r = run(tmp_path, "Failed to initialize manager: No such device or address\n", code=1)
    assert r.returncode == 1 and "could not look for one" in r.stderr


def test_a_check_that_does_not_see_the_planted_cycle_stops_the_build(tmp_path):
    """The first version of the check wrote the mounts where `verify` never reads, and found nothing for that reason."""
    r = run(tmp_path, "", sees_the_planted_one=False)
    assert r.returncode == 1 and "went-on" not in r.stdout and "does not work here" in r.stderr


def test_the_record_shows_what_a_cycle_costs():
    text = RECORD.read_text()
    gone = set(re.findall(r"Job (\S+)/start deleted", text))
    assert {"NetworkManager.service", "tuned.service", "greenboot-healthcheck.service"} <= gone
    assert "rc=0" in text.splitlines()                                                       # verify's own exit code with the cycle


def test_the_check_runs_after_the_packaging_hooks_and_keeps_its_text_out_of_the_image():
    text, lines = BUILD.read_text(), build_lines()
    assert text.index("# --- 7. packaging hooks") < text.index(lines) < text.index("# --- 8. self-checks") and "REPORT_DIR" not in lines
