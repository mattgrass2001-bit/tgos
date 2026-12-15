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
    "K1 the change is never named": [(SCRIPT, 'if isinstance(info, dict) and info.get("name"):', "if False:")],
    "K2 a second line that is JSON but no object is used": [(SCRIPT, 'if isinstance(info, dict) and info.get("name"):', "if info:")],
    "K3 the running version's packages count too": [(SCRIPT, "sorted(kinds(d) - kinds(base or {}))", "sorted(kinds(d))")],
    "K4 local packages are left out": [(SCRIPT, '("requested-packages", "requested-local-packages", "requested-local-fileoverride-packages")', '("requested-packages",)')],
    "K5 the note keeps only the digest": [(SCRIPT, 'before_file(unit).write_text(digest(new) + "\\n" + (json.dumps(info) if info else "") + "\\n")',
                                           'before_file(unit).write_text(digest(new) + "\\n")')],
    "K6 after reads the second line as the digest": [(SCRIPT, 'was = note[0].strip() if note else ""', 'was = note[-1].strip() if note else ""')],
    "K7 removals and local replacements are left out": [(SCRIPT, '        out |= {f"removed {v}" for v in names(x, "requested-base-removals") if isinstance(v, str)}\n'
                                                                 '        out |= {f"replaced {v}" for v in names(x, "requested-base-local-replacements") if isinstance(v, str)}\n', "")],
    "K8 initramfs settings are left out": [(SCRIPT, '            out.add("initramfs settings")', "            pass")],
    "K9 the name of what was loaded is left out": [(SCRIPT, 'what = str(info.get("name")) + (f" with {own}" if own else "")', "what = own")],
    "K10 an earlier run's note is not removed first": [(SCRIPT, "    before_file(unit).unlink(missing_ok=True)\n", "")],
    "K11 a switch to another address is never seen": [(SCRIPT, "    if address(new) != address(running):", "    if False:")],
    "K12 a change by hand is never seen": [(SCRIPT, "    elif digest(new) and digest(new) == digest(running):", "    elif False:")],
    "K13 every loaded version counts as a change by hand": [(SCRIPT, '        kind = "update"', '        kind = "change"')],
    "K14 replacements from a repository are left out": [(SCRIPT, "out.add(f\"replaced from {v[0]}: {' '.join(map(str, v[1]))}\")", "pass")],
    "K15 any shape of rpm-ostree's lists is read": [(SCRIPT, "return [i for i in v if isinstance(i, (str, list))] if isinstance(v, list) else []",
                                                       "return v or []")],
    "K16 white space in a name is kept": [(SCRIPT, '", ".join(" ".join(k.split()) for k in sorted(', '", ".join(k for k in sorted(')],
    "K17 a second line that is no JSON stops after": [(SCRIPT, "    except ValueError:\n        info = None", "    except ValueError:\n        raise")],
    "K18 an update's own changes are not asked to be made again": [(SCRIPT, 'is loaded as usual."\n                     + again}', 'is loaded as usual."}')],
    "K19 the first entry counts as the running version": [(SCRIPT, 'next((d for d in deps if d.get("booted") is True), None)) if new',
                                                           'next((d for d in deps if d.get("staged") is not True), None)) if new')],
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
