"""Run a command under MangoHud's frame-time log, again and again, and keep every raw file.

The harness starts only what it is told to start, in its own process group, and stops only that group. It never
restarts the machine, never touches a game's own files, and removes only the shader-cache directories it made
itself (a marker file proves that). A run with a memory cap that the machine cannot apply is refused, not run
uncapped: the project's rule is that work on the development PC stays within 8 GB.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import resource
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import frames, setup_info
from .stats import summary

KIND = "frames"
DEFAULT_MEMORY_MAX = 8 * 1024 ** 3
MARKER = ".tgos-gameperf-cache"

# Variables that are removed from the game's environment because they cap or change the frame rate behind the
# harness's back (MangoHud adds MANGOHUD_FPS_LIMIT to its own limiter even when MANGOHUD_CONFIG is set).
REMOVED_ENV = ("MANGOHUD_FPS_LIMIT",)
# Variables of the caller's environment that are recorded because they change what a game does.
_WATCH_PREFIX = ("DXVK_", "VKD3D_", "MESA_", "RADV_", "AMD_", "__GL_", "__NV_", "PROTON_", "WINE", "MANGOHUD", "VK_",
                 "ENABLE_", "SDL_", "STEAM_COMPAT_", "LIBGL_", "DRI_", "GAMEMODE", "vblank_mode", "LD_PRELOAD")
_PATHLIKE = ("PREFIX", "_PATH", "_DIR", "_MOUNTS", "_HOME", "_FILE", "FOLDER")

CACHE_DIRS = {"MESA_SHADER_CACHE_DIR": "mesa", "DXVK_STATE_CACHE_PATH": "dxvk", "VKD3D_SHADER_CACHE_PATH": "vkd3d",
              "__GL_SHADER_DISK_CACHE_PATH": "nvidia"}
CACHE_FIXED = {"MESA_SHADER_CACHE_DISABLE": "false", "__GL_SHADER_DISK_CACHE": "1",
               "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP": "1"}


class CapError(RuntimeError):
    """The requested memory cap cannot be applied here."""


class LaunchError(RuntimeError):
    """The command could not be started."""


# ------------------------------------------------------------------------------------------------ small helpers
def parse_size(text: str) -> int | None:
    """'8G' -> bytes (G is GiB, 1024 ** 3; a unit is required). 'none' -> None: no cap, the person's explicit choice."""
    t = text.strip().lower()
    if t == "none":
        return None
    m = re.fullmatch(r"(\d+(?:\.\d+)?)\s*([kmgt])(?:i?b)?", t)
    if not m:
        raise ValueError(f"cannot read a size from {text!r}: give a unit, for example 8G or 8192M, or the word none")
    return int(float(m.group(1)) * 1024 ** ("kmgt".index(m.group(2)) + 1))


NAME_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


def check_name(text: str, what: str) -> str:
    """A name that becomes a folder name: no slash, no leading dot, so it cannot leave the results folder."""
    if not NAME_RE.fullmatch(text) or ".." in text:
        raise ValueError(f"{what} may only use letters, digits, '_', '.' and '-', and must start with a letter or digit: {text!r}")
    return text


def parse_pairs(items: list[str], what: str) -> dict:
    out = {}
    for it in items or []:
        k, eq, v = it.partition("=")
        if not eq or not k:
            raise ValueError(f"{what} must look like KEY=VALUE, got {it!r}")
        out[k] = v
    return out


def parse_variant(text: str) -> tuple[str, dict]:
    """'B:RADV_PERFTEST=gpl,FOO=1' -> ('B', {...}); 'A' or 'A:' -> ('A', {})."""
    label, _, rest = text.partition(":")
    check_name(label, "a variant label")
    # split at a comma only when a new KEY= follows, so that a value may hold commas (RADV_PERFTEST=gpl,nggc,FOO=1)
    return label, parse_pairs([x for x in re.split(r",(?=[A-Za-z_][A-Za-z0-9_]*=)", rest) if x], "a variant's variable")


