#!/usr/bin/python3 -I
"""The runs of bench/memshort as a table for README.md: table.py FILE.jsonl [SCENARIO.SETTING ...]. Longest frame and lost time of the game: least, middle and most of the rounds."""
import json
import statistics
import sys
from pathlib import Path

rows: dict = {}
for line in Path(sys.argv[1]).read_text().splitlines():
    d = json.loads(line)
    rows.setdefault(f"{d['scenario']}.{d['setting']}", []).append(d)


def three(runs: list, key: str) -> str:
    v = [d[key] for d in runs if key in d]                                                                     # a stand-in that was ended has no numbers
    return f"{min(v):g} / {statistics.median(v):g} / {max(v):g}" if v else "none"


print("| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Of the browser's video, ms | Ended by the kernel |\n|---|---|---|---|---|---|---|---|")
for name, every in rows.items():
    if not sys.argv[2:] or name in sys.argv[2:]:
        # the first runs of `pages` were not complete when somebody was ended before the browser came to its pages: that says enough
        runs = [d for d in every if d.get("complete", True) or d["killed"] and d["scenario"] == "pages" and d.get("program_ok", True)]
        silent = [d for d in runs if "game_lost_s" not in d and not {"frames", "game"} & set(d["killed"])]    # the VM ended before the game's stand-in could write its numbers
        # The first runs name the program, "frames", and only the missing numbers say that it was the game's.
        ended = ["**the game**" if k == "game" or k == "frames" and "game_lost_s" not in d else k for d in runs for k in d["killed"]]
        limited = [k for d in runs for k in d["killed"] if k in d.get("at_its_limit", [])]                     # the first runs do not say it
        remark = "".join(f"; not held, {word}, {n}×" for word in ("too large", "left open") if (n := sum(word in (d.get("let_go") or []) for d in runs)))
        rounds = f"{len(runs)}{f' (and {len(every) - len(runs)} that shows nothing)' if len(runs) < len(every) else ''}{f', {len(silent)} without numbers' if silent else ''}"
        print(f"| `{name}` | {rounds} | {three(runs, 'game_longest_ms')} | {three(runs, 'game_lost_s')} | {max((d['game_swapped_mib'] for d in runs), default='')} | {three(runs, 'desk_longest_ms')} | {three(runs, 'browser_longest_ms').replace('none', '')} | "
              f"{', '.join(f'{k} {ended.count(k)}×' + f' ({limited.count(k)} at a limit of its own)' * (k in limited) for k in sorted(set(ended))) or 'nobody'}{remark} |")
