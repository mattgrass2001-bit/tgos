"""Unit tests for bench/screenpace.py. UNIT only: the trace is made up in the kernel's format (events/*/format of 7.3.9), and the window runs against the stand-in compositor of
test_wlframes_tearing.py. No graphics card and no real KWin is involved.
Run: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider bench/tests/test_screenpace.py
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH))

import screenpace as sp  # noqa: E402


def line(t: float, event: str, rest: str, who: str = "kworker/u97:2-4711") -> str:
    return f"{who:>23}    [003] d..1. {t:.6f}: {event}: {rest}"


HZ = 240


def flip(t: float, seq: int, crtc: int = 0) -> str:
    return line(t, "drm_vblank_event_delivered", f"file=00000000abcdef01, crtc={crtc}, seq={seq}")


def work(t: float, took: float, fence: str, client: int, card: str = "0000:03:00.0", ring: str = "gfx_0.0.0", who: str = "kwin_wayland-4692") -> list[str]:
    return [line(t, "drm_sched_job_queue", f"dev={card}, fence={fence}, ring={ring}, job count:1, hw job count:2, client_id:{client}", who), line(t + took, "drm_sched_job_done", f"fence={fence} signaled", "<idle>-0")]


def in_order(lines: list[str]) -> list[str]:
    return sorted(lines, key=lambda x: float(sp.LINE.match(x)[1]))


def trace(seqs, drawn: bool = True, pieces: int = 1, took: float = 0.002, **more) -> list[str]:
    """Flips at these refreshes of a screen with 240 Hz. For each a game gives the card work. DRAWN: KWin draws each picture again, in so many pieces, and the card needs so long for each."""
    out = []
    for n in seqs:
        t = 1000 + n / HZ
        out += work(t - 0.004, 0.003, f"900:{n}", 80, who="Game Thread 2-900") + [flip(t, n)]
        for i in range(pieces if drawn else 0):
            out += work(t - 0.0035 + i * 0.0002, took, f"500:{n * 10 + i}", 77, **more)
    return in_order(out)


def even(fps: float, seconds: float = 20) -> list[int]:
    """The refreshes at which a game with an even frame rate shows its pictures."""
    return sorted({int(n * HZ / fps) + 1 for n in range(int(fps * seconds))})


def seen(lines, hz: float = 0) -> dict:
    return sp.judged(sp.read(lines, {77}), hz)


def test_pictures_that_kwin_draws_again_are_told_from_those_it_hands_on():
    again = seen(trace(range(0, 600, 2)))
    assert again["drawn_by_kwin"] == "yes" and again["kwin_draws_per_second"] == pytest.approx(120, abs=1) and again["kwin_median_ms"] == pytest.approx(2, abs=0.01)
    assert again["per_second"] == 120 and again["refresh_hz"] == 240 and again["refreshes_each"] == "2: 100.0%" and again["pictures"] == 300 and again["lost_events"] == 0
    on = seen(trace(range(0, 600, 2), drawn=False))
    assert on["drawn_by_kwin"] == "no" and on["kwin_draws_per_second"] == 0 and "kwin_median_ms" not in on
    assert seen(trace(range(0, 600)) + trace(range(600, 1200), drawn=False))["drawn_by_kwin"] == "partly"


@pytest.mark.parametrize("fps", [40, 60, 90, 110, 130, 150, 165, 180, 200, 220, 235, 239, 240])
def test_a_game_with_an_even_frame_rate_has_no_stops_whatever_the_rate(fps):
    found = sp.evenness([(1000 + n / HZ + (n % 7) * 1e-5, n) for n in even(fps)])
    assert found["stops"] == found["uneven_in_1000"] == 0 and found["refresh_hz"] == 240 and found["per_second"] == pytest.approx(fps, rel=0.01)


@pytest.mark.parametrize("fps, missed, is_one", [(240, 1, False), (240, 2, True), (120, 1, False), (120, 2, True), (60, 2, False), (60, 4, True)])
def test_a_picture_that_stays_much_longer_than_the_others_is_a_stop(fps, missed, is_one):
    seqs = even(fps)
    for at in 1000, 2000, 3000:
        seqs = [n + missed * (n > at) for n in seqs]
    for shiver in 0, 2e-4:                                                   # the kernel notes the moment a little late now and then
        found = sp.evenness([(1000 + n / HZ + shiver * (n % 3), n) for n in seqs])
        assert found["stops"] == 3 * is_one and found["worst_ms"] == pytest.approx((HZ / fps + missed) * 1000 / HZ, abs=0.5)


def test_pictures_that_stay_long_and_short_in_turn_are_uneven_and_a_new_frame_rate_is_not():
    now, seqs = 0, [0]
    for n in range(600):
        now += (1, 4)[n % 2]
        seqs.append(now)
    assert sp.evenness([(n / HZ, n) for n in seqs])["uneven_in_1000"] > 990
    menu = [*range(0, 2000, 2), *range(2000, 4000, 4)]
    found = sp.evenness([(n / HZ, n) for n in menu])
    assert found["stops"] <= 1 and found["uneven_in_1000"] < 1


def test_a_screen_that_waits_for_the_game_has_no_steps():
    """With a variable rate each picture is one refresh, however long it is."""
    t, shown = 0.0, []
    for n in range(2000):
        t += 0.009 + (n % 5) * 0.0002 + (0.02 if n in (500, 1500) else 0)
        shown.append((t, n))
    for hz in 240, 0:
        found = sp.evenness(shown, hz)
        assert found["stops"] == 2 and found["worst_ms"] == pytest.approx(29, abs=1)
    assert sp.evenness(shown, 240)["refresh_hz"] == "varies" and "refreshes_each" not in sp.evenness(shown, 240)


def test_kwins_work_for_one_picture_counts_once_and_as_long_as_all_of_it():
    twice = seen(trace(range(0, 600, 2), pieces=2))
    assert twice["drawn_by_kwin"] == "yes" and twice["kwin_median_ms"] == pytest.approx(2.2, abs=0.01)
    assert seen(trace(range(0, 600, 4), pieces=2) + [flip(1000 + n / HZ, n) for n in range(2, 600, 4)])["drawn_by_kwin"] == "partly"


@pytest.mark.parametrize("more, says", [
    ([flip(1000 + n / HZ, n, crtc=1) for n in range(300)], "2 screens"),
    ([x for n in range(0, 600, 2) for x in work(1000 + n / HZ, 0.001, f"600:{n}", 77, card="0000:04:00.0")], "2 cards"),
    ([x for n in range(0, 600, 2) for x in work(1000.0005 + n / HZ, 0.001, f"600:{n}", 77)], "more often than the screen changes"),
    (["CPU:3 [LOST 41 EVENTS]", "CPU:4 [LOST 1 EVENTS]", "", "something else"], "events were lost")])
def test_when_other_work_of_kwins_is_in_the_way_it_says_so(more, says):
    found = seen(trace(range(0, 600, 2)) + more)
    assert found["drawn_by_kwin"].startswith("cannot tell") and says in found["drawn_by_kwin"] and found["lost_events"] == (42 if "lost" in says else 0)


def test_a_pointer_that_moves_over_a_drawn_game_does_not_make_it_a_handed_on_one():
    pointer = [flip(1000 + n / HZ, n) for n in range(0, 2400) if n % 12]     # the game 20 times a second, the pointer 240 times
    assert seen(trace(range(0, 2400, 12)) + pointer)["drawn_by_kwin"] == "partly"


def test_a_clock_that_changes_beside_a_handed_on_game_changes_nothing():
    assert seen(trace(range(0, 2400, 2), drawn=False) + work(1003, 0.002, "500:1", 77) + work(1007, 0.002, "500:2", 77) + [flip(1002, 7, crtc=1)])["drawn_by_kwin"] == "no"


def test_only_work_that_draws_counts_and_each_program_is_counted():
    lines = trace(range(0, 400, 2), drawn=False) + work(1001, 0.1, "501:1", 77, ring="sdma0")
    found = sp.read(lines, {77})
    assert found["work"] == [] and found["given"] == {80: 200, 77: 1}


def test_too_little_is_no_result():
    for lines in [], trace(range(50)):
        with pytest.raises(sp.Cannot, match="reached (a|the) screen"):
            seen(lines)


def kernel(folder: Path, tracer: str = "nop", events: str = "", on: str = "1") -> Path:
    for e in sp.EVENTS:
        (folder / "events" / e).mkdir(parents=True)
        (folder / "events" / e / "enable").write_text("0\n")
    (folder / "current_tracer").write_text(tracer + "\n")
    (folder / "set_event").write_text(events)
    (folder / "tracing_on").write_text(on + "\n")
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


def test_a_trace_that_is_switched_off_stays_so(tmp_path):
    with pytest.raises(sp.Cannot, match="switched the kernel's trace off"), sp.Listening(kernel(tmp_path, on="0")):
        pass


RUN = """
import sys, threading, os, time
sys.path.insert(0, {bench!r})
import screenpace as sp
sp.os.geteuid, sp.clients = lambda: 0, lambda: {{77: "kwin_wayland", 80: "game.exe"}}
sp.Listening.__init__.__defaults__ = (sp.Path({folder!r}),)
sys.exit(sp.main(["watch", "--after", "0", "--seconds", "20", "--out", {out!r}]))
"""


@pytest.mark.parametrize("name", ["SIGTERM", "SIGHUP", "SIGQUIT", "SIGINT"])
def test_a_closed_terminal_leaves_the_trace_as_before_and_ctrl_c_keeps_what_was_recorded(name, tmp_path):
    t, out = kernel(tmp_path / "trace"), tmp_path / "r.json"
    os.mkfifo(t / "trace_pipe")
    run = subprocess.Popen([sys.executable, "-B", "-c", RUN.format(bench=str(BENCH), folder=str(t), out=str(out))], stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
    pipe = os.open(t / "trace_pipe", os.O_WRONLY)                            # waits until the recorder reads
    os.write(pipe, ("\n".join(trace(range(0, 300, 2))) + "\n").encode())
    assert (t / "events" / sp.EVENTS[0] / "enable").read_text() == "1"
    time.sleep(0.5)
    run.send_signal(getattr(signal, name))
    said = run.communicate(timeout=10)[1]
    os.close(pipe)
    assert [(t / "events" / e / "enable").read_text() for e in sp.EVENTS] == ["0"] * 3 and (t / "trace_clock").read_text() == "local", said
    if name == "SIGINT":
        assert run.returncode == 0 and json.loads(out.read_text())["rounds"][0] | {"drawn_by_kwin": "yes", "work_for_the_card": "game.exe 150, kwin_wayland 150"} == json.loads(out.read_text())["rounds"][0]
    else:
        assert run.returncode == 1 and not out.exists()


def test_a_kernel_without_the_events_is_named(tmp_path):
    t = kernel(tmp_path)
    (t / "events" / sp.EVENTS[2] / "enable").unlink()
    with pytest.raises(sp.Cannot, match="drm_sched_job_done"), sp.Listening(t):
        pass


def test_the_programs_behind_the_cards_clients_are_found(tmp_path):
    for pid, name, client in (1, "kwin_wayland", 77), (2, "game.exe", 80):
        (tmp_path / f"{pid}/fdinfo").mkdir(parents=True)
        (tmp_path / f"{pid}/comm").write_text(name + "\n")
        (tmp_path / f"{pid}/fdinfo/7").write_text(f"pos:\t0\ndrm-driver:\tamdgpu\ndrm-client-id:\t{client}\ndrm-pdev:\t0000:03:00.0\n")
        (tmp_path / f"{pid}/fdinfo/1").write_text("pos:\t0\n")
    assert sp.clients(tmp_path) == {77: "kwin_wayland", 80: "game.exe"}


def test_a_service_that_ends_between_two_looks_is_counted(monkeypatch):
    """What `systemctl show --all` says: the time of a unit's last start stays there after its end."""
    said = {"": "Id=tgos-disk-watch.service\nCPUUsageNSec=60000000\nInvocationID=b\n\nId=tgos-disk-watch.timer\nInvocationID=c\n\nId=tgos-in-use.service\nCPUUsageNSec=[not set]\nInvocationID=\n",
            "--user": "Id=tgos-game-watch.service\nCPUUsageNSec=5000000000\nInvocationID=d\n\nId=tgoswork.slice\nCPUUsageNSec=9\nInvocationID=e\n"}
    monkeypatch.setattr(sp.subprocess, "run", lambda command, **_: SimpleNamespace(returncode=0, stderr="", stdout=said["--user" if "--user" in command else ""]))
    after = sp.of_systemd("*tgos*")
    assert after == {"tgos-disk-watch.service": ("b", 60_000_000), "tgos-game-watch.service": ("d", 5_000_000_000)}
    assert sp.ours({"tgos-disk-watch.service": ("a", 900_000_000), "tgos-game-watch.service": ("d", 4_000_000_000)}, after, 10) == {"tgos-disk-watch.service (started again)": 6.0, "tgos-game-watch.service": 100.0}
    assert sp.ours({"tgos-disk-watch.service": ("", 0), "tgos-game-watch.service": ("d", 5_000_000_000)}, after, 10) == {"tgos-disk-watch.service": 6.0}
    said.update({"": "", "--user": ""})
    with pytest.raises(sp.Cannot, match="knows no service"):
        sp.of_systemd("*tgos*")


