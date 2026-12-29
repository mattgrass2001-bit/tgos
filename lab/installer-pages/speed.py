#!/usr/bin/env python3
"""How fast the installer answers a click and changes its page: from the main page to each page and back, in the installer that run.py started.

  speed.py NAME [--rounds 5] [--answer 200] [--gap 100]

For each page: milliseconds from the click until the first new picture is drawn, and the longest time between two pictures while the page fades in, the median and the worst of the rounds.
Ends with 1 when a median is above a limit. The drawing is done by the processor, without a graphics card, so a PC is faster. The first visit builds the page and is shown alone.
"""
from __future__ import annotations

import argparse
import json
import statistics
import sys

from run import Installer

PAGES = "KeyboardSpoke", "LangsupportSpoke", "DatetimeSpoke", "StorageSpoke", "NetworkSpoke", "PasswordSpoke", "UserSpoke"
ITS_OWN = {"StorageSpoke": 150}          # ms that Anaconda itself needs there: it reads the disks again when the page is left (177 ms without a look)
MEASURE = r"""
def one_change(do):
    clock, drawn = main().get_frame_clock(), []
    seen = clock.connect("after-paint", lambda *_: drawn.append(time.monotonic()))
    tick = main().add_tick_callback(lambda *_: True)
    stack = page().get_parent()
    was, begun = page(), time.monotonic()
    do()
    while time.monotonic() - begun < 3 and (page() is was or stack.get_transition_running() or len(drawn) < 3):
        Gtk.main_iteration_do(False)
    main().remove_tick_callback(tick)
    clock.disconnect(seen)
    drawn = [t for t in drawn if t > begun]
    return [round(1000 * (drawn[0] - begun)), round(1000 * max(b - a for a, b in zip(drawn, drawn[1:])))]


def round_trip(name):
    there = one_change(lambda: enter(name))
    settle(.4)
    back = one_change(lambda: press("Done"))
    leave()
    settle(.3)
    return there, back
"""


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("name")
    ap.add_argument("--rounds", type=int, default=5)
    ap.add_argument("--answer", type=int, default=200, help="milliseconds until the first new picture")
    ap.add_argument("--gap", type=int, default=100, help="milliseconds between two pictures")
    a = ap.parse_args(argv)
    one, slow = Installer(a.name), []
    one.do(MEASURE, helpers=True)
    one.do("press('Continue'); wait_for_hub()")
    one.do("enter('StorageSpoke'); pick('nvme0n1'); leave()")
    for page in PAGES:
        said = [one.do(f"print(json.dumps(round_trip('{page}')))") for _ in range(a.rounds + 1)]
        if wrong := [text for text in said if not text.startswith("[[")]:
            raise SystemExit(f"{page}: {wrong[0] or 'no answer'}")
        first, *rest = map(json.loads, said)
        for way, n in ("there", 0), ("back", 1):
            answers, gaps = ([r[n][k] for r in rest] for k in (0, 1))
            answer, gap = statistics.median(answers), statistics.median(gaps)
            bad = answer > a.answer + ITS_OWN.get(page, 0) or gap > a.gap
            slow += [page] * bad
            print(f"{page:18} {way:5}  answer {answer:5.0f} ms (worst {max(answers)}, first visit {first[n][0]})   longest gap {gap:5.0f} ms (worst {max(gaps)}, first visit {first[n][1]})" + ("   TOO SLOW" if bad else ""))
    return bool(slow)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
