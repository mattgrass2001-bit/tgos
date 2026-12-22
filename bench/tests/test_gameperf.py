"""Unit tests for the game-performance harness (bench/gameperf.py and bench/tgosbench/{frames,abtest,capture,boottime,
setup_info,gpreport}.py).

UNIT only: made-up logs, one real MangoHud 0.6.9.1 log of vkcube drawn by Mesa's software renderer in a cloud container,
and a stand-in for a game. Nothing here ran on a real PC. Run: PYTHONPATH=bench python3 -m pytest -q -p no:cacheprovider bench/tests/
"""
from __future__ import annotations

import json
import math
import os
import random
import resource
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parent.parent
FIX = Path(__file__).resolve().parent / "fixtures" / "gameperf"
sys.path.insert(0, str(BENCH))

from tgosbench import abtest, boottime, capture, frames, gpreport, setup_info  # noqa: E402
import gameperf  # noqa: E402


# ------------------------------------------------------------------------------------------------ helpers
def make_log(ft_ms, *, version: bool = False, new_columns: bool = False, step_ms: float | None = None) -> str:
    """A MangoHud log. `step_ms` makes it a sampled log (log_interval > 0): the rows are step_ms apart whatever the
    frame time says."""
    cols = ["fps", "frametime", "cpu_load"] + (["cpu_power"] if new_columns else []) + ["gpu_load", "ram_used"]
    cols += (["cpu_mhz"] if new_columns else []) + ["elapsed"]
    L = []
    if version:
        L += ["v1", "0.7.2", "---------------------SYSTEM INFO---------------------"]
    L += ["os,cpu,gpu,ram,kernel,driver,cpuscheduler", "Fake OS,Fake CPU,Fake GPU (radv),16000000,6.1,Mesa 25,"]
    if version:
        L.append("--------------------FRAME METRICS--------------------")
    L.append(",".join(cols))
    t = 100_000_000
    for x in ft_ms:
        t += int((step_ms if step_ms else x) * 1e6)
        vals = {"fps": f"{1000 / x:.2f}", "frametime": f"{x:.6f}", "cpu_load": "40.5", "cpu_power": "30", "gpu_load": "70",
                "ram_used": "0.2", "cpu_mhz": "4000", "elapsed": str(t)}
        L.append(",".join(vals[c] for c in cols))
    return "\n".join(L) + "\n"


def steady(n=2000, ms=8.0, jitter=0.0, seed=1):
    rng = random.Random(seed)
    return [ms + rng.uniform(-jitter, jitter) for _ in range(n)]


@pytest.fixture(autouse=True)
def _no_host_leak(monkeypatch):
    """The harness must never depend on the machine that runs the tests: it knows nothing about a MangoHud wrapper,
    and a variable like MANGOHUD_FPS_LIMIT in the environment of the test run must not matter. Nor may a game variable
    that the PC's own session sets (Bazzite's /etc/profile.d/steam.sh sets SDL_VIDEO_MINIMIZE_ON_FOCUS_LOSS, which the
    harness records as inherited: E-128)."""
    monkeypatch.delenv("MANGOHUD_FPS_LIMIT", raising=False)
    for k in list(os.environ):
        if k.startswith(capture._WATCH_PREFIX):
            monkeypatch.delenv(k, raising=False)


# ------------------------------------------------------------------------------------------------ parsing
def test_real_mangohud_0_6_9_log():
    text = (FIX / "mangohud-0.6.9.1-vkcube.csv").read_text()
    p = frames.parse_log(text)
    assert len(p["frametime_ms"]) == 999 and len(p["elapsed_ms"]) == 999
    assert p["system"]["os"] == "Ubuntu 24.04.5 LTS" and "cpu" in p["system"]
    assert "ram_used" in p["columns"] and "cpu_power" not in p["columns"]
    m = frames.frame_metrics(p["frametime_ms"], p["elapsed_ms"])
    assert m["per_frame_log"] is True and abs(m["coverage"] - 1.0) < 3e-4       # frame times add up to the wall clock
    assert m["avg_fps"] == pytest.approx(1000 * 999 / sum(p["frametime_ms"]))
    # MangoHud's own "Average FPS" is the mean of the fps column: never lower than frames over time (Jensen)
    fps_col = [float(ln.split(",")[0]) for ln in text.splitlines()[3:]]
    assert sum(fps_col) / len(fps_col) > m["avg_fps"]


def test_master_format_with_version_banner_and_other_columns():
    p = frames.parse_log(make_log(steady(400), version=True, new_columns=True))
    assert p["system"]["mangohud_version"] == "0.7.2" and p["system"]["gpu"] == "Fake GPU (radv)"
    assert len(p["frametime_ms"]) == 400 and p["rows_dropped"] == {}
    assert p["series"]["gpu_load"][0] == 70.0


def test_columns_are_found_by_name_not_position():
    text = make_log(steady(400)).replace("fps,frametime,cpu_load", "fps,frametime,cpu_load").replace(
        "gpu_load,ram_used,elapsed", "elapsed_pad,gpu_load,ram_used,elapsed")
    text = text.replace("70,0.2,", "9,70,0.2,")                      # an extra column in the middle
    p = frames.parse_log(text)
    assert p["series"]["gpu_load"][0] == 70.0 and len(p["elapsed_ms"]) == 400


def test_not_a_log_is_refused_and_bad_rows_are_counted():
    with pytest.raises(frames.LogError):
        frames.parse_log("hello,world\n1,2\n")
    good = make_log(steady(50))
    text = good + "1000,0,40,70,0.2,999\n" + "x,y,z\n" + "50,nan,40,70,0.2,999\n" + "50,inf,40,70,0.2,999\n"
    p = frames.parse_log(text)
    assert len(p["frametime_ms"]) == 50
    assert p["rows_dropped"] == {"short_row": 1, "not_a_number": 2, "frametime_not_positive": 1}


def test_sampled_log_is_recognised_as_not_per_frame():
    text = make_log(steady(600, ms=8.0), step_ms=100.0)               # one row per 100 ms, frame time 8 ms
    m = frames.capture_summary(text)["metrics"]
    assert m["per_frame_log"] is False and m["coverage"] == pytest.approx(0.08, abs=0.005)
    assert any("not a per-frame log" in w for w in m["warnings"])


def test_log_without_elapsed_is_flagged():
    text = make_log(steady(400)).replace(",elapsed", "")
    text = "\n".join(ln.rsplit(",", 1)[0] if i >= 3 else ln for i, ln in enumerate(text.splitlines()))
    m = frames.capture_summary(text)["metrics"]
    assert m["per_frame_log"] is None and any("elapsed" in w for w in m["warnings"])


# ------------------------------------------------------------------------------------------------ the numbers
def test_known_values_for_a_made_up_distribution():
    ft = [10.0] * 990 + [50.0] * 10                                     # 1000 frames, 10 of them slow
    m = frames.frame_metrics(ft)
    assert m["n"] == 1000 and m["duration_s"] == 10.4
    assert m["avg_fps"] == pytest.approx(1000 * 1000 / 10400)
    assert m["median_ms"] == 10.0
    assert m["p99_ms"] == pytest.approx(10.4)                           # linear interpolation: 10 + 40 * 0.01
    assert m["fps_1pct_low"] == pytest.approx(1000 / 10.4)
    assert m["fps_1pct_low_mean"] == pytest.approx(20.0)                # mean of the worst 10 frames is 50 ms
    assert m["fps_0_1pct_low_mean"] == pytest.approx(20.0)              # worst 1 frame
    assert m["p99_9_ms"] == 50.0 and m["fps_0_1pct_low"] == pytest.approx(20.0)     # not the p99 (10.4 ms, 96 fps)
    assert m["frames_over_33ms"] == 10 and m["frames_over_50ms"] == 0 and m["frames_over_100ms"] == 0
    assert m["mean_abs_delta_ms"] == pytest.approx(40 / 999)            # one step from 10 to 50, none back


def test_hitch_rule_floor_and_factor():
    # median 4 ms: 3 x median = 12 ms is below the 20 ms floor, so a 15 ms frame is not a hitch, a 25 ms one is
    ft = [4.0] * 500 + [15.0] + [4.0] * 500 + [25.0] + [4.0] * 500
    m = frames.frame_metrics(ft)
    assert m["hitch_frames"] == 1 and m["hitch_rule"]["threshold_ms"] == 20.0
    # median 16 ms: 3 x median = 48 ms rules, so 40 ms is not a hitch, 60 ms is
    ft = [16.0] * 500 + [40.0] + [16.0] * 500 + [60.0] + [16.0] * 500
    assert frames.frame_metrics(ft)["hitch_frames"] == 1


def test_hitch_events_cluster_and_keep_their_time():
    ft = [8.0] * 1000
    for i in (200, 201, 202):               # three slow frames in a row: one event
        ft[i] = 90.0
    ft[900] = 120.0                         # another, far away: a second event
    m = frames.frame_metrics(ft)
    assert m["hitch_events"] == 2 and m["hitch_frames"] == 4
    first, second = sorted(m["worst_hitches"], key=lambda e: e["at_s"])
    assert first["frames"] == 3 and first["at_s"] == pytest.approx(200 * 8 / 1000)
    assert second["longest_ms"] == 120.0
    assert m["last_hitch_at_s"] == pytest.approx((200 * 8 + 3 * 90 + 697 * 8) / 1000)
    lost = 3 * (90 - 8) + (120 - 8)
    assert m["time_lost_pct"] == pytest.approx(100 * lost / sum(ft))
    assert m["hitch_events_per_min"] == pytest.approx(2 / (sum(ft) / 60000))


def test_hitch_frames_are_one_event_when_the_pause_between_them_is_short():
    """The gap that counts is from the END of one hitch frame to the START of the next (not start to start)."""
    def events(pause_frames, hitch=200.0):
        ft = [8.0] * 1000
        ft[400] = hitch
        ft[401 + pause_frames] = hitch
        return frames.frame_metrics(ft)["hitch_events"]
    assert events(0) == 1                       # next to each other
    assert events(12) == 1                      # 96 ms of normal frames between two 200 ms frames: 96 ms < 250 ms
    assert events(40) == 2                      # 320 ms between them: two events
    assert frames.hitch_events([8.0] * 100 + [90.0] + [8.0] * 20 + [90.0] + [8.0] * 100, 8.0, 3.0, 20.0, 0.25)[0]["frames"] == 2


def test_a_file_with_frametime_but_no_fps_column_is_not_taken_for_a_log():
    with pytest.raises(frames.LogError):
        frames.parse_log("frametime,other\n8,1\n8,2\n")


def test_no_hitches_gives_zero_not_none():
    m = frames.frame_metrics(steady(1000, jitter=0.3))
    assert m["hitch_events"] == 0 and m["last_hitch_at_s"] == 0.0 and m["time_lost_pct"] == 0.0


def test_trim_start_drops_the_first_seconds_by_frame_time():
    ft = [100.0] * 10 + [8.0] * 2000            # a 1 s slow start
    m = frames.frame_metrics(ft, trim_start_s=1.0)
    assert m["n"] == 2000 and m["hitch_events"] == 0
    assert frames.frame_metrics(ft)["hitch_events"] == 1