def scrub_obj(d: dict) -> dict:
    """Text the person typed (settings, variables, the scene, notes) goes through the same scrub as a game's output:
    it ends up in a public repository, and a path there is easily the person's home."""
    return {setup_info.scrub(str(k)): setup_info.scrub(str(v)) for k, v in d.items()}


def check_spec(spec: dict) -> None:
    """Numbers that would make a run meaningless or endless are refused before anything starts."""
    for key, lo in (("runs", 1), ("seconds", 1), ("launch_timeout", 1)):
        if not isinstance(spec.get(key), int) or spec[key] < lo:
            raise ValueError(f"{key.replace('_', '-')} must be a whole number of at least {lo}, not {spec.get(key)!r}")
    if not isinstance(spec.get("warmup"), int) or spec["warmup"] < 0:
        raise ValueError(f"warmup must be a whole number of at least 0, not {spec.get('warmup')!r}")
    if spec.get("fps_limit") is not None and spec["fps_limit"] < 1:
        raise ValueError("fps-limit must be at least 1 (leave it out for no limit)")
    if (spec.get("trim_start_s") or 0) < 0:
        raise ValueError("trim-start must not be negative")
    check_name(spec["name"], "the name")
    for lab, _ in spec.get("variants") or []:
        check_name(lab, "a variant label")
    if not spec.get("argv"):
        raise ValueError("no command to run")


def inherited_env(env: dict) -> dict:
    out = {}
    for k, v in env.items():
        if k in REMOVED_ENV or k in ("MANGOHUD", "MANGOHUD_CONFIG") or any(k.endswith(suffix) for suffix in _PATHLIKE):
            continue
        if any(k.startswith(p) for p in _WATCH_PREFIX):
            out[k] = setup_info.scrub(v)
    return dict(sorted(out.items()))


def mangohud_config(*, seconds: int, warmup: int, out_dir: str | Path, fps_limit: int | None = None) -> str:
    """MangoHud only writes a log while its overlay is on (lab finding, bench/guest/latency.py), so keep the smallest
    one. log_interval=0 makes one row per frame."""
    cfg = f"fps_only,log_interval=0,autostart_log={max(1, warmup)},log_duration={seconds},output_folder={out_dir}"
    if fps_limit:
        cfg += f",fps_limit={fps_limit}"
    return cfg


def schedule(labels: list[str], rounds: int, cache_mode: str) -> list[dict]:
    """Order of the runs. Variants alternate and the order is reversed every second round (A B, B A, A B ...) so
    that a slow drift (heat, background work) does not favor one variant. With cache_mode 'cold+warm' a cold run
    is always followed at once by the warm run that reuses the cache it just filled."""
    phases = {"inherit": [None], "cold": ["cold"], "cold+warm": ["cold", "warm"]}[cache_mode]
    out = []
    for r in range(1, rounds + 1):
        for lab in (labels if r % 2 else labels[::-1]):
            for ph in phases:
                out.append({"round": r, "variant": lab, "phase": ph})
    return out


def group_name(variant: str, phase: str | None) -> str:
    return f"{variant}-{phase}" if phase else variant


# ------------------------------------------------------------------------------------------------ shader caches
def make_cache(root: Path, name: str) -> tuple[Path, dict]:
    """Fresh, empty cache directories for one variant and round, and the variables that point the stack at them."""
    root.mkdir(parents=True, exist_ok=True)
    marker = root / MARKER
    if not marker.exists():
        marker.write_text("made by tgos-gameperf; safe to delete\n")
    base = root / name
    env = dict(CACHE_FIXED)
    for var, sub in CACHE_DIRS.items():
        (base / sub).mkdir(parents=True, exist_ok=True)
        env[var] = str(base / sub)
    return base, env


