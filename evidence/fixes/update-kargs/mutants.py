#!/usr/bin/env python3
"""E-130: does tests/test_update_kargs.py notice a wrong tgos-update-kargs? Run from the repository's root:

    python3 -I evidence/fixes/update-kargs/mutants.py

Each mutant changes one exact piece of the program (or of the updaters' drop-in) in a copy of image/files, and the test file runs against
that copy ($TGOS_TEST_IMAGE_FILES). "none" is the program as it is; "old" is image/files of dev before E-130 (no program at all).
Left out as equivalent: removing duplicates from the lists (rpm-ostree appends a word only once anyway), the lock between the two
updaters (the tests run one program at a time) and the length of the waits.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path.cwd()
BASE = "ef3432c"
SCRIPT = "usr/libexec/tgos/tgos-update-kargs"
DROPIN = "usr/lib/systemd/system/uupd.service.d/30-tgos-update-kargs.conf"
MUTANTS = {
    "none": [],
    "K1 nothing is appended": [(SCRIPT, '*[f"--append-if-missing={w}" for w in added],\n', "\n")],
    "K2 nothing is deleted": [(SCRIPT, '*[f"--delete-if-present={w}" for w in removed]]\n', "]\n")],
    "K3 the whole new kargs.d is appended": [(SCRIPT, "    added, removed = diff(old, want)", "    added, removed = want, []")],
    "K4 it also runs while the PC shuts down": [(SCRIPT, "    if stopping():", "    if False:")],
    "K5 also a loaded update from before this run": [(SCRIPT, "if new is None or booted is None or ident(new) == first:",
                                                       "if new is None or booted is None:")],
    "K6 a missing folder reads as no parameters": [(SCRIPT, '    if not (top / "usr/lib").is_dir():', "    if False:")],
    "K7 match-architectures is ignored": [(SCRIPT, "if arches is not None and (not isinstance(arches, list) or ARCH not in arches):", "if False:")],
    "K8 every file is read, not only *.toml": [(SCRIPT, 'if p.suffix == ".toml"', "if True")],
    "K9 unknown keys are accepted": [(SCRIPT, 'set(doc) - {"kargs", "match-architectures"} or ', "")],
    "K10 any word is passed on": [(SCRIPT, "                if not WORD.fullmatch(w):", "                if False:")],
    "K11 '-' and '_' are two characters": [(SCRIPT, 'return ka.replace("-", "_") == kb.replace("-", "_") and', "return ka == kb and")],
    "K12 'No changes' counts as a failure": [(SCRIPT, "    if p.returncode == 77:", "    if False:")],
    "K13 a failure of rpm-ostree is not reported": [(SCRIPT, "    if p.returncode != 0:\n        log(4 if BUSY", "    if False:\n        log(4 if BUSY")],
    "K14 errors reach the updater": [(SCRIPT, "    except Exception as exc:  # noqa", "    except ZeroDivisionError as exc:  # noqa")],
    "K15 the drop-in does not run apply": [(DROPIN, "ExecStopPost=-/usr/libexec/tgos/tgos-update-kargs apply %N\n", "")],
    "K16 the drop-in keeps the shorter stop timeout": [(DROPIN, "TimeoutStopSec=600\n", "")],
    "K17 the drop-in does not run before": [(DROPIN, "ExecStartPre=-/usr/libexec/tgos/tgos-update-kargs before %N\n", "")],
    "K18 one note for both updaters": [(SCRIPT, 'return STATE / f"kargs-before-{unit}"', 'return STATE / "kargs-before"')],
    "K19 the old kargs.d is always the running version's": [(SCRIPT, "            old = kargs_d(root(first))                 #",
                                                             "            old = kargs_d(root(booted))                #")],
    "K20 the list of checked updates is not kept": [(SCRIPT, "    write(STATE / \"kargs-followed\", sorted(followed() | {ident(d)})[-50:])",
                                                     "    pass")],
    "K21 a hand-loaded update is not read as the running version's": [(SCRIPT, "            old = kargs_d(root(booted))                #",
                                                                       "            old = None                                 #")],
    "K22 a guess when the running version is not the next start": [(SCRIPT, 'elif first.get("staged") is True and rest and rest[0] is booted:',
                                                                    "else:")],
    "K23 no wait while rpm-ostree is busy": [(SCRIPT, "    for attempt in range(6):", "    for attempt in range(1):")],
    "K24 a vanished update's copy is left to start": [(SCRIPT, '            run(["rpm-ostree", "cleanup", "--pending"], 120)', "            pass")],
    "K25 another OS is not left alone": [(SCRIPT, 'if new.get("osname") != booted.get("osname") or ', "if ")],
    "K26 the same version with other parameters is changed": [(SCRIPT, ' or new.get("checksum") == booted.get("checksum"):\n        return 0',
                                                               ':\n        return 0')],
    "K27 an image without kargs.d drops every parameter": [(SCRIPT, "    if not d.is_dir():\n        return None", "    if not d.is_dir():\n        return []")],
    "K28 no note: guessed from the running version": [(SCRIPT, '        log(4, f"no note from before this update ({note_file(unit)}): the kernel parameters of a loaded update are not checked")\n        return 0',
                                                       '        first, old = "", kargs_d(root(next(d for d in deployments() if d.get("booted") is True)))')],
}


def run(files: Path) -> str:
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_update_kargs.py"], cwd=REPO,
                       capture_output=True, text=True, env=dict(os.environ, TGOS_TEST_IMAGE_FILES=str(files), PYTHONDONTWRITEBYTECODE="1"))
    return p.stdout.strip().splitlines()[-1].strip("= ")


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        old = Path(tmp) / "old"
        old.mkdir()
        subprocess.run(f"git archive {BASE} image/files | tar -x -C {old}", shell=True, check=True, cwd=REPO)
        print(f"{f'old (dev at {BASE})':66} {run(old / 'image/files')}")
        for name, changes in MUTANTS.items():
            files = Path(tmp) / "m"
            shutil.rmtree(files, ignore_errors=True)
            shutil.copytree(REPO / "image/files", files, symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
            for path, a, b in changes:
                text = (files / path).read_text()
                assert text.count(a) == 1, (name, a)
                (files / path).write_text(text.replace(a, b))
            print(f"{name:66} {run(files)}")


if __name__ == "__main__":
    main()
