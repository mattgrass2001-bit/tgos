#!/usr/bin/env python3
"""Do the tests of tgos-desktop-vram notice faults? Plants one fault at a time in a copy and runs tests/test_desktop_vram.py on it (E-445).

    python3 evidence/fixes/vram-full/service/mutate.py        from the repository's root; under a minute

Most of them are the independent reviewer's, who found that the first tests missed 18 of 38. Those marked + were added for what was written after the review.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

P, U, B = "image/files/usr/libexec/tgos/tgos-desktop-vram", "image/files/usr/lib/systemd/user/tgos-desktop-vram.service", "image/build/build.sh"
AFTER = "After=graphical-session.target dmemcg-booster-user.service"
FAULTS = [
    ("wrong root of the control groups", P, 'CGROUP = Path("/sys/fs/cgroup")', 'CGROUP = Path("/sys/fs/cgroup/unified")'),
    ("reads PID 1's group", P, 'OWN = Path("/proc/self/cgroup")', 'OWN = Path("/proc/1/cgroup")'),
    ("waits for ever", P, "if time.monotonic() > end:", "if False:"),
    ("waits longer than the unit allows", P, "WAIT = 60 ", "WAIT = 95 "),
    ("no pause while it waits", P, "time.sleep(1)", "time.sleep(0)"),
    ("every card must be protected by the boost", P, "while not (any(", "while not (all("),
    ("does not wait for session.slice/dmem.low", P, " and low.exists())", ")"),
    ("overwrites somebody else's value", P, "        if now.get(card):\n", "        if False:\n"),
    ("overwrites somebody else's value below the whole card", P, "        if now.get(card):\n", "        if now.get(card, 0) >= size:\n"),
    ("+ takes back what it did not write", P, "        written = dict.fromkeys(note().read_text().split())\n    except FileNotFoundError:\n        return 0\n",
     "        written = amounts(CGROUP / \"dmem.capacity\")\n    except FileNotFoundError:\n        return 0\n"),
    ("+ takes back a value that was changed since", P, "if now.get(card) == cards.get(card, 0) != 0:", "if True:"),
    ("+ the note comes after the write", P, '            with note().open("a") as f:\n                f.write(card + "\\n")\n            write(low, card, size)\n',
     '            write(low, card, size)\n            with note().open("w") as f:\n                f.write(card + "\\n")\n'),
    ("+ only the last card is noted", P, 'note().open("a")', 'note().open("w")'),
    ("+ a refused write is a traceback", P, "    except OSError as e:\n        raise fail(", "    except KeyError as e:\n        raise fail("),
    ("+ an unknown line is a traceback", P, 'if value == "max" or value.isdecimal():', "if True:"),
    ("+ `max` is not understood", P, 'if value == "max" or value.isdecimal():', "if value.isdecimal():"),
    ("+ works without its unit", P, '        raise fail("not started by its unit (no RUNTIME_DIRECTORY)")', '        folder = "/tmp"'),
    ("half the card", P, "write(low, card, size)", "write(low, card, size // 2)"),
    ("one byte", P, "write(low, card, size)", "write(low, card, 1)"),
    ("only the first card", P, "for card, size in cards.items():", "for card, size in list(cards.items())[:1]:"),
    ("only the first card goes back", P, "for card in written:", "for card in list(written)[:1]:"),
    ("no card's name in the line", P, 'f"{card} {value}\\n"', 'f"{value}\\n"'),
    ("= for the space", P, 'f"{card} {value}\\n"', 'f"{card}={value}\\n"'),
    ("no look after the write", P, "if amounts(low).get(card) != value:", "if False:"),
    ("writes to app.slice", P, 'low = base / "session.slice/dmem.low"\n    cards', 'low = base / "app.slice/dmem.low"\n    cards'),
    ("takes back from app.slice", P, 'low = base / "session.slice/dmem.low"\n    try', 'low = base / "app.slice/dmem.low"\n    try'),
    ("one level too deep", P, "parts[:i + 1]", "parts[:i + 2]"),
    ("no boost is a failure", P, "that the desktop lacks. Nothing changed.\")\n            return 0", "that the desktop lacks. Nothing changed.\")\n            return 1"),
    ("start and stop swapped", P, '(start if argv[1] == "start" else stop)', '(stop if argv[1] == "start" else start)'),
    ("another interpreter", P, "#!/usr/bin/python3 -I", "#!/usr/bin/python -I"),
    ("no interpreter", P, "#!/usr/bin/python3 -I\n", ""),
    ("no After= for the session", U, AFTER, "After=dmemcg-booster-user.service"),
    ("an ordering cycle", U, AFTER, AFTER + "\nBefore=graphical-session-pre.target"),
    ("needs the booster", U, AFTER, AFTER + "\nRequires=dmemcg-booster-user.service"),
    ("ends the session", U, "PartOf=graphical-session.target", "PartOf=graphical-session.target\nConflicts=graphical-session.target"),
    ("less time than the program waits", U, "TimeoutStartSec=90", "TimeoutStartSec=50"),
    ("starts again for ever", U, "TimeoutStartSec=90\n", "TimeoutStartSec=90\nTimeoutStopSec=infinity\nRestart=on-failure\n"),
    ("ends at once", U, "RemainAfterExit=yes", "RemainAfterExit=no"),
    ("the unit itself in session.slice", U, "RemainAfterExit=yes", "RemainAfterExit=yes\nSlice=session.slice"),
    ("the unit may not write", U, "RemainAfterExit=yes", "RemainAfterExit=yes\nProtectControlGroups=yes"),
    ("+ nothing goes back after a failed start", U, "\nExecStopPost=", "\nExecStop="),
    ("+ a logout while it waits is a failure", U, "SuccessExitStatus=SIGTERM\n", ""),
    ("+ no folder for the note", U, "RuntimeDirectory=tgos-desktop-vram\n", ""),
    ("the link is commented out", B, "ln -sfn ../tgos-desktop-vram.service /usr", "#ln -sfn ../tgos-desktop-vram.service /usr"),
    ("no syntax check", B, " /usr/libexec/tgos/tgos-desktop-vram; do", "; do"),
]
ROOT = Path.cwd()


def one(base: Path, number: int, fault) -> str:
    name, file, old, new = fault
    folder = base / str(number)
    for f in ("tests/test_desktop_vram.py", P, U, B):
        (folder / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / f, folder / f)
    text = (folder / file).read_text()
    if text.count(old) != 1:
        return f"NOT PLANTED ({text.count(old)} places) {name}"
    (folder / file).write_text(text.replace(old, new))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", "tests/test_desktop_vram.py"], cwd=folder,
                       env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}, capture_output=True, text=True, timeout=120)
    seen = [x.split("::")[1].split(" ")[0] for x in r.stdout.splitlines() if x.startswith(("FAILED", "ERROR"))]
    return f"{'noticed    ' if r.returncode == 1 else 'NOT NOTICED' if r.returncode == 0 else f'ERROR {r.returncode}'} {name}: {', '.join(seen)}"


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        clean = one(Path(t), 0, ("clean copy", P, "WAIT = 60 ", "WAIT = 60 "))
        if not clean.startswith("NOT NOTICED"):
            sys.exit("the tests fail without any fault: " + clean)
        with ThreadPoolExecutor(4) as ex:
            lines = list(ex.map(lambda x: one(Path(t), *x), enumerate(FAULTS, 1)))
    print("\n".join(lines))
    print(f"{sum(x.startswith('noticed') for x in lines)} of {len(lines)} noticed; the unchanged copy passes")
