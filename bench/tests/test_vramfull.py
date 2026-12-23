"""Unit tests for the full-card test (bench/vramfull.py, bench/tgosbench/{wlframes,vkload}.py) and the kernel's protection rules in
evidence/fixes/vram-full/protection.py. UNIT only: made-up folders for /sys and /proc, stand-ins for the programs, and a tiny compositor in this file.
Nothing here fills a graphics card. Run: PYTHONPATH=bench python3 -m pytest -q -p no:cacheprovider bench/tests/
"""
from __future__ import annotations

import json
import os
import select
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(BENCH.parent / "evidence/fixes/vram-full"))

import protection  # noqa: E402
import vramfull  # noqa: E402
from tgosbench import vkload, wlframes  # noqa: E402

FULL = 17095983104
REGION = "drm/0000:03:00.0/vram"


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture
def root(tmp_path):
    """A PC as the development PC was on 2026-12-22, with its real numbers."""
    r = tmp_path / "root"
    dev = r / "sys/devices/pci0000:00/0000:03:00.0"
    for name, v in (("mem_info_vram_total", FULL), ("mem_info_vram_used", 2331361280), ("mem_info_gtt_used", 176381952)):
        write(dev / name, f"{v}\n")
    (r / "sys/class/drm/card2").mkdir(parents=True)
    (r / "sys/class/drm/card2/device").symlink_to(dev)
    (r / "sys/class/drm/card1").mkdir()                     # the processor's graphics unit has no such files
    (r / "sys/class/drm/card1/device").mkdir()
    write(r / "sys/fs/cgroup/dmem.capacity", f"{REGION} {FULL}\n")
    user = r / "sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service"
    for group, low, used in (("session.slice", 0, 771186688), ("session.slice/plasma-kwin_wayland.service", 0, 408309760), ("app.slice", FULL, 980447232)):
        write(user / group / "dmem.low", f"{REGION} {low}\n")
        write(user / group / "dmem.current", f"{REGION} {used}\n")
    write(r / "proc/meminfo", "MemTotal: 32000000 kB\nMemAvailable: 20000000 kB\n")
    write(r / "proc/77/comm", "kwin_wayland\n")
    return r


@pytest.fixture
def pc(root):
    vramfull.Asked.stop = False
    yield vramfull.Pc(str(root), 1000)
    vramfull.Asked.stop = False


# ------------------------------------------------------------------------------------------------ what the PC has
def test_the_card_and_its_region_are_found(pc):
    assert (pc.region, pc.capacity, pc.low(pc.session), pc.low(pc.app)) == (REGION, FULL, 0, FULL)
    assert pc.problems() == []
    s = pc.sample()
    assert (s["vram"], s["kwin"], s["load"]) == (2331361280, 408309760, None)


@pytest.mark.parametrize("change, words", [
    (lambda r: write(r / "proc/99/comm", "wineserver\n"), "Wine or Proton is running"),
    (lambda r: write(r / "proc/99/comm", "wine64-preloader"[:15] + "\n"), "Wine or Proton is running"),
    (lambda r: write(r / "sys/devices/pci0000:00/0000:03:00.0/mem_info_vram_used", f"{5700 << 20}\n"), "Up to 6212 MiB could be pushed"),
    (lambda r: write(r / "sys/devices/pci0000:00/0000:03:00.0/mem_info_vram_used", "6200000000\n"), "36% of the card's memory is in use"),
    (lambda r: write(r / "proc/meminfo", "MemAvailable: 8380000 kB\n"), "Only 8183 MiB"),
    (lambda r: write(r / "sys/devices/pci0000:00/0000:03:00.0/mem_info_vram_used", "9000000000\n"), "53% of the card's memory is in use"),
    (lambda r: write(r / "sys/devices/pci0000:00/0000:03:00.0/mem_info_vram_used", "?\n"), "unknown part"),
    (lambda r: write(r / "sys/devices/pci0000:00/0000:03:00.0/mem_info_vram_total", f"{512 << 20}\n"), "only 512 MiB"),
    (lambda r: write(r / "proc/meminfo", "MemAvailable: 4000000 kB\n"), "Only 3906 MiB"),
    (lambda r: (r / "sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/session.slice/dmem.low").unlink(), "no dmem.low"),
    (lambda r: (r / "sys/fs/cgroup/dmem.capacity").unlink(), "does not offer video memory"),
])
def test_a_run_is_refused_and_says_why(root, change, words):
    change(root)
    p = vramfull.Pc(str(root), 1000).problems()
    assert any(words in x for x in p), p


def test_a_setting_that_this_account_may_not_write_is_a_refusal(pc, monkeypatch):
    monkeypatch.setattr(vramfull.os, "access", lambda path, mode: not (path == pc.session / "dmem.low" and mode == os.W_OK))
    assert pc.problems() == ["dmem.low of session.slice cannot be written by this account."]


def test_the_programs_run_where_games_do_and_within_8_gib():
    s = vramfull.scope("a-name", "tgosbench.vkload", "--mib", "1")
    assert s[:3] == ["systemd-run", "--user", "--scope"] and s[-5:] == [sys.executable, "-m", "tgosbench.vkload", "--mib", "1"]
    assert "--slice=app.slice" in s and "--unit=a-name" in s and "MemorySwapMax=0" in s and f"MemoryMax={1 << 30}" in s
    assert vramfull.OFF_CARD + 2 * vramfull.PROGRAM_CAP == 8 << 30


def test_without_a_card_nothing_is_touched(tmp_path):
    pc = vramfull.Pc(str(tmp_path), 1000)
    assert "No AMD graphics card" in pc.problems()[0]
    with pytest.raises(vramfull.CannotRun):
        vramfull.run(pc, tmp_path / "out", 1, 6, 0)
    assert not (tmp_path / "out").exists()


def test_a_setting_that_does_not_stick_is_an_error(pc, monkeypatch):
    pc.set_low(pc.session, FULL)
    assert pc.low(pc.session) == FULL
    monkeypatch.setattr(pc, "low", lambda g: 0)
    with pytest.raises(vramfull.CannotRun, match="is 0 after writing"):
        pc.set_low(pc.session, FULL)


