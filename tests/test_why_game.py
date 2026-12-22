"""`tgos why`: why did my game close? (src/tgos/gamelogs.py, src/tgos/whygame.py; E-530, D-255 to D-257).

The log lines are those of a real PC, with the names and ids cut (evidence/why-game-quit/README.md), except where a test says that a line was seen
only in reports of others. The folders are written by the tests; nothing of the PC that runs them is read."""
from __future__ import annotations

import json
import os
import re
import subprocess
import time
import types
from pathlib import Path

import pytest

from tgos import cli
from tgos import gamelogs as L
from tgos import games as G
from tgos import problems as P
from tgos import whygame as W

REPO = Path(__file__).resolve().parents[1]
ENTRIES = W.game_entries(str(REPO / "data/games/games.yaml"))
T0 = 1797397424                                    # 2026-12-16
GAME = '"/x/.local/share/Steam/ubuntu12_32/reaper SteamLaunch AppId=%s -- /x/common/Proton 11.0/proton waitforexitandrun /x/common/Game/game.exe"'
SECRET = "SECRETTOKEN"
ALL = list(W.PLAIN)


def stamp(t: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def zulu(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + ".123456Z"


def steam_lines(app, start, lasted, code=0, pid=5000, command=True) -> list[str]:
    end = start + lasted
    return [f"[{stamp(start)}] AppID {app} adding PID {pid} as a tracked process {GAME % app if command else ''}".rstrip(),
            f"[{stamp(start)}] AppID {app} adding PID {pid + 1} as a tracked process",
            f"[{stamp(end)}] AppID {app} no longer tracking PID {pid + 1}, exit code -1",
            f"[{stamp(end)}] AppID {app} no longer tracking PID {pid}, exit code {code}",
            f"[{stamp(end)}] Remove {app} from running list"]


def epic_lines(start, lasted, failing="", app="Fortnite", result="unobservable") -> list[str]:
    n = len([x for x in failing.split(",") if x.strip()])
    return [f"{zulu(start - 3)}  INFO launcher: EAC readiness checked: {n} failing ([{failing}]) category=Compat.EacReadinessChecked count={n} duration_ms=4",
            f"{zulu(start)}  INFO launcher: Spawning game process category=Launch.GameSpawning app_id=fn:0a1b2c:{app} exe=x args=-AUTH_LOGIN=unused "
            f"-AUTH_PASSWORD={SECRET} -epicusername={SECRET} -epicuserid={SECRET}",
            f"{zulu(start + lasted)}  INFO launcher: Game session ended category=Launch.SessionEnded app_id=fn:0a1b2c:{app} result={result} duration_ms={lasted * 1000}"]


def eac_lines(opened, code=301, words="Easy Anti-Cheat successfully loaded in-game") -> str:
    d = time.strftime("%Y-%m-%d %H:%M:%SZ", time.gmtime(opened))
    return (f"[06:09:19:900] [Windows] [EAC Bootstrapper] [Info] Log file open, {d}.\n[06:09:19:916] [Windows] [EAC Bootstrapper] [Info] System name: 'linux64'.\n"
            f"[06:09:21:653] [Windows] [EAC Bootstrapper] [Info] Launcher finished with: {code}, '{words}'.\n"
            f"[06:10:47:132] [Windows] [EAC Bootstrapper] [Info] Terminating with: {0 if code == 301 else code}.\n")


class Pc:
    """A home directory with Steam, and with Epic's launcher where a test asks for it."""
    def __init__(self, home: Path):
        self.home, self.root = home, home / ".local/share/Steam"
        for d in ("logs", "steamapps/common", "steamapps/compatdata"):
            (self.root / d).mkdir(parents=True)
        (self.root / "steamapps/libraryfolders.vdf").write_text(f'"libraryfolders"\n{{\n"0"\n{{\n"path" "{self.root}"\n}}\n}}\n')
        self.log = self.root / "logs/gameprocess_log.txt"
        self.epic = home / L.EPIC_HOMES[0]

    def game(self, app, name, *files):
        (self.root / "steamapps" / f"appmanifest_{app}.acf").write_text(
            f'"AppState"\n{{\n"appid" "{app}"\n"name" "{name}"\n"StateFlags" "4"\n"installdir" "{name}"\n}}\n')
        folder = self.root / "steamapps/common" / name
        folder.mkdir()
        for f in files:
            (folder / f).parent.mkdir(parents=True, exist_ok=True)
            (folder / f).write_text("")
        return folder

    def ran(self, app, start=T0, lasted=14, **k):
        with self.log.open("a") as f:
            f.write("\n".join(steam_lines(app, start, lasted, **k)) + "\n")

    def eac(self, app, opened=T0 + 2, written=T0 + 10, prefix=None, **k):
        d = (prefix or self.root / f"steamapps/compatdata/{app}/pfx") / "drive_c/users/steamuser/AppData/Roaming/EasyAntiCheat/75ae/d569"
        d.mkdir(parents=True, exist_ok=True)
        (d / L.EAC_LOG).write_text(eac_lines(opened, **k))
        os.utime(d / L.EAC_LOG, (written, written))
        return d / L.EAC_LOG

    def epic_ran(self, start=T0, lasted=14, name="EpicGamesLauncher_2026-12-16_05-00-00.log", **k):
        (self.epic / "logs").mkdir(parents=True, exist_ok=True)
        with (self.epic / "logs" / name).open("a") as f:
            f.write("\n".join(epic_lines(start, lasted, **k)) + "\n")


@pytest.fixture
def pc(tmp_path, monkeypatch):
    monkeypatch.delenv("XDG_CONFIG_HOME", raising=False)
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    monkeypatch.setattr(W, "this_pcs_checks", lambda: (W.Checks(list(ALL), [], [], {}, "protected", T0 - 900.0), ""))
    monkeypatch.setattr(W, "_started_before", lambda s: False)
    monkeypatch.setattr(P.read_all, "__defaults__", ({}, tmp_path / "root", os.geteuid()))          # never the reports of the PC that runs the tests
    return Pc(tmp_path)


def journal(*rows, rc=0):
    """A stand-in for journalctl: `rows` are (pid, signal, unit)."""
    asked = []

    def run(argv, **k):
        asked.append(argv)
        out = "".join(json.dumps({"COREDUMP_PID": str(p), "COREDUMP_SIGNAL": str(s), "COREDUMP_USER_UNIT": u, "MESSAGE": SECRET}) + "\n" for p, s, u in rows)
        return types.SimpleNamespace(returncode=rc, stdout=out, stderr="")
    run.asked = asked
    return run


def explained(pc, run=None, checks=None):
    s = W.sessions(pc.home)[-1]
    f = W.gather(s, pc.home, ENTRIES, checks or W.Checks(list(ALL)), run or journal())
    w = W.explain(f)
    return f, w, (P.as_text(W.report(f, w)) if w.title else "")


def failing(*ids, mode="protected", **fixes):
    return W.Checks([i for i in ALL if i not in ids], list(ids), [], {k.replace("_", "-"): v for k, v in fixes.items()}, mode)


# --- Matt's example: Call of Duty closes without a word ------------------------------------------------------------------------------------

def test_call_of_duty_that_closes_silently_is_explained(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    _f, w, text = explained(pc)
    assert (w.cause, w.source, w.save, w.notify) == ("windows", "known", True, True)
    assert w.title == "Call of Duty closed after 14 seconds"
    assert w.summary.startswith("Most likely reason: its anti-cheat, RICOCHET, runs on Windows only")
    assert "passed all 15 of TGOS's own security checks" in w.summary
    assert text.count("\u2714 Passed: ") == 15 and "Failed" not in text
    assert "The game did not say why it closed." in text and "likely, not proven" in text        # not said as a fact
    assert "cannot say that one of these stopped the game" in text


def test_the_checks_that_failed_are_named_with_what_to_do(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    _f, w, text = explained(pc, checks=failing("SB-1", "IO-1", SB_1="Turn Secure Boot on in the firmware."))
    assert "13 passed, 2 failed (Secure Boot and the IOMMU)" in w.summary and "No setting on this PC opens the game." in w.summary
    assert "\u2718 Failed: Secure Boot is off (SB-1). What to do: Turn Secure Boot on in the firmware." in text
    assert text.index("Failed: Secure Boot") < text.index("Passed: ")                           # the failed ones first


# --- what the anti-cheat wrote -------------------------------------------------------------------------------------------------------------

def test_easy_anti_cheats_own_words_win_over_every_guess(pc):
    pc.game("1172470", "Apex Legends")
    pc.ran("1172470", lasted=9)
    pc.eac("1172470", code=204, words="No anti-cheat module has been found for this game and platform.")
    _f, w, text = explained(pc)
    assert (w.cause, w.source, w.notify) == ("refused", "said", True)
    assert 'wrote: "No anti-cheat module has been found for this game and platform." (number 204)' in w.summary and W.NO_LINUX in w.summary
    assert "Epic publishes no list of these numbers." in text and "it was written down when it happened" in text


@pytest.mark.parametrize("code,said,must", [
    (206, "Failed to load the anti-cheat module.", "The number does not say why"),
    (210, "Unexpected error. (#1)", "does not say which step failed"),
    (505, "Could not reach the Easy Anti-Cheat CDN, launching with null client", "a network problem, not a failed security check"),
    (777, "Something new", "TGOS does not know what this number means.")])
def test_a_number_means_no_more_than_the_reports_say(pc, code, said, must):
    pc.game("5", "Some Game")
    pc.ran("5", lasted=9)
    pc.eac("5", code=code, words=said)
    w = explained(pc)[1]
    assert must in w.summary and said in w.summary and w.source == "said"


def test_a_message_of_another_start_is_not_used(pc):
    pc.game("1172470", "Apex Legends")
    pc.ran("1172470", lasted=9)
    log = pc.eac("1172470", opened=T0 - 9000, written=T0 - 8000, code=204, words="old")
    assert explained(pc)[0].said == []
    os.utime(log, (T0 + 5, T0 + 5))                               # touched later, but opened in an earlier start: its first line has the date
    assert explained(pc)[0].said == []


def test_a_game_that_easy_anti_cheat_let_in_is_not_blamed_on_the_list(pc):
    """The list says "Windows only", Easy Anti-Cheat's log says that it was loaded: then the list is no explanation."""
    pc.game("1172470", "Apex Legends")
    pc.ran("1172470", lasted=9)
    pc.eac("1172470")
    _f, w, text = explained(pc)
    assert w.cause == "unknown" and "Most likely reason" not in w.summary
    assert "Easy Anti-Cheat itself had started without a problem." in w.summary and "successfully loaded in-game" in text


# --- crashes, and games that end as they should --------------------------------------------------------------------------------------------

def test_an_ordinary_crash_is_not_called_a_security_problem(pc):
    pc.game("289070", "Civilization VI")
    pc.ran("289070", lasted=40)
    run = journal((5001, 11, ""))
    _f, w, text = explained(pc, run)
    assert (w.cause, w.source) == ("crash", "recorded") and w.title == "Civilization VI crashed after 40 seconds"
    assert "looks like an ordinary crash, not like a failed security check" in w.summary
    assert w.save and not w.notify                                # no anti-cheat in it: the report is kept, no notice
    assert SECRET not in text and SECRET not in w.summary


def test_a_crash_after_easy_anti_cheat_had_loaded_says_so(pc):
    pc.game("1568590", "Goose Goose Duck")
    pc.ran("1568590", lasted=30)
    pc.eac("1568590")
    _f, w, _t = explained(pc, journal((5000, 11, "")), failing("SB-1"))
    assert w.cause == "crash" and w.notify and "Easy Anti-Cheat itself had started without a problem." in w.summary


def test_only_a_crash_of_this_game_counts(pc):
    pc.ran("289070", lasted=40)
    s = W.sessions(pc.home)[-1]
    assert L.crash_signal(s, journal((4999, 11, ""), (7, 6, "app-steam-app570-1.scope"), (8, 6, "app-steam-app2890701-1.scope"))) == 0
    assert L.crash_signal(s, journal((9, 6, "app-steam-app289070-5001.scope"))) == 6
    e = L.Session("epic", "Fortnite", T0, T0 + 5)
    assert L.crash_signal(e, journal((9, 11, "app-Fortnite@0a1b.service"))) == 11
    assert L.crash_signal(e, journal((9, 11, "app-Fortnite2@0a1b.service"))) == 0


def test_a_journal_that_cannot_be_read_is_not_called_no_crash(pc):
    pc.game("1568590", "Goose Goose Duck")
    pc.ran("1568590", lasted=9)
    for run in (journal(rc=127), lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("journalctl")),
                lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("journalctl", 1))):
        f, w, text = explained(pc, run)
        assert f.signal is None and "could not read the system's list of crashes" in w.summary and "recorded no crash" not in text


@pytest.mark.parametrize("app,name,lasted,code", [("289070", "Civilization VI", 9, 0), ("1938090", "Call of Duty", 3600, 0), ("1938090", "Call of Duty", 9, 143),
                                                  ("1938090", "Call of Duty", 9, 130), ("1568590", "Goose Goose Duck", 600, 0)])
def test_no_notice_for_a_game_that_was_simply_closed(pc, app, name, lasted, code):
    pc.game(app, name)
    pc.ran(app, lasted=lasted, code=code)
    w = explained(pc)[1]
    assert w.cause in ("normal", "stopped") and not w.save and not w.notify and not w.title


@pytest.mark.parametrize("app,name,code,must,notify", [
    ("289070", "Civilization VI", 5, "more like a crash than like a failed security check", False),
    ("1568590", "Goose Goose Duck", 9, "looks like a crash, but TGOS cannot rule out its anti-cheat (Easy Anti-Cheat)", True),
    ("1568590", "Goose Goose Duck", 245, "stands for a memory error", True), ("1568590", "Goose Goose Duck", 139, "stands for a memory error", True),
    ("1568590", "Goose Goose Duck", 127, "could not be started (code 127)", True)])
def test_an_end_with_an_error_code_is_likely_a_crash(pc, app, name, code, must, notify):
    pc.game(app, name)
    pc.ran(app, lasted=9, code=code)
    _f, w, text = explained(pc)
    assert (w.cause, w.source, w.notify) == ("error", "likely", notify) and must in w.summary
    assert "A Windows game can crash without such a record." in text


def test_a_likely_reason_after_minutes_is_saved_without_a_notice(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090", lasted=200)
    w = explained(pc)[1]
    assert w.cause == "windows" and w.save and not w.notify


def test_a_game_that_may_have_been_closed_by_hand_is_told_so(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090", lasted=200)
    assert explained(pc)[1].summary.endswith("If you closed it yourself, nothing is wrong.")


def test_a_game_with_an_anti_cheat_that_goes_at_once_and_says_nothing(pc):
    pc.game("1568590", "Goose Goose Duck")
    pc.ran("1568590", lasted=12)
    _f, w, text = explained(pc)
    assert (w.cause, w.source) == ("unknown", "unknown") and "did not say why" in w.title
    assert "TGOS does not know the reason." in text


def test_an_unlisted_game_is_known_by_the_anti_cheat_in_its_folder(pc):
    folder = pc.game("4242424", "New Game", "EasyAntiCheat/EasyAntiCheat_EOS_Setup.exe")
    assert L.shipped_anti_cheats(folder) == ["easy-anti-cheat"]
    pc.ran("4242424", lasted=9)
    w = explained(pc)[1]
    assert w.cause == "unknown" and "(Easy Anti-Cheat)" in w.summary


def test_a_missing_runtime_of_steam_is_named(pc):
    battleye = next(e for e in ENTRIES if e.get("profile") == "proton-runtime" and e.get("anti_cheat") == ["battleye"] and G.advice(e).kind == "open")
    pc.game(str(battleye["steam_appid"]), "Game B")
    pc.ran(str(battleye["steam_appid"]), lasted=9)
    assert any("Proton BattlEye Runtime" in t for t in explained(pc)[1].todo)
    pc.game("1161040", "Proton BattlEye Runtime")
    assert not any("Proton BattlEye Runtime" in t for t in explained(pc)[1].todo)


# --- Epic's launcher ------------------------------------------------------------------------------------------------------------------------

def test_fortnite_that_easy_anti_cheats_requirements_keep_out(pc):
    pc.epic_ran(failing="SecureBoot, IommuDisabled")
    _f, w, text = explained(pc, checks=failing("SB-1", "IO-1"))
    assert (w.cause, w.source) == ("not_ready", "said") and "found: Secure Boot is off and the IOMMU is off." in w.summary
    assert "the game itself did not say so" in text
    assert SECRET not in text and SECRET not in w.summary


def test_fortnite_in_general_mode_says_restart(pc):
    pc.epic_ran()
    w = explained(pc, checks=failing("K-3", "K-4", "PM-2", mode="general"))[1]
    assert (w.cause, w.source) == ("not_ready", "likely") and "This start is General mode. Restart the PC" in w.summary
    assert "That is the most likely reason." in w.summary and w.todo == [W.MODE_FIX]


def fortnite_log(pc, line, at=T0 + 9):
    p = pc.home / L.EPIC_HOMES[0] / "compat/compatdata/Fortnite/pfx/drive_c/users/steamuser/AppData/Local/FortniteGame/Saved/Logs/FortniteGame.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(f"[2026.12.16-05.03.44:123][  0]LogInit: x\n[2026.12.16-05.03.50:123][ 12]LogFortSystemConfigRequirements: Display: {line}\n")
    os.utime(p, (at, at))


def test_what_epics_servers_answered_to_fortnite(pc):
    pc.epic_ran(lasted=900)
    fortnite_log(pc, "Sanction state updated: restriction inactive, 0 requirement(s), blocked from play: no")
    assert explained(pc)[1].cause == "normal"
    fortnite_log(pc, "Sanction state updated: restriction active, 2 requirement(s), blocked from play: yes")      # made up from the line above
    w = explained(pc)[1]
    assert (w.cause, w.source) == ("refused", "said") and "2 requirements for this PC are not met" in w.summary


def test_the_line_with_the_sign_in_token_is_never_kept(pc):
    pc.epic_ran()
    log = L.EpicLog()
    ended = [s for s in map(log.feed, epic_lines(T0, 14)) if s]
    assert len(ended) == 1 and SECRET not in repr(ended) and SECRET not in repr(vars(log))


def test_the_shapes_of_epics_last_line():
    """The launcher's versions of December 2026 wrote it differently: the first is from a report of 2026-12-03, the last from the program's strings."""
    for tail, code, signal in (("exit_code=127 duration_ms=5027", 127, None), ("exit_code_hex=0x7f category=Launch.SessionEnded app_id=fn:0a:Fortnite result=exited exit_code=127", 127, None),
                               ("category=Launch.SessionEnded app_id=fn:0a:Fortnite", None, None), ("exit_code=None exit_code_hex=None signal=11", None, 11)):
        log = L.EpicLog()
        assert [log.feed(x) for x in epic_lines(T0, 5)[:2]] == [None, None]
        s = log.feed(f"{zulu(T0 + 5)}  INFO launcher: Game session ended {tail}")
        assert s and (s.app, s.exit_code, s.signal, s.lasted) == ("Fortnite", code, signal, 5.0), tail


def test_the_flatpak_of_epics_launcher_is_read_too(pc):
    pc.epic = pc.home / L.EPIC_HOMES[1]
    pc.epic_ran(failing="IommuDisabled")
    pc.eac("Fortnite", prefix=pc.epic / "compat/compatdata/Fortnite/pfx")
    f, w, _t = explained(pc)
    assert w.cause == "not_ready" and f.said and f.said[0].ok


def test_each_start_has_the_check_that_came_before_it():
    log = L.EpicLog()
    a, b = [s for s in map(log.feed, epic_lines(T0, 5, "SecureBoot") + epic_lines(T0 + 100, 5)) if s]
    assert a.ready.failing == ["SecureBoot"] and b.ready.failing == []


# --- reading the logs ------------------------------------------------------------------------------------------------------------------------

def test_steams_log_line_by_line():
    log = L.SteamLog()
    lines = ["[2026-12-15 23:03:44] SSGL: x", *steam_lines("289070", T0, 5, code=255), "[2026-12-15 23:03:44] Remove 5 from running list", "x", ""]
    (s,) = [s for s in map(log.feed, lines) if s]
    assert (s.app, s.start, s.end, s.exit_code, s.pids, s.proton) == ("289070", T0, T0 + 5, 255, {5000, 5001}, True)
    assert log.running == {}


def test_a_start_whose_end_steam_never_wrote_does_not_stretch_the_next_one():
    log = L.SteamLog()
    for line in steam_lines("5", T0, 5)[:-1]:                      # Steam was killed
        assert log.feed(line) is None
    (s,) = [s for s in map(log.feed, steam_lines("5", T0 + 5000, 7, pid=6000)) if s]
    assert s.start == T0 + 5000 and s.lasted == 7


def test_the_watcher_tells_of_each_end_once_and_survives_a_new_log(pc):
    now, seen = time.time(), []
    pc.ran("5", start=now - 5000, lasted=10)                       # over before the watcher came
    w = W.Watcher(pc.home, lambda s: seen.append((s.app, s.lasted)))
    w.look()
    assert seen == []
    lines = steam_lines("6", now, 20)
    with pc.log.open("a") as f:
        f.write("\n".join(lines[:4]) + "\n" + lines[4][:20])       # half a line
    w.look()
    assert seen == []
    with pc.log.open("a") as f:
        f.write(lines[4][20:] + "\n")
    w.look()
    w.look()
    assert seen == [("6", 20.0)]
    pc.log.rename(pc.log.with_name("gameprocess_log.previous.txt"))
    pc.log.write_text("\n".join(steam_lines("7", now + 30, 4)) + "\n")
    w.look()
    assert seen[1:] == [("7", 4.0)]
    pc.epic_ran(start=now + 40, lasted=3)
    w.look()
    assert seen[2:] == [("Fortnite", 3.0)]
    pc.epic_ran(start=now + 60, lasted=2, name="EpicGamesLauncher_2026-12-17_05-00-00.log")
    w.look()
    assert seen[3:] == [("Fortnite", 2.0)]


def test_a_game_that_runs_while_the_watcher_starts_is_seen(pc):
    now, seen = time.time(), []
    lines = steam_lines("6", now - 60, 70)
    pc.log.write_text("\n".join(lines[:2]) + "\n")
    w = W.Watcher(pc.home, lambda s: seen.append(s.app))
    w.look()
    with pc.log.open("a") as f:
        f.write("\n".join(lines[2:]) + "\n")
    w.look()
    assert seen == ["6"]


def test_links_pipes_and_huge_lines_do_not_hold_it_up(pc, tmp_path):
    os.mkfifo(tmp_path / "pipe")
    (tmp_path / "link").symlink_to(pc.log)
    assert L.tail(tmp_path / "pipe") == [] and L.tail(tmp_path / "link") == [] and L.Follow(tmp_path / "pipe").lines() == []
    t = time.monotonic()
    for text in ("A" * 5_000_000, "[2026-12-15 23:03:44] AppID 5 adding PID 5 as a tracked process \"" + "\"" * 5_000_000,
                 "2026-12-16T05:03:44Z " + " EAC readiness checked: 0 failing ([" * 100_000, "2026-12-16T05:03:44Z " + "Spawning game process app_id=" * 100_000,
                 "Launcher finished with: 1, '" * 100_000):
        L.SteamLog().feed(text)
        L.EpicLog().feed(text)
        L.EAC_RESULT.search(text[:L.MAX_LINE])
    assert time.monotonic() - t < 5


def test_the_words_of_a_game_cannot_paint_the_terminal(pc):
    pc.game("5", "Some Game")
    pc.ran("5", lasted=9)
    pc.eac("5", code=204, words="\x1b[31m<b>red</b>\u202e")
    _f, w, text = explained(pc)
    assert "\x1b" not in text + w.summary and "\u202e" not in text + w.summary


# --- TGOS's own checks ---------------------------------------------------------------------------------------------------------------------

def status(**results):
    return {"meta": {"boot_id": "b", "generated_at": T0}, "verdict": {"state": "not_met", "counted_checks": ["SB-1", "IO-1", "TPM-1"]},
            "checks": [{"id": k.replace("_", "-"), "status": v, "remediation": "Do this."} for k, v in results.items()]
            + [{"id": "PM-1", "status": "pass", "evidence": {"mode": "protected"}}]}


def test_the_checks_come_from_the_result_of_this_start_only():
    c = W.read_checks(status(SB_1="fail", IO_1="unknown", TPM_1="pass"), "b")
    assert (c.passed, c.failed, c.open, c.mode) == (["TPM-1"], ["SB-1"], ["IO-1"], "protected") and c.fixes["SB-1"] == "Do this."
    assert W.read_checks(status(SB_1="warn"), "b").passed == ["SB-1"]                              # as in the verdict (policy.checks.SATISFIED)
    assert W.checks_in_short(c) == "Of TGOS's own 3 security checks of this PC, 1 passed, 1 failed (Secure Boot) and 1 could not be measured."
    assert not W.read_checks(status(SB_1="pass"), "another").known
    for junk in (None, [], {}, {"meta": 1, "verdict": {}, "checks": []}, {"meta": {}, "verdict": {}, "checks": [1, {"id": 5}]}):
        assert not W.read_checks(junk, None).known
    assert "no result" in W.checks_in_short(W.Checks())


def test_every_counted_check_has_plain_words():
    from tgos.policy.checks import VERDICT_CHECKS
    assert set(W.PLAIN) == set(W.SHORT) == set(VERDICT_CHECKS)
    assert set(W.EPIC_NAMES[n][1] for n in W.EPIC_NAMES) <= set(W.PLAIN)


def test_a_game_from_before_this_start_of_the_pc_gets_no_checks(pc, monkeypatch, tmp_path):
    monkeypatch.undo()
    monkeypatch.setattr(W, "this_pcs_checks", lambda: (W.Checks(list(ALL)), "x"))
    up = tmp_path / "uptime"
    up.write_text("1000.00 5000.00\n")
    assert W._started_before(L.Session("steam", "5", time.time() - 5000), up) and not W._started_before(L.Session("steam", "5", time.time() - 500), up)
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    monkeypatch.setattr(W, "_started_before", lambda s: True)
    f, w, _p = W.look_into(W.sessions(pc.home)[-1], pc.home, ENTRIES, journal())
    assert not f.checks.known and "no result of its own security checks" in w.summary


# --- the check of one start, the notice, the command ------------------------------------------------------------------------------------------

def test_one_check_saves_the_report_and_tells(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    told, waited = [], []
    name = W.instance(W.sessions(pc.home)[-1])
    assert name == f"steam-1938090-{T0}"
    assert W.check(name, pc.home, ENTRIES, waited.append, told.append, journal()) == 0
    assert waited == [W.SETTLE] and [p.title for p in told] == ["Call of Duty closed after 14 seconds"]
    (saved,), bad = P.read_all(pc.home)
    assert bad == [] and saved.title == told[0].title and saved.kind == "game_quit" and Path(saved.text_file).read_text() == P.as_text(told[0])
    W.set_notices(pc.home, False)
    assert W.check(name, pc.home, ENTRIES, waited.append, told.append, journal()) == 0 and len(told) == 1
    W.set_notices(pc.home, True)
    assert W.notices_on(pc.home)


def test_a_start_that_is_not_in_the_log_or_has_a_strange_name(pc, capsys):
    assert W.check("steam-5-1", pc.home, ENTRIES, lambda n: None, None, journal()) == 1
    for bad in ("steam-5", "../x", "steam-5-1; x", "gog-5-1", "", "steam--1", "steam-5-1\n"):
        assert W.check(bad, pc.home, ENTRIES, lambda n: None, None, journal()) == 2
    assert W.instance(L.Session("epic", "a b/c", 5)) is None


def test_the_watcher_starts_a_unit_for_each_end():
    ran = []
    W.start_check(L.Session("epic", "Fortnite", T0 + 0.7), lambda argv, **k: ran.append(argv))
    W.start_check(L.Session("epic", "a;b", T0), lambda argv, **k: ran.append(argv))
    assert ran == [["systemctl", "--user", "start", "--no-block", f"tgos-game-check@epic-Fortnite-{T0}.service"]]


def test_a_click_opens_the_dashboard_in_a_unit_of_its_own():
    ran = []
    W.open_page(lambda argv, **k: ran.append(argv))
    assert ran == [["systemd-run", "--user", "--collect", "--quiet", "--", "/usr/bin/tgos-dashboard", "--page", "problems"]]


def why(monkeypatch, capsys, *argv, uid=1000):
    monkeypatch.setattr(os, "geteuid", lambda: uid)
    rc = cli.main(["why", *argv])
    return rc, capsys.readouterr()


def test_the_command(pc, monkeypatch, capsys):
    monkeypatch.setattr(subprocess, "run", journal())
    monkeypatch.setattr(W.gamelogs.crash_signal, "__defaults__", (subprocess.run,))
    monkeypatch.setattr(W.look_into, "__defaults__", (subprocess.run,))
    base = ("--home", str(pc.home), "--games", str(REPO / "data/games/games.yaml"))
    assert why(monkeypatch, capsys, *base)[0] == 1
    pc.game("1938090", "Call of Duty")
    pc.game("289070", "Civilization VI")
    pc.ran("1938090")
    pc.ran("289070", start=T0 + 100, lasted=600)
    rc, out = why(monkeypatch, capsys, *base)
    assert rc == 0 and out.out.startswith("Civilization VI ended after 10 minutes") and "looks like a normal end" in out.out
    for word in ("call of duty", "warzone", "CoD Warzone"):
        rc, out = why(monkeypatch, capsys, *base, word)
        assert rc == 0 and out.out.startswith("Call of Duty closed after 14 seconds"), word
    rc, out = why(monkeypatch, capsys, *base, "--json", "warzone")
    doc = json.loads(out.out)
    assert doc["cause"] == "windows" and doc["report"]["format"] == P.FORMAT
    assert why(monkeypatch, capsys, *base, "no such game")[0] == 1
    assert "No saved report" in why(monkeypatch, capsys, *base, "--list")[1].out
    rc, out = why(monkeypatch, capsys, *base, uid=0)
    assert rc == 2 and "without sudo" in out.err


# --- what the image runs --------------------------------------------------------------------------------------------------------------------

def test_it_never_touches_a_process():
    """D-256: log files only. No /proc of a process, no signal, no trace, no window of the game."""
    for name in ("gamelogs.py", "whygame.py"):
        code = re.sub(r'"""[\s\S]*?"""', "", (REPO / "src/tgos" / name).read_text())
        assert set(re.findall(r"/proc[/\w]*", code)) <= {"/proc/uptime"}, name
        assert not re.search(r"os\.kill|ptrace|pidfd|/cmdline|/maps|LD_PRELOAD|/dev/|pkexec ", code), name
    ran = set(re.findall(r'\[\s*"([a-z-]+)", "--', "".join((REPO / "src/tgos" / n).read_text() for n in ("gamelogs.py", "whygame.py"))))
    assert ran == {"journalctl", "systemctl", "systemd-run"}


def test_the_units_and_the_build():
    units = REPO / "image/files/usr/lib/systemd/user"
    watch, check = ((units / n).read_text() for n in ("tgos-game-watch.service", "tgos-game-check@.service"))
    assert "ExecStart=/usr/bin/tgos why --watch\n" in watch and "ExecStart=/usr/bin/tgos why --check %i\n" in check
    assert "NoNewPrivileges=yes" in watch and "NoNewPrivileges=yes" in check and "PartOf=graphical-session.target" in check
    line = "ln -sfn ../tgos-game-watch.service /usr/lib/systemd/user/graphical-session.target.wants/tgos-game-watch.service"
    assert line in (REPO / "image/build/build.sh").read_text().splitlines()
    limit = int(re.search(r"RuntimeMaxSec=(\d+)min", check)[1]) * 60
    from tgos.dashboard import notice
    assert limit > notice.SHOWN + W.SETTLE + L.JOURNAL_SECONDS


@pytest.mark.parametrize("real_just", [False, True])
@pytest.mark.parametrize("what,rc,argv,recipe", [("", 0, "why", 0), ("", 1, "why", 0), ("", 2, "why", 2), ("list", 0, "why --list", 0), ("notices-off", 0, "why --notices off", 0),
                                                 ("notices-on", 0, "why --notices on", 0), ("call of duty", 0, "why -- call of duty", 0), ("--watch", 1, "why -- --watch", 0),
                                                 ("'; touch pwned; '", 1, "why -- '; touch pwned; '", 0), ("$(touch pwned)", 1, "why -- $(touch pwned)", 0)])
def test_the_recipe(tmp_path, what, rc, argv, recipe, real_just):
    """`ujust tgos-why`: no password, a word is never run as code, "no such game" is no failure of the recipe."""
    import shlex
    import shutil
    text = (REPO / "image/files/usr/share/ublue-os/just/60-custom.just").read_text(encoding="utf-8")
    fake = tmp_path / "tgos"
    fake.write_text(f'#!/bin/sh\necho "$@"\nexit {rc}\n')
    fake.chmod(0o755)
    if real_just:
        just = shutil.which("just")
        if not just:
            pytest.skip("just is not installed")
        (tmp_path / "justfile").write_text(text.replace("/usr/bin/tgos why", f"{fake} why"))
        cmd = [just, "--justfile", str(tmp_path / "justfile"), "tgos-why", what]
    else:
        body = text.split('\ntgos-why WHAT="":\n', 1)[1].split("\n\n", 1)[0]
        assert "pkexec" not in body.replace("Not through pkexec", "") and "{{ WHAT }}" not in body
        body = body.replace("{{ quote(WHAT) }}", shlex.quote(what)).replace("/usr/bin/tgos", str(fake))
        cmd = ["bash", "-c", "\n".join(line.removeprefix("    ") for line in body.splitlines())]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=tmp_path)
    assert (r.returncode, r.stdout.strip()) == (recipe, argv) and not (tmp_path / "pwned").exists(), r.stderr
