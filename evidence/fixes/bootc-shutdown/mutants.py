#!/usr/bin/env python3
"""E-173 (KI-55, the bootc path): does tests/test_failed_updates.py notice a wrong check of an update at a shutdown without rpm-ostree's service? Run from the repository's root:

    python3 -I evidence/fixes/bootc-shutdown/mutants.py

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
    "S1 bootc is never asked": [(SCRIPT, "by_bootc = None if service_alive() else bootc_loaded()", "by_bootc = None")],
    "S2 bootc is asked while rpm-ostree's service still runs": [(SCRIPT, "by_bootc = None if service_alive() else bootc_loaded()", "by_bootc = bootc_loaded()")],
    "S3 an unknown state of the service counts as ended": [(SCRIPT, "    except (OSError, subprocess.SubprocessError):\n        return True\n\n\ndef bootc_loaded",
                                                             "    except (OSError, subprocess.SubprocessError):\n        return False\n\n\ndef bootc_loaded")],
    "S4 a failed service counts as running": [(SCRIPT, 'not in ("inactive", "failed")', 'not in ("inactive",)')],
    "S5 a loaded change by hand counts as named": [(SCRIPT, 'if staged.get("incompatible") is not False or not isinstance(image, dict)', "if not isinstance(image, dict)")],
    "S6 any digest is taken": [(SCRIPT, ' or not DIGEST.fullmatch(str(image.get("imageDigest"))):', ":")],
    "S7 nothing loaded counts as cannot tell": [(SCRIPT, "        if staged is None:\n            return []", "        if staged is None:\n            return None")],
    "S8 bootc's errors are not caught": [(SCRIPT, "    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError):\n        return None",
                                          "    except ZeroDivisionError:\n        return None")],
    "S9 the lock is not asked for": [(SCRIPT, '        run(["ostree", "admin", "lock-finalization"], LOCK_WAIT)\n', "        pass\n")],
    "S10 the lock is not checked": [(SCRIPT, "    again = bootc_loaded()\n", "    return True\n")],
    "S11 ostree's mark is not looked at": [(SCRIPT, "        return now[\"finalization-locked\"] is True\n    return LOCKED.exists()",
                                            "        return now[\"finalization-locked\"] is True\n    return False")],
    "S12 bootc's downloadOnly is not looked at": [(SCRIPT, '    if now.get("finalization-locked") is not None:', "    if False:")],
    "S13 bootc's answer goes the rpm-ostree way": [(SCRIPT, 'if new.get("read-by") == "bootc":', "if False:")],
    "S14 no note on the lock path": [(SCRIPT, "        unchecked()\n        if not keep_out(new):", "        if not keep_out(new):")],
    "S15 a failed lock is not said": [(SCRIPT, "        if not keep_out(new):", "        if not keep_out(new) and False:")],
    "S16 the version loaded before is kept out too": [(SCRIPT, "    if was == digest(new):\n", "    if was == digest(new) and False:\n")],
    "S17 bootc's answer leaves the note of an unchecked update": [(SCRIPT, "            if by_bootc is not None:\n                return by_bootc\n",
                                                                     "            if by_bootc is not None:\n                unchecked()\n                return by_bootc\n")],
    # after the review of E-173 (its own planted faults X1, X3 to X8, X14)
    "S18 the lock counts also when another deployment is loaded now": [(SCRIPT, "    if digest(now) != digest(new):\n", "    if False:\n")],
    "S19 a lock on another deployment is not taken back": [(SCRIPT, '            run(["ostree", "admin", "lock-finalization", "--unlock"], LOCK_WAIT)', "            pass")],
    "S20 a deactivating service counts as ended": [(SCRIPT, 'not in ("inactive", "failed")', 'not in ("inactive", "failed", "deactivating", "")')],
    "S21 ostree's lock is waited for ten times longer": [(SCRIPT, "BOOTC_WAIT, LOCK_WAIT = 30, 60", "BOOTC_WAIT, LOCK_WAIT = 30, 600")],
    "S22 bootc is waited for ten times longer": [(SCRIPT, "BOOTC_WAIT, LOCK_WAIT = 30, 60", "BOOTC_WAIT, LOCK_WAIT = 300, 60")],
    "S23 an ostree that cannot be run is not caught": [(SCRIPT, '        run(["ostree", "admin", "lock-finalization"], LOCK_WAIT)\n    except (OSError, subprocess.SubprocessError):',
                                                         '        run(["ostree", "admin", "lock-finalization"], LOCK_WAIT)\n    except subprocess.SubprocessError:')],
    "S24 nothing loaded after the lock counts as failed": [(SCRIPT, "    if now is None:\n        return True", "    if now is None:\n        return False")],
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
