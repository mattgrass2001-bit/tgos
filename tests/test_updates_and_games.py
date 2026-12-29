"""KI-740, D-433: the daily update does not start while a game is played, and waits three days at most. KI-741, D-434: updates run in a slice of their own, which has a twentieth of the share of
the person's programs. UNIT: the program with a made-up /sys/fs/cgroup and /proc, and the units' own lines. The units also ran under the base's own systemd (evidence/fixes/real-systemd/game.sh)."""
import importlib.machinery
import importlib.util
import json
import os
import re
import subprocess
import time
from pathlib import Path

import pytest

from softboot import program

WAIT = 75                                                   # the program's exit code for "wait"; every other one lets the update start
REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
SYSTEM, PROGRAMS = FILES / "usr/lib/systemd/system", FILES / "usr/libexec/tgos"
RECORD = REPO / "evidence/updates-during-a-game/real-systemd.txt"
APPS = "user.slice/user-1000.slice/user@1000.service/app.slice"
DAY = 86400


def load(name):
    loader = importlib.machinery.SourceFileLoader(name.replace("-", "_"), str(PROGRAMS / name))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(loader.name, loader))
    loader.exec_module(module)
    return module


@pytest.fixture
def pc(tmp_path, monkeypatch, capsys):
    """The program on a made-up PC. `uses`: the share of a core that each control group uses while the program looks."""
    m = load("tgos-update-may-start")
    m.CGROUP, m.PROC, m.NOTE = tmp_path / "cgroup", tmp_path / "proc", tmp_path / "state/update-after-game.json"
    m.CGROUP.mkdir()
    m.PROC.mkdir()
    m.NOTE.parent.mkdir()
    m.now, m.uses, m.slept = 1_800_000_000.0, {}, []        # USES: a number, or a list with one for each look

    def group(where, uses):
        g = m.CGROUP / where
        g.mkdir(parents=True)
        (g / "cpu.stat").write_text("usage_usec 5000000\nuser_usec 1\n")
        m.uses[g] = uses

    def process(pid, comm, where):
        p = m.PROC / str(pid)
        p.mkdir()
        (p / "comm").write_text(comm + "\n")
        (p / "cgroup").write_text(f"0::/{where}\n")

    def sleep(s):
        m.slept.append(s)
        m.now += s
        for g, uses in m.uses.items():
            if g.exists():
                now = uses[min(len(m.slept), len(uses)) - 1] if isinstance(uses, list) else uses
                (g / "cpu.stat").write_text(f"usage_usec {m.used(g) + int(now * s * 1e6)}\nuser_usec 1\n")
    monkeypatch.setattr(m.time, "sleep", sleep)
    monkeypatch.setattr(m.time, "time", lambda: m.now)
    m.group, m.process, m.said = group, process, lambda: capsys.readouterr().out
    return m


# --- the program ----------------------------------------------------------------------------------------------------------------------------
def test_without_a_game_the_update_starts_at_once(pc):
    pc.process(1, "systemd", "init.scope")
    pc.process(2000, "steam", f"{APPS}/app-steam@1.service")
    pc.group(f"{APPS}/app-steam@1.service", 3.0)            # Steam itself unpacks something
    assert pc.main() == 0 and pc.said() == "" and pc.slept == []


@pytest.mark.parametrize("uses, waits, took", [(4.0, True, 5), (0.2, True, 5), (0.19, False, 60), (0.0, False, 60), ([0.0] * 11 + [1.0], True, 60), ([0.1, 1.0], True, 10)],
                         ids=["a large game", "a small one", "less", "left open", "a pause that ends just in time", "a loading screen"])
def test_a_game_of_steam_counts_while_it_is_played(pc, uses, waits, took):
    """One that was left open, or waits in the background, uses next to nothing for a whole minute."""
    pc.group(f"{APPS}/app-steam-app440-7.scope", uses)
    assert pc.main() == WAIT * waits and pc.NOTE.exists() == waits and ("A game is played, so the daily update waits" in pc.said()) == waits and sum(pc.slept) == took


