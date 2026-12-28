"""Unit tests for bench/screenpace.py. UNIT only: the trace is made up in the kernel's format (events/*/format of 7.3.9), and the window runs against the stand-in compositor of
test_wlframes_tearing.py. No graphics card and no real KWin is involved.
Run: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider bench/tests/test_screenpace.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH))

import screenpace as sp  # noqa: E402


def line(t: float, event: str, rest: str, who: str = "kworker/u97:2-4711") -> str:
    return f"{who:>23}    [003] d..1. {t:.6f}: {event}: {rest}"


def trace(frames: int, step: float = 0.01, drawn: bool = True, late: set[int] = frozenset(), wait: float = 0.002) -> list[str]:
    """A game's pictures, one every STEP seconds. DRAWN: KWin draws each one again, and its work is done WAIT after it was handed to the card. LATE: these come one and a half steps later."""
    out, t = [], 1000.0
    for n in range(frames):
        t += step * (2.5 if n in late else 1)
        out.append(line(t - 0.004, "drm_sched_job_queue", f"dev=0000:03:00.0, fence=900:{n}, ring=gfx_0.0.0, job count:1, hw job count:1, client_id:80", "Game Thread 2-900"))
        if drawn:
            out.append(line(t - 0.003, "drm_sched_job_queue", f"dev=0000:03:00.0, fence=500:{n}, ring=gfx_0.0.0, job count:1, hw job count:2, client_id:77", "kwin_wayland-4692"))
            out.append(line(t - 0.003 + wait, "drm_sched_job_done", f"fence=500:{n} signaled", "<idle>-0"))
        out.append(line(t - 0.001, "drm_sched_job_done", f"fence=900:{n} signaled", "<idle>-0"))
        out.append(line(t, "drm_vblank_event_delivered", f"file=00000000abcdef01, crtc=0, seq={n}"))
    return out


def test_pictures_that_kwin_draws_again_are_told_from_those_it_hands_on():
    again = sp.judged(sp.read(trace(300), {77}))
    assert again["drawn_by_kwin"] == "yes" and again["kwins_work_per_picture"] == 1 and again["kwin_median_ms"] == pytest.approx(2, abs=0.01)
    assert again["per_second"] == 100 and again["median_ms"] == 10 and again["stops"] == 0 and again["pictures"] == 300
    on = sp.judged(sp.read(trace(300, drawn=False), {77}))
    assert on["drawn_by_kwin"] == "no" and on["kwins_work_per_picture"] == 0 and "kwin_median_ms" not in on
    assert sp.judged(sp.read(trace(100) + trace(100, drawn=False), {77}))["drawn_by_kwin"] == "partly"


def test_a_late_picture_is_a_stop():
    found = sp.judged(sp.read(trace(1001, late={100, 400, 700}), {77}))
    assert found["stops"] == 3 and found["stops_in_1000"] == 3 and found["worst_ms"] == 25 and found["median_ms"] == 10 and found["p95_ms"] == 10


def test_only_kwins_own_work_for_the_picture_counts():
    lines = trace(50, drawn=False) + [line(1001, "drm_sched_job_queue", "dev=0000:03:00.0, fence=501:1, ring=sdma0, job count:0, hw job count:0, client_id:77"),
                                      line(1001.1, "drm_sched_job_done", "fence=501:1 signaled")]
    assert sp.read(lines, {77})["work"] == [] and len(sp.read(lines, {80})["work"]) == 50


def test_the_screen_with_the_most_pictures_is_the_games():
    lines = trace(50) + [line(1000 + n, "drm_vblank_event_delivered", f"file=00000000abcdef02, crtc=1, seq={n}") for n in range(5)]
    assert sp.judged(sp.read(lines, {77}))["pictures"] == 50


def test_what_the_kernel_had_no_room_for_is_said():
    assert sp.judged(sp.read(["CPU:3 [LOST 41 EVENTS]", *trace(50), "CPU:4 [LOST 1 EVENTS]", "", "something else"], {77}))["lost_events"] == 42
    with pytest.raises(sp.Cannot, match="no picture"):
        sp.judged(sp.read([], {77}))


def kernel(folder: Path, tracer: str = "nop", events: str = "") -> Path:
    for e in sp.EVENTS:
        (folder / "events" / e).mkdir(parents=True)
        (folder / "events" / e / "enable").write_text("0\n")
    (folder / "current_tracer").write_text(tracer + "\n")
    (folder / "set_event").write_text(events)
    (folder / "trace_clock").write_text("[local] global counter uptime perf mono mono_raw boot tai x86-tsc\n")
    return folder


def test_the_trace_is_as_before_also_after_an_error(tmp_path):
    t = kernel(tmp_path)
    states = lambda: [(t / "events" / e / "enable").read_text().strip() for e in sp.EVENTS] + [(t / "trace_clock").read_text()]
    with pytest.raises(KeyError), sp.Listening(t):
        assert states() == ["1", "1", "1", "mono"]
        raise KeyError
    assert states() == ["0", "0", "0", "local"]


@pytest.mark.parametrize("tracer, events", [("function", ""), ("nop", "sched:sched_switch\n")])
def test_whoever_uses_the_trace_is_left_alone(tracer, events, tmp_path):
    t = kernel(tmp_path, tracer, events)
    with pytest.raises(sp.Cannot, match="something else"), sp.Listening(t):
        pass
    assert (t / "trace_clock").read_text().startswith("[local]") and all((t / "events" / e / "enable").read_text() == "0\n" for e in sp.EVENTS)


def test_a_kernel_without_the_events_is_named(tmp_path):
    t = kernel(tmp_path)
    (t / "events" / sp.EVENTS[2] / "enable").unlink()
    with pytest.raises(sp.Cannot, match="drm_sched_job_done"), sp.Listening(t):
        pass