# ------------------------------------------------------------------------------------------------ the numbers of a turn
def test_stillness_counts_the_edges():
    shown = [1.0 + i * 0.01 for i in range(100)] + [4.0 + i * 0.01 for i in range(100)]            # stands still from 1.99 to 4.0
    s = vramfull.stillness(shown, 1.0, 6.0)
    assert s["longest_still_s"] == pytest.approx(2.01) and s["still_over_1s"] == 2                 # and from 4.99 to the end
    assert s["still_s"] == pytest.approx(3.02) and s["pictures_per_s"] == pytest.approx(199 / 5, abs=0.01)
    assert vramfull.stillness([], 0, 10) == {"longest_still_s": 10, "still_s": 10, "still_over_1s": 1, "pictures_per_s": 0.0}


def test_load_speed_is_taken_while_the_most_memory_is_held(tmp_path):
    f = tmp_path / "load.csv"
    f.write_text("# card=x\n0.0,64\n0.1,64\n1.0,128\n1.5,128\n2.0,128\n")
    assert vramfull.load_speed(f) == {"load_mib": 128, "load_frames_per_s": 2.0}
    assert vramfull.load_speed(tmp_path / "none")["load_frames_per_s"] is None


def test_the_order_is_balanced():
    assert vramfull.order(5) == "ABBAABBAAB"
    assert all(vramfull.order(n).count("A") == n for n in range(1, 9))
    assert (vramfull.order(1, "A"), vramfull.order(3, "B"), vramfull.order(2, None)) == ("A", "BBB", "ABBA")          # --only: turns of one setting


def test_messages_are_counted_and_not_kept(monkeypatch):
    def fake(cmd, **kw):
        assert "--since=@100" in cmd and "--until=@131" in cmd
        text = ("amdgpu: [drm] *ERROR* Failed to pin framebuffer: -ENOMEM\nother\n" * 2 if "-k" in cmd else
                "kwin_wayland_drm: Atomic commit failed: Cannot allocate memory\n" + "kwin_wayland_drm: Atomic commit failed: Invalid argument\n" * 2 + "kwin_wayland_drm: Atomic commit failed: Device or resource busy\n")
        return subprocess.CompletedProcess(cmd, 0, text, "")
    monkeypatch.setattr(vramfull.subprocess, "run", fake)
    assert vramfull.count_messages(100, 130) == {"pin_failed": 2, "commands_refused": 0, "commit_failed": 4, "xwayland_ended": 0, "commit_invalid": 2, "commit_nomem": 1}          # KWin 6.8.4, drm_commit_thread.cpp
    # KWin writes the C library's words for the kernel's error number (std::error_code::message()), in English on the development PC
    assert vramfull.MESSAGES["commit_invalid"] == (("_COMM=kwin_wayland",), "Atomic commit failed: Invalid argument") and os.strerror(22) == "Invalid argument"
    assert vramfull.MESSAGES["commit_nomem"] == (("_COMM=kwin_wayland",), "Atomic commit failed: Cannot allocate memory") and os.strerror(12) == "Cannot allocate memory"


# ------------------------------------------------------------------------------------------------ a whole run with stand-ins
WINDOW = """
import sys, time
end, still = time.monotonic() + float(sys.argv[2]), float(sys.argv[3])
print("# start=0", flush=True)
begin = time.monotonic()
while time.monotonic() < end:
    if not (2.5 < time.monotonic() - begin < 2.5 + still): print(f"{time.monotonic():.6f}", flush=True)
    time.sleep(0.01)
"""
LOAD = """
import sys, time
with open(sys.argv[1], "w") as f:
    for i in range(int(float(sys.argv[2]) / 0.05)): f.write(f"{time.monotonic()},{64 if i < 5 else 128}\\n"); time.sleep(0.05)
"""


def stand_in_scope(pc, seen, load=LOAD, cap=1 << 30, still="1.2"):
    """The two programs as plain Python, and a scope folder that appears as systemd's would. With the desktop unprotected the window stands still for `still` seconds."""
    def scope(name, program, *args):
        seen.append((name, program, pc.low(pc.session)))
        write(pc.app / f"{name}.scope/memory.max", f"{cap}\n")
        if program == "tgosbench.wlframes":
            return ["/bin/sh", "-c", 'exec "$0" -c "$1" x "$3" "$4" >"$2"', sys.executable, WINDOW, args[0], args[2], still if pc.low(pc.session) == 0 else "0"]
        group = pc.app / f"{name}.scope"
        write(group / "dmem.low", f"{REGION} 0\n")
        write(group / "dmem.current", f"{REGION} 1000\n")
        return [sys.executable, "-c", load, args[args.index("--log") + 1], args[args.index("--seconds") + 1]]
    return scope


@pytest.fixture
def stand_ins(pc, monkeypatch):
    seen = []
    monkeypatch.setattr(vramfull, "scope", stand_in_scope(pc, seen))
    monkeypatch.setattr(vramfull, "count_messages", lambda a, b: {**{k: 0 for k in vramfull.MESSAGES}, "seconds_read": b - a})
    pause = vramfull.pause
    monkeypatch.setattr(vramfull, "pause", lambda s: pause(0.1 if s == 5 else s))
    return seen


def test_a_run_alternates_restores_and_reports(pc, stand_ins, tmp_path, capsys):
    (pc.session / "dmem.low").write_text(f"{REGION} 12345\n")
    kwin = iter([408309760, 300 << 20])                                     # KWin's memory: 389 MiB at first, then 300, then 389 again
    real = pc.sample
    pc.sample = lambda scope=None: {**real(scope), "kwin": next(kwin, 408309760)}
    assert vramfull.run(pc, tmp_path / "out", 1, 2, 512) == 0
    assert pc.low(pc.session) == 12345
    assert [(p, low) for _, p, low in stand_ins] == [("tgosbench.wlframes", 0), ("tgosbench.vkload", 0), ("tgosbench.wlframes", FULL), ("tgosbench.vkload", FULL)]
    assert [pc.low(pc.app / f"{n}.scope") for n, p, _ in stand_ins if p == "tgosbench.vkload"] == [FULL, FULL]          # favoured, as a game with the focus is
    a, b = (json.loads((tmp_path / "out" / d / "result.json").read_text()) for d in ("00-A", "01-B"))
    assert a["longest_still_s"] > 1.1 and b["longest_still_s"] < 0.9
    assert a["load_ended_well"] and a["load_mib"] == 128 and a["stopped"] is None and a["seconds_read"] >= 4
    assert (a["kwin_first_mib"], a["kwin_least_mib"], b["kwin_least_mib"]) == (389, 300, 389)
    text = capsys.readouterr().out
    assert "never full" in text and "too few" in text and "12345 again" in text and "No picture was refused in any turn" in text
    assert f"| longest_still_s | {a['longest_still_s']} | {b['longest_still_s']} | too few |" in text
    assert json.loads((tmp_path / "out/setup.json").read_text())["load_mib"] == (FULL >> 20) + 512


