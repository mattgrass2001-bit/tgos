"""Planted faults in tgos-update-kargs's KI-165 fix: each must make tests/test_update_kargs.py fail.

Run from anywhere: python3 evidence/fixes/update-kargs-layered/mutants.py. It copies image/files to a temporary folder, changes one line
there, and runs the tests against the copy (TGOS_TEST_IMAGE_FILES); the repository's files are not changed.
"""
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

REPO = pathlib.Path(__file__).resolve().parents[3]
S = "usr/libexec/tgos/tgos-update-kargs"
MUTANTS = {
    "post-check by checksum": ('image(now) != image(new):', 'now.get("checksum") != new.get("checksum"):'),
    "next start only if staged": ('now = deps[0] if deps and deps[0].get("booted") is not True else None',
                                  'now = next((d for d in deps if d.get("staged") is True), None)'),
    "no osname check after kargs": ('if now is None or now.get("osname") != new.get("osname") or image(now) != image(new):',
                                    'if now is None or image(now) != image(new):'),
    "cleanup by version": ('if now is not None and now.get("checksum") == booted.get("checksum"):',
                           'if now is not None and image(now) == image(booted):'),
    "cleanup always": ('if now is not None and now.get("checksum") == booted.get("checksum"):', 'if True:'),
    "no advice for a layered copy": ('elif now is not None and now.get("osname") == booted.get("osname") and image(now) == image(booted):',
                                     'elif False:'),
    "image ignores base": ('return None if d is None else (d.get("base-checksum") or d.get("checksum"))',
                           'return None if d is None else d.get("checksum")'),
    "booted deps[0] accepted": ('now = deps[0] if deps and deps[0].get("booted") is not True else None', 'now = deps[0] if deps else None'),
}


def main() -> int:
    src = (REPO / "image/files" / S).read_text()
    missed = 0
    for name, (a, b) in MUTANTS.items():
        assert src.count(a) == 1, name
        with tempfile.TemporaryDirectory() as tmp:
            files = pathlib.Path(tmp) / "files"
            shutil.copytree(REPO / "image/files", files, symlinks=True)
            (files / S).write_text(src.replace(a, b))
            r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "tests/test_update_kargs.py"],
                               cwd=REPO, env=dict(os.environ, TGOS_TEST_IMAGE_FILES=str(files), PYTHONPATH="src"),
                               capture_output=True, text=True)
        caught = r.returncode != 0
        missed += not caught
        print(("CAUGHT " if caught else "MISSED ") + name + ": " + r.stdout.strip().splitlines()[-1])
    print(f"{len(MUTANTS) - missed} of {len(MUTANTS)} caught")
    return 1 if missed else 0


if __name__ == "__main__":
    sys.exit(main())
