#!/usr/bin/env python3
"""faults.py [N ...]: put one fault at a time into `tgos-failed-updates` or its unit files, and see whether a test fails (D-176).

A fault that no test finds is printed as SURVIVES. The files are copied; the repository is not changed. A fault whose text is not found
exactly once, or that is no Python any more, stops the run."""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
PROG, UNIT, DROPIN = ("usr/libexec/tgos/tgos-failed-updates", "usr/lib/systemd/system/tgos-count-after-check.service",
                      "usr/lib/systemd/system/greenboot-healthcheck.service.d/20-tgos-unfinalized.conf")
TESTS = ["tests/test_unfinalized_trigger.py", "tests/test_failed_updates.py", "tests/test_edge_recovery.py"]
FAULTS = [
    # settle
    ("the version left is not noted with the new count", PROG, "*([] if taken else [f\"{LEFT}={ENDED if ended else ''}{counted}\"])", ""),
    ("an update that took over another count is noted as left", PROG, "*([] if taken else [", "*([] if False else ["),
    ("the new count is one start short", PROG, "    n = attempts() + 1\n    edit_env(\"set\", f\"{TRIGGER[0]}={whose}\"",
     "    n = attempts()\n    edit_env(\"set\", f\"{TRIGGER[0]}={whose}\""),
    ("the note of an earlier end is ignored", PROG, "ended = counting == \"-1\" and not taken or left == ENDED + counted",
     "ended = counting == \"-1\" and not taken"),
    ("another version's end is charged to the update", PROG, "ended = counting == \"-1\" and not taken or", "ended = counting == \"-1\" or"),
    ("the count that is taken over keeps its old name", PROG, "{COUNT[0]}={attempts()}\", f\"{COUNTED}={counted}\")", "{COUNT[0]}={attempts()}\")"),
    ("the count that is taken over keeps its old number", PROG, "edit_env(\"set\", f\"{COUNT[0]}={attempts()}\", f\"{COUNTED}={counted}\")",
     "edit_env(\"set\", f\"{COUNTED}={counted}\")"),
    ("a count that ended with its own version as second entry stays", PROG, "elif counting == \"-1\" and default is False and first is not None:", "elif False:"),
    ("the first entry is not counted after that", PROG,
     "    edit_env(\"set\", f\"{COUNT[0]}={n}\", f\"{COUNT[1]}=0\", f\"{COUNTED}={RUNNING}{first}\")", "    edit_env(\"unset\", COUNT[0], COUNTED)"),
    ("the trigger stays after that", PROG, "            edit_env(\"unset\", *TRIGGER)                     # greenboot must not", "            pass  # must not"),
    ("the count goes on although it would end in the version left", PROG, "elif default is True and other == version(left):", "elif False:"),
    ("greenboot's trigger for another update is not taken over", PROG, "        counted = expected\n    whose", "        pass\n    whose"),
    ("the first entry is not compared", PROG, "if default is True or first != whose:", "if default is True:"),
    ("goes on where bootc cannot tell the default", PROG, "    if default is None:\n        log(4, f\"GRUB counts", "    if False:\n        log(4, f\"GRUB counts"),
    ("the only version left stays counted at a start", PROG, "if default is True and other is None:\n            clear_trigger(True)\n            log(5",
     "if False:\n            clear_trigger(True)\n            log(5"),
    # unfinalized
    ("a trigger without its count makes a menu choice the default", PROG, "if expected and version(counted) == expected:", "if False:"),
    ("the same for an update's first passing start", PROG, "if expected and version(counted) == expected:", "if expected and counted == RUNNING + expected:"),
    ("greenboot's own count is not looked at", PROG, "    if counting and not expected:\n", "    if False:\n"),
    ("a PC that rests is not looked at before the check", PROG, "        rest()                                              # before", "        pass  # before"),
    ("the last start is not looked at", PROG, "            went_back(counted)\n", "            pass\n"),
    ("a left version that is the first entry gets a second round", PROG, "now[0] == left and now[1] is False:", "now[0] == left:"),
    ("a version is left without greenboot's word for it", PROG, "if WENT_BACK not in ask(LAST_JOURNAL, 30):", "if False:"),
    ("a version is never left by greenboot's word", PROG, "if WENT_BACK not in ask(LAST_JOURNAL, 30):", "if True:"),
    ("any version is noted as left", PROG, "if version(counted) == (other if default else ident):", "if True:"),
    ("arm-next's name is removed", PROG, "    if not counted.startswith(RUNNING):\n        edit_env(\"unset\", COUNTED)", "    edit_env(\"unset\", COUNTED)"),
    ("a short environment counts as whole", PROG, "if data.startswith(ENV_START) and len(data) >= ENV_SIZE:", "if data.startswith(ENV_START):"),
    ("an environment that cannot be written stops the program", PROG,
     "    except (OSError, subprocess.SubprocessError) as exc:\n        log(3, f\"{GRUBENV} is damaged", "    except ZeroDivisionError as exc:\n        log(3, f\"{GRUBENV} is damaged"),
    ("the environment is not written through to the disk", PROG, "        to_disk(GRUBENV)\n", ""),
    ("a sync that fails stops the program", PROG, "    except (OSError, subprocess.SubprocessError) as exc:\n        log(5, f\"{path} is written",
     "    except ZeroDivisionError as exc:\n        log(5, f\"{path} is written"),
    # rest
    ("rest does nothing", PROG, "    edit_env(\"set\", f\"{COUNT[0]}={RESTING}\")\n", "    pass\n"),
    ("rest with a count that GRUB ends", PROG, "RESTING = -2 ", "RESTING = -1 "),
    ("rest not on a PC with a single version", PROG, "    if now[3] is None:\n        what", "    if False:\n        what"),
    ("rest not beside a version that never passed", PROG, "    elif left and not left.startswith(RUNNING) and now[3] == version(left):", "    elif False:"),
    ("rest also for a version that passed here once and still reaches the check", PROG, "elif left and not left.startswith(RUNNING) and now[3]", "elif left and now[3]"),
    ("rest not for a version that worked and never starts again", PROG, "elif left and not left.startswith(RUNNING) and now[3]", "elif left and RUNNING not in left and now[3]"),
    ("telling the end forgets how that version was left", PROG, "{LEFT}={TOLD if name.startswith(RUNNING) else ''}{name}", "{LEFT}={name}"),
    ("a second entry without any note keeps the PC", PROG, "        if now is not None and now[1] is False and now[2] is not None:\n            first_again(", "        if False:\n            first_again("),
    ("the first entry is counted again although it runs", PROG, "        if now is not None and now[1] is False and now[2] is not None:\n            first_again(",
     "        if now is not None and now[2] is not None:\n            first_again("),
    ("a choice in the menu ends the other version's count", PROG, "        if counting == \"0\":\n            # This start", "        if False:\n            # This start"),
    ("the end of a count without a name is not settled", PROG, "        counted = now[2] or \"\" if now is not None and now[1] is False else \"\"\n", "        counted = \"\"\n"),
    ("a count without a name is settled before its end", PROG, "now = booted_by_bootc() if counting == \"-1\" else None", "now = booted_by_bootc()"),
    ("rest also when greenboot goes back", PROG, "    if not counting or env.get(TRIGGER[0]):\n        return 0\n    now", "    if not counting:\n        return 0\n    now"),
    ("rest also after a check that passed", PROG, "    if not counting or env.get(TRIGGER[0]):\n        return 0\n    now",
     "    if env.get(TRIGGER[0]):\n        return 0\n    now"),
    ("rest also when the running version is the second entry", PROG, "    if now is None or now[1] is not True:\n        return 0\n    if now[3]",
     "    if now is None:\n        return 0\n    if now[3]"),
    ("rest whatever the other version is", PROG, "not left.startswith(RUNNING) and now[3] == version(left):", "not left.startswith(RUNNING):"),
    ("rest does not end when there is a better version", PROG, "        if at_rest(counting):                               # another", "        if False:  # another"),
    ("the count is removed when the rest ends, so an update is not counted", PROG, "            edit_env(\"set\", f\"{COUNT[0]}=0\")\n",
     "            edit_env(\"unset\", COUNT[0])\n"),
    ("GRUB's own end of a count is taken for rest", PROG, "return counting.startswith(\"-\") and counting != \"-1\"", "return counting.startswith(\"-\")"),
    ("at rest, a trigger for an update that was never written is left to greenboot", PROG, "    if counting and not at_rest(counting):", "    if counting:"),
    ("rest is not run", DROPIN, "ExecStopPost=-/usr/libexec/tgos/tgos-failed-updates rest\n", ""),
    ("an update that is loaded after the check failed for good is not counted", PROG, "if not checked_now() and not failed:", "if not checked_now():"),
    ("the ended count keeps it from being counted", PROG, "!= \"\" and not ours and not failed:", "!= \"\" and not ours:"),
    ("not counted while the PC rests", PROG, "failed = env.get(COUNT[0], \"\") in (\"0\", \"-1\") or at_rest(env.get(COUNT[0], \"\"))",
     "failed = env.get(COUNT[0], \"\") in (\"0\", \"-1\")"),
    ("counted only while the PC rests", PROG, "failed = env.get(COUNT[0], \"\") in (\"0\", \"-1\") or at_rest(", "failed = at_rest("),
    # back
    ("the version that a person went back to is counted at the shutdown only", PROG, "def count_again(turning_to: dict | None = None) -> None:\n    \"\"\"`arm_next` in a session, for `back_now`: an error stops nothing.\"\"\"\n",
     "def count_again(turning_to: dict | None = None) -> None:\n    return\n"),
    ("it is counted only after the menu was turned round", PROG, "        count_again(good)                                   # before", "        pass  # before"),
    ("its count stays when the menu could not be turned round", PROG, "        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:\n            count_again()\n",
     "        except (subprocess.CalledProcessError, subprocess.TimeoutExpired) as exc:\n"),
    ("the running version is counted before the menu is turned round", PROG, "    if turning_to is not None:\n        names", "    if False:\n        names"),
    # record
    ("the end that was noted is not told", PROG, "    if env.get(LEFT, \"\").startswith(ENDED):\n        counted", "    if False:\n        counted"),
    ("the end is told at every start", PROG, "    forget_ended()\n    return 0", "    return 0"),
    # arm, arm-next
    ("arm-next's trigger counts as greenboot's word", PROG, "    if ours and expected == version(counted):\n        expected = \"\"", "    if False:\n        expected = \"\""),
    ("a locked update leaves its trigger", PROG, "return count_next(env) if ours else 0", "return 0"),
    ("an update that nobody can name keeps the running version's trigger", PROG, "            edit_env(\"unset\", *TRIGGER)                     # arm-next's", "            pass  # arm-next's"),
    ("an update that nobody can name is not counted", PROG, "            edit_env(\"set\", f\"{COUNT[0]}={n}\", f\"{COUNT[1]}=0\", f\"{COUNTED}={UNNAMED}\")\n", ""),
    ("an update that nobody can name keeps the running version's name", PROG, "f\"{COUNT[1]}=0\", f\"{COUNTED}={UNNAMED}\")", "f\"{COUNT[1]}=0\")"),
    ("GRUB's environment is read from the kernel's memory", PROG, "    read_afresh(GRUBENV)\n", ""),
    ("a wake-up with an update loaded is not looked at", PROG, "if STAGED.exists() and stopping():", "if STAGED.exists():"),
    ("a shutdown with an update loaded is taken for a wake-up", PROG, "if STAGED.exists() and stopping():\n        return 0", "if False:\n        return 0"),
    ("counts without a passing check", PROG, "    if not checked_now():\n        log(5, \"greenboot's check has not passed in this start (no note of `record` for it): the next",
     "    if False:\n        log(5, \"greenboot's check has not passed in this start (no note of `record` for it): the next"),
    ("the only version is counted", PROG, "    if other is None and default is True:", "    if False:"),
    ("the only version left stays counted in the session", PROG,
     "        if ours:\n            clear_trigger(True)                             # the other version was removed in this session", "        if False:\n            pass"),
    ("a version that passes stays a left one", PROG, "        edit_env(\"unset\", LEFT)                             # it passed greenboot's check now", "        pass"),
    ("a count may end in a left version", PROG, "    elif version(env.get(LEFT, \"\")) == other and default is True:", "    elif False:"),
    ("a count that would end in a left version goes on", PROG, "        if ours:\n            clear_trigger(True)\n        log(6, f\"the next starts are not counted: at the end",
     "        if False:\n            clear_trigger(True)\n        log(6, f\"the next starts are not counted: at the end"),
    ("greenboot's `fallback` for an update that is not written stays", PROG, "        edit_env(\"unset\", TRIGGER[1])                       # greenboot set it",
     "        pass                       # greenboot set it"),
    ("the count is written again at each shutdown", PROG, "    if all(env.get(k) == v for k, v in want.items()) and TRIGGER[1] not in env:", "    if False:"),
    # the unit
    ("the unit also runs after a failed check", UNIT, "Requisite=greenboot-success.target\n", ""),
    ("the unit is not ordered after a sleep", UNIT, "After=hibernate.target hybrid-sleep.target suspend-then-hibernate.target\n", ""),
    ("the unit runs once in a session", UNIT, "Type=oneshot\n", "Type=oneshot\nRemainAfterExit=yes\n"),
    ("the unit leaves /boot writable for all", UNIT, "PrivateMounts=yes\n", ""),
]


def main():
    chosen = [int(n) for n in sys.argv[1:]] or list(range(len(FAULTS)))
    files, alive = Path(tempfile.mkdtemp()) / "files", 0
    shutil.copytree(REPO / "image/files", files, symlinks=True)
    for n in chosen:
        name, path, old, new = FAULTS[n]
        text = (REPO / "image/files" / path).read_text()
        assert text.count(old) == 1, f"{n} {name}: found {text.count(old)} times"
        text = text.replace(old, new)
        if path == PROG:
            compile(text, path, "exec")
        (files / path).write_text(text)
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "-n", "3", *TESTS], cwd=REPO, capture_output=True, text=True,
                           env=os.environ | {"PYTHONPATH": "src", "TGOS_TEST_IMAGE_FILES": str(files)})
        failed = [ln.split(" - ")[0].split("::")[-1] for ln in r.stdout.splitlines() if ln.startswith("FAILED")]
        alive += not failed
        print(f"{n:2} {'found by ' + failed[0][:110] if failed else 'SURVIVES'} | {name}", flush=True)
        shutil.copy(REPO / "image/files" / path, files / path)
    print(f"{len(chosen)} faults, {alive} survive")


main()