def test_too_few_frames_and_freeze_warn():
    assert any("too few" in w for w in frames.frame_metrics(steady(50))["warnings"])
    m = frames.frame_metrics([8.0] * 400 + [3000.0])
    assert any("took 3000 ms" in w for w in m["warnings"])
    assert frames.frame_metrics([])["warnings"] == ["no frames"]


# ------------------------------------------------------------------------------------------------ statistics
def test_permutation_p_is_exact():
    assert abtest.perm_p([1, 2, 3], [4, 5, 6]) == pytest.approx(2 / 20)
    assert abtest.perm_p([1, 2, 3, 4, 5], [6, 7, 8, 9, 10]) == pytest.approx(2 / 252)
    assert abtest.perm_p([1, 2, 3, 4, 5], [1, 2, 3, 4, 5]) == 1.0
    assert abtest.perm_p([1], [2, 3]) is None
    # the smallest p of 4 against 4 runs cannot pass the corrected threshold of 4 headline metrics (0.0125)
    p4 = abtest.perm_p([1, 2, 3, 4], [5, 6, 7, 8])
    assert p4 == pytest.approx(2 / 70) and p4 > 0.0125


def test_permutation_p_monte_carlo_matches_exact():
    a, b = [10, 11, 12, 13, 14, 15], [13, 14, 15, 16, 17, 18]
    exact = abtest.perm_p(a, b)
    mc = abtest.perm_p(a, b, max_exact=1, draws=40000)
    assert mc == pytest.approx(exact, abs=0.008)
    assert abtest.perm_p(a, b, max_exact=1, draws=2000) == abtest.perm_p(a, b, max_exact=1, draws=2000)   # fixed seed


def test_too_few_runs_never_gives_a_verdict():
    r = abtest.compare_metric([100, 101, 99, 100], [150, 151, 149, 150], True, alpha=0.0125)
    assert r["verdict"].startswith("too few runs")
    r = abtest.compare_metric([100, 101, 99, 100, 100], [150, 151, 149, 150, 150], True, alpha=0.0125)
    assert r["verdict"] == "better"
    r = abtest.compare_metric([100, 101, 99, 100, 100], [150, 151, 149, 150, 150], False, alpha=0.0125)
    assert r["verdict"] == "worse"                                      # same numbers, lower is better


def test_a_change_smaller_than_the_noise_or_the_minimum_effect_is_not_called():
    a = [100.0, 100.1, 99.9, 100.0, 100.05]
    b = [x * 1.01 for x in a]                                           # +1 %: significant (p 2/252) but tiny
    r = abtest.compare_metric(a, b, True, alpha=0.0125)
    assert r["p"] < 0.0125 and r["verdict"] == "no difference found (smaller than the run-to-run noise)"
    noisy_a = [100, 140, 60, 120, 80]
    noisy_b = [x + 12 for x in noisy_a]                                 # +12 %, but the runs vary by 30 %
    assert abtest.compare_metric(noisy_a, noisy_b, True, alpha=0.5)["verdict"] == "no difference found"


def test_zero_baseline_counts():
    r = abtest.compare_metric([0, 0, 0, 0, 0], [3, 4, 3, 5, 3], False, alpha=0.0125)
    assert r["verdict"] == "worse" and r["delta_pct"] is None
    assert abtest.compare_metric([0] * 5, [0] * 5, False, alpha=0.0125)["verdict"] == "no difference found"


def test_info_metrics_have_no_verdict():
    r = abtest.compare_metric([1, 2, 3, 4, 5], [10, 20, 30, 40, 50], None, alpha=0.0125)
    assert r["verdict"] == "shown only" and r["p"] is not None


def _runs(n, fps, hitches=0.0, low=None, seed=0):
    rng = random.Random(seed)
    return [{"avg_fps": fps * (1 + rng.uniform(-.003, .003)), "fps_1pct_low": (low or fps * 0.8) * (1 + rng.uniform(-.003, .003)),
             "hitch_events_per_min": hitches, "time_lost_pct": hitches / 10} for _ in range(n)]


def test_overall_word():
    base = _runs(5, 100.0)
    assert abtest.compare_groups(base, _runs(5, 110.0, seed=1))["overall"] == "better"
    assert abtest.compare_groups(base, _runs(5, 90.0, seed=1))["overall"] == "worse"
    mixed = _runs(5, 110.0, seed=1)
    for r in mixed:
        r["hitch_events_per_min"] = 5.0
    assert abtest.compare_groups(base, mixed)["overall"] == "mixed"
    assert abtest.compare_groups(base, _runs(5, 100.0, seed=2))["overall"] == "no difference found"
    assert abtest.compare_groups(base, _runs(3, 110.0, seed=1))["overall"] == "too few runs"
    assert abtest.compare_groups(base, _runs(5, 110.0, seed=1))["alpha"] == pytest.approx(0.05 / 4)


def test_identical_setups_rarely_show_a_difference():
    """An A/A comparison (same setup twice) must come out 'no difference found' nearly always: the corrected
    threshold keeps the false-alarm rate of four metrics below the usual 5 %."""
    rng = random.Random(20261215)
    false_alarms = 0
    trials = 300
    for _ in range(trials):
        def draw():
            return [{"avg_fps": rng.gauss(100, 3), "fps_1pct_low": rng.gauss(70, 4), "hitch_events_per_min": rng.choice([0, 0, 1, 2, 4]),
                     "time_lost_pct": abs(rng.gauss(0.3, 0.2))} for _ in range(5)]
        if abtest.compare_groups(draw(), draw())["overall"] in ("better", "worse", "mixed"):
            false_alarms += 1
    assert false_alarms / trials < 0.05


# ------------------------------------------------------------------------------------------------ comparability
def _meta(**over):
    m = {"kind": "frames", "scene": "benchmark A", "design": {"seconds": 60, "warmup": 10, "cache_mode": "inherit",
                                                                "memory_cap_bytes": 8 * 1024 ** 3, "invocation": "x",
                                                                "groups_in_invocation": 2, "runs_requested": 5},
         "settings": {"vsync": "off"}, "env": {}, "inherited_env": {},
         "setup": {"kernel_release": "6.1", "gpus": ["1002:7550 amdgpu"], "cpu_governor": "performance", "loadavg_1m": 0.1,
                   "mem_available_kib": 1}}
    for k, v in over.items():
        m[k] = v
    return m


def test_same_configuration_is_comparable_and_says_so():
    c = abtest.comparable(_meta(), _meta(design={**_meta()["design"], "invocation": "y", "runs_requested": 9}), [])
    assert c["ok"] and c["same_configuration"]


def test_a_stray_difference_makes_the_groups_not_comparable():
    b = _meta(setup={**_meta()["setup"], "kernel_release": "6.2"})
    c = abtest.comparable(_meta(), b, ["env:"])
    assert not c["ok"] and c["stray"] == ["setup:kernel_release"]
    assert abtest.comparable(_meta(), b, ["setup:kernel_release"])["ok"]
    assert not abtest.comparable(_meta(), _meta(scene="benchmark B"), [])["ok"]
    assert not abtest.comparable(_meta(), _meta(settings={"vsync": "on"}), [])["ok"]
    assert not abtest.comparable(_meta(), _meta(design={**_meta()["design"], "memory_cap_bytes": None}), [])["ok"]


def test_declared_variable_by_prefix_and_unused_declaration():
    b = _meta(env={"RADV_PERFTEST": "gpl"})
    c = abtest.comparable(_meta(), b, ["env:"])
    assert c["ok"] and c["variable"] == ["env:RADV_PERFTEST"]
    c = abtest.comparable(_meta(), _meta(), ["env:FOO"])
    assert c["declared_but_equal"] == ["env:FOO"]
    # an environment variable that only the caller's shell had set is a difference too
    assert not abtest.comparable(_meta(), _meta(inherited_env={"DXVK_ASYNC": "1"}), [])["ok"]


# ------------------------------------------------------------------------------------------------ small helpers
def test_parse_size_variant_and_pairs():
    assert capture.parse_size("8G") == 8 * 1024 ** 3 and capture.parse_size("512m") == 512 * 1024 ** 2
    assert capture.parse_size("1.5GiB") == int(1.5 * 1024 ** 3) and capture.parse_size("none") is None
    for bad in ("lots", "8", "0", "", "G", "-8G"):
        with pytest.raises(ValueError):
            capture.parse_size(bad)                    # a bare 8 would be 8 bytes: a unit is required
    assert capture.parse_variant("B:RADV_PERFTEST=gpl,nggc,X=1") == ("B", {"RADV_PERFTEST": "gpl,nggc", "X": "1"})
    assert capture.parse_variant("B:RADV_PERFTEST=gpl,X=1") == ("B", {"RADV_PERFTEST": "gpl", "X": "1"})
    assert capture.parse_variant("A") == ("A", {}) and capture.parse_variant("A:") == ("A", {})
    with pytest.raises(ValueError):
        capture.parse_variant("a b:X=1")
    with pytest.raises(ValueError):
        capture.parse_pairs(["nokey"], "--env")


def test_schedule_alternates_and_reverses():
    s = capture.schedule(["A", "B"], 4, "inherit")
    assert [x["variant"] for x in s] == list("ABBAABBA")
    s = capture.schedule(["A"], 2, "cold+warm")
    assert [(x["round"], x["phase"]) for x in s] == [(1, "cold"), (1, "warm"), (2, "cold"), (2, "warm")]
    assert [x["phase"] for x in capture.schedule(["A"], 2, "cold")] == ["cold", "cold"]


def test_mangohud_config_logs_every_frame_and_starts_after_the_warm_up():
    c = capture.mangohud_config(seconds=60, warmup=10, out_dir="/x/y")
    assert c == "fps_only,log_interval=0,autostart_log=10,log_duration=60,output_folder=/x/y"
    assert "autostart_log=1," in capture.mangohud_config(seconds=5, warmup=0, out_dir="/x")      # 0 would mean "never"
    assert capture.mangohud_config(seconds=5, warmup=1, out_dir="/x", fps_limit=60).endswith(",fps_limit=60")


def test_environment_of_the_game(monkeypatch):
    base = {"PATH": "/bin", "MANGOHUD_FPS_LIMIT": "30", "DXVK_HUD": "fps"}
    env, removed = capture.build_env(base, config="CFG", extra={"RADV_PERFTEST": "gpl", "MESA_SHADER_CACHE_DIR": "/mine"},
                                     cache={"MESA_SHADER_CACHE_DIR": "/cold"})
    assert removed == ["MANGOHUD_FPS_LIMIT"] and "MANGOHUD_FPS_LIMIT" not in env
    assert env["MANGOHUD"] == "1" and env["MANGOHUD_CONFIG"] == "CFG" and env["DXVK_HUD"] == "fps"
    assert env["MESA_SHADER_CACHE_DIR"] == "/mine"                      # what the person asked for wins over the cold cache
    assert base["MANGOHUD_FPS_LIMIT"] == "30"                           # the caller's environment is not changed