def cache_usage(base: Path) -> dict:
    by = {}
    for sub in CACHE_DIRS.values():
        files = nbytes = 0
        for p in (base / sub).rglob("*"):
            try:
                if p.is_file():
                    files += 1
                    nbytes += p.stat().st_size
            except OSError:
                pass
        by[sub] = {"files": files, "bytes": nbytes}
    return {"files": sum(v["files"] for v in by.values()), "bytes": sum(v["bytes"] for v in by.values()), "by_dir": by}


def remove_cache(base: Path, root: Path) -> bool:
    """Delete a cache directory this harness made: only below a root that carries the marker, never anything else."""
    base, root = base.resolve(), root.resolve()
    if (root / MARKER).is_file() and root in base.parents:
        shutil.rmtree(base, ignore_errors=True)
        return True
    return False


# ------------------------------------------------------------------------------------------------ memory cap
def plan_cap(requested: int | None, ambient: int | None, *, which=None, run=None) -> dict:
    """How the 8 GB cap is applied. `ambient` is the limit the machine already puts on this process (the lab's
    container). Raises CapError when a cap was asked for and cannot be applied."""
    if requested is None:
        return {"cap_bytes": None, "how": "none (the person asked for no cap)", "prefix": []}
    if ambient is not None and ambient <= requested:
        return {"cap_bytes": ambient, "how": "limit already set on this cgroup", "prefix": []}
    which = which or shutil.which
    run = run or subprocess.run
    if not which("systemd-run"):
        raise CapError(f"cannot cap memory at {requested} bytes: systemd-run is not here. Run it where it is, "
                       "or pass --memory-max none if this machine is not the development PC")
    prefix = ["systemd-run", "--user", "--scope", "--quiet", "-p", f"MemoryMax={requested}", "-p", "MemorySwapMax=0", "--"]
    # a trial: start a shell in such a scope and read back the limit that the kernel holds for it
    probe = 'cat "/sys/fs/cgroup$(sed -n s/^0:://p /proc/self/cgroup)/memory.max"'
    try:
        r = run(prefix + ["sh", "-c", probe], capture_output=True, text=True, timeout=30)
        got = (r.stdout or "").strip()
        ok = r.returncode == 0 and got == str(requested)
        why = (r.stderr or "").strip() or (f"the scope's memory.max reads {got!r}, not {requested}" if r.returncode == 0 else "")
    except (OSError, subprocess.TimeoutExpired) as ex:
        ok, why = False, repr(ex)
    if not ok:
        raise CapError(f"the memory cap of {requested} bytes cannot be applied with systemd-run --user --scope: {why}")
    return {"cap_bytes": requested, "how": "systemd-run --user --scope (MemoryMax, MemorySwapMax=0), limit read back", "prefix": prefix}


# ------------------------------------------------------------------------------------------------ one run
def build_env(base: dict, *, config: str, extra: dict, cache: dict) -> tuple[dict, list[str]]:
    env = dict(base)
    removed = [k for k in REMOVED_ENV if k in env]
    for k in removed:
        env.pop(k)
    env["MANGOHUD"] = "1"
    env["MANGOHUD_CONFIG"] = config
    env.update(cache)
    env.update(extra)
    return env, removed


def group_members(pgid: int, proc_root: str = "/proc") -> list[int]:
    """The live (not zombie) processes of a process group, read from /proc. Linux only."""
    out = []
    try:
        names = os.listdir(proc_root)
    except OSError:
        return out
    for d in names:
        if not d.isdigit():
            continue
        try:
            st = Path(proc_root, d, "stat").read_text()
            rest = st[st.rindex(")") + 2:].split()      # the name may hold spaces and parentheses: cut after the last one
            if int(rest[2]) == pgid and rest[0] != "Z":
                out.append(int(d))
        except (OSError, ValueError, IndexError):
            continue
    return out