@pytest.mark.parametrize("uses", [(2.0, 0.0), (0.0, 2.0)])
def test_one_of_two_games_is_enough_and_so_is_one_of_another_account(pc, uses):
    pc.group(f"{APPS}/app-steam-app440-7.scope", uses[0])
    pc.group(f"{APPS.replace('1000', '1001')}/app-steam-app570-7.scope", uses[1])
    assert pc.main() == WAIT


@pytest.mark.parametrize("comm, where, waits", [
    ("wineserver", f"{APPS}/app-com.heroicgameslauncher.hgl-5.scope", True), ("wineserver64", f"{APPS}/app-net.lutris.Lutris-5.scope", True),
    ("wineserver", "system.slice/other.service", False), ("wine-preloader", f"{APPS}/app-x-5.scope", False)])
def test_a_windows_game_of_another_launcher_counts_too(pc, comm, where, waits):
    pc.group(where, 2.0)
    pc.process(31, comm, where)
    assert pc.main() == WAIT * waits


def test_a_game_that_ends_while_the_program_looks_is_none(pc):
    pc.group(f"{APPS}/app-steam-app440-7.scope", 2.0)
    pc.process(31, "wineserver", f"{APPS}/app-gone-1.scope")            # its control group is gone already
    (pc.PROC / "32").mkdir()                                                    # and this process ended between two looks
    g = pc.CGROUP / APPS / "app-steam-app440-7.scope"
    before = pc.time.sleep
    pc.time.sleep = lambda s: (before(s), (g / "cpu.stat").unlink())
    assert pc.main() == 0


def test_after_three_days_the_update_starts_beside_the_game(pc):
    """The days since the first run that was left out, however many were left out since. uupd can put that update off too, because the PC is busy, so the days begin anew only when one has worked."""
    pc.group(f"{APPS}/app-steam-app440-7.scope", 2.0)
    begun, runs = pc.now, []
    while pc.now < begun + 3.5 * DAY:
        runs.append((round((pc.now - begun) / DAY, 2), pc.main()))
        pc.now += DAY / 4 - 5
    waits = [day for day, code in runs if code == WAIT]
    assert 2.7 < max(waits) < 3 and [code for day, code in runs if day >= 3] == [0, 0] and [code for day, code in runs if day < 3] == [WAIT] * len(waits)
    assert "has waited for 3 days: it starts now, with a small share of the processor" in pc.said()


@pytest.mark.parametrize("said, result, ends", [
    ('{"module": "system", "exit_code": 0}', "success", True), ('{"module": "system", "exit_code": 0}', "exit-code", True), ('{"module": "system", "exit_code": 1, "output": "x"}', "exit-code", False),
    ('{"msg": "Hardware checks failed", "error": "CPU load above 50 percent"}', "exit-code", False), ('{"msg": "network is metered"}', "success", False), ('{"module": "flatpak", "exit_code": 0}', "success", True),
    ("", "signal", False)], ids=["worked", "only the apps failed", "failed", "busy", "metered", "the system is left out by a setting", "stopped"])
def test_only_an_update_that_worked_ends_the_days(tmp_path, monkeypatch, said, result, ends):
    updates = program()
    note = tmp_path / "update-after-game.json"
    assert load("tgos-update-may-start").NOTE == updates.STATE.with_name(note.name)
    note.write_text('{"since": 1}')
    monkeypatch.setattr(updates, "STATE", tmp_path / "failed-updates.json")
    monkeypatch.setattr(updates, "ask", lambda cmd, timeout=30: said)
    monkeypatch.setattr(updates, "answered", lambda: "")
    monkeypatch.setattr(updates, "held_back", lambda before: False)
    monkeypatch.setattr(updates, "log", lambda *a: pytest.fail(str(a)))
    monkeypatch.setenv("SERVICE_RESULT", result)
    monkeypatch.setenv("EXIT_STATUS", {"success": "0", "exit-code": "1", "signal": "TERM"}[result])
    monkeypatch.setattr(updates, "stopping", lambda: False)
    updates.tried("uupd")
    assert note.exists() != ends


