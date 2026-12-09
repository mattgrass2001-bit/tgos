#!/usr/bin/env python3
"""Gaming-latency harness: frame-time distributions and scheduler wake-up latency.

usage: latency.py [--seconds 20] [--display :N] [--dx-work DIR] [--no-cyclictest]
  * Vulkan present loop (vkcube) logged by MangoHud, uncapped and with MangoHud's 60 FPS limiter (frame pacing)
  * Direct3D 11 present loop through Wine + DXVK (bench/dx/d3d11_tri.exe --present N --csv), the path a
    Windows game takes on TGOS, timed with QueryPerformanceCounter around Present()
  * cyclictest (root): timer wake-up latency of a SCHED_FIFO thread per CPU (input/audio/frame-pacing jitter proxy)

These are frame *pacing* (present-to-present) and scheduling numbers. They are not click-to-photon latency, which
needs physical hardware and an external sensor (see docs/performance.md, physical protocol). On a lab VM rendering
is done on the CPU by lavapipe and the hypervisor adds its own jitter: label all VM results SOFTWARE-RENDERED / VIRTUAL.
"""
from __future__ import annotations

import argparse
import csv
import glob
import math
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gutil import boot_mode, emit, hardware_class, have, log, sh, tail  # noqa: E402
from xdisplay import ensure_display  # noqa: E402


def pct(sorted_vals: list[float], p: float) -> float:
    if not sorted_vals:
        return float("nan")
    k = (len(sorted_vals) - 1) * p / 100.0
    f, c = math.floor(k), math.ceil(k)
    return sorted_vals[f] if f == c else sorted_vals[f] + (sorted_vals[c] - sorted_vals[f]) * (k - f)


def frame_stats(ms: list[float], target_ms: float | None = None) -> dict:
    v = sorted(x for x in ms if x > 0)
    if len(v) < 10:
        return {"n": len(v), "error": "too few frames"}
    n = len(v)
    mean = sum(v) / n
    sd = math.sqrt(sum((x - mean) ** 2 for x in v) / (n - 1))
    med = pct(v, 50)
    d = {"n": n, "mean_ms": round(mean, 3), "median_ms": round(med, 3), "p90_ms": round(pct(v, 90), 3),
         "p95_ms": round(pct(v, 95), 3), "p99_ms": round(pct(v, 99), 3), "p99_9_ms": round(pct(v, 99.9), 3),
         "max_ms": round(v[-1], 3), "stdev_ms": round(sd, 3), "fps_mean": round(1000 / mean, 1),
         "fps_1pct_low": round(1000 / pct(v, 99), 1),
         "stutter_frames_gt_2x_median": sum(1 for x in v if x > 2 * med)}
    if target_ms:
        d["target_ms"] = target_ms
        d["mean_abs_dev_from_target_ms"] = round(sum(abs(x - target_ms) for x in v) / n, 3)
        d["within_1ms_of_target_pct"] = round(100 * sum(1 for x in v if abs(x - target_ms) <= 1.0) / n, 2)
    return d


def mangohud_vkcube(disp: str, secs: int, fps_limit: int | None) -> dict:
    if not (have("vkcube") and have("mangohud")):
        return {"ok": False, "error": "vkcube or mangohud missing"}
    out = Path(tempfile.mkdtemp(prefix="tgos-mh-"))
    # MangoHud only logs while its HUD is active (with no_display it writes nothing - lab finding), so keep a minimal
    # fps-only overlay; its draw cost is included in the numbers, as it would be for a player using MangoHud.
    cfg = f"fps_only,log_interval=0,autostart_log=1,log_duration={secs},output_folder={out}"
    if fps_limit:
        cfg += f",fps_limit={fps_limit}"
    r = sh(["timeout", str(secs + 6), "vkcube", "--wsi", "xcb", "--width", "1280", "--height", "720"], timeout=secs + 30,
           env={"DISPLAY": disp, "MANGOHUD": "1", "MANGOHUD_CONFIG": cfg})
    files = [f for f in glob.glob(str(out / "*.csv")) if not f.endswith("_summary.csv")]
    ft: list[float] = []
    if files:
        rows = Path(files[0]).read_text(errors="replace").splitlines()
        hdr_i = next((i for i, ln in enumerate(rows) if ln.startswith("fps,")), None)
        if hdr_i is not None:
            hdr = rows[hdr_i].split(",")
            fi = hdr.index("frametime") if "frametime" in hdr else None
            for ln in rows[hdr_i + 1:]:
                f = ln.split(",")
                try:
                    ft.append(float(f[fi]))
                except (TypeError, ValueError, IndexError):
                    pass
    shutil.rmtree(out, ignore_errors=True)
    st = frame_stats(ft, 1000.0 / fps_limit if fps_limit else None)
    return {"ok": "error" not in st, "tool": "vkcube (Vulkan, X11 WSI) + MangoHud frametime log",
            "fps_limit": fps_limit, "seconds": secs, "stats": st,
            "error": None if "error" not in st else tail(r["err"] + r["out"], 8)}


