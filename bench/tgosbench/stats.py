"""Small, dependency-free statistics for the bench reports: summaries, relative deltas and Welch's t-test.

The p-value uses the Student-t CDF via the regularized incomplete beta function (continued fraction, Numerical
Recipes 6.4); accurate to ~1e-7, which is far beyond what n=3..10 benchmark samples justify. Reports must show
n, mean, standard deviation and coefficient of variation next to every delta so a reader can judge noise.
"""
from __future__ import annotations

import math


def summary(xs: list[float]) -> dict:
    v = [float(x) for x in xs if x is not None and not (isinstance(x, float) and math.isnan(x))]
    n = len(v)
    if n == 0:
        return {"n": 0}
    mean = sum(v) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in v) / (n - 1)) if n > 1 else 0.0
    return {"n": n, "mean": mean, "sd": sd, "cv_pct": (100 * sd / abs(mean)) if mean else None,
            "min": min(v), "max": max(v)}


def _betacf(a: float, b: float, x: float) -> float:
    qab, qap, qam = a + b, a + 1.0, a - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
    h = d
    for m in range(1, 300):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c
        c = c if abs(c) > 1e-300 else 1e-300
        h *= d * c
        aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > 1e-300 else 1e-300)
        c = 1.0 + aa / c
        c = c if abs(c) > 1e-300 else 1e-300
        de = d * c
        h *= de
        if abs(de - 1.0) < 3e-12:
            break
    return h


def betainc(a: float, b: float, x: float) -> float:
    """Regularized incomplete beta I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    lbt = math.lgamma(a + b) - math.lgamma(a) - math.lgamma(b) + a * math.log(x) + b * math.log(1 - x)
    bt = math.exp(lbt)
    if x < (a + 1) / (a + b + 2):
        return bt * _betacf(a, b, x) / a
    return 1.0 - bt * _betacf(b, a, 1 - x) / b


def t_two_sided_p(t: float, df: float) -> float:
    if df <= 0 or math.isnan(t):
        return float("nan")
    return betainc(df / 2.0, 0.5, df / (df + t * t))


def welch(a: list[float], b: list[float]) -> dict:
    """Welch's unequal-variance t-test of mean(b) vs mean(a). Returns t, df, p (two-sided)."""
    sa, sb = summary(a), summary(b)
    if sa.get("n", 0) < 2 or sb.get("n", 0) < 2:
        return {"t": None, "df": None, "p": None}
    va, vb = sa["sd"] ** 2 / sa["n"], sb["sd"] ** 2 / sb["n"]
    if va + vb == 0:
        return {"t": None, "df": None, "p": 1.0 if sa["mean"] == sb["mean"] else 0.0}
    t = (sb["mean"] - sa["mean"]) / math.sqrt(va + vb)
    df = (va + vb) ** 2 / ((va ** 2 / (sa["n"] - 1) if sa["n"] > 1 else 0) + (vb ** 2 / (sb["n"] - 1) if sb["n"] > 1 else 0))
    return {"t": t, "df": df, "p": t_two_sided_p(t, df)}


def compare(base: list[float], other: list[float], higher_is_better: bool = True) -> dict:
    """Relative change of `other` vs `base` (e.g. protected vs general), with noise context."""
    sa, sb = summary(base), summary(other)
    d: dict = {"base": sa, "other": sb}
    if sa.get("n") and sb.get("n") and sa["mean"]:
        delta = 100.0 * (sb["mean"] - sa["mean"]) / abs(sa["mean"])
        d["delta_pct"] = delta
        d["cost_pct"] = -delta if higher_is_better else delta   # positive = protected is worse
        w = welch(base, other)
        d.update({"t": w["t"], "df": w["df"], "p": w["p"]})
        noise = max(sa.get("cv_pct") or 0.0, sb.get("cv_pct") or 0.0)
        d["noise_cv_pct"] = noise
        d["verdict"] = ("no significant difference" if w["p"] is None or w["p"] >= 0.05 or abs(delta) < noise
                        else ("protected slower/worse" if d["cost_pct"] > 0 else "protected faster/better"))
    return d
