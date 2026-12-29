"""bench/uiperf.py: what it makes of KWin's log and of the presses, without a desktop."""
import csv
import json
import os
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import uiperf  # noqa: E402

MS = uiperf.MS
ONE = round(1e9 / 60)
COLUMNS = ["target pageflip timestamp", "pageflip timestamp", "render start", "render end", "safety margin", "refresh duration", "vrr", "tearing", "predicted render time"]


def log(folder, times, name="Virtual-1", end=""):
    with open(folder / f"kwin perf statistics {name}.csv", "w", newline="", encoding="utf-8") as f:
        rows = csv.writer(f)
        rows.writerow(COLUMNS)
        for t in times:
            rows.writerow([t, t, t - 5 * MS, t - 3 * MS, 0, ONE, 0, 0, 0])
        f.write(end)


def test_the_log_of_every_screen_is_read_and_an_unfinished_line_is_left_out(tmp_path):
    log(tmp_path, [30 * MS, 10 * MS])
    log(tmp_path, [20 * MS, 0], "DP-1", end="12345")          # 0: a picture that never came to the screen
    assert uiperf.flips(tmp_path) == [10 * MS, 20 * MS, 30 * MS]
    assert uiperf.refresh(tmp_path) == ONE


@pytest.mark.parametrize("frames, want", [
    ([1030, 1080, 1130, 1180, 1500], {"first": 30, "gap": 50, "done": 180, "frames": 4, "late": 3}),              # 1500 is after the movement: the clock, say
    ([1030, 1046, 1230], {"first": 30, "gap": 184, "done": 230, "frames": 3, "late": 1}),                         # it stood still until the end
    ([1030, 1046, 1146, 1163], {"first": 30, "gap": 100, "done": 163, "frames": 4, "late": 1}),                   # a hitch in the middle
    ([1030, 1046, 1062, 1078, 1094, 1110, 1126, 1142, 1158, 1174, 1190, 1230], {"first": 30, "gap": 16, "done": 230, "frames": 12, "late": 0}),
    ([1400], {"first": 400, "gap": None, "done": 400, "frames": 1, "late": 0}),
])
def test_a_press_is_answered_by_the_first_picture_after_it(frames, want):
    got = uiperf.answer([f * MS for f in [500, *frames]], 1000 * MS, 200 * MS, 1900 * MS, ONE)
    assert {k: round(v / MS) if v and k in ("first", "gap", "done") else v for k, v in got.items()} == want


def test_a_press_while_something_moves_or_without_an_answer_is_told_apart():
    assert uiperf.answer([900 * MS, 1030 * MS], 1000 * MS, 0, 1900 * MS, ONE) is None, "a picture of something else would pass for the answer"
    assert uiperf.answer([500 * MS, 2000 * MS], 1000 * MS, 0, 1900 * MS, ONE) == {"first": None}


