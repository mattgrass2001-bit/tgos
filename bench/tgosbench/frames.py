"""MangoHud frame-time logs: read one, compute the numbers, and say when the log cannot be trusted.

A log with `log_interval=0` has one row per presented frame. `frametime` is that frame's time in milliseconds and
`elapsed` the time since the log started in nanoseconds, so for such a log `elapsed[i] - elapsed[i-1] == frametime[i]`
and the frame times add up to the wall-clock span. A log with `log_interval>0` has one row per sampling tick instead:
its percentiles describe the samples, not the frames. `coverage` below is how the harness tells the two apart.

Format facts were read in MangoHud's `src/logging.cpp` (master, 2026-12-15) and checked against a real log of
MangoHud 0.6.9.1 (`bench/tests/fixtures/gameperf/mangohud-0.6.9.1-vkcube.csv`). Columns are found by name, never
by position: the two versions have different columns. Everything here is standard library only.
"""
from __future__ import annotations

import math

# Words a reader needs to be able to check; they are also written into every summary.
DEFAULT_HITCH_FACTOR = 3.0      # a frame is a hitch when it takes at least this many times the median frame ...
DEFAULT_HITCH_FLOOR_MS = 20.0   # ... and at least this long (50 fps): shorter ones are not visible as a stall
DEFAULT_CLUSTER_GAP_S = 0.25    # hitch frames closer together than this belong to one event
COVERAGE_TOLERANCE = 0.03       # frame times must add up to the wall-clock span within 3 % for a per-frame log
MIN_FRAMES = 300                # fewer frames than this say nothing about 1 % lows

LOAD_COLUMNS = ("gpu_load", "cpu_load")


class LogError(ValueError):
    """The text is not a MangoHud frame-time log."""


# ------------------------------------------------------------------------------------------------ parsing
def _num(text: str):
    try:
        v = float(text)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def parse_log(text: str) -> dict:
    """Parse a MangoHud log. Returns frametime_ms, elapsed_ms (empty when the log has no `elapsed`), load series,
    the system line, the number of rows that were dropped and why. Raises LogError when there is no frame-time
    header."""
    lines = text.lstrip("﻿").splitlines()
    head_i = None
    for i, ln in enumerate(lines):
        cols = [c.strip().lower() for c in ln.split(",")]
        if "frametime" in cols and "fps" in cols:
            head_i = i
            break
    if head_i is None:
        raise LogError("no header line with 'fps' and 'frametime': this is not a MangoHud frame-time log")
    cols = [c.strip().lower() for c in lines[head_i].split(",")]
    ix = {c: i for i, c in enumerate(cols)}

    system: dict = {}
    version = None
    for i in range(head_i):
        if lines[i].strip() == "v1" and i + 1 < head_i:
            version = lines[i + 1].strip()
        keys = [c.strip().lower() for c in lines[i].split(",")]
        if i + 1 < head_i and keys[:2] == ["os", "cpu"]:
            vals = lines[i + 1].split(",")
            if len(vals) == len(keys):
                system = {k: v.strip() for k, v in zip(keys, vals)}
            else:                      # MangoHud does not quote: a name with a comma shifts the fields
                system = {}
            system["raw_line"] = lines[i + 1].strip()
    if version:
        system["mangohud_version"] = version

    ft: list[float] = []
    el: list[float] = []
    series: dict[str, list[float]] = {c: [] for c in LOAD_COLUMNS if c in ix}
    bad = {"short_row": 0, "not_a_number": 0, "frametime_not_positive": 0}
    have_el = "elapsed" in ix
    for ln in lines[head_i + 1:]:
        if not ln.strip():
            continue
        f = ln.split(",")
        if len(f) < len(cols):
            bad["short_row"] += 1
            continue
        t = _num(f[ix["frametime"]])
        e = _num(f[ix["elapsed"]]) if have_el else None
        if t is None or (have_el and e is None):
            bad["not_a_number"] += 1
            continue
        if t <= 0:
            bad["frametime_not_positive"] += 1
            continue
        ft.append(t)
        if have_el:
            el.append(e / 1e6)         # ns -> ms
        for c in series:
            v = _num(f[ix[c]])
            series[c].append(v if v is not None else float("nan"))
    return {"columns": cols, "system": system, "frametime_ms": ft, "elapsed_ms": el, "series": series,
            "rows_dropped": {k: v for k, v in bad.items() if v}}


# ------------------------------------------------------------------------------------------------ statistics
def percentile(sorted_vals: list[float], p: float) -> float:
    """Linear interpolation between closest ranks (the same rule as bench/guest/latency.py)."""
    if not sorted_vals:
        return float("nan")
    k = (len(sorted_vals) - 1) * p / 100.0
    lo, hi = math.floor(k), math.ceil(k)
    return sorted_vals[lo] if lo == hi else sorted_vals[lo] + (sorted_vals[hi] - sorted_vals[lo]) * (k - lo)


def _mean_worst(desc: list[float], fraction: float) -> float:
    """Mean of the slowest `fraction` of frames (at least one frame). `desc` is sorted slowest first."""
    k = max(1, math.ceil(len(desc) * fraction))
    return sum(desc[:k]) / k


def hitch_events(ft: list[float], median: float, factor: float, floor_ms: float, gap_s: float) -> list[dict]:
    """Frames that take >= factor x median and >= floor_ms, merged into events when closer than gap_s."""
    threshold = max(factor * median, floor_ms)
    events: list[dict] = []
    t = 0.0                                   # start time of the current frame in ms (sum of the frame times)
    last_end = None
    for x in ft:
        if x >= threshold:
            if events and last_end is not None and (t - last_end) <= gap_s * 1000.0:
                ev = events[-1]
                ev["frames"] += 1
                ev["longest_ms"] = max(ev["longest_ms"], x)
                ev["lost_ms"] += x - median
                ev["end_s"] = (t + x) / 1000.0
            else:
                events.append({"at_s": t / 1000.0, "end_s": (t + x) / 1000.0, "frames": 1, "longest_ms": x,
                               "lost_ms": x - median})
            last_end = t + x
        t += x
    return events


