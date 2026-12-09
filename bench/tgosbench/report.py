"""Render a bench results document (results.json) as Markdown.

usage: python3 -m tgosbench.report results.json > report.md      (from bench/)
"""
from __future__ import annotations

import json
import math
import sys

from .stats import compare, summary

MODES = ("general", "protected")


def f(x, nd=1, unit=""):
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "n/a"
    if isinstance(x, (int, float)):
        return f"{x:,.{nd}f}{unit}"
    return str(x)


def ms(s: dict, nd=1, unit="") -> str:
    """mean ± sd (n=..)"""
    if not s or not s.get("n"):
        return "n/a"
    if s["n"] == 1:
        return f"{f(s['mean'], nd)}{unit} (n=1)"
    return f"{f(s['mean'], nd)} ± {f(s['sd'], nd)}{unit} (n={s['n']}, CV {f(s.get('cv_pct'), 1)}%)"


def measured_mode(res) -> str | None:
    """Boot mode a result was really measured in: every guest script records the measured tgos.mode= marker."""
    if not isinstance(res, dict):
        return None
    for path in (("boot",), ("root", "boot"), ("user", "boot")):
        d = res
        for k in path:
            d = d.get(k) if isinstance(d, dict) else None
        if isinstance(d, dict) and d.get("mode"):
            return d["mode"]
    runs = res.get("runs")
    if isinstance(runs, list) and runs and isinstance(runs[0], dict):
        return measured_mode(runs[0])
    return None


def per_mode_results(A: dict) -> tuple[dict, list[str]]:
    """{mode: result} for per-mode results measured in the mode they are filed under, plus notes for the rest.
    A result measured in another mode is never shown under the requested mode's name."""
    good, notes = {}, []
    for mode in MODES:
        res = A.get(mode)
        if not res:
            continue
        if "error" in res and not [k for k in res if k != "error" and not k.startswith("_")]:
            notes.append(f"- {mode}: not measured - {res['error']}")
            continue
        got = measured_mode(res)
        if got is not None and got != mode:
            notes.append(f"- **{mode}: INVALID - measured in {got} mode** (the requested boot mode did not take "
                         "effect); results omitted")
            continue
        good[mode] = res
    return good, notes


def perf_mode(r: dict) -> str | None:
    """Mode a perf run was measured in (marker recorded by perf_suite.py / bootinfo.py in that boot)."""
    for src in (r.get("suite"), r.get("bootinfo")):
        m = ((src or {}).get("boot") or {}).get("mode") if isinstance(src, dict) else None
        if m:
            return m
    return None


def banner(doc: dict) -> list[str]:
    si = ((doc.get("areas") or {}).get("sysinfo") or {}).get("initial") or {}
    hc = si.get("hardware_class", "UNKNOWN")
    out = []
    if doc.get("aborted"):
        out += [f"> **RUN ABORTED:** {doc['aborted']}", ""]
    if hc != "PHYSICAL":
        out += [f"> **{hc} HARDWARE ({si.get('virtualization', '?')}).** Firmware (OVMF), TPM (swtpm), IOMMU (QEMU "
                "intel-iommu, caching mode) and GPU (none: Mesa lavapipe/llvmpipe render on the CPU) are virtual or "
                "emulated. Results validate the software paths and the harness; they are **not** performance claims "
                "about physical hardware, and emulated-IOMMU overheads are far larger than on real IOMMUs.", ""]
    return out


def sec_sysinfo(doc):
    si = (doc["areas"].get("sysinfo") or {})
    ini = si.get("initial") or {}
    osr = ini.get("os_release") or {}
    rows = [("Target", f"{doc['target'].get('spec')} ({doc['target'].get('kind')})"),
            ("Hardware class", f"{ini.get('hardware_class')} (systemd-detect-virt: {ini.get('virtualization')})"),
            ("OS", f"{osr.get('NAME', '?')} {osr.get('VERSION', '')}"), ("Kernel", ini.get("kernel")),
            ("CPU", f"{ini.get('cpu_model')} x {ini.get('cpus')} vCPU/CPU"),
            ("Memory", f"{f((ini.get('mem_total_kib') or 0) / 1024, 0)} MiB"),
            ("GPU (PCI display)", ", ".join(f"{g.get('vendor')}:{g.get('device')} ({g.get('driver')})" for g in ini.get("gpus") or []) or "none"),
            ("Secure Boot", ini.get("secure_boot")), ("Mode backend", si.get("mode_backend")),
            ("Modes measured", ", ".join(doc["target"].get("modes") or []))]
    prov = si.get("provision") or {}
    if prov.get("tools_missing"):
        rows.append(("Bench tools missing", ", ".join(prov["tools_missing"])))
    out = ["## Machine under test", "", "| | |", "|---|---|"] + [f"| {k} | {v} |" for k, v in rows] + [""]
    return out