def _stop_group(proc: subprocess.Popen, term_wait: float) -> str:
    """Stop the process group that this harness started (the game and everything it started in that group), politely
    first. A launcher that has exited while its children run is not 'done': the group is what is stopped."""
    pgid = proc.pid
    if proc.poll() is not None and not group_members(pgid):
        return "exited"
    try:
        os.killpg(pgid, signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass
    t = time.monotonic() + term_wait
    while time.monotonic() < t and (proc.poll() is None or group_members(pgid)):
        time.sleep(0.05)
    if proc.poll() is None or group_members(pgid):
        try:
            os.killpg(pgid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass
        t = time.monotonic() + 3
        while time.monotonic() < t and (proc.poll() is None or group_members(pgid)):
            time.sleep(0.05)
        return "killed"
    return "terminated"


def run_one(argv: list[str], env: dict, *, mh_dir: Path, seconds: int, warmup: int, launch_timeout: int,
            grace: float = 3.0, term_wait: float = 10.0, poll: float = 0.25, slack: float = 10.0) -> dict:
    """Start argv, wait for MangoHud to finish its log, stop the process group, report how it ended. The group is
    stopped also when this is interrupted (Ctrl-C, SIGTERM turned into KeyboardInterrupt by the command line)."""
    mh_dir.mkdir(parents=True, exist_ok=True)
    out = tempfile.TemporaryFile()
    t0 = time.monotonic()
    try:
        proc = subprocess.Popen(argv, env=env, stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
                                start_new_session=True)
    except OSError as ex:
        out.close()
        raise LaunchError(f"cannot start {argv[0]!r}: {ex.strerror or ex}") from ex
    deadline = t0 + launch_timeout + warmup + seconds + slack
    stopped = None
    left_behind = 0
    try:
        while True:
            if proc.poll() is not None and not group_members(proc.pid):
                stopped = "the command ended by itself"
                break
            if any(mh_dir.glob("*_summary.csv")):
                stopped = "MangoHud finished its log"
                end = time.monotonic() + grace
                while time.monotonic() < end and (proc.poll() is None or group_members(proc.pid)):
                    time.sleep(0.1)
                break
            if time.monotonic() > deadline:
                stopped = f"no finished log after {launch_timeout + warmup + seconds + slack:g} s"
                break
            time.sleep(poll)
    finally:
        if proc.poll() is not None:
            left_behind = len(group_members(proc.pid))
        how = _stop_group(proc, term_wait)
        rc = proc.returncode
        size = out.seek(0, 2)
        out.seek(max(0, size - 65536))                       # the last 64 KB only: a chatty game must not fill memory
        tail = out.read().decode(errors="replace").splitlines()[-40:]
        out.close()
    info = {"exit_code": rc, "stopped_because": stopped, "stop": how, "wall_seconds": round(time.monotonic() - t0, 1),
            "output_tail": [setup_info.scrub(x) for x in tail]}
    if left_behind:
        info["processes_left_in_group_after_the_command_ended"] = left_behind
    return info


def pick_csv(mh_dir: Path) -> tuple[Path | None, Path | None, list[str]]:
    notes = []
    logs = sorted((p for p in mh_dir.glob("*.csv") if not p.name.endswith("_summary.csv")), key=lambda p: -p.stat().st_size)
    if not logs:
        return None, None, ["MangoHud wrote no log"]
    if len(logs) > 1:
        notes.append(f"MangoHud wrote {len(logs)} logs; the largest was used")
    log = logs[0]
    sm = log.with_name(log.stem + "_summary.csv")
    return log, sm if sm.exists() else None, notes


# ------------------------------------------------------------------------------------------------ groups on disk
def write_json(path: Path, obj) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=1, sort_keys=True, default=str) + "\n")
    tmp.replace(path)


def read_json(path: Path):
    return json.loads(path.read_text())


def sample_load() -> dict:
    la = (setup_info._read("/proc/loadavg") or "").split()
    ma = re.search(r"^MemAvailable:\s+(\d+)", setup_info._read("/proc/meminfo") or "", re.M)
    return {"loadavg": float(la[0]) if la else None, "mem_available_kib": int(ma.group(1)) if ma else None}


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")


