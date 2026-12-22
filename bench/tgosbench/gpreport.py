"""Markdown for a group of runs and for a comparison of two groups, and the comparison itself.

The text says what was seen, at which level (PHYSICAL or VIRTUAL, software-rendered or not), and what it does not
show. It never says that a setting is good: it says whether the difference between two measured groups is larger than
their run-to-run noise.
"""
from __future__ import annotations

from pathlib import Path

from . import abtest, boottime, capture, setup_info
from .stats import summary

NOT_SHOWN = {
    "frames": [
        "Frame times of one scene on one machine. Another scene, another resolution or another driver can give "
        "another answer.",
        "Input latency (click to photon) is not frame time and is not measured here.",
        "Whether a hitch is a shader compile or something else (loading, streaming, garbage collection). The "
        "cold/warm comparison attributes the difference to first-use work, nothing more.",
        "MangoHud's overlay costs a little; it is in every number, so a comparison between two groups is fair, a "
        "comparison with a run without MangoHud is not.",
    ],
    "boot": [
        "The time from the power button to the desktop. systemd measures from the kernel's start (and the "
        "firmware and loader only where the boot loader reports them), so the wait for the person to pick a boot "
        "entry or type a password is not in it.",
        "Boots after an update or an installation are a different kind of boot; compare only boots of one kind.",
    ],
}


def fmt(x, nd: int = 2) -> str:
    if x is None:
        return "-"
    if isinstance(x, float):
        if abs(x) >= 1000:
            return f"{x:,.0f}"
        return f"{x:.{nd}f}"
    return str(x)


def level_line(level: dict | None, kind: str = "frames") -> str:
    if not level:
        return "**UNKNOWN**: the harness could not tell what kind of machine this is."
    s = f"**{level.get('level', 'UNKNOWN')}**"
    soft = bool(level.get("software_rendered")) and kind != "boot"      # a boot time does not depend on how pictures are drawn
    if soft:
        s += ", **software-rendered** (" + (level.get("software_rendered_reason") or "no graphics card found") + ")"
    note = {"PHYSICAL": "A real machine.", "VIRTUAL": "A virtual machine: says nothing about a player's PC.",
            "UNKNOWN": "The log was analysed away from the machine that made it, or the machine did not say."}[level.get("level", "UNKNOWN")]
    if soft:
        note += " The CPU drew the pictures, so the frame times describe the software renderer, not a GPU."
    return s + ". " + note


def display_path(path: str | Path) -> str:
    """A path as it may appear in a record: relative to the current folder when it is below it, else with the home
    folder removed. An absolute path of a home must not reach a public repository, and neither may a relative one that
    passes through it: run from / or /home, 'home/NAME/x' would name the person (E-128). So when the scrub changes the
    path but not the current folder, the relative form would carry what the scrub removes, and the scrubbed absolute
    path is written instead."""
    p = Path(path).resolve()
    cwd = Path.cwd().resolve()
    try:
        rel = p.relative_to(cwd)
    except ValueError:
        return setup_info.scrub(str(p))
    if setup_info.scrub(str(p)) != str(p) and setup_info.scrub(str(cwd)) == str(cwd):
        return setup_info.scrub(str(p))
    return setup_info.scrub(str(rel))


def _notes(r: dict) -> str:
    """The notes of a run in the table: the reason it was left out first, then what the harness warned about."""
    parts = ([f"**left out: {r['excluded_because']}**"] if not r.get("ok", True) else []) + list(r.get("warnings") or [])
    return "; ".join(parts)


def load_group(path: str | Path) -> dict:
    p = Path(path)
    meta = capture.read_json(p / "group.json")
    sm = capture.read_json(p / "summary.json") if (p / "summary.json").exists() else capture.summarize_group(p)
    meta = dict(meta, mangohud=sm.get("mangohud") or {})
    return {"dir": str(p), "meta": meta, "summary": sm, "runs": [r["metrics"] for r in sm["runs"] if r["ok"]],
            "excluded": [{"run": r["run"], "because": r.get("excluded_because")} for r in sm["runs"] if not r["ok"]]}