def test_what_a_unit_used_is_its_own_and_an_ended_one_is_with_the_one_above():
    before = {"/": 1000, "/system.slice": 500, "/system.slice/tgos-a.service": 100, "/user.slice": 300, "/user.slice/app-12-34.scope": 300}
    after = {"/": 21_000, "/system.slice": 10_500, "/system.slice/tgos-a.service": 5_100, "/user.slice": 6_300, "/user.slice/app-12-34.scope": 4_300, "/user.slice/app-13-35.scope": 1_000}
    assert sp.worked(before, after, 1.0) == {"tgos-a.service": 5.0, "system.slice": 5.0, "app-N-N.scope": 5.0, "/": 4.0, "user.slice": 1.0}


def test_the_groups_of_a_pc_are_read(tmp_path):
    (tmp_path / "system.slice/a.service").mkdir(parents=True)
    for folder, us in ("", 9), ("system.slice", 5), ("system.slice/a.service", 2):
        (tmp_path / folder / "cpu.stat").write_text(f"usage_usec {us}\nuser_usec 1\n")
    assert sp.used(tmp_path) == {"/": 9, "/system.slice": 5, "/system.slice/a.service": 2}


@pytest.mark.parametrize("state", ["closed=0 tearing=0 fullscreen=1 activated=1", "closed=0 tearing=0 fullscreen=0 activated=1", "closed=1 tearing=0 fullscreen=1 activated=1", "closed=0 tearing=0 fullscreen=1 activated=0"])
def test_the_window_is_measured_from_its_file(state, tmp_path, monkeypatch, capsys):
    """The stand-in for the window writes what tgosbench/wlframes.py writes."""
    now = iter(range(100, 10_000, 10))
    monkeypatch.setattr(sp, "time", SimpleNamespace(sleep=lambda s: None, monotonic=lambda: float(next(now))))
    monkeypatch.setattr(sp, "used", lambda: {"/": 0})
    monkeypatch.setattr(sp, "of_systemd", lambda names: {"tgos-a.service": ("a", 1_000_000 * next(now))})

    def window(command, **_):
        assert command[2] == "tgosbench.wlframes" and "--fullscreen" in command
        rows = [f"{99 + n * 0.05:.6f},7" for n in range(100 + 200 * len(command))]
        Path(command[3]).write_text("\n".join(["# start=1.0", *rows, f"# end=9.0 drawn=900 dropped=2 {state} width=1920 height=1080"]) + "\n")
        return SimpleNamespace(wait=lambda s: 0)
    monkeypatch.setattr(sp.subprocess, "Popen", window)
    out = tmp_path / "r.json"
    code = sp.main(["beside", "--seconds", "10", "--rounds", "2", "--out", str(out)])
    if state != "closed=0 tearing=0 fullscreen=1 activated=1":
        assert code == 1 and "did not fill the screen" in capsys.readouterr().err and not out.exists()
        return
    result = json.loads(out.read_text())
    assert code == 0 and [r["median_ms"] for r in result["rounds"]] == [50, 50] and result["rounds"][0]["dropped"] == 2 and result["rounds"][0]["asked"]["tgos-a.service"] > 0


