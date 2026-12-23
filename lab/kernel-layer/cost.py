#!/usr/bin/env python3
"""lab/kernel-layer/cost.py RESULTS.jsonl [seal|check|guard]: what the layer costs, from the "bench" runs of run.py. For each kind of work the middle of all runs with and without the layer, and the
difference in percent, run against run of the same round, with the range that holds 95 % of 10,000 draws of the rounds (bootstrap)."""
import json
import random
import statistics
import sys


def table(rows: list[dict], layer: str = "seal") -> list[tuple[str, float, float, float, float, float]]:
    runs = {(r["mode"], r["round"]): r["bench"] for r in rows if r["case"] == "bench" and r["end"] == "finished"}
    rounds = sorted({n for m, n in runs if ("none", n) in runs and (layer, n) in runs})
    draw, out = random.Random(1), []
    for work in runs[("none", rounds[0])]:
        middle = {m: [runs[m, n][work][1] for n in rounds] for m in ("none", layer)}
        change = [100 * (s / n - 1) for n, s in zip(middle["none"], middle[layer])]
        drawn = sorted(statistics.median(draw.choices(change, k=len(change))) for _ in range(10000))
        out.append((work, statistics.median(middle["none"]), statistics.median(middle[layer]), statistics.median(change), drawn[250], drawn[9749]))
    return out


if __name__ == "__main__":
    with open(sys.argv[1]) as f:
        rows = [json.loads(line) for line in f if line.startswith("{")]
    print("| Work | Without (ns) | With (ns) | Difference | 95 % range |\n|---|---|---|---|---|")
    for work, a, b, c, low, high in table(rows, *sys.argv[2:3]):
        print(f"| {work} | {a:,.0f} | {b:,.0f} | {c:+.1f} % | {low:+.1f} to {high:+.1f} % |")