def next_run_dir(group_dir: Path) -> Path:
    runs = group_dir / "runs"
    n = len([p for p in runs.glob("run-*") if p.is_dir()]) + 1 if runs.exists() else 1
    return runs / f"run-{n:02d}"


METRIC_KEYS_TO_KEEP = ("worst_hitches", "hitch_rule", "warnings")


def numeric_metrics(m: dict | None) -> dict:
    return {k: v for k, v in (m or {}).items() if isinstance(v, (int, float)) and not isinstance(v, bool)}


def run_problem(r: dict, design: dict, kind: str) -> str | None:
    """Why a run must not count in a comparison, or None. A run that does not count stays in the folder and in the
    report, with this reason; nothing is deleted."""
    m = r.get("metrics") or {}
    if kind == "boot":
        if not m:
            return "no boot time was recorded"
        if r.get("finished") is False:
            return "systemd had not finished starting up"
        return None
    if not m:
        return "no frame-time log"
    if not m.get("n"):
        return "the log holds no frames"
    if m.get("per_frame_log") is False:
        return "the log is not one row per frame, so its percentiles describe samples"
    if m["n"] < frames.MIN_FRAMES:
        return f"only {m['n']} frames (at least {frames.MIN_FRAMES} are needed)"
    secs = design.get("seconds")
    if secs:
        want = secs - (design.get("trim_start_s") or 0)
        if m.get("duration_s", 0) < 0.9 * want:
            return f"the log covers {m.get('duration_s', 0):.1f} s of the {want:g} s asked for (the game ended early?)"
    return None


def mangohud_facts(system: dict | None) -> dict:
    """What MangoHud's system line says about the machine and the graphics stack: part of the comparison."""
    system = system or {}
    keys = ("os", "cpu", "gpu", "kernel", "driver", "cpuscheduler", "mangohud_version")
    got = {k: system[k] for k in keys if system.get(k)}
    if "gpu" not in system and system.get("raw_line"):
        got["raw_line"] = system["raw_line"]        # a name with a comma shifted the fields: compare the whole line
    return got


def summarize_group(group_dir: Path) -> dict:
    """Re-read every run.json of a group and write summary.json (what `compare` and the report read). `ok` means
    usable: the run has metrics and `run_problem` finds nothing wrong with it."""
    meta = read_json(group_dir / "group.json") if (group_dir / "group.json").exists() else {}
    design = meta.get("design") or {}
    kind = meta.get("kind", KIND)
    runs, first = [], None
    for rj in sorted((group_dir / "runs").glob("run-*/run.json")):
        r = read_json(rj)
        if first is None and r.get("mangohud_system_line"):
            first = r["mangohud_system_line"]
        why = run_problem(r, design, kind)
        runs.append({"run": r["run"], "ok": why is None, "excluded_because": why, "exit_code": r.get("exit_code"),
                     "warnings": (r.get("warnings") or []) + ((r.get("metrics") or {}).get("warnings") or []),
                     "cache_usage": r.get("cache_usage"), "metrics": numeric_metrics(r.get("metrics"))})
    ok = [r for r in runs if r["ok"]]
    names = sorted({k for r in ok for k in r["metrics"]})
    across = {k: summary([r["metrics"][k] for r in ok if k in r["metrics"]]) for k in names}
    level = setup_info.level_of(meta.get("setup") or None, first)
    doc = {"schema": setup_info.SCHEMA, "kind": KIND, "n_runs": len(runs), "n_ok": len(ok), "runs": runs, "across": across,
           "level": level, "mangohud": mangohud_facts(first)}
    write_json(group_dir / "summary.json", doc)
    return doc