def render_group(path: str | Path) -> str:
    g = load_group(path)
    m, s = g["meta"], g["summary"]
    kind = m.get("kind", "frames")
    L = [f"# {m.get('name')} / {m.get('variant')}" + (f" ({m.get('phase')} cache)" if m.get("phase") else "") +
         (": boot time" if kind == "boot" else ": frame times"), ""]
    L += [level_line(s.get("level") or m.get("level"), kind), ""]
    d = m.get("design") or {}
    if kind == "frames":
        L += [f"- Scene: {m.get('scene')}",
              f"- Design: {s['n_ok']} of {d.get('runs_requested') or s['n_runs']} requested runs usable, "
              f"{d.get('seconds')} s each after {d.get('warmup')} s; shader cache: {d.get('cache_mode')}",
              f"- Memory cap: {d.get('memory_cap_how')} ({fmt(d.get('memory_cap_bytes'))} bytes)"]
        if d.get("fps_limit"):
            L.append(f"- Frame limiter set by the harness: {d['fps_limit']} fps")
        if m.get("removed_env"):
            L.append(f"- Removed from the game's environment: {', '.join(m['removed_env'])}")
    else:
        L += [f"- Boot kind: {(m.get('settings') or {}).get('boot_kind')}; {s['n_ok']} boots recorded"]
    if m.get("settings"):
        L.append("- Declared settings: " + ", ".join(f"{k}={v}" for k, v in sorted(m["settings"].items())))
    if m.get("env"):
        L.append("- Variables set for the game: " + ", ".join(f"{k}={v}" for k, v in sorted(m["env"].items())))
    L.append("")
    names = (["avg_fps", "fps_1pct_low", "fps_0_1pct_low", "p99_ms", "max_ms", "hitch_events_per_min", "time_lost_pct",
              "last_hitch_at_s", "mean_abs_delta_ms", "gpu_load_mean", "cpu_load_mean"] if kind == "frames" else
             ["total_s", "firmware_s", "loader_s", "kernel_s", "initrd_s", "userspace_s", "kernel_initrd_s", "target_reached_s"])
    L += ["## Result across runs", "", "| metric | n | mean | sd | cv % | min | max |", "|---|---|---|---|---|---|---|"]
    for k in names:
        a = s["across"].get(k)
        if a and a.get("n"):
            L.append(f"| {k} | {a['n']} | {fmt(a['mean'])} | {fmt(a['sd'])} | {fmt(a.get('cv_pct'), 1)} | {fmt(a['min'])} | {fmt(a['max'])} |")
    L.append("")
    L += ["## Runs", ""]
    if kind == "frames":
        L += ["| run | frames | avg fps | 1% low | hitch events | time lost % | cache files | notes |", "|---|---|---|---|---|---|---|---|"]
        for r in s["runs"]:
            x = r["metrics"]
            cu = r.get("cache_usage") or {}
            L.append(f"| {r['run']} | {fmt(x.get('n'))} | {fmt(x.get('avg_fps'), 1)} | {fmt(x.get('fps_1pct_low'), 1)} | "
                     f"{fmt(x.get('hitch_events'))} | {fmt(x.get('time_lost_pct'))} | {fmt(cu.get('files'))} | "
                     f"{_notes(r)} |")
    else:
        L += ["| boot | total s | userspace s | kernel+initrd s | notes |", "|---|---|---|---|---|"]
        for r in s["runs"]:
            x = r["metrics"]
            L.append(f"| {r['run']} | {fmt(x.get('total_s'), 1)} | {fmt(x.get('userspace_s'), 1)} | {fmt(x.get('kernel_initrd_s'), 1)} | "
                     f"{_notes(r)} |")
    L.append("")
    st = m.get("setup") or {}
    if st:
        L += ["## Setup (recorded by the harness)", ""]
        for k in ("os", "os_image_version", "kernel_release", "cmdline", "cmdline_sha256", "tgos_mode", "cpu_model", "cpu_threads",
                  "cpu_governor", "cpu_scaling_driver", "cpu_epp", "gpus", "mem_total_kib", "ambient_memory_limit_bytes",
                  "power_profile", "on_battery", "virtualization"):
            if k in st:
                L.append(f"- {k}: {st[k]}")
        L.append("")
    L += ["## What this does not show", ""] + [f"- {x}" for x in NOT_SHOWN.get(kind, [])] + [""]
    return "\n".join(L)


