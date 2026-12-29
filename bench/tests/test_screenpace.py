"""Unit tests for bench/screenpace.py. UNIT only: the trace is made up in the kernel's format (events/*/format of 7.3.9), and the window runs against the stand-in compositor of
test_wlframes_tearing.py. No graphics card and no real KWin is involved.
Run: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider bench/tests/test_screenpace.py
"""
from __future__ import annotations

import errno
import json
import os
import random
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


def work(t: float, took: float, fence: str, client: int, card: str = "0000:03:00.0", ring: str = "gfx_0.0.0", who: str = "kwin_wayland-4692", waits: float = 0) -> list[str]:
    """A piece of work that is handed in at T, comes to the card's queue so much later and is done TOOK after T."""
    job = f"dev={card}, fence={fence}, ring={ring}, job count:1, hw job count:2, client_id:{client}"
    return [line(t, "drm_sched_job_queue", job, who), line(t + waits, "drm_sched_job_run", job), line(t + took, "drm_sched_job_done", f"fence={fence} signaled", "<idle>-0")]


def in_order(lines: list[str]) -> list[str]:
    return sorted(lines, key=lambda x: float(sp.LINE.match(x)[1]))


def trace(seqs, drawn: bool = True, pieces: int = 1, took: float = 0.002, **more) -> list[str]:
    """Flips at these refreshes of a screen with 240 Hz. For each a game gives the card work. DRAWN: KWin draws each picture again, in so many pieces, and the card needs so long for each."""
    out = []
    for n in seqs:
        t = 1000 + n / HZ
        out += work(t - 0.004, 0.0004, f"900:{n}", 80, who="Game Thread 2-900") + [flip(t, n)]
        for i in range(pieces if drawn else 0):
            out += work(t - 0.0035 + i * 0.0002, took, f"500:{n * 10 + i}", 77, **more)
    return in_order(out)


def even(fps: float, seconds: float = 20) -> list[int]:
    """The refreshes at which a game with an even frame rate shows its pictures."""
    return sorted({int(n * HZ / fps) + 1 for n in range(int(fps * seconds))})


def seen(lines, hz: float = 0, fps: float = 0) -> dict:
    return sp.judged(sp.read(lines, {77}), hz, fps, {77: "kwin_wayland", 80: "game.exe"})


def test_pictures_that_kwin_draws_again_are_told_from_those_it_hands_on():
    again = seen(trace(range(0, 600, 2)))
    assert again["drawn_by_kwin"] == "yes" and again["kwin_draws_per_second"] == pytest.approx(120, abs=1) and again["kwin_median_ms"] == pytest.approx(2, abs=0.01)
    assert again["per_second"] == 120 and again["refresh_hz"] == 240 and again["refreshes_each"] == "2: 100.0%" and again["pictures"] == 300 and again["lost_events"] == 0
    on = seen(trace(range(0, 600, 2), drawn=False))
    assert on["drawn_by_kwin"] == "no" and on["kwin_draws_per_second"] == 0 and "kwin_median_ms" not in on
    assert seen(trace(range(0, 600)) + trace(range(600, 1200), drawn=False))["drawn_by_kwin"] == "partly"
    assert again["flips_for_s"] == 2.5 and again["work_for_the_card"] == "game.exe 300, kwin_wayland 300" and again["beware"] == ""


@pytest.mark.parametrize("fps", [40, 60, 90, 110, 130, 150, 165, 180, 200, 220, 235, 239, 240])
def test_a_game_with_an_even_frame_rate_has_no_stops_whatever_the_rate(fps):
    found = sp.evenness([(1000 + n / HZ + (n % 7) * 1e-5, n) for n in even(fps)])
    assert found["stops"] == found["uneven_in_1000"] == found["pace_changes_in_1000"] == 0 and found["refresh_hz"] == 240 and found["per_second"] == pytest.approx(fps, rel=0.01)
    assert found["pace_change_p99_percent"] < 3 and found["beware"] == found["stops_at_s"] == ""


def with_steps(steps) -> list[tuple[float, int]]:
    now, shown = 0, [(1000.0, 0)]
    for n in steps:
        now += n
        shown.append((1000 + now / HZ, now))
    return shown


def test_a_frame_rate_that_falls_for_a_moment_is_told_from_an_even_one_with_the_same_steps():
    """The same pictures of one and of two refreshes, 216 a second: even, together in one place of each second, and anywhere."""
    even_one, together = ([1] * 8 + [2]) * 24 * 60, ([1] * 192 + [2] * 24) * 60
    anywhere = random.Random(1).sample(together, len(together))
    found = [sp.evenness(with_steps(x), 240) for x in (even_one, together, anywhere)]
    for x in "per_second", "refreshes_each", "stops", "uneven_in_1000", "p99_ms", "worst_ms":
        assert found[0][x] == found[1][x] == found[2][x], x
    assert [x["pace_changes_in_1000"] for x in found[:2]] == [0, pytest.approx(441, abs=20)] and found[2]["pace_changes_in_1000"] > 50
    assert found[0]["pace_change_p99_percent"] <= 2.1 and found[1]["pace_change_p99_percent"] > 40 and found[2]["pace_change_p99_percent"] > 12
    fell = sp.evenness(with_steps(([2] * 90 + [3] * 20) * 60), 240)          # 120 pictures a second, and 80 for a quarter of each second
    assert fell["stops"] == fell["uneven_in_1000"] == 0 and fell["pace_changes_in_1000"] > 100 and fell["pace_change_p99_percent"] > 25


def test_with_a_variable_rate_a_change_counts_by_its_time():
    def shown(lengths):
        now, out = 0.0, [(0.0, 0)]
        for n, ms in enumerate(lengths, 1):
            now += ms / 1000
            out.append((now, n))
        return sp.evenness(out, 240)
    for ms, uneven in (0.9, 0), (2, 0), (6, 400):
        assert shown([10 - ms / 2, 10 + ms / 2] * 1000)["uneven_in_1000"] == pytest.approx(uneven, abs=1)
    assert shown([10] * 2000)["pace_changes_in_1000"] == 0 and shown(([10] * 80 + [15] * 14) * 20)["pace_changes_in_1000"] > 100


@pytest.mark.parametrize("real, fps", [(144, 100), (120, 90), (60, 45)])
def test_a_wrong_rate_is_named_and_the_right_one_shows_the_game_even(real, fps):
    seqs = sorted({int(n * real / fps) + 1 for n in range(fps * 20)})
    flips = [(n / real, n) for n in seqs]
    found, right = sp.evenness(flips, 240), sp.evenness(flips, real)
    assert f"a screen with {real} Hz, not 240" in found["beware"] and f"again with --hz {real}" in found["beware"] and found["refresh_hz"] == sp.NOT_WHOLE
    assert right["stops"] == right["uneven_in_1000"] == right["pace_changes_in_1000"] == 0 and right["refresh_hz"] == real and right["beware"] == ""