def test_the_cards_time_goes_to_kwin_the_game_and_the_rest(tmp_path):
    def program(pid, name, client, ns):
        (tmp_path / f"{pid}/fdinfo").mkdir(parents=True, exist_ok=True)
        (tmp_path / f"{pid}/comm").write_text(name + "\n")
        for fd in "7", "8":                                                  # one client behind two files counts once
            (tmp_path / f"{pid}/fdinfo/{fd}").write_text(f"pos:\t0\ndrm-driver:\tamdgpu\ndrm-client-id:\t{client}\ndrm-pdev:\t0000:03:00.0\ndrm-engine-gfx:\t{ns} ns\ndrm-engine-dma:\t0 ns\n")
        (tmp_path / f"{pid}/fdinfo/1").write_text("pos:\t0\n")
    for pid, name, client in (1, "kwin_wayland", 77), (2, "game.exe", 80), (3, "steam", 81):
        program(pid, name, client, 5_000_000_000)
    before = sp.clients(tmp_path)
    assert before[77] == {"program": "kwin_wayland", "card": "0000:03:00.0", "busy": 5_000_000_000} and set(before) == {77, 80, 81}
    program(1, "kwin_wayland", 77, 6_000_000_000)
    program(2, "game.exe", 80, 13_000_000_000)
    program(4, "later", 90, 9_000_000_000)                                   # was not there at the beginning: how much of it falls into the time nobody knows
    assert sp.shares(before, sp.clients(tmp_path), 10) == {"card_percent_kwin": 10.0, "busiest": "game.exe", "card_percent_busiest": 80.0, "card_percent_rest": 0}


def test_what_a_unit_used_is_its_own_and_an_ended_one_is_with_the_one_above():
    before = {"/": 1000, "/system.slice": 500, "/system.slice/tgos-a.service": 100, "/user.slice": 300, "/user.slice/app-12-34.scope": 300}
    after = {"/": 21_000, "/system.slice": 10_500, "/system.slice/tgos-a.service": 5_100, "/user.slice": 6_300, "/user.slice/app-12-34.scope": 4_300, "/user.slice/app-13-35.scope": 1_000}
    assert sp.worked(before, after, 1.0) == {"tgos-a.service": 5.0, "system.slice": 5.0, "app-N-N.scope": 5.0, "/": 4.0, "user.slice": 1.0}


def test_the_groups_of_a_pc_are_read(tmp_path):
    (tmp_path / "system.slice/a.service").mkdir(parents=True)
    for folder, us in ("", 9), ("system.slice", 5), ("system.slice/a.service", 2):
        (tmp_path / folder / "cpu.stat").write_text(f"usage_usec {us}\nuser_usec 1\n")
    assert sp.used(tmp_path) == {"/": 9, "/system.slice": 5, "/system.slice/a.service": 2}


@pytest.mark.parametrize("full", [True, False])
def test_the_window_is_measured_from_its_file(full, tmp_path, monkeypatch, capsys):
    """The stand-in for the window writes what tgosbench/wlframes.py writes."""
    now = iter(range(100, 10_000, 10))
    monkeypatch.setattr(sp, "time", SimpleNamespace(sleep=lambda s: None, monotonic=lambda: float(next(now))))
    monkeypatch.setattr(sp, "used", lambda: {"/": 0})

    def window(command, **_):
        assert command[2] == "tgosbench.wlframes" and "--fullscreen" in command
        rows = [f"{99 + n * 0.1:.6f},7" for n in range(100 + 100 * len(command))]
        Path(command[3]).write_text("\n".join(["# start=1.0", *rows, f"# end=9.0 drawn=900 dropped=2 closed=0 tearing=0 fullscreen={int(full)} activated=1 width=1920 height=1080"]) + "\n")
        return SimpleNamespace(wait=lambda s: 0)
    monkeypatch.setattr(sp.subprocess, "Popen", window)
    out = tmp_path / "r.json"
    code = sp.main(["beside", "--seconds", "10", "--rounds", "2", "--out", str(out)])
    if not full:
        assert code == 1 and "did not fill the screen" in capsys.readouterr().err and not out.exists()
        return
    result = json.loads(out.read_text())
    assert code == 0 and [r["pictures"] for r in result["rounds"]] == [101, 101] and result["rounds"][0]["median_ms"] == 100 and result["rounds"][0]["dropped"] == 2


def test_two_results_stand_side_by_side(tmp_path, capsys):
    def result(name, kind="watch", **more):
        (tmp_path / name).write_text(json.dumps({"format": sp.FORMAT, "kind": kind, "rounds": [{"p99_ms": 12.5, **more}]}))
        return str(tmp_path / name)
    a, b, c = result("a", drawn_by_kwin="yes", units={"tgos-a.service": 3.0}), result("b", drawn_by_kwin="no", units={}), result("c", "beside")
    assert sp.main(["compare", a, b]) == 0
    said = capsys.readouterr().out
    rows = {x.split()[0]: x.split()[1:] for x in said.splitlines() if x.split()}
    assert rows["drawn_by_kwin"] == ["yes", "no"] and rows["p99_ms"] == ["12.50", "12.50"] and rows["tgos-a.service"] == ["3.00", "0.00"]
    assert sp.main(["compare", a, c]) == 1 and "different kinds" in capsys.readouterr().err
    (tmp_path / "d").write_text("{}")
    assert sp.main(["compare", a, str(tmp_path / "d")]) == 1


def test_without_root_the_trace_is_not_touched(monkeypatch, capsys):
    monkeypatch.setattr(sp.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(sp, "Listening", lambda: pytest.fail("touched"))
    assert sp.main(["watch"]) == 1 and "root" in capsys.readouterr().err
