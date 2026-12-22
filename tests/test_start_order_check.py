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
GENERATOR = "/usr/lib/systemd/system-generators/systemd-fstab-generator"
NO_IPV6 = "Binding to IPv6 address not available since kernel does not support IPv6."


def build_lines() -> str:
    text = BUILD.read_text()
    start = text.index("printf '%s\\n' 'UUID=0-1 / btrfs")
    return text[start:text.index("\nfi\n", start) + 4]


def run(tmp_path: Path, printed: str, *, code: int = 0, mounts: bool = True) -> subprocess.CompletedProcess:
    bindir = tmp_path / "bin"
    bindir.mkdir()
    (tmp_path / "printed").write_text(printed)
    # The stand-in answers only if the made-up /boot is there while it looks, and only for the whole start.
    (bindir / "systemd-analyze").write_text(f'#!/bin/bash\n[[ "$*" == "verify --man=no graphical.target reboot.target" && -e {tmp_path}/run/systemd/generator/boot.mount ]] '
                                            f'|| {{ echo "Failed to initialize manager: asked wrongly ($*)"; exit 1; }}\ncat {tmp_path}/printed >&2\nexit {code}\n')
    (bindir / "fstab-generator").write_text('#!/bin/bash\n' + ('grep -q " /boot ext4 " "$SYSTEMD_FSTAB" && touch "$1/boot.mount"\n' if mounts else "exit 0\n"))
    for p in bindir.iterdir():
        p.chmod(0o755)
    script = build_lines().replace(GENERATOR, str(bindir / "fstab-generator")).replace("/run/systemd", f"{tmp_path}/run/systemd").replace("/tmp/tgos-fstab", f"{tmp_path}/fstab")
    return subprocess.run(["bash", "-c", "set -euo pipefail\n" + script + "\necho went-on\n"], capture_output=True, text=True,
                          env=os.environ | {"PATH": f"{bindir}:{os.environ['PATH']}"})


@pytest.mark.parametrize("code", [0, 1], ids=["exit-0", "exit-1"])
@pytest.mark.parametrize("printed", ["", NO_IPV6 + "\n"], ids=["nothing", "a-line-about-the-machine"])
def test_a_start_without_a_cycle_passes_and_leaves_nothing_behind(tmp_path, printed, code):
    """An exit code alone does not stop the build: a unit of the base that names a missing program gives 1 as well."""
    r = run(tmp_path, printed, code=code)
    assert r.returncode == 0 and "went-on" in r.stdout, r.stdout + r.stderr
    assert not (tmp_path / "run/systemd/generator").exists() and not (tmp_path / "fstab").exists()


@pytest.mark.parametrize("line", [line for line in RECORD.read_text().splitlines() if "ordering cycle" in line and not line.startswith(("#", "the start"))][:3])
def test_every_recorded_line_about_a_cycle_stops_the_build(tmp_path, line):
    r = run(tmp_path, f"{NO_IPV6}\n{line}\n")
    assert r.returncode == 1 and "went-on" not in r.stdout and "has an ordering cycle" in r.stderr and line in r.stderr


def test_a_check_that_could_not_look_stops_the_build(tmp_path):
    r = run(tmp_path, "Failed to initialize manager: No such device or address\n", code=1)
    assert r.returncode == 1 and "could not look for one" in r.stderr


def test_a_generator_that_makes_no_boot_mount_stops_the_build(tmp_path):
    r = run(tmp_path, "", mounts=False)
    assert r.returncode == 1 and "no boot.mount" in r.stderr


def test_the_record_shows_what_a_cycle_costs():
    text = RECORD.read_text()
    gone = set(re.findall(r"Job (\S+)/start deleted", text))
    assert {"NetworkManager.service", "tuned.service", "greenboot-healthcheck.service"} <= gone
    assert "rc=0" in text.splitlines()                                                       # verify's own exit code with the cycle


def test_the_check_runs_after_the_packaging_hooks_and_keeps_its_text_out_of_the_image():
    text, lines = BUILD.read_text(), build_lines()
    assert text.index("# --- 7. packaging hooks") < text.index(lines) < text.index("# --- 8. self-checks") and "REPORT_DIR" not in lines