def frame_metrics(ft: list[float], elapsed_ms: list[float] | None = None, *, trim_start_s: float = 0.0,
                  hitch_factor: float = DEFAULT_HITCH_FACTOR, hitch_floor_ms: float = DEFAULT_HITCH_FLOOR_MS,
                  cluster_gap_s: float = DEFAULT_CLUSTER_GAP_S) -> dict:
    """The numbers for one capture, plus `warnings` for everything that makes them less reliable."""
    warnings: list[str] = []
    ft = list(ft)
    el = list(elapsed_ms or [])
    if trim_start_s > 0 and ft:
        acc, cut = 0.0, len(ft)
        for i, x in enumerate(ft):
            if acc >= trim_start_s * 1000.0:
                cut = i
                break
            acc += x
        had_elapsed = len(el) == len(ft)
        ft = ft[cut:]
        el = el[cut:] if had_elapsed else []
    n = len(ft)
    if n == 0:
        return {"n": 0, "warnings": ["no frames"]}
    total_ms = sum(ft)
    asc = sorted(ft)
    desc = asc[::-1]
    med = percentile(asc, 50)
    mean = total_ms / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in ft) / (n - 1)) if n > 1 else 0.0
    p99, p999 = percentile(asc, 99), percentile(asc, 99.9)
    m: dict = {
        "n": n, "duration_s": round(total_ms / 1000.0, 3),
        "avg_fps": 1000.0 * n / total_ms,
        "mean_ms": mean, "median_ms": med, "stdev_ms": sd,
        "p95_ms": percentile(asc, 95), "p99_ms": p99, "p99_9_ms": p999, "max_ms": asc[-1],
        "fps_1pct_low": 1000.0 / p99, "fps_0_1pct_low": 1000.0 / p999,
        "fps_1pct_low_mean": 1000.0 / _mean_worst(desc, 0.01), "fps_0_1pct_low_mean": 1000.0 / _mean_worst(desc, 0.001),
        "mean_abs_delta_ms": (sum(abs(ft[i] - ft[i - 1]) for i in range(1, n)) / (n - 1)) if n > 1 else 0.0,
        "frames_over_33ms": sum(1 for x in ft if x > 33.34), "frames_over_50ms": sum(1 for x in ft if x > 50.0),
        "frames_over_100ms": sum(1 for x in ft if x > 100.0),
    }
    events = hitch_events(ft, med, hitch_factor, hitch_floor_ms, cluster_gap_s)
    minutes = total_ms / 60000.0
    lost = sum(e["lost_ms"] for e in events)
    m["hitch_rule"] = {"factor": hitch_factor, "floor_ms": hitch_floor_ms, "cluster_gap_s": cluster_gap_s,
                       "threshold_ms": max(hitch_factor * med, hitch_floor_ms)}
    m["hitch_frames"] = sum(e["frames"] for e in events)
    m["hitch_events"] = len(events)
    m["hitch_events_per_min"] = len(events) / minutes if minutes else 0.0
    m["time_lost_pct"] = 100.0 * lost / total_ms
    m["last_hitch_at_s"] = events[-1]["at_s"] if events else 0.0   # 0 = no hitch at all
    m["worst_hitches"] = [{k: (round(v, 3) if isinstance(v, float) else v) for k, v in e.items()}
                          for e in sorted(events, key=lambda e: -e["longest_ms"])[:10]]
    # integrity: do the frame times add up to the wall-clock span of the log?
    if len(el) == n and n > 1:
        span = el[-1] - el[0]
        cov = (total_ms - ft[0]) / span if span > 0 else None
        m["coverage"] = cov
        m["per_frame_log"] = cov is not None and abs(cov - 1.0) <= COVERAGE_TOLERANCE
        if not m["per_frame_log"]:
            shown = "unknown" if cov is None else f"{100 * cov:.0f} %"
            warnings.append(f"the frame times add up to {shown} of the log's wall-clock span, so this is not a "
                            "per-frame log (was log_interval above 0?): the percentiles describe samples, not frames")
    else:
        m["coverage"] = None
        m["per_frame_log"] = None
        warnings.append("the log has no usable 'elapsed' column or only one row: cannot check that it holds every frame")
    if n < MIN_FRAMES:
        warnings.append(f"only {n} frames: too few for a 1 % low (need at least {MIN_FRAMES})")
    if m["max_ms"] > 1000.0:
        warnings.append(f"one frame took {m['max_ms']:.0f} ms (a loading screen or a freeze): check the scene")
    m["warnings"] = warnings
    return m


def load_means(series: dict[str, list[float]]) -> dict:
    out = {}
    for k, v in series.items():
        good = [x for x in v if not math.isnan(x)]
        if good:
            out[k + "_mean"] = sum(good) / len(good)
    return out


def capture_summary(text: str, **kw) -> dict:
    """parse_log + frame_metrics + load means in one dictionary (what a run folder stores)."""
    p = parse_log(text)
    m = frame_metrics(p["frametime_ms"], p["elapsed_ms"], **kw)
    m.update(load_means(p["series"]))
    if p["rows_dropped"]:
        m["rows_dropped"] = p["rows_dropped"]
        m["warnings"].append(f"rows dropped while reading: {p['rows_dropped']}")
    return {"system_line": p["system"], "metrics": m}
