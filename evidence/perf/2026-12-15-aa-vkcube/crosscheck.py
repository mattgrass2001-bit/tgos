#!/usr/bin/python3 -I
"""Three readings of the same 12 runs (E-128): the harness's numbers (run.json), MangoHud 0.8.4's own summary
(mangohud_summary.csv) and, where the raw log is unpacked, a reading of the log written here without the harness's code.

Standard library only. Run it in this folder; unpack the logs first for the third column: `tar xJf raw-logs.tar.xz`.
The definitions (docs/game-performance-measurement.md section 2): average fps = 1000 / mean frame time; 1 % low =
1000 / the 99th percentile frame time, 0.1 % low = 1000 / the 99.9th, both with linear interpolation between ranks.
MangoHud's summary uses its own definitions; how close they come is what this shows, not that either is right.
"""
import csv
import glob
import json
import math
import os


def percentile(sorted_values, q):
    """Linear interpolation between closest ranks (the method of numpy's default and of bench/guest/latency.py)."""
    pos = (len(sorted_values) - 1) * q / 100.0
    lo, hi = math.floor(pos), math.ceil(pos)
    return sorted_values[lo] + (sorted_values[hi] - sorted_values[lo]) * (pos - lo)


def own_reading(path):
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    head = rows[2]                       # line 1: system names, line 2: system values, line 3: column names
    ft, el = head.index("frametime"), head.index("elapsed")
    frames = [float(r[ft]) for r in rows[3:] if len(r) == len(head)]
    elapsed = [float(r[el]) for r in rows[3:] if len(r) == len(head)]
    s = sorted(frames)
    span_ms = (elapsed[-1] - elapsed[0]) / 1e6
    return {"frames": len(frames), "avg_fps": 1000.0 / (sum(frames) / len(frames)),
            "low1": 1000.0 / percentile(s, 99.0), "low01": 1000.0 / percentile(s, 99.9),
            "coverage": sum(frames[1:]) / span_ms if span_ms > 0 else float("nan")}


def main():
    print("run        | harness: avg   1%low  0.1%low | MangoHud 0.8.4: Average  1% Min  0.1% Min | own reading: avg   1%low  0.1%low  coverage")
    worst = {"avg": 0.0, "low1": 0.0, "low01": 0.0, "own": 0.0}
    for run_json in sorted(glob.glob("A*/runs/run-*/run.json")):
        d = os.path.dirname(run_json)
        m = json.load(open(run_json))["metrics"]
        with open(os.path.join(d, "mangohud_summary.csv"), newline="") as f:
            mh = next(csv.DictReader(f))
        line = (f"{d.split('/')[0]:<3}{d.split('/')[2]:<8}| {m['avg_fps']:7.2f} {m['fps_1pct_low']:7.2f} {m['fps_0_1pct_low']:7.2f}"
                f" | {float(mh['Average FPS']):9.2f} {float(mh['1% Min FPS']):8.3f} {float(mh['0.1% Min FPS']):8.3f}")
        worst["avg"] = max(worst["avg"], abs(m["avg_fps"] - float(mh["Average FPS"])) / m["avg_fps"] * 100)
        worst["low1"] = max(worst["low1"], abs(m["fps_1pct_low"] - float(mh["1% Min FPS"])) / m["fps_1pct_low"] * 100)
        worst["low01"] = max(worst["low01"], abs(m["fps_0_1pct_low"] - float(mh["0.1% Min FPS"])) / m["fps_0_1pct_low"] * 100)
        log = os.path.join(d, "mangohud.csv")
        if os.path.exists(log):
            o = own_reading(log)
            line += f" | {o['avg_fps']:7.2f} {o['low1']:7.2f} {o['low01']:7.2f}  {o['coverage']:.5f}"
            for k, h in (("avg_fps", "avg_fps"), ("low1", "fps_1pct_low"), ("low01", "fps_0_1pct_low")):
                worst["own"] = max(worst["own"], abs(o[k] - m[h]) / m[h] * 100)
        else:
            line += " | (log not unpacked)"
        print(line)
    print(f"largest difference, harness against MangoHud's summary: average {worst['avg']:.3f} %, 1 % low {worst['low1']:.3f} %, "
          f"0.1 % low {worst['low01']:.3f} %")
    print(f"largest difference, harness against the own reading of the log: {worst['own']:.6f} %")


if __name__ == "__main__":
    main()
