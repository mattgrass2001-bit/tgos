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


print("| Scenario and setting | Rounds | Longest frame of the game, ms | The game lost, s | Of the game in the swap, MiB at most | Longest frame of the desktop, ms | Ended by the kernel |\n|---|---|---|---|---|---|---|")
for name, runs in rows.items():
    if not sys.argv[2:] or name in sys.argv[2:]:
        lost = [d for d in runs if "game_lost_s" not in d]
        ended = [k for d in runs for k in d["killed"] if not (d in lost and k == "frames")] + ["**the game**" for d in lost if "frames" in d["killed"]]
        silent = sum("frames" not in d["killed"] for d in lost)                                              # the VM ended before the game's stand-in could write its numbers
        print(f"| `{name}` | {len(runs)} | {three(runs, 'game_longest_ms')} | {three(runs, 'game_lost_s')} | {max(d['game_swapped_mib'] for d in runs)} | {three(runs, 'desk_longest_ms')} | "
              f"{', '.join(f'{k} {ended.count(k)}×' for k in sorted(set(ended))) or 'nobody'}{f' (no numbers from {silent} round)' if silent else ''} |")
