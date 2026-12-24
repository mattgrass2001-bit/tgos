"""The performance test of the console mode reads Qt's log, and it has to fail when a screen hangs, answers late, does nothing or never rests."""
import json
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import consoleperf  # noqa: E402

FRAME = {"software": "Frame rendered with 'software' renderloop in 2ms, polish=0, sync=0, render=1, swap=0, frameDelta=16",
         "graphics": "[window 0x55][render thread 0x56] syncAndRender: frame rendered in 3ms, sync=0, render=1, swap=2",
         "one thread": "[window 0x55][gui thread] syncAndRender: frame rendered in 3ms, polish=0, sync=0, render=1, swap=2, perWindowFrameDelta=16"}


def log(steps, kind="software", still=1, done=True):
    """steps: name -> ms after the press at which a frame was finished"""
    at, out = 5.0, [(0.2, FRAME[kind])]
    for name, frames in steps.items():
        out += [(at, "PERF step " + name)] + [(at + f / 1000, FRAME[kind]) for f in frames] + [(at + 1, "PERF end"), (at + 1.01, FRAME[kind])]
        at += 2
    out += [(at, "PERF still")] + [(at + 1, FRAME[kind])] * still + [(at + 5, "PERF done")] * done
    return "\n".join(f"@{t:10.3f} {text}" for t, text in out)


def verdict(*logs, first=50, gap=34):
    return consoleperf.judge([consoleperf.read(x, 1000 / 60) for x in logs], first, gap)


SMOOTH = [16 * i for i in range(1, 40)]


@pytest.mark.parametrize("kind", FRAME)
def test_a_smooth_step_passes(kind):
    rows, wrong = verdict(log({"open": SMOOTH}, kind))
    assert wrong == [] and rows[0]["ok"]
    assert round(rows[0]["first_ms"]) == 16 and round(rows[0]["gap_ms"]) == 16 and rows[0]["frames"] == 39


@pytest.mark.parametrize("frames, said", [
    ([90 + x for x in SMOOTH], "the answer to the press took 106 ms"),
    (SMOOTH[:5] + [x + 120 for x in SMOOTH[5:]], "stood still for 136 ms"),
    ([], "nothing happened")])
def test_a_bad_step_is_named(frames, said):
    rows, wrong = verdict(log({"good": SMOOTH, "tab": frames}))
    assert [r["ok"] for r in rows] == [True, False]
    assert len(wrong) == 1 and wrong[0].startswith("tab: ") and said in wrong[0]


def test_one_bad_start_of_three_is_shown_and_does_not_fail_and_two_do():
    good, bad = log({"tab": SMOOTH}), log({"tab": SMOOTH[:5] + [x + 120 for x in SMOOTH[5:]]})
    rows, wrong = verdict(good, bad, good)
    assert wrong == [] and round(rows[0]["worst_ms"]) == 136
    assert verdict(bad, bad, good)[1]


def test_drawing_while_nobody_presses_anything_fails():
    assert "nobody pressed" in verdict(log({"tab": SMOOTH}, still=300))[1][0]


def test_a_start_that_ends_early_or_says_an_error_fails():
    assert "did not get to the end" in verdict(log({"tab": SMOOTH}, done=False))[1][0]
    assert "TypeError" in verdict(log({"tab": SMOOTH}) + "\n@     9.000 file:///x/Library.qml:12: TypeError: Cannot read property 'x' of null")[1][0]
    assert verdict("")[1] == ["start 1 did not get to the end", "no step was seen"]


def test_the_made_up_library_has_a_picture_of_its_own_for_every_game():
    with tempfile.TemporaryDirectory() as tmp:
        games = json.loads(consoleperf.made_up(Path(tmp), 20).read_text())["games"]
        assert len({g["tall"] for g in games} | {g["hero"] for g in games}) == 40
        assert all(Path(g[k].removeprefix("file://")).read_bytes().startswith(b"\x89PNG") for g in games for k in ("tall", "hero"))
