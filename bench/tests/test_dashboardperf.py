"""How bench/dashboardperf.py judges what it measured. What it measures needs GTK and a screen, and is not run here."""
from __future__ import annotations

import importlib.util
import json
import types
from pathlib import Path

import pytest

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


def plain(*ms):
    return [step(perf.PLAIN, first=x, gap=x, stall=x) for x in ms]


def test_a_slow_machine_gets_higher_limits_and_the_result_says_so():
    lines = perf.table([step(stall=140.0), *plain(60.0, 10.0, 60.0)], 100.0)
    assert [x["step"] for x in lines] == ["simple: open Games", perf.PLAIN] and lines[0]["ok"] and lines[0]["limit"]["stall_ms"] == 150.0 and "slow machine" in lines[1]["note"]
    lines = perf.table([step(stall=140.0), *plain(30.0)], 100.0)                                              # an ordinary one: no word about it
    assert [x["ok"] for x in lines] == [False]


def test_one_bad_moment_of_the_machine_raises_no_limit():
    assert perf.yardstick(plain(20.0, 400.0, 22.0)) == 22.0 and perf.yardstick([step()]) == 0.0
    assert [x["ok"] for x in perf.table([step(stall=140.0), *plain(20.0, 400.0, 22.0)], 100.0)] == [False]


@pytest.fixture
def ran(monkeypatch, capsys):
    """main() with runs that say what the test wants. The answer: the exit code, what it ran and what it said."""
    def run(argv, says, code=0):
        kinds = []

        def one(cmd, **_k):
            kinds.append(tuple(cmd[cmd.index("--one") + 1:][:2]))
            return types.SimpleNamespace(returncode=code, stdout="not a line of ours\n" + "".join(json.dumps(x) + "\n" for x in says.get(kinds[-1][0], [])))
        monkeypatch.setattr(perf.subprocess, "run", one)
        monkeypatch.setattr(perf.sys, "argv", ["dashboardperf.py", *argv])
        return perf.main(), kinds, capsys.readouterr()
    return run


GOOD = {"speed": [step()], "plain": plain(20.0), "presses": [{"step": "simple: press for 0.8 s", "press": True}, {"step": "advanced: press for 0.8 s", "press": True}]}


def test_the_plain_window_is_measured_beside_the_dashboard_and_the_first_start_counts_for_nothing(ran):
    code, kinds, said = ran(["--runs", "2"], GOOD | {"warm": [step(first=9999.0)]})
    assert code == 1 and kinds[:2] == [("warm", "simple"), ("plain", "simple")]                              # one_run() says nothing about the first start
    code, kinds, said = ran(["--runs", "2"], GOOD)
    assert code == 0 and kinds[2:] == [("speed", v) if k < 2 else (("presses", "disk")[k - 2], v) for v in ("simple", "advanced") for k in range(4)]


def test_a_machine_that_is_much_too_slow_judges_nothing(ran):
    code, _, said = ran([], GOOD | {"plain": plain(121.0)})                                                  # it would allow a stop of 303 ms
    assert code == 2 and "too slow or too busy" in said.err
    assert ran([], GOOD | {"plain": plain(119.0)})[0] == 0


def test_where_no_press_is_possible_the_check_that_needs_them_fails(ran):
    without = GOOD | {"presses": []}
    assert ran([], without)[0] == 0
    code, _, said = ran(["--need-presses"], without)
    assert code == 2 and "no real press" in said.err
    assert ran(["--need-presses"], GOOD | {"presses": GOOD["presses"][:1]})[0] == 2                           # only in one of the two views
    assert ran(["--need-presses"], GOOD)[0] == 0 and ran(["--need-presses", "--only", "speed"], without)[0] == 0
    assert "--need-presses" in (Path(__file__).resolve().parents[2] / ".github/scripts/window.sh").read_text()


def test_a_run_that_broke_off_is_no_success(ran):
    assert ran([], GOOD, code=1)[0] == 2 and ran([], {})[0] == 2


def test_one_lost_press_is_one_too_many():
    line, = perf.table([{"step": "x", "press": True}, {"step": "x", "press": False}, {"step": "x", "press": True}], 100.0)
    assert line == {"step": "x", "runs": 3, "lost": 1, "ok": False}
    assert perf.table([{"step": "x", "press": True}], 100.0)[0]["ok"]


def test_nothing_measured_is_no_success():
    assert perf.table([], 100.0) == [] and perf.table([{"step": "x"}], 100.0)[0]["ok"] is False