def new_group_meta(*, name: str, variant: str, phase: str | None, scene: str, design: dict, settings: dict, env: dict,
                   inh: dict, removed: list[str], command: list[str], setup: dict | None, level: dict, invocation: str,
                   notes: str = "") -> dict:
    return {"schema": setup_info.SCHEMA, "kind": KIND, "name": name, "variant": variant, "phase": phase,
            "scene": setup_info.scrub(scene), "design": dict(design, invocation=invocation),
            "settings": scrub_obj(settings), "env": scrub_obj(env), "inherited_env": inh,
            "removed_env": removed, "command": [setup_info.scrub(c) for c in command], "setup": setup, "level": level,
            "notes": setup_info.scrub(notes), "created": now_iso(), "python": sys.version.split()[0]}


def record_run(group_dir: Path, *, run_no_dir: Path, info: dict, csv: Path | None, csv_summary: Path | None,
               extra_warnings: list[str], trim_start_s: float, cache: dict | None, before: dict) -> dict:
    """Move the raw log into the run folder, compute its metrics, write run.json."""
    rd = run_no_dir
    rd.mkdir(parents=True, exist_ok=True)
    rec = {"run": int(rd.name.split("-")[1]), "started": before.get("started"), "loadavg_1m_before": before.get("loadavg"),
           "mem_available_kib_before": before.get("mem_available_kib"), **info, "warnings": list(extra_warnings),
           "cache_usage": cache}
    if csv is not None:
        shutil.move(str(csv), rd / "mangohud.csv")
        if csv_summary is not None:
            shutil.move(str(csv_summary), rd / "mangohud_summary.csv")
        try:
            cap = frames.capture_summary((rd / "mangohud.csv").read_text(errors="replace"), trim_start_s=trim_start_s)
            rec["metrics"] = cap["metrics"]
            rec["mangohud_system_line"] = cap["system_line"]
        except frames.LogError as ex:
            rec["warnings"].append(str(ex))
    rec["peak_rss_mib"] = {"harness": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1),
                           "largest_child_so_far": round(resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024, 1)}
    if info.get("exit_code") in (-9, 137):
        rec["warnings"].append("the command was killed (signal 9); with a memory cap in force this may be the kernel's "
                               "out-of-memory kill")
    write_json(rd / "run.json", rec)
    return rec


