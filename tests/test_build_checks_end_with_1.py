"""dbus-check.py, rollback-check.py and udev-check.py have to end with 1 when they find something: build.sh runs them under `set -e`, so a check that prints its finding and ends with 0 stops nothing.

tests/test_open_services.py, test_update_source.py and test_base_checks.py call check() and read the list it returns. The end of each program (`return 1 if ... else 0`) could be changed
to `return 0` without a test noticing. The other checks of image/build/ have such a test."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

import pytest

from test_base_checks import udev_root
from test_open_services import ALLOW, bus  # noqa: F401
from test_update_source import bazzite_root

REPO = Path(__file__).resolve().parents[1]


def run(which: str, root: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", REPO / f"image/build/{which}-check.py", "--root", root], capture_output=True, text=True, timeout=120)


@pytest.mark.parametrize("found", [False, True], ids=["control-nothing-found", "found"])
def test_a_service_that_nobody_has_read_ends_dbus_check_with_1(bus, found):  # noqa: F811
    r = run("dbus", bus(**({"new": ALLOW.format("org.example.New")} if found else {})))
    assert (r.returncode, "dbus-check: org.example.New answers programs without root" in r.stderr, "was read" in r.stdout) == ((1, True, False) if found else (0, False, True)), r


@pytest.mark.parametrize("found", [False, True], ids=["control-nothing-found", "found"])
def test_another_way_back_ends_rollback_check_with_1(tmp_path, found):
    root = bazzite_root(tmp_path / "root")
    if found:
        (root / "usr/bin/fix").write_text("#!/bin/bash\nrpm-ostree rollback\n")
    r = run("rollback", root)
    assert (r.returncode, "usr/bin/fix" in r.stderr, bool(r.stdout.strip())) == ((1, True, False) if found else (0, False, True)), r


@pytest.mark.parametrize("found", [False, True], ids=["control-nothing-found", "found"])
def test_a_rule_that_gives_input_away_ends_udev_check_with_1(tmp_path, found):
    root = udev_root(tmp_path / "root", **({"70_new": 'SUBSYSTEM=="input", MODE="0666"\n'} if found else {}))
    r = run("udev", root)
    assert (r.returncode, "70-new.rules" in r.stderr, bool(r.stdout.strip())) == ((1, True, False) if found else (0, False, True)), r


@pytest.mark.parametrize("which", ["dbus", "rollback", "udev"])
def test_the_build_ends_when_the_check_does(which):
    build = (REPO / "image/build/build.sh").read_text().splitlines()
    assert any(re.match(r"set -\w*e", line) for line in build[:20])
    assert build.count(f'python3 "$CTX/image/build/{which}-check.py"') == 1          # alone on its line: no "|| true" and no "if" around it