def test_a_run_without_a_game_does_not_end_the_days_by_itself(pc):
    """uupd can put that update off all the same, and without the note the days would begin anew after each such run."""
    pc.group(f"{APPS}/app-steam-app440-7.scope", [2.0, *[0.0] * 12, 2.0])
    assert pc.main() == WAIT
    noted = pc.NOTE.read_text()
    pc.now += DAY
    assert pc.main() == 0 and pc.NOTE.read_text() == noted
    pc.now += 2 * DAY
    assert pc.main() == 0 and "has waited for 3 days" in pc.said()


@pytest.mark.parametrize("note", ["", "{", "[]", '{"since": "x"}', '{"since": true}', '{"since": 99999999999}'])
def test_a_damaged_note_or_a_clock_that_went_back_begins_the_days_anew(pc, note):
    pc.group(f"{APPS}/app-steam-app440-7.scope", 2.0)
    pc.NOTE.write_text(note)
    assert pc.main() == WAIT and json.loads(pc.NOTE.read_text()) == {"since": int(pc.now)}


def test_what_cannot_be_noted_does_not_keep_the_update_away_for_good(tmp_path):
    """Without the note the three days would never end."""
    text = (PROGRAMS / "tgos-update-may-start").read_text()
    (tmp_path / "cgroup" / APPS / "app-steam-app1-1.scope").mkdir(parents=True)
    (tmp_path / "a file").write_text("")
    text = text.replace('Path("/sys/fs/cgroup"), Path("/proc")', f'Path("{tmp_path}/cgroup"), Path("{tmp_path}/none")').replace("/var/lib/tgos/", f"{tmp_path}/a file/")
    text = text.replace("PLAYED, LOOK, LOOKS = 0.2, 5, 12", "PLAYED, LOOK, LOOKS = 0, 0, 1")
    (tmp_path / "p").write_text(text)
    r = subprocess.run(["python3", "-I", str(tmp_path / "p")], capture_output=True, text=True)
    assert (r.returncode, r.stderr) == (0, "") and "the daily update starts" in r.stdout and str(tmp_path) in text


# --- the units ------------------------------------------------------------------------------------------------------------------------------
def lines(path):
    return [ln for ln in path.read_text().splitlines() if ln.strip() and not ln.startswith("#")]


def test_only_the_daily_update_asks_and_the_timer_looks_again():
    got = lines(SYSTEM / "uupd.service.d/70-tgos-games.conf")
    script = re.fullmatch(r"ExecCondition=/usr/bin/bash -c '([^']*)'", got[1])[1]
    assert (got[0], got[2:]) == ("[Service]", ["Slice=tgosbackground.slice"]) and not re.search(r"(?<!\$)\$(?!\$)", script.replace("$$", ""))
    script = script.replace("$$", "$")                                                  # as systemd reads it
    assert not list((SYSTEM / "uupd-manual.service.d").glob("70-*"))                    # somebody asked for it
    for code in (0, 1, 2, 126, 127, 137, WAIT):                                         # 1: a mistake in the program, 127: it is not there, 137: it was killed. The updates must not end for good then
        r = subprocess.run(["bash", "-c", script.replace("/usr/libexec/tgos/tgos-update-may-start", f"(exit {code})").replace("systemctl", "echo")], capture_output=True, text=True)
        assert (r.returncode, r.stdout) == ((1, "--no-block start tgos-update-after-game.timer\n") if code == WAIT else (0, "")), code
    assert load("tgos-update-may-start").WAIT == WAIT and "/usr/libexec/tgos/tgos-update-may-start\n" in (REPO / "image/build/build.sh").read_text()
    timer = lines(SYSTEM / "tgos-update-after-game.timer")
    assert timer[timer.index("[Timer]"):] == ["[Timer]", "Unit=tgos-update-retry.service", "OnActiveSec=10min", "AccuracySec=1min", "RemainAfterElapse=no"] and "[Install]" not in timer
    assert os.access(PROGRAMS / "tgos-update-may-start", os.X_OK)


