#!/usr/bin/env python3
"""TGOS game-performance harness: frame times (MangoHud), shader-compile stalls, boot time, and an honest A/B test.

  gameperf.py run --name N --scene S [--runs 5 --seconds 60 --warmup 10 --cache cold+warm] -- COMMAND...
  gameperf.py launch-options [--seconds 60 --warmup 10 --folder DIR]      (for a game that Steam starts)
  gameperf.py analyze --name N --scene S [--this-machine] LOG.csv...      (MangoHud logs from a session by hand)
  gameperf.py boot --name N [--boot-kind normal]                          (the boot that is running now)
  gameperf.py compare A_DIR B_DIR [--vary env:KEY ...] [--focus frames|stalls|boot]
  gameperf.py report GROUP_DIR

Standard library only. It never restarts the machine and stops only the processes it started. How results are kept as
evidence: docs/game-performance-measurement.md.
"""
from __future__ import annotations

import argparse
import json
import shlex
import shutil
import signal
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from tgosbench import abtest, boottime, capture, frames, gpreport, setup_info  # noqa: E402


def die(msg: str, code: int = 2):
    print(f"gameperf: {msg}", file=sys.stderr)
    raise SystemExit(code)


def _terminate(signum, frame):
    raise KeyboardInterrupt


def cmd_run(a) -> int:
    argv = list(a.command)
    if argv and argv[0] == "--":
        argv = argv[1:]
    if not argv:
        die("give the command after --, for example: gameperf.py run --name x --scene y -- vkcube")
    try:
        spec = {"name": a.name, "out": a.out, "scene": a.scene, "argv": argv, "runs": a.runs, "seconds": a.seconds,
                "warmup": a.warmup, "launch_timeout": a.launch_timeout, "cache_mode": a.cache,
                "cache_root": a.cache_root, "keep_cache": a.keep_cache,
                "variants": [capture.parse_variant(v) for v in a.variant],
                "env": capture.parse_pairs(a.env, "--env"), "settings": capture.parse_pairs(a.setting, "--setting"),
                "memory_max": capture.parse_size(a.memory_max), "fps_limit": a.fps_limit, "trim_start_s": a.trim_start,
                "use_wrapper": not a.no_wrapper, "notes": a.note}
        labels = [v[0] for v in spec["variants"]]
        if len(set(labels)) != len(labels):
            die("two variants have the same label")
        signal.signal(signal.SIGTERM, _terminate)               # SIGTERM stops the game and cleans up, like Ctrl-C
        res = capture.execute(spec)
    except (ValueError, capture.CapError, capture.LaunchError) as ex:
        die(str(ex))
    except KeyboardInterrupt:
        print(f"gameperf: interrupted. The game was stopped and the temporary folders were removed. Runs that had finished "
              f"are kept in {gpreport.display_path(Path(a.out) / a.name)}; `gameperf.py report` writes their report.",
              file=sys.stderr)
        return 130
    for name, d in res["groups"].items():
        gpreport.write_group_report(d)
        print(f"{name}: {gpreport.display_path(d)}/report.md")
    return 0


def cmd_launch_options(a) -> int:
    if a.seconds < 1 or a.warmup < 0:
        die("--seconds must be at least 1 and --warmup at least 0")
    folder = Path(a.folder).expanduser()
    folder.mkdir(parents=True, exist_ok=True)
    cfg = capture.mangohud_config(seconds=a.seconds, warmup=a.warmup, out_dir=folder, fps_limit=a.fps_limit)
    print("Steam: game > Properties > General > Launch options, paste this line (then undo it afterwards):\n")
    print(f"MANGOHUD=1 MANGOHUD_CONFIG={shlex.quote(cfg)} mangohud %command%\n")
    print(f"MangoHud starts its log {max(1, a.warmup)} s after MangoHud is loaded into the game (the process start, not "
          f"the first picture: a game that needs 40 s to load needs a warm-up of 60 or more), keeps it for {a.seconds} s and "
          f"writes it into {folder} (created now).\nPlay the SAME scene every time (a built-in benchmark or a replay). Then:\n"
          f"  gameperf.py analyze --name NAME --scene SCENE --this-machine {folder}/*.csv")
    return 0