def test_inherited_env_keeps_settings_and_drops_paths(monkeypatch):
    monkeypatch.setenv("HOME", "/home/alice")
    inh = capture.inherited_env({"DXVK_HUD": "fps", "WINEPREFIX": "/home/alice/p", "STEAM_COMPAT_DATA_PATH": "/home/alice/x",
                                 "MANGOHUD_FPS_LIMIT": "30", "RADV_DEBUG": "/home/alice/log", "HOSTNAME": "pc", "PATH": "/bin",
                                 "MANGOHUD": "1", "MANGOHUD_CONFIG": "cpu_stats", "MANGOHUD_DLSYM": "1"})
    # the harness sets MANGOHUD and MANGOHUD_CONFIG itself, so they are not "the caller's"; another MangoHud variable is
    assert inh == {"DXVK_HUD": "fps", "RADV_DEBUG": "~/log", "MANGOHUD_DLSYM": "1"}


# ------------------------------------------------------------------------------------------------ shader cache
def test_cache_made_counted_and_removed_only_when_ours(tmp_path):
    root = tmp_path / "cache"
    base, env = capture.make_cache(root, "r1")
    assert (root / capture.MARKER).is_file()
    # the variables that make four graphics stacks write their shader caches where the harness can count and remove them
    assert {k: v for k, v in env.items() if k in capture.CACHE_FIXED} == {
        "MESA_SHADER_CACHE_DISABLE": "false", "__GL_SHADER_DISK_CACHE": "1", "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP": "1"}
    assert {k: Path(v).relative_to(base).as_posix() for k, v in env.items() if k not in capture.CACHE_FIXED} == {
        "MESA_SHADER_CACHE_DIR": "mesa", "DXVK_STATE_CACHE_PATH": "dxvk", "VKD3D_SHADER_CACHE_PATH": "vkd3d",
        "__GL_SHADER_DISK_CACHE_PATH": "nvidia"}
    assert all(Path(v).is_dir() for k, v in env.items() if k in capture.CACHE_DIRS)
    assert capture.cache_usage(base) == {"files": 0, "bytes": 0, "by_dir": {s: {"files": 0, "bytes": 0} for s in capture.CACHE_DIRS.values()}}
    (base / "mesa" / "ab").mkdir()
    (base / "mesa" / "ab" / "x.bin").write_bytes(b"1234")
    (base / "dxvk" / "g.dxvk-cache").write_bytes(b"12")
    u = capture.cache_usage(base)
    assert u["files"] == 2 and u["bytes"] == 6 and u["by_dir"]["mesa"]["files"] == 1
    assert capture.remove_cache(base, root) and not base.exists()
    # something that this harness did not make is never deleted
    foreign = tmp_path / "steam" / "shadercache"
    foreign.mkdir(parents=True)
    (foreign / "keep").write_text("x")
    assert not capture.remove_cache(foreign, tmp_path / "steam")           # no marker
    assert not capture.remove_cache(tmp_path, root)                         # outside the root
    assert not capture.remove_cache(root, root)                             # the root itself
    assert (foreign / "keep").exists() and root.exists()
    # a link inside the root that points out of it is not followed
    link = root / "linked"
    link.symlink_to(foreign, target_is_directory=True)
    assert not capture.remove_cache(link, root) and (foreign / "keep").exists()


# ------------------------------------------------------------------------------------------------ the memory cap
def test_memory_cap_plans(tmp_path):
    GiB = 1024 ** 3
    ok = type("R", (), {"returncode": 0, "stderr": "", "stdout": str(8 * GiB) + "\n"})()
    bad = type("R", (), {"returncode": 1, "stderr": "Failed to connect to bus", "stdout": ""})()
    loose = type("R", (), {"returncode": 0, "stderr": "", "stdout": "max\n"})()
    assert capture.plan_cap(None, None)["prefix"] == []
    assert capture.plan_cap(8 * GiB, 4 * GiB)["prefix"] == []                # the machine already caps below 8 GiB
    p = capture.plan_cap(8 * GiB, None, which=lambda c: "/usr/bin/systemd-run", run=lambda *a, **k: ok)
    assert p["prefix"][:4] == ["systemd-run", "--user", "--scope", "--quiet"] and f"MemoryMax={8 * GiB}" in p["prefix"]
    assert "MemorySwapMax=0" in p["prefix"] and p["prefix"][-1] == "--"
    with pytest.raises(capture.CapError, match="systemd-run is not here"):
        capture.plan_cap(8 * GiB, None, which=lambda c: None)
    with pytest.raises(capture.CapError, match="Failed to connect"):
        capture.plan_cap(8 * GiB, None, which=lambda c: "/x", run=lambda *a, **k: bad)
    # systemd-run succeeded but the kernel holds another limit than the one asked for: not a cap
    with pytest.raises(capture.CapError, match="reads 'max'"):
        capture.plan_cap(8 * GiB, None, which=lambda c: "/x", run=lambda *a, **k: loose)
    with pytest.raises(capture.CapError):                                     # a cap that is too loose does not count
        capture.plan_cap(8 * GiB, 16 * GiB, which=lambda c: None)


def test_memory_limit_walks_up_the_cgroup_tree(tmp_path):
    root = tmp_path / "cg"
    (root / "a" / "b").mkdir(parents=True)
    (root / "a" / "memory.max").write_text("8589934592\n")
    (root / "a" / "b" / "memory.max").write_text("max\n")
    proc = tmp_path / "cgroup"
    proc.write_text("0::/a/b\n")
    assert setup_info.memory_limit(str(root), str(proc)) == 8589934592
    (root / "a" / "b" / "memory.max").write_text("4294967296\n")
    assert setup_info.memory_limit(str(root), str(proc)) == 4294967296
    proc.write_text("4:memory:/x\n")                                         # cgroup v1: not handled, says so by returning None
    assert setup_info.memory_limit(str(root), str(proc)) is None


