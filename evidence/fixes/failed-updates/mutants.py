#!/usr/bin/env python3
"""E-087: does tests/test_failed_updates.py notice a wrong tgos-failed-updates? Run from the repository's root:

    python3 -I evidence/fixes/failed-updates/mutants.py

Each mutant changes one exact piece of the program (or of the updaters' drop-in) in a copy of image/files, and the test file runs against
that copy ($TGOS_TEST_IMAGE_FILES). "none" is the program as it is; "old" is image/files of dev before E-087 (no program at all);
"E-087 only" is the program before E-132 (a shutdown while the update runs), and M23 to M27 are about E-132.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path.cwd()
SCRIPT = "usr/libexec/tgos/tgos-failed-updates"
DROPIN = "usr/lib/systemd/system/uupd.service.d/20-tgos-failed-updates.conf"
MUTANTS = {
    "none": [],
    "M1 the journal is not read": [(SCRIPT, "lines = run(JOURNAL, 30).splitlines()", "lines = []")],
    "M2 the journal of every start is read": [(SCRIPT, '"-q", "-b", "0", "-u"', '"-q", "-u"')],
    "M3 the journal of every unit is read": [(SCRIPT, '"-u", "greenboot-healthcheck.service", ', "")],
    "M4 GRUB's choice is noted too": [(SCRIPT, "other = failed_one(deps) if said else None", "other = failed_one(deps) if said or grub else None")],
    "M5 also when the running version does not start next": [(SCRIPT, 'if len(left) < 2 or left[0].get("booted") is not True:', "if len(left) < 2:")],
    "M6 the same image with other parameters is listed": [(SCRIPT, "if not digest(left[1]) or digest(left[1]) == digest(left[0]):", "if not digest(left[1]):")],
    "M7 the running version is listed": [(SCRIPT, "    return left[1]\n", "    return left[0]\n")],
    "M8 a staged deployment counts as the failed one": [(SCRIPT, 'left = [d for d in deps if d.get("staged") is not True]', "left = deps")],
    "M9 a version that starts healthy stays listed": [(SCRIPT, "    elif mine is not None:", "    elif False:")],         # since E-170
    "M10 the list is readable by root only": [(SCRIPT, "    os.chmod(tmp, 0o644)\n", "")],
    "M11 the list grows for ever": [(SCRIPT, "entries[-KEEP:]", "entries")],
    "M12 before notes nothing": [(SCRIPT, 'before_file(unit).write_text(digest(new) + "\\n" + (json.dumps(info) if info else "") + "\\n")', 'before_file(unit).write_text("\\n\\n")')],   # since E-172
    "M13 both updaters share one note": [(SCRIPT, 'return BEFORE / f"loaded-before-{unit}"', 'return BEFORE / "loaded-before"')],
    "M14 what was loaded before the update is removed too": [(SCRIPT, "    if was == digest(new):", "    if False:")],
    "M15 nothing is removed": [(SCRIPT, '        run(["rpm-ostree", "cleanup", "--pending"], 90)\n', "        pass\n")],   # since E-170 in drop_loaded()
    "M16 a failed removal is not noticed": [(SCRIPT, "    if digest(loaded(deployments())) == digest(new):", "    if False:")],
    "M17 errors reach greenboot and the updater": [(SCRIPT, "    except Exception as exc:  # noqa", "    except ZeroDivisionError as exc:  # noqa")],
    "M18 any unit name is taken": [(SCRIPT, 're.fullmatch(r"[A-Za-z0-9_.@-]{1,64}", unit)', "True")],
    "M19 the priority prefix also outside the journal": [(SCRIPT, "return (st.st_dev, st.st_ino) == (dev, ino)", "return True")],
    "M20 the drop-in passes no unit": [(DROPIN, "before %N", "before"), (DROPIN, "after %N", "after")],
    "M21 the drop-in keeps the 15 s stop timeout": [(DROPIN, "TimeoutStopSec=180\n", "")],
    "M22 the drop-in may let the update run before greenboot": [(DROPIN, "After=greenboot-healthcheck.service\n", "")],
    # E-132: a shutdown while the update runs
    "M23 at a shutdown it does not wait for rpm-ostree": [(SCRIPT, '    while doc.get("transaction") and stopping():', "    while False:")],
    "M24 it waits for rpm-ostree also without a shutdown": [(SCRIPT, '    while doc.get("transaction") and stopping():',
                                                             '    while doc.get("transaction"):')],
    "M25 the wait at a shutdown has no end": [(SCRIPT, "        if time.monotonic() > deadline:", "        if False:")],
    "M26 without rpm-ostree's service at a shutdown it fails": [(SCRIPT, "        if stopping():\n            by_bootc", "        if False:\n            by_bootc")],   # moved in E-173
    "M27 the drop-in lets rpm-ostree's service stop first": [(DROPIN, "After=rpm-ostreed.service\n", "")],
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
        print(f"{'old (dev at f4b2576)':58} {run(old / 'image/files')}")
        e087 = Path(tmp) / "e087"                       # the program of E-087, before the shutdown change of E-132
        e087.mkdir()
        subprocess.run(f"git archive 05bdaff image/files | tar -x -C {e087}", shell=True, check=True, cwd=REPO)
        print(f"{'E-087 only (dev at 05bdaff)':58} {run(e087 / 'image/files')}")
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