def played(fps: float, seconds: float = 60, noise: float = 0.05, hitch: float = 0, every: float = 1) -> list[float]:
    """The moments at which a game without a limit has its pictures ready. HITCH: one picture in so many seconds takes so much longer."""
    dice, now, due, out = random.Random(1), 0.0, every, [0.0]
    while now < seconds:
        now += dice.gauss(1, noise) / fps
        if now > due:
            now, due = now + hitch, due + every
        out.append(now)
    return out


def at_refreshes(moments: list[float], hz: float = 240) -> list[tuple[float, int]]:
    """The same pictures on a screen that shows each of them from its next refresh on."""
    return [(n / hz, n) for n in sorted({int(t * hz) + 1 for t in moments})]


@pytest.mark.parametrize("fps, noise", [(60, 0.05), (90, 0.1), (120, 0.1), (160, 0.1), (200, 0.1)])
def test_the_same_game_is_as_uneven_when_it_tears_as_at_whole_refreshes(fps, noise):
    moments = played(fps, 300, noise)
    whole, torn = sp.evenness(at_refreshes(moments), 240), sp.evenness([(t, int(t * 240)) for t in moments], 240)
    assert whole["refresh_hz"] == 240 and torn["refresh_hz"] == sp.NOT_WHOLE
    assert torn["uneven_in_1000"] == pytest.approx(whole["uneven_in_1000"], abs=max(5, 0.2 * whole["uneven_in_1000"]))


def test_the_same_stutter_counts_the_same_a_little_above_and_below_160_pictures_a_second():
    """There the median jumps from one refresh to two."""
    stutters = [sp.evenness(at_refreshes(played(fps, noise=0.03, hitch=0.025)), 240)["pace_changes_in_1000"] for fps in (150, 156, 160, 164, 170)]
    normal = [sp.evenness(at_refreshes(played(fps)), 240)["pace_changes_in_1000"] for fps in (150, 156, 160, 164, 170)]
    assert max(stutters) < 1.1 * min(stutters) and max(normal) < 10 < min(stutters) / 5


def test_a_picture_that_comes_late_with_adaptive_sync_stays_a_stop():
    """The screen shows the old picture once more then, so the late one counts two refreshes: like pictures on a slower screen."""
    dice, now, n, shown = random.Random(1), 0.0, 0, [(0.0, 0)]
    for i in range(1, 6000):
        late = i % 120 == 0
        now, n = now + dice.gauss(1, 0.01) * (1 + late) / 60, n + 1 + late
        shown.append((now, n))
    found = sp.evenness(shown, 240)
    assert found["stops"] == 49 and "either adaptive sync is on, or --hz is wrong" in found["beware"]


