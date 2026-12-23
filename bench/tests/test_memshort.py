"""bench/memshort/run.py: what it makes of a run's output, and what it hands to the VM. The measurements themselves need a VM (evidence/fixes/memory-shortage/README.md)."""
import importlib.util
import re
import subprocess
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1] / "memshort"
spec = importlib.util.spec_from_file_location("memshort", HERE / "run.py")
m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)

KILL = "[   45.052651] oom-kill:constraint=CONSTRAINT_NONE,nodemask=(null),cpuset=/,mems_allowed=0,global_oom,task_memcg=/user/app.slice/app-{0}-1.scope,task=frames,pid=305,uid=0\n"
GAME = '{"name": "game", "start": 5.1, "seconds": 90.0, "frames": 5000, "over_50ms": 1, "longest_ms": 73, "longest_at_s": 40.0, "lost_s": 0.07}\n'
RUN = ("20.0 MemAvailable:5000 Cached:27 SwapFree:4095 game:900+0 desk:245+0 hog:0+0 full:0.00\nscores: game 100, desktop 100\nhog starts 21.0\n40.0 MemAvailable:90 Cached:27 SwapFree:2000 game:700+200 desk:245+0 hog:5+0 full:0.00\n"
       "44.0 MemAvailable:80 Cached:27 SwapFree:60 game:600+300 desk:245+0 hog:5+0 full:0.00\nhog gone 46.0\n{0}{1}{2}END\n[   90.0] reboot: Power down\n")
SAID = "program: a game runs: it stays out of the swap while it needs 4000 MiB at most\n"


def judged(program="", numbers=GAME, kill=KILL.format("hog"), setting="tgos", run=RUN, scenario="pc"):
    return m.judge(run.replace("{0}", program).replace("{1}", numbers).replace("{2}", kill), setting, scenario)


def test_an_ordinary_run():
    r = judged(SAID)
    assert r == {"game_longest_ms": 73, "game_lost_s": 0.07, "game_late": 1, "killed": ["hog"], "hog": "killed", "short_s": 6.0, "game_swapped_mib": 300, "swap_free_mib": [60], "least_swap_free_mib": 60, "let_go": [],
                 "capped": [], "at_its_limit": [], "program_ok": True, "complete": True}
    assert judged(SAID + "program: the games need 5000 MiB, and only 4000 MiB can stay out of the swap: they may go there\n")["let_go"] == ["too large"]
    assert judged(SAID + "program: app-steam-app1-1.scope is only left open: it may go into the swap while it does nothing\n")["let_go"] == ["left open"]


@pytest.mark.parametrize("change", [
    dict(program=""), dict(program=SAID + "program: Traceback (most recent call last):\n"), dict(program=SAID + "program: app-steam-app1-1.scope is not kept out of the swap: [Errno 13]\n"), dict(program=SAID + "program: app-hog-1.scope gets no limit: [Errno 13]\n"),
    dict(program=SAID, numbers=""), dict(program=SAID, kill=""), dict(program=SAID, run=RUN.replace("END", "")),
    dict(program=SAID, run=RUN.replace("hog gone", "hog stays"), kill=""), dict(program=SAID, setting="tgos-focus"), dict(program=SAID, setting="tgos-focus", run=RUN + "window changes: 0\n"),
    dict(program=SAID, run=RUN.replace("game 100", "game 200")), dict(program=SAID, run=RUN.replace("desktop 100", "desktop 200"))],
    ids=["the program said nothing", "it ended with an error", "it could not write", "nor a limit", "no numbers from the game", "the hog ended by itself", "the VM stopped",
         "the memory did not run out", "no window changed", "none changed in all the time", "the game has the score of the others", "the desktop has it"])
def test_a_run_that_shows_nothing_is_not_complete(change):
    assert judged(**change)["complete"] is False


def test_the_group_and_not_the_programs_name_says_who_was_ended():
    """All stand-ins are the same program. A game that was ended has no numbers, and that is a result."""
    r = judged(SAID, numbers="", kill=KILL.format("steam-app1").replace("-1.scope", ".scope") + KILL.format("idle"))
    assert (r["killed"], r["hog"], r["complete"]) == (["game", "idle"], "ended by itself", False)
    r = judged(SAID, numbers="", kill=KILL.format("steam-app1"), run=RUN.replace("hog gone", "hog stays"), scenario="tight")
    assert (r["killed"], r["hog"], r["complete"]) == (["game"], "stays", True)
    assert judged(SAID, kill=KILL.format("hog").replace("app.slice/app-hog-1.scope", "session/desk"))["killed"] == ["desk"]


def test_the_changes_of_the_window_and_the_limit_are_read():
    """`tgos-focus` is there to show that window changes do not matter, so there have to be some. A limit that tgos-game-memory gave an app names it."""
    assert judged(SAID, setting="tgos-focus", run=RUN + "window changes: 12\n")["complete"] is True
    line = "program: app-hog-1.scope has grown by 90 MiB in 3 s, and 60 MiB are left: it may take that and no more\n"
    r = judged(SAID + line, kill=KILL.format("hog").replace("CONSTRAINT_NONE", "CONSTRAINT_MEMCG"))
    assert r["capped"] == r["killed"] == r["at_its_limit"] == ["hog"]