def test_the_cli_refuses_to_run_without_the_cap_it_cannot_apply(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(capture.shutil, "which", lambda c: None)
    monkeypatch.setattr(setup_info, "memory_limit", lambda *a, **k: None)
    with pytest.raises(SystemExit) as e:
        gameperf.main(["run", "--name", "x", "--scene", "s", "--out", str(tmp_path), "--", "true"])
    assert e.value.code == 2 and "systemd-run is not here" in capsys.readouterr().err
    assert not (tmp_path / "x").exists()


# ------------------------------------------------------------------------------------------------ what is recorded
def _fake_machine(tmp_path, cmdline):
    proc, sysd, etc = tmp_path / "proc", tmp_path / "sys", tmp_path / "etc"
    (proc / "sys/kernel").mkdir(parents=True)
    (proc / "sys/kernel/osrelease").write_text("6.17.1-300.tgos\n")
    (proc / "cmdline").write_text(cmdline + "\n")
    (proc / "cpuinfo").write_text("processor : 0\nmodel name : Test CPU 9000\nprocessor : 1\nmodel name : Test CPU 9000\n")
    (proc / "meminfo").write_text("MemTotal: 32000000 kB\nMemAvailable: 30000000 kB\nSwapTotal: 8000000 kB\n")
    (proc / "loadavg").write_text("0.52 0.4 0.3 1/200 999\n")
    (proc / "self").mkdir()
    (proc / "self/cgroup").write_text("0::/\n")
    cf = sysd / "devices/system/cpu/cpu0/cpufreq"
    cf.mkdir(parents=True)
    (cf / "scaling_governor").write_text("performance\n")
    (cf / "energy_performance_preference").write_text("performance\n")
    dev = sysd / "class/drm/card0/device"
    dev.mkdir(parents=True)
    (dev / "vendor").write_text("0x1002\n")
    (dev / "device").write_text("0x7550\n")
    drv = tmp_path / "drivers/amdgpu"
    drv.mkdir(parents=True)
    (dev / "driver").symlink_to(drv)
    (sysd / "class/drm/card0-DP-1").mkdir()
    (sysd / "class/drm/renderD128").mkdir()
    etc.mkdir()
    (etc / "os-release").write_text('PRETTY_NAME="TGOS test"\nIMAGE_VERSION=0.1.9\nID=fedora\n')
    return dict(proc=str(proc), sys_root=str(sysd), etc=str(etc), cgroup_root=str(tmp_path / "cg"))


def test_setup_is_recorded_without_anything_private(tmp_path):
    uuid = "0a1b2c3d-1111-2222-3333-444455556666"
    cmd = (f"BOOT_IMAGE=(hd0,gpt2)/ostree/default-abc/vmlinuz root=UUID={uuid} ostree=/ostree/boot.1/default/abc/0 "
           f"rd.luks.uuid={uuid} resume=/dev/disk/by-id/ata-DISK1234 tgos.mode=protected amdgpu.ppfeaturemask=0xffffffff quiet")
    s = setup_info.collect_setup(**_fake_machine(tmp_path, cmd), run=lambda c, timeout=10, any_rc=False: {"systemd-detect-virt": "none", "powerprofilesctl": "performance"}.get(c[0]))
    assert s["cmdline"] == "tgos.mode=protected amdgpu.ppfeaturemask=0xffffffff quiet" and s["tgos_mode"] == "protected"
    assert len(s["cmdline_sha256"]) == 12
    assert s["gpus"] == ["1002:7550 amdgpu"] and s["cpu_model"] == "Test CPU 9000" and s["cpu_threads"] == 2
    assert s["cpu_governor"] == "performance" and s["os_image_version"] == "0.1.9" and s["power_profile"] == "performance"
    assert s["virtualization"] == "none" and s["mem_total_kib"] == 32000000 and s["loadavg_1m"] == 0.52
    blob = json.dumps(s)
    assert uuid not in blob and "ata-DISK" not in blob and "ostree=" not in blob


def test_different_kernel_lines_never_look_the_same(tmp_path):
    a = setup_info.filter_cmdline("quiet root=UUID=aaaaaaaa-1111-2222-3333-444455556666")
    b = setup_info.filter_cmdline("quiet root=UUID=bbbbbbbb-1111-2222-3333-444455556666")
    assert a["cmdline"] == b["cmdline"] == "quiet" and a["cmdline_sha256"] != b["cmdline_sha256"]
    # a word that nobody listed is not written out either (it could name a disk, a user or a service), but it still
    # changes the hash, so two groups that differ in it are not comparable without --vary setup:cmdline_sha256
    c = setup_info.filter_cmdline("quiet foo=secret-name --addr 10.1.2.3:2024")
    assert c["cmdline"] == "quiet" and c["cmdline_sha256"] not in (a["cmdline_sha256"], b["cmdline_sha256"])
    assert not abtest.comparable({"setup": a}, {"setup": c}, [])["ok"]


def test_scrub(monkeypatch):
    monkeypatch.setenv("HOME", "/home/alice")
    t = setup_info.scrub("/home/alice/games/x /var/home/bob/y 0a1b2c3d-1111-2222-3333-444455556666 aa:bb:cc:dd:ee:ff ok")
    assert t == "~/games/x ~/y <uuid> <mac> ok"


def test_scrub_removes_a_home_folder_that_is_not_under_home(monkeypatch):
    monkeypatch.setenv("HOME", "/srv/people/carol")
    assert setup_info.scrub("/srv/people/carol/games/x ok") == "~/games/x ok"
    assert gpreport.display_path("/srv/people/carol/results") == "~/results"


def test_scrub_and_display_path_with_a_home_behind_a_link(tmp_path, monkeypatch):
    """TGOS (Fedora Atomic): /home is a link to /var/home, so HOME is /home/NAME and a resolved path is /var/home/NAME/...
    Both forms must become '~', not '/var~' (E-128: the first PC run printed '/var~/...'). The same for a home that is
    not below /home and is reached through a link."""
    monkeypatch.setenv("HOME", "/home/alice")                           # the TGOS layout, on any machine
    assert setup_info.scrub("/var/home/alice/x and /home/alice/y") == "~/x and ~/y"
    with monkeypatch.context() as m:                                    # where /home is not a link (GitHub's CI): the
        m.setattr(os.path, "realpath", lambda p, *a, **k: p)            # pattern must come before the plain HOME
        assert setup_info.scrub("/var/home/alice/x and /home/alice/y") == "~/x and ~/y"
    real = tmp_path / "data" / "people" / "carol"
    (real / "results").mkdir(parents=True)
    (tmp_path / "people").symlink_to(tmp_path / "data" / "people")
    monkeypatch.setenv("HOME", str(tmp_path / "people" / "carol"))
    (tmp_path / "elsewhere").mkdir()
    monkeypatch.chdir(tmp_path / "elsewhere")                           # not above the home: display_path must scrub
    assert setup_info.scrub(f"{real}/games/x and {tmp_path}/people/carol/y") == "~/games/x and ~/y"
    assert gpreport.display_path(tmp_path / "people" / "carol" / "results") == "~/results"


def test_scrub_removes_a_whole_home_in_one_pass(monkeypatch):
    """Review of E-128: HOME and the general pattern in two passes left a nested HOME's name behind (pattern first) or
    wrote '/var~' (HOME first). One pass from left to right, with HOME tried first at each place, does neither."""
    tgos = lambda p, *a, **k: "/var" + p if p.startswith("/home/") else p      # /home is a link to /var/home
    plain = lambda p, *a, **k: p                                                # /home is a folder (GitHub's CI)
    for realpath in (tgos, plain):
        with monkeypatch.context() as m:
            m.setattr(os.path, "realpath", realpath)
            m.setenv("HOME", "/home/staff/a.smith")                             # a home below /home/GROUP
            assert setup_info.scrub("/home/staff/a.smith/x") == "~/x"
            m.setenv("HOME", "/home/al ice")                                    # a space in the name
            assert setup_info.scrub("/home/al ice/x") == "~/x"
            m.setenv("HOME", "/home/al")                                        # HOME is the start of another name
            assert setup_info.scrub("/home/alice/x and /home/al/y") == "~/x and ~/y"
            m.setenv("HOME", "/export/home/carol")                              # /home/... inside HOME
            assert setup_info.scrub("/export/home/carol/x") == "~/x"
            m.setenv("HOME", "/home/alice")                                     # punctuation after a path stays
            assert setup_info.scrub("'/home/alice' \"/home/bob\", /home/alice/x, (/home/bob).") == "'~' \"~\", ~/x, (~)."
            assert setup_info.scrub("/home/o'bob/x /home/[bob]/y") == "~/x ~]/y"          # inside a name: it goes
            m.setenv("HOME", "/home/staff/a.smith")                             # a full stop after HOME, review of E-128
            assert setup_info.scrub("saved in /home/staff/a.smith. Then /home/staff/a.smith.old/x") == "saved in ~. Then ~/x"
            m.setenv("HOME", "/u/carol")                                        # a folder named after HOME goes too
            assert setup_info.scrub("/u/carol-games/x and /u/carol.") == "~/x and ~."
            m.setenv("HOME", "/")                                               # no HOME at all: nothing is cut
            assert setup_info.scrub("/usr/bin/x --y 1") == "/usr/bin/x --y 1"
    with monkeypatch.context() as m:
        m.setattr(os.path, "realpath", tgos)
        m.setenv("HOME", "/home/staff/a.smith")
        assert setup_info.scrub("/var/home/staff/a.smith/x") == "~/x"


def test_display_path_from_a_folder_above_the_home(tmp_path, monkeypatch):
    """Review of E-128: run from / or /home, the relative form 'home/NAME/x' named the person."""
    home = tmp_path / "people" / "carol"
    (home / "results").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.chdir(tmp_path)
    assert gpreport.display_path(home / "results") == "~/results"
    assert gpreport.display_path(tmp_path / "people") == "people"                # not below the home: relative
    monkeypatch.chdir(home)
    assert gpreport.display_path(home / "results") == "results"                 # in the home itself: relative
    monkeypatch.chdir("/")
    assert gpreport.display_path(home / "results") == "~/results"
    assert gpreport.display_path("/home/bob/x") == "~/x"                        # another person's home, from /
    (home / "tgos" / "results").mkdir(parents=True)
    monkeypatch.chdir(home / "tgos")                                            # the usual case: a short relative path
    assert gpreport.display_path(home / "tgos" / "results") == "results"


def test_scrub_with_a_home_that_resolves_to_its_own_parent(tmp_path, monkeypatch):
    """The longer form of HOME goes first: here HOME is a link to '..', so its resolved form is a prefix of it."""
    (tmp_path / "u").mkdir()
    (tmp_path / "u" / "carol").symlink_to("..")
    monkeypatch.setenv("HOME", str(tmp_path / "u" / "carol"))
    assert setup_info.scrub(f"{tmp_path}/u/carol/x") == "~/x"


def test_level_is_decided_by_the_harness():
    phys = {"virtualization": "none", "gpus": ["1002:7550 amdgpu"]}
    assert setup_info.level_of(phys) == {"level": "PHYSICAL", "software_rendered": False, "software_rendered_reason": None}
    assert setup_info.level_of({"virtualization": "kvm", "gpus": ["1002:7550 amdgpu"]})["level"] == "VIRTUAL"
    assert setup_info.level_of({"virtualization": "none", "gpus": []})["software_rendered"] is True
    assert setup_info.level_of(phys, {"gpu": "llvmpipe (LLVM 20)"})["software_rendered"] is True
    assert setup_info.level_of({"virtualization": None, "gpus": ["x"]})["level"] == "UNKNOWN"
    assert setup_info.level_of(None, {"gpu": "NVIDIA GeForce"}) == {"level": "UNKNOWN", "software_rendered": False,
                                                                     "software_rendered_reason": None}


# ------------------------------------------------------------------------------------------------ running a command
def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:
        return Path(f"/proc/{pid}/stat").read_text().split()[2] != "Z"
    except OSError:
        return False


def _fake_env(tmp_path, mh, **extra):
    env = dict(os.environ, MANGOHUD_CONFIG=capture.mangohud_config(seconds=5, warmup=1, out_dir=mh), MANGOHUD="1", HOME="/home/alice")
    env.update(extra)
    return env


FAKE = [sys.executable, str(FIX / "fake_game.py")]
FAST = dict(grace=0.2, term_wait=1.5, poll=0.05, slack=0.5)


def test_run_one_stops_the_whole_group_it_started_and_nothing_else(tmp_path):
    sentinel = subprocess.Popen(["sleep", "300"], start_new_session=True)       # not ours: must survive
    try:
        mh = tmp_path / "mh"
        pids = tmp_path / "pids"
        info = capture.run_one(FAKE, _fake_env(tmp_path, mh, FAKE_PIDFILE=str(pids)), mh_dir=mh, seconds=5, warmup=1,
                               launch_timeout=10, **FAST)
        game, child = map(int, pids.read_text().split())
        assert info["stopped_because"] == "MangoHud finished its log" and info["stop"] == "terminated"
        assert not _alive(game) and not _alive(child)                       # the game and what it started are gone
        assert _alive(sentinel.pid)                                         # and only those
        assert "/home/alice" not in " ".join(info["output_tail"]) and "HOME is ~" in " ".join(info["output_tail"])
    finally:
        sentinel.kill()
        sentinel.wait()


def test_run_one_kills_a_game_that_ignores_sigterm(tmp_path):
    mh = tmp_path / "mh"
    pids = tmp_path / "pids"
    t0 = time.monotonic()
    info = capture.run_one(FAKE, _fake_env(tmp_path, mh, FAKE_MODE="ignore-term", FAKE_PIDFILE=str(pids)), mh_dir=mh, seconds=5,
                           warmup=1, launch_timeout=10, grace=0.2, term_wait=0.5, poll=0.05, slack=0.5)
    game, child = map(int, pids.read_text().split())
    assert info["stop"] == "killed" and not _alive(game) and not _alive(child) and time.monotonic() - t0 < 8


def test_run_one_gives_up_when_no_log_ever_appears(tmp_path):
    mh = tmp_path / "mh"
    t0 = time.monotonic()
    info = capture.run_one(FAKE, _fake_env(tmp_path, mh, FAKE_MODE="never"), mh_dir=mh, seconds=1, warmup=1, launch_timeout=1, **FAST)
    assert info["stopped_because"].startswith("no finished log after 3.5 s") and time.monotonic() - t0 < 8


def test_the_largest_of_several_logs_is_used_and_a_kill_is_reported(tmp_path):
    mh = tmp_path / "mh"
    mh.mkdir()
    (mh / "game_a.csv").write_text(make_log(steady(400)))
    (mh / "game_b.csv").write_text(make_log(steady(900)))
    log, summ, notes = capture.pick_csv(mh)
    assert log.name == "game_b.csv" and summ is None and notes == ["MangoHud wrote 2 logs; the largest was used"]
    gdir = tmp_path / "g"
    for code, expect in ((-9, True), (137, True), (-15, False), (0, False)):
        rec = capture.record_run(gdir, run_no_dir=gdir / "runs" / f"run-{abs(code):02d}",
                                 info={"exit_code": code, "stopped_because": "x", "stop": "y", "wall_seconds": 1, "output_tail": []},
                                 csv=None, csv_summary=None, extra_warnings=[], trim_start_s=0.0, cache=None, before={})
        assert any("killed (signal 9)" in w for w in rec["warnings"]) is expect


def test_a_command_that_ends_by_itself(tmp_path):
    mh = tmp_path / "mh"
    info = capture.run_one(FAKE, _fake_env(tmp_path, mh, FAKE_MODE="log-then-exit"), mh_dir=mh, seconds=5, warmup=1, launch_timeout=10, **FAST)
    assert info["exit_code"] == 0
    log, summ, notes = capture.pick_csv(mh)
    assert log is not None and summ is not None and notes == []
    # a game that closes itself a moment after the log is complete is given the time to do it (it exits with 0, it is not killed)
    info = capture.run_one(FAKE, _fake_env(tmp_path, tmp_path / "mh3", FAKE_MODE="log-then-exit-late", FAKE_EXIT_AFTER="1"),
                           mh_dir=tmp_path / "mh3", seconds=5, warmup=1, launch_timeout=10, grace=3.0, term_wait=1.5, poll=0.05, slack=0.5)
    assert info["exit_code"] == 0 and info["stop"] == "exited"
    info = capture.run_one(FAKE, _fake_env(tmp_path, tmp_path / "mh2", FAKE_MODE="no-log"), mh_dir=tmp_path / "mh2", seconds=5, warmup=1,
                           launch_timeout=10, **FAST)
    assert info["exit_code"] == 3 and capture.pick_csv(tmp_path / "mh2")[2] == ["MangoHud wrote no log"]


# ------------------------------------------------------------------------------------------------ whole runs
def _spec(tmp_path, **over):
    spec = {"name": "t", "out": str(tmp_path / "out"), "scene": "fake scene", "argv": FAKE, "runs": 2, "seconds": 5, "warmup": 1,
            "launch_timeout": 10, "cache_mode": "inherit", "cache_root": str(tmp_path / "cache"), "keep_cache": False,
            "variants": [], "env": {}, "settings": {"vsync": "off"}, "memory_max": None, "fps_limit": None, "trim_start_s": 0.0,
            "use_wrapper": False, "notes": "", "timing": FAST}
    spec.update(over)
    return spec


VM_SETUP = {"os": "Test OS", "kernel_release": "6.1", "virtualization": "kvm", "gpus": ["1002:7550 amdgpu"], "loadavg_1m": 0.1}


@pytest.fixture
def vm_setup(monkeypatch):
    """The setup of a made-up machine, so that a test does not depend on the one that runs it."""
    monkeypatch.setattr(setup_info, "collect_setup", lambda **k: dict(VM_SETUP))
    monkeypatch.setattr(setup_info, "memory_limit", lambda *a, **k: None)


def test_execute_alternating_variants_end_to_end(tmp_path, monkeypatch, vm_setup):
    monkeypatch.setenv("HOME", "/home/alice")
    monkeypatch.setenv("DXVK_HUD", "fps")
    orderfile = tmp_path / "order"
    before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024      # the harness runs in this process: its peak includes every earlier test
    spec = _spec(tmp_path, runs=5, env={"FAKE_ORDERFILE": str(orderfile)},
                 variants=[("A", {"FAKE_FRAME_MS": "8.0", "FAKE_ID": "A"}), ("B", {"FAKE_FRAME_MS": "7.0", "FAKE_ID": "B"})])
    res = capture.execute(spec, say=lambda s: None)
    a, b = res["groups"]["A"], res["groups"]["B"]
    ga, gb = gpreport.load_group(a), gpreport.load_group(b)
    assert len(ga["runs"]) == len(gb["runs"]) == 5 and ga["meta"]["env"]["FAKE_FRAME_MS"] == "8.0"
    assert ga["meta"]["inherited_env"] == {"DXVK_HUD": "fps"} and ga["meta"]["settings"] == {"vsync": "off"}
    assert ga["runs"][0]["avg_fps"] == pytest.approx(125, rel=0.03) and gb["runs"][0]["avg_fps"] == pytest.approx(142.9, rel=0.03)
    assert ga["meta"]["design"]["memory_cap_how"].startswith("none")
    # the raw logs are kept, the run records say how each ended and how much memory the harness used
    r1 = json.loads(Path(a, "runs/run-01/run.json").read_text())
    assert (Path(a) / "runs/run-01/mangohud.csv").is_file() and r1["peak_rss_mib"]["harness"] < before + 300
    assert orderfile.read_text() == "ABBAABBAAB"                         # alternating, reversed every second round
    res_cmp = gpreport.compare_dirs(a, b, vary=["env:FAKE_FRAME_MS", "env:FAKE_ID"])
    assert gpreport.compare_dirs(a, b, vary=["env:FAKE_FRAME_MS"])["comparable"]["stray"] == ["env:FAKE_ID"]
    assert res_cmp["overall"] == "better" and res_cmp["interleaved"] is True
    assert res_cmp["headline"]["avg_fps"]["verdict"] == "better"
    assert ga["meta"]["setup"] and gpreport.load_group(a)["summary"]["mangohud"]["gpu"] == "Fake GPU"
    # without declaring the variable the same groups are refused
    assert gpreport.compare_dirs(a, b, vary=[])["overall"] == "not comparable"
    text = gpreport.render_compare(res_cmp)
    assert "Overall: **better**" in text and "- Level of A: **VIRTUAL**" in text and "- Level of B: **VIRTUAL**" in text
    assert "A and B were run in one invocation, alternating: yes" in text
    # nothing private reached the files
    blob = "".join(p.read_text() for p in Path(spec["out"]).rglob("*") if p.is_file())
    assert "alice" not in blob


def test_execute_shader_stalls_cold_against_warm(tmp_path, vm_setup):
    spec = _spec(tmp_path, runs=5, cache_mode="cold+warm", env={"FAKE_COLD_HITCHES": "6"})
    res = capture.execute(spec, say=lambda s: None)
    cold, warm = res["groups"]["main-cold"], res["groups"]["main-warm"]
    cmp = gpreport.compare_dirs(cold, warm, vary=[], focus="stalls")
    assert cmp["cold_proven"] is True and cmp["cold_cache_files"] == [1] * 5
    # the warm runs record what their cache held too (they reused the one the cold run filled)
    assert [r["cache_usage"]["files"] for r in gpreport.load_group(warm)["summary"]["runs"]] == [1] * 5
    assert cmp["overall"] == "better" and cmp["headline"]["hitch_events_per_min"]["verdict"] == "better"
    assert gpreport.load_group(cold)["runs"][0]["hitch_events"] == 6 and gpreport.load_group(warm)["runs"][0]["hitch_events"] == 0
    # the harness removed the cache directories it made, and nothing else
    assert list((tmp_path / "cache").glob("*")) == [tmp_path / "cache" / capture.MARKER]
    # a cold group in which nothing was written to the cache is not shown to be cold
    for rj in Path(cold).glob("runs/run-0[12]/run.json"):
        d = json.loads(rj.read_text())
        d["cache_usage"] = {"files": 0, "bytes": 0}
        rj.write_text(json.dumps(d))
    capture.summarize_group(Path(cold))
    cmp = gpreport.compare_dirs(cold, warm, vary=[], focus="stalls")
    assert cmp["overall"] == "cold not proven" and "not shown to be cold" in gpreport.render_compare(cmp)


def test_a_run_without_a_log_is_recorded_as_failed(tmp_path):
    spec = _spec(tmp_path, runs=1, env={"FAKE_MODE": "no-log"})
    res = capture.execute(spec, say=lambda s: None)
    sm = json.loads((Path(res["groups"]["main"]) / "summary.json").read_text())
    assert sm["n_runs"] == 1 and sm["n_ok"] == 0 and "MangoHud wrote no log" in sm["runs"][0]["warnings"]
    assert "/home/" not in json.dumps(sm)


# ------------------------------------------------------------------------------------------------ analyse logs by hand
def test_analyze_a_real_log_and_add_a_second_run(tmp_path, capsys):
    out = tmp_path / "res"
    log = FIX / "mangohud-0.6.9.1-vkcube.csv"
    assert gameperf.main(["analyze", "--name", "n", "--scene", "vkcube", "--out", str(out), str(log)]) == 0
    assert gameperf.main(["analyze", "--name", "n", "--scene", "vkcube", "--out", str(out), str(log)]) == 0
    g = gpreport.load_group(out / "n" / "main")
    assert len(g["runs"]) == 2 and g["meta"]["setup"] is None
    rep = (out / "n" / "main" / "report.md").read_text()
    assert "**UNKNOWN**" in rep and "What this does not show" in rep and "| avg_fps | 2 |" in rep
    assert (out / "n" / "main" / "runs" / "run-01" / "mangohud.csv").read_text() == log.read_text()
    with pytest.raises(SystemExit) as e:
        gameperf.main(["analyze", "--name", "n", "--scene", "x", "--out", str(out), str(tmp_path / "missing.csv")])
    assert e.value.code == 2


def test_launch_options_line(tmp_path, capsys):
    assert gameperf.main(["launch-options", "--seconds", "45", "--warmup", "8", "--folder", str(tmp_path / "cap")]) == 0
    o = capsys.readouterr().out
    assert f"MANGOHUD=1 MANGOHUD_CONFIG=fps_only,log_interval=0,autostart_log=8,log_duration=45,output_folder={tmp_path}/cap mangohud %command%" in o


# ------------------------------------------------------------------------------------------------ boot time
REAL_PC = ("Startup finished in 13.817s (firmware) + 5.997s (loader) + 3.540s (kernel) + 3.605s (initrd) + 11.565s (userspace) = 38.525s \n"
           "graphical.target reached after 11.564s in userspace.")
LAB_VM = ("Startup finished in 868ms (kernel) + 2.490s (initrd) + 8.781s (userspace) = 12.139s \n"
          "multi-user.target reached after 8.780s in userspace.")


def test_systemd_analyze_time_real_outputs():
    d = boottime.parse_analyze_time(REAL_PC)
    assert d == {"finished": True, "firmware_s": 13.817, "loader_s": 5.997, "kernel_s": 3.54, "initrd_s": 3.605, "userspace_s": 11.565,
                 "total_s": 38.525, "target": "graphical.target", "target_reached_s": 11.564, "kernel_initrd_s": 7.145}
    d = boottime.parse_analyze_time(LAB_VM)
    assert d["kernel_s"] == 0.868 and "firmware_s" not in d and d["kernel_initrd_s"] == pytest.approx(3.358)


def test_systemd_durations_and_odd_outputs():
    assert boottime.parse_duration("1min 5.2s") == 65.2 and boottime.parse_duration("100us") == 0.0001
    assert boottime.parse_duration("1h 2min 3s") == 3723.0 and boottime.parse_duration("884ms") == 0.884
    with pytest.raises(ValueError):
        boottime.parse_duration("soon")
    d = boottime.parse_analyze_time("Startup finished in 1min 5.2s (userspace)\nmulti-user.target reached after 1min 5s in userspace.")
    assert d["userspace_s"] == 65.2 and d["total_s"] == 65.2 and d["target_reached_s"] == 65.0
    assert boottime.parse_analyze_time("Bootup is not yet finished (org.freedesktop.systemd1.Manager.FinishTimestampMonotonic=0).")["finished"] is False
    assert boottime.parse_blame("  5.1s NetworkManager-wait-online.service\n 900ms plymouth-quit.service\n")[:2] == [
        {"unit": "NetworkManager-wait-online.service", "s": 5.1}, {"unit": "plymouth-quit.service", "s": 0.9}]


def _boot_runner(analyze=REAL_PC):
    def run(cmd, timeout=10, any_rc=False):
        return {"systemd-analyze": analyze if cmd[1] == "time" else ("  1.0s a.service\n" if cmd[1] == "blame" else "graphical.target @11s\n"),
                "systemctl": "running" if cmd[1] == "is-system-running" else ""}.get(cmd[0])
    return run


def test_collect_waits_for_a_finished_startup_and_never_hangs():
    rec = boottime.collect(wait_s=5, run=_boot_runner())
    assert rec["metrics"]["total_s"] == 38.525 and rec["finished"] and rec["system_state"] == "running" and rec["blame_top10"][0]["unit"] == "a.service"
    calls = []

    def unfinished(cmd, timeout=10, any_rc=False):
        calls.append(cmd)
        return "Bootup is not yet finished"
    rec = boottime.collect(wait_s=0.3, run=unfinished, sleep=lambda s: time.sleep(0.15))
    assert rec["finished"] is False and rec["warnings"] and len(calls) < 20
    rec = boottime.collect(wait_s=0.1, run=lambda *a, **k: None, sleep=lambda s: None)
    assert rec["metrics"] == {} and "did not answer" in rec["warnings"][0]


def test_boot_records_one_per_boot_and_one_setup_per_group(tmp_path):
    setup = {"kernel_release": "6.1", "virtualization": "none", "gpus": ["x"], "loadavg_1m": 0.1}
    rec = {"boot_id8": "abc12345", "metrics": boottime.parse_analyze_time(REAL_PC) | {"finished": True}, "warnings": []}
    rec["metrics"].pop("finished")
    out = tmp_path / "r"
    boottime.record(out, "bootA", boot_kind="normal", settings={}, rec=rec, setup=setup)
    with pytest.raises(ValueError, match="recorded in .* already"):
        boottime.record(out, "bootA", boot_kind="normal", settings={}, rec=rec, setup=setup)
    rec2 = dict(rec, boot_id8="def67890")
    with pytest.raises(ValueError, match="setup:kernel_release"):
        boottime.record(out, "bootA", boot_kind="normal", settings={}, rec=rec2, setup=dict(setup, kernel_release="6.2"))
    with pytest.raises(ValueError, match="boot_kind"):
        boottime.record(out, "bootA", boot_kind="first-after-update", settings={}, rec=rec2, setup=setup)
    boottime.record(out, "bootA", boot_kind="normal", settings={}, rec=rec2, setup=setup)
    boottime.record(out, "bootA", boot_kind="normal", settings={}, rec=dict(rec, boot_id8="1"), setup=dict(setup, kernel_release="6.2"), force=True)
    g = gpreport.load_group(out / "bootA")
    assert len(g["runs"]) == 3 and g["summary"]["across"]["userspace_s"]["n"] == 3
    assert "boot time" in gpreport.render_group(out / "bootA")


def test_boot_groups_compare_and_never_with_frame_groups(tmp_path):
    setup = {"kernel_release": "6.1", "virtualization": "none", "gpus": ["x"]}
    out = tmp_path / "r"
    rng = random.Random(3)
    # `settings` must be equal inside a group; the variable under test is declared with --vary setting:change
    for name, extra in (("A", 0.0), ("B", -1.0)):
        for i in range(6):
            m = boottime.parse_analyze_time(REAL_PC)
            m.pop("finished")
            for k in ("kernel_s", "userspace_s", "target_reached_s", "kernel_initrd_s"):
                m[k] = m[k] + extra + rng.uniform(-0.05, 0.05)
            boottime.record(out, name, boot_kind="normal", settings={"change": name}, rec={"boot_id8": f"{name}{i}", "metrics": m, "warnings": []}, setup=setup)
    res = gpreport.compare_dirs(str(out / "A"), str(out / "B"), vary=["setting:change"])
    assert res["focus"] == "boot" and res["overall"] == "better" and res["headline"]["userspace_s"]["verdict"] == "better"
    assert gpreport.compare_dirs(str(out / "A"), str(out / "B"), vary=[])["overall"] == "not comparable"
    frames_group = tmp_path / "f"
    capture.write_json(frames_group / "group.json", _meta())
    capture.write_json(frames_group / "summary.json", {"runs": [], "across": {}, "n_runs": 0, "n_ok": 0, "level": None})
    with pytest.raises(ValueError, match="cannot compare"):
        gpreport.compare_dirs(str(out / "A"), str(frames_group), vary=[])


# ------------------------------------------------------------------------------------------------ reports and the CLI
def test_report_says_what_it_does_not_show_and_the_level(tmp_path):
    out = tmp_path / "res"
    gameperf.main(["analyze", "--name", "n", "--scene", "s", "--out", str(out), str(FIX / "mangohud-0.6.9.1-vkcube.csv")])
    rep = (out / "n" / "main" / "report.md").read_text()
    assert "Input latency" in rep and "Frame times of one scene" in rep and "shader compile" in rep


def test_display_path_never_shows_a_home_folder(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "x").mkdir()
    assert gpreport.display_path(tmp_path / "x") == "x"
    monkeypatch.setenv("HOME", "/home/alice")
    assert gpreport.display_path("/home/alice/proj/x") == "~/proj/x"


def test_compare_cli_exit_codes_and_files(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    out = tmp_path / "res"
    log = str(FIX / "mangohud-0.6.9.1-vkcube.csv")
    gameperf.main(["analyze", "--name", "n", "--scene", "s", "--label", "A", "--out", str(out), log, log, log, log, log])
    gameperf.main(["analyze", "--name", "n", "--scene", "s", "--label", "B", "--out", str(out), log, log, log, log, log])
    a, b = str(out / "n" / "A"), str(out / "n" / "B")
    w = tmp_path / "cmp.md"
    assert gameperf.main(["compare", a, b, "--write", str(w)]) == 3               # analysed away from the machine: not known
    assert "setup:unrecorded" in capsys.readouterr().out
    assert gameperf.main(["compare", a, b, "--vary", "setup:unrecorded", "--write", str(w)]) == 0   # the same log five times: A/A
    text = w.read_text()
    assert str(tmp_path) not in text and "`res/n/A`" in text                 # no absolute path of the machine in the report
    assert "A and B have the same configuration" in text and "no difference found" in text and w.with_suffix(".json").is_file()
    assert "separate sessions" in text                                           # not interleaved: analysed afterwards
    gameperf.main(["analyze", "--name", "n", "--scene", "other scene", "--label", "C", "--out", str(out), log, log, log, log, log])
    assert gameperf.main(["compare", a, str(out / "n" / "C"), "--vary", "setup:unrecorded"]) == 3
    assert "NOT COMPARABLE" in capsys.readouterr().out
    assert gameperf.main(["compare", a, str(out / "n" / "C"), "--vary", "setup:unrecorded", "--vary", "scene", "--json"]) == 0
    with pytest.raises(SystemExit) as e:
        gameperf.main(["compare", a, str(tmp_path / "nothing")])
    assert e.value.code == 2


def test_no_command_is_an_error(tmp_path, capsys):
    with pytest.raises(SystemExit) as e:
        gameperf.main(["run", "--name", "x", "--scene", "s", "--out", str(tmp_path), "--memory-max", "none"])
    assert e.value.code == 2 and "give the command after --" in capsys.readouterr().err


def test_the_script_runs_with_the_standard_library_only():
    r = subprocess.run([sys.executable, "-I", str(BENCH / "gameperf.py"), "--help"], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "launch-options" in r.stdout


# ------------------------------------------------------------------------------------------------ the independent review
# Each test below belongs to a finding of the review of this tool (evidence/fixes/gameperf-harness/review.md).
def _stub_bin(tmp_path, monkeypatch, **scripts) -> Path:
    """Programs that stand in for systemd tools: a shell script per name, found first on PATH."""
    d = tmp_path / "stubbin"
    d.mkdir(exist_ok=True)
    for name, body in scripts.items():
        f = d / name
        f.write_text("#!/bin/sh\n" + body + "\n")
        f.chmod(0o755)
    monkeypatch.setenv("PATH", f"{d}:{os.environ['PATH']}")
    return d


def test_bare_metal_is_physical_although_systemd_detect_virt_exits_1(tmp_path, monkeypatch):
    # B-1: on a real machine systemd-detect-virt prints "none" and exits 1. The harness took that for "no answer" and
    # called every real PC UNKNOWN, so no PHYSICAL result could ever have been recorded.
    _stub_bin(tmp_path, monkeypatch, **{"systemd-detect-virt": "echo none; exit 1", "failing-tool": "echo out; exit 1"})
    assert setup_info._run(["failing-tool"]) is None                                    # a failure is still a failure
    assert setup_info._run(["failing-tool"], any_rc=True) == "out"
    machine = _fake_machine(tmp_path, "quiet")
    s = setup_info.collect_setup(**machine)
    assert s["virtualization"] == "none"
    assert setup_info.level_of(s)["level"] == "PHYSICAL"
    _stub_bin(tmp_path, monkeypatch, **{"systemd-detect-virt": "echo kvm"})
    assert setup_info.level_of(setup_info.collect_setup(**machine))["level"] == "VIRTUAL"
    _stub_bin(tmp_path, monkeypatch, **{"systemd-detect-virt": "echo 'rm -rf /'; exit 1"})   # an answer that is no virt name
    assert setup_info.collect_setup(**machine)["virtualization"] is None


def test_a_degraded_system_still_records_its_state(tmp_path, monkeypatch):
    _stub_bin(tmp_path, monkeypatch, systemctl="case \"$1\" in is-system-running) echo degraded; exit 1;; esac",
              **{"systemd-analyze": f"case \"$1\" in time) printf '%s\\n' 'Startup finished in 1.0s (kernel) + 2.0s (userspace) = 3.0s' 'graphical.target reached after 2.0s in userspace.';; esac"})
    rec = boottime.collect(wait_s=2)
    assert rec["system_state"] == "degraded" and rec["finished"] and rec["metrics"]["total_s"] == 3.0


def test_the_level_of_a_machine_with_a_comma_in_the_gpu_name_is_still_software_rendered():
    # F-LEVEL-1: MangoHud does not quote the system line, so "llvmpipe (LLVM 20.1, 256 bits)" shifts the fields
    raw = "Ubuntu 24.04,Intel Xeon,llvmpipe (LLVM 20.1.2, 256 bits),16473196,6.18,Mesa 25.0,"
    log = make_log(steady(500)).replace("Fake OS,Fake CPU,Fake GPU (radv),16000000,6.1,Mesa 25,", raw)
    system = frames.parse_log(log)["system"]
    assert "gpu" not in system and system["raw_line"] == raw
    assert setup_info.level_of({"virtualization": "none", "gpus": ["1002:7550 amdgpu"]}, system)["software_rendered"] is True
    assert capture.mangohud_facts(system) == {"raw_line": raw}


def test_scrub_removes_media_folders_other_systems_homes_dashed_macs_and_own_names(monkeypatch):
    monkeypatch.setenv("HOME", "/home/alice")
    monkeypatch.setattr(setup_info, "_own_user", lambda: "carolyn")
    monkeypatch.setattr(setup_info, "_own_host", lambda: "gamerbox")
    t = setup_info.scrub("/run/media/dave/Games/x /media/erin/Disk /Users/frank/Library aa-bb-cc-dd-ee-ff carolyn@gamerbox "
                         "root user gamerbox.local")
    assert t == "/run/media/<user>/Games/x /media/<user>/Disk ~/Library <mac> <user>@<host> root user <host>.local"


def test_unit_names_that_name_a_disk_a_user_or_a_mount_are_replaced():
    for raw in (r"dev-disk-by\x2duuid-0a1b2c3d\x2d1111\x2d2222\x2d3333\x2d444455556666.device",
                r"run-media-bob-My\x20Games.mount", "home-bob.automount", "dev-sda1.swap"):
        out = boottime.scrub_unit(raw)
        assert out.startswith("<") and "bob" not in out and "uuid" not in out and "0a1b" not in out
    assert boottime.scrub_unit(r"systemd-fsck@dev-disk-by\x2duuid-0a1b2c3d.service") == "systemd-fsck@<instance>.service"
    assert boottime.scrub_unit("user@1000.service") == "user@<instance>.service"
    assert boottime.scrub_unit("NetworkManager.service") == "NetworkManager.service"
    blame = boottime.parse_blame("  5.0s dev-disk-by\\x2duuid-0a1b.device\n  1.2s systemd-fsck@dev-sdb1.service\n  0.9s sddm.service\n")
    assert [b["unit"] for b in blame] == ["<device unit>", "systemd-fsck@<instance>.service", "sddm.service"]


# ------------------------------------------------------------------------------------------------ safety of a run
def test_a_launcher_that_ends_but_leaves_its_children_is_cleaned_up(tmp_path):
    # F-SAFE-2: the process that was started ends at once; the game it started keeps running in the same group
    mh, pids = tmp_path / "mh", tmp_path / "pids"
    info = capture.run_one(FAKE, _fake_env(tmp_path, mh, FAKE_MODE="launcher-exits", FAKE_PIDFILE=str(pids)), mh_dir=mh, seconds=5,
                           warmup=1, launch_timeout=10, **FAST)
    launcher, child = map(int, pids.read_text().split())
    assert not _alive(child) and info["processes_left_in_group_after_the_command_ended"] == 1 and info["stop"] == "terminated"


def test_a_launcher_that_ends_before_its_game_has_logged_is_waited_for(tmp_path):
    # the common case of a wrapper script: the process that was started ends at once, the game it started logs later
    mh, pids = tmp_path / "mh", tmp_path / "pids"
    info = capture.run_one(FAKE, _fake_env(tmp_path, mh, FAKE_MODE="launcher-first", FAKE_PIDFILE=str(pids)), mh_dir=mh, seconds=5,
                           warmup=1, launch_timeout=10, **FAST)
    launcher, child = map(int, pids.read_text().split())
    assert info["stopped_because"] == "MangoHud finished its log" and info["exit_code"] == 0
    assert capture.pick_csv(mh)[0] is not None and not _alive(child)


def test_a_child_that_ignores_sigterm_is_killed_after_the_launcher_ended(tmp_path):
    mh, pids = tmp_path / "mh", tmp_path / "pids"
    info = capture.run_one(FAKE, _fake_env(tmp_path, mh, FAKE_MODE="launcher-exits", FAKE_CHILD_IGNORE_TERM="1", FAKE_PIDFILE=str(pids)),
                           mh_dir=mh, seconds=5, warmup=1, launch_timeout=10, grace=0.2, term_wait=0.5, poll=0.05, slack=0.5)
    launcher, child = map(int, pids.read_text().split())
    assert info["stop"] == "killed" and not _alive(child)


def test_group_members_skips_zombies_and_other_groups(tmp_path):
    proc = tmp_path / "proc"
    for pid, state, pgrp in ((10, "S", 500), (11, "Z", 500), (12, "S", 600), (13, "R", 500)):
        (proc / str(pid)).mkdir(parents=True)
        (proc / str(pid) / "stat").write_text(f"{pid} (a b) c) {state} 1 {pgrp} 1 0 0\n")      # a name with spaces and brackets
    (proc / "self").mkdir()
    assert sorted(capture.group_members(500, str(proc))) == [10, 13]


@pytest.mark.parametrize("sig", [signal.SIGINT, signal.SIGTERM])
def test_ctrl_c_and_sigterm_stop_the_game_and_remove_what_the_run_made(tmp_path, sig):
    # F-SAFE-1: an interrupted run used to leave the game running and the cold caches and temporary folders behind
    tmpd = tmp_path / "tmp"
    tmpd.mkdir()
    pids = tmp_path / "pids"
    cache = tmp_path / "cache"
    env = dict(os.environ, TMPDIR=str(tmpd), FAKE_PIDFILE=str(pids), HOME=str(tmp_path / "home"))
    p = subprocess.Popen([sys.executable, str(BENCH / "gameperf.py"), "run", "--name", "x", "--scene", "s", "--out", str(tmp_path / "out"),
                          "--runs", "3", "--seconds", "5", "--warmup", "1", "--memory-max", "none", "--cache", "cold+warm",
                          "--cache-root", str(cache), "--no-wrapper", "--env", "FAKE_FRAMES=900", "--", *FAKE],
                         env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         preexec_fn=lambda: signal.signal(signal.SIGINT, signal.SIG_DFL))   # a job started with `&` ignores SIGINT
    try:
        t = time.monotonic() + 30
        while not pids.exists() and time.monotonic() < t:
            time.sleep(0.05)
        assert pids.exists(), "the fake game did not start"
        game, child = map(int, pids.read_text().split())
        p.send_signal(sig)
        out, err = p.communicate(timeout=30)
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
    assert p.returncode == 130 and "interrupted" in err and "kept in" in err
    assert not _alive(game) and not _alive(child)
    assert [x.name for x in cache.iterdir()] == [capture.MARKER]                    # the cold cache it made is gone
    assert not list(tmpd.glob("tgos-gameperf-*"))                                   # and so are the temporary folders


# ------------------------------------------------------------------------------------------------ what counts as a run
def test_a_run_that_is_too_short_or_not_per_frame_is_left_out_with_the_reason(tmp_path, vm_setup):
    spec = _spec(tmp_path, runs=2, variants=[("A", {"FAKE_FRAMES": "100"}), ("B", {"FAKE_STEP_MS": "100"})], seconds=5)
    res = capture.execute(spec, say=lambda s: None)
    sa = json.loads((Path(res["groups"]["A"]) / "summary.json").read_text())
    sb = json.loads((Path(res["groups"]["B"]) / "summary.json").read_text())
    assert sa["n_ok"] == 0 and "only 100 frames" in sa["runs"][0]["excluded_because"]
    assert sb["n_ok"] == 0 and "not one row per frame" in sb["runs"][0]["excluded_because"]
    assert gpreport.compare_dirs(res["groups"]["A"], res["groups"]["B"], vary=["env:", "design:", "variant"])["overall"] == "no data"
    assert "**left out: only 100 frames" in gpreport.render_group(res["groups"]["A"])


def test_a_log_with_a_header_and_no_frames_is_left_out(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    empty = tmp_path / "empty.csv"
    empty.write_text(make_log([]))
    assert gameperf.main(["analyze", "--name", "n", "--scene", "s", "--out", "res", str(empty)]) == 0
    sm = json.loads(Path("res/n/main/summary.json").read_text())
    assert sm["n_ok"] == 0 and sm["runs"][0]["excluded_because"] == "the log holds no frames"


def test_a_log_that_covers_less_than_the_asked_time_is_left_out(tmp_path, vm_setup):
    spec = _spec(tmp_path, runs=1, seconds=60, env={"FAKE_FRAMES": "1500", "FAKE_FRAME_MS": "8"})     # 12 s of frames for 60 s asked
    g = capture.execute(spec, say=lambda s: None)["groups"]["main"]
    assert "covers 12.0 s of the 60 s asked for" in json.loads((Path(g) / "summary.json").read_text())["runs"][0]["excluded_because"]


def test_a_sampled_log_is_never_judged_better(tmp_path, capsys, monkeypatch):
    # F-STAT-1: five sampled logs against five per-frame logs of the same game used to give "better, +100 %"
    monkeypatch.chdir(tmp_path)
    good, sampled = tmp_path / "good.csv", tmp_path / "sampled.csv"
    good.write_text(make_log(steady(800, 8.0, 0.2)))
    sampled.write_text(make_log(steady(800, 4.0, 0.1), step_ms=100.0))
    for lab, f in (("A", good), ("B", sampled)):
        assert gameperf.main(["analyze", "--name", "n", "--scene", "s", "--label", lab, "--out", "res", *([str(f)] * 5)]) == 0
    capsys.readouterr()
    code = gameperf.main(["compare", "res/n/A", "res/n/B", "--vary", "setup:unrecorded", "--vary", "mangohud:", "--json"])
    res = json.loads(capsys.readouterr().out)
    assert code == 3 and res["overall"] == "no data" and res["n_b"] == 0
    assert "one row per frame" in res["excluded_b"][0]["because"]
    assert all(r["verdict"] != "better" for r in res["headline"].values())


def test_one_bad_run_in_five_leaves_four_and_the_compare_says_so(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    good = tmp_path / "good.csv"
    good.write_text(make_log(steady(800, 8.0, 0.2)))
    short = tmp_path / "short.csv"
    short.write_text(make_log(steady(80, 8.0, 0.2)))
    gameperf.main(["analyze", "--name", "n", "--scene", "s", "--label", "A", "--out", "res", *([str(good)] * 5)])
    gameperf.main(["analyze", "--name", "n", "--scene", "s", "--label", "B", "--out", "res", *([str(good)] * 4), str(short)])
    capsys.readouterr()
    gameperf.main(["compare", "res/n/A", "res/n/B", "--vary", "setup:unrecorded", "--write", "cmp.md"])
    text = (tmp_path / "cmp.md").read_text()
    assert "Left out of B: run 5, because only 80 frames" in text and "(4 usable runs)" in text and "too few runs" in text


# ------------------------------------------------------------------------------------------------ comparing
def test_stalls_needs_a_cold_group_first_and_a_warm_group_second(tmp_path, vm_setup):
    res = capture.execute(_spec(tmp_path, runs=5, cache_mode="cold+warm", env={"FAKE_COLD_HITCHES": "6"}), say=lambda s: None)
    cold, warm = res["groups"]["main-cold"], res["groups"]["main-warm"]
    assert gpreport.compare_dirs(cold, warm, vary=[], focus="stalls")["overall"] == "better"
    with pytest.raises(ValueError, match="cold-cache group .A. with a warm-cache group .B."):
        gpreport.compare_dirs(warm, cold, vary=[], focus="stalls")
    with pytest.raises(ValueError, match="in that order"):
        gpreport.compare_dirs(cold, cold, vary=[], focus="stalls")
    # an ordinary comparison of a cold with a warm group needs the difference to be declared
    assert gpreport.compare_dirs(cold, warm, vary=[])["overall"] == "not comparable"


def test_what_the_command_and_the_stack_were_is_part_of_the_comparison():
    a = {"command": ["game", "--low"], "setup": {"kernel_release": "6.1"}, "mangohud": {"gpu": "radv", "driver": "Mesa 25.0", "mangohud_version": "0.8.3"}}
    b = {"command": ["game", "--high"], "setup": {"kernel_release": "6.1"}, "mangohud": {"gpu": "radv", "driver": "Mesa 25.1", "mangohud_version": "0.8.3"}}
    assert abtest.comparable(a, b, [])["stray"] == ["command", "mangohud:driver"]
    assert abtest.comparable(a, dict(a, removed_env=["MANGOHUD_FPS_LIMIT"]), [])["stray"] == ["removed_env"]
    c = dict(a, setup=None)
    assert "setup:unrecorded" in abtest.comparable(c, c, [])["stray"]
    assert abtest.comparable(c, c, ["setup:unrecorded"])["ok"]


def test_a_second_session_cannot_be_mixed_into_an_old_group(tmp_path, vm_setup):
    spec = _spec(tmp_path, runs=1)
    first = capture.execute(spec, say=lambda s: None)
    before = Path(first["groups"]["main"], "group.json").read_text()
    with pytest.raises(ValueError, match="earlier session"):
        capture.execute(_spec(tmp_path, runs=1, scene="another scene"), say=lambda s: None)
    assert Path(first["groups"]["main"], "group.json").read_text() == before and len(list(Path(first["groups"]["main"], "runs").glob("run-*"))) == 1


def test_analyze_adds_to_a_group_only_when_the_facts_are_the_same(tmp_path, capsys):
    out, log = tmp_path / "res", str(FIX / "mangohud-0.6.9.1-vkcube.csv")
    base = ["analyze", "--name", "n", "--label", "A", "--out", str(out)]
    assert gameperf.main(base + ["--scene", "vkcube", log]) == 0
    assert gameperf.main(base + ["--scene", "vkcube", log]) == 0
    with pytest.raises(SystemExit):
        gameperf.main(base + ["--scene", "another scene", log])
    assert "one group is one setup" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        gameperf.main(base + ["--scene", "vkcube", "--setting", "vsync=off", log])
    assert len(list((out / "n" / "A" / "runs").glob("run-*"))) == 2


# ------------------------------------------------------------------------------------------------ what a person types
def test_text_typed_by_the_person_is_scrubbed(tmp_path, monkeypatch, vm_setup):
    monkeypatch.setenv("HOME", "/home/alice")
    spec = _spec(tmp_path, runs=1, scene="/home/alice/replays/r1", notes="saved in /home/alice/notes", settings={"cfg": "/home/alice/c.ini"},
                 env={"FAKE_FRAMES": "900", "SOME_PATH": "/var/home/alice/x"})
    g = capture.execute(spec, say=lambda s: None)["groups"]["main"]
    blob = Path(g, "group.json").read_text()
    assert "alice" not in blob and "~/replays/r1" in blob and "~/notes" in blob and "~/c.ini" in blob and "~/x" in blob


@pytest.mark.parametrize("bad", ["../x", "a/b", ".hidden", "", "a b", "x" * 0 + "..", "a..b"])
def test_names_that_would_leave_the_results_folder_are_refused(bad):
    with pytest.raises(ValueError):
        capture.check_name(bad, "the name")
    for good in ("fortnite-9070", "run_2.1", "A"):
        assert capture.check_name(good, "the name") == good


def test_numbers_that_make_no_sense_are_refused_before_anything_starts(tmp_path, capsys):
    base = ["run", "--name", "x", "--scene", "s", "--out", str(tmp_path / "o"), "--memory-max", "none"]
    for extra in (["--runs", "0"], ["--seconds", "0"], ["--warmup", "-3"], ["--launch-timeout", "0"], ["--fps-limit", "0"],
                  ["--trim-start", "-1"], ["--name", "../x"], ["--variant", "A b"]):
        with pytest.raises(SystemExit) as e:
            gameperf.main(base + extra + ["--", "true"])
        assert e.value.code == 2, extra
    assert not (tmp_path / "o").exists()
    for extra in (["--memory-max", "8"], ["--memory-max", "0"], ["--memory-max", "lots"]):
        with pytest.raises(SystemExit) as e:
            gameperf.main(base + extra + ["--", "true"])
        assert e.value.code == 2 and "Traceback" not in capsys.readouterr().err


def test_a_command_that_does_not_exist_is_said_plainly(tmp_path, capsys, vm_setup):
    with pytest.raises(SystemExit) as e:
        gameperf.main(["run", "--name", "x", "--scene", "s", "--out", str(tmp_path / "o"), "--memory-max", "none", "--no-wrapper",
                       "--", "/nonexistent/game"])
    err = capsys.readouterr().err
    assert e.value.code == 2 and "cannot start '/nonexistent/game'" in err and "Traceback" not in err


def test_a_variant_label_that_leaves_the_results_folder_is_refused_also_without_the_command_line(tmp_path):
    with pytest.raises(ValueError, match="variant label"):
        capture.check_spec(_spec(tmp_path, variants=[("../x", {})]))
    capture.check_spec(_spec(tmp_path, variants=[("A", {}), ("B", {})]))


def test_report_on_something_that_is_not_a_group_is_an_error(tmp_path, capsys):
    with pytest.raises(SystemExit) as e:
        gameperf.main(["report", str(tmp_path)])
    assert e.value.code == 2 and "not a group folder" in capsys.readouterr().err


def test_the_steam_line_is_quoted_for_a_folder_with_a_space(tmp_path, capsys):
    gameperf.main(["launch-options", "--folder", str(tmp_path / "my captures")])
    o = capsys.readouterr().out
    assert f"MANGOHUD_CONFIG='fps_only,log_interval=0,autostart_log=10,log_duration=60,output_folder={tmp_path}/my captures' mangohud %command%" in o
    assert (tmp_path / "my captures").is_dir()


# ------------------------------------------------------------------------------------------------ the 8 GB cap in a real run
def test_the_memory_cap_prefix_is_in_front_of_the_command_and_the_wrapper(tmp_path, monkeypatch, vm_setup):
    log = tmp_path / "calls"
    _stub_bin(tmp_path, monkeypatch,
              **{"systemd-run": f"echo \"systemd-run $*\" >> {log}\nwhile [ \"$1\" != -- ]; do shift; done; shift\n"
                                f"case \"$1\" in sh) echo 8589934592;; *) exec \"$@\";; esac",
                 "mangohud": f"echo \"mangohud $*\" >> {log}; exec \"$@\""})
    spec = _spec(tmp_path, runs=1, memory_max=8 * 1024 ** 3, use_wrapper=True, env={"FAKE_FRAMES": "900"})
    g = capture.execute(spec, say=lambda s: None)["groups"]["main"]
    calls = log.read_text().splitlines()
    assert calls[0].startswith("systemd-run --user --scope --quiet -p MemoryMax=8589934592 -p MemorySwapMax=0 -- sh -c")   # the trial
    assert calls[1].startswith("systemd-run --user --scope --quiet -p MemoryMax=8589934592 -p MemorySwapMax=0 -- mangohud ")
    assert calls[2].startswith("mangohud ") and "fake_game.py" in calls[2]                       # cap, then wrapper, then the game
    meta = json.loads(Path(g, "group.json").read_text())
    assert meta["design"]["memory_cap_bytes"] == 8589934592 and meta["design"]["mangohud_wrapper"] is True
    assert "read back" in meta["design"]["memory_cap_how"]
    # the same without the wrapper: the stub is not called
    log.write_text("")
    g2 = capture.execute(_spec(tmp_path, name="t2", runs=1, memory_max=None, use_wrapper=False, env={"FAKE_FRAMES": "900"}),
                         say=lambda s: None)["groups"]["main"]
    assert log.read_text() == "" and json.loads(Path(g2, "group.json").read_text())["design"]["mangohud_wrapper"] is False


def test_a_variable_of_a_variant_wins_over_the_one_for_every_run(tmp_path, vm_setup):
    spec = _spec(tmp_path, runs=1, env={"FAKE_FRAME_MS": "8.0", "FAKE_FRAMES": "1500"}, variants=[("A", {}), ("B", {"FAKE_FRAME_MS": "4.0"})])
    res = capture.execute(spec, say=lambda s: None)
    ga, gb = gpreport.load_group(res["groups"]["A"]), gpreport.load_group(res["groups"]["B"])
    assert ga["meta"]["env"]["FAKE_FRAME_MS"] == "8.0" and gb["meta"]["env"]["FAKE_FRAME_MS"] == "4.0"
    assert gb["runs"][0]["avg_fps"] > 1.8 * ga["runs"][0]["avg_fps"]


def test_a_cold_cache_is_removed_when_the_command_cannot_start(tmp_path, vm_setup):
    cache = tmp_path / "cache"
    with pytest.raises(capture.LaunchError):
        capture.execute(_spec(tmp_path, runs=1, cache_mode="cold+warm", argv=["/nonexistent/game"], cache_root=str(cache)), say=lambda s: None)
    assert [x.name for x in cache.iterdir()] == [capture.MARKER]


def test_a_p_value_from_random_relabellings_is_marked_in_the_report():
    a, b = list(range(12)), list(range(4, 16))                 # C(24, 12) = 2.7 million relabellings: sampled, not exact
    r = abtest.compare_metric(a, b, True, alpha=0.0125)
    assert r["p_method"] == "sampled" and abtest.compare_metric(a[:6], b[:6], True, alpha=0.0125)["p_method"] == "exact"
    ra = _runs(12, 100.0, seed=1)
    rb = _runs(12, 120.0, seed=2)
    res = abtest.compare_groups(ra, rb)
    text = gpreport.render_compare({**res, "focus": "frames", "a": "a", "b": "b", "variable_text": "", "interleaved": True,
                                    "comparable": {"variable": [], "stray": [], "declared_but_equal": [], "same_configuration": True},
                                    "level_a": None, "level_b": None})
    assert "*" in text and "random relabellings" in text


def test_a_boot_that_had_not_finished_is_left_out(tmp_path):
    setup = {"kernel_release": "6.1", "virtualization": "none", "gpus": ["x"]}
    out = tmp_path / "r"
    for i, finished in enumerate((True, False)):
        m = boottime.parse_analyze_time(REAL_PC)
        m.pop("finished")
        boottime.record(out, "b", boot_kind="normal", settings={}, rec={"boot_id8": f"abc1234{i}", "metrics": m, "finished": finished, "warnings": []},
                        setup=setup)
    sm = json.loads((out / "b" / "summary.json").read_text())
    assert sm["n_runs"] == 2 and sm["n_ok"] == 1 and sm["runs"][1]["excluded_because"] == "systemd had not finished starting up"


def test_a_boot_report_does_not_talk_about_software_rendering(tmp_path):
    lvl = {"level": "PHYSICAL", "software_rendered": True, "software_rendered_reason": "no graphics card under /sys/class/drm"}
    assert "software" not in gpreport.level_line(lvl, "boot") and "software-rendered" in gpreport.level_line(lvl, "frames")


def test_the_settings_that_change_how_games_run_are_recorded_and_compared(tmp_path):
    # F-CMP-1: two groups that differ in swappiness, the split-lock sysctl, hugepages or zram were comparable
    m = _fake_machine(tmp_path, "quiet")
    proc, sysd = Path(m["proc"]), Path(m["sys_root"])
    (proc / "sys/vm").mkdir(parents=True)
    (proc / "sys/vm/swappiness").write_text("30\n")
    (proc / "sys/kernel/split_lock_mitigate").write_text("0\n")
    (sysd / "kernel/mm/transparent_hugepage").mkdir(parents=True)
    (sysd / "kernel/mm/transparent_hugepage/enabled").write_text("always [madvise] never\n")
    (sysd / "block/zram0").mkdir(parents=True)
    (sysd / "block/sda").mkdir()
    s = setup_info.collect_setup(**m, run=lambda c, timeout=10, any_rc=False: None)
    assert s["sysctl"] == {"vm.swappiness": "30", "kernel.split_lock_mitigate": "0"}
    assert s["transparent_hugepage"] == "always [madvise] never" and s["zram_devices"] == 1 and s["sched_ext"] is None
    assert abtest.comparable({"setup": s}, {"setup": dict(s, sysctl={**s["sysctl"], "vm.swappiness": "10"})}, [])["stray"] == ["setup:sysctl"]
    assert abtest.comparable({"setup": s}, {"setup": dict(s, transparent_hugepage="[always] madvise never")}, [])["stray"] == ["setup:transparent_hugepage"]
    assert abtest.comparable({"setup": s}, {"setup": dict(s, zram_devices=0)}, [])["stray"] == ["setup:zram_devices"]
