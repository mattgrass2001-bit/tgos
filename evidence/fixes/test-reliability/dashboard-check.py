#!/usr/bin/env python3
"""Does tests/test_dashboard_helper.py now stand a stalled machine, and does it still notice a wrong wait? Run from the repository's
root: python3 -I evidence/fixes/test-reliability/dashboard-check.py

"old" is the test file of dev at BASE, "new" the one here. "stall" runs it with stall.py (an empty result file takes 1.5 s to read,
the CI failure). Each mutant changes one piece of src/tgos/dashboard/helper.py in a copy of src/.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path.cwd()
BASE = "3b825ae"
TEST = "tests/test_dashboard_helper.py"
WAITS = "-k", "wait or junk or zombie or stays or snapshot or fault"
HELPER = "tgos/dashboard/helper.py"
MUTANTS = {
    "W1 it never waits": ("    while left and time.monotonic() - began < WAIT_LIMIT:", "    while False:"),
    "W2 it waits to the limit after the process ended": ("    while left and time.monotonic() - began < WAIT_LIMIT:",
                                                         "    while time.monotonic() - began < WAIT_LIMIT:"),
    "W3 a result of another start counts": ("doc.get(\"boot_id\") != boot_id or ", ""),
    "W4 it does not give up at the limit": (" and time.monotonic() - began < WAIT_LIMIT:", ":"),
}


def run(test: Path, src: Path, stall: bool) -> str:
    plugin = ["-p", "stall"] if stall else []
    env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(src), str(REPO / "evidence/fixes/test-reliability")]),
               PYTHONDONTWRITEBYTECODE="1")
    try:
        p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *plugin, str(test), *WAITS],
                           cwd=REPO, capture_output=True, text=True, env=env, timeout=240)
    except subprocess.TimeoutExpired:
        return "did not end within 240 s"
    return p.stdout.strip().splitlines()[-1].strip("= ")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        old = Path(tmp) / "test_dashboard_helper_old.py"
        (Path(tmp) / "fixtures").symlink_to(REPO / "tests/fixtures")      # the test reads its fixtures next to itself
        old.write_text(subprocess.run(["git", "show", f"{BASE}:{TEST}"], cwd=REPO, capture_output=True, text=True, check=True).stdout)
        for name, test in (("old", old), ("new", REPO / TEST)):
            for stall in (False, True):
                print(f"{name + (' stall' if stall else ''):56} {run(test, REPO / 'src', stall)}")
        for name, (a, b) in MUTANTS.items():
            src = Path(tmp) / "src"
            shutil.rmtree(src, ignore_errors=True)
            shutil.copytree(REPO / "src", src, ignore=shutil.ignore_patterns("__pycache__"))
            text = (src / HELPER).read_text()
            assert text.count(a) == 1, (name, a)
            (src / HELPER).write_text(text.replace(a, b))
            print(f"{'new, ' + name:56} {run(REPO / TEST, src, False)}")


if __name__ == "__main__":
    main()