def test_two_results_stand_side_by_side(tmp_path, capsys):
    def result(name, kind="watch", **more):
        (tmp_path / name).write_text(json.dumps({"format": sp.FORMAT, "kind": kind, "rounds": [{"p99_ms": 12.5, **more}]}))
        return str(tmp_path / name)
    a, b, c = result("a", drawn_by_kwin="yes", program="a long word that no column holds", units={"tgos-a.service": 3.0}), result("b", drawn_by_kwin="no", units={}), result("c", "beside")
    assert sp.main(["compare", a, b]) == 0
    said = capsys.readouterr().out
    rows = {x.split()[0]: x.split()[1:] for x in said.splitlines() if x.split()}
    assert "a long word that no column holds" in said and rows["drawn_by_kwin"] == ["yes", "no"] and rows["p99_ms"] == ["12.50", "12.50"] and rows["tgos-a.service"] == ["3.00", "0.00"]
    assert sp.main(["compare", a, c]) == 1 and "different kinds" in capsys.readouterr().err
    (tmp_path / "d").write_text("{}")
    assert sp.main(["compare", a, str(tmp_path / "d")]) == 1


def test_without_root_the_trace_is_not_touched(monkeypatch, capsys):
    monkeypatch.setattr(sp.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(sp, "Listening", lambda: pytest.fail("touched"))
    assert sp.main(["watch"]) == 1 and "root" in capsys.readouterr().err
