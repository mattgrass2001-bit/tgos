"""Compare two groups of repeated runs (A = before, B = after) and say what the numbers allow.

The test is an exact permutation test on the difference of the means: it makes no assumption about the shape of
the data, which matters here because hitch counts are small, skewed integers and a benchmark has 5 to 10 runs.
With n runs in each group the smallest possible two-sided p is 2 / C(2n, n): 0.0079 for n = 5 and 0.029 for n = 4,
so a group of four runs can never pass the corrected threshold below, and `min_runs` defaults to 5 for that reason.

A change is only called better or worse when ALL of these hold: both groups have at least `min_runs` runs;
p <= alpha, where alpha is 0.05 divided by the number of headline metrics (Bonferroni: four metrics tested at 0.05
would show a false difference in about 1 of 5 comparisons of identical setups); and the change of the mean is larger
than the larger run-to-run coefficient of variation of the two groups and larger than `min_effect_pct`.
"""
from __future__ import annotations

import itertools
import math
import random

from .stats import summary

# (metric, higher_is_better, label)
FRAME_HEADLINE = [("avg_fps", True, "average fps"), ("fps_1pct_low", True, "1 % low fps"),
                  ("hitch_events_per_min", False, "hitches per minute"), ("time_lost_pct", False, "time lost to hitches, %")]
FRAME_INFO = [("fps_0_1pct_low", True, "0.1 % low fps"), ("fps_1pct_low_mean", True, "1 % low fps (mean of worst 1 %)"),
              ("p99_ms", False, "p99 frame time, ms"), ("max_ms", False, "slowest frame, ms"),
              ("mean_abs_delta_ms", False, "frame-to-frame change, ms"), ("gpu_load_mean", None, "GPU load, % (MangoHud)"),
              ("cpu_load_mean", None, "CPU load, % (MangoHud)")]
STALL_HEADLINE = [("hitch_events_per_min", False, "hitches per minute"), ("time_lost_pct", False, "time lost to hitches, %"),
                  ("last_hitch_at_s", False, "second of the last hitch")]
BOOT_HEADLINE = [("kernel_initrd_s", False, "kernel + initrd, s"), ("userspace_s", False, "userspace, s"),
                 ("target_reached_s", False, "userspace until the target, s")]
BOOT_INFO = [("total_s", False, "total as systemd reports it, s"), ("firmware_s", False, "firmware, s"),
             ("loader_s", False, "loader, s")]

MIN_RUNS = 5
MIN_EFFECT_PCT = 2.0
MAX_EXACT = 200_000
MC_DRAWS = 100_000
MC_SEED = 20261215


def perm_p(a: list[float], b: list[float], *, max_exact: int = MAX_EXACT, draws: int = MC_DRAWS,
           seed: int = MC_SEED) -> float | None:
    """Two-sided permutation p of |mean(b) - mean(a)|. Exact when C(n+m, n) <= max_exact, else `draws` random
    relabellings with a fixed seed (the p then counts the observed split as one of the draws)."""
    n, m = len(a), len(b)
    if n < 2 or m < 2:
        return None
    pool = list(a) + list(b)
    tot = sum(pool)
    obs = abs(sum(b) / m - sum(a) / n)
    eps = 1e-12 * max(1.0, abs(tot))
    if math.comb(n + m, n) <= max_exact:
        hit = total = 0
        for idx in itertools.combinations(range(n + m), n):
            sa = sum(pool[i] for i in idx)
            d = abs((tot - sa) / m - sa / n)
            total += 1
            if d >= obs - eps:
                hit += 1
        return hit / total
    rng = random.Random(seed)
    hit = 1
    for _ in range(draws):
        sa = sum(rng.sample(pool, n))
        if abs((tot - sa) / m - sa / n) >= obs - eps:
            hit += 1
    return hit / (draws + 1)


def compare_metric(a: list[float], b: list[float], higher_is_better: bool | None, *, alpha: float,
                   min_runs: int = MIN_RUNS, min_effect_pct: float = MIN_EFFECT_PCT) -> dict:
    """One metric, A against B. `higher_is_better` None = shown, never judged."""
    a = [float(x) for x in a if x is not None and not math.isnan(x)]
    b = [float(x) for x in b if x is not None and not math.isnan(x)]
    sa, sb = summary(a), summary(b)
    d: dict = {"a": sa, "b": sb, "alpha": alpha}
    if not sa["n"] or not sb["n"]:
        d.update(verdict="no data", p=None, delta_pct=None)
        return d
    delta = sb["mean"] - sa["mean"]
    d["delta"] = delta
    d["delta_pct"] = 100.0 * delta / abs(sa["mean"]) if sa["mean"] else None
    d["p"] = perm_p(a, b)
    d["p_method"] = "exact" if math.comb(len(a) + len(b), len(a)) <= MAX_EXACT else "sampled"
    if higher_is_better is None:
        d["verdict"] = "shown only"
        return d
    if sa["n"] < min_runs or sb["n"] < min_runs:
        d["verdict"] = f"too few runs ({sa['n']} and {sb['n']}; need {min_runs} each)"
        return d
    if delta == 0 or d["p"] is None or d["p"] > alpha:
        d["verdict"] = "no difference found"
        return d
    if sa["mean"]:
        noise = max(sa["cv_pct"] or 0.0, sb["cv_pct"] or 0.0, min_effect_pct)
        d["noise_cv_pct"] = noise
        if abs(d["delta_pct"]) <= noise:
            d["verdict"] = "no difference found (smaller than the run-to-run noise)"
            return d
    better = (delta > 0) == bool(higher_is_better)
    d["verdict"] = "better" if better else "worse"
    return d