def test_the_browser_has_to_open_its_pages():
    run = RUN.replace("hog gone", "hog stays")
    assert judged(SAID, kill="", run=run, scenario="pages")["complete"] is False
    r = judged(SAID, kill=KILL.format("browser"), run=run.replace("40.0", "pages start 39.0\n40.0"), scenario="pages")
    assert r["complete"] is True and r["killed"] == ["browser"]
    assert judged(SAID, kill=KILL.format("hog"), scenario="pages")["complete"] is True                                 # the first program was ended before the browser came to it: nobody should be


@pytest.mark.parametrize("before, own, complete", [("files of the start before: 1638 MiB\n", 0, True), ("files of the start before: 1638 MiB\n", 1638, False), ("files of the start before: 0 MiB\n", 0, False), ("files of the start before: 60 MiB\n", 0, False), ("files of the start before: 1638 MiB\n", 400, False), ("", 0, False)])
def test_a_second_start_has_its_files_from_the_first(before, own, complete):
    assert judged(SAID, run=before + RUN.replace(" full:0.00\nscores", f" files:900,0,{own},0,0,0 full:0.00\nscores"), scenario="second")["complete"] is complete


def test_a_setting_without_the_program_needs_no_word_of_it():
    assert judged(setting="as-it-is")["complete"] and judged(setting="noswap")["program_ok"]


@pytest.mark.parametrize("scenario", m.SCENARIOS)
def test_the_vm_reads_every_word_that_it_gets(scenario):
    """The kernel takes 32 words that it does not know, so all of them are one. bench/memshort/init takes it apart."""
    word = m.words(scenario, "tgos", 8192, 100)
    assert " " not in word and '"' not in word and len(word) < 1500
    init = (HERE / "init").read_text()
    line = next(x for x in init.splitlines() if "memshort=" in x).replace("/proc/cmdline", "/dev/stdin")
    used = sorted(set(re.findall(r"\$\{?(t_\w+)", init)))
    out = subprocess.run(["sh", "-uc", line + "\n" + "\n".join(f'echo "{n}=${n}"' for n in used)], input=f"console=ttyS0 quiet lsm= {word}\n", capture_output=True, text=True, check=True).stdout
    got = dict(x.split("=", 1) for x in out.split())
    assert got == {k: v for k, v in (x.split("=", 1) for x in word.removeprefix("memshort=").split("/")) if k in used} and "t_game" in got


def test_the_table_of_the_evidence_marks_what_it_leaves_out(tmp_path):
    table = Path(__file__).resolve().parents[2] / "evidence/fixes/memory-shortage/table.py"
    rows = ['{"scenario": "pc", "setting": "tgos", "round": 1, "game_longest_ms": 34, "game_lost_s": 0.1, "desk_longest_ms": 9, "killed": ["hog"], "game_swapped_mib": 0, "complete": true}',
            '{"scenario": "second", "setting": "tgos", "round": 1, "game_longest_ms": 34, "game_lost_s": 0.1, "desk_longest_ms": 9, "killed": ["hog"], "at_its_limit": ["hog"], "let_go": ["too large"], "game_swapped_mib": 0, "complete": true}',
            '{"scenario": "pc", "setting": "tgos", "round": 3, "game_longest_ms": 9999, "game_lost_s": 77, "desk_longest_ms": 9, "killed": ["hog"], "game_swapped_mib": 5, "complete": false}',
            '{"scenario": "pc", "setting": "tgos", "round": 2, "game_longest_ms": 9999, "game_lost_s": 77, "desk_longest_ms": 9, "killed": [], "game_swapped_mib": 5, "complete": false}']
    (tmp_path / "x.jsonl").write_text("\n".join(rows))
    out = subprocess.run(["python3", "-I", table, tmp_path / "x.jsonl"], capture_output=True, text=True, check=True).stdout
    assert "`pc.tgos` | 1 (and 2 that shows nothing) | 34 / 34 / 34 | 0.1 / 0.1 / 0.1 | 0 | 9 / 9 / 9 |  | hog 1× |\n" in out and "9999" not in out
    assert out.endswith("| hog 1× (1 at a limit of its own); not held, too large, 1× |\n")


@pytest.mark.parametrize("file", sorted((Path(__file__).resolve().parents[2] / "evidence/fixes/memory-shortage").glob("bench-*/*.jsonl")), ids=lambda f: f"{f.parent.name}/{f.name}")
def test_every_result_can_be_shown_as_a_table(file):
    out = subprocess.run(["python3", "-I", file.parents[1] / "table.py", file], capture_output=True, text=True, check=True).stdout
    assert out.count("\n") > 2
