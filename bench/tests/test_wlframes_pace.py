"""Unit tests for --pace of bench/tgosbench/wlframes.py (KI-82, the gentle test), against the stand-in compositor of test_wlframes_tearing.py, which answers every picture
at once (2 ms). UNIT only: no real compositor and no screen is involved.
Run: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider bench/tests/test_wlframes_pace.py
"""
from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_wlframes_tearing as base  # noqa: E402
import vramfull  # noqa: E402
from tgosbench import wlframes  # noqa: E402


def paced(tmp_path, monkeypatch, seconds: float, pace: float | None, **options) -> tuple:
    """Run the window's program against the stand-in compositor: (the compositor, what record() returned, the file's lines, how often the window waited for the compositor)."""
    server = base.Compositor()
    server.start()
    monkeypatch.setenv("WAYLAND_DISPLAY", str(server.path))
    waits = []
    pump = wlframes.Window.pump
    monkeypatch.setattr(wlframes.Window, "pump", lambda self, timeout: (waits.append(timeout), pump(self, timeout))[1])
    r = wlframes.record(tmp_path / "out.csv", seconds, **options) if pace is None else wlframes.record(tmp_path / "out.csv", seconds, pace=pace, **options)
    server.join(5)
    assert server.errors == [] and not server.is_alive()
    return server, r, (tmp_path / "out.csv").read_text().splitlines(), waits


def test_with_a_pace_n_pictures_take_n_times_the_pace(tmp_path, monkeypatch):
    """Never more pictures than the pace allows, in any run. That there are not fewer needs a machine that wakes the program up in time: a busy one gets three tries
    (GitHub's drew 16 of 20 once), and up to two late pictures in each (GitHub's had one in each of three tries: 19 pictures, one gap of 0.127 s). The rest have to keep the pace."""
    for last in (False, False, True):
        with monkeypatch.context() as m:
            server, r, lines, waits = paced(tmp_path, m, 1.0, 0.05)
        assert r["drawn"] <= 21 and r["drawn"] == len(server.pictures)                            # 1 s / 0.05 s = 20; the first picture waits for the configure
        shown, head = vramfull.read_shown(tmp_path / "out.csv")
        gaps = [b - a for a, b in zip(shown, shown[1:])]
        late, rest = [g for g in gaps if g >= 0.09], [g for g in gaps if g < 0.09]
        lost = (sum(late) - len(late) * 0.05) / 0.05                                              # as many pictures did not fit into the second any more
        in_time = len(late) <= 2 and max(gaps) < 0.2 and r["drawn"] >= 17 - lost and len(shown) >= 16 - lost and min(gaps) > 0.04   # never two pictures closer than the pace
        in_time = in_time and sum(rest) == pytest.approx(len(rest) * 0.05, rel=0.08)              # N pictures take N * pace
        if in_time and len(waits) < 12 * r["drawn"]:                                              # it sleeps until the next picture is due and does not spin
            return
        assert not last, f"three times: {r['drawn']} pictures, {len(waits)} waits, gaps {[round(g, 3) for g in gaps]}"


def test_the_rows_and_the_last_line_are_as_without_a_pace(tmp_path, monkeypatch):
    server, r, lines, _ = paced(tmp_path, monkeypatch, 0.5, 0.05, fullscreen=True, tearing=True)
    rows = base.rows(lines)
    assert all(len(row) == 2 and float(row[0]) > 0 for row in rows) and [kind for _, kind in rows][:1] == ["7"] and {kind for _, kind in rows[1:]} == {"6"}
    assert lines[0].startswith("# start=") and lines[1].endswith(" fullscreen=1 activated=1 width=3840 height=2160")
    assert lines[-1].endswith(f" drawn={r['drawn']} dropped=0 closed=0 tearing={len(rows) - 1} fullscreen=1 activated=1 width=3840 height=2160")
    assert vramfull.no_tearing(tmp_path / "out.csv", 0) is None and all(p["hint"] == 1 for p in server.pictures)


@pytest.mark.parametrize("pace", [None, 0.0])
def test_without_a_pace_the_window_is_as_fast_as_the_compositor_asks(tmp_path, monkeypatch, pace):
    server, r, lines, waits = paced(tmp_path, monkeypatch, 0.4, pace)
    assert r["drawn"] > 50 and r["shown"] == len(base.rows(lines))                                 # the stand-in answers in 2 ms: far more than 0.4 / 0.05 = 8
    assert wlframes.record.__defaults__ == (False, False, 0.0)


def test_a_pace_shorter_than_the_compositor_s_answer_waits_for_the_frame_callback(tmp_path, monkeypatch):
    server, r, lines, waits = paced(tmp_path, monkeypatch, 0.4, 0.0005)
    assert r["drawn"] > 50                                                                         # the compositor sets the speed
    frames = [i for i, (interface, request, _) in enumerate(server.requests) if (interface, request) == ("wl_surface", "frame")]
    assert len(frames) == len(server.pictures)                                                     # one picture per frame callback, never one drawn ahead: the stand-in
    assert server.errors == []                                                                     # refuses a callback or a buffer that is used twice


def test_the_window_waits_for_the_frame_callback_and_for_the_time(tmp_path, monkeypatch):
    """A compositor that answers late: the pictures are as far apart as its answers, not as the pace."""
    server = base.Compositor()
    commit = server.wl_surface_commit
    server.wl_surface_commit = lambda obj: (time.sleep(0.08 if server.first_commit is not None else 0), commit(obj))[1]
    server.start()
    monkeypatch.setenv("WAYLAND_DISPLAY", str(server.path))
    waits = []
    pump = wlframes.Window.pump
    monkeypatch.setattr(wlframes.Window, "pump", lambda self, timeout: (waits.append(timeout), pump(self, timeout))[1])
    r = wlframes.record(tmp_path / "out.csv", 0.8, pace=0.02)
    server.join(5)
    assert server.errors == [] and 6 <= r["drawn"] <= 11                                            # 0.8 s / 0.08 s, not 0.8 / 0.02 = 40
    assert len(waits) < 200                                                                        # while the time is over and the answer is not here, it sleeps and does not spin


def test_the_option_is_read_and_a_negative_pace_is_refused(tmp_path, monkeypatch, capsys):
    called = []
    monkeypatch.setattr(wlframes, "record", lambda *a: called.append(a) or {})
    assert wlframes.main(["x.csv", "--seconds", "3", "--fullscreen", "--tearing", "--pace", "0.05"]) == 0 and wlframes.main(["x.csv"]) == 0
    assert called == [(Path("x.csv"), 3.0, True, True, 0.05), (Path("x.csv"), 10, False, False, 0.0)]
    for bad in ("-1", "nan"):
        with pytest.raises(SystemExit):
            wlframes.main(["x.csv", "--pace", bad])
    assert "--pace must be 0 or more seconds" in capsys.readouterr().err and len(called) == 2


def test_the_window_ends_when_the_program_that_started_it_is_gone(tmp_path, monkeypatch):
    """A fullscreen window on top of the desktop must not outlive a test that was killed."""
    server = base.Compositor()
    server.start()
    monkeypatch.setenv("WAYLAND_DISPLAY", str(server.path))
    parents = iter([4000] * 20)
    monkeypatch.setattr(wlframes.os, "getppid", lambda: next(parents, 1))
    began = time.monotonic()
    r = wlframes.record(tmp_path / "out.csv", 30, pace=0.01)
    server.join(5)
    assert time.monotonic() - began < 10 and not server.is_alive() and 0 < r["drawn"] < 20 and (tmp_path / "out.csv").read_text().splitlines()[-1].startswith("# ")