def runs_of(first, gap=16, runs=6):
    """Six presses, a second apart, each answered after FIRST ms and moving on every GAP ms."""
    at = [i * 1000 * MS for i in range(1, runs + 1)]
    frames = [a + (first + n * gap) * MS for a in at for n in range(200 // gap + 1)]
    return [{"at": a, "until": a + 700 * MS} for a in at], frames


@pytest.mark.parametrize("first, gap, limits, ok, over", [
    (40, 16, "processor", True, None), (99, 90, "processor", True, None), (120, 16, "processor", False, ["first_ms"]), (40, 110, "processor", False, ["gap_ms"]),
    (40, 16, "card", True, None), (60, 16, "card", False, ["first_ms"]), (40, 50, "card", False, ["late"]),
])
def test_the_worst_run_must_be_within_the_limit(first, gap, limits, ok, over):
    runs, frames = runs_of(first, gap)
    got = uiperf.judged({"step": "x", "moves": 200}, runs, frames, ONE, uiperf.LIMITS[limits])
    assert (got["ok"], got.get("over")) == (ok, over) and got["first_ms"] == [first, first] and got["runs"] == 6


def test_one_slow_run_is_enough_and_a_step_can_have_a_limit_of_its_own():
    runs, frames = runs_of(40)
    late = [f + 90 * MS if runs[3]["at"] < f < runs[3]["until"] else f for f in frames]
    assert uiperf.judged({"step": "x", "moves": 200}, runs, late, ONE, uiperf.LIMITS["processor"])["over"] == ["first_ms"]
    assert uiperf.judged({"step": "x", "moves": 200, "limit": {"first_ms": 150}}, runs, late, ONE, uiperf.LIMITS["processor"])["ok"]
    assert uiperf.judged({"step": "x", "moves": 200, "limit": {"first_ms": 150}}, runs, late, ONE, uiperf.LIMITS["card"])["over"] == ["first_ms"], "on a graphics card every step has the same limit"


def test_a_step_over_a_limit_says_when_each_picture_of_its_worst_run_came():
    runs, frames = runs_of(40)
    late = [f + 90 * MS if runs[3]["at"] < f < runs[3]["until"] else f for f in frames]
    got = uiperf.judged({"step": "x", "moves": 200}, runs, late, ONE, uiperf.LIMITS["processor"])
    assert got["pictures_of_the_worst"][:3] == [130, 146, 162]
    assert "pictures_of_the_worst" not in uiperf.judged({"step": "x", "moves": 200}, runs, frames, ONE, uiperf.LIMITS["processor"])


def test_a_step_without_answers_or_with_too_few_quiet_runs_fails():
    runs, frames = runs_of(40)
    got = uiperf.judged({"step": "x", "moves": 200}, runs, [f for f in frames if f > runs[1]["at"]], ONE, uiperf.LIMITS["processor"])
    assert not got["ok"] and got["unanswered"] == 1 and got["over"] == ["runs"]
    restless = sorted(frames + [r["at"] - 20 * MS for r in runs[:4]])
    got = uiperf.judged({"step": "x", "moves": 200}, runs, restless, ONE, uiperf.LIMITS["processor"])
    assert not got["ok"] and got["left_out"] == 4 and got["runs"] == 2
    assert not uiperf.judged({"step": "x"}, [], [], ONE, uiperf.LIMITS["processor"])["ok"], "nothing measured is not a pass"


def test_a_desktop_at_rest_draws_nothing():
    step = {"step": "rest", "rest": 10, "frames_at_most": 3}
    run = [{"at": 0, "until": 10_000 * MS}]
    assert uiperf.judged(step, run, [1000 * MS, 9000 * MS], ONE, {})["ok"]
    assert not uiperf.judged(step, run, [n * 100 * MS for n in range(1, 90)], ONE, {})["ok"], "a movement that never ends"
    assert not uiperf.judged(step, [], [], ONE, {})["ok"]


class Hands:
    size = (1920, 1080)

    def __init__(self):
        self.did = []

    def __getattr__(self, name):
        return lambda *a: self.did.append((name, *a))


def test_the_words_of_a_step(monkeypatch):
    clock = iter(range(100, 10000, 100))
    monkeypatch.setattr(uiperf.time, "monotonic_ns", lambda: next(clock))
    monkeypatch.setattr(uiperf.time, "sleep", lambda s: None)
    hands = Hands()
    assert uiperf.act(hands, "down 125 ! up 125") == 200, "the menu opens when the key is let go"
    assert hands.did == [("key", 125, True), ("key", 125, False)]
    hands.did.clear()
    at = uiperf.act(hands, "move -197 -34 click")
    assert hands.did == [("move", 1723, 1046), ("button", True), ("button", False)] and at == 400, "a click counts from the press, not from the way to it"
    hands.did.clear()
    uiperf.act(hands, "wheel -2 key 1 sleep 3 press release")
    assert hands.did == [("wheel", -2), ("key", 1, True), ("key", 1, False), ("button", True), ("button", False)]
    with pytest.raises(ValueError, match="jump"):
        uiperf.act(hands, "jump 3")


@pytest.mark.parametrize("file", sorted((Path(uiperf.__file__).parent / "ui").glob("*.json")), ids=lambda f: f.stem)
def test_every_file_of_steps_can_be_done(file, monkeypatch):
    monkeypatch.setattr(uiperf.time, "sleep", lambda s: None)
    plan = json.loads(file.read_text())
    names = [s["step"] for s in plan["steps"]]
    assert len(set(names)) == len(names) and plan["what"]
    for step in plan["steps"]:
        assert set(step) <= {"step", "ready", "press", "back", "moves", "before", "after", "quiet", "runs", "rest", "frames_at_most", "limit"}, step["step"]
        assert ("press" in step) != ("rest" in step)
        for line in [step.get(k, "") for k in ("ready", "press", "back")] + step.get("before", []) + step.get("after", []):
            if not line.startswith("run "):
                held = Hands()
                uiperf.act(held, line)
                keys = [d[1:] for d in held.did if d[0] == "key"]
                assert sum(down for _, down in keys) * 2 == len(keys), f"a key of {step['step']} stays down"


HANDS = '''
import json, sys, time
print("ready", flush=True)
rows = open(sys.argv[1], "a")
for line in sys.stdin:
    now = time.monotonic_ns()
    for n in range(4):
        t = now + (20 + 16 * n) * 1000000
        rows.write(f"{t},{t},0,0,0,16666667,0,0,0\\\\n")
    rows.flush()
    print(now, flush=True)
'''


def test_a_whole_run(tmp_path, capsys):
    """With hands that write the log which KWin would write."""
    (tmp_path / "hands.py").write_text(HANDS.replace("\\\\n", "\\n"))
    (tmp_path / "steps.json").write_text(json.dumps({"what": "x", "steps": [{"step": "one", "press": "key 1", "moves": 60, "quiet": 0.3}, {"step": "two", "press": "key 2", "quiet": 0.3}]}))
    log(tmp_path, [])
    file = tmp_path / "kwin perf statistics Virtual-1.csv"
    args = ["uiperf.py", "run", str(tmp_path / "steps.json"), "--frames", str(tmp_path), "--runs", "2", "--input", f"{sys.executable} {tmp_path}/hands.py '{file}'", "--out", str(tmp_path / "out.json"),
            "--raw", str(tmp_path / "raw.json")]
    sys.argv = args
    assert uiperf.main() == 0
    found = json.loads((tmp_path / "out.json").read_text())
    assert found["ok"] and [s["step"] for s in found["steps"]] == ["one", "two"] and all(s["runs"] == 2 and s["first_ms"][1] < 100 for s in found["steps"])
    sys.argv = ["uiperf.py", "judge", str(tmp_path / "raw.json"), "--frames", str(tmp_path), "--limits", "card"]
    assert uiperf.main() == 0
    slow = found | {"steps": [found["steps"][0] | {"first_ms": [60, 70]}, found["steps"][1]]}
    (tmp_path / "slow.json").write_text(json.dumps(slow))
    sys.argv = ["uiperf.py", "compare", str(tmp_path / "out.json"), str(tmp_path / "slow.json")]
    assert uiperf.main() == 1 and "slower" in capsys.readouterr().out
    sys.argv = ["uiperf.py", "compare", str(tmp_path / "out.json"), str(tmp_path / "out.json")]
    assert uiperf.main() == 0


def test_what_a_program_costs(capsys):
    name = Path("/proc/self/comm").read_text().strip()
    sys.argv = ["uiperf.py", "cost", "--seconds", "0.3", "--programs", name]
    assert uiperf.main() == 0
    said = json.loads(capsys.readouterr().out)["programs"][name[:15]]
    assert said["memory_mb"] > 1 and said["work_percent"] >= 0 and os.getpid() and time.monotonic()


def test_a_program_that_has_ended_costs_nothing(capsys):
    """Its folder in /proc is there until its parent has asked for its end, and what it held can't be read anymore."""
    name = Path("/proc/self/comm").read_text().strip()
    child = os.fork()
    if child == 0:
        os._exit(0)
    try:
        while Path(f"/proc/{child}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z":
            time.sleep(0.01)
        sys.argv = ["uiperf.py", "cost", "--seconds", "0.1", "--programs", name]
        assert uiperf.main() == 0
        assert json.loads(capsys.readouterr().out)["programs"][name[:15]]["memory_mb"] > 1
    finally:
        os.waitpid(child, 0)