def test_work_in_the_background_has_a_slice_of_its_own_with_a_small_share():
    """Not inside system.slice: systemd's own order of slices is in the name, and a "-" in it would put the slice below another one."""
    got = lines(SYSTEM / "tgosbackground.slice")
    assert got[got.index("[Slice]"):] == ["[Slice]", "CPUWeight=5", "StartupCPUWeight=100", "ManagedOOMMemoryPressure=kill", "ManagedOOMMemoryPressureLimit=80%"]
    assert {str(p.relative_to(SYSTEM)) for p in SYSTEM.rglob("*") if p.is_file() and "Slice=tgosbackground.slice" in lines(p)} == {
        "uupd.service.d/70-tgos-games.conf", "rpm-ostreed.service.d/10-tgos-policy.conf", "tgos-homebrew-update@.service", "tgos-verity-migrate.service", "fstrim.service.d/10-tgos-background.conf"}


@pytest.mark.parametrize("result, code, nothing", [("exec-condition", None, True), ("signal", None, True), ("signal", "killed", False), ("success", "exited", False), ("timeout", None, False)])
def test_what_runs_after_an_update_does_nothing_after_one_that_never_ran(tmp_path, monkeypatch, result, code, nothing):
    """systemd runs ExecStopPost= and starts what OnSuccess= names also after a run that was left out (E-1125), and ExecStopPost= after one that was stopped while the program looked for a game: with the result
    "signal" and no EXIT_CODE. `before` did not run then, so its note is an older run's, and a version that a person loaded meanwhile would be taken for one that this run loaded, and removed."""
    updates, kargs, ran = program(), load("tgos-update-kargs"), []
    for m, work in ((updates, "after"), (updates, "tried"), (kargs, "apply")):
        monkeypatch.setattr(m, work, lambda *a, work=work: ran.append(work) or 0)
    monkeypatch.setattr(updates, "answer_file", lambda: Path("/proc/none"))
    monkeypatch.setattr(kargs, "STATE", tmp_path)
    monkeypatch.setenv("SERVICE_RESULT", result)
    monkeypatch.delenv("EXIT_CODE", raising=False)
    if code:
        monkeypatch.setenv("EXIT_CODE", code)
    assert updates.main(["x", "after", "uupd"]) == 0 and kargs.main(["x", "apply", "uupd"]) == 0
    assert ran == ([] if nothing else ["after", "tried", "apply"])


def test_homebrew_is_left_alone_after_a_run_that_was_left_out():
    r = subprocess.run(["bash", str(PROGRAMS / "tgos-homebrew-update")], env={"PATH": "/usr/bin:/bin", "MONITOR_SERVICE_RESULT": "exec-condition"}, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout == "The system's update was left out because a game is played: nothing to do\n"


def test_the_record_shows_the_wait_and_its_end():
    """Under the base's systemd, ten minutes as 4 seconds: no try and nothing of Homebrew during the game, one of each after it, one beside a game that has waited for three days."""
    said = RECORD.read_text()
    part = {p[0]: re.findall(r"tries=(\d+) brews=(\d+) uupd=(\S+) (\S+)", p) for p in re.split(r"\n(?=[A-F]: )", said)}
    assert [x[:2] for x in part["A"]] == [("0", "0")] * 3 and {x[2:] for x in part["A"]} == {("inactive", "exec-condition")}
    assert part["B"] == [("1", "1", "inactive", "success")] and "in /tgosbackground.slice/uupd.service, CPUWeight=5" in said
    assert "In that slice too: " + "tgosbackground.slice " * 3 + "tgosbackground.slice\n" in said
    assert int(part["C"][-1][0]) == 2                                             # left open, not played: it does not wait
    first, again, done = part["E"]
    assert int(done[0]) > int(again[0]) > int(first[0]) > int(part["D"][-1][0]) and first[3] == "exit-code" and done[2:] == ("inactive", "success")          # busy at the first try, and tried again
    assert part["F"][0][0] == part["F"][1][0] == part["E"][-1][0]         # switched off: no further try
