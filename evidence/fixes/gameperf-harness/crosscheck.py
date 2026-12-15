#!/usr/bin/env python3
"""Does the harness read a real MangoHud log the way MangoHud itself does, and where do the two differ on purpose?

The input is a real log of MangoHud 0.6.9.1 (vkcube drawn by Mesa's software renderer, 6 s, a cloud container) and the
summary file that MangoHud wrote with it. VIRTUAL, software-rendered: only the arithmetic is of interest.
usage: crosscheck.py > crosscheck.txt
"""
import csv
import lzma
import math
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "bench"))
from tgosbench import frames  # noqa: E402

text = lzma.open(HERE / "real-log" / "vkcube-0.6.9.1-full.csv.xz", "rt").read()
mh = next(csv.DictReader((HERE / "real-log" / "vkcube-0.6.9.1-full_summary.csv").read_text().splitlines()))
p = frames.parse_log(text)
m = frames.capture_summary(text)["metrics"]
ft, n = p["frametime_ms"], len(p["frametime_ms"])
rows = list(csv.DictReader(text.splitlines()[2:]))
fps_col = [float(r["fps"]) for r in rows]
worst = sorted(ft, reverse=True)


def mean_fps_of_worst(frac):
    k = math.ceil(n * frac)
    return sum(1000.0 / x for x in worst[:k]) / k


print("# log:", n, "frames; MangoHud's own summary:", dict(mh))
print(f"# frame times add up to {100 * m['coverage']:.3f} % of the log's wall-clock span (per frame: {m['per_frame_log']})")
print()
print(f"{'quantity':42} {'MangoHud summary':>17} {'recomputed':>11}  how it is recomputed")
print(f"{'Average FPS':42} {mh['Average FPS']:>17} {sum(fps_col) / n:11.1f}  mean of the fps column (a mean of rates)")
print(f"{'1% Min FPS':42} {mh['1% Min FPS']:>17} {mean_fps_of_worst(0.01):11.1f}  mean fps of the slowest ceil(1 % of frames)")
print(f"{'0.1% Min FPS':42} {mh['0.1% Min FPS']:>17} {mean_fps_of_worst(0.001):11.1f}  mean fps of the slowest ceil(0.1 % of frames)")
asc = sorted(1000.0 / x for x in ft)
print(f"{'97% Percentile FPS':42} {mh['97% Percentile FPS']:>17} {frames.percentile(asc, 97):11.1f}  97th percentile of fps (linear interpolation)")
print()
print("# what the harness reports instead (docs/game-performance-measurement.md section 2):")
print(f"{'avg_fps (frames / time)':42} {'':>17} {m['avg_fps']:11.1f}  MangoHud's average is {100 * (sum(fps_col) / n / m['avg_fps'] - 1):.1f} % higher")
print(f"{'fps_1pct_low (1000 / p99 frame time)':42} {'':>17} {m['fps_1pct_low']:11.1f}")
print(f"{'fps_1pct_low_mean (1000 / mean worst 1 %)':42} {'':>17} {m['fps_1pct_low_mean']:11.1f}  MangoHud's 1 % Min FPS is {100 * (mean_fps_of_worst(0.01) / m['fps_1pct_low_mean'] - 1):.1f} % higher")
print(f"{'fps_0_1pct_low (1000 / p99.9 frame time)':42} {'':>17} {m['fps_0_1pct_low']:11.1f}")
print(f"{'fps_0_1pct_low_mean (1000 / mean worst 0.1 %)':42} {'':>17} {m['fps_0_1pct_low_mean']:11.1f}")