def test_a_picture_that_stands_still_ends_the_turn_and_the_load(pc, stand_ins, tmp_path, monkeypatch):
    assert 10 <= vramfull.STILL_LIMIT <= 15                                  # what the person at the PC is told
    monkeypatch.setattr(vramfull, "STILL_LIMIT", 0.4)
    t = time.monotonic()
    r = vramfull.turn(pc, 0, "A", tmp_path / "t", 20, 512)
    assert "stood still" in r["stopped"] and r["stood_still"] and not r["load_ended_well"] and time.monotonic() - t < 12


@pytest.mark.parametrize("load, still, words", [
    ("import sys, time; time.sleep(60)", "0", "did not end"),
    (LOAD, "gone", "the window's program ended"),
    (LOAD, "game", "Wine or Proton was started"),
])
def test_what_ends_a_turn_is_named_and_no_further_turn_starts(pc, root, stand_ins, tmp_path, monkeypatch, load, still, words):
    scope = stand_in_scope(pc, [], load, still="0")

    def ends(name, program, *a):
        command = scope(name, program, *a)
        if still == "gone" and program == "tgosbench.wlframes":
            command[2] = command[2].replace("exec ", "timeout 2.5 ")         # KWin's end is the end of every window
        if still == "game" and program == "tgosbench.vkload":
            write(root / "proc/99/comm", "wineserver\n")
        return command
    monkeypatch.setattr(vramfull, "scope", ends)
    if load != LOAD:
        monkeypatch.setattr(vramfull, "TOO_LONG", 0.5)
    t = time.monotonic()
    assert vramfull.run(pc, tmp_path / "out", 2, 4, 0) == 1 and time.monotonic() - t < 25
    assert [p.name for p in sorted((tmp_path / "out").glob("0*"))] == ["00-A"]
    r = json.loads((tmp_path / "out/00-A/result.json").read_text())
    assert words in r["stopped"] and not r["stood_still"]


def test_without_pictures_the_card_is_not_filled(pc, stand_ins, tmp_path, monkeypatch):
    """A screen that is off or locked, or a hidden window: KWin then says of no picture that it was shown."""
    monkeypatch.setattr(sys.modules[__name__], "WINDOW", "import time; print('# start=0', flush=True); time.sleep(30)")
    seen = []
    monkeypatch.setattr(vramfull, "scope", stand_in_scope(pc, seen))
    monkeypatch.setattr(vramfull.comes_true, "__defaults__", (0.7,))
    with pytest.raises(vramfull.CannotRun, match="the screen is off or locked"):
        vramfull.run(pc, tmp_path / "out", 1, 6, 0)
    assert [p for _, p, _ in seen] == ["tgosbench.wlframes"] and pc.low(pc.session) == 0


@pytest.mark.parametrize("program", ["wlframes", "vkload"])
def test_a_program_without_its_memory_limit_ends_the_run(pc, stand_ins, tmp_path, monkeypatch, program):
    good, bad = stand_in_scope(pc, []), stand_in_scope(pc, [], cap="max")
    monkeypatch.setattr(vramfull, "scope", lambda n, p, *a: (bad if p.endswith(program) else good)(n, p, *a))
    monkeypatch.setattr(vramfull.comes_true, "__defaults__", (0.7,))
    with pytest.raises(vramfull.CannotRun, match="not in force"):
        vramfull.run(pc, tmp_path / "out", 1, 6, 0)
    assert pc.low(pc.session) == 0


def test_a_leftover_of_an_earlier_run_is_not_taken_for_the_old_setting(pc, tmp_path):
    pc.set_low(pc.session, FULL)
    with pytest.raises(vramfull.CannotRun, match="Did an earlier run end"):
        vramfull.run(pc, tmp_path / "out", 1, 6, 0)
    assert not (tmp_path / "out").exists()


def test_without_the_guard_nothing_starts(pc, stand_ins, tmp_path, monkeypatch):
    monkeypatch.setattr(vramfull, "GUARD", "raise SystemExit(1)")
    with pytest.raises(vramfull.CannotRun, match="did not start"):
        vramfull.run(pc, tmp_path / "out", 1, 6, 0)
    assert not stand_ins


def test_a_program_that_ignores_the_end_is_killed(monkeypatch):
    c = subprocess.Popen([sys.executable, "-c", "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); print(flush=True); time.sleep(60)"], stdout=subprocess.PIPE)
    c.stdout.readline()
    wait = c.wait
    monkeypatch.setattr(c, "wait", lambda timeout: wait(min(timeout, 0.5)))
    vramfull.end_programs([c])
    assert c.returncode == -signal.SIGKILL


def test_a_game_that_starts_meanwhile_ends_the_test(pc, root, stand_ins, tmp_path, monkeypatch, capsys):
    turn = vramfull.turn

    def with_game(*a):
        r = turn(*a)
        write(root / "proc/99/comm", "wineserver\n")
        return r
    monkeypatch.setattr(vramfull, "turn", with_game)
    vramfull.run(pc, tmp_path / "out", 2, 1, 0)
    assert [p.name for p in sorted((tmp_path / "out").glob("0*"))] == ["00-A"] and "Wine or Proton is running" in capsys.readouterr().out