def write_group_report(path: str | Path) -> Path:
    p = Path(path) / "report.md"
    p.write_text(render_group(path), encoding="utf-8", newline="\n")
    return p


# ------------------------------------------------------------------------------------------------ comparison
def compare_dirs(a_dir: str, b_dir: str, *, vary: list[str], focus: str = "auto", min_runs: int = abtest.MIN_RUNS,
                 min_effect_pct: float = abtest.MIN_EFFECT_PCT, variable_text: str = "") -> dict:
    A, B = load_group(a_dir), load_group(b_dir)
    ka, kb = A["meta"].get("kind"), B["meta"].get("kind")
    if ka != kb:
        raise ValueError(f"cannot compare a {ka} group with a {kb} group")
    if focus == "auto":
        focus = "boot" if ka == "boot" else "frames"
    if focus == "stalls":
        ca, cb = str(A["meta"].get("design", {}).get("cache_mode")), str(B["meta"].get("design", {}).get("cache_mode"))
        if not ca.startswith("cold") or not cb.startswith("warm"):
            raise ValueError("`stalls` compares a cold-cache group (A) with a warm-cache group (B), in that order; "
                             f"A is {ca!r} and B is {cb!r}. Name them as in `compare A-cold B-warm` of a --cache cold+warm run")
        vary = list(vary) + ["design:cache_mode"]
        headline, info = abtest.STALL_HEADLINE, abtest.FRAME_INFO
    elif focus == "boot":
        headline, info = abtest.BOOT_HEADLINE, abtest.BOOT_INFO
    else:
        headline, info = abtest.FRAME_HEADLINE, abtest.FRAME_INFO
    res = abtest.compare_groups(A["runs"], B["runs"], headline, info, min_runs=min_runs, min_effect_pct=min_effect_pct)
    comp = abtest.comparable(A["meta"], B["meta"], vary)
    res.update({"focus": focus, "a": display_path(a_dir), "b": display_path(b_dir), "variable_text": variable_text, "comparable": comp,
                "excluded_a": A["excluded"], "excluded_b": B["excluded"],
                "interleaved": A["meta"]["design"].get("invocation") == B["meta"]["design"].get("invocation")
                and A["meta"]["design"].get("groups_in_invocation", 1) > 1,
                "level_a": A["summary"].get("level"), "level_b": B["summary"].get("level")})
    if not comp["ok"]:
        res["overall"] = "not comparable"
        for r in res["headline"].values():
            r["verdict"] = "not judged"
    if focus == "stalls":
        cold_files = [(r.get("cache_usage") or {}).get("files") for r in A["summary"]["runs"] if r["ok"]]
        res["cold_proven"] = bool(cold_files) and all((x or 0) > 0 for x in cold_files)
        res["cold_cache_files"] = cold_files
        res["cold_cache_bytes"] = [(r.get("cache_usage") or {}).get("bytes") for r in A["summary"]["runs"] if r["ok"]]
        if not res["cold_proven"] and res["overall"] not in ("not comparable",):
            res["overall"] = "cold not proven"
            for r in res["headline"].values():
                r["verdict"] = "not judged"
    return res