def cmd_analyze(a) -> int:
    files = [Path(f) for f in a.files if not f.endswith("_summary.csv")]
    if not files:
        die("no log files given")
    try:
        capture.check_name(a.name, "the name")
        capture.check_name(a.label, "the label")
        pairs = capture.parse_pairs(a.setting, "--setting"), capture.parse_pairs(a.env, "--env")
    except ValueError as ex:
        die(str(ex))
    gdir = Path(a.out) / a.name / a.label
    setup = setup_info.collect_setup() if a.this_machine else None
    first_line = None
    for f in files:
        if not f.is_file():
            die(f"{f} is not a file")
    try:
        first_line = frames.parse_log(files[0].read_text(errors="replace"))["system"]
    except frames.LogError as ex:
        die(f"{files[0]}: {ex}")
    design = {"seconds": None, "warmup": None, "runs_requested": len(files), "cache_mode": a.cache_state,
              "memory_cap_bytes": None, "memory_cap_how": "not applied: logs analysed after the fact", "fps_limit": None,
              "mangohud_wrapper": None, "trim_start_s": a.trim_start, "groups_in_invocation": 1,
              "hitch_rule": {"factor": frames.DEFAULT_HITCH_FACTOR, "floor_ms": frames.DEFAULT_HITCH_FLOOR_MS,
                             "cluster_gap_s": frames.DEFAULT_CLUSTER_GAP_S}}
    meta = capture.new_group_meta(name=a.name, variant=a.label, phase=None, scene=a.scene, design=design,
                                  settings=pairs[0], env=pairs[1], inh={}, removed=[], command=[],
                                  setup=setup, level=setup_info.level_of(setup, first_line),
                                  invocation="analyzed " + capture.now_iso(), notes=a.note)
    if (gdir / "group.json").exists():
        old = capture.read_json(gdir / "group.json")
        diff = [k for k in abtest.differences(old, meta) if k != "mangohud:raw_line"]
        if old.get("setup") != meta.get("setup") and "setup:unrecorded" not in diff:
            diff.append("setup")
        if diff:
            die(f"{gdir} holds logs analysed with other facts ({', '.join(diff)}). Use another --label or --name: "
                "one group is one setup")
    else:
        capture.write_json(gdir / "group.json", meta)
    for f in files:
        rd = capture.next_run_dir(gdir)
        tmp = Path(tempfile.mkdtemp(prefix="tgos-gameperf-import-"))
        shutil.copy(f, tmp / "mangohud.csv")
        sm = f.with_name(f.stem + "_summary.csv")
        if sm.exists():
            shutil.copy(sm, tmp / "mangohud_summary.csv")
        info = {"exit_code": None, "stopped_because": "analysed from a file, not run by the harness", "stop": None,
                "wall_seconds": None, "output_tail": []}
        capture.record_run(gdir, run_no_dir=rd, info=info, csv=tmp / "mangohud.csv",
                           csv_summary=(tmp / "mangohud_summary.csv") if sm.exists() else None, extra_warnings=[],
                           trim_start_s=a.trim_start, cache=None, before={})
        shutil.rmtree(tmp, ignore_errors=True)
    capture.summarize_group(gdir)
    print(gpreport.display_path(gpreport.write_group_report(gdir)))
    return 0


def cmd_boot(a) -> int:
    try:
        capture.check_name(a.name, "the name")
    except ValueError as ex:
        die(str(ex))
    setup = setup_info.collect_setup()
    rec = boottime.collect(wait_s=a.wait)
    if not rec.get("metrics"):
        die("; ".join(rec.get("warnings") or ["no boot time"]))
    try:
        rd = boottime.record(a.out, a.name, boot_kind=a.boot_kind, settings=capture.parse_pairs(a.setting, "--setting"),
                             rec=rec, setup=setup, force=a.force, notes=a.note)
    except ValueError as ex:
        die(str(ex))
    print(gpreport.display_path(rd / "run.json"))
    print(gpreport.display_path(gpreport.write_group_report(Path(a.out) / a.name)))
    return 0


