#!/usr/bin/env python3
"""E-170: does tests/test_failed_updates.py notice a wrong `back` in tgos-failed-updates? Run from the repository's root:

    python3 -I evidence/fixes/updates-back/mutants.py

Each mutant changes one exact piece of the program in a copy of image/files, and the test file runs against that copy
($TGOS_TEST_IMAGE_FILES), as evidence/fixes/failed-updates/mutants.py does for E-087. "none" is the program as it is. A mutant is caught
when at least one test fails.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path.cwd()
S = "usr/libexec/tgos/tgos-failed-updates"
MUTANTS = {
    "none": [],
    "B1 back goes to the newer version": [(S, "bad, good = (booted, other) if vb > vo else (other, booted)", "bad, good = (booted, other) if vb < vo else (other, booted)")],
    "B2 two equal versions are not refused": [(S, "if vb is None or vo is None or vb == vo:", "if vb is None or vo is None:")],
    "B3 versions compared as text": [(S, "vb, vo = tgos_version(booted), tgos_version(other)", 'vb, vo = str(booted.get("version")), str(other.get("version"))')],
    "B4 a skipped version may be the one kept": [(S, "    if digest(good) in skipped:", "    if False:")],
    "B5 another loaded update is not refused": [(S, "if staged is not None and digest(staged) != digest(bad):", "if False:")],
    "B6 back runs while rpm-ostree works": [(S, '    if doc.get("transaction"):\n        return "rpm-ostree is busy', '    if False:\n        return "rpm-ostree is busy')],
    "B7 back-now does not look again before the move": [(S, 'if doc.get("transaction") or not any(', "if not any(")],
    "B8 the entry to move is found by its image": [(S, 'i = next(n for n, d in enumerate(deps) if d.get("checksum") == good_checksum and d.get("staged") is not True)',
                                                    'i = next(n for n, d in enumerate(deps) if digest(d) == digest(good) and d.get("staged") is not True)')],
    "B9 the move is not checked": [(S, "if (first or {}).get(\"checksum\") != good_checksum or loaded(after_deps) is not None:", "if False:")],
    "B10 a loaded copy left after the move is not noticed": [(S, " or loaded(after_deps) is not None:", ":")],
    "B11 the entry is not marked as the person's": [(S, '                        "by": "user"})', "                        })"), (S, '        mine["by"] = "user"', "        pass")],
    "B12 a start from the boot menu ends the person's skip": [(S, 'if mine is not None and mine.get("by") == "user" and running is not next_start(deps):', "if False:")],
    "B13 the person's skip never ends": [(S, 'if mine is not None and mine.get("by") == "user" and running is not next_start(deps):', 'if mine is not None and mine.get("by") == "user":')],
    "B14 rpm-ostree's cleanup also when the running version is not first": [(S, '    if rest and rest[0].get("booted") is True:', "    if rest:")],
    "B15 no question": [(S, '    if not reply(f"Keep {short(good)} and skip {short(bad)}?"):', "    if False:")],
    "B16 already done also with a loaded copy": [(S, '    if mine and not p["moves"]:', "    if mine:")],
    "B17 pkexec without a shell it accepts": [(S, 'env=dict(os.environ, SHELL="/usr/bin/bash")', "env=dict(os.environ)")],
    "B18 back-now without root": [(S, 'if argv[1] == "back-now" and os.geteuid() != 0:', "if False:")],
    "B19 back-now trusts its arguments": [(S, 'if digest(p["bad"]) != bad_digest or p["good"].get("checksum") != good_checksum:', "if False:")],
    "B20 a list that cannot be written is not said": [(S, '    except OSError as exc:\n        print(f"{name(good)} starts next', '    except ZeroDivisionError as exc:\n        print(f"{name(good)} starts next')],
    "B21 the updater says greenboot took it back": [(S, 'if e.get("by") == "user" else', "if False else")],
    "B22 the person sees the journal's words": [(S, "    entries = load(quiet=True)", "    entries = load()")],
    "B23 always asks for a restart": [(S, '    if p["restart"]:\n        print(f"Done. Restart', '    if True:\n        print(f"Done. Restart')],
    "B24 the entry right after the running one, whatever its image": [(S, "other = next((d for d in rest[1:] if digest(d) != digest(booted)), None)",
                                                                       "other = rest[1] if len(rest) > 1 else None")],
    "B25 the same image as the next start is not refused": [(S, "        if digest(other) == digest(booted):", "        if False:")],
    "B26 a version without a digest is listed": [(S, "    if not DIGEST.fullmatch(digest(bad)):", "    if False:")],
    "B27 a failed ostree call is not caught": [(S, "        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:\n            print(f\"ostree could not",
                                                 "        except ZeroDivisionError as exc:\n            print(f\"ostree could not")],
    "B28 a refused pkexec says nothing": [(S, "    if rc == 126:", "    if False:"), (S, "    elif rc == 127:", "    elif False:")],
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
            print(f"{name:70} {run(files)}")


if __name__ == "__main__":
    main()
