#!/usr/bin/env python3
"""E-172 (KI-92): does tests/test_failed_updates.py notice a wrong naming of a change loaded by hand? Run from the repository's root:

    python3 -I evidence/fixes/review-2-followups/mutants.py

Each mutant changes one exact piece of tgos-failed-updates in a copy of image/files, and the test file runs against that copy
($TGOS_TEST_IMAGE_FILES), as evidence/fixes/failed-updates/mutants.py (E-087) does. "none" is the program as it is.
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
    "K1 the change is never named": [(SCRIPT, "    if what:\n        log(4,", "    if False:\n        log(4,")],
    "K2 it is named also when nothing was loaded": [(SCRIPT, "    if what:\n        log(4,", "    if True:\n        log(4,")],
    "K3 the running version's packages count too": [(SCRIPT, 'return ", ".join(sorted(kinds(d) - kinds(base or {})))', 'return ", ".join(sorted(kinds(d)))')],
    "K4 local packages are left out": [(SCRIPT, '("requested-packages", "requested-local-packages", "requested-local-fileoverride-packages")', '("requested-packages",)')],
    "K5 the note keeps only the digest": [(SCRIPT, 'before_file(unit).write_text(digest(new) + "\\n" + what + "\\n")', 'before_file(unit).write_text(digest(new) + "\\n")')],
    "K6 after reads the second line as the digest": [(SCRIPT, 'was = note[0].strip() if note else ""', 'was = note[-1].strip() if note else ""')],
    "K7 removals and replacements are left out": [(SCRIPT, '        out |= {f"removed {v}" for v in (x.get("requested-base-removals") or [])}\n'
                                                           '        out |= {f"replaced {v}" for v in (x.get("requested-base-local-replacements") or [])}\n', "")],
    "K8 initramfs settings are left out": [(SCRIPT, '            out.add("initramfs settings")', "            pass")],
    "K9 the name of what was loaded is left out": [(SCRIPT, 'what = name(new) + (f" with {own}" if own else "")', 'what = own')],
}


def run(files: Path) -> str:
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_failed_updates.py"], cwd=REPO,
                       capture_output=True, text=True, env=dict(os.environ, TGOS_TEST_IMAGE_FILES=str(files), PYTHONDONTWRITEBYTECODE="1"))
    return p.stdout.strip().splitlines()[-1].strip("= ")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        for name, changes in MUTANTS.items():
            files = Path(tmp) / "m"
            shutil.rmtree(files, ignore_errors=True)
            shutil.copytree(REPO / "image/files", files, symlinks=True)
            for path, a, b in changes:
                text = (files / path).read_text()
                assert text.count(a) == 1, (name, a)
                (files / path).write_text(text.replace(a, b))
            print(f"{name:58} {run(files)}")


if __name__ == "__main__":
    main()