def cmd_compare(a, focus=None) -> int:
    try:
        res = gpreport.compare_dirs(a.a, a.b, vary=a.vary, focus=focus or a.focus, min_runs=a.min_runs,
                                    min_effect_pct=a.min_effect, variable_text=a.variable)
    except (ValueError, OSError, KeyError) as ex:
        die(str(ex))
    text = gpreport.render_compare(res)
    if a.write:
        Path(a.write).write_text(text, encoding="utf-8", newline="\n")
        Path(a.write).with_suffix(".json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    print(json.dumps(res, indent=1, default=str) if a.json else text)
    return 3 if res["overall"] in ("not comparable", "too few runs", "cold not proven", "no data") else 0


def cmd_report(a) -> int:
    if not (Path(a.dir) / "group.json").is_file():
        die(f"{a.dir} is not a group folder (it has no group.json)")
    try:
        capture.summarize_group(Path(a.dir))
        print(gpreport.display_path(gpreport.write_group_report(a.dir)))
    except (OSError, ValueError, KeyError) as ex:
        die(f"cannot report on {a.dir}: {ex}")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="run a command under MangoHud, repeatedly")
    r.add_argument("--name", required=True)
    r.add_argument("--scene", required=True, help="what is on screen: a built-in benchmark or a replay. Required.")
    r.add_argument("--out", default="gameperf-results")
    r.add_argument("--runs", type=int, default=5)
    r.add_argument("--seconds", type=int, default=60, help="length of the log")
    r.add_argument("--warmup", type=int, default=10, help="seconds after the game starts drawing before the log starts")
    r.add_argument("--launch-timeout", type=int, default=120, help="how long a game may take to start drawing")
    r.add_argument("--cache", choices=["inherit", "cold", "cold+warm"], default="inherit",
                   help="shader cache: the game's own (inherit), a fresh one each run (cold), or a fresh one and then "
                        "the run that reuses it (cold+warm)")
    r.add_argument("--cache-root")
    r.add_argument("--keep-cache", action="store_true")
    r.add_argument("--variant", action="append", default=[], help="LABEL or LABEL:KEY=VALUE,KEY=VALUE; repeat to alternate")
    r.add_argument("--env", action="append", default=[], help="KEY=VALUE for every run")
    r.add_argument("--setting", action="append", default=[], help="KEY=VALUE you set by hand and want recorded (vsync=off)")
    r.add_argument("--memory-max", default="8G", help="memory cap for the whole command ('none' = no cap; not on the development PC)")
    r.add_argument("--fps-limit", type=int)
    r.add_argument("--trim-start", type=float, default=0.0)
    r.add_argument("--no-wrapper", action="store_true", help="do not use the mangohud wrapper (Vulkan layer only)")
    r.add_argument("--note", default="")
    r.add_argument("command", nargs=argparse.REMAINDER)
    r.set_defaults(fn=cmd_run)

    lo = sub.add_parser("launch-options", help="print the Steam launch options that make MangoHud log")
    lo.add_argument("--seconds", type=int, default=60)
    lo.add_argument("--warmup", type=int, default=10)
    lo.add_argument("--fps-limit", type=int)
    lo.add_argument("--folder", default="~/gameperf-capture")
    lo.set_defaults(fn=cmd_launch_options)

    an = sub.add_parser("analyze", help="turn MangoHud logs into a group of runs")
    an.add_argument("--name", required=True)
    an.add_argument("--scene", required=True)
    an.add_argument("--label", default="main")
    an.add_argument("--out", default="gameperf-results")
    an.add_argument("--this-machine", action="store_true", help="record this machine's setup (use it on the PC that made the logs)")
    an.add_argument("--cache-state", default="unknown", help="what the shader cache was: unknown, cold-by-hand, warm, ...")
    an.add_argument("--setting", action="append", default=[])
    an.add_argument("--env", action="append", default=[])
    an.add_argument("--trim-start", type=float, default=0.0)
    an.add_argument("--note", default="")
    an.add_argument("files", nargs="+")
    an.set_defaults(fn=cmd_analyze)

    bt = sub.add_parser("boot", help="record the boot that is running now")
    bt.add_argument("--name", required=True)
    bt.add_argument("--out", default="gameperf-results")
    bt.add_argument("--boot-kind", default="normal", help="normal, first-after-update, first-after-install, ...")
    bt.add_argument("--setting", action="append", default=[])
    bt.add_argument("--wait", type=float, default=120.0)
    bt.add_argument("--force", action="store_true")
    bt.add_argument("--note", default="")
    bt.set_defaults(fn=cmd_boot)

    for nm, foc in (("compare", None), ("stalls", "stalls")):
        c = sub.add_parser(nm, help="compare two groups" if foc is None else "cold-cache group (A) against warm-cache group (B)")
        c.add_argument("a")
        c.add_argument("b")
        c.add_argument("--vary", action="append", default=[], help="a fact that differs on purpose, e.g. env:RADV_PERFTEST or env: for any env var")
        c.add_argument("--focus", choices=["auto", "frames", "stalls", "boot"], default="auto")
        c.add_argument("--variable", default="", help="the variable under test, in words, for the report")
        c.add_argument("--min-runs", type=int, default=abtest.MIN_RUNS)
        c.add_argument("--min-effect", type=float, default=abtest.MIN_EFFECT_PCT)
        c.add_argument("--write", help="also write the report to this .md file (and the numbers to the .json beside it)")
        c.add_argument("--json", action="store_true")
        c.set_defaults(fn=(lambda ns, f=foc: cmd_compare(ns, f)))

    rp = sub.add_parser("report", help="write report.md for a group")
    rp.add_argument("dir")
    rp.set_defaults(fn=cmd_report)

    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