def test_the_end_of_xwayland_ends_the_test_and_is_in_the_report(pc, stand_ins, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(vramfull, "count_messages", lambda a, b: {**{k: 0 for k in vramfull.MESSAGES}, "xwayland_ended": 1})
    vramfull.run(pc, tmp_path / "out", 2, 1, 0)
    assert [p.name for p in sorted((tmp_path / "out").glob("0*"))] == ["00-A"]
    assert "turn 1: Xwayland ended" in capsys.readouterr().out
    assert vramfull.MESSAGES["xwayland_ended"] == (("_COMM=kwin_wayland",), "The X11 connection broke")          # KWin 6.8.4, src/xwl/xwayland.cpp


# A whole run in a process of its own, so that it can be stopped as a person or the desktop would.
DRIVER = """
import sys
from pathlib import Path
sys.path[:0] = [{tests!r}]
import test_vramfull as t
pc = t.vramfull.Pc({root!r}, 1000)
t.vramfull.scope = t.stand_in_scope(pc, [])
t.vramfull.count_messages = lambda a, b: {{k: 0 for k in t.vramfull.MESSAGES}}
t.vramfull.Pc = lambda: pc
sys.exit(t.vramfull.main(["run", "--out", {out!r}, "--runs", "2", "--seconds", {seconds!r}]))
"""


def one_stopped_run(root, out, low, signals, in_the_pause, tree=False):
    """Start a run, send the signals 0.2 ms apart while the setting is changed, and return (exit code, output) after everything it started has ended."""
    pc = vramfull.Pc(str(root), 1000)
    pc.set_low(pc.session, low)
    p = subprocess.Popen([sys.executable, "-c", DRIVER.format(tests=str(Path(__file__).parent), root=str(root), out=str(out), seconds="6" if in_the_pause else "25")], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                         text=True, process_group=0, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    end = time.monotonic() + 30
    while time.monotonic() < end and not ((out / "00-A/result.json").exists() if in_the_pause else (out / "00-A/samples.jsonl").exists() or pc.low(pc.session) == 0):
        time.sleep(0.01)
    if not in_the_pause:
        time.sleep(2.5)                                                       # both programs run now
    assert pc.low(pc.session) == 0
    family = [p.pid]
    if tree:                                                                  # whoever stops a shell stops everything below it
        for stat in Path("/proc").glob("[0-9]*/stat"):
            try:
                pid, rest = int(stat.parent.name), stat.read_text(errors="replace").rpartition(")")[2].split()          # every process of the machine: a name need not be text
            except OSError:
                continue
            if int(rest[1]) in family or int(rest[2]) == os.getpgid(p.pid) != os.getpgid(0):
                family.append(pid)
    for s in signals:
        for pid in family:
            try:
                os.kill(pid, s)
            except ProcessLookupError:
                pass
        time.sleep(0.0002)
    text = p.communicate(timeout=15)[0]                                       # long before the turn would end; the programs of the test hold no copy of this pipe
    end = time.monotonic() + 5
    while pc.low(pc.session) != low and time.monotonic() < end:               # after a kill the guard is the one who writes
        time.sleep(0.01)
    return p.returncode, text, pc.low(pc.session)


@pytest.mark.parametrize("signals, in_the_pause, tree", [((signal.SIGHUP, signal.SIGHUP), True, False), ((signal.SIGINT, signal.SIGINT, signal.SIGTERM), False, False),
                                                         ((signal.SIGKILL,), False, False), ((signal.SIGTERM, signal.SIGKILL), False, True)])
def test_the_setting_goes_back_however_the_test_is_ended(root, tmp_path, signals, in_the_pause, tree):
    code, text, low = one_stopped_run(root, tmp_path / "out", 4242, signals, in_the_pause, tree)
    assert low == 4242
    if signal.SIGKILL in signals:
        assert code == -signal.SIGKILL
    else:
        assert code == 130 and "4242 again" in text and "Traceback" not in text
        assert [p.name for p in sorted((tmp_path / "out").glob("0*"))] == ["00-A"]                     # no further turn
        assert ("stopped: somebody ended the test" in text) != in_the_pause                       # and a running one does not go on to its end


def test_a_setting_that_cannot_be_put_back_is_said_loudly(pc, stand_ins, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(vramfull, "GUARD", vramfull.GUARD.replace('open(path, "w").write(old)', ""))
    real = pc.set_low
    monkeypatch.setattr(pc, "set_low", lambda g, v: None if g == pc.session and v == 777 else real(g, v))
    (pc.session / "dmem.low").write_text(f"{REGION} 777\n")
    with pytest.raises(vramfull.CannotRun, match="could NOT be put back: dmem.low of session.slice is 17095983104, it was 777"):
        vramfull.run(pc, tmp_path / "out", 1, 1, 0)
    assert "again, as before" not in capsys.readouterr().out


# ------------------------------------------------------------------------------------------------ the report
def result(folder, name, **change):
    r = {"arm": name[-1], "stopped": None, "stood_still": False, "load_ended_well": True, "vram_top_share": 0.99, "longest_still_s": 1.0, "still_s": 1.0,
         "still_over_1s": 0, "pictures_per_s": 60, "pin_failed": 1, "commands_refused": 0, "commit_failed": 0, "xwayland_ended": 0, "kwin_least_mib": 300, "load_frames_per_s": 50.0}
    write(folder / name / "result.json", json.dumps({**r, **change}))


def test_the_report_compares_only_turns_that_ran_to_their_end(tmp_path):
    for i, (arm, still) in enumerate(zip("ABBAABBA", (5, 1, 1.1, 6, 7, 1.2, 1.3, 8))):
        result(tmp_path, f"{i:02d}-{arm}", longest_still_s=still, still_s=still)
    clean = vramfull.report(tmp_path)
    assert "| longest_still_s | 5, 6, 7, 8 | 1, 1.1, 1.2, 1.3 | 0.0286 |" in clean and "*" not in clean.split("two-sided")[1] and "Notes" not in clean and "refused in any turn" not in clean
    result(tmp_path, "03-A", longest_still_s=15.2, still_s=15.2, stopped="the picture stood still for 15 s", stood_still=True, load_ended_well=False)
    result(tmp_path, "04-A", longest_still_s=0.1, still_s=0.1, load_ended_well=False)
    result(tmp_path, "05-B", longest_still_s=0.2, still_s=0.2, stopped="the window's program ended", vram_top_share=0.9)
    text = vramfull.report(tmp_path)
    assert "| longest_still_s | 5, 15.2, 0.1*, 8 | 1, 1.1, 0.2*, 1.3 | 0.1 |" in text                 # 3 against 3
    assert "| still_s | 5, 15.2*, 0.1*, 8 | 1, 1.1, 0.2*, 1.3 | 0.1 |" in text                        # 2 against 3
    for words in ("turn 4 was stopped: the picture stood still", "turn 5: the filling program failed", "turn 6 was stopped: the window's program ended", "turn 6: the card was never full (90%)",
                  "did not run to its end"):
        assert words in text


def test_the_report_says_when_the_fault_did_not_happen(tmp_path):
    result(tmp_path, "00-A", pin_failed=0)
    result(tmp_path, "01-B", pin_failed=0)
    assert "**No picture was refused in any turn." in vramfull.report(tmp_path)
    result(tmp_path, "01-B", pin_failed=None)                                                     # a journal that cannot be read is not a journal without the message
    assert "No picture was refused" not in vramfull.report(tmp_path) and "it is not known whether a picture was refused" in vramfull.report(tmp_path)


# ------------------------------------------------------------------------------------------------ the window's program, against a tiny compositor
class Compositor(threading.Thread):
    """Speaks just enough of Wayland to show `count` pictures, 10 ms apart, with one pause."""

    def __init__(self, path: Path, clock: int, pause_after: int, pause: float, close_after: int = 0):
        super().__init__(daemon=True)
        self.clock, self.pause_after, self.pause, self.close_after, self.seen, self.early = clock, pause_after, pause, close_after, [], 0
        self.server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        self.server.bind(str(path))
        self.server.listen(1)

    def run(self):
        c, _ = self.server.accept()
        names = ["wl_compositor", "wl_shm", "xdg_wm_base", "wp_presentation", "zwp_idle_inhibit_manager_v1"]
        ids, rest, shown, frame, feedback = {}, b"", 0, None, None
        try:
            while True:
                data, fds, *_ = socket.recv_fds(c, 65536, 4)
                if not data:
                    return
                events, rest = wlframes.split(rest + data)
                for obj, op, body in events:
                    word = struct.unpack_from("=I", body)[0] if len(body) >= 4 else 0
                    if (obj, op) == (1, 0):                                                       # sync
                        c.sendall(wlframes.message(word, 0, 0))
                    elif (obj, op) == (1, 1):                                                     # get_registry
                        ids["registry"] = word
                        for i, n in enumerate(names):
                            c.sendall(wlframes.message(word, 0, i, n, 4))
                    elif obj == ids.get("registry"):
                        ids[wlframes.string(body, 4)] = struct.unpack_from("=I", body, len(body) - 4)[0]
                        if wlframes.string(body, 4) == "wp_presentation":
                            c.sendall(wlframes.message(ids["wp_presentation"], 0, self.clock))
                    elif obj == ids.get("xdg_wm_base") and op == 2:
                        ids["xdg"] = word
                    elif obj == ids.get("xdg") and op == 1:
                        ids["top"] = word
                    elif obj == ids.get("wl_compositor"):
                        ids["surface"] = word
                    elif obj == ids.get("surface") and op == 3:
                        frame = word
                    elif obj == ids.get("wp_presentation") and op == 1:
                        feedback = struct.unpack_from("=I", body, 4)[0]
                    elif obj == ids.get("surface") and op == 6:
                        if frame is None:                                                         # the first commit has no buffer: configure
                            c.sendall(wlframes.message(ids["xdg"], 0, 7))
                            continue
                        if shown == 5:
                            c.sendall(wlframes.message(ids["xdg_wm_base"], 0, 99))                 # a ping
                        time.sleep(self.pause if shown == self.pause_after else 0.01)
                        more = select.select([c], [], [], 0)[0] and c.recv(1, socket.MSG_PEEK)     # nothing to read: the window has ended
                        self.early += bool(more) and shown > 7                                    # a picture drawn before it was asked for
                        now = time.clock_gettime(self.clock)
                        told = wlframes.message(feedback, 2) if shown % 10 == 9 else wlframes.message(feedback, 1, 0, int(now), int(now % 1 * 1e9), 0, 0, 0, 0)
                        c.sendall(told + wlframes.message(frame, 0, 0) + wlframes.message(self.buffer, 0))                                # every tenth is dropped
                        shown += 1
                        if shown == self.close_after:
                            c.sendall(wlframes.message(ids["top"], 1))
                    if obj == ids.get("surface") and op == 1:
                        self.buffer = word
                    self.seen.append((next((k for k, v in ids.items() if v == obj), obj), op, word))
        except OSError:
            return


@pytest.mark.parametrize("clock", [time.CLOCK_MONOTONIC, time.CLOCK_MONOTONIC_RAW, time.CLOCK_REALTIME])
def test_the_window_records_when_pictures_were_shown(tmp_path, monkeypatch, clock):
    path = Path(__import__("tempfile").mkdtemp(prefix="wl")) / "s"                                  # a socket's path must be short
    server = Compositor(path, clock, 20, 0.5)
    server.start()
    monkeypatch.setenv("WAYLAND_DISPLAY", str(path))
    begin = time.monotonic()
    r = wlframes.record(tmp_path / "out.csv", 1.5)
    shown, head = vramfull.read_shown(tmp_path / "out.csv")
    assert r["shown"] == len(shown) > 25 and head["drawn"] == r["drawn"]
    assert r["drawn"] // 10 - r["dropped"] in (0, 1) and r["drawn"] - r["shown"] - r["dropped"] in (0, 1)        # the last one may still be unanswered
    assert ("xdg", 4, 7) in server.seen and ("xdg_wm_base", 3, 99) in server.seen                  # it answered the configure and the ping
    assert ("zwp_idle_inhibit_manager_v1", 1) in [x[:2] for x in server.seen] and not server.early
    assert begin - 0.01 < shown[0] < shown[-1] < time.monotonic() + 0.01                           # on the monotonic clock, whichever the compositor uses
    gaps = sorted(b - a for a, b in zip(shown, shown[1:]))
    assert 0.45 < gaps[-1] and gaps[-2] < 0.4


def test_a_closed_window_ends_the_recording(tmp_path, monkeypatch):
    path = Path(__import__("tempfile").mkdtemp(prefix="wl")) / "s"
    Compositor(path, time.CLOCK_MONOTONIC, 10 ** 6, 0, close_after=10).start()
    monkeypatch.setenv("WAYLAND_DISPLAY", str(path))
    t = time.monotonic()
    wlframes.record(tmp_path / "out.csv", 5)
    assert time.monotonic() - t < 3 and vramfull.read_shown(tmp_path / "out.csv")[1]["closed"] == 1


def test_wayland_messages_round_trip_and_a_half_one_waits():
    m = wlframes.message(5, 2, 7, "abc", -1)
    assert len(m) % 4 == 0
    events, rest = wlframes.split(m + m[:9])
    assert [(o, p) for o, p, _ in events] == [(5, 2)] and rest == m[:9]
    assert wlframes.string(events[0][2], 4) == "abc"
    with pytest.raises(wlframes.Gone):
        wlframes.split(struct.pack("=II", 1, 4 << 16))


# ------------------------------------------------------------------------------------------------ the filling program
def test_the_memory_type_is_on_the_card_and_hidden_from_the_processor():
    p = vkload.MemProps()
    p.nt = 4
    for i, flags in enumerate((0x6, 0x7, 0x1, 0x1)):
        p.types[i].flags = flags
    assert vkload.device_local(p) == 2
    p.nt = 2
    assert vkload.device_local(p) == 1
    p.nt = 1
    with pytest.raises(vkload.VkError):
        vkload.device_local(p)


def test_only_the_wanted_kind_of_card_is_used():
    found = [("integrated", "a", 1), ("discrete", "b", 2), ("software", "c", 3)]
    assert vkload.choose(found, "discrete")[1] == "b" and vkload.choose(found, "software")[1] == "c"
    with pytest.raises(vkload.VkError, match="no discrete card"):
        vkload.choose(found[:1], "discrete")


class FakeCard:
    name, kind = "fake", "software"

    def __init__(self, room, breaks_at=None):
        self.room, self.blocks, self.most, self.breaks_at, self.did, self.now = room, [], 0, breaks_at, [], 100.0

    def take(self):
        self.did.append("take")
        if len(self.blocks) >= self.room:
            return False
        self.blocks.append(1)
        self.most = max(self.most, len(self.blocks))
        return True

    def give_back(self, i):
        self.did.append("give back")
        self.blocks.pop(i)

    def frame(self, n, touch):
        self.did.append("frame")
        if n == self.breaks_at:
            self.log_then = self.log.read_text()
            raise vkload.VkError("vkQueueSubmit: -4")
        self.now += 0.002

    def monotonic(self):
        return self.now

    def idle(self):
        self.did.append("idle")


@pytest.mark.parametrize("room, held, refused", [(99, 10, 0), (4, 4, 1)])
def test_the_filling_program_grows_holds_churns_and_gives_back(tmp_path, monkeypatch, room, held, refused):
    c = FakeCard(room)
    monkeypatch.setattr(vkload, "time", c)                                                         # its clock goes on by 2 ms per frame
    r = vkload.run(c, 640, 0.9, 1, tmp_path / "l.csv", churn=10)
    assert (r["mib"], r["refused"], c.blocks, c.most) == (held * 64, refused, [], held) and r["churned"] == 6
    assert vramfull.load_speed(tmp_path / "l.csv")["load_mib"] == held * 64
    at = [i for i, x in enumerate(c.did) if x == "give back"][:r["churned"]]
    assert all(c.did[i - 1:i + 3] == ["idle", "give back", "take", "frame"] for i in at)          # never while the card may still use it, and taken again at once
    rows = [tuple(map(float, x.split(","))) for x in (tmp_path / "l.csv").read_text().splitlines() if x[0] != "#"]
    full = next(t for t, m in rows if m == held * 64)
    assert full - 100 < 0.31                                                                       # in the first third of the time


def test_a_refused_submission_is_an_error_and_the_log_is_kept(tmp_path, monkeypatch, capsys):
    ends = []
    card = FakeCard(99, breaks_at=20)
    card.log = tmp_path / "l.csv"
    monkeypatch.setattr(vkload, "Card", lambda software: card)
    monkeypatch.setattr(vkload.signal, "signal", lambda *a: ends.append(a))
    monkeypatch.setattr(vkload.signal, "alarm", ends.append)
    assert vkload.main(["--mib", "640", "--seconds", "5", "--log", str(tmp_path / "l.csv")]) == 1
    assert "vkQueueSubmit" in capsys.readouterr().err and vramfull.load_speed(tmp_path / "l.csv")["load_mib"] >= 64
    assert card.log_then.count("\n") == 21                                                         # each line at once, for a program that is killed writes nothing more
    assert ends == [(signal.SIGALRM, signal.SIG_DFL), 45]                                          # it ends by itself, whatever hangs


class FakeVulkan:
    """Notes what a frame asks of the driver."""

    def __init__(self):
        self.fills, self.fences, self.waits, self.now = [], [], [], []

    def __getattr__(self, name):
        def f(*a):
            if name == "vkCmdFillBuffer":
                self.now.append(a[1].value)
            elif name == "vkQueueSubmit":
                self.fills.append(self.now)
                self.now = []
                self.fences.append(a[3].value)
            elif name == "vkWaitForFences":
                self.waits.append(a[2]._obj.value)
            return 0
        return f


def test_a_frame_writes_its_blocks_in_16_submissions_and_waits_for_the_third_last():
    c = vkload.Card.__new__(vkload.Card)
    c.vk, c.dev, c.queue = FakeVulkan(), None, None
    c.cmds = (vkload.P * (vkload.AHEAD * vkload.SUBMITS))(*range(1, vkload.AHEAD * vkload.SUBMITS + 1))
    c.fences = [vkload.u64(100 + i) for i in range(vkload.AHEAD)]
    c.blocks = [(vkload.u64(1000 + i), None) for i in range(50)]
    for n in range(4):
        c.frame(n, 40)
    assert vkload.AHEAD * vkload.SUBMITS > 32                                                      # amdgpu_sched_jobs: from here on the kernel waits with the game's lock held
    assert c.vk.waits == [100, 101, 102, 100]
    assert [f for f in c.vk.fences if f] == [100, 101, 102, 100] and len(c.vk.fences) == 4 * 16 and c.vk.fences[15] == 100
    frames = [sorted(b for part in c.vk.fills[i * 16:i * 16 + 16] for b in part) for i in range(4)]
    assert frames[0] == list(range(1000, 1040)) and frames[1] == sorted([*range(1040, 1050), *range(1000, 1030)]) and all(len(p) in (2, 3) for p in c.vk.fills)


# ------------------------------------------------------------------------------------------------ the kernel's rules
def test_the_protection_rules():
    protection.check()


# ------------------------------------------------------------------------------------------------ --tearing and --only (KI-82 with a fullscreen window that asks for tearing)
TEARING_WINDOW = """
import sys, time
end, mode = time.monotonic() + float(sys.argv[2]), sys.argv[3]
if mode == "not offered":
    sys.exit(3)
print("# start=0", flush=True)
print(f"# t=0 fullscreen={int(mode != 'small')} activated={int(mode != 'not active')} width=3840 height=2160", flush=True)
begin = time.monotonic()
while time.monotonic() < end:
    torn = mode == "tears" or mode == "tears late" and time.monotonic() - begin > 1
    print(f"{time.monotonic():.6f},{6 if torn else 7}", flush=True)
    time.sleep(0.01)
"""


def tearing_scope(pc, seen, mode, cap=1 << 30):
    """As stand_in_scope, with a window's program that writes what wlframes writes since --tearing: the window's state, and the flags of each picture (6: shown with
    tearing, 7: at the monitor's refresh). `seen` gets each program with its arguments."""
    plain = stand_in_scope(pc, [], cap=cap)

    def scope(name, program, *args):
        command = plain(name, program, *args)
        seen.append((program, args))
        if program == "tgosbench.wlframes":
            command[4:] = [TEARING_WINDOW, args[0], args[2], mode]
        return command
    return scope


def test_a_tearing_turn_has_a_fullscreen_window_that_asks_for_tearing_and_counts_the_torn_pictures(pc, stand_ins, tmp_path, monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(vramfull, "scope", tearing_scope(pc, seen, "tears late"))                # KWin tears from the second second on: the tool waits for it
    assert (vramfull.TEARING_WAIT, vramfull.no_tearing.__defaults__) == (5.0, (5.0,))
    t = time.monotonic()
    assert vramfull.run(pc, tmp_path / "out", 1, 2, 512, tearing=True, only="A") == 0
    assert seen[0][0] == "tgosbench.wlframes" and seen[0][1][1:] == ("--seconds", "62", "--fullscreen", "--tearing")
    assert [program for program, _ in seen] == ["tgosbench.wlframes", "tgosbench.vkload"] and time.monotonic() - t < 8.5          # it did not wait the whole 5 seconds
    r = json.loads((tmp_path / "out/00-A/result.json").read_text())
    assert 100 < r["tearing_pictures"] < 250                                  # the pictures of the two seconds of filling, not those of the wait before
    assert r["window_activated"] is True and r["stopped"] is None and r["load_ended_well"] and (r["commit_invalid"], r["commit_nomem"]) == (0, 0)
    assert json.loads((tmp_path / "out/setup.json").read_text())["tearing"] is True
    text = capsys.readouterr().out
    for row in (f"| tearing_pictures | {r['tearing_pictures']} |  | too few |", "| window_activated | True |  | too few |", "| commit_invalid | 0 |  | too few |", "| commit_nomem | 0 |  | too few |"):
        assert row in text, text


def test_a_run_without_tearing_starts_the_window_as_before_and_needs_no_tearing(pc, stand_ins, tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(vramfull, "scope", tearing_scope(pc, seen, "not active"))
    monkeypatch.setattr(vramfull, "no_tearing", lambda *a: pytest.fail("a run without --tearing looked for tearing"))
    assert vramfull.run(pc, tmp_path / "out", 1, 1, 512, only="A") == 0
    assert [args[1:] for program, args in seen if program == "tgosbench.wlframes"] == [("--seconds", "61")]
    r = json.loads((tmp_path / "out/00-A/result.json").read_text())
    assert (r["tearing_pictures"], r["window_activated"], r["stopped"], r["load_ended_well"]) == (0, False, None, True)
    assert json.loads((tmp_path / "out/setup.json").read_text())["tearing"] is False


@pytest.mark.parametrize("mode, words", [("not active", "no tearing: the test's window is not the active one, and KWin tears only for the active window"),
                                         ("small", "no tearing: KWin did not make the test's window fullscreen"),
                                         ("at the refresh", "no tearing: the window is fullscreen and active, and still no picture came without the VSYNC flag in 1 s")])
def test_a_turn_in_which_kwin_does_not_tear_is_void_and_the_card_is_not_filled(pc, stand_ins, tmp_path, monkeypatch, capsys, mode, words):
    seen = []
    monkeypatch.setattr(vramfull, "scope", tearing_scope(pc, seen, mode))
    monkeypatch.setattr(vramfull.no_tearing, "__defaults__", (0.6,))
    (pc.session / "dmem.low").write_text(f"{REGION} 4242\n")
    assert vramfull.run(pc, tmp_path / "out", 2, 2, 512, tearing=True) == 1
    assert [program for program, _ in seen] == ["tgosbench.wlframes"] and pc.low(pc.session) == 4242                  # the filling program never started, and the setting is back
    assert [p.name for p in sorted((tmp_path / "out").glob("0*"))] == ["00-A"]                                           # and no further turn
    r = json.loads((tmp_path / "out/00-A/result.json").read_text())
    assert r["stopped"] == words and not r["stood_still"] and not r["load_ended_well"] and (r["load_mib"], r["vram_top_share"]) == (0, 0)
    assert r["window_activated"] is (mode != "not active") and r["tearing_pictures"] == 0
    text = capsys.readouterr().out
    assert f"turn 1 was stopped: {words}" in text and "The test stops here." in text and "4242 again" in text


def test_a_compositor_that_offers_no_tearing_is_named_when_tearing_was_asked_for(pc, stand_ins, tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(vramfull, "scope", tearing_scope(pc, seen, "not offered"))               # wlframes ends with 3
    monkeypatch.setattr(vramfull.comes_true, "__defaults__", (0.7,))
    with pytest.raises(vramfull.CannotRun, match=r"does not offer tearing to its windows \(wp_tearing_control_manager_v1\)"):
        vramfull.run(pc, tmp_path / "out", 1, 6, 0, tearing=True)
    with pytest.raises(vramfull.CannotRun, match="the screen is off or locked"):                # without the option the same end of the window's program is what it was before
        vramfull.run(pc, tmp_path / "out2", 1, 6, 0)
    assert [program for program, _ in seen] == ["tgosbench.wlframes"] * 2 and pc.low(pc.session) == 0
    monkeypatch.setattr(vramfull, "scope", tearing_scope(pc, seen, "not offered", cap="max"))    # it ended so early that its scope was never seen
    with pytest.raises(vramfull.CannotRun, match="does not offer tearing to its windows"):
        vramfull.run(pc, tmp_path / "out3", 1, 6, 0, tearing=True)
    with pytest.raises(vramfull.CannotRun, match="the window's program did not start, or the limit on its memory is not in force"):
        vramfull.run(pc, tmp_path / "out4", 1, 6, 0)


def test_turns_of_one_setting_only(pc, stand_ins, tmp_path, monkeypatch, capsys):
    assert vramfull.run(pc, tmp_path / "out", 2, 1, 0, only="B") == 0
    assert [p.name for p in sorted((tmp_path / "out").glob("0*"))] == ["00-B", "01-B"] and [low for _, _, low in stand_ins] == [FULL] * 4 and pc.low(pc.session) == 0
    text = capsys.readouterr().out
    assert "1/2 B" in text and "2/2 B" in text and "0 turns A (desktop not protected), 2 turns B (desktop protected)." in text
    assert json.loads((tmp_path / "out/setup.json").read_text())["order"] == "BB"
    called = []
    monkeypatch.setattr(vramfull, "run", lambda *a: called.append(a[1:]) or 0)
    monkeypatch.setattr(vramfull, "Pc", lambda: pc)
    monkeypatch.setattr(vramfull.signal, "signal", lambda s, handler: None)
    assert vramfull.main(["run", "--out", "x", "--runs", "1", "--tearing", "--only", "A"]) == 0 and vramfull.main(["run", "--out", "x"]) == 0
    assert called == [(Path("x"), 1, 25.0, 512, True, "A"), (Path("x"), 5, 25.0, 512, False, None)]
    with pytest.raises(SystemExit):
        vramfull.main(["run", "--out", "x", "--only", "C"])


def test_files_with_and_without_flags_are_read(tmp_path):
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("# start=10.000000\n10.500000\n10.600000\n# end=11.000000 drawn=3 dropped=1 closed=0\n")          # as wlframes wrote it before the flags were recorded
    new.write_text("# start=10.000000\n# t=10.100000 fullscreen=1 activated=1 width=3840 height=2160\n10.500000,7\n10.600000,6\n10.700000,6\n# t=10.750000 fullscreen=1 activated=0 width=3840 height=2160\n"
                   "10.800000,7\n# end=11.000000 drawn=5 dropped=1 closed=0 tearing=2 fullscreen=1 activated=0 width=3840 height=2160\n")
    assert vramfull.read_shown(old) == ([10.5, 10.6], {"start": 10.0, "end": 11.0, "drawn": 3, "dropped": 1, "closed": 0})
    assert vramfull.read_pictures(old)[0] == [(10.5, None), (10.6, None)]
    assert vramfull.read_shown(new)[0] == [10.5, 10.6, 10.7, 10.8] and vramfull.read_pictures(new)[0] == [(10.5, 7), (10.6, 6), (10.7, 6), (10.8, 7)]
    head = vramfull.read_shown(new)[1]
    assert (head["t"], head["activated"], head["fullscreen"], head["tearing"], head["width"]) == (10.75, 0, 1, 2, 3840)          # of a number that comes twice the last one counts
    pictures = vramfull.read_pictures(new)[0]
    assert [vramfull.tearing_pictures(pictures, a, b) for a, b in ((10, 11), (10.65, 11), (10.75, 11), (10, 10.2))] == [2, 1, 0, 0]
    assert vramfull.tearing_pictures(vramfull.read_pictures(old)[0], 10, 11) is None and vramfull.tearing_pictures([], 10, 11) == 0          # a file without flags does not say
    assert vramfull.no_tearing(old, 0) == "no tearing: KWin did not make the test's window fullscreen"
    assert vramfull.no_tearing(new, 0) == "no tearing: the test's window is not the active one, and KWin tears only for the active window"
    new.write_text(new.read_text().replace("activated=0", "activated=1"))
    assert vramfull.no_tearing(new, 0) is None
    new.write_text(new.read_text().replace(",6", ",7"))
    assert vramfull.no_tearing(new, 0) == "no tearing: the window is fullscreen and active, and still no picture came without the VSYNC flag in 0 s"
    new.write_text(new.read_text().replace(",7", ",2"))                      # any flags without the VSYNC bit
    assert vramfull.no_tearing(new, 0) is None and vramfull.tearing_pictures(vramfull.read_pictures(new)[0], 10, 11) == 4


def test_the_report_has_the_later_rows_only_where_they_were_recorded(tmp_path):
    for name in ("00-A", "01-B"):
        result(tmp_path / "before", name)
    assert not any(row in vramfull.report(tmp_path / "before") for row in vramfull.LATER) and vramfull.LATER == ("commit_invalid", "commit_nomem", "tearing_pictures", "window_activated")
    new = {"commit_invalid": 0, "commit_nomem": 0, "tearing_pictures": 4100, "window_activated": True}
    result(tmp_path / "now", "00-A", **{**new, "commit_invalid": 3, "commit_nomem": 1, "tearing_pictures": 4000})
    result(tmp_path / "now", "01-B", **new)
    result(tmp_path / "now", "02-B", **{**new, "tearing_pictures": 0, "window_activated": False}, stopped="no tearing: KWin did not make the test's window fullscreen", load_ended_well=False)
    result(tmp_path / "now", "03-A", **new)
    text = vramfull.report(tmp_path / "now")
    for row in ("| commit_invalid | 3, 0 | 0, 0* | too few |", "| commit_nomem | 1, 0 | 0, 0* | too few |", "| tearing_pictures | 4000, 4100 | 4100, 0* | too few |",
                "| window_activated | True, True | True, False* | too few |", "turn 3 was stopped: no tearing: KWin did not make the test's window fullscreen"):
        assert row in text, text
    assert text.index("| vram_top_share") < text.index("| commit_invalid") < text.index("| window_activated")
    result(tmp_path / "now", "02-B", **new)
    assert "| window_activated | True, True | True, True | 1 |" in vramfull.report(tmp_path / "now")


def test_the_report_of_the_run_on_the_pc_is_what_was_stored_with_it():
    """PHYSICAL evidence of 2026-12-22, recorded before the later rows existed: its report must not change."""
    run = BENCH.parent / "evidence/fixes/vram-full/pc-run-2026-12-22/run"
    assert vramfull.report(run) + "\n" == (run / "report.txt").read_text()


def test_a_wait_asks_once_more_when_its_time_is_over(monkeypatch):
    """A program that stood still past the limit of its wait: what came true in that time counts."""
    import types
    for answers, expected in (([False, True], True), ([False, False], False), ([True], True)):
        clock, said = iter([0.0, 10.0]), iter(answers)                        # the limit of 5 s is over at the second reading
        monkeypatch.setattr(vramfull, "time", types.SimpleNamespace(monotonic=lambda: next(clock), sleep=lambda s: None))
        assert vramfull.comes_true(lambda: next(said), 5) is expected