def dxvk_present(disp: str, work: Path, frames: int) -> dict:
    exe = work / "bin" / "d3d11_tri.exe"
    prefix = work / "prefix"
    if not exe.exists() or not prefix.exists():
        return {"ok": False, "error": "run dx.py first (needs the built d3d11_tri.exe and the prefix)"}
    from winehelp import kill_wine, run_exe  # local import: only needed here
    csvp = Path("/tmp/tgos-d3d11-frametimes.csv")
    csvp.unlink(missing_ok=True)
    r = run_exe(prefix, disp, str(exe), ["--present", str(frames), "--csv", "Z:" + str(csvp).replace("/", "\\")],
                timeout=frames / 5 + 180)
    kill_wine(prefix)
    ft = []
    if csvp.exists():
        with csvp.open() as f:
            for row in csv.DictReader(f):
                try:
                    ft.append(float(row["frametime_ms"]))
                except (KeyError, ValueError):
                    pass
    st = frame_stats(ft[5:])  # drop warm-up frames (swapchain creation, first pipeline compiles)
    return {"ok": "error" not in st, "tool": "d3d11_tri.exe --present (Wine's Direct3D 11 as installed: DXVK only if 'impl' names it, otherwise WineD3D; DXGI flip-discard, sync interval 0)",
            "frames": frames, "impl": r.get("impl"), "test_result": (r.get("result") or {}).get("result"),
            "stats": st, "error": None if "error" not in st else r.get("stderr_tail")}


def cyclictest(secs: int) -> dict:
    if not have("cyclictest"):
        return {"ok": False, "error": "cyclictest missing (rt-tests)"}
    if os.geteuid() != 0:
        return {"ok": False, "error": "cyclictest needs root"}
    loops = secs * 1000
    # Fedora's realtime-tests installs cyclictest with the file capability cap_sys_rawio=ep. Protected Gaming Mode
    # removes CAP_SYS_RAWIO from the bounding set (IOMMU type lock), and execve() refuses a binary whose forced file
    # capabilities cannot all be granted (EPERM, even for root; finding L5, DEVELOPMENT.md E-040). Run root's
    # measurement from a copy without extended attributes (so without file capabilities) in BOTH modes, so both
    # measure the same binary; as root it needs none of them for these options.
    exe = shutil.which("cyclictest")
    run, tmpd, note = exe, None, None
    try:
        has_fcaps = bool(os.getxattr(exe, "security.capability"))
    except OSError:
        has_fcaps = False
    if has_fcaps:
        tmpd = tempfile.mkdtemp(prefix="tgos-cyclictest-", dir="/var/tmp")
        run = os.path.join(tmpd, "cyclictest")
        shutil.copy(exe, run)                       # copyfile + copymode: no xattrs, hence no file capabilities
        note = (f"ran a copy of {exe} without its file capabilities (Protected Gaming Mode cannot grant a forced "
                "cap_sys_rawio; same copy in both modes)")
    try:
        r = sh([run, "-m", "-p", "90", "-t", "-a", "-i", "1000", "-l", str(loops), "-q", "-h", "2000"],
               timeout=secs + 60)
    finally:
        if tmpd:
            shutil.rmtree(tmpd, ignore_errors=True)
    threads = []
    # histogram mode (-h) prints "# Min Latencies: 00002 00002 ...", "# Avg Latencies: ...", "# Max Latencies: ..."
    rows = {k: [int(x) for x in v.split()] for k, v in
            re.findall(r"^# (Min|Avg|Max) Latencies:\s*([\d ]+)$", r["out"], re.M)}
    for i in range(len(rows.get("Max", []))):
        threads.append({"thread": i, "min_us": rows.get("Min", [None] * (i + 1))[i],
                        "avg_us": rows.get("Avg", [None] * (i + 1))[i], "max_us": rows["Max"][i]})
    # histogram: lines "NNNNNN c0 c1 ..." (latency us, counts per thread); compute p99/p99.9 over all threads
    hist: dict[int, int] = {}
    for ln in r["out"].splitlines():
        if re.match(r"^\d{6}\s", ln):
            f = ln.split()
            hist[int(f[0])] = sum(int(x) for x in f[1:])
    overflow = re.search(r"# Histogram Overflows:\s*(.*)", r["out"])
    total = sum(hist.values()) + (sum(int(x) for x in overflow.group(1).split()) if overflow else 0)

    def hp(p: float):
        acc = 0
        for k in sorted(hist):
            acc += hist[k]
            if total and acc >= total * p / 100:
                return k
        return None

    return {"ok": bool(threads), "cmd": "cyclictest -m -p 90 -t -a -i 1000 -l %d -q -h 2000" % loops,
            "threads": threads, "p99_us": hp(99), "p99_9_us": hp(99.9),
            "max_us": max((t["max_us"] for t in threads), default=None),
            "avg_us": round(sum(t["avg_us"] or 0 for t in threads) / len(threads), 1) if threads else None,
            "note": note, "error": None if threads else tail(r["out"] + r["err"], 8)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=int, default=20)
    ap.add_argument("--display", default="")
    ap.add_argument("--dx-work", default=os.path.expanduser("~/.cache/tgos-bench/dx"))
    ap.add_argument("--frames", type=int, default=3000)
    ap.add_argument("--no-cyclictest", action="store_true")
    ap.add_argument("--only", default="vkcube,vkcube60,dxvk,cyclictest")
    a = ap.parse_args()
    only = set(a.only.split(","))
    doc = {"boot": boot_mode(), "hardware_class": hardware_class(), "captures": {}}
    with ensure_display(a.display) as disp:
        if "vkcube" in only:
            doc["captures"]["vulkan_uncapped"] = mangohud_vkcube(disp, a.seconds, None)
        if "vkcube60" in only:
            doc["captures"]["vulkan_capped_60"] = mangohud_vkcube(disp, a.seconds, 60)
        if "dxvk" in only:
            doc["captures"]["d3d11_dxvk_uncapped"] = dxvk_present(disp, Path(a.dx_work), a.frames)
    if "cyclictest" in only and not a.no_cyclictest:
        doc["cyclictest"] = cyclictest(a.seconds)
    for k, v in doc["captures"].items():
        st = v.get("stats", {})
        log(f"{k}: mean {st.get('mean_ms')} ms p99 {st.get('p99_ms')} ms ({st.get('n')} frames)")
    emit(doc)


if __name__ == "__main__":
    main()