# ------------------------------------------------------------------------------------------------ the whole thing
def execute(spec: dict, *, say=lambda s: print(s, file=sys.stderr, flush=True)) -> dict:
    """Run spec['runs'] rounds of every variant. Returns {'groups': {name: dir}, 'invocation': id}. If it is
    interrupted or fails, the game is stopped, temporary folders and the cold caches made so far are removed, and the
    runs that finished stay on disk."""
    check_spec(spec)
    out = Path(spec["out"]) / spec["name"]
    argv_user = list(spec["argv"])
    cap = plan_cap(spec["memory_max"], setup_info.memory_limit())
    setup = setup_info.collect_setup()
    wrapper = ["mangohud"] if (spec.get("use_wrapper") and shutil.which("mangohud")) else []
    invocation = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    variants = spec["variants"] or [("main", {})]
    labels = [v[0] for v in variants]
    vmap = dict(variants)
    cache_mode = spec["cache_mode"]
    cache_root = Path(spec.get("cache_root") or (Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "tgos-gameperf"))
    inh = inherited_env(os.environ)
    groups: dict[str, Path] = {}
    caches: dict[tuple, Path] = {}
    live_caches: set[Path] = set()
    slots = schedule(labels, spec["runs"], cache_mode)
    n_groups = len({group_name(s["variant"], s["phase"]) for s in slots})
    # Runs of two sessions must never be mixed in one group (a group is one setup, measured in one go).
    for slot in slots:
        old = out / group_name(slot["variant"], slot["phase"]) / "group.json"
        if old.exists():
            raise ValueError(f"{old.parent} holds runs from an earlier session. Use another --name (runs of two sessions "
                             "would be mixed in one group), or move the old folder away")
    try:
        for i, slot in enumerate(slots, 1):
            lab, ph = slot["variant"], slot["phase"]
            gname = group_name(lab, ph)
            gdir = out / gname
            mh = Path(tempfile.mkdtemp(prefix="tgos-gameperf-mh-"))
            try:
                conf = mangohud_config(seconds=spec["seconds"], warmup=spec["warmup"], out_dir=mh, fps_limit=spec.get("fps_limit"))
                cache_env: dict = {}
                base = None
                if ph == "cold":
                    base, cache_env = make_cache(cache_root, f"{invocation}-{lab}-r{slot['round']}")
                    caches[(lab, slot["round"])] = base
                    live_caches.add(base)
                elif ph == "warm":
                    base = caches[(lab, slot["round"])]
                    cache_env = {**CACHE_FIXED, **{var: str(base / sub) for var, sub in CACHE_DIRS.items()}}
                env, removed = build_env(os.environ, config=conf, extra={**spec["env"], **vmap[lab]}, cache=cache_env)
                argv = cap["prefix"] + wrapper + argv_user
                if not (gdir / "group.json").exists():
                    design = {"seconds": spec["seconds"], "warmup": spec["warmup"], "runs_requested": spec["runs"],
                              "cache_mode": {None: "inherit", "cold": "cold", "warm": "warm"}[ph],
                              "memory_cap_bytes": cap["cap_bytes"], "memory_cap_how": cap["how"],
                              "fps_limit": spec.get("fps_limit"), "mangohud_wrapper": bool(wrapper),
                              "trim_start_s": spec["trim_start_s"], "groups_in_invocation": n_groups,
                              "hitch_rule": {"factor": frames.DEFAULT_HITCH_FACTOR, "floor_ms": frames.DEFAULT_HITCH_FLOOR_MS,
                                             "cluster_gap_s": frames.DEFAULT_CLUSTER_GAP_S}}
                    meta = new_group_meta(name=spec["name"], variant=lab, phase=ph, scene=spec["scene"], design=design,
                                          settings=spec["settings"], env={**spec["env"], **vmap[lab]}, inh=inh, removed=removed,
                                          command=argv_user, setup=setup, level=setup_info.level_of(setup),
                                          invocation=invocation, notes=spec.get("notes", ""))
                    write_json(gdir / "group.json", meta)
                groups[gname] = gdir
                rd = next_run_dir(gdir)
                say(f"[{i}/{len(slots)}] {gname} {rd.name}: starting (MangoHud logs from {max(1, spec['warmup'])} s after the "
                    f"process starts, for {spec['seconds']} s)")
                before = {"started": now_iso(), **sample_load()}
                info = run_one(argv, env, mh_dir=mh, seconds=spec["seconds"], warmup=spec["warmup"],
                               launch_timeout=spec["launch_timeout"], **spec.get("timing", {}))
                csv, csv_sum, notes = pick_csv(mh)
                usage = cache_usage(base) if base is not None else None
                rec = record_run(gdir, run_no_dir=rd, info=info, csv=csv, csv_summary=csv_sum, extra_warnings=notes,
                                 trim_start_s=spec["trim_start_s"], cache=usage, before=before)
            finally:
                shutil.rmtree(mh, ignore_errors=True)
            summarize_group(gdir)
            m = rec.get("metrics") or {}
            say(f"    {info['stopped_because']}; " + (f"{m.get('n')} frames, {m.get('avg_fps', 0):.1f} fps, 1% low "
                f"{m.get('fps_1pct_low', 0):.1f}, {m.get('hitch_events')} hitch events" if m.get("n") else "NO frame-time log")
                + (f"; cache {usage['files']} files {usage['bytes'] // 1024} KiB" if usage else ""))
            last_use = ph == "warm" or (ph == "cold" and cache_mode == "cold")
            if base is not None and last_use and not spec.get("keep_cache"):
                remove_cache(base, cache_root)
                live_caches.discard(base)
    finally:
        if not spec.get("keep_cache"):
            for b in sorted(live_caches):
                remove_cache(b, cache_root)
    return {"groups": {k: str(v) for k, v in groups.items()}, "invocation": invocation}
