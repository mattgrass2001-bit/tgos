"""How bench/dashboardperf.py judges what it measured. What it measures needs GTK and a screen, and is not run here."""
from __future__ import annotations

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("dashboardperf", Path(__file__).resolve().parents[1] / "dashboardperf.py")
perf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(perf)


def step(name="simple: open Games", first=20.0, gap=30.0, stall=25.0, **more):
    return {"step": name, "first_ms": first, "gap_ms": gap, "stall_ms": stall, "frames": 14, "late": 1, **more}


def test_the_worst_run_counts_and_not_the_median():
    line, = perf.table([step(), step(first=22.0), step(gap=101.0)], 100.0)
    assert line == {"step": "simple: open Games", "runs": 3, "first_ms": [20.0, 22.0], "gap_ms": [30.0, 101.0], "stall_ms": [25.0, 25.0], "frames": 42, "late": 3,
                    "limit": {"first_ms": 100.0, "gap_ms": 100.0, "stall_ms": 100.0}, "ok": False}
    assert perf.table([step(), step(gap=99.0)], 100.0)[0]["ok"]


def test_each_of_the_three_numbers_has_the_limit():
    for name in ("first", "gap", "stall"):
        assert not perf.table([step(**{name: 100.1})], 100.0)[0]["ok"] and perf.table([step(**{name: 100.0})], 100.0)[0]["ok"]


def test_a_press_without_a_new_picture_is_no_answer():
    assert not perf.table([step(first=None, answered=False)], 100.0)[0]["ok"]
    assert not perf.table([step(), step(first=None, answered=False)], 100.0)[0]["ok"]


def test_a_page_that_is_made_anew_may_take_longer_and_the_start_of_the_program_much_longer():
    assert perf.table([step(stall=140.0, built=True)], 100.0)[0]["ok"] and not perf.table([step(stall=151.0, built=True)], 100.0)[0]["ok"]
    line, = perf.table([{"step": "simple: open the window", "first_ms": 1500.0}], 100.0)
    assert line["ok"] and line["limit"] == {"first_ms": perf.OPEN} and "gap_ms" not in line
    assert not perf.table([{"step": "simple: open the window", "first_ms": perf.OPEN + 1}], 100.0)[0]["ok"]


def test_a_slow_machine_gets_higher_limits_and_the_result_says_so():
    lines = perf.table([step(stall=140.0), step("a plain window", stall=60.0), step("a plain window", first=10.0, gap=10.0, stall=10.0)], 100.0)
    assert [x["step"] for x in lines] == ["simple: open Games", "a plain window"] and lines[0]["ok"] and lines[0]["limit"]["stall_ms"] == 150.0 and "slow machine" in lines[1]["note"]
    lines = perf.table([step(stall=140.0), step("a plain window")], 100.0)                                    # an ordinary one: no word about it
    assert [x["ok"] for x in lines] == [False]


def test_one_lost_press_is_one_too_many():
    line, = perf.table([{"step": "x", "press": True}, {"step": "x", "press": False}, {"step": "x", "press": True}], 100.0)
    assert line == {"step": "x", "runs": 3, "lost": 1, "ok": False}
    assert perf.table([{"step": "x", "press": True}], 100.0)[0]["ok"]


def test_nothing_measured_is_no_success():
    assert perf.table([], 100.0) == [] and perf.table([{"step": "x"}], 100.0)[0]["ok"] is False
