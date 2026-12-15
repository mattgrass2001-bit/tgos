#!/usr/bin/env python3
"""E-081: does tests/test_failed_updates.py notice a wrong tgos-failed-updates? Run from the repository's root:

    python3 -I evidence/fixes/failed-updates/mutants.py

Each mutant changes one exact piece of image/files/usr/libexec/tgos/tgos-failed-updates in a copy of image/files, and the test file runs
against that copy ($TGOS_TEST_IMAGE_FILES). "none" is the program as it is; "old" is image/files of dev before E-081 (no program at all).
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path.cwd()
SCRIPT = "usr/libexec/tgos/tgos-failed-updates"
MUTANTS = {
    "none": [],
    "M1 the journal is not read": [('lines += run(["journalctl"', 'lines += [] if 1 else run(["journalctl"')],
    "M2 an old message of the day counts": [("motd.splitlines() if IN_PROGRESS in motd else []", "motd.splitlines()")],
    "M3 always the entry after the running one": [("i = 1 if booted == 0 else 0", "i = booted + 1")],
    "M4 the same image with other parameters is listed": [("or digest(other) == digest(left[booted])", "or False")],
    "M5 a version that starts healthy stays listed": [("    if digest(running) in {e[\"digest\"] for e in entries}:", "    if False:")],
    "M6 what was loaded before the update is removed too": [("    if was == digest(new):", "    if False:")],
    "M7 nothing is removed": [('    run(["rpm-ostree", "cleanup", "--pending"], 300)\n', "")],
    "M8 a failed removal is not noticed": [("    if digest(loaded(deployments())) == digest(new):", "    if False:")],
    "M9 errors reach greenboot and the updater": [("    except Exception as exc:  # noqa", "    except ZeroDivisionError as exc:  # noqa")],
    "M10 the list is readable by root only": [("    os.chmod(tmp, 0o644)\n", "")],
    "M11 the list grows for ever": [("entries[-KEEP:]", "entries")],
    "M12 before notes nothing": [('BEFORE.write_text(digest(loaded(deployments())) + "\\n")', 'BEFORE.write_text("\\n")')],
    "M13 a staged deployment counts as the failed one": [("left = [d for d in deps if d.get(\"staged\") is not True]", "left = deps")],
}


def run(files: Path) -> str:
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_failed_updates.py"], cwd=REPO,
                       capture_output=True, text=True, env=dict(os.environ, TGOS_TEST_IMAGE_FILES=str(files), PYTHONDONTWRITEBYTECODE="1"))
    return p.stdout.strip().splitlines()[-1].strip("= ")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        old = Path(tmp) / "old"
        old.mkdir()
        subprocess.run(f"git archive f4b2576 image/files | tar -x -C {old}", shell=True, check=True, cwd=REPO)
        print(f"{'old (dev at f4b2576)':55} {run(old / 'image/files')}")
        for name, changes in MUTANTS.items():
            files = Path(tmp) / "m"
            shutil.rmtree(files, ignore_errors=True)
            shutil.copytree(REPO / "image/files", files, symlinks=True)
            text = (files / SCRIPT).read_text()
            for a, b in changes:
                assert text.count(a) == 1, (name, a)
                text = text.replace(a, b)
            (files / SCRIPT).write_text(text)
            print(f"{name:55} {run(files)}")


if __name__ == "__main__":
    main()
