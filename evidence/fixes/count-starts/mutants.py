#!/usr/bin/env python3
"""Planted faults in E-224 (the count of an update's first starts: `tgos-failed-updates arm`, its drop-in, what `unfinalized` and `record`
do with the count, the notice's words and the build's checks): each one in a copy of the repository, then the tests below, which must
fail. A copy without a fault runs first and must pass. Usage, from the repository's root:
python3 evidence/fixes/count-starts/mutants.py > evidence/fixes/count-starts/mutants.txt (about ten minutes)"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
F = "image/files/usr/libexec/tgos/tgos-failed-updates"
D = "image/files/usr/lib/systemd/system/greenboot-set-rollback-trigger.service.d/20-tgos-count-starts.conf"
N, B = "src/tgos/dashboard/notice.py", "image/build/build.sh"
TESTS = ["tests/test_failed_updates.py", "tests/test_unfinalized_trigger.py", "tests/test_login_notice.py"]
MUTANTS = [
    # arm: when it counts
    ("arm is not a word of the program", F, "(\"record\", \"back\", \"unfinalized\", \"status\", \"arm\")", "(\"record\", \"back\", \"unfinalized\", \"status\")"),
    ("arm runs unfinalized", F, "        if argv[1] == \"arm\":\n            return arm()", "        if argv[1] == \"arm\":\n            return unfinalized()"),
    ("arm without a loaded update", F, "    if not OSTREE_BOOTED.exists() or not STAGED.exists():\n        return 0                                            # nothing is loaded",
     "    if not OSTREE_BOOTED.exists():\n        return 0                                            # nothing is loaded"),
    ("arm on a system that is not ostree", F, "    if not OSTREE_BOOTED.exists() or not STAGED.exists():\n        return 0                                            # nothing is loaded",
     "    if not STAGED.exists():\n        return 0                                            # nothing is loaded"),
    ("arm without greenboot's trigger", F, "    if not expected:\n        log(4, \"an update is loaded, but greenboot's trigger names none", "    if False:\n        log(4, \"an update is loaded, but greenboot's trigger names none"),
    ("a locked update counted", F, "    if LOCKED.exists():\n        log(6,", "    if False:\n        log(6,"),
    ("greenboot's own count overwritten", F, "    if env.get(COUNT[0], \"\") != \"\":\n        log(5, f\"greenboot counts failed starts of the running version", "    if False:\n        log(5, f\"greenboot counts failed starts of the running version"),
    ("only a count above 0 counts as greenboot's", F, "    if env.get(COUNT[0], \"\") != \"\":\n        log(5, f\"greenboot counts failed starts of the running version",
     "    if env.get(COUNT[0], \"\") not in (\"\", \"0\", \"-1\"):\n        log(5, f\"greenboot counts failed starts of the running version"),
    # arm: what it writes
    ("no boot_success=0 (GRUB of fact 2 then never counts)", F, "edit_env(\"set\", f\"{COUNT[0]}={n}\", f\"{COUNT[1]}=0\", f\"{COUNTED}={expected}\")", "edit_env(\"set\", f\"{COUNT[0]}={n}\", f\"{COUNTED}={expected}\")"),
    ("no name of the count", F, "edit_env(\"set\", f\"{COUNT[0]}={n}\", f\"{COUNT[1]}=0\", f\"{COUNTED}={expected}\")", "edit_env(\"set\", f\"{COUNT[0]}={n}\", f\"{COUNT[1]}=0\")"),
    ("the count without the first start (three starts, not four)", F, "    n = attempts() + 1 ", "    n = attempts() "),
    ("the first of two settings taken", F, "            found = int(value) if value.isdigit() and 1 <= int(value) <= 99 else 3\n",
     "            found = int(value) if value.isdigit() and 1 <= int(value) <= 99 else 3\n            break\n"),
    # arm: only after a start whose check passed (review F3)
    ("counted without a passing check", F, "    if not checked_now():\n", "    if False:\n"),
    ("a note of another start taken", F, "and bool(me) and doc.get(\"boot_id\") == me", "and bool(me)"),
    ("a note of another format taken", F, "isinstance(doc, dict) and doc.get(\"format\") == NOTE_FORMAT and", "isinstance(doc, dict) and"),
    ("a damaged note stops arm", F, "        me = BOOT_ID.read_text().strip()\n    except (OSError, ValueError):", "        me = BOOT_ID.read_text().strip()\n    except OSError:"),
    ("greenboot's setting ignored", F, "        if key.strip() == \"GREENBOOT_MAX_BOOT_ATTEMPTS\":", "        if False:"),
    ("a setting of 0 taken", F, "1 <= int(value) <= 99", "0 <= int(value) <= 99"),
    ("a large setting taken", F, "1 <= int(value) <= 99", "1 <= int(value)"),
    ("a comment in the setting not cut", F, "            value = value.split(\"#\", 1)[0].strip().strip('\"').strip(\"'\")", "            value = value.strip().strip('\"').strip(\"'\")"),
    ("quotes in the setting not cut", F, "            value = value.split(\"#\", 1)[0].strip().strip('\"').strip(\"'\")", "            value = value.split(\"#\", 1)[0].strip()"),
    ("boot written without a remount", F, "    was = boot_writable()\n    if was is False:\n        run([\"mount\", \"-o\", \"remount,rw\", \"/boot\"], EDITENV_WAIT)", "    was = boot_writable()\n    if False:\n        run([\"mount\", \"-o\", \"remount,rw\", \"/boot\"], EDITENV_WAIT)"),
    ("boot left writable after a failed write", F, "    try:\n        run([\"grub2-editenv\", str(GRUBENV), *args], EDITENV_WAIT)\n    finally:\n", "    if True:\n        run([\"grub2-editenv\", str(GRUBENV), *args], EDITENV_WAIT)\n    if True:\n"),
    # unfinalized
    ("a counted update's count left when it was not written", F, "    edit_env(\"unset\", *TRIGGER, *((COUNT[0], COUNTED) if counted else ()))", "    edit_env(\"unset\", *TRIGGER)"),
    ("every count taken for ours", F, "    ours = bool(counting) and counted == expected\n", "    ours = bool(counting)\n"),
    ("our count left to greenboot", F, "    ours = bool(counting) and counted == expected\n", "    ours = False\n"),
    ("a stale name kept", F, "    if counted and not counting:\n", "    if False:\n"),
    ("a failed removal of the name stops the rest", F, "        except (OSError, subprocess.SubprocessError) as exc:\n            log(4, f\"{COUNTED} could not be removed", "        except KeyError as exc:\n            log(4, f\"{COUNTED} could not be removed"),
    # record
    ("the end of the count not seen", F, "    return env.get(COUNT[0]) == \"-1\" and env.get(COUNTED", "    return False and env.get(COUNTED"),
    ("any count taken for its end", F, "    return env.get(COUNT[0]) == \"-1\" and env.get(COUNTED", "    return env.get(COUNT[0], \"\") != \"\" and env.get(COUNTED"),
    ("an end of any count taken (review F5)", F, " and env.get(COUNTED, \"\") in {digest(left), str(left.get(\"checksum\") or \"\")} - {\"\"}", ""),
    ("the checksum of the rpm-ostree path not taken", F, "{digest(left), str(left.get(\"checksum\") or \"\")} - {\"\"}", "{digest(left)} - {\"\"}"),
    ("an unreadable environment stops record", F, "    except (OSError, subprocess.SubprocessError) as exc:\n        log(4, f\"GRUB's environment cannot be read", "    except KeyError as exc:\n        log(4, f\"GRUB's environment cannot be read"),
    ("GRUB's environment read at every start", F, "    ended = bool(grub) and not said and count_ended(failed_one(deps))", "    ended = count_ended(failed_one(deps)) and not said"),
    ("an ended count not marked", F, "                       | ({\"why\": \"count\"} if ended else {}))", "                       | {})"),
    ("an ended count told as greenboot's way back", F, "        kind, left = (\"count_ended\" if ended else \"went_back\"), other", "        kind, left = \"went_back\", other"),
    ("an unsaved ended count told as listed", F, "        kind, left = (\"count_ended_unlisted\" if ended else \"went_back_unlisted\"), other", "        kind, left = (\"count_ended\" if ended else \"went_back_unlisted\"), other"),
    ("the ended count logged as GRUB's choice too", F, "    if grub and not said and not ended:\n", "    if grub and not said:\n"),
    # words
    ("after: an ended count named as a failed check", F, "           if e.get(\"why\") == \"count\" else\n           f\"which failed its start-up health check", "           if False else\n           f\"which failed its start-up health check"),
    ("status: an ended count named as a failed check", F, "           \"did not finish starting here\" if e.get(\"why\") == \"count\" else \"failed its start-up checks here\")", "           \"did not finish starting here\" if False else \"failed its start-up checks here\")"),
    ("the notice has no words for an ended count", N, "    if kind == \"count_ended\":", "    if kind == \"count_ended_x\":"),
    ("the notice says updates skip an unlisted version", N, "    if kind == \"count_ended_unlisted\":\n        return LoginNotice(\"TGOS went back to the previous version\", ended, opens_dashboard=False)",
     "    if kind == \"count_ended_unlisted\":\n        return LoginNotice(\"TGOS went back to the previous version\", ended + \" Updates skip it.\", opens_dashboard=False)"),
    # how it is started, and the build's checks
    ("the drop-in fails the unit", D, "ExecStop=-/usr/libexec/tgos/tgos-failed-updates arm", "ExecStop=/usr/libexec/tgos/tgos-failed-updates arm"),
    ("the drop-in runs at the start", D, "ExecStop=-/usr/libexec/tgos/tgos-failed-updates arm", "ExecStartPre=-/usr/libexec/tgos/tgos-failed-updates arm"),
    ("the build does not check greenboot's ExecStop", B, "grep -qx 'ExecStop=/usr/libexec/greenboot/greenboot set-rollback-trigger' \"$u\" || ", "true || "),
    ("the build does not check the order", B, "grep -qx 'After=ostree-finalize-staged.service rpm-ostreed.service' \"$u\" || ", "true || "),
    ("the build does not look for other drop-ins", B, "[[ \"$(ls -A \"$u.d\")\" == \"20-tgos-count-starts.conf\" && ! -e \"/etc/systemd/system/${u##*/}.d\" ]] || ", "true || "),
]


def run(w: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=w, capture_output=True, text=True,
                          timeout=900, env={"PYTHONPATH": "src", "PATH": "/usr/bin:/bin"})


def copy(tmp: str) -> Path:
    """The repository without its history and its evidence (300 MB), apart from the records that the tests read."""
    w = Path(tmp) / "w"
    shutil.copytree(REPO, w, ignore=lambda d, names: [n for n in names if n == "__pycache__" or (Path(d) == REPO and n in (".git", "evidence"))])
    for keep in ("evidence/fixes/failed-updates/greenboot-source.txt", "evidence/fixes/boot-counting/sources",
                 "evidence/fixes/count-starts/sources"):
        (w / keep).parent.mkdir(parents=True, exist_ok=True)
        (shutil.copytree if (REPO / keep).is_dir() else shutil.copy2)(REPO / keep, w / keep)
    return w


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
        r = run(copy(tmp))
        last = (r.stdout.strip().splitlines() or ["?"])[-1]
        print(f"without a fault: {last}")
        if r.returncode:
            print("the copy without a fault fails: no planted fault can be judged")
            return 1
    caught = 0
    for name, f, a, b in MUTANTS:
        with tempfile.TemporaryDirectory(prefix="tgos-mutant-") as tmp:
            w = copy(tmp)
            p = w / f
            s = p.read_text()
            if s.count(a) != 1:
                print(f"NOT APPLIED  {name} ({s.count(a)} matches)")
                continue
            p.write_text(s.replace(a, b))
            if p.suffix == ".py" or f == F:
                if subprocess.run([sys.executable, "-m", "py_compile", str(p)], capture_output=True).returncode:
                    print(f"VOID         {name}: the planted fault does not compile, so it proves nothing")
                    continue
                for c in (p.parent / "__pycache__").glob("*"):
                    c.unlink()
            elif f == B and subprocess.run(["bash", "-n", "/dev/stdin"], input=s.replace(a, b), capture_output=True, text=True).returncode:
                print(f"VOID         {name}: the planted fault is not valid shell, so it proves nothing")
                continue
            r = run(w)
            last = (r.stdout.strip().splitlines() or ["?"])[-1]
            ok = r.returncode != 0
            caught += ok
            print(f"{'caught' if ok else 'MISSED'}  {name}: {last}")
    print(f"{caught} of {len(MUTANTS)} caught")
    return 0 if caught == len(MUTANTS) else 1


if __name__ == "__main__":
    sys.exit(main())