def sec_boot(doc):
    A = doc["areas"].get("boot") or {}
    boots = A.get("boots") or []
    if not boots:
        return ["## Boot reliability", "", A.get("skipped", "not run"), ""]
    out = ["## Boot reliability", "",
           "Each boot: one-shot selection of the mode (GRUB `next_entry`), reboot (first boot of each mode a cold power "
           "cycle when enabled), wait for SSH, `systemctl is-system-running --wait`, check the measured mode marker, "
           "scan the serial console and the kernel log.", "",
           "| Mode | Boots | Reached SSH | Correct mode | State running | Clean | Wall time reboot->SSH (s) | systemd kernel (s) | initrd (s) | userspace (s) |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    timing: dict = {}
    for mode in MODES:
        bs = [b for b in boots if b.get("want") == mode]
        if not bs:
            continue
        up = [b for b in bs if b.get("ok")]
        mok = [b for b in up if b.get("mode_ok")]
        run = [b for b in up if b.get("state") == "running"]
        clean = [b for b in up if b.get("clean")]
        # timings only from boots that really were in this mode; wall time from warm reboots only (a cold boot
        # adds QEMU start + firmware init)
        sa = [((b.get("bootinfo") or {}).get("systemd_analyze") or {}) for b in mok]
        t = timing[mode] = {"wall_warm_s": [b.get("ssh_up_after_s") for b in mok if not b.get("cold")]}
        for k in ("kernel_s", "initrd_s", "userspace_s"):
            t[k] = [s.get(k) for s in sa if s.get(k) is not None]
        out.append(f"| {mode} | {len(bs)} | {len(up)}/{len(bs)} ({100 * len(up) / len(bs):.0f}%) | {len(mok)}/{len(bs)} | "
                   f"{len(run)}/{len(bs)} | {len(clean)}/{len(bs)} | {ms(summary(t['wall_warm_s']), 1)} | "
                   f"{ms(summary(t['kernel_s']), 2)} | {ms(summary(t['initrd_s']), 2)} | {ms(summary(t['userspace_s']), 2)} |")
    out.append("")
    if len(timing) == 2:
        out += ["Boot time, protected relative to general (correct-mode boots only; Welch's t-test):", "",
                "| Phase | delta | p | verdict |", "|---|---|---|---|"]
        for k, label in (("wall_warm_s", "reboot -> SSH (warm)"), ("kernel_s", "kernel"), ("initrd_s", "initrd"),
                         ("userspace_s", "userspace")):
            c = compare(timing["general"][k], timing["protected"][k], higher_is_better=False)
            out.append(f"| {label} | {f(c.get('delta_pct'), 2, '%')} | {f(c.get('p'), 3)} | {c.get('verdict', 'n/a')} |")
        out.append("")
    probs = []
    for b in boots:
        bi = b.get("bootinfo") or {}
        issues = []
        if not b.get("ok"):
            issues.append("did not come back")
        if b.get("ok") and not b.get("mode_ok"):
            issues.append(f"wrong mode ({(bi.get('boot') or {}).get('mode')})")
        if bi.get("system_state") not in (None, "running"):
            issues.append(f"state {bi.get('system_state')} failed units {bi.get('failed_units')}")
        if bi.get("kernel_log_scan"):
            issues.append("kernel log: " + ", ".join(bi["kernel_log_scan"]))
        if (b.get("serial_scan") or {}).get("bad"):
            issues.append("serial: " + ", ".join(b["serial_scan"]["bad"]))
        if issues:
            probs.append(f"- cycle {b.get('cycle')} {b.get('want')}{' (cold)' if b.get('cold') else ''}: "
                         + "; ".join(issues) + (f" (serial log: `{b.get('serial_file')}`)" if b.get("serial_file") else ""))
    out += (["Findings:", ""] + probs + [""]) if probs else ["No boot failures, wrong-mode boots or error signatures.", ""]
    out += sec_memory(doc)
    return out


def memory_samples(doc) -> list[tuple[str, dict]]:
    """(mode, bootinfo) for every boot that has a post-boot snapshot: boot-area boots and perf-area boots."""
    res = []
    for b in ((doc["areas"].get("boot") or {}).get("boots") or []):
        if b.get("ok") and b.get("bootinfo") and b.get("mode_ok"):
            res.append((b["want"], b["bootinfo"]))
    for r in ((doc["areas"].get("perf") or {}).get("runs") or []):
        bi = r.get("bootinfo") or {}
        if (bi.get("boot") or {}).get("mode") == r.get("mode"):
            res.append((r["mode"], bi))
    return res


def sec_memory(doc):
    samples = memory_samples(doc)
    if not samples:
        return []
    settle = {bi.get("settle_s") for _, bi in samples}
    out = ["### Memory after boot (idle, after settling)", "",
           f"One sample per boot ({len(samples)} boots: boot-reliability and perf boots), taken "
           f"{'/'.join(str(x) for x in sorted(s for s in settle if s is not None))} s after the system reached "
           "`running`. Delta = protected relative to general.", "",
           "| Metric (MiB) | general | protected | delta | p |", "|---|---|---|---|---|"]
    keys = ("MemAvailable", "MemFree", "Slab", "SUnreclaim", "PageTables", "KernelStack", "Percpu", "VmallocUsed")
    for k in keys:
        vals = {m: [(bi.get("meminfo_kib") or {}).get(k) for mm, bi in samples if mm == m] for m in MODES}
        vals = {m: [v / 1024 for v in vs if v is not None] for m, vs in vals.items()}
        c = compare(vals["general"], vals["protected"], higher_is_better=(k in ("MemAvailable", "MemFree")))
        out.append(f"| {k} | {ms(summary(vals['general']), 1)} | {ms(summary(vals['protected']), 1)} | "
                   f"{f(c.get('delta_pct'), 2, '%')} | {f(c.get('p'), 3)} |")
    io = {m: [sum(((bi.get("slab") or {}).get("iommu_related_kib") or {}).values()) / 1024
              for mm, bi in samples if mm == m] for m in MODES}
    out.append(f"| IOMMU-related slab caches | {ms(summary(io['general']), 2)} | {ms(summary(io['protected']), 2)} | | |")
    out.append("")
    return out


def valid_perf_runs(runs: list[dict]) -> tuple[list[dict], list[str]]:
    """Perf runs whose measured boot mode equals the requested one; notes for every run left out."""
    good, notes = [], []
    for r in runs:
        got = perf_mode(r)
        if r.get("error"):
            notes.append(f"- run {r.get('run')} {r.get('mode')}: {r['error']}")
        elif got is not None and got != r.get("mode"):   # (None: synthetic/old documents without a marker)
            notes.append(f"- run {r.get('run')} {r.get('mode')}: EXCLUDED - measured in {got} mode")
        else:
            good.append(r)
    return good, notes


def sec_perf(doc):
    runs = (doc["areas"].get("perf") or {}).get("runs") or []
    if not runs:
        return []
    runs, excluded = valid_perf_runs(runs)
    tests: dict = {}
    failures: dict = {}
    for r in runs:
        for t in ((r.get("suite") or {}).get("tests") or []):
            d = tests.setdefault(t["test"], {"unit": t["unit"], "hib": t["higher_is_better"], "general": [], "protected": []})
            if t.get("ok") and r["mode"] in d:
                d[r["mode"]].append(t["value"])
            elif not t.get("ok"):
                failures.setdefault(t["test"], []).append(f"{r['mode']} run {r.get('run')}: "
                                                          + (str(t.get("error") or "no value").splitlines() or ["?"])[0][:160])
    out = ["## Security overhead: protected vs general", "",
           "Each run is a fresh boot (modes interleaved), and a run counts only if the measured `tgos.mode=` marker "
           "of that boot equals the requested mode. Delta = protected relative to general; cost > 0 means "
           "protected is worse. Welch's t-test p-value; a delta smaller than the run-to-run CV or p >= 0.05 is reported "
           "as no significant difference.", "",
           "| Test | Unit | general | protected | delta | cost | p | verdict |", "|---|---|---|---|---|---|---|---|"]
    for name, d in tests.items():
        c = compare(d["general"], d["protected"], d["hib"])
        out.append(f"| {name} | {d['unit']} | {ms(summary(d['general']), 1)} | {ms(summary(d['protected']), 1)} | "
                   f"{f(c.get('delta_pct'), 2, '%')} | {f(c.get('cost_pct'), 2, '%')} | {f(c.get('p'), 3)} | "
                   f"{c.get('verdict', 'n/a')} |")
    out.append("")
    if excluded:
        out += ["Runs not counted:", ""] + excluded + [""]
    if failures:
        out += ["Test failures (no value recorded):", ""]
        out += [f"- {name}: " + "; ".join(v[:3]) + (f" (+{len(v) - 3} more)" if len(v) > 3 else "")
                for name, v in failures.items()] + [""]
    # Diagnostic variants (lab entries tgos.mode=diag-*): attribute the protected-vs-general delta.
    diags = sorted({r["mode"] for r in runs if str(r.get("mode", "")).startswith("diag-")})
    for dm in diags:
        vals: dict = {}
        for r in runs:
            if r["mode"] not in ("protected", dm):
                continue
            for t in ((r.get("suite") or {}).get("tests") or []):
                if t.get("ok"):
                    vals.setdefault(t["test"], {"unit": t["unit"], "hib": t["higher_is_better"], "protected": [], dm: []})
                    vals[t["test"]][r["mode"]].append(t["value"])
        out += [f"### Attribution: protected vs `{dm}` (lab diagnostic entry, one parameter changed)", "",
                f"Same boot entry as Protected Gaming Mode except the change named in `{dm}`; delta = protected "
                f"relative to `{dm}` = the cost of that one parameter.", "",
                f"| Test | Unit | {dm} | protected | delta | cost | p | verdict |", "|---|---|---|---|---|---|---|---|"]
        for name, d in vals.items():
            c = compare(d[dm], d["protected"], d["hib"])
            out.append(f"| {name} | {d['unit']} | {ms(summary(d[dm]), 1)} | {ms(summary(d['protected']), 1)} | "
                       f"{f(c.get('delta_pct'), 2, '%')} | {f(c.get('cost_pct'), 2, '%')} | {f(c.get('p'), 3)} | "
                       f"{c.get('verdict', 'n/a')} |")
        out.append("")
    return out


def sec_security(doc):
    A = doc["areas"].get("security") or {}
    if not A:
        return []
    A, notes = per_mode_results(A)
    probes: dict = {}
    for mode in MODES:
        m = A.get(mode) or {}
        for part in ("root", "user"):
            for p in ((m.get(part) or {}).get("probes") or []):
                e = probes.setdefault(p["id"], {"what": p["what"], "affects": p.get("affects", "")})
                e[mode] = p["outcome"] + (f" ({p['errno']})" if p.get("errno") else "")
    out = ["## Security enforcement and what it affects", "",
           "Non-destructive probes run in each mode (bench/guest/secprobe.py).", "",
           "| Probe | general | protected | Affects |", "|---|---|---|---|"]
    for pid, e in probes.items():
        out.append(f"| {e['what']} | {e.get('general', 'n/a')} | {e.get('protected', 'n/a')} | {e['affects']} |")
    out.append("")
    out += (notes + [""]) if notes else []
    for mode in MODES:
        ts = ((A.get(mode) or {}).get("tgos_status") or {})
        v = ts.get("verdict") if isinstance(ts, dict) else None
        if isinstance(v, dict):
            out.append(f"- `tgos status` in {mode}: verdict **{v.get('state')}**, failing {v.get('failing')}")
    out.append("")
    return out


def sec_graphics(doc):
    A = doc["areas"].get("graphics") or {}
    if not A:
        return []
    A, notes = per_mode_results(A)
    out = ["## Graphics driver functionality", ""] + ((notes + [""]) if notes else [])
    for mode in MODES:
        g = A.get(mode)
        if not g:
            continue
        vk = g.get("vulkan") or {}
        devs = "; ".join(f"{d.get('deviceName')} / {d.get('driverName')} {d.get('driverInfo', '')} (API {d.get('apiVersion')})"
                         for d in vk.get("devices") or [])
        out += [f"**{mode}** - {g.get('label')}", "",
                f"- Vulkan: {'OK' if vk.get('ok') else 'FAIL'} - {devs or vk.get('error')}",
                f"- GLX: {'OK' if (g.get('glx') or {}).get('ok') else 'FAIL'} - {(g.get('glx') or {}).get('renderer')}, "
                f"{(g.get('glx') or {}).get('core_version')}",
                f"- EGL: {'OK' if (g.get('egl') or {}).get('ok') else 'FAIL'} - "
                + ", ".join(f"{k}: {v.get('core_renderer', v.get('error', '?'))}" for k, v in ((g.get('egl') or {}).get('platforms') or {}).items()),
                f"- vkmark (800x600, software): {'OK' if (g.get('vkmark') or {}).get('ok') else 'FAIL'} score "
                f"{(g.get('vkmark') or {}).get('score')}",
                f"- glmark2 (800x600 off-screen, software): {'OK' if (g.get('glmark2') or {}).get('ok') else 'FAIL'} score "
                f"{(g.get('glmark2') or {}).get('score')}", ""]
    return out


def sec_dx(doc):
    A = doc["areas"].get("dx") or {}
    if not A:
        return []
    out = ["## Direct3D -> Vulkan (Wine)", "",
           "A test passes only if the read-back pixels prove the draw executed (red inside the triangle, blue outside).", ""]
    A, notes = per_mode_results(A)
    out += (notes + [""]) if notes else []
    for mode in MODES:
        d = A.get(mode)
        if not d:
            continue
        v = d.get("versions") or {}
        out += [f"**{mode}**: {v.get('wine')}; RPMs: {', '.join(v.get('rpms') or [])}", "",
                "| Config / test | Result | Implementation (from its own log) | Adapter |", "|---|---|---|---|"]
        for k, s in (d.get("summary") or {}).items():
            impl = ", ".join(f"{a}={b}" for a, b in (s.get("impl") or {}).items()) or "no DXVK/VKD3D-Proton log line"
            out.append(f"| {k} | {s.get('status')} | {impl} | {s.get('adapter')} |")
        xp = d.get("xproc_mem") or {}
        if xp:
            r = xp.get("result") or {}
            out.append(f"| xproc_mem (Read/WriteProcessMemory on a child) | {xp.get('status')} | stage {r.get('stage')}, "
                       f"win32 error {r.get('win32_error')} | |")
        out.append("")
    return out


def sec_latency(doc):
    A = doc["areas"].get("latency") or {}
    if not A:
        return []
    out = ["## Gaming latency (frame pacing, scheduler wake-up)", "",
           "| Mode | Capture | frames | mean ms | p50 | p95 | p99 | p99.9 | max | stdev | stutters >2x median | within 1 ms of target |",
           "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    A, notes = per_mode_results(A)
    agg: dict = {}
    for mode in MODES:
        d = A.get(mode) or {}
        runs = d.get("runs") or [d]
        for ri, rd in enumerate(runs):
            for k, c in (rd.get("captures") or {}).items():
                s = c.get("stats") or {}
                agg.setdefault((k, mode), []).append(s)
                label = f"{k} (run {ri + 1})" if len(runs) > 1 else k
                out.append(f"| {mode} | {label} | {s.get('n')} | {f(s.get('mean_ms'), 2)} | {f(s.get('median_ms'), 2)} | "
                           f"{f(s.get('p95_ms'), 2)} | {f(s.get('p99_ms'), 2)} | {f(s.get('p99_9_ms'), 2)} | "
                           f"{f(s.get('max_ms'), 2)} | {f(s.get('stdev_ms'), 2)} | {s.get('stutter_frames_gt_2x_median')} | "
                           f"{f(s.get('within_1ms_of_target_pct'), 1, '%') if s.get('target_ms') else ''} |")
    caps = sorted({k for k, _ in agg})
    if any(len(v) > 1 for v in agg.values()):
        out += ["", "Across runs (mean ± sd of the per-run statistic):", "",
                "| Capture | metric | general | protected | delta |", "|---|---|---|---|---|"]
        for k in caps:
            for metric in ("mean_ms", "p99_ms"):
                g = [s.get(metric) for s in agg.get((k, "general"), []) if s.get(metric) is not None]
                p = [s.get(metric) for s in agg.get((k, "protected"), []) if s.get(metric) is not None]
                c = compare(g, p, higher_is_better=False)
                out.append(f"| {k} | {metric} | {ms(summary(g), 3)} | {ms(summary(p), 3)} | "
                           f"{f(c.get('delta_pct'), 2, '%')} (p {f(c.get('p'), 3)}) |")
    out += ["", "| Mode | cyclictest avg us | p99 us | p99.9 us | max us |", "|---|---|---|---|---|"]
    ct_notes = []
    for mode in MODES:
        ct = (A.get(mode) or {}).get("cyclictest") or {}
        out.append(f"| {mode} | {f(ct.get('avg_us'))} | {f(ct.get('p99_us'), 0)} | {f(ct.get('p99_9_us'), 0)} | {f(ct.get('max_us'), 0)} |")
        if ct.get("error") and not ct.get("ok"):
            err = str(ct.get("stderr") or ct["error"]).strip().splitlines()
            ct_notes.append(f"- cyclictest in {mode} did not run: {err[-1][:200] if err else 'unknown error'}")
        elif ct.get("note"):
            ct_notes.append(f"- cyclictest in {mode}: {ct['note']}")
    out.append("")
    out += (ct_notes + [""]) if ct_notes else []
    out += (notes + [""]) if notes else []
    return out


def sec_stability(doc):
    A = doc["areas"].get("stability") or {}
    if not A:
        return []
    out = ["## OS stability soak", "", "| Mode | Duration | Result | stress-ng rc | verify failures | same boot | kernel-log findings | journal errors |",
           "|---|---|---|---|---|---|---|---|"]
    A, notes = per_mode_results(A)
    for mode in MODES:
        s = A.get(mode)
        if not s:
            continue
        out.append(f"| {mode} | {s.get('seconds')} s | {'PASS' if s.get('ok') else 'FAIL'} | {s.get('stress_ng_rc')} | "
                   f"{len(s.get('verify_failures') or [])} | {s.get('same_boot')} | "
                   f"{', '.join((s.get('kernel_log_scan') or {}).keys()) or 'none'} | {s.get('journal_err_count')} |")
    out.append("")
    out += (notes + [""]) if notes else []
    return out


def sec_update(doc):
    A = doc["areas"].get("update") or {}
    if not A:
        return []
    dr = A.get("dry_run") or {}
    res = dr.get("result") or {}
    return ["## Update reliability (bootc)", "",
            f"`bench/update_reliability.sh --dry-run` on the target: rc {dr.get('rc')}, status **{res.get('status')}** - "
            f"{res.get('reason', '')}", ""]


def render(doc: dict) -> str:
    out = [f"# TGOS bench report - {doc['target'].get('spec')}", "",
           f"Bench {doc.get('schema')}; started {doc.get('started')}, finished {doc.get('finished', 'n/a')}.", ""]
    out += banner(doc)
    for sec in (sec_sysinfo, sec_boot, sec_perf, sec_security, sec_graphics, sec_dx, sec_latency, sec_stability,
                sec_update):
        try:
            out += sec(doc)
        except Exception as ex:  # a malformed area must not hide the others
            out += [f"(section {sec.__name__} failed to render: {ex!r})", ""]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    print(render(json.load(open(sys.argv[1]))))