def compare_groups(a_runs: list[dict], b_runs: list[dict], headline=FRAME_HEADLINE, info=(), *,
                   min_runs: int = MIN_RUNS, min_effect_pct: float = MIN_EFFECT_PCT) -> dict:
    """`a_runs` and `b_runs` are lists of per-run metric dictionaries. Returns every metric and one overall word."""
    alpha = 0.05 / len(headline)
    out: dict = {"alpha": alpha, "min_runs": min_runs, "min_effect_pct": min_effect_pct, "n_a": len(a_runs),
                 "n_b": len(b_runs), "headline": {}, "info": {}}
    for name, hib, label in headline:
        r = compare_metric([x.get(name) for x in a_runs], [x.get(name) for x in b_runs], hib, alpha=alpha,
                           min_runs=min_runs, min_effect_pct=min_effect_pct)
        r["label"] = label
        out["headline"][name] = r
    for name, hib, label in info:
        r = compare_metric([x.get(name) for x in a_runs], [x.get(name) for x in b_runs], None, alpha=alpha,
                           min_runs=min_runs, min_effect_pct=min_effect_pct)
        r["label"] = label
        out["info"][name] = r
    v = [r["verdict"] for r in out["headline"].values()]
    if any(x.startswith("too few") for x in v):
        out["overall"] = "too few runs"
    elif any(x == "no data" for x in v):
        out["overall"] = "no data"
    elif "better" in v and "worse" in v:
        out["overall"] = "mixed"
    elif "better" in v:
        out["overall"] = "better"
    elif "worse" in v:
        out["overall"] = "worse"
    else:
        out["overall"] = "no difference found"
    return out


# ------------------------------------------------------------------------------------------------ comparability
def flatten_setup(group: dict) -> dict:
    """The facts of a group that must be equal for a comparison to mean anything, as flat `kind:name` keys."""
    flat: dict = {}
    for k, v in (group.get("design") or {}).items():
        flat[f"design:{k}"] = v
    for k, v in (group.get("settings") or {}).items():
        flat[f"setting:{k}"] = v
    for k, v in (group.get("env") or {}).items():
        flat[f"env:{k}"] = v
    for k, v in (group.get("inherited_env") or {}).items():
        flat[f"inherited_env:{k}"] = v
    for k, v in (group.get("setup") or {}).items():
        flat[f"setup:{k}"] = v
    for k, v in (group.get("mangohud") or {}).items():          # what MangoHud's own system line says (driver, GPU, version)
        flat[f"mangohud:{k}"] = v
    flat["scene"] = group.get("scene")
    flat["kind"] = group.get("kind")
    flat["phase"] = group.get("phase")
    flat["command"] = list(group.get("command") or [])
    flat["removed_env"] = list(group.get("removed_env") or [])
    return flat


# Facts that are different on every run or only describe it: never part of the comparison.
IGNORED = {"design:runs_requested", "design:invocation", "design:groups_in_invocation", "setup:loadavg_1m",
           "setup:mem_available_kib"}


def differences(ga: dict, gb: dict) -> list[str]:
    fa, fb = flatten_setup(ga), flatten_setup(gb)
    return sorted(k for k in set(fa) | set(fb) if k not in IGNORED and fa.get(k) != fb.get(k))


def comparable(ga: dict, gb: dict, vary: list[str]) -> dict:
    """Which facts differ, which of those the person declared as the variable under test, and what is left over.
    A prefix such as `env:` in `vary` allows every key that starts with it."""
    diff = differences(ga, gb)
    same = not diff
    if not ga.get("setup") or not gb.get("setup"):
        # logs analysed away from the machine: nothing says what the machine was. The person must say that they know.
        diff = sorted(set(diff) | {"setup:unrecorded"})

    def declared(k: str) -> bool:
        return any(k == v or (v.endswith(":") and k.startswith(v)) for v in vary)

    allowed = [k for k in diff if declared(k)]
    stray = [k for k in diff if not declared(k)]
    unused = [v for v in vary if not any(k == v or (v.endswith(":") and k.startswith(v)) for k in diff)]
    return {"ok": not stray, "variable": allowed, "stray": stray, "declared_but_equal": unused,
            "same_configuration": same}