def render_compare(res: dict) -> str:
    foc = res["focus"]
    title = {"frames": "Frame times: A against B", "stalls": "Shader stalls: A (cold cache) against B (warm cache)",
             "boot": "Boot time: A against B"}[foc]
    L = [f"# {title}", "", f"- A: `{res['a']}`  ({res['n_a']} usable runs)", f"- B: `{res['b']}`  ({res['n_b']} usable runs)"]
    for side in ("a", "b"):
        for x in res.get(f"excluded_{side}") or []:
            L.append(f"- Left out of {side.upper()}: run {x['run']}, because {x['because']}.")
    if res.get("variable_text"):
        L.append(f"- Variable under test: {res['variable_text']}")
    c = res["comparable"]
    L.append("- Differences between A and B that were declared as the variable: " +
             (", ".join(f"`{k}`" for k in c["variable"]) if c["variable"] else "none"))
    if c["same_configuration"]:
        L.append("- **A and B have the same configuration**: this is a noise check (A/A), not a comparison of two settings.")
    if c["stray"]:
        L.append("- **NOT COMPARABLE.** These differ and were not declared as the variable (`--vary`): " +
                 ", ".join(f"`{k}`" for k in c["stray"]))
    if c["declared_but_equal"]:
        L.append("- Declared as the variable but equal in A and B: " + ", ".join(f"`{k}`" for k in c["declared_but_equal"]) +
                 ". If that is not what you meant to test, the groups are the same in that respect.")
    L.append("- A and B were run in one invocation, alternating: " + ("yes" if res["interleaved"] else
             "**no**: they were measured in separate sessions, so a slow drift (heat, background work, an update) can look "
             "like an effect. Repeat in the order B A A B and see whether the result holds."))
    kind = "boot" if foc == "boot" else "frames"
    L += ["", f"- Level of A: {level_line(res.get('level_a'), kind)}", f"- Level of B: {level_line(res.get('level_b'), kind)}", ""]
    if foc == "stalls":
        if res["cold_proven"]:
            L += ["- The harness's cache directories held files after each cold run "
                  f"({', '.join(str(x) for x in res['cold_cache_files'])} files, counted after the run, not when each was written). "
                  "That shows the stack used them; it does not show that no other cache (the game's own, Steam's) was warm.", ""]
        else:
            L += ["- **The cold runs are not shown to be cold.** The harness's cache directories stayed empty in at least one "
                  "run (files per run: " + ", ".join(str(x) for x in res["cold_cache_files"]) + "), so the game or the driver "
                  "did not use them. A difference between A and B cannot be put down to shader compiles. See the doc for what "
                  "to do (clear the game's own cache by hand and say so in `--setting`).", ""]
    L += [f"## Overall: **{res['overall']}**", ""]
    L += [f"Rule: a change counts only when both groups have at least {res['min_runs']} runs, p <= {res['alpha']:.4f} "
          f"(0.05 divided by the {len(res['headline'])} headline metrics), and the change of the mean is larger than the larger "
          f"run-to-run coefficient of variation and than {res['min_effect_pct']} %.", ""]
    L += ["| metric | A mean (sd, n) | B mean (sd, n) | change | p | verdict |", "|---|---|---|---|---|---|"]
    for key in ("headline", "info"):
        for name, r in res[key].items():
            a, b = r["a"], r["b"]
            if not a.get("n") and not b.get("n"):
                continue
            ch = "-" if r.get("delta_pct") is None else f"{r['delta_pct']:+.1f} %"
            p = "-" if r.get("p") is None else f"{r['p']:.4f}" + ("*" if r.get("p_method") == "sampled" else "")
            L.append(f"| {'**' if key == 'headline' else ''}{r['label']}{'**' if key == 'headline' else ''} | "
                     f"{fmt(a.get('mean'))} ({fmt(a.get('sd'))}, {a.get('n', 0)}) | {fmt(b.get('mean'))} ({fmt(b.get('sd'))}, {b.get('n', 0)}) | "
                     f"{ch} | {p} | {r['verdict']} |")
    L += ["", "Rows in bold are the headline metrics that decide the overall word; the others are shown without a verdict "
          "(their p-values are not corrected for the number of tests)."]
    if any(r.get("p_method") == "sampled" for key in ("headline", "info") for r in res[key].values()):
        L.append("A p-value marked * comes from 100,000 random relabellings (a fixed seed), not from every relabelling: "
                 "it has a sampling error of about 0.001 near 0.01.")
    L.append("")
    L += ["## What this does not show", ""] + [f"- {x}" for x in NOT_SHOWN["boot" if foc == "boot" else "frames"]] + [""]
    return "\n".join(L)