def with_only(steps, many: int) -> list[int]:
    return [n for _, n in with_steps(steps * (many // len(steps)))]


def test_a_game_that_tears_is_measured_in_the_screens_refreshes_and_one_odd_number_changes_nothing():
    now, shown = 0.0, []
    for n in range(3000):                                                    # 125 pictures a second, a long one now and then and a short one after it; the numbers are those of the refresh in which each came
        now += 0.017 if n % 50 == 30 else 0.002 if n % 50 == 31 else 0.008
        shown.append((now, int(now * 240)))
    found = sp.evenness(shown, 240)
    assert found["stops"] == 60 and found["refresh_hz"] == sp.NOT_WHOLE and "refreshes_each" not in found
    seqs = even(120)
    for at in range(100, 2100, 100):
        seqs = [n + 2 * (n > at) for n in seqs]
    flips = [(n / 240, n) for n in seqs]
    flips[500] = flips[500][0], flips[499][1]                                # the same number twice, and later the counter begins again
    flips = flips[:1500] + [(t, n - flips[1500][1]) for t, n in flips[1500:]]
    assert sp.evenness(flips, 240)["stops"] == 20 and sp.evenness(flips, 240)["refresh_hz"] == pytest.approx(240, abs=1)


def test_the_times_of_a_result_are_what_they_say():
    found = sp.evenness([(t / 1000, None) for t in sp.accumulate([10] * 940 + [20] * 45 + [30] * 13 + [40, 50], initial=0)], 240)
    assert [found[x] for x in ("median_ms", "p95_ms", "p99_ms", "p999_ms", "worst_ms")] == [10, 20, 30, 50, 50]


@pytest.mark.parametrize("fps, missed, is_one", [(240, 1, False), (240, 2, True), (120, 1, False), (120, 2, True), (60, 2, False), (60, 4, True)])
def test_a_picture_that_stays_much_longer_than_the_others_is_a_stop(fps, missed, is_one):
    seqs = even(fps)
    for at in 1000, 2000, 3000:
        seqs = [n + missed * (n > at) for n in seqs]
    for shiver in 0, 2e-4:                                                   # the kernel notes the moment a little late now and then
        found = sp.evenness([(1000 + n / HZ + shiver * (n % 3), n) for n in seqs])
        assert found["stops"] == 3 * is_one and found["stops_at_s"].count("ms") == 3 * is_one and found["worst_ms"] == pytest.approx((HZ / fps + missed) * 1000 / HZ, abs=0.5)


def test_pictures_that_stay_long_and_short_in_turn_are_uneven_and_a_new_frame_rate_is_not():
    now, seqs = 0, [0]
    for n in range(600):
        now += (1, 4)[n % 2]
        seqs.append(now)
    assert sp.evenness([(n / HZ, n) for n in seqs])["uneven_in_1000"] > 990 and sp.evenness(with_steps([1, 3] * 300))["uneven_in_1000"] > 990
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
        assert found["stops_at_s"] == "4.7 (29 ms), 14.1 (29 ms)"
    assert sp.evenness(shown, 240)["refresh_hz"] == sp.NOT_WHOLE and "refreshes_each" not in sp.evenness(shown, 240)


def test_kwins_work_for_one_picture_counts_once_and_as_long_as_all_of_it():
    twice = seen(trace(range(0, 600, 2), pieces=2))
    assert twice["drawn_by_kwin"] == "yes" and twice["kwin_median_ms"] == pytest.approx(2.2, abs=0.01)
    assert twice["kwin_drew_median_ms"] == pytest.approx(2.2, abs=0.01) and twice["kwin_waited_median_ms"] == pytest.approx(0, abs=0.01)


@pytest.mark.parametrize("more, says", [
    ([flip(1000 + n / HZ, n, crtc=1) for n in range(300)], "2 screens"),
    ([x for n in range(0, 600, 2) for x in work(1000 + n / HZ, 0.001, f"600:{n}", 77, card="0000:04:00.0")], "2 cards"),
    ([x for n in range(0, 600, 2) for x in work(1000.002 + n / HZ, 0.001, f"600:{n}", 77)], "more often than the screen changes"),
    (["CPU:3 [LOST 41 EVENTS]", "CPU:4 [LOST 1 EVENTS]", "", "something else"], "events were lost")])
def test_when_other_work_of_kwins_is_in_the_way_it_says_so(more, says):
    found = seen(in_order(trace(range(0, 600, 2)) + more) if "lost" not in says else trace(range(0, 600, 2)) + more)
    assert found["drawn_by_kwin"].startswith("cannot tell") and says in found["drawn_by_kwin"] and found["lost_events"] == (42 if "lost" in says else 0)


def test_a_pointer_that_moves_over_a_drawn_game_does_not_make_it_a_handed_on_one():
    pointer = [flip(1000 + n / HZ, n) for n in range(0, 2400) if n % 12]     # the game 20 times a second, the pointer 240 times
    assert seen(in_order(trace(range(0, 2400, 12)) + pointer))["drawn_by_kwin"] == "partly"
    for drawn in True, False:                                                # told the game's frame rate, it doesn't take the pointer's flips for the game's
        found = seen(in_order(trace(range(0, 2400, 12), drawn) + pointer), fps=20)
        assert found["drawn_by_kwin"] == "cannot tell: not every flip was a picture of the game" and "changed 240 times a second, and --fps says that the game drew 20" in found["beware"] and "--fps is too low" in found["beware"]
        assert seen(trace(range(0, 2400, 12), drawn), fps=20)["drawn_by_kwin"] == ("yes" if drawn else "no")


@pytest.mark.parametrize("every, says", [(1, "yes"), (10 / 9.2, "yes"), (10 / 8.8, "partly"), (18, "partly"), (22, "no")])
def test_how_many_of_the_flips_kwin_drew_decides(every, says):
    drawn = {int(n * every) for n in range(3000)}
    lines = [x for n in range(1200) for x in trace([2 * n], drawn=n in drawn)]
    assert seen(lines)["drawn_by_kwin"] == says


def test_late_drawings_that_never_reach_the_screen_are_no_recording():
    more = [x for n in range(0, 600, 8) for x in work(1000.0018 + n / HZ, 0.001, f"600:{n}", 77)]
    assert seen(in_order(trace(range(0, 600, 2)) + more))["drawn_by_kwin"] == "yes"


def test_the_time_behind_the_game_is_told_from_kwins_own():
    """The game gives the card two pieces for each picture. KWin hands in its work while the first is drawn; the second is in the queue already, so KWin's begins after both."""
    lines = []
    for n in range(300):
        t = 1000 + n / 120
        lines += work(t, 0.003, f"900:{2 * n}", 80) + work(t + 0.0001, 0.0059, f"900:{2 * n + 1}", 80) + work(t + 0.001, 0.0055, f"500:{n}", 77, waits=0.002) + [flip(t + 0.0075, 2 * n)]
    found = seen(in_order(lines), 240, 120)
    assert found["drawn_by_kwin"] == "yes" and [found[f"kwin_{x}median_ms"] for x in ("", "waited_", "drew_")] == [5.5, 5.0, 0.5] and found["kwin_waited_p99_ms"] == 5
    assert found["most_drawn_by"] == "game.exe" and found["its_pieces_per_flip"] == 2 and found["its_piece_median_ms"] == 3 and found["card_draws_percent"] == pytest.approx(78, abs=0.5)


def test_a_piece_that_waits_for_something_else_is_not_the_cards_work():
    found = seen([x for n in range(300) for x in in_order(work(1000 + n / 120, 0.005, f"900:{n}", 80, waits=0.004) + [flip(1000.006 + n / 120, 2 * n)])])
    assert found["its_piece_median_ms"] == 1 and "kwin_median_ms" not in found


def test_a_recording_that_begins_in_the_middle_of_the_cards_work_says_nothing_wrong_about_kwins():
    """A game that fills the card: one piece of 9 ms for each picture, and KWin's 0.6 ms in two pieces behind it."""
    lines = []
    for n in range(400):
        t = 1000 + n * 0.0096
        lines += work(t - 0.005, 0.014, f"900:{n}", 80, waits=0.003) + work(t + 0.0041, 0.0052, f"500:{n}", 77, waits=0.001) + work(t + 0.0042, 0.0054, f"501:{n}", 77, waits=0.001) + [flip(t + 0.0097, n)]
    lines = in_order(lines)
    for begins in range(60):
        found = seen(lines[begins:])
        assert found["kwin_drew_worst_ms"] == pytest.approx(0.6, abs=0.02) and found["kwin_waited_median_ms"] == pytest.approx(4.9, abs=0.05), begins


def test_two_pieces_of_kwins_for_one_picture_count_once_also_with_a_pause_between_them():
    lines = []
    for n in range(0, 1200, 2):
        t = 1000 + n / HZ
        lines += work(t - 0.004, 0.0004, f"500:{n}", 77) + work(t - 0.0027, 0.0004, f"501:{n}", 77) + [flip(t, n)]
    found = seen(in_order(lines))
    assert found["drawn_by_kwin"] == "yes" and found["kwin_draws_per_second"] == pytest.approx(120, abs=1) and found["kwin_median_ms"] == pytest.approx(1.7, abs=0.02)


def test_pictures_that_kwin_drew_and_nobody_saw_are_counted():
    lines = [x for x in trace(range(0, 2400, 2)) if ": drm_vblank" not in x or int(x.rsplit("=", 1)[1]) % 20]
    found = seen(lines, fps=120)
    assert found["drawn_by_kwin"] == "yes" and found["drawn_but_not_shown_percent"] == pytest.approx(10, abs=0.3) and "showed 108 pictures a second, and --fps says that the game drew 120" in found["beware"]
    assert seen(trace(range(0, 2400, 2)), fps=120)["drawn_but_not_shown_percent"] == 0 and seen(trace(range(0, 2400, 2)), fps=120)["beware"] == ""


def test_the_kernels_own_work_is_not_a_program_that_has_ended():
    lines = trace(range(0, 600, 2))
    for n in range(500):
        lines += work(1000 + n / 200, 0.0001, f"30:{n}", (1 << 64) - 1, ring="sdma0") + work(1000.001 + n / 200, 0.0005, f"31:{n}", (1 << 64) - 1)
    lines += work(1001, 0.0001, "32:1", 4321)
    found = seen(in_order(lines))
    assert found["work_for_the_card"] == "the kernel 1000, game.exe 300, kwin_wayland 300, a program that has ended 1" and found["most_drawn_by"] == "game.exe"


def test_a_clock_that_changes_beside_a_handed_on_game_changes_nothing():
    assert seen(trace(range(0, 2400, 2), drawn=False) + work(1003, 0.002, "500:1", 77) + work(1007, 0.002, "500:2", 77) + [flip(1002, 7, crtc=1)])["drawn_by_kwin"] == "no"


def test_only_work_that_draws_counts_and_each_program_is_counted():
    lines = trace(range(0, 400, 2), drawn=False) + work(1001, 0.1, "501:1", 77, ring="sdma0")
    found = sp.read(lines, {77})
    assert found["work"] == [] and found["given"] == {80: 200, 77: 1} and list(found["took"]) == [80]


def test_too_little_is_no_result():
    for lines in [], trace(range(50)):
        with pytest.raises(sp.Cannot, match="reached (a|the) screen"):
            seen(lines)


def kernel(folder: Path, tracer: str = "nop", events: str = "", on: str = "1") -> Path:
    for e in sp.EVENTS:
        (folder / "events" / e).mkdir(parents=True)
        (folder / "events" / e / "enable").write_text("0\n")
    for e in sp.MORE[:2]:                                                    # a kernel that has some of the others
        (folder / "events" / e).mkdir(parents=True, exist_ok=True)
        (folder / "events" / e / "enable").write_text("0\n")
    (folder / "current_tracer").write_text(tracer + "\n")
    (folder / "set_event").write_text(events)
    (folder / "tracing_on").write_text(on + "\n")
    (folder / "trace_pipe").write_text("")
    (folder / "trace_clock").write_text("[local] global counter uptime perf mono mono_raw boot tai x86-tsc\n")
    return folder


def test_the_trace_is_as_before_also_after_an_error(tmp_path):
    t = kernel(tmp_path)
    before = signal.getsignal(signal.SIGTERM)
    with pytest.raises(KeyError), sp.Listening(t):
        assert states(t) == ["1"] * 4 + ["mono"]
        raise KeyError
    assert states(t) == ["0"] * 4 + ["local"] and signal.getsignal(signal.SIGTERM) == before


def test_what_only_later_questions_need_is_recorded_where_the_kernel_has_it(tmp_path):
    t = kernel(tmp_path)
    there = [t / "events" / e / "enable" for e in sp.MORE[:2]]
    with sp.Listening(t):
        assert [x.read_text() for x in there] == ["1", "1"] and not (t / "events" / sp.MORE[2]).exists()
    assert [x.read_text() for x in there] == ["0", "0"]


def test_a_signal_while_the_events_are_switched_off_changes_nothing(tmp_path, monkeypatch):
    t, write = kernel(tmp_path), Path.write_text

    def interrupted(self, text, *more):
        if text == "0":
            os.kill(os.getpid(), signal.SIGHUP)
        return write(self, text, *more)
    before = {s: signal.signal(s, sp.ends_now) for s in sp.ENDS}
    try:
        with sp.Listening(t):
            monkeypatch.setattr(Path, "write_text", interrupted)
        assert states(t) == ["0"] * 4 + ["local"] and signal.getsignal(signal.SIGHUP) == sp.ends_now
        with pytest.raises(SystemExit):
            sp.ends_now()
        assert all(signal.getsignal(s) == signal.SIG_IGN for s in sp.ENDS)   # the second one of a closed terminal
    finally:
        for s, then in before.items():
            signal.signal(s, then)


def test_everything_that_the_kernel_has_is_taken_at_each_look(tmp_path, monkeypatch):
    """The kernel gives a few KiB for each question, however much is asked for."""
    t, read, out = kernel(tmp_path / "trace"), os.read, tmp_path / "out"
    (t / "trace_pipe").write_text("x" * 500_000)
    monkeypatch.setattr(sp.os, "read", lambda file, many: read(file, min(many, 8192)))
    with sp.Listening(t) as listening, out.open("wb") as file:
        listening.write_down(0.05, file)
    assert [len(x) for x in out.read_text().split("\n") if not x.startswith("# ")] == [500_000]


def test_what_is_counted_each_second_stands_between_two_lines(tmp_path, monkeypatch):
    """Also when the kernel gives a line in two parts."""
    t, out, parts, clock = kernel(tmp_path / "trace"), tmp_path / "out", iter([b"one li", None, b"ne\ntwo\nth", None, b"ree\nfour\n", None, b"five"]), iter(range(100))

    def given(*_):
        if (part := next(parts, None)) is None:
            raise BlockingIOError
        return part
    monkeypatch.setattr(sp.os, "read", given)
    monkeypatch.setattr(sp, "time", SimpleNamespace(monotonic=lambda: next(clock) * 0.6, sleep=lambda _: None))
    monkeypatch.setattr(sp, "counted", lambda: {"switches": 5})
    with sp.Listening(t) as listening, out.open("wb") as file:
        listening.write_down(6, file)
    lines = out.read_text().splitlines()
    counts = [json.loads(x[2:]) for x in lines if x.startswith("# ")]
    assert [x for x in lines if not x.startswith("# ")] == ["one line", "two", "three", "four", "five"] and len(counts) == 6 and counts[1] == {"t": 1.2, "switches": 5}


def states(t: Path) -> list[str]:
    return [(t / "events" / e / "enable").read_text().strip() for e in sp.EVENTS] + [(t / "trace_clock").read_text()]


@pytest.mark.parametrize("fails", [("1", 2), ("0", 1)])
def test_a_write_that_fails_does_not_leave_the_others_undone(fails, tmp_path, monkeypatch):
    """The third event can't be switched on; or the second can't be switched off."""
    t, write = kernel(tmp_path), Path.write_text

    def refused(self, text, *more):
        if (text, str(self.parent)) == (fails[0], str(t / "events" / sp.EVENTS[fails[1]])):
            raise OSError(errno.EIO, "Input/output error")
        return write(self, text, *more)
    monkeypatch.setattr(Path, "write_text", refused)
    with pytest.raises((sp.Cannot, OSError)) as why, sp.Listening(t):
        assert fails[0] == "0"
    assert states(t) == ["0"] * 4 + ["local"] if fails[0] == "1" else states(t) == ["0", "1", "0", "0", "local"] and "not as it was before" in str(why.value)


def test_whoever_only_reads_the_trace_is_left_alone_too(tmp_path, monkeypatch):
    """The kernel lets one program read trace_pipe. That is asked before anything is written."""
    t = kernel(tmp_path)

    def busy(path, flags):
        raise OSError(errno.EBUSY, "Device or resource busy")
    monkeypatch.setattr(sp.os, "open", busy)
    with pytest.raises(sp.Cannot, match="something else reads the kernel's trace"), sp.Listening(t):
        pass
    assert (t / "trace_clock").read_text().startswith("[local]") and states(t)[:4] == ["0"] * 4


@pytest.mark.parametrize("file", ["tracing_on", f"events/{sp.EVENTS[1]}/enable"])
def test_a_trace_that_somebody_switches_off_meanwhile_is_no_result(file, tmp_path):
    t = kernel(tmp_path)
    with pytest.raises(sp.Cannot, match="off meanwhile"), sp.Listening(t) as listening:
        (t / file).write_text("0\n")
        listening.write_down(0.1, open(os.devnull, "wb"))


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
import sys, time
sys.path.insert(0, {bench!r})
import screenpace as sp
sp.os.geteuid, sp.clients = lambda: 0, lambda: {{77: "kwin_wayland", 80: "game.exe"}}
sp.Listening.__init__.__defaults__ = (sp.Path({folder!r}),)
write, read = sp.Path.write_text, sp.Path.read_text
sp.Path.read_text = lambda self, **a: (lambda text: "[" + text + "]" if self.name == "trace_clock" and "[" not in text else text)(read(self, **a))    # the kernel shows the chosen clock in brackets
sp.Path.write_text = lambda self, text: (time.sleep(0.05), write(self, text))[1]
sys.exit(sp.main(sys.argv[1:]))
"""


class Recorder:
    """The real program with a trace that is a pipe, and what the kernel says goes into it."""

    def __init__(self, tmp_path: Path, *more: str, before=()):
        self.t, self.out = kernel(tmp_path / "trace"), tmp_path / "r.json"
        (self.t / "trace_pipe").unlink()
        os.mkfifo(self.t / "trace_pipe")
        self.pipe = os.open(self.t / "trace_pipe", os.O_RDWR)                # so that this never waits for a reader
        self.run = subprocess.Popen([*before, sys.executable, "-B", "-c", RUN.format(bench=str(BENCH), folder=str(self.t)), "watch", "--hz", "240", "--out", str(self.out), *more],
                                    stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

    def listens(self):
        """Only after the short trial, which ends with this line."""
        self.first, self.told = self.run.stderr.readline(), time.monotonic()
        for _ in range(200):
            if states(self.t) == ["1"] * 4 + ["mono"] or self.run.poll() is not None:
                break
            time.sleep(0.05)
        assert states(self.t) == ["1"] * 4 + ["mono"], self.ended()

    def says(self, text: str):
        while text:                                                          # a pipe holds 64 KiB
            text = text[os.write(self.pipe, text[:4096].encode()):]

    def ended(self) -> tuple[int, str]:
        said = self.run.communicate(timeout=20)
        os.close(self.pipe)
        return self.run.returncode, self.first + "".join(said)


@pytest.mark.parametrize("names", ["SIGTERM", "SIGHUP", "SIGQUIT", "SIGHUP SIGHUP", "SIGHUP SIGTERM", "SIGINT", "SIGINT SIGINT"])
def test_a_closed_terminal_leaves_the_trace_as_before_and_ctrl_c_keeps_what_was_recorded(names, tmp_path):
    """A terminal that is closed often sends its signal twice, and the second one comes while the first is dealt with."""
    r = Recorder(tmp_path, "--after", "0", "--seconds", "20")
    r.listens()
    r.says("\n".join(trace(range(0, 300, 2))) + "\n")
    time.sleep(0.5)
    for name in names.split():
        r.run.send_signal(getattr(signal, name))
        time.sleep(0.03)
    code, said = r.ended()
    assert states(r.t) == ["0"] * 4 + ["local"], said
    if names.startswith("SIGINT"):
        found = json.loads(r.out.read_text())["rounds"][0]
        assert code == 0 and found["drawn_by_kwin"] == "yes" and found["work_for_the_card"] == "game.exe 150, kwin_wayland 150" and found["listened_s"] < 5 and found["flips_for_s"] == 1.2
    else:
        assert code == 1 and [x.name for x in tmp_path.iterdir()] == ["trace"], said


def test_nohup_goes_on_when_the_terminal_is_closed(tmp_path):
    r = Recorder(tmp_path, "--after", "0", "--seconds", "2", before=["nohup"])
    r.listens()
    r.says("\n".join(trace(range(0, 300, 2))) + "\n")
    r.run.send_signal(signal.SIGHUP)
    assert r.ended()[0] == 0 and r.out.exists()


@pytest.mark.parametrize("lost", [False, True])
def test_a_whole_recording(lost, tmp_path):
    """It begins later, ends by itself, keeps every line also when it comes in two parts, takes only KWin for KWin, and can be worked out again."""
    r = Recorder(tmp_path, "--after", "1", "--seconds", "2", "--fps", "200", "--note", "a game")
    r.listens()
    assert time.monotonic() - r.told > 0.9
    text = "\n".join(trace(even(200, 3), drawn=False) + ["CPU:3 [LOST 41 EVENTS]"] * lost) + "\n"
    r.says(text[:5000])
    time.sleep(0.2)
    r.says(text[5000:])
    code, said = r.ended()
    result = json.loads(r.out.read_text())
    found = result["rounds"][0]
    assert code == lost and found["lost_events"] == 41 * lost and found["pictures"] == len(even(200, 3)) and found["stops"] == found["uneven_in_1000"] == found["pace_changes_in_1000"] == 0
    assert found["drawn_by_kwin"] == ("cannot tell: events were lost" if lost else "no") and found["most_drawn_by"] == "game.exe" and found["listened_s"] == pytest.approx(2, abs=0.2) and result["note"] == "a game"
    assert found["beware"] == "" and "memory_stalls" in found and "waited_for_memory_ms" in found and "programs" in found
    kept = tmp_path / "r.trace.gz"
    assert sorted(x.name for x in tmp_path.iterdir()) == ["r.json", "r.trace.gz", "trace"] and sp.again(str(kept)) == result
    assert kept.stat().st_mode & 0o777 == 0o644 and "240 Hz, not 60" in sp.again(str(kept), hz=60)["rounds"][0]["beware"]
    assert "not every flip" in sp.again(str(kept), fps=100)["rounds"][0]["drawn_by_kwin"] or lost
    assert (result["hz"], result["fps"]) == (240, 200) and sp.again(str(kept), hz=60)["hz"] == 60
    told, rest = sp.gzip.decompress(kept.read_bytes()).split(b"\n", 1)
    kept.write_bytes(sp.gzip.compress(json.dumps(json.loads(told[2:]) | {"hz": 60, "fps": 100}).encode().join([b"# ", b"\n"]) + rest))
    other = sp.again(str(kept))["rounds"][0]
    assert "240 Hz, not 60" in other["beware"] and ("not every flip" in other["drawn_by_kwin"] or lost)
    assert "not every flip" not in sp.again(str(kept), fps=0)["rounds"][0]["drawn_by_kwin"]
    (tmp_path / "half.gz").write_bytes(kept.read_bytes()[:-200])
    (tmp_path / "other.gz").write_bytes(sp.gzip.compress(b"something else\n"))
    for name, why in ("half.gz", "no whole recording"), ("other.gz", "no recording of this program"):
        with pytest.raises(sp.Cannot, match=why):
            sp.again(str(tmp_path / name))


def test_a_place_that_cannot_be_written_to_is_named_before_the_game(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sp.os, "geteuid", lambda: 0)
    monkeypatch.setattr(sp, "clients", lambda: {77: "kwin_wayland"})
    monkeypatch.setattr(sp, "Listening", lambda: pytest.fail("recorded"))
    assert sp.main(["watch", "--hz", "240", "--out", str(tmp_path / "missing/r.json")]) == 1 and "No such file" in capsys.readouterr().err
    monkeypatch.setattr(sp, "clients", lambda: {80: "game.exe"})
    assert sp.main(["watch", "--hz", "240"]) == 1 and "no KWin" in capsys.readouterr().err


def test_a_trace_that_cannot_be_used_is_named_before_the_game(tmp_path):
    r = Recorder(tmp_path, "--after", "20", "--seconds", "2")
    (r.t / "set_event").write_text("sched:sched_switch\n")
    r.first, begun = "", time.monotonic()
    code, said = r.ended()
    assert code == 1 and "something else uses" in said and "go to the game" not in said and time.monotonic() - begun < 10 and not list(tmp_path.glob("*.part"))


def test_an_older_recording_is_not_replaced(tmp_path, monkeypatch):
    monkeypatch.setattr(sp.os, "geteuid", lambda: 0)
    monkeypatch.setattr(sp, "clients", lambda: {77: "kwin_wayland"})
    for name in "r.json", "r.trace.gz":
        (tmp_path / name).write_text("older")
        with pytest.raises(sp.Cannot, match=f"{name}: there already"):
            sp.watch(SimpleNamespace(out=str(tmp_path / "r.json"), after=0, seconds=1, hz=240, fps=0, note=""))
        assert [x.name for x in tmp_path.iterdir()] == [name] and (tmp_path / name).read_text() == "older"
        (tmp_path / name).unlink()


def test_a_result_that_cannot_be_kept_is_printed_and_an_older_one_stays(tmp_path, monkeypatch, capsys):
    out = tmp_path / "r.json"
    out.write_text("older")
    monkeypatch.setattr(sp, "beside", lambda a: {"format": sp.FORMAT, "kind": "beside", "rounds": [{"p99_ms": 12.5}]})
    monkeypatch.setattr(sp.os, "replace", lambda *_: (_ for _ in ()).throw(OSError(errno.ENOSPC, "No space left on device")))
    assert sp.main(["beside", "--out", str(out)]) == 1
    said = capsys.readouterr()
    assert "12.50" in said.out and "No space left" in said.err and out.read_text() == "older" and len(list(tmp_path.iterdir())) == 1


def test_a_kernel_without_the_events_is_named(tmp_path):
    t = kernel(tmp_path)
    (t / "events" / sp.EVENTS[2] / "enable").unlink()
    with pytest.raises(sp.Cannot, match="drm_sched_job_run"), sp.Listening(t):
        pass


def test_the_programs_behind_the_cards_clients_are_found(tmp_path):
    for pid, name, client in (1, "kwin_wayland", 77), (2, "game.exe", 80):
        (tmp_path / f"{pid}/fdinfo").mkdir(parents=True)
        (tmp_path / f"{pid}/comm").write_text(name + "\n")
        (tmp_path / f"{pid}/fdinfo/7").write_text(f"pos:\t0\ndrm-driver:\tamdgpu\ndrm-client-id:\t{client}\ndrm-pdev:\t0000:03:00.0\n")
        (tmp_path / f"{pid}/fdinfo/1").write_text("pos:\t0\n")
    assert sp.clients(tmp_path) == {77: "kwin_wayland", 80: "game.exe"}
    (tmp_path / "2/comm").write_bytes("NieR_\u30aa\u30fc\u30c8\u30de".encode()[:15] + b"\n")       # cut in the middle of a letter
    (tmp_path / "3/fdinfo").mkdir(parents=True)                               # it has ended: no comm
    assert sp.clients(tmp_path)[80].startswith("NieR_\u30aa") and len(sp.clients(tmp_path)) == 2


def test_what_kwin_keeps_while_somebody_is_signed_in(tmp_path):
    proc, cards, tick = tmp_path / "proc", tmp_path / "drm", os.sysconf("SC_CLK_TCK")
    for pid, name, hours, clients in (5, "kwin_wayland", 1, {70: 2048}), (6, "kwin_wayland", 3, {77: 800 * 1024, 78: 12}), (7, "game.exe", 9, {80: 9 << 20}):
        (proc / f"{pid}/fdinfo").mkdir(parents=True)
        (proc / f"{pid}/comm").write_text(name + "\n")
        (proc / f"{pid}/stat").write_text(f"{pid} (a name) with) S {'1 ' * 18}{(10 - hours) * 3600 * tick} 5 5\n")
        for n, (client, memory) in enumerate([*clients.items()] * 2):        # each client twice
            (proc / f"{pid}/fdinfo/{n}").write_text(f"pos:\t0\ndrm-client-id:\t{client}\ndrm-memory-vram:\t{memory} KiB\n")
        (proc / f"{pid}/fdinfo/9").write_text("pos:\t0\n")
    (proc / "5/comm").write_text("kwin_wayland_wr\n")                       # it starts KWin, and holds nothing
    (proc / "5/fdinfo/0").write_text("pos:\t0\n"), (proc / "5/fdinfo/1").write_text("pos:\t0\n")
    (proc / "uptime").write_text("36000.00 1.00\n")
    assert "kwin_open_files" in sp.kept_by_kwin(proc, tmp_path)
    for n, used in (1, 5 << 20), (2, 9000 << 20):
        (cards / f"card{n}/device").mkdir(parents=True)
        (cards / f"card{n}/device/mem_info_vram_used").write_text(f"{used}\n")
    assert sp.kept_by_kwin(proc, cards) == {"kwin_has_run_h": 3.0, "kwin_card_memory_mib": 800, "kwin_open_files": 5, "card_memory_in_use_mib": 9000}
    assert sp.kept_by_kwin(tmp_path / "nothing", cards) == {}


def test_what_the_programs_used_and_waited_for_is_counted(tmp_path):
    (tmp_path / "pressure").mkdir()
    (tmp_path / "stat").write_text("cpu 1 2\nctxt 5000\nprocesses 70\n")
    (tmp_path / "vmstat").write_text("allocstall_normal 3\nallocstall_movable 4\ncompact_stall 9\nnr_free_pages 1\n")
    (tmp_path / "pressure/memory").write_text("some avg10=0.00 avg60=0.00 avg300=0.00 total=12345\nfull avg10=0.00 avg60=0.00 avg300=0.00 total=1\n")
    assert sp.counted(tmp_path) == {"programs_started": 70, "switches": 5000, "memory_stalls": 7, "compactions": 9, "waited_for_cpu_ms": 0, "waited_for_memory_ms": 12, "waited_for_io_ms": 0}
    for pid, name, user in (1, "Game Thread) 7", 300), (2, "kworker/3:1", 5), (3, "kworker/4:1", 5):
        (tmp_path / str(pid)).mkdir()
        (tmp_path / str(pid) / "stat").write_text(f"{pid} ({name}) S 1 1 1 0 -1 4194560 100 0 0 0 {user} 100 7 7 20 0 5 0 {pid * 1000} 0\n")
    before = sp.processor(tmp_path)
    assert before == {(1, 1000): ("Game Thread) N", 400), (2, 2000): ("the kernel's workers", 105), (3, 3000): ("the kernel's workers", 105)}
    tick = os.sysconf("SC_CLK_TCK")
    after = {(1, 1000): ("a new name", 400 + 5 * tick), (2, 9000): ("began since then", tick), (3, 3000): ("the kernel's workers", 105)}
    assert sp.busiest(before, after, 10) == "a new name 50.0%, began since then 10.0%"


def test_a_service_that_ends_between_two_looks_is_counted(monkeypatch):
    """What `systemctl show --all` says: the time of a unit's last start stays there after its end."""
    said = {"": "Id=tgos-disk-watch.service\nCPUUsageNSec=60000000\nInvocationID=b\nNRestarts=0\n\nId=tgos-disk-watch.timer\nInvocationID=c\n\nId=tgos-in-use.service\nCPUUsageNSec=[not set]\nInvocationID=\nNRestarts=0\n",
            "--user": "Id=tgos-game-watch.service\nCPUUsageNSec=5000000000\nInvocationID=d\nNRestarts=3\n\nId=tgoswork.slice\nCPUUsageNSec=9\nInvocationID=e\n"}

    def systemctl(command, **_):
        assert "--all" in command and "*tgos*" in command and command[-1] == "Id,InvocationID,CPUUsageNSec,NRestarts"
        return SimpleNamespace(returncode=code, stderr="no bus", stdout=said["--user" if "--user" in command else ""])
    code = 0
    monkeypatch.setattr(sp.subprocess, "run", systemctl)
    assert sp.of_systemd("*tgos*") == {"tgos-disk-watch.service": ("b", 60_000_000, 0), "tgos-game-watch.service": ("d", 5_000_000_000, 3)}
    code = 1
    with pytest.raises(sp.Cannot, match="no bus"):
        sp.of_systemd("*tgos*")
    code = 0
    said.update({"": "", "--user": ""})
    with pytest.raises(sp.Cannot, match="knows no service"):
        sp.of_systemd("*tgos*")


def test_a_service_that_starts_again_and_again_is_added_up():
    looks = [{"a": ("1", 500, 0), "still": ("s", 7_000_000_000, 2)}, {"a": ("2", 3_000_000_000, 1), "still": ("s", 7_000_000_000, 2)}, {"a": ("2", 4_000_000_000, 1), "still": ("s", 7_000_000_000, 2), "new": ("n", 1_000_000_000, 0)},
             {"a": ("3", 2_000_000_000, 2), "still": ("s", 7_500_000_000, 3), "new": ("n", 1_000_000_000, 0)}]
    assert sp.ours(looks, 10) == {"asked": {"a": 600, "still": 50, "new": 100}, "starts": {"a": 2, "new": 1}, "restarts": {"a": 2, "still": 1}}


def test_what_a_unit_used_is_its_own_and_an_ended_one_is_with_the_one_above():
    before = {"/": 1000, "/system.slice": 500, "/system.slice/tgos-a.service": 100, "/user.slice": 300, "/user.slice/app-12-34.scope": 300}
    after = {"/": 21_000, "/system.slice": 10_500, "/system.slice/tgos-a.service": 5_100, "/user.slice": 6_300, "/user.slice/app-12-34.scope": 4_300, "/user.slice/app-13-35.scope": 1_000}
    assert sp.worked(before, after, 1.0) == {"tgos-a.service": 5.0, "system.slice": 5.0, "app-N-N.scope": 5.0, "/": 4.0, "user.slice": 1.0}


def test_the_groups_of_a_pc_are_read(tmp_path):
    (tmp_path / "system.slice/a.service").mkdir(parents=True)
    for folder, us in ("", 9), ("system.slice", 5), ("system.slice/a.service", 2):
        (tmp_path / folder / "cpu.stat").write_text(f"usage_usec {us}\nuser_usec 1\n")
    assert sp.used(tmp_path) == {"/": 9, "/system.slice": 5, "/system.slice/a.service": 2}


GOOD = "closed=0 tearing=0 fullscreen=1 activated=1"


@pytest.mark.parametrize("state, meanwhile", [(GOOD, ""), ("closed=0 tearing=0 fullscreen=0 activated=1", ""), ("closed=1 tearing=0 fullscreen=1 activated=1", ""), ("closed=0 tearing=0 fullscreen=1 activated=0", ""),
                                              (GOOD, "# t=99.5 fullscreen=0 activated=1"), (GOOD, "# t=107.0 fullscreen=1 activated=0"), (GOOD, "# t=99.0 fullscreen=0 activated=0\n# t=99.5 fullscreen=1 activated=1")])
def test_the_window_is_measured_from_its_file(state, meanwhile, tmp_path, monkeypatch, capsys):
    """The stand-in for the window writes what tgosbench/wlframes.py writes. In the last case it covered the screen only after a moment, before the measuring began."""
    now = [100.0]
    monkeypatch.setattr(sp, "time", SimpleNamespace(sleep=lambda s: now.__setitem__(0, now[0] + s), monotonic=lambda: now[0]))
    monkeypatch.setattr(sp, "used", lambda: {"/": 0})
    looks = []
    monkeypatch.setattr(sp, "of_systemd", lambda names: looks.append(now[0]) or {"tgos-a.service": ("a", int(1_000_000 * now[0]), 0)})

    def window(command, **_):
        assert command[1:3] == ["-m", "tgosbench.wlframes"] and command[4:] == ["--seconds", "31.0", "--fullscreen", "--pace", "0.05"]
        now[0] = 100.0
        rows = [f"{100 + n * 0.05:.6f},7" for n in range(700)]
        Path(command[3]).write_text("\n".join(["# start=1.0", "# t=98.0 fullscreen=1 activated=1", *[meanwhile] * bool(meanwhile), *rows, f"# end=9.0 drawn=900 dropped=2 {state} width=1920 height=1080"]) + "\n")
        return SimpleNamespace(wait=lambda s: 0)
    monkeypatch.setattr(sp.subprocess, "Popen", window)
    out = tmp_path / "r.json"
    code = sp.main(["beside", "--seconds", "25", "--rounds", "2", "--pace", "0.05", "--out", str(out)])
    if state != GOOD or meanwhile.startswith(("# t=99.5", "# t=107")):
        assert code == 1 and "did not fill the screen" in capsys.readouterr().err and not out.exists()
        return
    result = json.loads(out.read_text())
    first = result["rounds"][0]
    assert code == 0 and [r["median_ms"] for r in result["rounds"]] == [50, 50] and first["dropped"] == 2 and first["asked"]["tgos-a.service"] == 1 and 499 <= first["pictures"] <= 501 and "beware" not in first
    assert looks == [104, 114, 124, 129] * 2                                 # a unit that starts again and again is seen


@pytest.mark.parametrize("ends, says", [(1, "ended with an error"), (None, "did not end")])
def test_a_window_that_fails_is_no_result(ends, says, monkeypatch, capsys):
    now = [100.0]

    def wait(seconds):
        if ends is None:
            raise subprocess.TimeoutExpired("window", seconds)
        return ends
    monkeypatch.setattr(sp, "time", SimpleNamespace(sleep=lambda s: now.__setitem__(0, now[0] + s), monotonic=lambda: now[0]))
    monkeypatch.setattr(sp, "used", lambda: {"/": 0})
    monkeypatch.setattr(sp, "of_systemd", lambda names: {})
    monkeypatch.setattr(sp.subprocess, "Popen", lambda *_, **__: SimpleNamespace(wait=wait))
    assert sp.main(["beside", "--rounds", "1"]) == 1 and says in capsys.readouterr().err


def test_two_results_stand_side_by_side(tmp_path, capsys):
    def result(name, kind="watch", **more):
        (tmp_path / name).write_text(json.dumps({"format": sp.FORMAT, "kind": kind, "rounds": [{"p99_ms": 12.5, **more}]}))
        return str(tmp_path / name)
    a, b, c = result("a", drawn_by_kwin="yes", program="a long word that no column holds", units={"tgos-a.service": 3.0}), result("b", drawn_by_kwin="no", units={}), result("c", "beside")
    assert sp.main(["compare", a, b]) == 0
    said = capsys.readouterr().out
    rows = {x.split()[0]: x.split()[1:] for x in said.splitlines() if x.split()}
    assert "a long word that no column holds" in said and rows["drawn_by_kwin"] == ["yes", "no"] and rows["p99_ms"] == ["12.50", "12.50"] and rows["tgos-a.service"] == ["3.00", "0.00"]
    many = tmp_path / "many"
    many.write_text(json.dumps({"format": sp.FORMAT, "kind": "watch", "rounds": [{"p99_ms": x, "units": {"tgos-a.service": 10 * x}} for x in (1, 2, 9)]}))
    assert sp.main(["compare", a, str(many)]) == 0
    rows = {x.split()[0]: x.split()[1:] for x in capsys.readouterr().out.splitlines() if x.split()}
    assert rows["p99_ms"] == ["12.50", "2.00"] and rows["tgos-a.service"] == ["3.00", "20.00"]
    assert sp.main(["compare", a, c]) == 1 and "different kinds" in capsys.readouterr().err
    (tmp_path / "d").write_text("{}")
    assert sp.main(["compare", a, str(tmp_path / "d")]) == 1


def test_a_comparison_says_which_run_is_which_and_what_makes_it_unfair(tmp_path, capsys):
    def said(**other):
        runs = {"note": "HDR on", "hz": 240, "fps": 120, "per_second": 120.0, "refresh_hz": 240.0}, {"note": "HDR off", "hz": 240, "fps": 120, "per_second": 118.0, "refresh_hz": 240.0} | other
        for name, x in zip("ab", runs):
            (tmp_path / name).write_text(json.dumps({"format": sp.FORMAT, "kind": "watch"} | {k: x.pop(k) for k in ("note", "hz", "fps")} | {"rounds": [x]}))
        assert sp.main(["compare", str(tmp_path / "a"), str(tmp_path / "b")]) == 0
        return capsys.readouterr().out
    fair = said()
    assert fair.splitlines()[0].endswith("a  HDR on") and fair.splitlines()[1].endswith("b  HDR off") and "BEWARE" not in fair
    for other, why in ({"hz": 60}, "--hz 240 and 60"), ({"fps": 0}, "--fps 120 and 0"), ({"refresh_hz": sp.NOT_WHOLE}, "adaptive sync or tearing was not the same"), ({"per_second": 100.0}, "120 pictures a second against 100"):
        assert said(**other).count("BEWARE: ") == 1 and why in said(**other)


def test_a_game_that_kwin_hands_on_has_no_times_of_kwins():
    """A clock beside it makes KWin draw a little, and those times say nothing about the game's pictures."""
    clock = [x for n in range(40) for x in work(1000.001 + n / 4, 0.0003, f"500:{n}", 77)]
    found = seen(in_order(trace(range(0, 2400, 2), drawn=False) + clock))
    assert found["drawn_by_kwin"] == "no" and found["kwin_draws_per_second"] == pytest.approx(4, abs=0.1) and not [x for x in found if x.startswith("kwin_") and x.endswith("_ms")]


def test_without_root_the_trace_is_not_touched(monkeypatch, capsys):
    monkeypatch.setattr(sp.os, "geteuid", lambda: 1000)
    monkeypatch.setattr(sp, "Listening", lambda: pytest.fail("touched"))
    assert sp.main(["watch", "--hz", "240"]) == 1 and "root" in capsys.readouterr().err
    with pytest.raises(SystemExit) as wrong:                                 # without the screen's rate two runs can be measured with two limits
        sp.main(["watch"])
    assert wrong.value.code == 2
