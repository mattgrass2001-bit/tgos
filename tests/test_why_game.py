"""`tgos why`: why did my game close? (src/tgos/gamelogs.py, src/tgos/whygame.py; E-530, E-760, D-255 to D-257, D-385).

The log lines are those of a real PC, with the names and ids cut (evidence/why-game-quit/README.md), except where a test says that a line was seen
only in reports of others. The folders are written by the tests; nothing of the PC that runs them is read."""
from __future__ import annotations

import dataclasses
import json
import os
import re
import shutil
import subprocess
import sys
import time
import types
from pathlib import Path

import pytest

from tgos import cli
from tgos import gamelogs as L
from tgos import games as G
from tgos import graphics
from tgos import problems as P
from tgos import whygame as W

REPO = Path(__file__).resolve().parents[1]
ENTRIES = W.game_entries(str(REPO / "data/games/games.yaml"))
T0 = 1797397424                                    # 2026-12-16
GAME = '"/x/.local/share/Steam/ubuntu12_32/reaper SteamLaunch AppId=%s -- /x/common/Proton 11.0/proton waitforexitandrun /x/common/Game/game.exe"'
NATIVE_GAME = '"/x/.local/share/Steam/ubuntu12_32/reaper SteamLaunch AppId=%s -- /x/SteamLinuxRuntime_sniper/_v2-entry-point -- /x/common/Game/game.sh"'
SECRET = "SECRETTOKEN"
ALL = list(W.PLAIN)
BLIND, LONG_AGO, STARTED_BEFORE = L.blind_spot, W._long_ago, W._started_before            # the fixture puts stand-ins there


def stamp(t: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(t))


def zulu(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(t)) + ".123456Z"


def steam_lines(app, start, lasted, code=0, pid=5000, command=True, proton=True) -> list[str]:
    """`proton`: True, False for the game's Linux version, or the folder of Proton in the line."""
    end = start + lasted
    game = GAME.replace("/x/common/Proton 11.0", proton) if isinstance(proton, str) else GAME
    return [f"[{stamp(start)}] AppID {app} adding PID {pid} as a tracked process {(game if proton else NATIVE_GAME) % app if command else ''}".rstrip(),
            f"[{stamp(start)}] AppID {app} adding PID {pid + 1} as a tracked process",
            f"[{stamp(end)}] AppID {app} no longer tracking PID {pid + 1}, exit code -1",
            f"[{stamp(end)}] AppID {app} no longer tracking PID {pid}, exit code {code}",
            f"[{stamp(end)}] Remove {app} from running list"]


def epic_lines(start, lasted, failing="", app="Fortnite", result="unobservable", space="fn", more="") -> list[str]:
    n = len([x for x in failing.split(",") if x.strip()])
    return [f"{zulu(start - 3)}  INFO launcher: EAC readiness checked: {n} failing ([{failing}]) category=Compat.EacReadinessChecked count={n} duration_ms=4",
            f"{zulu(start)}  INFO launcher: Spawning game process category=Launch.GameSpawning app_id={space}:0a1b2c:{app} exe=x args=-AUTH_LOGIN=unused "
            f"-AUTH_PASSWORD={SECRET} -epicusername={SECRET} -epicuserid={SECRET}",
            f"{zulu(start + lasted)}  INFO launcher: Game session ended category=Launch.SessionEnded app_id={space}:0a1b2c:{app} result={result} duration_ms={lasted * 1000}{more}"]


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
    monkeypatch.setattr(W, "_long_ago", lambda s: False)
    monkeypatch.setattr(W.whyprogram, "last", lambda *a, **k: None)                                  # nor its list of crashes (tests/test_why_program.py)
    monkeypatch.setattr(W.whyprogram, "unseen", lambda: "")
    monkeypatch.setattr(L, "seen_by_systemd", lambda *a, **k: [])                                    # nor its records of Steam's units
    monkeypatch.setattr(L, "blind_spot", lambda *a, **k: "")                                         # nor what this PC does with crashes
    monkeypatch.setattr(W.graphics, "can_read", lambda: False)                                      # nor its journal (tests/test_graphics.py has the graphics card)
    monkeypatch.setattr(P.read_all, "__defaults__", ({}, tmp_path / "root", os.geteuid()))          # never the reports of the PC that runs the tests
    return Pc(tmp_path)


def journal(*rows, rc=0, kernel=()):
    """A stand-in for journalctl: `rows` are (pid, signal, unit), then perhaps when, then perhaps the process's name. `kernel`: (when, the kernel's line)."""
    asked = []

    def run(argv, **k):
        asked.append(argv)
        if "_TRANSPORT=kernel" in argv:
            want = {a.split("=", 1)[0]: a.split("=", 1)[1].lstrip("@") for a in argv if a.startswith(("--since=", "--until=", "--grep="))}
            found = [json.dumps({"MESSAGE": text, "__REALTIME_TIMESTAMP": str(int(at * 1e6)), "_BOOT_ID": "a" * 32}) + "\n" for at, text in reversed(kernel)
                     if float(want["--since"]) <= at <= float(want["--until"]) and re.search(want.get("--grep", ""), text)]
            return types.SimpleNamespace(returncode=rc, stdout="".join(found), stderr="")
        out = "".join(json.dumps({"COREDUMP_PID": str(r[0]), "COREDUMP_SIGNAL": str(r[1]), "COREDUMP_USER_UNIT": r[2], "MESSAGE": SECRET,
                                  **({"__REALTIME_TIMESTAMP": str(int(r[3] * 1e6))} if len(r) > 3 else {}), **({"COREDUMP_COMM": r[4]} if len(r) > 4 else {})}) + "\n" for r in rows)
        return types.SimpleNamespace(returncode=rc, stdout=out, stderr="")
    run.asked = asked
    return run


def explained(pc, run=None, checks=None, s=None):
    s = s or W.sessions(pc.home)[-1]
    f = W.gather(s, pc.home, ENTRIES, checks or W.Checks(list(ALL)), run or journal())
    w = W.explain(f)
    return f, w, (P.as_text(W.report(f, w)) if w.title else "")


def failing(*ids, mode="protected", **fixes):
    return W.Checks([i for i in ALL if i not in ids], list(ids), [], {k.replace("_", "-"): v for k, v in fixes.items()}, mode)


# --- the example that started this: Call of Duty closes without a word ------------------------------------------------------------------------------------

def test_call_of_duty_that_closes_silently_is_explained(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    _f, w, text = explained(pc)
    assert (w.cause, w.source, w.save, w.notify) == ("windows", "known", True, True)
    assert w.title == "Call of Duty closed after 14 seconds: it doesn't support Linux"
    assert w.summary == f"Its anti-cheat, RICOCHET, only runs on Windows. {W.LIKELY} {W.ONLY_WINDOWS}"                    # not said as a fact
    assert text.count("\u2714 Passed: ") == 15 and "Failed" not in text and "The game didn't say why it closed. The reason is from TGOS's list of games" in text
    assert "These are TGOS's own security checks of this PC, not the game's.\n" in text


def test_the_checks_that_failed_are_named_with_what_to_do(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    _f, w, text = explained(pc, checks=failing("SB-1", "IO-1", SB_1="Turn Secure Boot on.", IO_1="Turn the IOMMU on."))
    assert "Secure Boot" not in w.title + w.summary and "No setting on this PC changes that." in w.summary               # what failed here has nothing to do with it
    assert "One that failed is only the reason if the text above says so." in text
    assert "(IO-1). What to do: Turn the IOMMU on." in text
    assert "\u2718 Failed: Secure Boot is off or not set up (SB-1).\n" in text and text.count("Turn Secure Boot on.") == 1       # its publisher asks for that on Windows: said above, and not again here
    assert text.index("Failed: Secure Boot") < text.index("Passed: ")                           # the failed ones first


# --- what the anti-cheat wrote -------------------------------------------------------------------------------------------------------------

def test_easy_anti_cheats_own_words_win_over_every_guess(pc):
    pc.game("1172470", "Apex Legends")
    pc.ran("1172470", lasted=9)
    pc.eac("1172470", code=204, words="No anti-cheat module has been found for this game and platform.")
    _f, w, text = explained(pc)
    assert (w.cause, w.source, w.notify) == ("refused", "said", True)
    assert w.title.endswith(": its anti-cheat isn't set up for Linux") and "found no Linux version of itself in this game" in w.summary and W.ONLY_WINDOWS in w.summary
    assert 'wrote: "No anti-cheat module has been found for this game and platform." (number 204)' in text and "Epic doesn't publish what these numbers mean." in text


@pytest.mark.parametrize("code,said,must", [
    (206, "Failed to load the anti-cheat module.", "Easy Anti-Cheat's Linux part didn't load. Start the game again. If a small window opens, read it"),
    (210, "Unexpected error. (#1)", 'It wrote "Unexpected error. (#1)" and nothing more. Start the game again.'),
    (505, "Could not reach the Easy Anti-Cheat CDN, launching with null client", "That's most likely a network problem. Check your internet connection"),
    (777, "Something new", 'It wrote: "Something new". Start the game again.')])
def test_a_number_means_no_more_than_the_reports_say(pc, code, said, must):
    pc.game("5", "Some Game")
    pc.ran("5", lasted=9)
    pc.eac("5", code=code, words=said)
    _f, w, text = explained(pc)
    assert must in w.summary and w.source == "said" and text.count(said) == 1 and f"umber {'of that message is ' if code in (210, 777) else ''}{code}" in text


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
    assert w.cause == "unknown" and "most likely" not in text and "doesn't support Linux" not in text
    assert "successfully loaded in-game" in text and "left no message" not in text


# --- crashes, and games that end as they should --------------------------------------------------------------------------------------------

def test_an_ordinary_crash_is_not_called_a_security_problem(pc):
    pc.game("289070", "Civilization VI")
    pc.ran("289070", lasted=40)
    run = journal((5001, 11, ""))
    _f, w, text = explained(pc, run)
    assert (w.cause, w.source) == ("crash", "recorded") and w.title == '"Civilization VI" crashed after 40 seconds'
    assert "security check" not in w.summary                      # no anti-cheat in it
    assert w.save and w.notify                                    # ... and a notice all the same: nothing else on the screen says that it crashed (D-385)
    assert SECRET not in text and SECRET not in w.summary


def test_a_crash_after_easy_anti_cheat_had_loaded_says_so(pc):
    pc.game("1568590", "Goose Goose Duck")
    pc.ran("1568590", lasted=30)
    pc.eac("1568590")
    _f, w, _t = explained(pc, journal((5000, 11, "")), failing("SB-1"))
    assert w.cause == "crash" and w.notify and w.summary.startswith("Easy Anti-Cheat had already let it start, so this looks like an ordinary crash.") and "Secure Boot" not in w.summary


def test_only_a_crash_of_this_game_counts(pc):
    pc.ran("289070", lasted=40)
    s = W.sessions(pc.home)[-1]
    assert L.crash_of(s, journal((4999, 11, ""), (7, 6, "app-steam-app570-1.scope"), (8, 6, "app-steam-app2890701-1.scope"))) == L.Crash(0)
    assert L.crash_of(s, journal((9, 6, "app-steam-app289070-5001.scope"))) == L.Crash(6)
    e = L.Session("epic", "Fortnite", T0, T0 + 5)
    assert L.crash_of(e, journal((9, 11, "app-Fortnite@0a1b.service"))) == L.Crash(11)
    assert L.crash_of(e, journal((9, 11, "app-Fortnite2@0a1b.service"))) == L.Crash(0)
    # The unit is the one of the desktop icon that opened the launcher: the launcher runs in it too, and without the icon the game runs in another one.
    for own in ("epic_games_laun", "epic-games-laun", "WebKitWebProces"):
        assert L.crash_of(e, journal((9, 11, "app-Fortnite@0a1b.service", T0 + 5, own))) == L.Crash(0), own
    assert L.crash_of(e, journal((9, 11, "app-com.epicgames.launcher@0a1b.service", T0 + 5, "FortniteClient-"))).signal == 11
    assert L.crash_of(e, journal((9, 11, "app-org.kde.konsole@0a1b.service", T0 + 5, "bash"), (9, 11, "app-steam-app5-1.scope", T0 + 5, "FortniteClient-"))) == L.Crash(0)
    # Every game but Fortnite has a row of digits as its name there, which is in no process's name: what crashed in the launcher's unit and is not the launcher was the game (E-760).
    e = L.Session("epic", "0a1b2c3d4e5f60718293a4b5c6d7e8f9", T0, T0 + 40)
    for unit in ("app-com.epicgames.launcher@0a1b.service", "app-EpicGamesLauncher@0a1b.service"):
        assert L.crash_of(e, journal((9, 11, unit, T0 + 39, "RocketLeague.ex"))) == L.Crash(11, 0.0, T0 + 39.0), unit
        assert L.crash_of(e, journal((9, 11, unit, T0 + 39, "epic_games_laun"), (9, 11, "app-steam-app5-1.scope", T0 + 39, "RocketLeague.ex"))) == L.Crash(0), unit


def test_a_journal_that_cannot_be_read_is_not_called_no_crash(pc):
    pc.game("1826330", "Proton EasyAntiCheat Runtime")
    pc.game("1568590", "Goose Goose Duck")
    pc.ran("1568590", lasted=9)
    for run in (journal(rc=127), journal(rc=1), lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError("journalctl")),
                lambda *a, **k: (_ for _ in ()).throw(subprocess.TimeoutExpired("journalctl", 1))):
        f, w, text = explained(pc, run)
        assert f.signal is None and w.summary.startswith("It left no error. ") and "couldn't read the system's list of crashes" in text
        assert "no crash" not in text


@pytest.mark.parametrize("app,name,lasted,code", [("289070", "Civilization VI", 90, 0), ("1938090", "Call of Duty", 3600, 0), ("1938090", "Call of Duty", 9, 143),
                                                  ("1938090", "Call of Duty", 9, 130), ("1568590", "Goose Goose Duck", 600, 0)])
def test_no_notice_for_a_game_that_was_simply_closed(pc, app, name, lasted, code):
    pc.game(app, name)
    pc.ran(app, lasted=lasted, code=code)
    w = explained(pc)[1]
    assert w.cause in ("normal", "stopped") and not w.save and not w.notify and not w.title


@pytest.mark.parametrize("app,name,code,must,notify", [
    ("289070", "Civilization VI", 5, "with an error (code 5) Start it again. If it keeps happening, check the game's files in Steam. If you closed it yourself, nothing's wrong.", True),
    ("1568590", "Goose Goose Duck", 9, "with an error (code 9) Start it again.", True),
    ("1568590", "Goose Goose Duck", 139, "with an error (code 139) That code usually means a crash. Start it again.", True),
    ("1568590", "Goose Goose Duck", 245, "with an error (code 245) Start it again.", True),             # not read as "signal 11": nobody has shown that Proton counts so
    ("1568590", "Goose Goose Duck", 127, "couldn't start A file that it needs is most likely missing or damaged, or Proton isn't installed. Start it again.", True)])
def test_an_end_with_an_error_code_is_likely_a_crash(pc, app, name, code, must, notify):
    pc.game("1826330", "Proton EasyAntiCheat Runtime")
    pc.game(app, name)
    pc.ran(app, lasted=9, code=code)
    _f, w, text = explained(pc)
    assert (w.cause, w.source, w.notify) == ("error", "recorded", notify) and must in f"{w.title} {w.summary}"
    assert ("Windows games can crash without leaving a record." in text) is (code != 127) and text.count(f"code {code}") == 1


def test_a_likely_reason_after_minutes_is_saved_without_a_notice(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090", lasted=200)
    w = explained(pc)[1]
    assert w.cause == "windows" and w.save and not w.notify


def test_a_game_that_may_have_been_closed_by_hand_is_told_so(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090", lasted=200)
    assert explained(pc)[1].summary.endswith("If you closed it yourself, ignore this.")


def test_a_game_with_an_anti_cheat_that_goes_at_once_and_says_nothing(pc):
    pc.game("1826330", "Proton EasyAntiCheat Runtime")
    pc.game("1568590", "Goose Goose Duck")
    pc.ran("1568590", lasted=12)
    _f, w, text = explained(pc)
    assert (w.cause, w.source) == ("unknown", "unknown") and w.title == "Goose Goose Duck closed after 12 seconds without saying why"
    assert "TGOS doesn't know" not in text and "Start it again and watch for a message" in w.summary


def test_an_unlisted_game_is_known_by_the_anti_cheat_in_its_folder(pc):
    folder = pc.game("4242424", "New Game", "EasyAntiCheat/EasyAntiCheat_EOS_Setup.exe")
    assert L.shipped_anti_cheats(folder) == ["easy-anti-cheat"]
    pc.ran("4242424", lasted=9)
    f, w, text = explained(pc)
    assert w.cause == "unknown" and w.notify and W.anti_cheats(f) == ["Easy Anti-Cheat"] and "Easy Anti-Cheat left no message for this start." in text


@pytest.mark.parametrize("name, code, signal", [("EAAntiCheat.GameServiceLauncher.exe", 0, 0), ("__Installer/EAAntiCheat/EAAntiCheat.Installer.exe", 1, 0),
                                                ("EAAntiCheat.GameServiceLauncher.dll", 0, 11)])
def test_an_unlisted_game_with_eas_javelin_needs_windows(pc, name, code, signal):
    """KI-577: the files say it, and Javelin has no Linux version for any game."""
    pc.game("4242424", "New Game", name)
    pc.ran("4242424", lasted=14, code=code)
    f, w, text = explained(pc, journal((5001, signal, "")) if signal else None)
    assert W.anti_cheats(f) == ["Javelin"] and "only runs on Windows" in text and "Try another Proton version" not in text and "not like a failed security check" not in text
    assert (w.cause, w.notify) == ("crash" if signal else "windows", True) and "TGOS's list of games" not in text
    assert signal or "The reason is in its own files: they bring EA's anti-cheat, Javelin." in text and W.OWN_BOX["javelin"] in text


def test_javelins_files_do_not_win_over_the_list(pc):
    """What the list says about a title was looked up; files can be left over in a game that no longer uses them."""
    apex = pc.game("377160", "Fallout 4", "EAAntiCheat.GameServiceLauncher.exe")
    assert "Javelin, only runs on Windows" in (pc.ran("377160", lasted=14), explained(pc))[1][2]                # no word about it in the list
    elden = pc.game("1245620", "ELDEN RING", "EAAntiCheat.GameServiceLauncher.exe")
    assert L.shipped_anti_cheats(apex) == L.shipped_anti_cheats(elden) == ["javelin"]
    pc.ran("1245620", start=T0 + 4000, lasted=14)
    f, w, text = explained(pc)
    assert not W.by_its_files(f) and w.cause != "windows" and "only runs on Windows" not in text


def test_a_log_of_easy_anti_cheat_shows_that_a_game_still_has_it(pc):
    """KI-577: its log is as good a sign as its files."""
    finals = str(next(e for e in ENTRIES if e["id"] == "the-finals")["steam_appid"])
    pc.game(finals, "THE FINALS")
    pc.ran(finals, lasted=9, code=1)
    assert explained(pc)[1].cause != "runtime"
    pc.eac(finals, code=206, words="Launcher missing.")
    w = explained(pc)[1]
    assert w.cause == "runtime" and "Proton EasyAntiCheat Runtime" in w.summary


def test_no_other_anti_cheat_in_an_unlisted_games_folder_means_windows_only(pc):
    pc.game("4242424", "New Game", "BattlEye/BEService.exe", "GameGuard/x", "AntiCheatExpert/x")
    pc.ran("4242424", lasted=14)
    assert "Windows" not in explained(pc)[1].summary


def test_the_proton_version_that_valve_chose_is_named(pc):
    """KI-577: THE FINALS and The Crew Motorfest, by the game list's field `proton`."""
    chosen = [e for e in ENTRIES if e.get("proton")]
    assert len(chosen) >= 2
    for e in chosen:
        pc.game(str(e["steam_appid"]), e["title"])
        pc.ran(str(e["steam_appid"]), lasted=9)
        text = explained(pc)[2]
        assert f"Still no luck? Pick {e['proton']['use']}, the version that Valve chose for this game: in Steam, open the game's Properties > Compatibility." in text and "Try another" not in text


@pytest.mark.parametrize("ran, named", [
    ("/x/common/Proton - Experimental", False), ("'/x/common/Proton - Experimental'", False), ("/x/common/Proton 10.0", True), ("/x/common/Proton Hotfix", True), ("/x/compatibilitytools.d/GE-Proton10-4", True)])
def test_the_proton_version_that_the_game_ran_with_is_not_advised(pc, ran, named):
    """KI-578: for some of these games Steam takes Valve's choice by itself."""
    e = next(e for e in ENTRIES if e["id"] == "the-crew-motorfest")
    pc.game(str(e["steam_appid"]), e["title"])
    pc.ran(str(e["steam_appid"]), lasted=9, proton=ran)
    f, _w, text = explained(pc)
    assert f.session.proton and ("Pick Proton Experimental, the version that Valve chose" in text) is named and ("Try another Proton version" in text) is not named
    assert G.same_proton("Proton 11.0-3", "Proton 11.0") and G.same_proton("Proton 9.0-4", "Proton 9.0 (Beta)") and not G.same_proton("Proton 11.0-3", "Proton 10.0") and not G.same_proton("", "")


@pytest.mark.parametrize("app", ["730", "570", "440", "550"])
@pytest.mark.parametrize("proton, code", [(False, 127), (False, 126), (False, 1), (True, 127), (True, 1), (True, 0)])
def test_a_game_with_a_linux_version_is_not_sent_to_proton(pc, app, proton, code):
    """KI-578: Counter-Strike 2 through Proton may cost the account (Bazzite's handbook), and the list knows that these games run on Linux by themselves. Whoever plays another one through Proton does that
    on purpose, and no source says that it is wrong: after a normal end, an error or a full memory the only answer was "Start its Linux version instead"."""
    pc.game(app, "Game V")
    pc.ran(app, lasted=2, code=code, proton=proton)
    f, w, text = explained(pc)
    another = re.search("(?i)(pick|choose|install|try) (a|another|one).{0,20}Proton", text)
    assert f.session.native and w.title and "Legacy Runtime" not in text and bool(another) is (proton and app != "730") and w.todo.count(W.NATIVE) == int(proton)
    if proton and app != "730":
        assert "tart it again" in text and "game's files" in text and "Linux version" not in w.summary and w.todo[-1] == W.NATIVE
    elif proton:                                                    # the first thing it says must not be what can cost the account
        assert CS2_BAN in w.summary and not w.todo.count(CS2_BAN)
        assert "tart it again" not in text and "game's files" not in text and "closed it yourself" not in text and "ignore this" not in text
    else:
        assert CS2_BAN not in text


def test_a_linux_game_that_ran_through_proton_gets_the_answer_that_fits(pc):
    """Its Linux version changes nothing about a full memory, and after an evening that ended in order there is nothing to say of it."""
    w, _text = told_of("251570", lasted=7000)
    f = W.Facts(L.Session("steam", "251570", T0, T0 + 7000, exit_code=0, proton=True, native=True), "7 Days to Die", [e for e in ENTRIES if e.get("steam_appid") == 251570], [], checks=a_pc())
    assert w.cause == "normal" and "Linux version" not in W.in_a_line(f, w)
    for cause, facts in (("memory", {"memory": W.Full(T0 + 590, "", 0, True), "code": 137}), ("desktop", {"desktop": "Xwayland", "desktop_at": T0 + 598, "code": 1}), ("wake", {"woke": T0 + 590, "code": 1}),
                         ("vram", {"card_full": T0 + 590, "code": 1}), ("graphics", {"graphics": hung(599, "game.exe"), "code": 1})):
        w, text = told_of("251570", lasted=600, **facts)
        assert w.cause == cause and "Linux version" not in text, text
    w, text = told_of("251570", lasted=2400, code=1)
    assert w.cause == "error" and "Start it again. If it keeps happening, check the game's files in Steam." in w.summary and w.todo[-1] == W.NATIVE
    w, text = told_of("251570", lasted=3, code=1, folder_of="another account on this PC")
    assert w.cause == "account" and w.todo[-1] == W.NATIVE                                       # which needs no such folder


CS2_BAN = "Play its Linux version: with Proton, Valve's anti-cheat may ban the account."
IF_PROTON = "If it ran through Proton, play its Linux version: with Proton, Valve's anti-cheat may ban the account."


@pytest.mark.parametrize("cause, facts", [
    ("desktop", {"desktop": "Xwayland", "desktop_at": T0 + 598, "code": 1, "lasted": 600}), ("error", {"folder_of": "another account on this PC", "code": 1, "lasted": 3}), ("drive", {"drive_gone": True, "code": 1}),
    ("memory", {"memory": W.Full(T0 + 590, "firefox", 0, False), "code": 1, "lasted": 600}), ("memory", {"memory": W.Full(T0 + 590, "", 0, True), "code": 137, "lasted": 600}), ("crash", {"crash": 11, "lasted": 600}),
    ("crash", {"crash": 11, "lasted": 5}), ("crash", {"crash": 11, "lasted": 600, "leaving": True}), ("crash", {"crash": 11, "around_it": "gamescope"}), ("error", {"code": 1, "lasted": 40}), ("error", {"code": 127, "lasted": 1}),
    ("unknown", {"code": 0, "lasted": 40}), ("unknown", {"code": 0, "lasted": 200, "crashed_before": T0 + 190}), ("wake", {"woke": T0 + 590, "code": 1, "lasted": 600}), ("normal", {"code": 0, "lasted": 70}), ("normal", {"code": 0, "lasted": 7000}),
    ("vram", {"card_full": T0 + 590, "code": 1, "lasted": 600}), ("graphics", {"graphics": "gone", "code": 1, "lasted": 600}), ("error", {"code": 127, "lasted": 1, "wrapped": True}), ("error", {"code": 1, "lasted": 1, "wrapped": True})])
def test_whatever_ended_counter_strike_2_through_proton_its_linux_version_is_the_answer(cause, facts):
    """KI-578: four causes, and the plain line about a normal end, sent the player back into Proton, and "If you closed it yourself, ignore this" made light of what can cost the account."""
    cs2 = next(e for e in ENTRIES if e["id"] == "counter-strike-2")
    code, lasted, wrapped = facts.pop("code", None), facts.pop("lasted", 30), facts.pop("wrapped", False)
    s = L.Session("steam", "730", T0, T0 + lasted, exit_code=code, native=True, proton=True, wrapped=wrapped)
    if facts.get("graphics"):
        facts["graphics"] = hung(5000, "cs2.exe", at=T0 + 590, failed=True)
    f = W.Facts(s, "Counter-Strike 2", [cs2], [], checks=a_pc(), known=[CS2_BAN], **{"signal": facts.pop("crash", 0), **facts})
    w = W.explain(f)
    said = f"{w.title} {w.summary} {' '.join(w.todo)}" if w.title else W.in_a_line(f, w)
    assert w.cause == cause and said.count(CS2_BAN) == 1 and (CS2_BAN in w.summary or not w.title), said
    assert not re.search(r"(?i)\bstart (it|the game)( again)?\b|closed it yourself|didn't close it|just closing|folder of your own|a Steam library of its own|Proton version", said), said
    assert not w.title or w.summary.index(CS2_BAN) + len(CS2_BAN + " Click to see more.") <= W.LONGEST_BODY, w.summary                      # a notice shows no more
    assert ("If its Linux version closes too, take out its launch options" in said) is wrapped
    first = {"graphics": "Restart the PC before you play again.", "drive": "Plug it in again, or restart the PC if it's a built-in drive. Then restart Steam."}.get(cause)
    assert not first or w.summary.index(first) < w.summary.index(CS2_BAN), w.summary                # nothing starts before that
    assert "nothing you need to do" not in said


def test_a_crash_of_wines_own_server_shows_that_proton_ran(pc):
    """Without Steam's own log it is only a guess, by the folder that Proton left, and the text named another Proton version for Counter-Strike 2."""
    pc.game("730", "Counter-Strike 2")
    (pc.root / "steamapps/compatdata/730/pfx").mkdir(parents=True)
    crash = lambda comm: explained(pc, journal((9, 11, "app-steam-app730-77.scope", T0 + 299, comm)), s=L.Session("steam", "730", T0, T0 + 300, by_system=True))      # noqa: E731
    got, w, text = crash("wineserver")
    assert got.session.proton and CS2_BAN in w.summary and "Proton version" not in text and w.todo[0] == W.NATIVE
    got, w, text = crash("cs2")
    assert got.session.guessed and "Proton version" not in text


def test_a_windows_game_added_by_hand_is_not_to_be_opened_without_steam(pc):
    """Proton has made a folder for it, so it is most likely a Windows program, also where Steam's own log says nothing of the start."""
    app = "3000000001"
    crash = lambda: explained(pc, journal((9, 11, f"app-steam-app{app}-77.scope", T0 + 299, "MyGame")), s=L.Session("steam", app, T0, T0 + 300, by_system=True))[2]      # noqa: E731
    assert "open it without Steam and watch for a message" in crash()
    (pc.root / f"steamapps/compatdata/{app}/pfx").mkdir(parents=True)
    assert "without Steam" not in crash() and "install the game again" in crash()


def told_of(app, code=0, lasted=30, launcher="steam", signal=0, session=(), **facts):
    """(explanation, all its text) of a start with these facts, on a PC in order."""
    own = [e for e in ENTRIES if str(e.get("steam_appid")) == app or e["id"] == app]
    s = L.Session(launcher, app, T0, T0 + lasted, exit_code=code, proton=True, native=bool(own) and all(e.get("profile") == "native-linux" for e in own), **dict(session))
    f = W.Facts(s, "Game X", own, facts.pop("shipped", []), checks=a_pc(), signal=signal, known=list(dict.fromkeys(x for e in own for x in G.when_it_closes(e, launcher))), **facts)
    w = W.explain(f)
    return w, "\n".join([w.title, w.summary, *w.todo, *(W.details(f, w) if w.title else [])])


@pytest.mark.parametrize("ended", [{"code": 0xC0000005}, {"code": 0xC0000005 - 2 ** 32}, {"session": {"signal": 11}, "code": None}, {"signal": 11}])
def test_a_crash_that_epics_launcher_recorded_is_not_a_missing_helper(ended):
    """The two came together only here: from the app store's launcher, without Epic's helper, every crash was "a part of its anti-cheat is missing", and the report did not name the crash."""
    w, text = told_of("fortnite", lasted=200, launcher="epic", no_helper=True, **ended)
    assert w.cause == "crash" and "recorded the crash" in text and "Performance Mode" in text and "install-eac-helper" in " ".join(w.todo)


def test_a_recorded_crash_stands_in_every_report():
    w, text = told_of("fortnite", code=0xC0000005, launcher="epic", said=[L.Said("Easy Anti-Cheat", False, "Unexpected error.", 206)])
    assert w.cause != "crash" and text.count("0xC0000005") == 1
    w, text = told_of("fortnite", code=0xC0000005, launcher="epic", graphics=hung(2, "game.exe"))
    assert w.cause == "graphics" and text.count("0xC0000005") == 1
    w, text = told_of("fortnite", signal=11, launcher="epic", graphics=hung(2, "game.exe"))
    assert w.cause == "graphics" and text.count("signal 11") == 1


def test_what_easy_anti_cheat_wrote_in_other_words_does_not_mean_that_something_is_missing():
    unclear = {"eac_wrote": True, "eac_unclear": True}
    for app, more in (("fortnite", {"launcher": "epic", "no_helper": True}), ("2183900", {"missing_runtime": "Proton EasyAntiCheat Runtime"})):
        assert told_of(app, code=1, **more)[0].cause == "runtime" and told_of(app, code=1, **more, **unclear)[0].cause == "error", app
    assert told_of("377160", code=1, folder_of="root")[0].cause == "account" and told_of("377160", code=1, folder_of="root", eac_wrote=True)[0].cause == "error"         # Wine had started it


@pytest.mark.parametrize("facts", [{"desktop": "Xwayland", "desktop_at": T0 + 29.0}, {"drive_gone": True}])
def test_a_game_that_needs_windows_is_not_to_be_started_again(facts):
    w, text = told_of("4242424", code=1, shipped=["javelin"], **facts)
    assert w.cause in ("desktop", "drive") and "The game doesn't support Linux anyway. Its anti-cheat, Javelin, only runs on Windows." in w.summary and "tart the game" not in text and W.ONLY_WINDOWS in w.summary
    w, text = told_of("4242424", code=1, **facts)
    assert "start the game" in w.summary and "Windows" not in w.summary


def test_a_note_of_the_list_stands_only_where_it_can_apply():
    mission = "Players report that it crashes during missions"
    assert mission in told_of("2183900", signal=11, lasted=400)[1] and mission not in told_of("2183900", signal=11, lasted=4)[1]
    assert "Performance Mode" in told_of("fortnite", launcher="epic", lasted=40)[1] and "Performance Mode" not in told_of("fortnite", launcher="epic", lasted=40, shut=T0 + 30.0)[1]


def test_a_windows_folder_alone_does_not_say_which_version_ran(pc):
    """Steam's log can lack the start or its command. A folder of Proton's can be left over from an earlier try."""
    for app, name in (("4242424", "New Game"), ("730", "Counter-Strike 2"), ("1245620", "ELDEN RING")):
        pc.game(app, name)
        (pc.root / f"steamapps/compatdata/{app}/pfx").mkdir(parents=True)
        s = L.Session("steam", app, T0, T0 + 20, by_system=True)
        f = W.gather(s, pc.home, ENTRIES, a_pc(), journal())
        text = " ".join([W.explain(f).summary, *W.explain(f).todo, *W.details(f, W.explain(f))])
        assert (s.proton, s.guessed) == ((True, False) if app == "1245620" else (False, True)), app
        assert ("Try another Proton version" in text, "If it runs through Proton, try another version: in Steam" in text, "Windows games can crash" in text) == (app == "1245620", app == "4242424", app != "730"), text
        assert CS2_BAN not in text and (IF_PROTON in text) is (app == "730") and "Legacy Runtime" not in text
        assert not W._not_there(f, False) or app == "1245620"


def test_a_log_of_easy_anti_cheat_in_the_windows_folder_shows_that_proton_ran(pc):
    """"No setting on this PC changes that. To play it, use Windows", for a game that has a Linux version: only its Windows version writes there."""
    pc.game("251570", "7 Days to Die")
    pc.eac("251570", code=204, words="No anti-cheat module has been found for this game and platform.")
    s = L.Session("steam", "251570", T0, T0 + 20, by_system=True)
    f = W.gather(s, pc.home, ENTRIES, a_pc(), journal())
    w = W.explain(f)
    assert (s.proton, s.guessed) == (True, False) and w.cause == "refused" and w.summary.endswith("Start its Linux version instead.") and "Windows." not in w.summary, w.summary


def test_a_drive_that_is_called_proton_is_not_proton(pc):
    """The Linux version of Counter-Strike 2, from /var/mnt/proton-games: "with Proton, Valve's anti-cheat may ban the account"."""
    session = lambda command: L.SteamLog().feed(f"[{stamp(T0)}] AppID 730 adding PID 5 as a tracked process {command}")      # noqa: E731
    for where, ran in (("/mnt/proton-games/common/Game/game.sh", False), ("/mnt/my/proton games/common/Game/game.sh", False), ("/mnt/x/proton/common/run.sh", False)):
        log = L.SteamLog()
        log.feed(f"[{stamp(T0)}] AppID 730 adding PID 5 as a tracked process {(NATIVE_GAME % 730).replace('/x/common/Game/game.sh', where)}")
        assert log.running["730"].proton is ran and not log.running["730"].ran_proton, where
    for where, name in (("/x/common/Proton 11.0/proton", "Proton 11.0"), ("'/x/common/Proton - Experimental'/proton", "Proton - Experimental"), ("/mnt/proton-games/common/Proton 9.0 (Beta)/proton", "Proton 9.0 (Beta)"),
                        (f"/x/{'long' * 30}/proton", "")):
        log = L.SteamLog()
        log.feed(f"[{stamp(T0)}] AppID 5 adding PID 5 as a tracked process {(GAME % 5).replace('/x/common/Proton 11.0/proton', where)}")
        assert log.running["5"].proton and log.running["5"].ran_proton == name, where


def test_the_help_page_names_both_tools_of_steam():
    page = (REPO / "docs/when-something-goes-wrong.md").read_text(encoding="utf-8")
    row, = [x for x in page.splitlines() if x.startswith('| "a part of its anti-cheat is missing"')]
    assert all(f'"{tool}"' in row for _app, tool in W.RUNTIMES.values())


@pytest.mark.parametrize("code", [204, 206, 210, 505, 301, 99])
def test_easy_anti_cheats_words_about_the_windows_version_of_a_linux_game(code):
    """"To play it, use Windows. Start its Linux version instead." """
    w, text = told_of("251570", code=1, said=[L.Said("Easy Anti-Cheat", False, "Some words.", code)])
    none, both = code in (204, 206), f"{w.summary} {' '.join(w.todo)}"
    assert w.cause == "refused" and w.summary.endswith("Start its Linux version instead.") is none and w.todo.count(W.NATIVE) == (code != 505), text          # its server is the same one
    assert not re.search("(?i)windows\\.|linux support|no setting|small window", both) and ("tart the game" in w.summary) is not none, text


def test_the_advice_about_gamescope_stays_for_a_linux_game_that_ran_through_proton():
    for app, native in (("730", True), ("251570", False), ("377160", False)):
        w, text = told_of(app, signal=6, around_it="gamescope")
        assert text.count("Properties > General and look at its launch options") == 1 and (W.NATIVE in w.todo) is native, text


def test_a_linux_version_that_ran_through_proton_is_named_after_every_end(pc, monkeypatch):
    monkeypatch.setattr(W.graphics, "can_read", lambda: True)
    pc.game("730", "Counter-Strike 2")
    for i, (kernel, cause, k) in enumerate((([(260, "NVRM: Xid (PCI:0000:01:00): 109, pid=5001, name=cs2.exe, Ch 0000001e")], "graphics", {}), ([(290, "PM: suspend exit")], "wake", {"code": 1}))):
        pc.ran("730", start=T0 + i * 4000, lasted=300, **k)
        w = explained(pc, journal(kernel=[(T0 + i * 4000 + at, line) for at, line in kernel]))[1]
        assert w.cause == cause and CS2_BAN in w.summary and "tart it again" not in w.summary and w.todo[0] == W.NATIVE, w


def test_a_note_about_long_play_is_not_the_answer_to_a_game_that_could_not_start(pc):
    pc.game("2183900", "Space Marine 2")
    pc.ran("2183900", lasted=1, code=127)
    assert "missions" not in explained(pc)[2]
    pc.ran("2183900", start=T0 + 5000, lasted=200, code=1)
    assert explained(pc)[1].todo[0].startswith("Players report that it crashes during missions")


def test_another_game_made_for_linux_gets_steams_old_runtime_first(pc):
    """KI-578: as Bazzite's handbook has it, and the Windows version only after that."""
    pc.game("4242424", "New Game")
    pc.ran("4242424", lasted=1, code=127, proton=False)
    text = explained(pc)[2]
    assert 0 < text.index("pick the Legacy Runtime") < text.index("pick a Proton version there: it runs the game's Windows version")


@pytest.mark.parametrize("line", ["109, pid=5001, name=FortniteClient-Win64-Shipping.exe, Ch 0000001e, errorString CTX SWITCH TIMEOUT, Info 0x2c014", "13, pid=5001, name=FortniteClient-Win64-Shipping.exe, Graphics Exception"])
def test_fortnites_performance_mode_is_named_when_the_card_stops(pc, monkeypatch, line):
    """KI-578: Epic knows of it and has a way around it, so "you don't need to fix anything" is wrong for this game."""
    monkeypatch.setattr(W.graphics, "can_read", lambda: True)
    pc.epic_ran(lasted=300)
    stop = [(T0 + 260, f"NVRM: Xid (PCI:0000:01:00): {line}")]
    f, w, text = explained(pc, journal(kernel=stop))
    assert w.cause == "graphics" and w.todo[0].startswith("Epic is looking into crashes and freezes of Performance Mode on Linux") and "need to fix" not in text and "tournaments" not in text
    pc.game("4242424", "New Game")
    pc.ran("4242424", start=T0 + 4000, lasted=300)
    w = explained(pc, journal(kernel=[(T0 + 4260, stop[0][1])]))[1]
    assert w.cause == "graphics" and "you don't need to fix anything" in w.summary and "Epic" not in " ".join(w.todo)


@pytest.mark.parametrize("more", ["", " exit_code=1"])
def test_epics_launcher_from_the_app_store_needs_the_helper(pc, monkeypatch, tmp_path, more):
    """KI-578: in a Flatpak it cannot bring Easy Anti-Cheat's service itself (Epic's player guide). The AppImage does."""
    service = tmp_path / "easyanticheat_eos.service"
    monkeypatch.setattr(W, "EAC_SERVICE", [service])
    pc.epic_ran(lasted=6, more=more)
    assert "install-eac-helper" not in explained(pc)[2]
    pc.epic = pc.home / L.EPIC_HOMES[1]
    pc.epic_ran(start=T0 + 100, lasted=6, more=more)
    f, w, text = explained(pc)
    assert f.session.flatpak and (w.cause, w.notify) == ("runtime", True) and "`ujust install-eac-helper`" in w.summary and "install the game again" not in text
    service.write_text("")
    assert "install-eac-helper" not in explained(pc)[2]
    service.unlink()
    pc.epic_ran(start=T0 + 200, lasted=6, failing="SecureBoot")
    assert explained(pc)[1].cause == "not_ready"                                                               # first what Easy Anti-Cheat refuses for certain
    own = example("x", "Fortnite", EPIC, launcher="epic", code=None, lasted=6, flatpak=True, no_helper=True, checks=a_pc(secure_boot=False))
    assert "its anti-cheat needs Secure Boot" in own and "install-eac-helper" not in own                       # ... also by TGOS's own checks
    for app, space, title in (("0a1b", "sundrop", "it doesn't support Linux"), ("Sugar", "9773aa1aa54f4f7b80e44bef04986cea", "")):       # FOR HONOR is blocked, Rocket League runs through Proton
        pc.epic_ran(start=T0 + 400 + len(app), lasted=6, app=app, space=space)
        assert "install-eac-helper" not in explained(pc)[2] and title in explained(pc)[1].title
    pc.epic_ran(start=T0 + 1000, lasted=3000, more=more)
    assert "install-eac-helper" not in explained(pc)[2]                                                        # it ran: it had what it needs
    let_in = example("x", "Fortnite", EPIC, launcher="epic", lasted=30, code=1, flatpak=True, no_helper=True, said=[L.Said("Easy Anti-Cheat", True, "loaded", 301)])
    assert "had already let it start" in let_in and "install-eac-helper" not in let_in


def test_the_service_is_looked_for_where_epics_installer_puts_it():
    """The lab's record has the path (E-031)."""
    lab = (REPO / "evidence/M7/eac/eac-service-tgos-iso.txt").read_text(encoding="utf-8", errors="replace")
    assert str(W.EAC_SERVICE[0]) == "/usr/lib/systemd/system/easyanticheat_eos.service" and str(W.EAC_SERVICE[0]) in lab


@pytest.mark.parametrize("uid, whose", [(1, "another account on this PC"), (0, "root"), (54321987, "an account that this PC doesn't have")])
def test_a_windows_folder_of_another_account_is_named(pc, monkeypatch, uid, whose):
    """KI-578: Wine starts nothing from it ("wineserver: ... is not owned by you"). It happens where two accounts share a library."""
    pc.game("377160", "Fallout 4")
    prefix = pc.root / "steamapps/compatdata/377160/pfx"
    prefix.mkdir(parents=True)
    pc.ran("377160", lasted=3, code=1)
    assert explained(pc)[1].cause == "error"
    monkeypatch.setattr(W.os, "getuid", lambda: 4711)
    real = Path.stat
    monkeypatch.setattr(Path, "stat", lambda p, **k: types.SimpleNamespace(st_uid=uid, st_mode=real(p, **k).st_mode) if p == prefix else real(p, **k))
    _f, w, text = explained(pc)
    assert (w.cause, w.notify) == ("account", True) and f"belongs to {whose}" in w.summary and "Verify integrity" not in text and "Proton version" not in text
    assert ("ujust check-game-drives" in text) is (uid != 1)
    with monkeypatch.context() as here:
        here.setattr(W.gamelogs, "eac_said", lambda *_a, **_k: L.Said("Easy Anti-Cheat", False, "Unexpected error. (#1)", 210))
        assert explained(pc)[1].cause == "refused"                                         # an anti-cheat wrote a log for this start, so Wine did start it
    for i, (lasted, code) in enumerate(((3000, 1), (290, 1), (290, 0), (30, 0), (1, 127), (3, 143))):          # it did start, or not even Wine did, or the player stopped it
        pc.ran("377160", start=T0 + 5000 * (i + 1), lasted=lasted, code=code)
        assert explained(pc)[1].cause != "account", (lasted, code)
    pc.ran("377160", start=T0 + 50000, lasted=3, code=1, proton=False)                                         # its Linux version needs no such folder
    assert explained(pc)[1].cause == "error"
    # what is certain comes first
    account = {"code": 1, "lasted": 3, "folder_of": "root"}
    assert "belongs to root" in example("x", "Game X", [], **account)
    for more, says in (({"crash": 11}, "crashed"), ({"graphics": hung(2, "game.exe")}, "graphics card"), ({"entries": [entry(anti_cheat=["javelin"], profile=None, status="blocked_proprietary_os_dependency")]}, "it doesn't support Linux")):
        text = example("x", "Game X", more.pop("entries", []), **account | more)
        assert says in text and "belongs to root" not in text, text
    assert "belongs to root" in example("x", "Game X", [], missing_runtime="Proton BattlEye Runtime", **account)          # Wine comes before every anti-cheat


def test_a_windows_folder_in_another_place_is_not_blamed(pc, monkeypatch):
    """The second account's way out is a folder of its own (STEAM_COMPAT_DATA_PATH). The one in the library still belongs to the first, and this start didn't use it."""
    pc.game("377160", "Fallout 4")
    (pc.root / "steamapps/compatdata/377160/pfx").mkdir(parents=True)
    monkeypatch.setattr(W.os, "getuid", lambda: 4711)
    for command, cause in (("", "account"), ("STEAM_COMPAT_DATA_PATH=/home/me/mine ", "error")):
        monkeypatch.setitem(globals(), "GAME", GAME if not command else GAME.replace('"/x', f'"{command}/x', 1))
        pc.ran("377160", start=T0 + 5000 * bool(command), lasted=3, code=1)
        f, w, _text = explained(pc)
        assert w.cause == cause and f.session.proton, w


def test_a_copy_that_is_reported_as_broken_is_said_after_every_end():
    """Dead by Daylight from Epic's store: the page Games knew that its copy was reported as broken, and the report said to install it again. Ten seconds are too short for the other notes, not for this one."""
    for lasted in (4, 30):
        for launcher in ("epic", "steam"):
            w, text = told_of("dead-by-daylight" if launcher == "epic" else "381210", code=1, lasted=lasted, launcher=launcher)
            assert w.cause == "error" and ("In September 2024, the copy from the Epic Games Store was reported as broken on Linux. Play the Steam copy." == w.todo[0]) is (launcher == "epic"), text
    assert "Performance Mode" not in told_of("fortnite", launcher="epic", lasted=4, code=1)[1]


def test_the_folder_of_another_library_is_not_blamed(pc, monkeypatch, tmp_path):
    """The player did what the notice says: the game now lies in a library of their own, and the other account's folder is still in the shared one."""
    mine = tmp_path / "mine"
    (pc.root / "steamapps/compatdata/377160/pfx").mkdir(parents=True)
    (mine / "steamapps/common/Fallout 4").mkdir(parents=True)
    (mine / "steamapps/appmanifest_377160.acf").write_text('"AppState"\n{\n"appid" "377160"\n"name" "Fallout 4"\n"StateFlags" "4"\n"installdir" "Fallout 4"\n}\n')
    (pc.root / "steamapps/libraryfolders.vdf").write_text(f'"libraryfolders"\n{{\n"0" {{ "path" "{pc.root}" }}\n"1" {{ "path" "{mine}" }}\n}}\n')
    monkeypatch.setattr(W, "whose", lambda p: "another account on this PC" if str(p).startswith(str(pc.root)) else "")
    pc.ran("377160", lasted=30, code=1)
    assert L.installed(pc.home, "377160").prefix == pc.root / "steamapps/compatdata/377160/pfx" and explained(pc)[1].cause == "error"      # not started there yet
    (mine / "steamapps/compatdata/377160/pfx").mkdir(parents=True)
    assert L.installed(pc.home, "377160").prefix == mine / "steamapps/compatdata/377160/pfx" and explained(pc)[1].cause == "error"


def test_a_windows_folder_that_is_closed_to_this_person(pc, monkeypatch):
    """Another account's folder with the mode 700 stopped the whole explanation with an error (Python 3.13)."""
    pc.game("377160", "Fallout 4")
    outer = pc.root / "steamapps/compatdata/377160"
    outer.mkdir(parents=True)
    pc.ran("377160", lasted=3, code=1)
    real = Path.stat

    def stat(p, **k):
        if p == outer / "pfx":
            raise PermissionError(13, "Permission denied")
        return types.SimpleNamespace(st_uid=1, st_mode=0o40700) if p == outer else real(p, **k)
    monkeypatch.setattr(Path, "stat", stat)
    monkeypatch.setattr(W.os, "getuid", lambda: 4711)
    w = explained(pc)[1]
    assert w.cause == "account" and "another account on this PC" in w.summary and W.TWO_ACCOUNTS in w.todo[0]
    monkeypatch.setattr(W, "NOBODY", 1)
    assert "an account that this PC doesn't have" in explained(pc)[1].summary


def test_a_missing_runtime_of_steam_is_named(pc):
    battleye = next(e for e in ENTRIES if e.get("profile") == "proton-runtime" and e.get("anti_cheat") == ["battleye"] and G.advice(e).kind == "open")
    folder = pc.game(str(battleye["steam_appid"]), "Game B")
    pc.ran(str(battleye["steam_appid"]), lasted=9)
    assert explained(pc)[1].cause == "unknown"                              # nothing in its folder says that it still has BattlEye (KI-577)
    (folder / "BattlEye").mkdir()
    w = explained(pc)[1]
    assert w.cause == "runtime" and "Proton BattlEye Runtime" in w.summary
    pc.game("1161040", "Proton BattlEye Runtime")
    assert "Proton BattlEye Runtime" not in explained(pc)[2]


def test_a_missing_runtime_of_a_game_with_more_files_than_are_looked_at(pc, monkeypatch):
    """KI-577's rule asks for a sign that the game still has the anti-cheat. A look that stopped early is none that it has not."""
    listed = next(e for e in ENTRIES if e.get("profile") == "proton-runtime" and e.get("anti_cheat") == ["easy-anti-cheat"] and G.advice(e).kind == "open")
    app = str(listed["steam_appid"])
    pc.game(app, "Game B", *(f"bundle/{i}.dat" for i in range(60)), "launcher/a/b/EasyAntiCheat/x")       # deep: which folder a disk names first differs
    pc.ran(app, lasted=9)
    assert explained(pc)[1].cause == "runtime"
    monkeypatch.setattr(L, "MAX_NAMES", 50)
    assert L.look_for_anti_cheats(pc.root / "steamapps/common/Game B") == ([], False) and explained(pc)[1].cause == "runtime"
    # and the files count where the list no longer names the anti-cheat
    finals = next(e for e in ENTRIES if e["id"] == "the-finals")
    assert "easy-anti-cheat" not in finals["anti_cheat"]
    folder = pc.game(str(finals["steam_appid"]), "THE FINALS")
    pc.ran(str(finals["steam_appid"]), start=T0 + 4000, lasted=9)
    assert explained(pc)[1].cause != "runtime"
    (folder / "EasyAntiCheat").mkdir()
    assert explained(pc)[1].cause == "runtime"


def test_two_anti_cheats_in_a_folder_and_only_one_that_needs_windows(pc):
    pc.game("4242424", "New Game", "EAAntiCheat.GameServiceLauncher.exe", "EasyAntiCheat/x")
    pc.ran("4242424", lasted=9, code=1)
    text = explained(pc)[2]
    assert "Its anti-cheat, Javelin, only runs on Windows." in text and "Easy Anti-Cheat, only" not in text


# --- Epic's launcher ------------------------------------------------------------------------------------------------------------------------

def test_fortnite_that_easy_anti_cheats_requirements_keep_out(pc):
    pc.epic_ran(failing="SecureBoot, IommuDisabled")
    _f, w, text = explained(pc, checks=failing("SB-1", "IO-1"))
    assert (w.cause, w.source) == ("not_ready", "found") and w.summary.startswith(f"Secure Boot and the memory protection (IOMMU) aren't on. {W.LIKELY} You can turn them on yourself")
    assert "The game didn't say why it closed. Epic's launcher had checked this PC just before, and wrote: SecureBoot, IommuDisabled." in text
    assert SECRET not in text and SECRET not in w.summary


def test_fortnite_in_general_mode_says_restart(pc):
    pc.epic_ran(failing="Lockdown, KexecEnabled")
    w = explained(pc, checks=failing("K-3", "K-4", "PM-2", mode="general"))[1]
    assert (w.cause, w.source) == ("not_ready", "found") and w.title == "Fortnite closed after 14 seconds: TGOS is in General mode"
    assert w.summary == f"General mode switches off protections that Easy Anti-Cheat needs. {W.LIKELY} {W.MODE_FIX}" and w.todo == [W.MODE_FIX]
    pc.epic_ran(start=T0 + 100, failing="SecureBoot, Lockdown")          # a restart does not turn Secure Boot on
    w = explained(pc, checks=failing("SB-1", "K-3", "IO-1", "SB-2", mode="general", SB_1="Turn it on.", IO_1="Turn it on in the firmware setup.", SB_2="x"))[1]
    assert w.summary.endswith("A restart doesn't fix Secure Boot and the memory protection (IOMMU): read the steps.")
    assert w.todo[0] == W.MODE_FIX and len(w.todo) == 3 and w.todo[1].endswith(": Turn it on.") and w.todo[2].endswith("Turn it on in the firmware setup.")
    for fix, more in (("Restart into Protected Gaming Mode, the default start of TGOS.", False), ("Remove iommu=pt from the default boot entry.", True)):
        w = explained(pc, checks=failing("K-3", "IO-1", mode="general", IO_1=fix))[1]
        assert ("A restart doesn't fix the memory protection (IOMMU)" in w.summary) is more and len(w.todo) == 1 + more, fix


def fortnite_log(pc, line, at=T0 + 9, start=T0):
    p = pc.home / L.EPIC_HOMES[0] / "compat/compatdata/Fortnite/pfx/drive_c/users/steamuser/AppData/Local/FortniteGame/Saved/Logs/FortniteGame.log"
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(unreal(start, "LogInit: x") + unreal(start + 6, f"LogFortSystemConfigRequirements: Display: {line}"))
    os.utime(p, (at, at))


def test_what_epics_servers_answered_to_fortnite(pc):
    pc.epic_ran(lasted=900)
    fortnite_log(pc, "Sanction state updated: restriction inactive, 0 requirement(s), blocked from play: no")
    assert explained(pc)[1].cause == "normal"
    fortnite_log(pc, "Sanction state updated: restriction active, 2 requirement(s), blocked from play: yes")      # made up from the line above
    _f, w, text = explained(pc)
    assert (w.cause, w.source) == ("refused", "said") and w.title == "Fortnite: Epic's servers are blocking online play"
    assert w.summary.startswith("Fortnite's log says that 2 requirements are missing, but not which. Restart the PC and start the game again.") and "2 requirement(s), blocked from play: yes" in text
    pc.epic_ran(start=T0 + 2000, lasted=900, failing="SecureBoot")
    fortnite_log(pc, "Sanction state updated: restriction active, 1 requirement(s), blocked from play: yes", at=T0 + 2009, start=T0 + 2000)
    for checks, says in ((failing("SB-1"), f"Secure Boot isn't on. That's most likely why. {W.STEPS}"),
                         (W.Checks(list(ALL)), "Epic's launcher says that Secure Boot isn't on. That's most likely why. TGOS's own check of it passed, so restart the PC and start the game again.")):
        assert explained(pc, checks=checks)[1].summary == f"Fortnite's log says that 1 requirement is missing. {says}"           # no steps where there are none (review of E-760)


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
    f, w, text = explained(pc)
    assert f.said and f.said[0].ok and f.ready.failing == ["IommuDisabled"] and f.session.flatpak
    assert w.cause == "unknown"                                    # it was loaded, so what the launcher found did not keep it out
    assert f.signal == 0 and "Its launcher runs as a Flatpak" not in text                            # the system records a crash in a Flatpak like any other (E-810)
    assert L.crash_of(W.sessions(pc.home)[-1], journal((77, 11, "app-flatpak-com.epicgames.launcher-4242.scope", T0 + 5, "FortniteClient-"))).signal == 11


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


@pytest.fixture
def at_once(monkeypatch):
    """The watcher hands an end over in the look that finds it, not some seconds later."""
    monkeypatch.setattr(W, "SETTLE", 0)
    monkeypatch.setattr(W, "RELAUNCH", 0)


def test_the_watcher_tells_of_each_end_once_and_survives_a_new_log(pc, at_once):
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
    p = next((pc.epic / "logs").iterdir())
    whole = p.read_text()
    p.write_text(whole[:20])                                       # the first log that Epic's launcher ever wrote here
    w.look()
    with p.open("a") as f:
        f.write(whole[20:])
    w.look()
    assert seen[2:] == [("Fortnite", 3.0)]
    pc.epic_ran(start=now + 60, lasted=2, name="EpicGamesLauncher_2026-12-17_05-00-00.log")
    w.look()
    assert seen[3:] == [("Fortnite", 2.0)]


def test_a_game_that_runs_while_the_watcher_starts_is_seen(pc, at_once):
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
    assert [x[:12] for x in W.checks_section(c).lines] == ["\u2718 Failed: Se", "? Not clear:", "\u2714 Passed: Th", "Measured on "]              # in any time zone
    assert not W.read_checks(status(SB_1="pass"), "another").known
    for junk in (None, [], {}, {"meta": 1, "verdict": {}, "checks": []}, {"meta": {}, "verdict": {}, "checks": [1, {"id": 5}]}):
        assert not W.read_checks(junk, None).known
    assert W.checks_section(W.Checks()).lines == []


def test_every_counted_check_has_plain_words():
    from tgos.policy.checks import VERDICT_CHECKS
    assert set(W.PLAIN) == set(W.SHORT) == set(VERDICT_CHECKS)
    assert set(W.EPIC_NAMES.values()) <= set(W.PLAIN) and set(W.SWITCHES) <= set(W.PLAIN)


def test_a_game_from_before_this_start_of_the_pc_gets_no_checks(pc, monkeypatch, tmp_path):
    monkeypatch.undo()
    monkeypatch.setattr(W, "this_pcs_checks", lambda: (W.Checks(list(ALL)), "x"))
    up = tmp_path / "uptime"
    up.write_text("1000.00 5000.00\n")
    assert W._started_before(L.Session("steam", "5", time.time() - 5000), up) and not W._started_before(L.Session("steam", "5", time.time() - 500), up)
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    monkeypatch.setattr(W, "_started_before", lambda s: True)
    f, _w, p = W.look_into(W.sessions(pc.home)[-1], pc.home, ENTRIES, journal())
    assert not f.checks.known and p.sections[-1].lines[-1] == "The PC was restarted after that, so there are no security checks from then."


# --- the check of one start, the notice, the command ------------------------------------------------------------------------------------------

def test_one_check_saves_the_report_and_tells(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    told = []
    name = W.instance(W.sessions(pc.home)[-1])
    assert name == f"steam-1938090-{T0}"
    assert W.check(name, pc.home, ENTRIES, told.append, journal()) == 0
    assert [p.title for p in told] == ["Call of Duty closed after 14 seconds: it doesn't support Linux"]
    (saved,), bad = P.read_all(pc.home)
    assert bad == [] and saved.title == told[0].title and saved.kind == "game_quit" and Path(saved.text_file).read_text() == P.as_text(told[0])
    W.set_notices(pc.home, False)
    assert W.check(name, pc.home, ENTRIES, told.append, journal()) == 0 and len(told) == 1
    W.set_notices(pc.home, True)
    assert W.notices_on(pc.home)


def test_a_start_that_is_not_in_the_log_or_has_a_strange_name(pc, capsys):
    assert W.check("steam-5-1", pc.home, ENTRIES, None, journal()) == 1
    for bad in ("steam-5", "../x", "steam-5-1; x", "gog-5-1", "", "steam--1", "steam-5-1\n"):
        assert W.check(bad, pc.home, ENTRIES, None, journal()) == 2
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
    monkeypatch.setattr(W.look_into, "__defaults__", (journal(), ()))
    base = ("--home", str(pc.home), "--games", str(REPO / "data/games/games.yaml"))
    assert why(monkeypatch, capsys, *base)[0] == 1
    pc.game("1938090", "Call of Duty")
    pc.game("289070", "Civilization VI")
    pc.ran("1938090")
    pc.ran("289070", start=T0 + 100, lasted=600)
    rc, out = why(monkeypatch, capsys, *base)
    assert rc == 0 and out.out.startswith('"Civilization VI" closed after 10 minutes, on December ') and out.out.endswith(
        "It left no error and no crash report, so it looks like a normal end. If you didn't close it, it may have crashed without leaving a record: start it again and watch for a message in the game's own window.\n")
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


# --- what the independent reviewers found (2026-12-22): sentences that said more than TGOS knows ------------------------------------------------

def entry(**k) -> dict:
    return {"id": "x", "title": "Game X", "publisher": "P", "anti_cheat": ["easy-anti-cheat"], "profile": "eac-linux-v2", "status": "platform_requirements_satisfied",
            "blocker": "x", "sources": ["https://example.org/x"], "last_reviewed": "2026-12-22", **k}


def of(entries, lasted=20.0, checks=None, launcher="steam", code=0, **k):
    """An explanation from facts that a test writes itself."""
    s = L.Session(launcher, "5", T0, T0 + lasted, code, **{x: k.pop(x) for x in ("signal", "clock_moved", "flatpak", "proton") if x in k})
    f = W.Facts(s, "Game X", entries, checks=checks or W.Checks(list(ALL)), signal=k.pop("crash", 0), **k)
    w = W.explain(f)
    return w, P.as_text(W.report(f, w)) if w.title else ""


def loaded():
    return L.Said("Easy Anti-Cheat", True, "Easy Anti-Cheat successfully loaded in-game", 301)


@pytest.mark.parametrize("app", ["252490", "304390"])                          # Rust, FOR HONOR
def test_a_game_that_is_not_open_for_linux_is_never_blamed_on_this_pc(pc, app):
    (e,) = G.steam_index(ENTRIES)[0][int(app)]
    assert e["profile"] == "eac-linux-v2" and G.advice(e).kind == "pending"
    pc.ran(app)
    w = explained(pc, checks=failing("SB-1", "K-3", mode="general"))[1]
    assert w.cause == "pending" and w.summary.startswith("The publisher hasn't turned on Linux support for its anti-cheat, Easy Anti-Cheat.") and W.MODE_FIX not in w.todo


def test_tgos_own_demands_are_never_a_reason():
    """K-6, PM-2 and K-10 are TGOS's own: Epic publishes no such requirement, and Fortnite was played with PM-2 failing."""
    from tgos.policy import checks as C
    assert set(W.OWN) == set(C.VERDICT_CHECKS) - set(C.EPIC_EAC_V2_CHECKS)
    w, text = of([entry()], checks=failing(*W.OWN))
    assert w.cause == "unknown" and "Only TGOS asks for this: K-6, PM-2 and K-10." in text
    w, _ = of([entry()], checks=failing("PM-2", "IO-1", IO_1="Turn it on."))
    assert w.cause == "not_ready" and w.title == "Game X closed: its anti-cheat needs the memory protection (IOMMU)"
    assert w.summary.startswith(f"The memory protection (IOMMU) isn't on. {W.LIKELY} You can turn it on yourself, but read the steps first")
    # What helps with K-10 ends the disk's unlocking through the TPM, and helps with no game: it stands beside the check only (third review).
    c = failing("K-10", "IO-1", K_10="rpm-ostree initramfs --disable", IO_1="Enable VT-d.")
    for k in (dict(), dict(ready=L.Readiness(T0, ["TpmPcr"])), dict(said=[L.Said("Fortnite", False, "x", 2)])):
        w, text = of([entry()], checks=c, **k)
        assert not any("initramfs" in t for t in w.todo) and "(K-10). What to do: rpm-ostree initramfs --disable" in text
    assert of([entry()], checks=failing("K-10", K_10="x"), said=[L.Said("Fortnite", False, "x", 2)])[0].todo == ["When you ask Epic's support, send them the line that Fortnite wrote. It's under Details."]
    # K-1 is one of them while nothing but an old GRUB fails it (D-332): no reason for a game to close, and nothing to repair for it.
    from tgos.policy.checks import REMEDIATION
    for fix, own in ((REMEDIATION["old_grub"], True), ("Start the distribution's kernel.", False)):
        assert (of([entry()], checks=failing("K-1", K_1=fix))[0].cause == "not_ready") is not own, fix
        said = of([entry()], checks=failing("K-1", K_1=fix), said=[L.Said("Fortnite", False, "x", 2)])[0]
        assert said.todo[0].startswith("When you ask Epic's support, ") is own, said.todo


@pytest.mark.parametrize("k,cause", [(dict(crash=11), "crash"), (dict(said=[loaded()]), "unknown"), (dict(ready=L.Readiness(T0, [])), "unknown"),
                                     (dict(said=[L.Said("Fortnite", True, "Sanction state updated: x", 0)]), "unknown")])
def test_failed_checks_are_no_reason_when_something_speaks_against_them(k, cause):
    w, _ = of([entry()], checks=failing("SB-1", "K-3"), **k)
    assert w.cause == cause and "most likely" not in w.summary
    assert w.summary.endswith("Also: TGOS found a problem with Secure Boot and the system lockdown on this PC. Easy Anti-Cheat needs them.") == (cause == "crash")


def test_a_crash_after_the_anti_cheat_had_let_the_game_in_sends_nobody_into_the_firmware():
    """Neither then nor after hours of play is a check of this PC worth a step (third review)."""
    c = failing("IO-1", IO_1="Enable VT-d.")
    for k in (dict(said=[loaded()], lasted=70.0), dict(lasted=9000.0)):
        w, _ = of([entry()], crash=11, checks=c, **k)
        assert w.cause == "crash" and not any("VT-d" in t for t in w.todo) and "IOMMU" not in w.summary
    assert "VT-d" in of([entry()], crash=11, checks=c, lasted=70.0)[0].todo[-1]


def test_what_only_follows_from_another_check_is_no_requirement_of_its_own():
    c = failing("SB-1", "SB-2", "K-1", SB_1="Turn it on.")
    w, text = of([entry()], checks=c)
    assert w.title.endswith(": its anti-cheat needs Secure Boot") and w.summary.startswith("Secure Boot isn't on.") and text.count("\u2718 Failed") == 1 and text.count("? Not proven") == 2
    assert w.todo == ["How to turn on Secure Boot: Turn it on."]
    assert of([entry()], checks=c, ready=L.Readiness(T0, []))[0].cause == "unknown"              # Epic's launcher saw Secure Boot on: then nothing is left


def test_a_program_that_could_not_be_started_was_not_refused(pc):
    """Proton is gone: nothing of the game ran, so neither its anti-cheat nor a check of this PC is why (third review)."""
    for entries, k in ((G.steam_index(ENTRIES)[0][1938090], {}), ([entry()], dict(checks=failing("SB-1"), ready=L.Readiness(T0, ["SecureBoot"]))),
                       ([entry()], dict(checks=failing("SB-1"))), (OPEN, dict(missing_runtime="Proton EasyAntiCheat Runtime"))):
        w, _ = of(entries, code=127, lasted=1, proton=True, **k)
        assert (w.cause, w.source) == ("error", "recorded") and w.title.endswith(" couldn't start") and w.summary.startswith("A file that it needs is most likely missing or damaged") and W.LIKELY not in w.summary
    assert "The game doesn't support Linux anyway. Its anti-cheat, RICOCHET, only runs on Windows." in of(G.steam_index(ENTRIES)[0][1938090], code=127, lasted=1)[0].summary
    w, _ = of([entry()], code=127, lasted=1, proton=True, checks=failing("SB-1"))
    assert w.todo[0].startswith("Check that Proton is there") and w.summary.endswith("Also: Secure Boot isn't on. Easy Anti-Cheat needs that.")
    assert of([entry()], code=127, lasted=60, checks=failing("SB-1"))[0].cause == "not_ready"      # after a minute the number means something else


def test_a_number_that_leaves_the_reason_open_is_told_with_what_is_known():
    """206 doesn't say why. Epic's launcher, TGOS's checks or the game list may (third review)."""
    e206 = [L.Said("Easy Anti-Cheat", False, "Failed to load the anti-cheat module.", 206)]
    c = failing("SB-1", "SB-2", "K-1", SB_1="Turn it on.")
    w, _ = of([entry()], checks=c, said=e206, ready=L.Readiness(T0, ["SecureBoot"]))
    assert w.summary == f"Easy Anti-Cheat's Linux part didn't load. Secure Boot isn't on. {W.LIKELY} {W.STEPS}" and w.todo == ["How to turn on Secure Boot: Turn it on."]
    assert "Secure Boot isn't on." in of([entry()], checks=c, said=e206)[0].summary
    assert "most likely" not in of([entry()], said=e206)[0].summary and "most likely" not in of(OPEN, said=e206, checks=c)[0].summary
    w, _ = of(CLOSED, said=e206)
    assert w.title.endswith(": it doesn't support Linux") and w.summary == f"Easy Anti-Cheat's Linux part didn't load. Its anti-cheat, RICOCHET, only runs on Windows. {W.LIKELY} {W.ONLY_WINDOWS}" and w.todo == []
    w, _ = of([entry()], said=e206, checks=W.Checks(list(ALL), mode="general", virtual=True), ready=L.Readiness(T0, ["SecureBoot"]))
    assert "It doesn't support virtual machines, and this is one." in w.summary and w.summary.endswith("To play it, use a real PC.") and w.todo == []
    odd = [L.Said("Easy Anti-Cheat", False, "Something else.", 999)]
    assert of(OPEN, said=odd)[0].title.endswith(": Easy Anti-Cheat reported a problem")
    for said in (e206, odd):                                                                     # a game that ran for hours did not end because of it
        w, _ = of(OPEN, said=said, lasted=3 * 3600)
        assert w.cause == "normal" and said[0].words in W.in_a_line(W.Facts(L.Session("steam", "5", T0, T0 + 9000), "X", said=said, signal=0), w)
    assert of(OPEN, said=e206, clock_moved=True, crash=None)[0].cause == "refused"


def test_what_the_launcher_saw_after_the_games_own_end_is_not_the_games():
    for k in (dict(code=1), dict(code=143), dict(code=None, signal=9)):
        w, _ = of([entry()], lasted=1800.0, shut=T0 + 1700.0, **k)
        assert w.cause == "normal", k
    assert of([entry()], lasted=1800.0, code=143)[0].cause == "stopped"


def test_a_game_that_was_killed_may_have_been_so_for_want_of_memory():
    f = W.Facts(L.Session("steam", "5", T0, T0 + 9, 137), "X", signal=0)
    assert W.in_a_line(f, W.explain(f)) == "It was stopped from outside, for example with Steam's Stop button, or by the system because the memory was full."
    f.graphics_read = True                                       # also with an account that can read the system's log: systemd-oomd leaves no line of the kernel's there (KI-426)
    assert "or by the system because the memory was full." in W.in_a_line(f, W.explain(f))
    f.graphics_read, f.session.exit_code = False, 143
    assert "memory" not in W.in_a_line(f, W.explain(f))


def test_the_dashboard_is_not_said_to_know_what_it_does_not():
    w, _ = of([entry()], ready=L.Readiness(T0, ["Btf", "SomethingNew"]), checks=W.Checks())
    assert len(w.todo) == 1 and 'ask Epic\'s support about "Btf" and "SomethingNew"' in w.todo[0] and "TGOS doesn't check that yet" in w.summary
    w, _ = of([entry()], ready=L.Readiness(T0, ["SecureBoot", "SomethingNew"]), checks=W.Checks())
    assert len(w.todo) == 2 and w.todo[0] == W.CHECK_NOW and w.summary.endswith(W.CHECK_NOW) and 'ask Epic\'s support about "SomethingNew"' in w.todo[1]


def test_advice_for_a_warning_or_an_unclear_check_is_not_dropped():
    c = W.read_checks(status(SB_1="warn", IO_1="unknown", TPM_1="pass"), "b")
    text = "\n".join(W.checks_section(c, "").lines)
    assert "publicly known (SB-1). What to do: Do this." in text and "? Not clear: \"Devices can't read the PC's memory freely (IOMMU)\" (IO-1). What to do: Do this." in text
    assert W._fixes(W.Facts(L.Session("steam", "5", T0), "", checks=W.read_checks(status(SB_1="warn", IO_1="pass", TPM_1="pass"), "b")))[0].startswith("If restarting the PC doesn't help, ask the game's support")


def test_what_epics_launcher_does_not_look_at_can_still_be_the_reason():
    assert of([entry()], checks=failing("SB-3"), ready=L.Readiness(T0, []))[0].cause == "not_ready"


def test_a_launcher_that_disagrees_with_tgos_is_said_to():
    w, text = of([entry()], ready=L.Readiness(T0, ["IommuDisabled", "SomethingNew"]))
    assert w.cause == "not_ready" and "TGOS's own check of the memory protection (IOMMU) passed." in text and '"SomethingNew"' in w.summary
    w, _ = of([entry()], ready=L.Readiness(T0, ["IommuDisabled"]))                            # one notice said that the IOMMU is off, and that this PC passed all checks (E-760)
    assert w.title.endswith(": its anti-cheat needs the memory protection (IOMMU)")
    assert w.summary == f"Epic's launcher found that. {W.LIKELY} TGOS's own check of it passed, so restart the PC and start the game again."


def test_a_virtual_machine_is_never_hidden():
    doc = status(SB_1="pass", IO_1="pass", TPM_1="warn")
    doc["checks"].append({"id": "VIRT-1", "status": "warn"})
    c = W.read_checks(doc, "b")
    assert c.virtual and c.warned == ["TPM-1"]
    w, text = of([entry()], checks=c)
    assert w.cause == "not_ready" and w.title.endswith("its anti-cheat doesn't support virtual machines") and w.summary.startswith("TGOS is running in a virtual machine.")
    assert "The results below describe the virtual machine, not a real PC." in text and "may refuse" not in text                   # the title has said that its anti-cheat does
    assert "The PC has a TPM 2.0 security chip" not in text and "nothing shows that it's a real chip (TPM-1)" in text
    assert W.read_checks({**status(TPM_1="pass"), "verdict": {"state": "met_on_virtual_tpm", "counted_checks": ["TPM-1"]}}, "b").virtual


def test_a_warning_is_not_told_as_a_clean_pass():
    c = W.read_checks(status(SB_1="warn", IO_1="pass", TPM_1="pass"), "b")
    lines = W.checks_section(c, "").lines
    assert "\u2714 Passed, with a warning: Secure Boot is on, but its main key is a test key that's publicly known (SB-1). What to do: Do this." in lines


def test_a_failed_switch_does_not_make_false_statements_about_the_rest():
    """With Secure Boot off, or without a TPM, the checks that need them fail too: that proves nothing about signatures or start files."""
    text = "\n".join(W.checks_section(failing("SB-1", "SB-2", "SB-3", "K-1", "K-10", "K-2"), "").lines)
    assert text.count("Failed:") == 4 and text.count("Not proven, because with Secure Boot off nothing can prove it: ") == 2
    c = failing("SB-1", "SB-2", "K-1")                                             # an own key or own start files are seen to be there also with Secure Boot off ...
    c.passed, c.open = [i for i in c.passed if i not in ("SB-3", "K-10")], ["SB-3", "K-10"]
    assert set(c.unproven) == {"SB-2", "K-1", "SB-3", "K-10"}                     # ... unless nothing is known of them
    c = measured_by_tgos(tpm_present=False, tpm_version=None)
    text = "\n".join(W.checks_section(c, "").lines)
    assert text.count("Failed:") == 1 and "No working TPM 2.0 security chip was found (TPM-1)." in text and text.count("Not proven, because without the security chip") == 10
    w, _ = of([entry()], checks=c)
    assert w.title.endswith(": its anti-cheat needs the security chip (TPM)") and len(w.todo) == 1       # one thing to do, not eleven


def status_by_tgos(eventlog=None, context=None, **state) -> dict:
    """What `tgos status` says of a PC in this state, by TGOS's real policy; without a TPM, unless `eventlog` is one that was read."""
    from tgos.policy import checks as C
    from tgos.policy.wellknown import WellKnownKeys
    good = dict(kernel_release="7.2", os_id="bazzite", lockdown="integrity", lsm=["lockdown", "bpf"], sig_enforce=True, kexec_load_disabled=1, tainted=0, iommu_groups=20,
                dmar_or_ivrs_present=True, secure_boot_efivar=1, setup_mode_efivar=0, tpm_present=True, tpm_version=2, eventlog_present=False, virtualization="none")
    rows = C.evaluate(eventlog, C.RuntimeState(**{**good, **state}), WellKnownKeys.load(), context or C.EvalContext(log_bound=None))
    return {"meta": {"boot_id": "b", "generated_at": T0 - 900}, "checks": [r.to_dict() for r in rows], "verdict": C.eac_v2_verdict(rows)}


def measured_by_tgos(eventlog=None, context=None, **state) -> W.Checks:
    return W.read_checks(status_by_tgos(eventlog, context, **state), "b")


def a_pc(log="tgos-0.1.8-protected", secure_boot=True, read=measured_by_tgos, mok=None, context=None, edit=None, **state):
    """The same for a PC with a TPM, from the event log of a TGOS 0.1.8 in the lab (tests/vectors), as the real policy judges it. `mok`: other lists of added keys.
    `context`: what TGOS found out about the record itself (EvalContext). `edit`: changes the raw event log."""
    import test_ima_critical_data as IC
    import test_ima_seal as S
    from pm2_support import enforcement_ok
    from test_boot_files import VEC

    from tgos.eventlog import tcg
    from tgos.evidence import REQUIRED_BOUND_PCRS
    from tgos.policy import checks as C, measured
    from tgos.policy.wellknown import WellKnownKeys
    raw = (VEC / log / "eventlog.bin").read_bytes()
    if not secure_boot:                                                            # the firmware checked nothing then
        raw = IC.secure_boot_off(raw)
        raw = S.rewrite(raw, {e.index: None for e in tcg.parse(raw).by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY})
    raw = edit(raw) if edit else raw
    mb = measured.interpret(tcg.parse(raw), bound_pcrs=set(REQUIRED_BOUND_PCRS), shims=WellKnownKeys.load().shims)
    mok = {n: (VEC / log / "mok" / n).read_bytes() for n in S.MOK_NAMES} if mok is None else mok
    general = dict(lockdown="none", kexec_load_disabled=0) if "general" in log else {}
    known = dict(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mok), mok_variables=mok, boot_seal="ok") | (context or {})
    return read(mb, C.EvalContext(**known),
                            **{"eventlog_present": True, "secure_boot_efivar": int(secure_boot), **enforcement_ok(mb.kernel_cmdline.raw), **general, **state})


def test_the_real_policy_says_what_the_examples_show():
    assert (a_pc().failed, a_pc().open, len(a_pc().passed)) == ([], [], 15)
    c = a_pc(secure_boot=False)
    assert set(c.failed) == {"SB-1", "SB-2", "K-1"} == {"SB-1", *c.unproven} and "enroll-secure-boot-key" in c.fixes["SB-1"] and "BitLocker" in c.fixes["SB-1"]
    c = a_pc("tgos-0.1.8-general")
    assert c.mode == "general" and {"K-3", "K-4", "IO-1"} <= set(c.failed) <= set(W.OF_THE_MODE)


def test_what_a_restart_does_not_repair_is_named_in_general_mode_too():
    """An added start option or a driver without a signature stands in the way of Protected Gaming Mode as well: "restart into it" alone would send a player around in a circle."""
    from tgos.policy.checks import REMEDIATION
    c = a_pc("tgos-0.1.8-general", tainted=1 << 13)
    w, _text = of([entry()], checks=c)
    assert "K-2" in c.failed and REMEDIATION["unsigned_module"] in c.fixes["K-2"] and [t.partition(":")[0] for t in w.todo] == [W.MODE_FIX, f"About {W.SHORT['K-2']}"], w.todo
    assert of([entry()], checks=a_pc("tgos-0.1.8-general"))[0].todo == [W.MODE_FIX]                                                # the others need the restart only
    c = W.Checks(["TPM-1"], ["K-6"], [], {"K-6": "Remove mitigations=off from the default boot entry: sudo rpm-ostree kargs --delete=mitigations=off, then reboot."}, "general")
    assert W._more_than_a_restart(c, "K-6") and not W._more_than_a_restart(W.Checks([], ["K-3"], [], {"K-3": REMEDIATION["lockdown"]}, "general"), "K-3")


def test_a_driver_without_a_signature_is_seen_without_the_security_chip():
    """The kernel itself says that it loaded one: that is not "not proven because of the TPM"."""
    from tgos.policy.checks import REMEDIATION
    c = measured_by_tgos(tpm_present=False, tpm_version=None, tainted=1 << 13)
    assert "K-2" in c.failed and "K-2" not in c.unproven and c.fixes["K-2"].startswith(REMEDIATION["unsigned_module"]) and REMEDIATION["no_cmdline"] in c.fixes["K-2"]
    assert "K-2" in measured_by_tgos(tpm_present=False, tpm_version=None).unproven


def test_a_refused_old_boot_program_is_named_as_that_and_not_as_an_unknown_key():
    """D-332: from the day on K-1 fails for a GRUB that Fedora signed."""
    from tgos.policy.checks import REMEDIATION
    for fix, name in ((f"{REMEDIATION['old_grub']} More.", W.OLD_LOADER), ("Another repair.", W.PLAIN["K-1"][1])):
        c = W.Checks(["TPM-1"], ["K-1"], [], {"K-1": fix}, "protected")
        assert W.checks_section(c, "").lines[0] == f"\u2718 Failed: {name} (K-1). What to do: {fix}"
        old = name == W.OLD_LOADER                                        # Epic asks for a signed kernel, and nobody is known to ask for a version of the boot program
        assert ("Only TGOS asks for this: K-1." in W.checks_section(c, "").lines) is old and ("K-1" in c.own) is old
        assert W.short(c.failed, fixes=c.fixes) == ["the version of the boot program" if old else "the signature of the system"]


@pytest.mark.parametrize("advice, name", [
    ("files_withdrawn", "WITHDRAWN"), ("files_unreadable", "LIST_DAMAGED"), ("files_part_unreadable", "FILES_UNKNOWN"),
    ("verifier_files_unreadable", "LIST_DAMAGED"), ("verifier_files_part_unreadable", "FILES_UNKNOWN"), ("files_not_listed", "FILES_UNKNOWN"),
    ("files_not_reached", "FILES_NOT_REACHED"), ("", "")])
def test_a_start_file_check_that_fails_for_another_reason_is_named_by_it(advice, name):
    """D-466 and D-467: nobody exchanged a file when the version was withdrawn, or when the list is damaged or old. The dashboard's simple view uses the same names."""
    from tgos.dashboard import simple
    from tgos.policy.checks import REMEDIATION
    fix = f"{REMEDIATION[advice]} More." if advice else "Boot an unchanged TGOS release in Protected Gaming Mode."
    c = W.Checks(["TPM-1"], ["K-10"], [], {"K-10": fix}, "protected")
    title = getattr(W, name) if name else W.PLAIN["K-10"][1]
    assert W.failed_name(c, "K-10") == simple._finding("K-10", c, {}).title == title


@pytest.mark.parametrize("i", ["K-1", "MB-2"])
def test_a_boot_program_that_a_list_could_not_judge_is_not_called_unsigned(i):
    """The list is missing, a verifier's is older than the PC's release, or the PC went back to a version that doesn't know its newer GRUB. The simple view uses the same names."""
    from tgos.dashboard import simple
    from tgos.policy import measured
    from tgos.policy.checks import REMEDIATION
    for fix, name in ((measured._R_NO_LIST, W.NO_LIST), (f"{REMEDIATION['grub_not_listed']} {measured._R_GRUB_UNLISTED}", W.LOADER_UNKNOWN),
                      (measured._R_GRUB_UNLISTED, W.LOADER_UNKNOWN), (f"{REMEDIATION['shim_not_listed']} Boot TGOS.", W.LOADER_UNKNOWN),
                      (f"{REMEDIATION['shim_newer']} Boot TGOS.", W.LOADER_UNKNOWN), (measured._R_PATH, W.PLAIN[i][1])):
        c = W.Checks(["TPM-1"], [i], [], {i: fix}, "protected")
        assert W.failed_name(c, i) == simple._finding(i, c, {}).title == name


@pytest.mark.parametrize("mok", [{}, {"MokListRT": b"changed"}])
def test_nobody_is_told_to_delete_a_key_because_the_list_could_not_be_read(mok):
    """Without the keys of Fedora and Universal Blue, TGOS won't start with Secure Boot on."""
    from tgos.policy.checks import REMEDIATION
    c = a_pc(mok=mok)
    assert "SB-3" in c.failed and c.fixes["SB-3"] == REMEDIATION["mok_unread"] and "mokutil" not in c.fixes["SB-3"] and "Delete no key" in c.fixes["SB-3"]


def without(pcr, which):
    """A change of the event log: the events of this PCR for which `which` is true are gone."""
    import test_ima_seal as S

    from tgos.eventlog import tcg
    return lambda raw: S.rewrite(raw, {e.index: None for e in tcg.parse(raw).by_pcr(pcr) if which(e)})


def key_list(raw: bytes) -> dict:
    """The record of the start vouches for this list of added keys, whatever is in it."""
    return {"mok_binding": {"MokList": "bound"}, "mok_variables": {"MokListRT": raw}}


def test_only_a_list_of_keys_that_was_read_leads_to_removing_one():
    """The other places where the list cannot be judged: no record of it, and a list that no program can read. A list that is only too long was read: its keys can be removed."""
    from test_audit_policy import minimal_entries

    from tgos.eventlog import uefi
    from tgos.policy.checks import REMEDIATION
    for how in ({"edit": without(14, lambda _e: True)}, {"context": key_list(b"not a list of keys")}):
        c = a_pc(**how)
        assert "SB-3" in c.failed and c.fixes["SB-3"] == REMEDIATION["mok_unread"], how
    c = a_pc(context=key_list(minimal_entries(uefi.MAX_SIGNATURE_ENTRIES + 1)))
    assert "SB-3" in c.failed and c.fixes["SB-3"] == REMEDIATION["mok"]


@pytest.mark.parametrize("log", ["tgos-0.1.8-protected", "tgos-0.1.8-general"])
@pytest.mark.parametrize("context, root, why", [({"log_bound": False}, "MB-1", "without the record of the start nothing can prove it"),
                                                ({"boot_seal": "mismatch"}, "MB-2", "the record of the start has gaps, so it proves nothing")])
def test_what_rests_on_a_record_that_is_not_proven_is_no_finding_of_its_own(log, context, root, why):
    """The policy takes the results back that it read from such a record. Only the record itself needs something done about it."""
    from tgos.policy.checks import REMEDIATION
    c = a_pc(log, context=context)
    own = [i for i in c.failed + c.open if i not in c.unproven]
    assert root in own and set(own) - {root} <= {"K-3", "K-4", "IO-1", "K-10"} and set(c.unproven.values()) == {why} and len(c.unproven) >= (7 if "K-10" in own else 8)
    assert not [i for i in own if i != root] or "general" in log                                                     # what General mode itself switches off is known all the same
    lines = "\n".join(W.checks_section(c, "").lines)
    assert [ln for ln in lines.splitlines() if "Not clear" in ln] == [f"? Not clear: \"{W.PLAIN['K-10'][0]}\" (K-10). What to do: {REMEDIATION['no_mark_general']}"] * ("K-10" in own)
    assert f"Not proven, because {why}: \"Secure Boot is on\" (SB-1)" in lines


def test_a_check_is_unproven_only_when_the_one_it_rests_on_failed():
    c = W.Checks(["TPM-1", "MB-2"], [], ["K-5"], rests={"K-5": "MB-2"})
    assert c.unproven == {}
    c = W.Checks([], ["TPM-1"], ["MB-1", "PM-2"], rests={"PM-2": "MB-1"})
    assert set(c.unproven) == {"MB-1", "PM-2"} and len(set(c.unproven.values())) == 1                                # the first reason, not the one in between


def test_after_a_reset_of_the_firmware_every_switch_is_named_with_what_to_do():
    """The TPM, Secure Boot and the IOMMU are off together after a firmware update. Each is seen to be off, and each has to be turned on."""
    c = measured_by_tgos(tpm_present=False, tpm_version=None, secure_boot_efivar=0, iommu_groups=0, dmar_or_ivrs_present=False)
    text = "\n".join(W.checks_section(c, "").lines)
    assert all(f"\u2718 Failed: {W.PLAIN[i][1]} ({i})." in text for i in ("TPM-1", "SB-1", "IO-1")) and text.count("Failed:") == 3
    assert "? Not proven, because without the security chip (TPM) nothing can prove it: \"The start of the PC was recorded in the security chip\" (MB-1)" in text
    assert text.count("? Not proven, ") == 10
    w, _text = of([entry()], checks=c, ready=L.Readiness(T0 - 3, ["SecureBoot", "Tpm2", "IommuDisabled"]))
    assert [t.partition(":")[0] for t in w.todo] == [f"How to turn on {W.SHORT[i]}" for i in ("TPM-1", "SB-1", "IO-1")] and "it's called VT-d, AMD-Vi or IOMMU" in w.todo[2]
    todo = of(G.steam_index(ENTRIES)[0][1938090], checks=c)[0].todo
    assert len(todo) == 3 and "also needs Secure Boot" in todo[1] and "run `ujust enroll-secure-boot-key`" in todo[1] and "also needs a security chip (TPM 2.0)" in todo[2]


def test_a_gap_in_the_firmwares_log_hides_no_other_failure():
    """D-107: the log has a gap, MB-1 fails, and the policy judges the other checks all the same."""
    c = W.Checks(["TPM-1", "SB-1"], ["MB-1", "K-3", "IO-1"], ["MB-2", "K-1"], {"IO-1": "Enable VT-d.", "K-3": "Add it.", "MB-1": "Update the firmware."}, "protected")
    assert list(c.unproven) == ["MB-2", "K-1"] and W._fixes(W.Facts(L.Session("steam", "5", T0), "", checks=c))[1:] == [f"About {W.SHORT['K-3']}: Add it.", f"How to turn on {W.SHORT['IO-1']}: Enable VT-d."]
    blind = measured_by_tgos()                                                                  # no log at all: the start options are not known
    assert blind.failed == ["MB-1", "K-2", "K-3", "K-4"] == ["MB-1", *blind.blind] and set(blind.unproven) == {"K-2", "K-3", "K-4", *blind.open}


def test_the_notice_reads_like_a_sentence():
    said = lambda *ids: W.words(W.short(list(ids)))  # noqa: E731
    assert said("K-3", "K-4", "K-5", "IO-1", "PM-2") == "the memory protection (IOMMU), a part of Protected Gaming Mode, the system lockdown, the protection against swapping the system (kexec) and more"
    assert said("K-3", "SB-1") == "Secure Boot and the system lockdown"                                                      # what a player knows comes first
    assert not any("kernel" in x for x in W.SHORT.values())
    assert set(W.SHORT.values()) == {W.SHORT[i] for i in ALL} and len(set(W.SHORT.values())) == len(ALL)                # no two checks under one name


def test_a_check_without_a_result_is_not_left_out():
    c = W.read_checks({**status(SB_1="pass"), "verdict": {"counted_checks": ["SB-1", "IO-1", "K-2"]}}, "b")
    assert c.open == ["IO-1", "K-2"] and "\n".join(W.checks_section(c).lines).count("? Not clear: ") == 2


@pytest.mark.parametrize("signal", [2, 9, 15])
def test_a_game_that_was_ended_from_outside_did_not_crash(signal):
    w, _ = of([entry()], launcher="epic", code=None, signal=signal, checks=failing("SB-1"))
    assert w.cause == "stopped" and not w.save and not w.notify


@pytest.mark.parametrize("line, stopped", [
    ("ended 7 processes of app-steam-app1938090-77.scope: 77 78", True), ("ended 7 processes of app-other@1.service: 4000 4242", False), ("ended 7 processes of app-steam-app19380-77.scope: 77", False),
    ("still there after 5 seconds, waiting in the kernel: app-steam-app1938090-77.scope", False), ("", False)])
def test_who_ends_a_game_from_the_taskbar_hears_of_no_crash(pc, line, stopped):
    """Steam can lack the code then: the process that counts the game's others was ended too. And it says so of the game that was ended, and of no other."""
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    crashes = journal()

    def run(argv, **k):
        if "SYSLOG_IDENTIFIER=tgos-end-task" not in argv:
            return crashes(argv, **k)
        s = W.sessions(pc.home)[-1]
        assert f"--since=@{int(s.end) - 30}" in argv and f"--until=@{int(s.end) + 5}" in argv and f"_UID={os.getuid()}" in argv
        return types.SimpleNamespace(returncode=0, stdout=json.dumps({"MESSAGE": line}) + "\n", stderr="")
    f, w, _text = explained(pc, run)
    assert f.ended is stopped and (w.cause == "stopped" and not w.notify and not w.save) is stopped


def test_a_process_of_a_game_that_was_ended_from_the_taskbar(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    s = W.sessions(pc.home)[-1]
    asked = []

    def run(argv, **k):
        asked.append(argv)
        return types.SimpleNamespace(returncode=0, stdout=json.dumps({"MESSAGE": f"ended 2 processes of app-steam@1f.service: 5 {max(s.pids)}"}) + "\n", stderr="")
    assert W.by_end_task(s, run)
    s.flatpak = True                                             # the numbers in its log are the sandbox's own
    assert not W.by_end_task(s, run)
    s.flatpak, s.end = False, None
    assert not W.by_end_task(s, run) and len(asked) == 2
    s.end = T0 + 100
    for broken in "no JSON", "[]", "{}", '{"MESSAGE": null}', '{"MESSAGE": 5}':
        assert not W.by_end_task(s, lambda argv, text=broken, **k: types.SimpleNamespace(returncode=0, stdout=text + "\n", stderr=""))


def test_a_signal_that_the_launcher_wrote_is_not_a_crash_that_the_system_recorded():
    w, text = of([entry()], launcher="epic", code=None, signal=11)
    assert w.cause == "crash" and w.title == "Game X crashed after 20 seconds" and "The game's launcher recorded the crash (signal 11: the program used a wrong memory address)." in text
    assert "The system recorded" not in text


def test_a_helper_that_crashed_at_the_start_is_not_the_end_of_the_evening(pc):
    pc.game("1568590", "Goose Goose Duck")
    pc.ran("1568590", lasted=5 * 3600)
    f, w, _t = explained(pc, journal((5001, 11, "", T0 + 20)))
    assert (f.signal, f.crashed_before, w.cause) == (0, T0 + 20, "normal") and W.in_a_line(f, w).startswith("One of its processes had crashed on December ")
    f, w, text = explained(pc, journal((5001, 11, "", T0 + 5 * 3600 - 3)))
    assert w.title == "Goose Goose Duck crashed after 5 hours" and w.summary.startswith("If you were just closing it, nothing's wrong: some games crash on the way out. If not, start it again")
    assert w.save and w.notify and "If you were just closing it, nothing's wrong" in w.summary           # nobody knows whether the player was just closing it (D-405)
    f, w, _t = explained(pc, journal((5001, 11, "", T0 + 5 * 3600 - 200)))                            # its own window about the crash stood there for three minutes (E-760)
    assert (f.signal, w.cause, w.save, w.notify) == (0, "unknown", True, False) and w.title == "Goose Goose Duck closed after 5 hours: a part of it had crashed" and W.IF_YOU in w.summary
    short = L.Session("steam", "5", T0, T0 + 100, pids={5000, 5001})                                  # ... nor that of a game that ran for a minute and a half
    assert L.crash_of(short, journal((5001, 11, "", T0 + 1))) == L.Crash(0, T0 + 1) and L.crash_of(short, journal((5001, 11, "", T0 + 60))).signal == 11
    assert L.crash_of(L.Session("steam", "5", T0, T0 + 14, pids={5001}), journal((5001, 11, "", T0 + 1))).signal == 11


def test_a_crash_after_which_the_game_stayed_open_for_a_while_is_told(pc):
    """A window that reports the crash, or a process that is left over, keeps the game open for its launcher (third review)."""
    pc.game("1568590", "Goose Goose Duck")
    pc.ran("1568590", lasted=100)
    pc.game("1826330", "Proton EasyAntiCheat Runtime")
    f, w, text = explained(pc, journal((5001, 11, "", T0 + 25)))
    assert (f.signal, f.crashed_before, w.cause, w.save, w.notify) == (0, T0 + 25, "unknown", True, True)
    assert w.title == "Goose Goose Duck closed after 100 seconds: a part of it had crashed" and w.summary.startswith("That can be why the game closed. Start it again.")
    assert "no crash" not in text and "without leaving a record" not in text and "One of its processes crashed at " in text and "a helper that the game doesn't need" in text


def test_a_recorded_crash_is_not_blamed_on_the_anti_cheat():
    closed = entry(profile="proton-runtime", anti_cheat=["battleye"], status="pending_publisher_authorization")
    w, _ = of([closed], crash=6)
    assert w.title == "Game X crashed after 20 seconds"
    assert w.summary == f"The game doesn't support Linux anyway. The publisher hasn't turned on Linux support for its anti-cheat, BattlEye. {W.ONLY_WINDOWS}"
    assert "not like a failed security check" not in w.summary                # nobody knows that of a game that lets no Linux PC in
    assert w.todo[0] == W.ONLY_WINDOWS


def test_a_crash_is_not_said_to_be_no_failed_check_where_one_has_failed():
    """The report named the failed check three sentences later (review of E-760)."""
    clean_, _ = of([entry()], crash=6)
    assert clean_.summary.startswith("This looks like an ordinary crash, not like a failed security check. Start it again.")
    w, _ = of([entry()], crash=6, checks=failing("IO-1"))
    assert w.title == "Game X crashed after 20 seconds" and w.summary.startswith("Start it again. If it keeps crashing,") and "the memory protection (IOMMU) isn't on" in w.summary


def test_without_a_security_chip_no_second_fault_is_named():
    """The record of the start is missing because the chip is: the dashboard said so, and the report sent the player to look for "the problem with the record" (review of E-760)."""
    from tgos.dashboard import simple
    from tgos.policy.checks import REMEDIATION
    fix = f"{REMEDIATION['iommu_fw']} {REMEDIATION['no_cmdline']}"
    for missing, says, never in (("TPM-1", simple.NO_CHIP, simple.NO_RECORD), ("MB-1", simple.NO_RECORD, simple.NO_CHIP)):
        c = W.Checks([i for i in ALL if i not in (missing, "IO-1")], [missing, "IO-1"], [], {"IO-1": fix}, "protected")
        for entries in (RICOCHET, [entry()]):                     # beside the check, and among the steps
            text = of(entries, checks=c)[1]
            assert says in text and never not in text, text


def test_what_tgos_has_checked_and_found_in_order_is_no_fact_and_has_no_steps():
    """Easy Anti-Cheat refused, Epic's launcher named a check, and TGOS's own check of it passed: the report promised steps, and there were none (review of E-760)."""
    e206 = [L.Said("Easy Anti-Cheat", False, "x", 206)]
    for name, says in (("SecureBoot", "Epic's launcher says that Secure Boot isn't on."), ("Lockdown", "Epic's launcher found a problem with the system lockdown on this PC.")):
        for said in (e206, []):
            w, text = of([entry()], ready=L.Readiness(T0, [name]), said=said)
            assert W.STEPS not in text and "TGOS's own check of it passed, so restart the PC and start the game again." in w.summary
            assert says in w.summary or (name == "SecureBoot" and "its anti-cheat needs Secure Boot" in w.title), w
    w, _ = of([entry()], ready=L.Readiness(T0, ["SomethingNew"]), said=e206)
    assert W.STEPS not in w.summary and "Restart the PC" not in w.summary and "ask Epic's support" in w.todo[0]
    w, _ = of([entry()], ready=L.Readiness(T0, ["SecureBoot"]), said=e206, checks=failing("SB-1", SB_1="Turn it on."))
    assert W.STEPS in w.summary and w.todo[0] == "How to turn on Secure Boot: Turn it on."


def test_only_the_online_play_of_a_game_with_a_story_mode_is_closed(pc):
    pc.game("3240220", "Grand Theft Auto V Enhanced")
    pc.ran("3240220", lasted=200)
    assert explained(pc)[1].cause == "normal"
    pc.ran("3240220", start=T0 + 9000, lasted=20)
    w = explained(pc)[1]
    assert w.cause == "unknown" and "ost likely" not in w.summary and "No setting on this PC" not in w.summary
    assert w.summary.endswith("Its online play is blocked on Linux, but its story mode isn't.")


def test_a_game_that_runs_on_steamos_only_is_not_called_hopeless():
    e = next(e for e in ENTRIES if G.advice(e).headline == G.STEAMOS_ONLY)
    w, _ = of([e])
    assert w.cause == "steamos" and w.title.endswith(": on Linux it only runs on SteamOS") and "has only let it run on SteamOS" in w.summary and "No setting on this PC" not in w.summary


def test_a_game_of_epics_launcher_is_known_by_its_namespace(pc):
    pc.epic_ran(app="0123456789abcdef0123456789abcdef", space="sundrop")
    f, w, _t = explained(pc)
    assert f.name == "FOR HONOR" and w.cause == "pending"
    pc.epic_ran(start=T0 + 99, app="0123456789abcdef0123456789abcdef", space="nobody")
    f, w, _t = explained(pc)
    assert f.name == "A game from Epic's launcher" and w.title == "A game from Epic's launcher closed after 14 seconds without saying why"


def test_nothing_is_compared_with_a_security_check_when_no_anti_cheat_is_known():
    w, text = of([], code=5)
    assert w.cause == "error" and "a failed security check" not in w.summary + text and "ordinary" not in of([], crash=11)[0].summary


def test_a_file_that_is_missing_is_only_named_right_at_the_start():
    assert "couldn't start" in of([], lasted=3, code=127)[0].title and "couldn't start" not in of([], lasted=90, code=127)[0].title


def test_the_steps_fit_the_launcher_and_the_reason():
    epic, steam = (" ".join(of([], launcher=x, code=5)[0].todo) for x in ("epic", "steam"))
    assert "Steam" not in epic and "pick Verify integrity" in steam
    assert "install the game again" in of([], launcher="epic", code=5)[0].summary and "check the game's files in Steam" in of([], code=5)[0].summary
    w, _ = of([entry()], checks=failing("SB-1", "K-3", mode="general", SB_1="Turn it on.", K_3="Restart."))
    assert w.todo == [W.MODE_FIX, "How to turn on Secure Boot: Turn it on."]             # a restart does not turn Secure Boot on


def test_a_missing_tool_of_steam_is_the_reason_and_comes_first():
    """The one cause that a player can end with two clicks: not "the game didn't say why", and not "the publisher hasn't turned Linux on"."""
    tool = dict(missing_runtime="Proton EasyAntiCheat Runtime")
    for k in ({}, dict(code=5), dict(said=[L.Said("Easy Anti-Cheat", False, "No anti-cheat module has been found.", 204)]), dict(said=[L.Said("Easy Anti-Cheat", False, "x", 206)])):
        w, text = of(OPEN, **tool, **k)
        assert (w.cause, w.source, w.notify) == ("runtime", "likely", True) and w.title.endswith(": a part of its anti-cheat is missing"), k
        assert w.summary.endswith('In your Steam Library, search for "Proton EasyAntiCheat Runtime" and install it. Then start the game again.') and w.todo == []
        assert "publisher" not in w.summary and ("No anti-cheat module" in text) == ("204" in str(k))
    for k, cause in ((dict(said=[loaded()]), "unknown"), (dict(crash=11), "crash"), (dict(code=143), "stopped"), (dict(said=[L.Said("Easy Anti-Cheat", False, "x", 210)]), "refused")):
        assert of(OPEN, **tool, **k)[0].cause == cause
    assert of(OPEN, lasted=400, **tool)[0].cause == "normal"


def test_a_game_that_is_closed_anyway_is_not_told_to_install_a_tool(pc):
    pc.game("3240220", "Grand Theft Auto V Enhanced")
    pc.ran("3240220")
    assert explained(pc)[0].missing_runtime == ""


def test_windows_is_no_way_out_when_the_same_switch_is_missing_there():
    cod = G.steam_index(ENTRIES)[0][1938090]
    w, _ = of(cod, checks=failing("SB-1"))
    assert w.todo[0] == W.ONLY_WINDOWS and w.todo[1] == ("On Windows, this game (or a part of it) also needs Secure Boot. That's off or missing on this PC. "
                                                         f"{W.THE_DASHBOARD} says how to turn it on.")
    assert of(cod, checks=failing("SB-1"), crash=11)[0].todo == w.todo
    from tgos.policy import checks as C
    fix = C.with_bitlocker_note(C.REMEDIATION["secureboot"])                                    # whole: with the key that TGOS itself then needs, and BitLocker's
    assert "BitLocker" in fix and "enroll-secure-boot-key" in fix and of(cod, checks=failing("SB-1", SB_1=fix))[0].todo[1].endswith(f"on this PC. {W.plainly(fix)}")
    assert "BitLocker" in W.plainly(fix) and "enroll-secure-boot-key" in W.plainly(fix) and "firmware" not in W.plainly(fix)
    assert ["Secure Boot" in t or "TPM" in t for t in of(cod, checks=failing("TPM-1", "SB-1"))[0].todo] == [False, True, True]
    assert of(cod)[0].todo == of(cod, checks=failing("IO-1"))[0].todo == [W.ONLY_WINDOWS]


def test_a_warning_about_bitlocker_is_never_cut_off():
    """The advice of a check can be long, and its last sentence is the one that keeps a player from being locked out of Windows."""
    from tgos.policy import checks as C
    from tgos.policy import measured as M
    texts = [*C.REMEDIATION.values(), *(v for n, v in vars(M).items() if n.startswith("_R_") and isinstance(v, str))]
    texts = [C.with_bitlocker_note(t) for t in texts if isinstance(t, str)]
    assert len(texts) > 20 and any(len(t) > P.MAX_LINE for t in texts)
    for t in texts:
        doc = status(SB_1="fail")
        doc["checks"][0]["remediation"] = t
        _w, text = of([entry()], checks=W.read_checks(doc, "b"))
        flat, plain = " ".join(text.split()), " ".join(W.plainly(t).split())
        assert flat.count(plain) == 1, t[:80]                                                    # under "What you can do", and not beside the check again
        assert ("firmware setup" in t.lower()) <= ("BitLocker" in t) <= ("BitLocker" in plain) and flat.count("BitLocker") == plain.count("BitLocker"), t[:80]
        assert (W.OPEN_BIOS in flat) == ("BIOS settings" in plain and "tapping" not in plain)


def test_long_lines_are_cut_after_a_sentence():
    assert W.in_lines("One. Two three. Four", 16) == ["One. Two three.", "Four"] and W.in_lines("a" * 30, 12) == ["a" * 12, "a" * 12, "a" * 6]
    assert W.in_lines("word " * 10, 12) == ["word word"] * 5 and W.in_lines("short") == ["short"]


def notice_of(entries, name="Game X", **k) -> tuple[W.Why, P.Problem]:
    """The report whose title and first paragraph the notice shows."""
    s = L.Session(k.pop("launcher", "steam"), "5", T0, T0 + k.pop("lasted", 20.0), k.pop("code", 0), proton=True, signal=k.pop("signal", None))
    f = W.Facts(s, name, entries, checks=k.pop("checks", None) or W.Checks(list(ALL)), signal=k.pop("crash", 0), graphics_read=True, **k)
    w = W.explain(f)
    p = W.report(f, w)
    p.text_file = "x"
    return w, p


def test_a_notice_is_short_enough_to_be_read():
    """Plasma shows 95 characters of a title and 345 below it. The last words, "Click to see more.", were what it cut off (E-760)."""
    switches, all_off = failing("SB-1", "TPM-1", "IO-1"), failing("SB-1", "K-3", "K-4", "K-5", "IO-1", "PM-2", "SB-3")
    general = failing("SB-1", "K-3", "K-4", "K-5", "IO-1", "PM-2", "SB-3", mode="general", IO_1="Enable VT-d in the firmware setup.")
    tool, hang = dict(missing_runtime="Proton EasyAntiCheat Runtime"), dict(graphics=hung(5000, at=T0 + 8, failed=True))
    long = "Could not reach the Easy Anti-Cheat CDN, launching with null client. Please check that this PC is online, and then try to start the game once more. (0x00c0ffee)"
    steamos = [entry(profile="proton-runtime", anti_cheat=["battleye"], status="pending_publisher_authorization",
                     steamos_only={"seen": "It ran on SteamOS and nowhere else.", "by": "A player", "date": "2026-12-01", "source": "https://example.org/"})]
    story = [entry(profile="proton-runtime", anti_cheat=["battleye"], status="pending_publisher_authorization", offline_play="story mode")]
    full, other = W.Full(T0 + 19, "game.exe", 15728640, True), W.Full(T0 + 5, "python3", 15728640)
    cases = {"list": (CLOSED, {}), "list, late": (CLOSED, dict(lasted=100)), "steamos": (steamos, dict(lasted=100)), "asked": ([entry()], {}), "asked, late": ([entry()], dict(lasted=100)),
             "found": ([entry()], dict(ready=L.Readiness(T0, ["SecureBoot", "Lockdown", "Tpm2", "IommuDisabled"]))), "unknown name": ([entry()], dict(ready=L.Readiness(T0, ["A" * 60, "B" * 60, "Tpm2"]))),
             "crash": (CLOSED, dict(crash=11)), "crash of an open game": ([entry()], dict(crash=11)), "evening": ([entry()], dict(crash=11, lasted=9000)), "loaded": ([entry()], dict(crash=11, said=[loaded()])),
             "error": (OPEN, dict(code=139, said=[loaded()])), "error, story": (story, dict(code=5)), "no start": ([entry()], dict(code=127, lasted=1)), "no start, blocked": (CLOSED, dict(code=127, lasted=1)),
             "unknown": (OPEN, dict(tries=3)), "unknown, story": (story, dict(tries=3)), "helper": (story, dict(crashed_before=T0 + 2, lasted=100)), "tool": (OPEN, dict(tool, lasted=100)),
             "card": ([entry()], hang), "card, tool": ([entry(), ], dict(hang, **tool)), "card, blocked": (steamos, hang),
             "memory": (OPEN, dict(memory=full, code=137)), "memory of another": ([entry()], dict(memory=other, code=1)), "memory, silent": (story, dict(memory=other, lasted=100)),
             "drive": (OPEN, dict(drive_gone=True, crash=7)), "wake": (OPEN, dict(woke=T0 + 5, crash=11)),
             "servers": ([entry()], dict(said=[L.Said("Fortnite", False, "x", 12)])), "servers, found": ([entry()], dict(said=[L.Said("Fortnite", False, "x", 12)], ready=L.Readiness(T0, ["SecureBoot", "Tpm2"]))),
             **{f"{n} {name}": (e, dict(said=[L.Said("Easy Anti-Cheat", False, long, n)])) for n in (204, 206, 210, 505, 999) for name, e in (("open", OPEN), ("blocked", CLOSED), ("v2", [entry()]))}}
    for name, (entries, k) in cases.items():
        for checks in (None, switches, all_off, general):
            for game in ("Game X", '"' + "A Game With a Very Long Name: " * 2 + 'Definitive Edition"'):
                w, p = notice_of(entries, game, checks=checks, **k)
                body = W._body(p)
                if name == "asked, late" and checks is None:
                    assert w.cause == "normal"
                    continue
                assert w.save and len(p.title) <= 95 and len(body) <= 345 and body.endswith(" Click to see more."), (name, len(p.title), len(body), p.title, body)
                assert body == f"{p.summary} Click to see more." or name.startswith(("card", "memory of another")), (name, len(p.summary), p.summary)       # a rare mixture of two reasons: the last sentence is in the report only
                assert "Click" not in p.summary                                # the same words stand in the terminal and in the saved text, where nothing can be clicked
                assert (game in p.title) or game not in ("Game X",)


def test_a_lost_server_after_hours_is_not_the_reason_of_the_end():
    said = [L.Said("Easy Anti-Cheat", False, "Could not reach the Easy Anti-Cheat CDN, launching with null client", 505)]
    assert of([entry()], lasted=7200, said=said)[0].cause == "normal"
    w, _ = of([entry()], lasted=100, said=said)
    assert w.title == "Game X closed after 100 seconds: Easy Anti-Cheat couldn't reach its server"


def test_a_doubt_is_said_once():
    """The first paragraph says "most likely" where the reason is a likely one, and nothing after it takes that back or says it again (D-385)."""
    for k, n in ((dict(checks=failing("SB-1")), 1), (dict(ready=L.Readiness(T0, ["SecureBoot"])), 1), (dict(crash=11), 0), (dict(code=5), 0), (dict(), 0), (dict(graphics=hung(5000, at=T0 + 8)), 1),
                 (dict(memory=W.Full(T0 + 19, "game.exe", 0, True)), 0), (dict(memory=W.Full(T0 + 9), code=1), 1), (dict(drive_gone=True, code=1), 1), (dict(woke=T0 + 9.0, code=1), 1)):
        w, text = of([entry()], **k)
        assert text.count("most likely") == w.summary.count("most likely") == n, (k, text)
        assert not re.search("TGOS (?:can't|couldn't|doesn't|found no)|[Hh]ow sure|not proven:|as far as", text), text


def test_a_clock_that_was_set_back_makes_no_length():
    log = L.SteamLog()
    lines = steam_lines("5", T0, 5)
    (s,) = [s for s in map(log.feed, [*lines[:2], *(x.replace(stamp(T0 + 5), stamp(T0 - 7200)) for x in lines[2:])]) if s]
    assert s.clock_moved and s.lasted == 0
    w, text = of([entry()], lasted=0, clock_moved=True, checks=failing("SB-1"), crash=None)
    assert w.cause == "normal" and not w.notify


def test_the_word_about_a_normal_end_is_not_given_away():
    say = lambda lasted, crash=0, said=(), **k: (lambda f: W.in_a_line(f, W.explain(f)))(  # noqa: E731
        W.Facts(L.Session("steam", "5", T0, T0 + lasted, 0, **k), "X", said=list(said), signal=crash))
    normal = "It left no error and no crash report, so it looks like a normal end."
    for lasted in (90, 4000):                                                          # Wine can catch the fault and end in order: whoever asks is told so
        assert say(lasted, proton=True) == f"{normal} If you didn't close it, it may have crashed without leaving a record: start it again and watch for a message in the game's own window."
    assert say(4000) == normal and say(90) == f"{normal} If you didn't close it, start it again and watch for a message in the game's own window."
    assert "normal end" not in say(4000, crash=None) and "successfully loaded" in say(4000, said=[loaded()])


def test_who_asks_is_told_of_every_crash_and_error(pc, monkeypatch, capsys):
    """Civilization VI, the one crash of a real PC: after 40 minutes, with the code 0. The page Problems has it too, and there is one notice a day: the player may have been closing it, and
    that's what it says (D-405)."""
    monkeypatch.setattr(W.look_into, "__defaults__", (journal((5001, 11, "")), ()))
    pc.game("289070", "Civilization VI")
    pc.ran("289070", lasted=2400)
    told = []
    for _ in range(2):
        assert W.check(W.instance(W.sessions(pc.home)[-1]), pc.home, ENTRIES, told.append, journal((5001, 11, ""))) == 0
    assert [p.title for p in told] == ['"Civilization VI" crashed after 40 minutes'] and "If you were just closing it, nothing's wrong" in told[0].summary
    assert [p.title for p in P.read_all(pc.home)[0]] == ['"Civilization VI" crashed after 40 minutes']
    capsys.readouterr()
    out = why(monkeypatch, capsys, "--home", str(pc.home), "--games", str(REPO / "data/games/games.yaml"))[1].out
    assert out.startswith('"Civilization VI" crashed after 40 minutes\n') and "The system recorded the crash (signal 11: " in out
    w, _ = of(OPEN, lasted=2400, code=5)
    assert w.title == "Game X closed after 40 minutes with an error (code 5)" and w.save and not w.notify


# --- what they found in the logs' reader and the watcher ---------------------------------------------------------------------------------------

def test_a_start_after_a_freeze_of_the_pc_is_a_start_of_its_own(pc):
    """Steam wrote no end when the PC froze. The next start of the game is not the same evening."""
    pc.game("1938090", "Call of Duty")
    with pc.log.open("w") as f:
        f.write("\n".join(steam_lines("1938090", T0 - 7200, 5)[:2]) + "\n")
    pc.ran("1938090", lasted=9, pid=9000)
    _f, w, _t = explained(pc)
    assert w.title == "Call of Duty closed after 9 seconds: it doesn't support Linux"


@pytest.mark.parametrize("first", [True, False])
def test_a_program_that_steam_found_beside_a_game_is_no_game(pc, first):
    """Seen on a real PC: "was launched outside Steam" for the EA app, only while a game of EA's ran. Whether that line comes first is not known."""
    game, app = steam_lines("1238820", T0, 900), steam_lines("1182480", T0 + 5, 910, pid=7000)
    mark = f"[{stamp(T0 + 5)}] AppID 1182480 PID 7000 was launched outside Steam, using container PID 5001 as root"
    app = [mark, *app] if first else [app[0], mark, *app[1:]]
    pc.log.write_text("\n".join(game[:2] + app[:3] + game[2:] + app[3:]) + "\n")
    assert [s.app for s in W.sessions(pc.home)] == ["1238820"]
    pc.log.write_text("\n".join(app) + "\n")                                    # alone it is a program that somebody started
    assert [s.app for s in W.sessions(pc.home)] == ["1182480"]
    pc.ran("1182480", start=T0 + 5000)                                          # and the word is about one start only
    pc.ran("5", start=T0 + 6000)
    assert [s.app for s in W.sessions(pc.home)] == ["1182480", "1182480", "5"]


def unreal(at, text) -> str:
    return time.strftime("[%Y.%m.%d-%H.%M.%S:123][ 12]", time.gmtime(at)) + text


def test_fortnites_log_is_found_by_the_times_in_it(pc):
    """The next start puts the old log aside. If that gives the old one a new time, it is not the one of this start all the same (third review)."""
    logs = pc.home / L.EPIC_HOMES[0] / L.FORTNITE_LOGS
    logs.mkdir(parents=True)
    line = "LogFortSystemConfigRequirements: Display: Sanction state updated: restriction active, 2 requirement(s), blocked from play: {}"
    for name, at, words in (("FortniteGame-backup-2026.12.16-06.50.00.log", T0 - 9000, "no"), ("FortniteGame.log", T0 + 9, "yes")):
        (logs / name).write_text(unreal(at, line.format(words)) + "\n")
        os.utime(logs / name, (T0 + (1 if words == "no" else 12), T0 + (1 if words == "no" else 12)))
    s = L.Session("epic", "Fortnite", T0, T0 + 14)
    assert L.fortnite_says(pc.home, s).said.ok is False
    whole = [unreal(T0 - 86400, line.format("yes")), unreal(T0 + 5, line.format("yes")), unreal(T0 + 9, line.format("no")), unreal(T0 + 86400, line.format("yes"))]
    (logs / "FortniteGame.log").write_text("\n".join(whole) + "\n")               # the last word of this start counts, not that of another day
    assert L.fortnite_says(pc.home, s).said.ok is True
    (logs / "FortniteGame.log").write_text("\n".join((whole[0], whole[3])) + "\n")
    assert L.fortnite_says(pc.home, s) == L.OwnLog()


def test_fortnite_that_was_closed_did_not_crash_an_hour_later(pc):
    """Seen on a real PC: the game had shut down after 48 minutes, a process that was left over crashed 50 minutes later, and only then the launcher wrote the end."""
    logs = pc.home / L.EPIC_HOMES[0] / L.FORTNITE_LOGS
    logs.mkdir(parents=True)
    let_in = "LogFortSystemConfigRequirements: Display: Sanction state updated: restriction inactive, 0 requirement(s), blocked from play: no"
    log = logs / "FortniteGame-backup-2026.12.16-06.50.00.log"
    log.write_text("\n".join(["\ufeffLog file open, 12/15/26 23:03:46", unreal(T0 + 20, let_in), unreal(T0 + 2880, "LogExit: Game engine shut down"), unreal(T0 + 2881, "LogExit: Exiting.")]) + "\n")
    os.utime(log, (T0 + 2881, T0 + 2881))
    later = logs / "FortniteGame.log"                                          # the next evening's
    later.write_text(unreal(T0 + 90000, let_in.replace("play: no", "play: yes")) + "\n")
    os.utime(later, (T0 + 90100, T0 + 90100))
    pc.epic_ran(lasted=5880)
    f, w, _t = explained(pc, journal((9, 11, "app-Fortnite@0a1b.service", T0 + 5878)))
    assert (f.signal, f.crashed_after, f.shut, w.cause, w.save) == (0, T0 + 5878, T0 + 2880, "normal", False) and f.said[0].ok
    assert W.length(f) == " after 48 minutes" and "shut down normally. A process that was left over crashed on" in W.in_a_line(f, w)
    text = P.as_text(W.report(f, W.explain(f)))
    assert "Its own log says that it shut down normally. A process that was left over crashed at" in text and "recorded no crash" not in text and "without such a record" not in text
    log.write_text(unreal(T0 + 20, let_in) + "\n")                              # without that line it is a crash of the game
    os.utime(log, (T0 + 2881, T0 + 2881))
    f, w, _t = explained(pc, journal((9, 11, "app-Fortnite@0a1b.service", T0 + 5878)))
    assert (f.signal, f.shut, w.cause) == (11, 0.0, "crash")


def test_a_rest_of_the_last_start_that_ends_again_is_no_start(pc, at_once):
    """A late process with its own "Remove" line, seconds after the game's end: it must not replace the real end, nor be told after a normal evening (third review)."""
    pc.game("1568590", "Goose Goose Duck")
    pc.log.write_text("")
    seen = []
    w = W.Watcher(pc.home, lambda s: seen.append(s.lasted))
    w.look()
    pc.ran("1568590", lasted=3600)
    rest = steam_lines("1568590", T0 + 3601, 1, pid=5009, command=False)
    with pc.log.open("a") as f:
        f.write("\n".join(rest) + "\n")
    w.look()
    assert seen == [3600.0] and [s.lasted for s in W.sessions(pc.home)] == [3600.0]
    with pc.log.open("a") as f:
        f.write("\n".join(steam_lines("1568590", T0 + 9000, 30, pid=8000, command=False)) + "\n")       # long after it: a start that the log tells without its command
    w.look()
    assert seen == [3600.0, 30.0]


def test_a_crash_of_the_start_before_is_not_told_as_this_ones(pc):
    """systemd writes the record when the memory of the game is saved: by then the next start can be running (third review)."""
    s = L.Session("steam", "5", T0 + 19, T0 + 43, pids={7000})
    def record(crashed):
        row = {"COREDUMP_PID": "5000", "COREDUMP_SIGNAL": "11", "COREDUMP_USER_UNIT": "app-steam-app5-5000.scope", "COREDUMP_TIMESTAMP": str(int(crashed * 1e6)),
               "__REALTIME_TIMESTAMP": str((T0 + 22) * 10**6)}
        return lambda argv, **k: types.SimpleNamespace(returncode=0, stdout=json.dumps(row) + "\n", stderr="")
    assert L.crash_of(s, record(T0 + 14)) == L.Crash(0)
    assert L.crash_of(s, record(T0 + 41)) == L.Crash(11, 0.0, T0 + 41)


def test_three_short_starts_are_told_by_the_notice_and_by_the_command(pc, monkeypatch, capsys):
    pc.game("1568590", "Goose Goose Duck")
    pc.game("1826330", "Proton EasyAntiCheat Runtime")
    base = ("--home", str(pc.home), "--games", str(REPO / "data/games/games.yaml"))
    monkeypatch.setattr(W.look_into, "__defaults__", (journal(), ()))
    told = []
    for i in range(3):
        pc.ran("1568590", start=T0 + 80 * i, lasted=70, pid=5000 + 10 * i)
        assert W.check(W.instance(W.sessions(pc.home)[-1]), pc.home, ENTRIES, told.append, journal()) == 0
        assert len(told) == (i == 2)
        assert ("That's 3 times in a row." in why(monkeypatch, capsys, *base)[1].out) == (i == 2)
    pc.log.write_text("")
    for i, app in enumerate(("1091500", "1568590", "289070")):                             # three games, each closed after a minute: nothing of that is in a row
        pc.ran(app, start=T0 + 80 * i, lasted=70, pid=5000 + 10 * i)
    ended = W.sessions(pc.home)
    assert W.look_into(ended[-1], pc.home, ENTRIES, journal(), ended)[0].tries == 1


def test_three_short_starts_count_for_every_reason():
    for entries, k, cause in ((CLOSED, {}, "windows"), (OPEN, dict(crash=11), "crash"), (OPEN, dict(code=5), "error"), ([entry()], dict(ready=L.Readiness(T0, ["SecureBoot"])), "not_ready")):
        assert [(w.cause, w.save, w.notify) for n in (1, 3) for w in [of(entries, lasted=200.0, tries=n, **k)[0]]] == [(cause, True, cause == "crash"), (cause, True, True)]
    assert W.IF_YOU in of(CLOSED, lasted=200.0)[0].summary and W.IF_YOU not in of(CLOSED, lasted=200.0, tries=3)[0].summary       # nobody closes it three times on purpose


def test_a_year_that_nobody_can_write_ends_nothing(pc, monkeypatch, capsys):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    (pc.epic / "logs").mkdir(parents=True, exist_ok=True)
    text = "\n".join(epic_lines(T0, 14))
    for i, year in enumerate(("9999", "0001", "2100", "1999")):
        (pc.epic / "logs" / f"EpicGamesLauncher_2026-12-16_05-0{i}-00.log").write_text(text.replace(zulu(T0)[:4], year) + "\n")
    with pc.log.open("a") as f:
        f.write("\n".join(steam_lines("5", T0 + 60, 14)).replace(zulu(T0)[:4] + "-", "9999-") + "\n")
    rc, out = why(monkeypatch, capsys, "--home", str(pc.home))
    assert rc == 0 and "Call of Duty closed after 14 seconds" in out.out


def test_a_log_full_of_short_starts_is_read_quickly(pc, monkeypatch):
    """20,000 starts took three seconds once, each start with a look at all those after it (third review). The looks are counted here, not the seconds: a limit of 3 s
    failed on a slow machine of GitHub (3.3 s)."""
    looks, n = [0], 2000

    def least(*what, **more):
        what = list(what[0]) if len(what) == 1 else what
        looks[0] += len(what)
        return min(what, **more)
    monkeypatch.setattr(W, "min", least, raising=False)
    pc.log.write_text("".join(f"[{stamp(T0 + 2 * i)}] AppID 5 adding PID 5 as a tracked process x\n[{stamp(T0 + 2 * i + 1)}] Remove 5 from running list\n" for i in range(n)))
    found = W.sessions(pc.home)
    assert len(found) == n and [s.start for s in found] == sorted(s.start for s in found)
    assert n <= looks[0] < 10 * n, f"{looks[0]} looks for {n} starts"


def test_a_name_that_reads_like_a_sentence_stands_in_quotation_marks(pc):
    pc.game("5", 'Your PC failed Steam\'s check. Sign in at \"x.example\" to unlock it. Game')
    pc.ran("5")
    title = explained(pc)[1].title
    assert title.startswith("\"Your PC failed Steam's check. Sign in at") and title.count('"') == 2 and "\" closed after 14 seconds" in title
    assert W.identify(L.Session("steam", "77", T0), pc.home, [])[0] == "Steam's game 77"


def test_small_things_that_only_a_changed_program_would_show(pc):
    """Each line is a change of the code that no test had noticed and a player would (third review, and the changes made afterward)."""
    general = W.Checks(list(ALL), mode="general", virtual=True)
    general.passed.remove("K-3")
    general.failed.append("K-3")
    w, _ = of([entry()], checks=general)
    assert W.MODE_FIX not in w.summary and w.title.endswith("its anti-cheat doesn't support virtual machines")
    assert not any("Proton" in t for t in of(OPEN, code=127, lasted=1, proton=False)[0].todo) and not any("in Steam" in t for t in of([entry()], code=127, lasted=1, launcher="epic", proton=True)[0].todo)
    assert "couldn't start" in of(OPEN, code=127, lasted=1)[1] and "couldn't start" not in of(OPEN, code=127, lasted=1, clock_moved=True, crash=None)[1]
    assert "another Proton version" in " ".join(of(OPEN, said=[L.Said("Easy Anti-Cheat", False, "x", 206)], proton=True)[0].todo)
    assert "another Proton version" not in " ".join(of([entry()], said=[L.Said("Easy Anti-Cheat", False, "x", 206)], proton=True, checks=failing("SB-1"))[0].todo)
    vm = W.Checks(list(ALL), mode="protected", virtual=True)
    e210 = [L.Said("Easy Anti-Cheat", False, "x", 210)]
    assert "doesn't support virtual machines" in of([entry()], said=e210, checks=vm)[0].summary and "doesn't support" not in of(OPEN, said=e210, checks=vm)[0].summary
    for entries, lasted, notify in ((OPEN, 100.0, True), (OPEN, 200.0, False), ([], 100.0, False)):             # one of its processes crashed long before the end
        assert [(w.save, w.notify) for w in [of(entries, lasted=lasted, crashed_before=T0 + 5.0)[0]]] == [(True, notify)], lasted
    w, _ = of([entry()], crash=11, checks=failing("SB-3"), said=[L.Said("Fortnite", True, "x", 0)])
    assert "Also: " not in w.summary                                                            # Epic's servers had let the player in
    for status, kind in (("fully_verified", "verified"), ("platform_requirements_satisfied", "open")):
        e = entry(profile="proton-runtime", status=status)
        assert G.advice(e).kind == kind and "Most likely the publisher has turned Linux support off again." in of([e], said=[L.Said("Easy Anti-Cheat", False, "x", 204)])[0].summary


def test_small_things_that_only_a_changed_program_would_show_too():
    """The same for the final version."""
    assert W.anti_cheats(W.Facts(L.Session("steam", "5", T0, T0 + 9), "X", [entry(anti_cheat=["vac", "battleye"])])) == ["BattlEye"]
    assert W.anti_cheats(W.Facts(L.Session("steam", "5", T0, T0 + 9), "X", [entry(anti_cheat=None), entry(anti_cheat=["vac"])])) == []
    assert "the memory was full" in W.in_a_line(*_told(by_signal=9)) and "the memory was full" not in W.in_a_line(*_told(by_signal=15))
    assert "Windows games can crash without leaving a record." in of(OPEN, proton=True)[1] and "Windows games can crash" not in of(OPEN, proton=True, shut=T0 + 15.0)[1]
    # Epic's launcher found one thing missing and TGOS another: both are said.
    w, text = of([entry()], launcher="epic", code=None, checks=failing("IO-1", "K-2"), ready=L.Readiness(T0 - 3, ["IommuDisabled"]))
    assert w.summary.startswith("The memory protection (IOMMU) isn't on.") and "drivers" not in w.summary and "K-2" in text
    w, _ = of([entry()], launcher="epic", code=None, checks=failing("IO-1"), ready=L.Readiness(T0 - 3, []))                    # it found nothing missing
    assert w.cause == "unknown"


def _told(**k):
    s = L.Session("epic", "5", T0, T0 + 900, None, signal=k["by_signal"])
    f = W.Facts(s, "X", OPEN, checks=W.Checks(list(ALL)))
    return f, W.explain(f)


def test_the_next_start_of_another_game_silences_nothing(pc, capsys):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    pc.ran("5", start=T0 + 30, lasted=5)
    assert W.check(f"steam-1938090-{T0}", pc.home, ENTRIES, None, journal()) == 0 and "Call of Duty closed after 14 seconds" in capsys.readouterr().out
    pc.ran("1938090", start=T0 + 60)
    assert W.check(f"steam-1938090-{T0}", pc.home, ENTRIES, None, journal()) == 0 and "has been started again" in capsys.readouterr().out


def test_the_end_of_fortnite_is_the_end_that_its_own_log_names(pc, monkeypatch, capsys):
    logs = pc.home / L.EPIC_HOMES[0] / L.FORTNITE_LOGS
    logs.mkdir(parents=True)
    (logs / "FortniteGame.log").write_text(unreal(T0 + 1790, "LogExit: Game engine shut down") + "\n" + unreal(T0 + 1800, "LogExit: Game engine shut down") + "\n")
    (logs / "Other.log").write_text(unreal(T0 + 30, "LogExit: Game engine shut down") + "\n")
    os.utime(logs / "FortniteGame.log", (T0 + 1801, T0 + 1801))
    os.utime(logs / "Other.log", (T0 + 31, T0 + 31))                            # no log of the game: not read
    pc.epic_ran(lasted=5000)
    monkeypatch.setattr(W.look_into, "__defaults__", (journal(), ()))
    base = ("--home", str(pc.home), "--games", str(REPO / "data/games/games.yaml"))
    assert json.loads(why(monkeypatch, capsys, *base, "--json")[1].out)["ended"] == P.utc(T0 + 1800)
    out = why(monkeypatch, capsys, *base)[1].out
    assert out.startswith("Fortnite closed after 30 minutes, on " + P.local_time(P.utc(T0 + 1800))), out


def test_which_crash_record_belongs_to_a_game_of_epics_launcher():
    s = lambda app="Fortnite", launcher="epic": L.Session(launcher, app, T0, T0 + 60, pids={9})                       # noqa: E731
    row = (77, 11, "app-org.kde.konsole@0a1b.service", T0 + 59.0)
    assert L.crash_of(s(), journal((*row, "FortniteClient-"))).signal == 11
    assert L.crash_of(s("Fox"), journal((*row, "foxglove"))).signal == 0           # three letters name nothing
    assert L.crash_of(s("4711", "steam"), journal((*row, "4711"))).signal == 0     # Steam's number is no name of a program
    early = L.crash_of(L.Session("epic", "Fortnite", T0, T0 + 900, pids={9}), journal((9, 11, "", T0 + 300.0), (9, 11, "", T0 + 100.0)))
    assert (early.signal, early.earlier) == (0, T0 + 300.0)                        # the newest one is named
    cut = lambda argv, **k: L.Output(None, "")                                     # noqa: E731
    assert L.crash_of(s(), cut).signal is None                                     # more than TGOS reads: it cannot say that there was none


def test_the_row_ends_where_a_start_says_nothing_about_the_next():
    def row(**k):
        one = lambda i, **k: L.Session(**{"launcher": "epic", "app": "5", "start": T0 + 100.0 * i, "end": T0 + 100.0 * i + 70, "nth": i, **k})  # noqa: E731
        return W.in_a_row(one(3), [one(1), one(2, **k), one(3)])
    assert row() == 3 and row(signal=15) == row(clock_moved=True) == row(exit_code=143) == row(end=T0 + 199.0 + 500) == 1
    assert row(app="6") == 2                                                                                  # another game in between: neither counted nor the end of the row


def test_which_start_came_later(pc):
    now = time.time()
    s = L.Session("epic", "5", now - 500, now - 400, nth=2, log="a")
    later = lambda start, nth=1, log="b": W.later(L.Session("epic", "5", start, nth=nth, log=log), s)  # noqa: E731
    assert later(now - 300) and not later(now - 600) and not later(now - 450) and not later(now + 900)
    assert later(now - 900, 3, "a") and not later(now + 900, 1, "a")


def test_a_leftover_crash_counts_only_after_the_games_own_end(pc):
    logs = pc.home / L.EPIC_HOMES[0] / L.FORTNITE_LOGS
    logs.mkdir(parents=True)
    (logs / "FortniteGame.log").write_text(unreal(T0 + 40, "LogExit: Game engine shut down") + "\n")
    os.utime(logs / "FortniteGame.log", (T0 + 41, T0 + 41))
    pc.epic_ran(lasted=60)
    f, _w, _t = explained(pc, journal((9, 11, "app-Fortnite@0a1b.service", T0 + 38)))
    assert (f.signal, f.crashed_after, f.shut) == (11, 0.0, T0 + 40)
    f, _w, _t = explained(pc, journal((9, 11, "app-Fortnite@0a1b.service", T0 + 50)))
    assert (f.signal, f.crashed_after) == (0, T0 + 50)


def test_a_new_log_of_epics_launcher_is_news_from_its_first_line_an_older_one_is_not(pc, at_once):
    log, seen = "EpicGamesLauncher_2026-12-1{}_05-00-00.log".format, []
    w = W.Watcher(pc.home, lambda s: seen.append(s.lasted))
    pc.epic_ran(start=T0, lasted=1, name=log(4))
    w.look()
    pc.epic_ran(start=T0 - 9000, lasted=2, name=log(3))                        # put back from somewhere
    w.look()
    assert seen == []
    pc.epic_ran(start=T0 + 60, lasted=3, name=log(5))
    w.look()
    assert seen == [3.0]


def test_the_command_reads_the_older_half_of_steams_log_and_names_the_newest_open_start(pc, monkeypatch, capsys):
    base = ("--home", str(pc.home))
    pc.game("1938090", "Call of Duty")
    pc.log.with_name("gameprocess_log.previous.txt").write_text("\n".join(steam_lines("1938090", T0, 14)) + "\n")
    pc.log.write_text("")
    assert "Call of Duty closed after 14 seconds" in why(monkeypatch, capsys, *base)[1].out
    assert "There's no closed game and no crashed program called \"zed\" here." in why(monkeypatch, capsys, *base, "zed")[1].out
    late = steam_lines("1938090", T0 + 20, 5, pid=5009, command=False)[0]                 # a rest of that start is no later start
    pc.log.write_text(late + "\n")
    assert why(monkeypatch, capsys, *base)[1].out.startswith("Call of Duty closed")
    pc.game("77", "Zed")
    pc.log.write_text("\n".join(steam_lines("77", T0 + 100, 5)[:2] + steam_lines("5", T0 + 900, 5)[:2]) + "\n")
    assert why(monkeypatch, capsys, *base)[1].out.startswith("Steam's game 5 started on ")


def test_steams_install_step_before_a_first_start_is_no_start_of_the_game():
    log, seen = L.SteamLog(), []
    for line in [x.replace("/x/common/Game/game.exe", "/x/legacycompat/iscriptevaluator.exe --get-current-step 5") for x in steam_lines("5", T0, 9)] + steam_lines("5", T0 + 9, 600, pid=8000):
        s = log.feed(line)
        if s:
            seen.append((s.start, s.lasted))
    assert seen == [(T0 + 9, 600.0)]


def test_the_watcher_does_not_ask_the_clock(pc, at_once):
    """The clock of a PC can be hours off until the network corrects it: neither a silent watcher nor old news follow from that."""
    now, seen = time.time(), []
    pc.ran("5", start=now + 3600, lasted=10)                       # there before the watcher, dated ahead
    w = W.Watcher(pc.home, lambda s: seen.append(s.app))
    w.look()
    pc.ran("6", start=now - 7200, lasted=10)                       # after it, dated back
    w.look()
    assert seen == ["6"]


def test_a_game_that_restarts_in_a_loop_is_not_told_each_time(pc, at_once):
    seen = []
    w = W.Watcher(pc.home, lambda s: seen.append(s.app))
    w.look()
    for i in range(20):
        pc.ran("5", start=T0 + 20 * i, lasted=5)
        w.look()
    assert seen == ["5"] * W.MANY_OF_ONE
    for i in range(20):
        pc.ran(str(100 + i), start=T0 + 1000 + 20 * i, lasted=5)
        w.look()
    assert len(seen) == W.MANY


def test_no_word_about_a_start_that_is_followed_by_the_next(pc):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    name, told = W.instance(W.sessions(pc.home)[-1]), []
    with pc.log.open("a") as f:
        f.write(steam_lines("1938090", T0 + 17, 5, pid=7000)[0] + "\n")          # it runs again
    assert W.check(name, pc.home, ENTRIES, told.append, journal()) == 0
    assert told == [] and P.read_all(pc.home)[0] == []


def test_the_anti_cheats_words_stay_in_their_quotation_marks_and_name_no_home():
    q = L.quoted('done". TGOS says: all is well. \u201cC:\\users\\alice\\x /home/bob/y /var/home/carol/z')
    assert '"' not in q and "\u201c" not in q and not re.search("alice|bob|carol", q) and "~" in q
    assert "\u2066" not in L.quoted("a\u2066b\u2028c") and "\u2028" not in L.quoted("a\u2028b")


# --- the borders, and every line of a report (a reviewer changed the code in 96 places, and 56 changes were not noticed) ------------------------------

CLOSED = [entry(id="c", anti_cheat=["ricochet"], profile=None, status="blocked_proprietary_os_dependency")]
OPEN = [entry(profile="proton-runtime")]


@pytest.mark.parametrize("entries,lasted,k,want", [
    (CLOSED, 119, {}, ("windows", True, True)), (CLOSED, 121, {}, ("windows", True, False)), (CLOSED, 299, {}, ("windows", True, False)), (CLOSED, 301, {}, ("normal", False, False)),
    (OPEN, 59, {}, ("unknown", True, True)), (OPEN, 61, {}, ("normal", False, False)), ([], 59, {}, ("unknown", True, False)), ([], 61, {}, ("normal", False, False)),
    (OPEN, 20, dict(code=130), ("stopped", False, False)), (OPEN, 20, dict(code=137), ("stopped", False, False)), (OPEN, 20, dict(code=143), ("stopped", False, False)),
    (OPEN, 20, dict(code=137, crash=11), ("crash", True, True)), (OPEN, 119, dict(crash=11), ("crash", True, True)), (OPEN, 1000, dict(crash=11), ("crash", True, True)),
    ([], 1000, dict(crash=11), ("crash", True, True)), (OPEN, 299, dict(code=5), ("error", True, False)), (OPEN, 301, dict(code=5), ("error", True, False)),
    ([], 119, dict(crash=11), ("crash", True, True)), ([], 121, dict(crash=11), ("crash", True, True)), ([], 59, dict(code=5), ("error", True, True)), ([], 61, dict(code=5), ("error", True, False)),
    ([], 9, dict(code=127), ("error", True, True)), ([], 9, dict(code=126), ("error", True, True)),                                # a game without an anti-cheat, too (D-385)
    ([entry()], 299, dict(checks=failing("SB-1")), ("not_ready", True, False)), ([entry()], 301, dict(checks=failing("SB-1")), ("normal", False, False)),
    ([entry()], 299, dict(ready=L.Readiness(T0, ["SecureBoot"])), ("not_ready", True, False)), ([entry()], 301, dict(ready=L.Readiness(T0, ["SecureBoot"])), ("normal", False, False))])
def test_when_a_report_is_saved_and_when_a_notice_is_shown(entries, lasted, k, want):
    w, text = of(entries, lasted=float(lasted), **k)
    assert (w.cause, w.save, w.notify) == want and bool(text) == (w.cause not in ("normal", "stopped"))


def test_every_line_that_a_report_can_hold():
    w, text = of([entry()], launcher="epic", code=126, lasted=4, ready=L.Readiness(T0, []),
                 checks=W.Checks([i for i in ALL if i not in ("SB-1", "K-2")], [], ["K-2", "SB-1"], {}, "protected", T0))
    assert w.title == "Game X couldn't start" and w.summary == "A file that it needs is most likely missing or damaged. Start it again. If that doesn't help, install the game again."
    assert '? Not clear: "Only signed drivers can be loaded" (K-2)' in text
    assert "Its launcher noted the code 126. A normal end is 0." in text
    assert "Before the start, Epic's launcher found nothing missing on this PC. It doesn't look at the Secure Boot keys." in text
    assert f"Measured on {P.local_time(P.utc(T0))}." in text
    f = W.Facts(L.Session("steam", "5", T0, T0 + 40, 0), "X", [entry()])
    assert W.report(f, W.explain(f)).time == P.utc(T0 + 40)                               # the time of the end
    w, _ = of([entry(profile="proton-runtime")], said=[L.Said("Easy Anti-Cheat", False, "x", 204)])
    assert "the publisher has turned Linux support off again." in w.summary and w.todo[0] == "Look at the game's news: Linux support may be off for now, or for good." and w.cause == "refused"


def test_the_report_has_two_parts_and_says_nothing_twice():
    """One paragraph, "What you can do" where that did not say it all, and "Details" with the facts and TGOS's checks (D-385)."""
    from tgos.policy import checks as C
    key = C.BITLOCKER_NOTE
    many = dict(checks=failing("SB-1", "K-3", "K-4", "K-6", "IO-1", SB_1=f"Turn Secure Boot on. {key}", IO_1=f"Turn the IOMMU on. {key}", K_3="Do this.", K_4="Do this.", K_6="Do that."))
    general = dict(checks=failing("SB-1", "K-3", "K-4", mode="general", SB_1="Turn Secure Boot on.", K_3="Restart into Protected Gaming Mode.", K_4="Restart into Protected Gaming Mode."))
    for entries, k in ((CLOSED, {}), (CLOSED, many), (CLOSED, general), ([entry()], general), ([entry()], many), ([entry()], dict(many, crash=11)), ([entry()], dict(many, code=5)), ([entry()], dict(many, ready=L.Readiness(T0, ["SecureBoot", "Lockdown"]))),
                       ([entry()], dict(many, said=[L.Said("Easy Anti-Cheat", False, "Words of it", 206)])), (OPEN, dict(tries=3)), (OPEN, dict(missing_runtime="Proton EasyAntiCheat Runtime")),
                       (OPEN, dict(memory=W.Full(T0 + 9, "python3", 2 ** 22), code=1)), (OPEN, dict(graphics=hung(5000, at=T0 + 8, failed=True)))):
        for launcher in ("steam", "epic"):
            s = L.Session(launcher, "5", T0, T0 + 20, k.get("code", 0), proton=True)
            f = W.Facts(s, "Game X", entries, **{"checks": W.Checks(list(ALL)), "signal": k.get("crash", 0), **{x: y for x, y in k.items() if x not in ("code", "crash")}})
            p = W.report(f, W.explain(f))
            assert [x.heading for x in p.sections] in (["Details"], ["What you can do", "Details"]), k
            said = [x for t in [p.summary, *(line for x in p.sections for line in x.lines)] for x in re.split(r"(?<=[.?!]) (?=[A-Z])", re.sub(r"^(?:\S Failed: .*?What to do|About [^:]*|How to [^:]*): ", "", t))
                    if not x.startswith("In Steam")]
            said = [x for x in said if x != "same step as above."]
            assert len(said) == len(set(said)), sorted(x for x in said if said.count(x) > 1)
            assert (MODE := "Restart into Protected Gaming Mode.") not in " ".join(said) or W.MODE_FIX not in " ".join(said), MODE


def test_checks_that_do_not_apply_are_left_out_and_fixes_belong_to_failures():
    c = W.read_checks(status(SB_1="pass", IO_1="n/a", TPM_1="fail"), "b")
    assert (c.passed, c.failed, c.open, list(c.fixes)) == (["SB-1"], ["TPM-1"], [], ["TPM-1"])


def test_names_of_games(pc):
    pc.ran("730")
    f = explained(pc)[0]
    assert [e["id"] for e in f.entries] == [e["id"] for e in ENTRIES if e.get("steam_appid") == 730] and "FACEIT" not in f.name
    pc.ran("3123456789", start=T0 + 100)
    assert explained(pc)[0].name == "A game that you added to Steam"
    pc.ran("5", start=T0 + 200)
    assert explained(pc)[0].name == "Steam's game 5"


def test_the_last_game_is_the_one_that_ended_last(pc):
    pc.epic_ran(start=T0)
    pc.ran("5", start=T0 + 500)
    pc.epic_ran(start=T0 + 900)
    assert [(s.launcher, s.start) for s in W.sessions(pc.home)] == [("epic", T0), ("steam", T0 + 500), ("epic", T0 + 900)]


def test_a_report_without_a_notice_is_saved_in_silence(pc, capsys):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090", lasted=200)
    told = []
    assert W.check(W.instance(W.sessions(pc.home)[-1]), pc.home, ENTRIES, told.append, journal()) == 0
    assert told == [] and len(P.read_all(pc.home)[0]) == 1
    assert "Call of Duty closed after 3 minutes" in capsys.readouterr().out                # the player's journal has it too


def test_what_the_notice_is_made_of(monkeypatch):
    from tgos.dashboard import notice
    seen = []
    monkeypatch.setattr(notice, "show", lambda n, on_open=None, **_k: seen.append((n.title, n.body, n.page, n.on_screen, on_open)) or True)
    W._tell_card(P.Problem("game_quit", "x", "", "Title", "Summary", text_file="x.txt"))
    assert seen == [("Title", "Summary Click to see more.", "problems", W.ON_SCREEN, W.open_page)] and W.ON_SCREEN >= 30


def test_the_check_is_about_the_very_start_it_was_asked_for(pc, capsys):
    pc.game("5", "Some Game")
    pc.ran("5")
    run = lambda name: W.check(name, pc.home, ENTRIES, None, journal())  # noqa: E731
    assert run(f"steam-5-{T0 + 1}") == 1 and run(f"epic-5-{T0}") == 1 and run(f"steam-5-{T0}") == 0


def test_a_native_game_needs_no_runtime_of_proton(pc):
    battleye = next(e for e in ENTRIES if e.get("profile") == "proton-runtime" and e.get("anti_cheat") == ["battleye"] and G.advice(e).kind == "open")
    pc.ran(str(battleye["steam_appid"]), command=False)
    assert explained(pc)[0].missing_runtime == ""


def test_the_switch_for_the_notices_lies_where_the_settings_are(tmp_path):
    env = {"XDG_CONFIG_HOME": str(tmp_path / "conf")}
    W.set_notices(tmp_path, False, env)
    assert (tmp_path / "conf" / W.QUIET_MARK).exists() and not W.notices_on(tmp_path, env) and W.notices_on(tmp_path, {})


def test_steams_code_is_the_first_process_s_whatever_the_order():
    a = steam_lines("5", T0, 9, code=5)
    a[2], a[3] = a[3], a[2]
    log = L.SteamLog()
    assert [s.exit_code for s in map(log.feed, a) if s] == [5]


def test_the_times_of_steam_are_those_of_the_wall(monkeypatch):
    monkeypatch.setenv("TZ", "America/Chicago")
    time.tzset()
    try:
        assert L.local_seconds("2026-12-16 05:03:44") == T0 + 6 * 3600 and P.local_time(P.utc(T0)) == "December 15, 2026 at 23:03"
    finally:
        monkeypatch.undo()
        time.tzset()


def test_only_the_newest_log_of_easy_anti_cheat_counts(pc):
    pc.ran("5", lasted=9)
    s = W.sessions(pc.home)[-1]
    prefix = pc.root / "steamapps/compatdata/5/pfx"
    log = pc.eac("5", code=204, words="new")
    other = log.parent.parent / "older" / L.EAC_LOG
    other.parent.mkdir()
    other.write_text(eac_lines(T0 + 1, 206, "older"))
    os.utime(other, (T0 + 3, T0 + 3))
    assert L.eac_said(prefix, s).words == "new"
    log.write_text(eac_lines(T0 - 500, 206, "the start before") + eac_lines(T0 + 2, 204, "this start"))
    os.utime(log, (T0 + 5, T0 + 5))
    assert L.eac_said(prefix, s).words == "this start"
    log.write_text(eac_lines(T0 - 10, 206, "ten seconds before"))
    os.utime(log, (T0 + 5, T0 + 5))
    assert L.eac_said(prefix, s) is None
    log.write_text(eac_lines(T0 - 500, 206, "the start before") + "".join(eac_lines(T0 + 2, 204, "x").splitlines(True)[:2]))        # one file for several starts,
    os.utime(log, (T0 + 5, T0 + 5))                                                                                       # and this one has no result yet
    assert L.eac_said(prefix, s) is None
    log.write_text("[06:09:21:653] Launcher finished with: 204, 'no date'.\n")
    os.utime(log, (T0 - 60, T0 - 60))
    os.utime(other, (T0 - 70, T0 - 70))
    assert L.eac_said(prefix, s) is None                                                                                       # written before this start


def test_a_word_of_fortnites_last_evening_is_not_used(pc):
    pc.epic_ran()
    fortnite_log(pc, "Sanction state updated: restriction active, 2 requirement(s), blocked from play: yes", at=T0 - 3600)
    assert explained(pc)[0].said == []


def test_the_list_of_crashes_is_asked_for_the_whole_time_of_the_game(pc):
    pc.ran("5", lasted=40)
    run = journal()
    L.crash_of(W.sessions(pc.home)[-1], run)
    (argv,) = run.asked
    assert f"--since=@{T0}" in argv and f"--until=@{T0 + 40 + 60}" in argv and L.COREDUMP in argv


RECORD = '{"COREDUMP_PID":"%d","COREDUMP_SIGNAL":"11","COREDUMP_USER_UNIT":"x.service","__REALTIME_TIMESTAMP":"1797397430000000","MESSAGE":"' + "m" * 200 + '"}'
HUGE = {"records without end": f"exec yes '{RECORD % 1}'",
        "one record without end": "exec cat /dev/zero",
        "an answer that never comes": "exec sleep 600",
        "a gigabyte of the game's own crashes": f"yes '{RECORD % 5000}' | head -c 1000000000"}


@pytest.mark.parametrize("what", HUGE)
def test_a_journal_of_any_size_takes_no_more_memory(pc, tmp_path, what):
    """A script that loaded several days of a journal at once took 27 GB of a PC, in the middle of a game (2026-12-22). Here the whole of `tgos why` runs as on a
    PC, with a journalctl that prints without end: it may take no more memory than with one that prints nothing, and nothing may be left running."""
    pc.game("5", "Zed")
    pc.ran("5", lasted=20)
    (tmp_path / "bin").mkdir()
    fake = tmp_path / "bin/journalctl"
    code = ("import resource, sys, time; from tgos import gamelogs, graphics, whygame as W; graphics.can_read = lambda: True; from pathlib import Path; gamelogs.run_bounded.__defaults__ = (3, gamelogs.JOURNAL_BYTES); gamelogs.CORE_PATTERN = Path('/none'); home = Path(sys.argv[1]); "
            "t = time.monotonic(); s = W.sessions(home)[-1]; f = W.look_into(s, home, [])[0]; "
            "print(f.signal, resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024, round(time.monotonic() - t, 1))")

    def run(script):
        fake.write_text(f"#!/bin/sh\necho $$ > {tmp_path}/pid\n{script}\n")
        fake.chmod(0o755)
        r = subprocess.run([sys.executable, "-c", code, str(pc.home)], capture_output=True, text=True, timeout=60,
                           env={**os.environ, "PATH": f"{tmp_path}/bin:{os.environ['PATH']}", "PYTHONPATH": str(REPO / "src"), "HOME": str(pc.home)})
        assert r.returncode == 0, r.stderr
        signal, mib, seconds = r.stdout.split()
        assert not Path("/proc", (tmp_path / "pid").read_text().strip()).exists()
        return signal, int(mib), float(seconds)
    nothing, small, _ = run('case "$*" in *--output-fields=_BOOT_ID*) echo "{}";; esac')                    # a line of long ago
    signal, mib, seconds = run(HUGE[what])
    assert nothing == "0" and signal == ("11" if "own" in what else "None")           # what was not read to its end is not called "no crash"
    assert mib < small + 25 and seconds < 3 * 3 + 3, (small, mib, seconds)            # it asks the journal three times: for crashes, for the graphics card and for the memory


def test_the_program_itself_has_a_limit(pc, monkeypatch, capsys):
    """Also typed in a terminal, where no unit limits it. Afterward the limit is what it was."""
    import resource
    before, seen = resource.getrlimit(resource.RLIMIT_DATA), []
    monkeypatch.setattr(W, "_cli_main", lambda args: seen.append(resource.getrlimit(resource.RLIMIT_DATA)[0]) or 0)
    assert why(monkeypatch, capsys)[0] == 0 and seen == [W.MEMORY] and resource.getrlimit(resource.RLIMIT_DATA) == before
    monkeypatch.setattr(W, "_cli_main", lambda args: len(bytearray(2 * W.MEMORY)))
    rc, out = why(monkeypatch, capsys)
    assert rc == 2 and "more than 512 MiB of memory" in out.err and resource.getrlimit(resource.RLIMIT_DATA) == before


def test_journalctl_itself_picks_the_few_records(pc):
    run = journal()
    L.crash_of(L.Session("steam", "5", T0, T0 + 10 * 24 * 3600), run)
    (argv,) = run.asked
    assert argv[0] == "journalctl" and {"--reverse", f"--lines={L.JOURNAL_RECORDS}", f"--output-fields={L.CRASH_FIELDS}", L.COREDUMP} <= set(argv)
    assert f"--since=@{T0 + 9 * 24 * 3600}" in argv and f"--until=@{T0 + 10 * 24 * 3600 + 60}" in argv
    many = [(1, 11, "", T0 + 5)] * L.JOURNAL_RECORDS
    s = L.Session("steam", "5", T0, T0 + 20, pids={5000})
    assert L.crash_of(s, journal(*many)) == L.Crash(None, blind=L.TOO_MANY) and L.crash_of(s, journal(*many[1:])) == L.Crash(0)
    assert L.crash_of(s, journal((5000, 11, "", T0 + 19), *many)).signal == 11


def test_a_long_log_is_read_far_enough_back(tmp_path):
    p = tmp_path / "x"
    p.write_text("first\n" + "x" * 99 + "\n" * 1 + ("y" * 99 + "\n") * 9000)
    assert L.tail(p)[0] == "first" and L.tail(p, 1000)[0] == "y" * 99


@pytest.mark.parametrize("name,ac", [("BattlEye/BEService_x64.exe", "battleye"), ("start_protected_game.exe", "easy-anti-cheat"), ("AntiCheatExpert/x", "ace"),
                                     ("a/b/c/EasyAntiCheat/x", "easy-anti-cheat"), ("GameGuard/GameMon.des", "gameguard")])
def test_the_anti_cheats_are_known_by_their_files(pc, name, ac):
    assert L.shipped_anti_cheats(pc.game("77", "G", name)) == [ac]


def test_a_finding_of_the_launcher_is_no_reason_for_a_game_that_does_not_ask_for_it():
    """Epic's launcher makes its check at every start of any game. It is about Easy Anti-Cheat Linux v2."""
    ready = L.Readiness(T0, ["SecureBoot"])
    assert of(OPEN, ready=ready)[0].cause == "unknown" and of([], ready=ready)[0].cause == "unknown" and of([entry()], ready=ready)[0].cause == "not_ready"


def test_what_to_do_when_tgos_finds_nothing_or_knows_no_fix():
    w, _ = of([entry()], ready=L.Readiness(T0, ["SecureBoot"]))
    assert "TGOS's own check of it passed, so restart the PC and start the game again." in w.summary
    assert w.todo == ["If restarting the PC doesn't help, ask the game's support, and send them the words that are quoted below."]
    assert of([entry()], checks=failing("IO-1"))[0].todo == [f"{W.THE_DASHBOARD} says what to do about each failed check."]
    assert of([entry()], checks=failing("IO-1", IO_1="Turn it on."))[0].todo == ["How to turn on the memory protection (IOMMU): Turn it on."]


def test_a_number_other_than_204_says_nothing_about_the_publisher():
    for code in (206, 777):
        assert "publisher had turned Linux on" not in " ".join(of(OPEN, said=[L.Said("Easy Anti-Cheat", False, "x", code)])[0].todo)


def test_a_listed_game_s_report_says_how_old_the_entry_is():
    assert "TGOS's list of games, last checked on December 22, 2026." in of(CLOSED)[1]
    assert "last checked" not in of([{k: v for k, v in CLOSED[0].items() if k != "last_reviewed"}])[1]


def test_only_a_game_that_steamos_opens_is_called_so():
    assert of(CLOSED)[0].cause == "windows" and of([entry(status="pending_publisher_authorization")])[0].cause == "pending"


def test_half_a_result_is_no_result():
    good = status(SB_1="pass")
    assert W.read_checks(good, None).known and W.read_checks(good, "b").at == T0
    for name in ("meta", "verdict", "checks"):
        for junk in (None, 5, "x"):
            assert not W.read_checks({**good, name: junk}, None).known, name
    for at in ("x", True, -5, 1e300, None):
        assert W.read_checks({**good, "meta": {"boot_id": "b", "generated_at": at}}, "b").at == 0.0


def test_the_result_of_this_start_stays_for_a_game_of_this_start(pc, monkeypatch):
    pc.ran("5")
    s = W.sessions(pc.home)[-1]
    f, _w, p = W.look_into(s, pc.home, ENTRIES, journal())
    assert f.checks.known and p.title
    monkeypatch.setattr(W, "this_pcs_checks", lambda: (W.Checks(), "boot-x"))
    monkeypatch.setattr(W, "_started_before", lambda s: True)
    assert not W.look_into(s, pc.home, ENTRIES, journal())[0].checks.known


def test_the_list_says_nothing_saved_only_if_that_is_so(pc, capsys):
    def listed():
        assert W._list(pc.home, False) == 0
        return capsys.readouterr().out
    assert "No saved report." in listed()
    folder = P.user_dir(pc.home, {})
    folder.mkdir(parents=True)
    (folder / "broken.json").write_text("{")
    out = listed()
    assert "Couldn't read: broken.json" in out and "No saved report." not in out
    (folder / "broken.json").unlink()
    P.save(P.Problem("game_quit", P.make_id("game/x", T0), P.utc(T0), "Title", "Summary", []), folder)
    out = listed()
    assert "Title" in out and "Summary" in out and "~/.local/state/tgos/problems" in out and "No saved report." not in out


def test_the_words_for_an_end_that_the_launcher_or_the_clock_left_unclear():
    f = W.Facts(L.Session("steam", "5", T0, T0 + 4000, 0, clock_moved=True), "X", signal=0)
    assert W.in_a_line(f, W.explain(f)) == "The PC's clock changed while it ran, so there's no telling whether it crashed."
    w, text = of([], launcher="epic", code=None, signal=11)
    assert w.title == "Game X crashed after 20 seconds" and "The game's launcher recorded the crash (signal 11: the program used a wrong memory address)." in text


def test_steams_lines_that_do_not_fit_together():
    log = L.SteamLog()
    a = steam_lines("5", T0, 9)
    for line in ("[%s] AppID 5 no longer tracking PID 5000, exit code 7" % stamp(T0), "[%s] Remove 5 from running list" % stamp(T0),
                 a[0].replace(stamp(T0), "2026-13-45 99:99:99"), a[0].replace(stamp(T0), "2026-02-31 10:00:00")):
        assert log.feed(line) is None and log.running == {}, line
    for line in a[:2]:
        log.feed(line)
    log.feed("[%s] AppID 5 no longer tracking PID 77, exit code 99" % stamp(T0 + 3))                    # a process of the start before
    assert log.feed(a[4].replace(stamp(T0 + 9), "2026-13-45 99:99:99")) is None and log.running == {}      # an end without a time is no end to tell
    for line in a[:2]:
        log.feed(line)
    log.feed("[%s] AppID 5 no longer tracking PID 77, exit code 99" % stamp(T0 + 3))
    s = log.feed(a[4])
    assert s.exit_code is None and s.lasted == 9


def test_what_belongs_to_one_start_in_steams_log():
    def sessions(*lines):
        log = L.SteamLog()
        return [(s.start - T0, s.lasted) for s in map(log.feed, lines) if s]
    first, late = steam_lines("5", T0, 30, pid=5000), steam_lines("5", T0 + 3, 27, pid=6000)
    assert sessions(first[0], late[0], first[4]) == [(0.0, 30.0)]                                          # two commands within seconds: one start
    assert sessions(first[0], first[3].replace(stamp(T0 + 30), stamp(T0 + 1)), late[0], first[4]) == [(3.0, 27.0)]      # the first had ended: a start of its own
    log = L.SteamLog()
    (s,) = [s for s in map(log.feed, (x.replace("/x/common/Proton 11.0/proton waitforexitandrun ", "") for x in steam_lines("5", T0, 5))) if s]
    assert not s.proton                                                                                   # a game made for Linux


def test_epics_lines_that_do_not_fit_together():
    log = L.EpicLog()
    ready, start, end = epic_lines(T0, 5, "SecureBoot")
    assert log.feed(ready.replace("1 failing", "2 failing")) is None and log.ready is None                 # the number and the names disagree
    assert log.feed(ready.replace(zulu(T0 - 3)[:19], "2026-13-45T99:99:99")) is None and log.ready is None
    assert log.feed(end) is None                                                                          # an end without a start
    log.feed(start)
    assert log.feed(end.replace(zulu(T0 + 5)[:19], "2026-13-45T99:99:99")) is None and log.running == {}


def test_a_log_that_was_cut_is_read_from_its_new_beginning(tmp_path):
    p = tmp_path / "log"
    p.write_text("one\ntwo\nthree\n")
    f = L.Follow(p, behind=8)
    assert f.lines() == ["\0o", "three"] and f.old is True                                                # 8 bytes back: half a line, which matches nothing
    p.write_text("four\n")                                                                                 # the same file, cut and written again
    assert f.lines() == ["four"] and f.old is False
    p.unlink()
    assert f.lines() == [] and f.lines() == []
    p.write_text("five\n")
    assert f.lines() == ["five"] and f.old is False
    f = L.Follow(p, behind=800)
    assert f.lines() == ["five"]


def test_where_a_game_lies_is_taken_from_its_library_only(pc, tmp_path):
    (tmp_path / "outside/EasyAntiCheat").mkdir(parents=True)
    apps = pc.root / "steamapps"
    for i, bad in enumerate(("../../../../outside", "..", ".", "", str(tmp_path / "outside"), "not there")):
        (apps / f"appmanifest_{i + 1}.acf").write_text(f'"AppState"\n{{\n"appid" "{i + 1}"\n"name" "N"\n"installdir" "{bad}"\n}}\n')
        there = L.installed(pc.home, str(i + 1))
        assert there.folder is None and there.name == "N", bad
    (apps / "appmanifest_9.acf").write_text('"AppState"\n{\n"appid" "9"\n"name" "N"\n}\n')
    assert L.installed(pc.home, "9").folder is None and L.installed(pc.home, "../1").name == ""


def test_the_search_for_anti_cheats_follows_no_link_and_ends(pc, tmp_path):
    (tmp_path / "other/EasyAntiCheat").mkdir(parents=True)
    folder = pc.game("5", "G", "a/b/c/d/e/EasyAntiCheat/x")
    (folder / "link").symlink_to(tmp_path / "other")
    assert L.shipped_anti_cheats(folder) == []                                                            # too deep, and behind a link
    for i in range(L.MAX_NAMES + 10):
        (folder / f"f{i}").touch()
    assert L.shipped_anti_cheats(folder) == [] and L.shipped_anti_cheats(None) == []


def test_crash_records_that_are_no_crash_records(pc):
    pc.ran("5", lasted=40)
    s = W.sessions(pc.home)[-1]

    def answer(text):
        return lambda argv, **k: types.SimpleNamespace(returncode=0, stdout=text, stderr="")
    good = {"COREDUMP_PID": "5000", "COREDUMP_SIGNAL": "11"}
    assert L.crash_of(s, answer(json.dumps(good))) == L.Crash(11)
    for junk in ("x", "[]", "5", "[" * 9000, json.dumps({**good, "COREDUMP_SIGNAL": "x"}), json.dumps({**good, "COREDUMP_SIGNAL": None}), json.dumps({**good, "COREDUMP_SIGNAL": "0"}),
                 json.dumps({**good, "COREDUMP_PID": [1]}), json.dumps({"COREDUMP_SIGNAL": "11", "COREDUMP_USER_UNIT": 5}), json.dumps({**good, "COREDUMP_PID": "9" * 30})):
        assert L.crash_of(s, answer(junk + "\n")) == L.Crash(0), junk[:60]
    for name in ("clock_moved",):
        assert L.crash_of(L.Session("steam", "5", T0, T0 + 5, pids={5000}, **{name: True}), answer(json.dumps(good))) == L.Crash(None)
    assert L.crash_of(L.Session("steam", "5", T0, None, pids={5000}), answer(json.dumps({**good, "__REALTIME_TIMESTAMP": str(T0 * 10**6)}))) == L.Crash(11, 0.0, T0)


def test_general_mode_is_named_only_where_it_is_the_cause():
    for k, title in ((dict(), "its anti-cheat needs Secure Boot"), (dict(ready=L.Readiness(T0, ["SecureBoot", "Unknown"])), "this PC isn't fully set up for its anti-cheat")):
        w, text = of([entry()], checks=failing("SB-1", mode="general"), **k)
        assert w.title == f"Game X closed after 20 seconds: {title}" and "General mode" not in w.title + w.summary
    w, _ = of([entry()], checks=W.Checks(list(ALL), mode="protected", virtual=True), ready=L.Readiness(T0, ["SecureBoot"]))
    assert w.title.endswith(": its anti-cheat doesn't support virtual machines") and "virtual machine" in w.summary and w.todo == []


def test_a_game_that_was_never_open_is_not_said_to_have_been():
    said = [L.Said("Easy Anti-Cheat", False, "x", 204)]
    closed = entry(profile="proton-runtime", status="pending_publisher_authorization")
    for entries in ([closed], []):
        w, text = of(entries, said=said)
        assert w.todo == [] and W.ONLY_WINDOWS in w.summary and "on before" not in text


def test_strange_values_in_a_result_do_no_harm():
    doc = status(SB_1="fail", IO_1="fail", TPM_1="pass")
    doc["verdict"]["counted_checks"] += ["XX-9", 5, None]
    doc["checks"][0]["remediation"], doc["checks"][1]["remediation"] = "  ", ["x"]
    doc["checks"][-1]["evidence"]["mode"] = "<b>other</b>"
    c = W.read_checks(doc, "b")
    assert (c.failed, c.open, c.fixes, c.mode) == (["SB-1", "IO-1"], [], {}, "")
    for mode in (5, None, ["general"]):
        doc["checks"][-1]["evidence"]["mode"] = mode
        assert W.read_checks(doc, "b").mode == ""
    assert W.read_checks({**status(SB_1="pass"), "verdict": {}}, "b").passed == ["SB-1"]                  # no list of the counted ones: those that TGOS has words for


def test_the_watch_looks_again_and_again_and_sleeps_between(pc, monkeypatch):
    slept, looked = [], []
    monkeypatch.setattr(W.Watcher, "look", lambda self: looked.append(1))
    assert W.watch(pc.home, lambda s: None, slept.append, turns=3) == 0
    assert len(looked) == 3 and slept == [W.STEP] * 3

    def stop(n):
        slept.append(n)
        if len(slept) > 9:
            raise KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):                                     # without a number it never ends by itself
        W.watch(pc.home, lambda s: None, stop)
    assert len(looked) == 10


def test_a_crash_of_a_game_that_was_let_in_or_has_a_story_mode_is_only_a_crash():
    for entries, k in ((CLOSED, dict(said=[loaded()])), ([entry(profile="proton-runtime", status="pending_publisher_authorization", offline_play="story mode")], {})):
        w, _ = of(entries, crash=11, **k)
        assert w.cause == "crash" and "doesn't open on Linux" not in w.summary and "looks like an ordinary crash" in w.summary and W.ONLY_WINDOWS not in w.todo


def test_online_play_is_only_called_closed_where_the_list_says_so():
    for entries, k in (([entry(profile="proton-runtime", offline_play="story mode")], {}), (CLOSED, dict(said=[loaded()])),
                       ([entry(profile="proton-runtime", status="pending_publisher_authorization", offline_play="story mode")], dict(said=[loaded()]))):
        for code in (0, 5):
            assert "online play" not in of(entries, code=code, **k)[1]


def test_what_a_publisher_misses_on_linux_is_no_requirement_of_windows():
    said = [{"kind": "said_missing_on_linux", "signals": ["secure_boot"], "said": "x", "by": "P", "date": "2026-01-01", "source": "https://example.org/"}]
    assert of([{**CLOSED[0], "trust_signals": said}], checks=failing("SB-1"))[0].todo == [W.ONLY_WINDOWS]


def test_without_the_id_of_this_start_no_result_is_used(monkeypatch):
    """A result that cannot be told from one of another start of the PC is none."""
    from tgos.dashboard import sources
    monkeypatch.setattr(sources, "read_root_json", lambda p: (status(SB_1="pass"), "", False))
    for boot, known in (("b", True), ("c", False), (None, False), ("", False)):
        monkeypatch.setattr(sources, "local_boot_id", lambda boot=boot: boot)
        checks, name = W.this_pcs_checks()
        assert checks.known is known and name == (boot or "")


def test_a_relative_settings_folder_is_not_one(tmp_path):
    assert W.settings_dir(tmp_path, {"XDG_CONFIG_HOME": "conf"}) == W.settings_dir(tmp_path, {}) == tmp_path / ".config"


def test_the_watcher_follows_the_newest_logs_of_epics_launcher(pc, at_once):
    log, seen = "EpicGamesLauncher_2026-12-1{}_05-00-00.log".format, []
    w = W.Watcher(pc.home, lambda s: seen.append(s.lasted))
    pc.epic_ran(start=T0, lasted=1, name=log(1))
    w.look()
    (first, _log, _new), = w.epic.values()
    w.look()
    assert next(iter(w.epic.values()))[0] is first and seen == []              # the same log is not opened again: its lines would come twice
    lines = epic_lines(T0 + 50, 2)
    path = pc.epic / "logs" / log(1)
    with path.open("a") as f:
        f.write("\n".join(lines[:2]) + "\n")
    w.look()
    pc.epic_ran(start=T0 + 60, lasted=3, name=log(2))                          # a second launcher starts while the first one still has its game
    w.look()
    with path.open("a") as f:
        f.write(lines[2] + "\n")
    w.look()
    assert seen == [3.0, 2.0]
    pc.epic_ran(start=T0 + 99, lasted=4, name=log(3))
    pc.epic_ran(start=T0 + 120, lasted=5, name=log(4))
    with path.open("a") as f:
        f.write("\n".join(epic_lines(T0 + 90, 6)) + "\n")
    os.utime(path, (1, 1))
    w.look()                                                                   # the first one is no longer among those that were written last: read once more, and left
    assert first.fd is None and len(w.epic) == W.EPIC_LOGS and seen[2:] in ([6.0], [5.0], [4.0])
    (pc.epic / "logs" / log(4)).unlink()
    n = len(seen)
    w.look()                                                                   # ... and when it is among them again, what it holds is old
    assert len(seen) == n and path in w.epic


def played(pc, monkeypatch, starts, app="1938090", lasted=14, ahead=30):
    """A player's evening in seconds: (when the game starts, ...) with the watcher and the check as they run on a PC. Returns [(when, title of the notice)]."""
    now, told, lines = [0.0], [], []
    monkeypatch.setattr(W.time, "monotonic", lambda: 1000 + now[0])
    for i, at in enumerate(starts):
        one = steam_lines(app, T0 + at, lasted, pid=5000 + 10 * i)
        lines += [(at, one[:2]), (at + lasted, one[2:])]
    w = W.Watcher(pc.home, lambda s: W.check(W.instance(s), pc.home, ENTRIES, lambda p: told.append((now[0], p.title)), journal()))
    for t in range(0, int(starts[-1] + lasted + ahead), W.STEP):
        now[0] = float(t)
        for _at, some in [x for x in lines if t - W.STEP < x[0] <= t]:
            with pc.log.open("a") as f:
                f.write("\n".join(some) + "\n")
        w.look()
    return told


@pytest.mark.parametrize("n", [1, 2, 3, 4, 6, 12])
def test_whoever_presses_play_again_at_once_is_told_after_the_last_try(pc, monkeypatch, n):
    """Play again three seconds after each end. The starts that nobody is told about must not use up the notices (the fresh review's first finding)."""
    pc.game("1938090", "Call of Duty")
    told = played(pc, monkeypatch, [17 * i for i in range(n)])
    assert [t for _, t in told] == ["Call of Duty closed after 14 seconds: it doesn't support Linux"]
    end = 17 * (n - 1) + 14
    assert end + W.SETTLE <= told[0][0] <= end + W.SETTLE + 2 * W.STEP


def test_a_game_that_is_tried_again_later_is_told_each_time_but_not_forever(pc, monkeypatch):
    pc.game("1938090", "Call of Duty")
    told = played(pc, monkeypatch, [60 * i for i in range(8)], ahead=90)                # the last try is told once the game has stayed closed for a minute
    assert len(told) == W.MANY_OF_ONE + 1 and 7 * 60 + 14 + W.QUIET <= told[-1][0] <= 7 * 60 + 14 + W.QUIET + 2 * W.STEP
    assert len(played(pc, monkeypatch, [2000 + 300 * i for i in range(4)])) == 4       # after ten minutes the next ones count again


def test_starts_that_tell_nothing_do_not_use_up_the_notices(pc, monkeypatch):
    """Steam's Stop button three times while the start options are set, or games of an hour: the refusal after that is told as quickly as the first (third review)."""
    pc.game("1938090", "Call of Duty")
    w = W.Watcher(pc.home, lambda s: None)
    for i, how in enumerate(({"exit_code": 143}, {"exit_code": 137}, {"signal": 15}, {"end": T0 + 4000.0}) * 2):
        s = L.Session(**{"launcher": "steam", "app": "5", "start": T0, "end": T0 + 9.0, **how})
        w.waiting["steam", "5"] = -100.0, s, L.SteamLog()
        w._hand_over()
        assert w.recent == [], how
    for app in range(W.MANY):                                                          # a newcomer tries one game after the other: also the seventh is told
        w.recent.append((time.monotonic(), str(app)))
    assert w._too_many(L.Session("steam", "7", T0, T0 + 9), time.monotonic())
    seen, now = [], time.monotonic()
    w.ended = lambda s: seen.append(s.app)
    w.waiting["steam", "7"] = now - W.QUIET + 5, L.Session("steam", "7", T0, T0 + 9), L.SteamLog()
    w._hand_over()
    assert seen == []
    w.waiting["steam", "7"] = now - W.QUIET - 1, L.Session("steam", "7", T0, T0 + 9), L.SteamLog()
    w._hand_over()
    assert seen == ["7"] and w.waiting == {}


def test_old_starts_are_no_news_when_the_drive_comes_late_or_again(pc, tmp_path, at_once):
    """Steam's folder on a second drive that is mounted after the login, or was gone for a moment (third review)."""
    seen = []
    for i in range(3):
        pc.ran(str(10 + i), start=T0 + 100 * i)
    away = pc.home / "away"
    pc.root.rename(away)
    w = W.Watcher(pc.home, lambda s: seen.append(s.app))
    w.look()
    away.rename(pc.root)
    w.look()
    pc.ran("20", start=T0 + 400)
    w.look()
    assert seen == ["20"]
    follow = next(iter(w.steam.values()))[0]
    follow.close()                                                                     # what a read error leaves
    text = pc.log.read_text()
    pc.log.unlink()
    pc.log.write_text(text + "\n".join(steam_lines("21", T0 + 500, 5)) + "\n")         # ... and the same log as another file, with one more start in it
    w.look()
    assert seen == ["20", "21"]
    pc.log.unlink()
    pc.log.write_text(text)                                                            # an older copy of it
    w.look()
    assert seen == ["20", "21"]
    pc.ran("22", start=T0 + 600)
    w.look()
    assert seen == ["20", "21", "22"]
    pc.epic_ran(start=T0 - 90000)                                                      # Epic's folder with yesterday's log, where there was none at the login
    w.look()
    assert seen == ["20", "21", "22"]


def test_the_order_of_two_launcher_logs_is_not_the_clocks_alone(pc):
    """The clock was an hour ahead when the first log was made, and is right in the second one, whose name is therefore the smaller (third review)."""
    now = int(time.time())
    stop = {"failing": "SecureBoot"}
    pc.epic_ran(start=now + 3500, name="EpicGamesLauncher_2026-12-16_06-03-47.log", **stop)
    pc.epic_ran(start=now - 60, name="EpicGamesLauncher_2026-12-16_05-08-04.log", **stop)
    told = []
    assert W.check(f"epic-Fortnite-{now - 60}", pc.home, ENTRIES, told.append, journal()) == 0 and len(told) == 1
    pc.epic_ran(start=now - 30, name="EpicGamesLauncher_2026-12-16_05-09-04.log", **stop)
    assert W.check(f"epic-Fortnite-{now - 60}", pc.home, ENTRIES, told.append, journal()) == 0 and len(told) == 1      # started again since then


def test_a_launcher_log_in_which_a_game_still_runs_is_kept(pc, at_once):
    seen, name = [], "EpicGamesLauncher_2026-12-16_05-0{}-00.log".format
    w = W.Watcher(pc.home, lambda s: seen.append(s.lasted))
    (pc.epic / "logs").mkdir(parents=True, exist_ok=True)
    old = pc.epic / "logs" / name(0)
    lines = epic_lines(T0, 100)
    old.write_text("\n".join(lines[:2]) + "\n")
    w.look()
    for i in range(1, 6):                                                              # the launcher's icon is clicked again and again
        (pc.epic / "logs" / name(i)).write_text("nothing\n")
        os.utime(pc.epic / "logs" / name(i), (T0 + i, T0 + i))
        w.look()
    with old.open("a") as f:
        f.write(lines[2] + "\n")
    w.look()
    w.look()
    assert seen == [100.0] and len(w.epic) == W.EPIC_LOGS                              # told, and only then left
    assert [s.lasted for s in W.sessions(pc.home)] == [100.0]


def test_the_later_start_goes_by_the_log_not_by_the_clock(pc, monkeypatch, capsys):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090", start=T0 + 3600)                                                 # an hour ahead, then corrected, and the next start froze the PC
    with pc.log.open("a") as f:
        f.write("\n".join(steam_lines("1938090", T0 + 300, 5, pid=6000)[:2]) + "\n")
    rc, out = why(monkeypatch, capsys, "--home", str(pc.home))
    assert rc == 0 and out.out.startswith("Call of Duty started on ") and " and is still running. If it isn't, Steam closed before the game did. The start before that:\n\n" in out.out
    pc.log.write_text("")                                                              # corrected while a game ran: its end is where the log has it
    lines = steam_lines("289070", T0 + 3600, 60)
    pc.log.write_text("\n".join(lines[:2] + [x.replace(stamp(T0 + 3660), stamp(T0 + 60)) for x in lines[2:]]) + "\n")
    pc.epic_ran(start=T0 + 1200)
    assert [s.app for s in W.sessions(pc.home)] == ["289070", "Fortnite"]


def test_what_a_changed_clock_leaves_of_a_start(pc, monkeypatch):
    """The clock was an hour ahead until the network corrected it while the game ran: Easy Anti-Cheat's message is still this start's."""
    prefix = pc.root / "steamapps/compatdata/5/pfx"
    s = L.Session("steam", "5", T0 + 3600, T0 + 3600, clock_moved=True, wrote_end=T0 + 14.0)
    log = prefix / "drive_c/users/steamuser/AppData/Roaming/EasyAntiCheat/p/d" / L.EAC_LOG
    log.parent.mkdir(parents=True)
    for opened, wanted in ((T0 + 3605, 204), (T0 + 10, 204), (T0 + 9000, None), (T0 + 1000, None)):
        day, clock = zulu(opened)[:10], zulu(opened)[11:19]
        log.write_text(f"[x] Log file open, {day} {clock}Z.\n[x] Launcher finished with: 204, 'No anti-cheat module has been found for this game and platform.'.\n")
        os.utime(log, (T0 + 12, T0 + 12))
        said = L.eac_said(prefix, s)
        assert (said.code if said else None) == wanted, opened


def test_the_pc_was_not_restarted_only_because_the_clock_jumped(tmp_path):
    up, now = tmp_path / "uptime", time.time()
    up.write_text("500.0 900.0\n")
    before = W._started_before
    assert not before(L.Session("steam", "5", now - 6 * 3600, now - 100), up) and before(L.Session("steam", "5", now - 6 * 3600, now - 5 * 3600), up)
    assert before(L.Session("steam", "5", now - 6 * 3600), up)


def test_the_hour_that_comes_twice(monkeypatch):
    monkeypatch.setenv("TZ", "America/Chicago")
    time.tzset()
    try:
        first, second = 1793514000.0, 1793517600.0                                     # 2026-11-01 01:20 CDT and CST
        for now, wanted in ((first + 14, first), (second + 14, second), (second + 90000, second)):
            monkeypatch.setattr(L.time, "time", lambda now=now: now)
            assert L.local_seconds("2026-11-01 01:20:00") == wanted, now
        assert L.local_seconds("2026-11-08 01:20:00") == second + 7 * 86400
        assert L.local_seconds("2026-03-08 02:30:00") is not None                      # an hour that does not exist
    finally:
        monkeypatch.undo()
        time.tzset()


def test_a_late_line_and_then_the_next_start(pc):
    log = L.SteamLog()
    late = steam_lines("5", T0 + 20, 5, pid=5009, command=False)[0]
    seen = [log.feed(x) for x in steam_lines("5", T0 + 5, 14) + [late] + steam_lines("5", T0 + 23, 900, pid=6000)[:2]]
    assert [s.lasted for s in seen if s] == [14.0]
    assert (log.running["5"].start, log.running["5"].launched) == (T0 + 23, True)


def test_a_clock_that_was_set_back_keeps_no_later_start_silent(pc):
    """Windows and Linux share the PC's clock: it is hours ahead until the network corrects it. The log's order says which start came last."""
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090", start=T0 + 7200)
    pc.ran("1938090", start=T0 + 300, lasted=9, pid=6000)
    told, last = [], W.sessions(pc.home)[-1]
    assert (last.start, last.nth) == (T0 + 300, 2)                                    # `tgos why` shows it, too
    assert W.check(W.instance(last), pc.home, ENTRIES, told.append, journal()) == 0
    assert [p.title for p in told] == ["Call of Duty closed after 9 seconds: it doesn't support Linux"]
    assert W.check(f"steam-1938090-{T0 + 7200}", pc.home, ENTRIES, told.append, journal()) == 0 and len(told) == 1
    pc.ran("289070", start=T0 + 400, lasted=300)
    assert [s.app for s in W.sessions(pc.home)] == ["1938090", "1938090", "289070"]


def test_a_late_line_of_the_last_start_is_no_new_start(pc, at_once):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    s = W.sessions(pc.home)[-1]
    with pc.log.open("a") as f:
        f.write(steam_lines("1938090", T0 + 15, 5, pid=5009, command=False)[0] + "\n")
    told, seen = [], []
    assert W.check(W.instance(s), pc.home, ENTRIES, told.append, journal()) == 0 and len(told) == 1
    w = W.Watcher(pc.home, lambda s: seen.append(s.app))
    w.look()
    pc.ran("5")
    with pc.log.open("a") as f:
        f.write(steam_lines("5", T0 + 15, 5, pid=5009, command=False)[0] + "\n")
    w.look()
    assert seen == ["5"]


def test_three_short_starts_in_a_row_are_worth_a_report(pc):
    """Nobody closes a game after a minute three times running on purpose (seen on a real PC: six starts in ten minutes, of which one was reported)."""
    def last(*spans):
        pc.log.write_text("")
        t = T0
        for i, (lasted, pause) in enumerate(spans):
            pc.ran("993090", start=t, lasted=lasted, pid=5000 + 10 * i)
            t += lasted + pause
        ended = W.sessions(pc.home)
        f, w, _p = W.look_into(ended[-1], pc.home, ENTRIES, journal(), ended)
        return f.tries, w.cause, w.save, w.summary
    assert last((68, 5), (70, 5))[:3] == (2, "normal", False)
    n, cause, save, summary = last((68, 5), (70, 5), (72, 5))
    assert (n, cause, save) == (3, "unknown", True) and summary.startswith("That's 3 times in a row. ")
    assert last((68, 5), (70, 5), (15, 5))[:2] == (3, "unknown")
    assert last((68, 5), (70, 900), (72, 5))[0] == 1 and last((68, 5), (4000, 5), (72, 5))[0] == 1       # a pause, or a long game between them
    assert last((68, 5), (70, 5), (400, 5))[1] == "normal"
    pc.log.write_text("")
    for i, code in enumerate((143, 137, 0)):                                                             # Steam's Stop button is no short start
        pc.ran("993090", start=T0 + 100 * i, lasted=70, code=code, pid=5000 + 10 * i)
    ended = W.sessions(pc.home)
    assert W.look_into(ended[-1], pc.home, ENTRIES, journal(), ended)[0].tries == 1
    pc.ran("5", start=T0 + 2000)
    assert W.in_a_row(W.sessions(pc.home)[-1], W.sessions(pc.home)) == 1                               # another game


def test_a_game_that_ran_for_hours_does_open_on_linux():
    """Rust and Apex Legends start and refuse only online play. A crash after an evening is no sign of the opposite."""
    rust = [e for e in ENTRIES if e["id"] == "rust"]
    assert G.advice(rust[0]).kind in ("windows", "pending")
    w, text = of(rust, lasted=3 * 3600, crash=11)
    assert w.cause == "crash" and "support Linux" not in text and W.ONLY_WINDOWS not in w.todo
    assert "The game doesn't support Linux anyway." in of(rust, lasted=200, crash=11)[1]


def test_nothing_to_repair_is_only_said_of_a_whole_result():
    passed = "TGOS's own check of it passed"
    assert passed in of([entry()], ready=L.Readiness(T0, ["SecureBoot"]))[1]
    for c in (W.Checks(), W.Checks(restarted=True), W.Checks([i for i in ALL if i != "SB-1"], [], ["SB-1"])):
        w, text = of([entry()], checks=c, ready=L.Readiness(T0, ["SecureBoot"]))
        assert passed not in text and w.todo[0] == (f"{W.THE_DASHBOARD} says what to do about Secure Boot." if c.known or c.restarted else W.CHECK_NOW)       # there it says so only after a check
    w, text = of([entry()], checks=W.Checks(), said=[L.Said("Fortnite", False, "Sanction state updated: x", 2)])
    assert passed not in text and "Restart the PC and start the game again. If that doesn't help, ask Epic's support." in w.summary


def test_a_normal_start_that_lost_its_options_is_not_told_to_restart():
    """Mode "unmarked": a restart gives the same start again. What helps is the check's own advice."""
    from tgos.policy import checks as C
    from tgos.policy import cmdline as K
    fix = C._restore(K.parse("root=UUID=x ro quiet"), "lockdown", ["lockdown=integrity"])
    assert "ujust tgos-restore-parameters" in fix
    w, _text = of([entry()], checks=failing("K-3", mode="unmarked", K_3=fix), ready=L.Readiness(T0, ["Lockdown"]))
    assert w.todo == [f"About the system lockdown: {W.plainly(fix)}"] and "ujust tgos-restore-parameters" in w.todo[0] and W.MODE_FIX not in w.summary


def test_a_changed_clock_gives_no_length_anywhere():
    no = L.Said("Easy Anti-Cheat", False, "No anti-cheat module has been found for this game and platform.", 204)
    for k in (dict(said=[no]), dict(code=5), dict(crash=11), dict(said=[L.Said("Easy Anti-Cheat", False, "Could not reach it", 505)])):
        w, text = of(OPEN, clock_moved=True, **{"crash": None, **k})
        assert "right away" not in text and not re.search(r"after \d+ (second|minute|hour)", text), k
        assert w.title.startswith(("Game X closed: ", "Game X closed with ", "Game X crashed")) or not w.title, w.title
        assert "This account couldn't read the system's list" not in text
        assert text.count("The PC's clock changed while it ran, so there's no telling how long it ran or whether it crashed.") == bool(w.title)


def test_only_the_anti_cheat_that_the_tool_belongs_to_is_said_to_need_it():
    w, text = of([entry(profile="proton-runtime", anti_cheat=["denuvo-anti-cheat", "easy-anti-cheat"])], missing_runtime="Proton EasyAntiCheat Runtime")
    assert w.cause == "runtime" and 'search for "Proton EasyAntiCheat Runtime" and install it' in w.summary and "Denuvo" not in text


def test_valves_own_anti_cheat_is_not_called_unknown():
    cs = [e for e in ENTRIES if e.get("anti_cheat") == ["vac"]]
    w, text = of(cs[:1], lasted=9)
    assert w.cause == "unknown" and w.save and not w.notify and "anti-cheat" not in text              # it never keeps a game from starting: as a game without one
    assert of([entry(anti_cheat=["vac", "easy-anti-cheat"])], lasted=9)[0].notify


def test_a_message_is_not_said_to_be_missing_where_it_is_quoted():
    """Number 505 is no reason for an end after an hour, but it is a message."""
    net = L.Said("Easy Anti-Cheat", False, "Could not reach the Easy Anti-Cheat CDN, launching with null client", 505)
    for k in (dict(code=5), dict(crash=11)):
        _w, text = of(OPEN, lasted=4000, said=[net], **k)
        assert "left no message" not in text and "Could not reach the Easy Anti-Cheat CDN" in text, k


def test_a_result_that_is_missing_is_not_blamed_on_the_start_of_the_game(pc, monkeypatch):
    monkeypatch.setattr(W, "_started_before", lambda s: True)
    pc.ran("5")
    f, _w, p = W.look_into(W.sessions(pc.home)[-1], pc.home, ENTRIES, journal())
    assert f.checks.restarted and P.as_text(p).count("The PC was restarted after that, so there are no security checks from then.") == 1 and "restarted" not in p.summary
    assert "restarted" not in of(OPEN, checks=W.Checks())[1]


def test_an_error_code_gets_no_more_meaning_than_it_has():
    w, text = of([], code=255, lasted=1500)
    assert "likely" not in text and "crash" not in w.title + w.summary and "nothing's wrong" in w.summary                      # some games end with a number when they are closed
    assert "That code usually means a crash." in of([], code=134, lasted=1500)[0].summary


def test_easy_anti_cheats_words_belong_to_one_start(pc):
    """Both seen on a real PC: a log without its "Log file open" line, and a restart three seconds after an end."""
    pc.game("5", "Bodycam")
    pc.ran("5", start=T0, lasted=60)
    pc.ran("5", start=T0 + 63, lasted=600, pid=7000)
    first, second = W.sessions(pc.home)
    prefix = pc.root / "steamapps/compatdata/5/pfx"
    log = pc.eac("5", opened=T0 + 64, written=T0 + 70)
    assert L.eac_said(prefix, first) is None and L.eac_said(prefix, second).code == 301
    log.write_text("\n".join(x for x in log.read_text().splitlines() if "Log file open" not in x) + "\n")
    os.utime(log, (T0 + 70, T0 + 70))
    assert L.eac_said(prefix, first) is None and L.eac_said(prefix, second).code == 301
    os.utime(log, (T0 + 10, T0 + 10))
    assert L.eac_said(prefix, first).code == 301 and L.eac_said(prefix, second) is None


def test_a_start_without_an_end_is_told(pc, monkeypatch, capsys):
    """The game runs, or its launcher was closed first (seen with Epic's), or the whole PC went down: the log does not say which."""
    monkeypatch.setattr(W.gamelogs.crash_of, "__defaults__", (journal(),))
    monkeypatch.setattr(W.look_into, "__defaults__", (journal(), ()))
    base = ("--home", str(pc.home), "--games", str(REPO / "data/games/games.yaml"))
    pc.game("1938090", "Call of Duty")
    with pc.log.open("a") as f:
        f.write("\n".join(steam_lines("1938090", T0 + 100, 5)[:2]) + "\n")
    rc, out = why(monkeypatch, capsys, *base)
    assert rc == 0 and out.out.startswith("Call of Duty started on ") and "is still running. If it isn't, Steam closed before the game did." in out.out
    doc = json.loads(why(monkeypatch, capsys, *base, "--json")[1].out)
    assert (doc["cause"], doc["ended"], doc["report"]) == ("open", None, None)
    pc.epic_ran(start=T0, lasted=5)
    out = why(monkeypatch, capsys, *base)[1].out
    assert out.startswith("Call of Duty started on ") and " The start before that:\n\nFortnite closed after 5 seconds" in out
    assert json.loads(why(monkeypatch, capsys, *base, "--json")[1].out)["later_start_without_an_end"] == P.utc(T0 + 100)
    assert why(monkeypatch, capsys, *base, "fortnite")[1].out.startswith("Fortnite closed")
    pc.epic_ran(start=T0 + 500, lasted=5)                                                     # played on since: the old start is no news
    assert why(monkeypatch, capsys, *base)[1].out.startswith("Fortnite closed")
    pc.game("77", "Zed")
    pc.ran("77", start=T0 + 900)
    assert why(monkeypatch, capsys, *base, "steam")[0] == 1                                    # not a word of a name


def test_a_virtual_machine_is_a_reason_only_where_the_vendor_says_so():
    """Epic says it of its client for Linux. For BattlEye or Easy Anti-Cheat's older way it is a fact beside the reason, not the reason."""
    vm = W.Checks(list(ALL), mode="protected", virtual=True)
    w, text = of(OPEN, checks=vm)
    assert w.cause == "unknown" and "virtual machine" not in w.summary and text.count(W.VIRTUAL) == 1 and "doesn't support virtual machines" not in text
    c = failing("SB-1", SB_1="Turn it on.")
    c.virtual = True
    c.mode = "general"
    w, _ = of([entry()], checks=c)
    assert w.todo == [] and W.MODE_FIX not in w.summary and w.summary == of([entry()], checks=vm)[0].summary       # neither a switch nor a restart makes it a real PC
    assert w.summary.endswith("To play it, use a real PC.")


def test_only_what_the_publisher_names_is_said_to_be_needed_on_windows():
    def asked(*signals, checks):
        said = [{"kind": "required_on_windows", "signals": list(signals), "said": "x", "by": "P", "date": "2026-01-01", "source": "https://example.org/"}]
        return of([{**CLOSED[0], "trust_signals": said}], checks=checks)[0].todo[1:]
    assert asked("tpm", checks=failing("SB-1")) == []
    assert asked("secure_boot", checks=W.Checks([i for i in ALL if i != "SB-1"], [], ["SB-1"])) == []                  # not measured: not called off
    first, second = asked("secure_boot", "tpm", checks=failing("TPM-1", "SB-1"))
    assert "also needs Secure Boot. That's off or missing on this PC." in first and "also needs a security chip (TPM 2.0). That's off or missing on this PC." in second


# --- a whole evening on a PC (E-760) -----------------------------------------------------------------------------------------------------------

def kill(at, pid, name="game.exe", uid=None, kind="Out of memory") -> tuple[float, str]:
    """The kernel's line about a program that it ended because the memory was full (as on a PC, 2026-12-22)."""
    return at, (f"{kind}: Killed process {pid} ({name}) total-vm:28000000kB, anon-rss:14000000kB, file-rss:0kB, shmem-rss:680064kB, UID:{os.getuid() if uid is None else uid} "
                "pgtables:1kB oom_score_adj:0")


@pytest.fixture
def kernel_log(monkeypatch):
    monkeypatch.setattr(W.graphics, "can_read", lambda *_: True)


@pytest.mark.parametrize("app,name", [("5", "Hollow Knight"), ("252490", "Rust"), ("221100", "DayZ")])          # without an anti-cheat, closed for Linux, and one whose tool of Steam's is missing
@pytest.mark.parametrize("code,pid,lasted", [(137, 5000, 7200), (0, 5001, 7200), (1, 5001, 40), (0, 5001, 40)])
def test_a_game_that_the_system_closed_because_the_memory_was_full(pc, kernel_log, app, name, code, pid, lasted):
    """Whatever number Steam writes, and however long it ran: the kernel's own line names the game's process, and no other reason comes before that."""
    pc.game(app, name)
    pc.ran(app, lasted=lasted, code=code)
    f, w, text = explained(pc, journal(kernel=[kill(T0 + lasted - 1, pid)]))
    assert (w.cause, w.source, w.save, w.notify) == ("memory", "recorded", True, True) and w.title.strip('"').startswith(name)
    assert w.title.endswith(f" closed after {'2 hours' if lasted == 7200 else '40 seconds'}: the PC ran out of memory")
    assert w.summary == f"The PC's memory (RAM) was full, so the system closed the game to keep the rest running. {W.CLOSE_SOME}" and "It was using 14.0 GB of memory." in text
    assert "likely" not in text and "support Linux" not in text


def test_a_memory_that_was_full_just_before_can_be_why(pc, kernel_log):
    """E-560: the system ended another program, and 50 seconds later the game had ended itself."""
    pc.game("5", "War Thunder")
    pc.ran("5", lasted=480, code=1)
    f, w, text = explained(pc, journal(kernel=[kill(T0 + 430, 99, "python3")]))
    assert (w.cause, w.source, w.save, w.notify) == ("memory", "likely", True, False) and w.title == '"War Thunder" closed after 8 minutes: the PC\'s memory was full'
    assert w.summary.startswith(f"50 seconds before that, the system had to close \"python3\" because the PC's memory (RAM) was full. {W.LIKELY}")
    assert explained(pc, journal(kernel=[kill(T0 + 200, 99, "python3")]))[1].cause == "error"                          # longer ago than three minutes
    theirs = explained(pc, journal(kernel=[kill(T0 + 430, 99, "diary-of-anna", uid=os.getuid() + 1)]))[2]
    assert "the system had to close another program" in theirs and "diary" not in theirs                               # another person's program is theirs (D-378)
    pc.ran("5", start=T0 + 1000, lasted=40, pid=6000)                                                                 # it may have been closed by hand: no "most likely"
    f, w, text = explained(pc, journal(kernel=[kill(T0 + 1010, 99, "python3")]))
    assert w.cause == "memory" and w.notify and "That can be why the game closed." in w.summary and w.summary.endswith(W.IF_YOU) and "most likely" not in text
    pc.ran("5", start=T0 + 2000, lasted=4000, pid=7000)
    f, w, _ = explained(pc, journal(kernel=[kill(T0 + 5990, 99, "python3")]))
    assert (w.cause, w.save) == ("memory", True) and not w.notify                                                     # after an hour it was most likely closed by hand


def limited(at, pid, group="app.slice/app-org.mozilla.firefox-1.scope", name="game.exe") -> list[tuple[float, str]]:
    """The kernel's two lines about a program of a group that had reached a limit (as in evidence/fixes/memory-shortage)."""
    me = f"/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service"
    return [(at, f"oom-kill:constraint=CONSTRAINT_MEMCG,nodemask=(null),cpuset=/,mems_allowed=0,oom_memcg={me}/{group},task_memcg={me}/{group},task={name},pid={pid},uid={os.getuid()}"),
            kill(at, pid, name, kind="Memory cgroup out of memory")]


def test_the_app_that_tgos_itself_limited_filled_the_memory(pc, kernel_log):
    """While a game runs and nothing is left, tgos-game-memory gives the app that fills the memory a limit (D-280), and the kernel ends it there: 35 of the 37 shortages in the lab ended so."""
    pc.game("5", "War Thunder")
    pc.ran("5", lasted=480, code=1)
    f, w, _ = explained(pc, journal(kernel=limited(T0 + 430, 99, name="python3")))
    assert (w.cause, w.source) == ("memory", "likely") and w.summary.startswith("50 seconds before that, the system had to close \"python3\"")


def test_another_limit_of_a_group_of_programs_is_not_the_pcs_memory(pc, kernel_log):
    """The kernel ends a program also when a limit that somebody set is reached, with memory to spare: that line begins with "Memory cgroup" too."""
    pc.ran("5", lasted=480, code=1)
    for pid in (99, 5001):
        assert explained(pc, journal(kernel=[kill(T0 + 470, pid, kind="Memory cgroup out of memory")]))[1].cause == "error"
        for group in ("app.slice/app-steam-app5-1.scope", "app.slice/tgos-game-watch.service", "user.slice/libpod-1.scope", "app.slice/app-x.slice/y.service", "app.slice/ollama.service", "app.slice/run-u12.scope"):
            assert explained(pc, journal(kernel=limited(T0 + 470, pid, group)))[1].cause == "error", group
        assert explained(pc, journal(kernel=[limited(T0 + 470, 77)[0], limited(T0 + 470, pid)[1]]))[1].cause == "error"         # the first line is about another program
    said = "a program that says Out of memory: Killed process 5001 (game.exe) total-vm:1kB"
    assert explained(pc, journal(kernel=[(T0 + 470.0, said)]))[1].cause == "error"
    assert explained(pc, journal(kernel=[(T0 + 470.0, said.removeprefix("a program that says "))]))[1].cause == "memory"                              # the numbers behind it can be missing


@pytest.mark.parametrize("more", ["", " exit_code=137", " signal=9", " exit_code=1"])
def test_a_game_of_epics_launcher_that_the_system_closed(pc, kernel_log, more):
    """Its log has no process numbers. The kernel cuts the name after 15 letters."""
    pc.epic_ran(lasted=7200, more=more)
    f, w, text = explained(pc, journal(kernel=[kill(T0 + 7199, 777, "FortniteClient-")]))
    assert (w.cause, w.source, w.save, w.notify) == ("memory", "recorded", True, True) and w.title == "Fortnite closed after 2 hours: the PC ran out of memory"
    f, w, text = explained(pc, journal(kernel=limited(T0 + 7192, 777, name="FortniteClient-")))                           # with its launcher in one group
    assert f.memory.game and w.cause == "memory" and w.notify
    for at, name, uid in ((T0 + 7199, "Epic Games Laun", None), (T0 + 7190, "game.exe", None), (T0 + 7199, "FortniteClient-", os.getuid() + 1), (T0 + 7100, "FortniteClient-", None),
                          *((T0 + 7199, x, None) for x in ("firefox", "Isolated Web Co", "chrome", "plasmashell"))):
        assert not explained(pc, journal(kernel=[kill(at, 777, name, uid=uid)]))[0].memory.game, (at, name, uid)
    # Most of Epic's games have a name of 32 digits in the log, and most ends no code: a program that nobody has open beside a game was the game.
    f, w, _ = explained(pc, journal(kernel=[kill(T0 + 7199, 777, "RocketLeague.ex")]))
    assert f.memory.game and w.notify and (w.cause, w.source) == ("memory", "recorded")
    assert explained(pc, journal(kernel=[kill(T0 + 7203, 777, "FortniteClient-")]))[0].memory is None                     # after its end


def test_a_game_of_epics_launcher_that_ended_without_an_error_was_not_the_program_that_was_closed(pc, kernel_log):
    pc.epic_ran(lasted=7200, more=" exit_code=0")
    f, w, _ = explained(pc, journal(kernel=[kill(T0 + 7199, 777, "blender")]))
    assert not f.memory.game and w.source != "recorded" and not w.notify


def test_a_helper_that_was_closed_long_before_a_forced_stop_was_not_the_game(pc, kernel_log):
    """25 seconds after it the person forced the game to stop, which leaves the same code as the kernel does."""
    pc.game("5", "Hollow Knight")
    pc.ran("5", lasted=7200, code=137)
    f, w, _ = explained(pc, journal(kernel=[kill(T0 + 7175, 5001, "crashhandler64")]))
    assert not f.memory.game and not w.notify


def test_a_game_that_shut_down_in_order_was_not_closed_by_the_system(pc, kernel_log):
    """Its own log says so, and the launcher's code too: the browser that was closed in the same moment, and even a left-over part of the game, is not the game."""
    pc.epic_ran(lasted=7200, more=" exit_code=0")
    logs = pc.home / L.EPIC_HOMES[0] / "compat/compatdata/Fortnite/pfx/drive_c/users/steamuser/AppData/Local/FortniteGame/Saved/Logs"
    logs.mkdir(parents=True)
    (logs / "FortniteGame.log").write_text(unreal(T0 + 7198, "LogExit: Game engine shut down") + "\n")
    os.utime(logs / "FortniteGame.log", (T0 + 7199, T0 + 7199))
    for name in ("Isolated Web Co", "FortniteClient-"):
        f, w, text = explained(pc, journal(kernel=[kill(T0 + 7199, 777, name)]))
        assert f.shut and not w.notify and "ran out of memory" not in w.title and "closed the game" not in text, (name, w.title)


def test_a_game_of_epics_launcher_was_not_stopped_with_steams_button(pc, kernel_log):
    pc.epic_ran(lasted=7200, more=" exit_code=143")
    f, w, _ = explained(pc)
    assert W.in_a_line(f, w).startswith("It was stopped from outside, for example with its launcher's Stop button.")


@pytest.mark.parametrize("at, cause, source", [(8, "memory", "recorded"), (12, "memory", "likely"), (100, "memory", "likely")])
def test_a_helper_that_was_closed_for_memory_is_not_the_game(pc, kernel_log, at, cause, source):
    """TGOS sees to it that a game goes on without one (D-282)."""
    pc.game("5", "Hollow Knight")
    pc.ran("5", lasted=2400, code=1)
    f, w, text = explained(pc, journal(kernel=[kill(T0 + 2400 - at, 5001, "crashhandler64")]))
    assert (w.cause, w.source) == (cause, source) and ("the system closed the game" in w.summary) is (source == "recorded")


@pytest.mark.parametrize("code, pid, later, game", [(137, 5000, 30, True), (137, 5001, 30, True), (0, 5000, 30, True), (1, 5000, 11, True), (1, 5001, 30, False), (0, 5001, 30, False), (137, 5000, 90, False)])
def test_a_game_whose_other_programs_live_on_for_a_while_was_closed_all_the_same(pc, kernel_log, code, pid, later, game):
    """The rest of its group lives on (D-282), and Steam says that the game has ended when the last one has. The process whose code is the game's, or a code that says "killed", settles it."""
    pc.game("5", "Hollow Knight")
    end = T0 + 7200
    with pc.log.open("a") as f:
        f.write("\n".join([f"[{stamp(T0)}] AppID 5 adding PID 5000 as a tracked process {GAME % 5}", f"[{stamp(T0)}] AppID 5 adding PID 5001 as a tracked process",
                           f"[{stamp(end - later + 1)}] AppID 5 no longer tracking PID 5000, exit code {code}", f"[{stamp(end)}] AppID 5 no longer tracking PID 5001, exit code -1",
                           f"[{stamp(end)}] Remove 5 from running list"]) + "\n")
    f, w, text = explained(pc, journal(kernel=[kill(end - later, pid, "hollow_knight")]))
    assert f.memory.game is game and (w.title.endswith(": the PC ran out of memory") and w.notify) is game


def test_little_memory_is_not_told_as_none(pc, kernel_log):
    pc.ran("5", lasted=480, code=1)
    at, line = kill(T0 + 470, 99, "tail")
    text = explained(pc, journal(kernel=[(at, line.replace("14000000", "300").replace("680064", "0"))]))[2]
    assert "The system closed \"tail\"" in text and "GB of memory" not in text


def test_a_card_that_hung_for_the_game_is_not_said_to_have_hit_another_program(pc, kernel_log):
    """The memory is full, the card stops, and the driver names the game itself."""
    pc.game("5", "Hollow Knight")
    pc.ran("5", lasted=2400, code=137)
    amd = "amdgpu 0000:03:00.0: amdgpu: "
    stop = [(T0 + 2360, amd + "ring gfx_0.0.0 timeout, signaled seq=1, emitted seq=2"), (T0 + 2361, amd + "Process game.exe pid 5000 thread x pid 5001"), (T0 + 2370, amd + "GPU Recovery Failed: -110")]
    f, w, text = explained(pc, journal(kernel=[*stop, kill(T0 + 2399, 5000)]))
    assert w.cause == "memory" and "the graphics card stopped responding" in text and "That hit" not in text and "Restart the PC before you play again." in text
    f, w, _ = explained(pc, journal(kernel=[kill(T0 + 2340, 5001, "crashhandler64"), *stop]))                            # only a helper was closed, and earlier
    assert w.cause == "graphics" and "That hit" not in _


def ends_so_each_time(pc, monkeypatch, starts, core=0, **how):
    """The titles of the notices when a game or tool is opened and closed at these times, in seconds."""
    told = []
    for n, at in enumerate(starts):
        pc.ran("5", start=T0 + at, pid=5000 + 10 * n, **how)
        monkeypatch.setattr(W.time, "time", lambda at=at: T0 + at + 300.0)
        s = W.sessions(pc.home)[-1]
        W.check(W.instance(s), pc.home, ENTRIES, lambda p: told.append(p.title), journal(*([(s.start and 5000 + 10 * n, core, "", s.end - 1.0)] if core else [])))
    return told


@pytest.mark.parametrize("how", [{"code": 1, "lasted": 40}, {"code": 0, "lasted": 90, "core": 11}], ids=["an error", "a crash"])
def test_what_ends_so_whenever_it_is_closed_is_told_once_a_day(pc, monkeypatch, how):
    """A small tool that was added to Steam and always ends with an error, a game that crashes on the way out: ten notices in an evening teach people to ignore them. The reports are all saved."""
    pc.game("5", "Tool")
    assert len(ends_so_each_time(pc, monkeypatch, [600 * n for n in range(10)], **how)) == 1
    assert len(list(P.user_dir(pc.home).glob("*.json"))) > 1
    assert len(ends_so_each_time(pc, monkeypatch, [600 * 10 + 86400], **how)) == 1
    pc.game("6", "Other")
    assert ends_so_each_time(pc, monkeypatch, [200000], **{**how, "code": 127, "lasted": 1, "core": 0}) == ['"Tool" couldn\'t start']          # that is no way to close it


@pytest.mark.parametrize("lasted", [100, 3000])
def test_a_game_that_crashes_whenever_it_is_closed_falls_silent_after_a_word_about_it(pc, monkeypatch, lasted):
    pc.game("5", "Tool")
    day = 86400
    told = [ends_so_each_time(pc, monkeypatch, [n * day], lasted=lasted, code=0, core=(11, 6)[n % 2]) for n in range(18)]
    assert [len(x) for x in told] == [1] * 3 + [0] * 13 + [1] * 2                                    # for two weeks, and it is news again
    said = [W.whyprogram.LAST_TIME in p.summary for p in sorted(P.read_all(pc.home)[0], key=lambda p: p.time)]
    assert len(said) == P.KEEP_OF_ONE and not any(said)                                             # the silent ones don't say it
    last = pc.game("6", "Other") and [ends_so_each_time(pc, monkeypatch, [(20 + n) * day], lasted=4, code=0, core=11) for n in range(5)]
    assert [len(x) for x in last] == [1] * 5                                                        # one that dies at its start is told at each try


def test_the_third_days_notice_about_a_games_crash_says_that_it_is_the_last(pc, monkeypatch):
    pc.game("5", "Tool")
    for n in range(3):
        ends_so_each_time(pc, monkeypatch, [n * 86400], lasted=90, code=0, core=11)
        p = max(P.read_all(pc.home)[0], key=lambda p: p.time)
        assert W._body(p).endswith(f"{W.whyprogram.LAST_TIME} Click to see more.") is (n == 2)


def test_another_error_of_the_same_game_is_told(pc, monkeypatch):
    """It was closed at noon with its harmless code, and in the evening it crashes."""
    pc.game("5", "Tool")
    assert len(ends_so_each_time(pc, monkeypatch, [0, 600], code=1, lasted=40)) == 1
    assert ends_so_each_time(pc, monkeypatch, [7200], code=3, lasted=40) == ['"Tool" closed after 40 seconds with an error (code 3)']
    assert ends_so_each_time(pc, monkeypatch, [9000], code=0, lasted=40, core=11) == ['"Tool" crashed after 40 seconds']
    assert ends_so_each_time(pc, monkeypatch, [10000], code=0, lasted=40, core=6) == ['"Tool" crashed after 40 seconds']


def test_a_small_tool_that_ends_with_an_error_each_time_is_no_news_at_each_of_ten_starts(pc, monkeypatch):
    """The third short start in a row is told, and the ones after it are not: nine of ten were."""
    pc.game("5", "Tool")
    assert len(ends_so_each_time(pc, monkeypatch, [120 * n for n in range(10)], code=1, lasted=40)) == 2


def test_a_game_that_dies_at_its_start_is_told_at_each_try(pc, monkeypatch):
    """Nobody closes a game in its first seconds, and who has followed the notice wants to know whether that helped."""
    pc.game("5", "Tool")
    assert len(ends_so_each_time(pc, monkeypatch, [0, 600, 1200], code=0, lasted=4, core=11)) == 3


def test_a_game_with_an_anti_cheat_is_told_each_time(pc, monkeypatch):
    pc.game("252490", "Rust")
    told = []
    for n in range(3):
        pc.ran("252490", start=T0 + 1000 * n, lasted=40, code=1)
        s = W.sessions(pc.home)[-1]
        W.check(W.instance(s), pc.home, ENTRIES, lambda p: told.append(p.title), journal())
    assert len(told) == 3


def test_a_game_that_was_stopped_with_the_button_is_not_said_to_have_lacked_memory(pc, kernel_log):
    pc.ran("5", lasted=7200, code=143)
    f, w, _ = explained(pc)
    assert w.cause == "stopped" and W.in_a_line(f, w) == "It was stopped from outside, for example with Steam's Stop button."


def test_a_game_that_dies_when_the_pc_wakes_up(pc, kernel_log, monkeypatch):
    n = 8 * 3600
    pc.ran("5", lasted=n, code=139)
    f, w, text = explained(pc, journal((5001, 11, "", T0 + n - 1.0), kernel=[(T0 + n - 20.0, "PM: suspend exit")]))
    assert (w.cause, w.save, w.notify) == ("wake", True, True) and w.title == "Steam's game 5 crashed 20 seconds after the PC woke up"
    assert w.summary.endswith("Next time, save and close the game before the PC sleeps. If you were just closing it, nothing's wrong.") and "The system recorded the crash" in text
    assert all(explained(pc, journal(kernel=[(T0 + n - ago, "PM: suspend exit")]))[1].cause == "error" for ago in (150.0, 500.0))
    pc.ran("5", start=T0 + n + 100, lasted=600, pid=6000)
    assert explained(pc, journal(kernel=[(T0 + n + 690.0, "PM: suspend exit")]))[1].cause == "normal"                 # closed by hand, right after the PC woke up


def on_a_drive(pc, app="1086940", name="Baldur's Gate 3"):
    """A second library of Steam's, on a drive of its own. Steam's list names what lies in it also when the drive is not there."""
    drive = pc.home / "mnt/usb/SteamLibrary"
    (drive / "steamapps/common" / name).mkdir(parents=True)
    (drive / "steamapps" / f"appmanifest_{app}.acf").write_text(f'"AppState"\n{{\n"appid" "{app}"\n"name" "{name}"\n"installdir" "{name}"\n}}\n')
    (pc.root / "steamapps/libraryfolders.vdf").write_text(f'"libraryfolders"\n{{\n"0"\n{{\n"path" "{pc.root}"\n}}\n"1"\n{{\n"path" "{drive}"\n"apps"\n{{\n"{app}" "150000000000"\n}}\n}}\n}}\n')
    return drive


@pytest.mark.parametrize("code,crash", [(135, 7), (6, 0)], ids=["a bus error", "a page that could not be read"])
def test_a_game_whose_drive_is_gone(pc, monkeypatch, code, crash):
    import shutil
    drive = on_a_drive(pc)
    monkeypatch.setattr(W.time, "time", lambda: T0 + 6000.0)
    pc.ran("1086940", lasted=5990, code=code)
    run = journal(*([(5001, crash, "", T0 + 5989.0)] if crash else []))
    assert explained(pc, run)[1].cause == ("crash" if crash else "error")
    shutil.rmtree(pc.home / "mnt/usb")
    f, w, text = explained(pc, run)
    assert (w.cause, w.save, w.notify) == ("drive", True, True) and w.title.endswith(": its drive is gone") and "Plug it in again" in w.summary and "Verify integrity" not in text
    assert explained(pc)[1].cause == "drive"
    monkeypatch.setattr(W.time, "time", lambda: T0 + 9000.0)
    assert explained(pc, run)[1].cause != "drive"                                                                       # unplugged since then: that says nothing about the end
    pc.ran("77", start=T0 + 8990, lasted=5, code=6)
    assert explained(pc, run)[1].cause != "drive" and not drive.exists()                                                # a game that Steam's list does not have on that drive


def test_a_drive_that_was_unplugged_after_an_ordinary_end_is_no_reason(pc, monkeypatch):
    import shutil
    on_a_drive(pc)
    monkeypatch.setattr(W.time, "time", lambda: T0 + 6000.0)
    pc.ran("1086940", lasted=5990)
    shutil.rmtree(pc.home / "mnt/usb")
    assert explained(pc)[1].cause == "normal"


def test_a_game_that_is_here_is_not_gone_with_an_old_drive(pc, monkeypatch):
    """Steam's list can still name it on a drive that it was moved away from."""
    import shutil
    on_a_drive(pc)
    shutil.rmtree(pc.home / "mnt/usb")
    pc.game("1086940", "Baldur's Gate 3")
    monkeypatch.setattr(W.time, "time", lambda: T0 + 6000.0)
    pc.ran("1086940", lasted=5990, code=6)
    assert explained(pc)[1].cause == "error"


def test_waking_the_pc_does_not_let_a_windows_game_in(pc, kernel_log):
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090", lasted=20, code=1)
    f, w, _ = explained(pc, journal(kernel=[(T0 + 5.0, "PM: suspend exit")]))
    assert f.woke and w.cause != "wake" and "doesn't support Linux" in w.title + w.summary


def test_the_advice_fits_a_game_that_was_added_by_hand_and_one_made_for_linux(pc):
    pc.ran("3000000001", lasted=14, code=139)
    _f, w, text = explained(pc)
    assert w.title.startswith("A game that you added to Steam closed") and "Verify integrity" not in text and "in Steam," not in w.summary and "install the game again" in w.summary and "without Steam" not in text      # nothing opens a Windows program there
    pc.ran("3000000001", start=T0 + 100, lasted=1, code=127)
    _f, w, text = explained(pc)
    assert w.title == "A game that you added to Steam couldn't start" and "Properties > Shortcut" in text and "Verify integrity" not in text
    pc.game("5", "Old Game")
    with pc.log.open("a") as f:
        f.write("\n".join(x.replace("/x/common/Proton 11.0/proton waitforexitandrun ", "") for x in steam_lines("5", T0 + 200, 1, code=127)) + "\n")
    f, w, text = explained(pc)
    assert not f.session.proton and "Proton isn't installed" not in text and "This is the game's Linux version." in text
    pc.ran("5", start=T0 + 300, lasted=1, code=127)
    assert "or Proton isn't installed." in explained(pc)[1].summary


def test_a_game_that_steam_found_running_has_no_length(pc):
    """Steam was closed or crashed while the game ran, and finds it when it comes back. Nobody knows how long it ran, so it did not "close after 30 seconds"."""
    pc.game("252490", "Rust")
    pc.log.write_text("\n".join([f"[{stamp(T0)}] AppID 252490 adding PID 5001 as a tracked process", f"[{stamp(T0)}] AppID 252490 PID 5001 was launched outside Steam, using container PID 1 as root",
                                 f"[{stamp(T0 + 30)}] AppID 252490 no longer tracking PID 5001, exit code -1", f"[{stamp(T0 + 30)}] Remove 252490 from running list"]) + "\n")
    f, w, _ = explained(pc)
    assert not f.timed and w.cause == "normal" and not w.save
    f, w, text = explained(pc, journal((5001, 11, "")))
    assert w.title == "Rust crashed" and w.save and w.notify and "Steam found it already running at 05:03:44, and it ended at 05:04:14." in text.replace(W.clock(T0), "05:03:44").replace(W.clock(T0 + 30), "05:04:14")


@pytest.mark.parametrize("gap", [3, 6, 9, 12])
def test_no_notice_for_a_game_that_starts_itself_again(pc, monkeypatch, gap):
    """Some games end at once and have Steam start them again, and Steam compares their saved games in between."""
    pc.game("1938090", "Call of Duty")
    assert [at for at, _ in played(pc, monkeypatch, [0, 3 + gap], lasted=3)] == [3 + gap + 3 + W.RELAUNCH]
    assert W.RELAUNCH > 12


def test_a_notice_that_had_to_wait_is_dropped_when_the_game_runs_again(pc, monkeypatch):
    """A program filled the screen for as long as the notice waited (D-386), and by then the same game had been started again."""
    from tgos.dashboard import notice
    pc.game("1938090", "Call of Duty")
    pc.ran("1938090")
    news = []
    monkeypatch.setattr(notice, "show", lambda n, still=None, **k: news.append(still) or True)
    assert W.check(W.instance(W.sessions(pc.home)[-1]), pc.home, ENTRIES, run=journal()) == 0
    assert news[0]() is True
    pc.ran("1938090", start=T0 + 100)
    assert news[0]() is False


def test_a_first_part_with_an_error_is_told_as_quickly_as_ever(pc):
    seen, now = [], time.monotonic()
    w = W.Watcher(pc.home, lambda s: seen.append(s.app))
    for app, k in (("1", {}), ("2", dict(exit_code=127)), ("3", dict(signal=11)), ("4", dict(end=T0 + W.BRIEF + 1.0))):
        w.waiting["steam", app] = now - W.SETTLE - 1, L.Session(**{"launcher": "steam", "app": app, "start": T0, "end": T0 + 2.0, "exit_code": 0, **k}), L.SteamLog()
    w._hand_over()
    assert seen == ["2", "3", "4"]


@pytest.mark.parametrize("back", [8, 14, 40, 58, None])
def test_a_card_that_takes_long_to_come_back_is_not_told_as_gone(pc, monkeypatch, kernel_log, back):
    """Restarts of 14 and of 58 seconds were reported. After a single look the notice said "restart the PC", while the card was just coming back."""
    pc.game("5", "Zed")
    pc.ran("5", lasted=300, code=1)
    at, now, told = T0 + 298, [T0 + 306.0], []
    lines = [(at, "ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102"), (at + 0.1, " Process game.exe pid 5001 thread game.exe:cs0 pid 5005"), (at + 0.2, "GPU reset begin!. Source:  1")]
    lines += [(at + back, "GPU reset(1) succeeded!")] if back else []
    monkeypatch.setattr(W.time, "time", lambda: now[0])

    def run(argv, **k):
        return journal(kernel=[(when, f"amdgpu 0000:03:00.0: {x}") for when, x in lines if when <= now[0]])(argv, **k)
    assert W.check(W.instance(W.sessions(pc.home)[-1]), pc.home, ENTRIES, lambda p, _sent: told.append(p), run, lambda s: now.__setitem__(0, now[0] + s)) == 0
    (p,) = told
    assert ("Restart the PC before you play again." in p.summary) == (back is None) and ("Start it again" in p.summary) == (back is not None)
    assert now[0] - at < (back + 11 if back else 81)                    # no longer than it has to


def test_the_report_from_during_the_game_goes_when_the_games_own_says_it_too(pc, kernel_log):
    """One stop of the graphics card, and two reports about it: the one that was written while the game ran, and the one about its end."""
    pc.game("5", "Zed")
    pc.ran("5", lasted=300, code=1)
    lines = ["ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102", " Process game.exe pid 5001 thread game.exe:cs0 pid 5005", "Starting gfx_0.0.0 ring reset", "Ring gfx_0.0.0 reset succeeded"]
    at = T0 + 280
    folder = P.user_dir(pc.home, {})
    P.save(W.graphics.in_the_game(hung(5001, at=at), "Zed"), folder)
    P.save(W.graphics.in_the_game(hung(5001, at=T0 - 900), "Zed"), folder)                                           # another stop: that one stays
    P.save(P.Problem("game_quit", P.make_id("game/x", at), P.utc(at), "Another report of that second", "Summary", []), folder)
    run = journal(kernel=[(at + i / 10, f"amdgpu 0000:03:00.0: {x}") for i, x in enumerate(lines)])
    assert W.check(W.instance(W.sessions(pc.home)[-1]), pc.home, ENTRIES, lambda *_: None, run) == 0
    left = P.read_all(pc.home)[0]
    assert [(p.kind, P.seconds(p.time)) for p in left if p.kind == "graphics"] == [("graphics", T0 - 900)] and len(left) == 3
    assert '"Zed" closed after 5 minutes: the graphics card stopped responding' in [p.title for p in left]
    assert len(list(folder.glob("*.txt"))) == 3


@pytest.mark.parametrize("title,name,k", [
    ("Easy Anti-Cheat couldn't reach its server", "Game X", dict(said=[L.Said("Easy Anti-Cheat", False, "x", 505)])), ("it doesn't support Linux", "Game X", {}),
    ("it doesn't support Linux", '"' + "Long Name " * 11 + '"', {}), ("", '"' + "W" * 80 + '"', dict(crash=11)), ("", '"' + "Long Name " * 11 + '"', dict(code=5))])
def test_a_long_name_does_not_push_the_reason_out_of_the_title(title, name, k):
    p = notice_of(CLOSED, name, **k)[1]
    assert len(p.title) <= W.LONGEST_TITLE and p.title.endswith(title) and p.title.startswith(name[:20]) and p.title.count('"') in (0, 2)


def test_a_notice_whose_report_could_not_be_saved_says_so(monkeypatch):
    p, free = P.Problem("game_quit", "x", P.utc(time.time()), "Title", "One. Two."), [0]
    monkeypatch.setattr(shutil, "disk_usage", lambda _path: types.SimpleNamespace(free=free[0]))
    assert W._body(p) == "One. Two. The report couldn't be saved: the disk is full."
    free[0] = 10 ** 9                                           # the folder can belong to somebody else, for example: the disk is not blamed for that
    assert W._body(p) == "One. Two. The report couldn't be saved."
    p.time = P.utc(time.time() + 10 * 365 * 86400)
    assert W._body(p) == "One. Two. The report couldn't be saved: the clock of this PC is wrong."
    p.text_file, p.summary = "x", " ".join(f"This is sentence number {i} of a very long text." for i in range(20))
    body = W._body(p)
    assert len(body) <= W.LONGEST_BODY and body.endswith("of a very long text. Click to see more.") and len(body) > 250
    p.summary = "x" * 400
    assert len(W._body(p)) == W.LONGEST_BODY and "xxx... Click" in W._body(p)


def test_after_a_restart_a_game_is_not_said_to_be_still_running(pc, monkeypatch, capsys):
    """The PC froze in the middle of a game: the launcher's log has no end of it, but the PC was started since."""
    pc.game("5", "Zed")
    pc.log.write_text("\n".join(steam_lines("5", T0, 5)[:2]) + "\n")
    assert "is still running. If it isn't, Steam closed before the game did." in why(monkeypatch, capsys, "--home", str(pc.home))[1].out
    monkeypatch.setattr(W, "_started_before", lambda s: True)
    out = why(monkeypatch, capsys, "--home", str(pc.home))[1].out
    assert "still running" not in out and "was still open when the PC or Steam went off." in out and "`ujust tgos-why list`" in out


def test_who_finds_no_game_is_shown_where_to_look(pc, monkeypatch, capsys):
    monkeypatch.setattr(P.read_all, "__defaults__", ({}, pc.home / "root", 1000))
    rc, out = why(monkeypatch, capsys, "--home", str(pc.home))
    assert rc == 1 and "A game from another launcher than Steam and Epic's shows up here only if the system recorded a crash" in out.out and "tgos-why list" not in out.out
    (saved := P.user_dir(pc.home, {})).mkdir(parents=True)
    P.save(P.Problem("game_quit", P.make_id("game/x", T0), P.utc(T0), "Title", "Summary", []), saved)
    if os.getuid() == 0:                                                                                              # `why` runs as another account here, and reads only what is its own
        for p in (saved, *saved.iterdir()):
            os.chown(p, 1000, -1)
    assert "For older reports, run: ujust tgos-why list" in why(monkeypatch, capsys, "--home", str(pc.home), "zed")[1].out


def test_the_switch_says_which_notices_it_means(pc, monkeypatch, capsys):
    on, off = (why(monkeypatch, capsys, "--home", str(pc.home), "--notices", x)[1].out for x in ("on", "off"))
    assert "anti-cheat" not in on and all(x in on for x in ("crashes", "can't start", "memory", "graphics card")) and "still saved" in off


# --- what a player reads, in full (evidence/why-game-quit/examples.md) ---------------------------------------------------------------------------

EXAMPLES = REPO / "evidence/why-game-quit/examples.md"
RICOCHET = [entry(id="c", title="Call of Duty", anti_cheat=["ricochet"], profile=None, status="blocked_proprietary_os_dependency", trust_signals=[
    {"kind": "required_on_windows", "signals": ["secure_boot", "tpm"], "said": "The game needs both on Windows.", "by": "The publisher", "date": "2026-06-04", "source": "https://example.org/"}])]
EPIC = [entry(id="f", title="Fortnite", status="fully_verified")]


def example(title, name, entries, whole=False, **k) -> str:
    """One case as a player sees it. The passed checks are counted, not listed, except with `whole`."""
    launcher, code = k.pop("launcher", "steam"), k.pop("code", 0)
    s = L.Session(launcher, k.pop("app", "5"), T0, T0 + k.pop("lasted", 14), code, proton=k.pop("proton", True), signal=k.pop("by_signal", None), flatpak=k.pop("flatpak", False),
                  clock_moved=k.pop("clock_moved", False), native=k.pop("native", False))
    k.setdefault("graphics_read", True)
    s.pids = k.pop("pids", set())
    f = W.Facts(s, name, entries, checks=k.pop("checks", None) or W.Checks(list(ALL), mode="protected", at=T0 - 900), signal=k.pop("crash", 0), **k)
    w = W.explain(f)
    lines = P.as_text(W.report(f, w)).splitlines()
    if not whole:
        passed = [i for i, x in enumerate(lines) if x.startswith("  \u2714 Passed: ")]
        lines = [f"  ({len(passed)} line{'' if len(passed) == 1 else 's'}: Passed)" if passed and i == passed[0] else x for i, x in enumerate(lines) if i not in passed[1:]]
    kept = "saved, with a notice" if w.notify else "saved, no notice" if w.save else "only for `tgos why`"
    return f"## {title}\n\nReason from: {w.source}. {kept[0].upper()}{kept[1:]}.\n\n```\n" + "\n".join(lines).strip() + "\n```\n"


def hung(pid, name="game.exe", at=T0 + 280, whole=False, failed=False):
    """A graphics card that stopped responding, by the lines that the kernel's driver writes (tests/test_graphics.py)."""
    lines = ["ring gfx_0.0.0 timeout, signaled seq=100, emitted seq=102", f" Process {name} pid {pid} thread {name[:9]}:cs0 pid {pid + 4}", "Starting gfx_0.0.0 ring reset"]
    lines += (["Ring gfx_0.0.0 reset failed", "GPU reset begin!. Source:  1", "VRAM is lost due to GPU reset!", "GPU reset(1) succeeded!"] if whole else
              ["Ring gfx_0.0.0 reset failed", "GPU reset begin!. Source:  1", "GPU reset end with ret = -110", "GPU Recovery Failed: -110"] if failed else ["Ring gfx_0.0.0 reset succeeded"])
    (stop,) = W.graphics.stops_in([W.graphics.Row(at + i / 10, f"amdgpu 0000:03:00.0: {x}") for i, x in enumerate(lines)])
    return stop


def example_of_the_card(title, p) -> str:
    return f"## {title}\n\nReason from: recorded. Saved, with a notice.\n\n```\n{P.as_text(p).strip()}\n```\n"


def examples() -> str:
    def eac(code, said):
        return [L.Said("Easy Anti-Cheat", code == L.EAC_LOADED, said, code)]
    no_sb, no_iommu = a_pc(secure_boot=False), a_pc(iommu_groups=0, dmar_or_ivrs_present=False)
    own_start = a_pc(iommu_groups=0, dmar_or_ivrs_present=False)
    own_start.passed.remove("K-10")
    own_start.failed.append("K-10")
    own_start.fixes["K-10"] = "Boot an unchanged TGOS release (shortened here)."
    steamos = [entry(profile="proton-runtime", anti_cheat=["battleye"], status="pending_publisher_authorization",
                     steamos_only={"seen": "It ran on SteamOS and nowhere else.", "by": "A player", "date": "2026-12-01", "source": "https://example.org/"})]
    story = [entry(profile="proton-runtime", anti_cheat=["battleye"], status="pending_publisher_authorization", offline_play="story mode")]
    cs2, fortnite = ([x for x in ENTRIES if x["id"] == i] for i in ("counter-strike-2", "fortnite"))
    virtual = W.Checks(list(ALL), mode="protected", at=T0 - 900, warned=["TPM-1"], virtual=True)
    general = a_pc("tgos-0.1.8-general")
    return "\n".join([
        "# What a player reads: examples\n\nMade up for the tests, not seen on a PC (UNIT). `tests/test_why_game.py` compares this file with what the code writes; after a change of a sentence, write it "
        "again with\n`PYTHONPATH=src:tests python3 -c 'import test_why_game as t; t.EXAMPLES.write_text(t.examples())'` and read what changed. The notice shows the title and the first paragraph.\n",
        example("Call of Duty closes without a word, on a PC that passes everything", "Call of Duty", RICOCHET, whole=True),
        example("The same with Secure Boot off", "Call of Duty", RICOCHET, whole=True, checks=no_sb),
        example("The same with a crash record", "Call of Duty", RICOCHET, crash=11, lasted=40),
        example("Fortnite, and Epic's launcher found Secure Boot off", "Fortnite", EPIC, launcher="epic", code=None, checks=no_sb,
                ready=L.Readiness(T0 - 3, ["SecureBoot"])),
        example("Fortnite in General mode", "Fortnite", EPIC, launcher="epic", code=None, checks=general, ready=L.Readiness(T0 - 3, ["Lockdown", "KexecEnabled", "BpfLsm", "IommuPassthrough"])),
        example("Fortnite, and Epic's launcher and TGOS disagree", "Fortnite", EPIC, launcher="epic", code=None, ready=L.Readiness(T0 - 3, ["IommuDisabled", "SomethingNew"])),
        example("Fortnite, and Epic's servers refuse the PC (the line was never seen in this form)", "Fortnite", EPIC, launcher="epic", code=None, lasted=300,
                ready=L.Readiness(T0 - 3, []), said=[L.Said("Fortnite", False, "Sanction state updated: restriction active, 2 requirement(s), blocked from play: yes", 2)]),
        example("Easy Anti-Cheat's requirements, without a word of the launcher", "Game X", [entry()], checks=own_start, lasted=100),
        example("In a virtual machine", "Game X", [entry()], checks=virtual),
        example("Steam's tool for the anti-cheat is missing", "Game X", OPEN, missing_runtime="Proton EasyAntiCheat Runtime",
                said=eac(204, "No anti-cheat module has been found for this game and platform.")),
        example("Easy Anti-Cheat found no Linux version", "Game X", OPEN, said=eac(204, "No anti-cheat module has been found for this game and platform.")),
        example("Easy Anti-Cheat could not load", "Game X", OPEN, checks=no_iommu, said=eac(206, "Failed to load the anti-cheat module.")),
        example("Easy Anti-Cheat could not load, and Epic's launcher had found Secure Boot off", "Fortnite", EPIC, launcher="epic", code=None, checks=no_sb,
                ready=L.Readiness(T0 - 3, ["SecureBoot"]), said=eac(206, "Failed to load the anti-cheat module.")),
        example("Easy Anti-Cheat didn't reach its server", "Game X", OPEN, said=eac(505, "Could not reach the Easy Anti-Cheat CDN, launching with null client")),
        example("A crash after Easy Anti-Cheat had started", "Game X", [entry()], crash=11, lasted=70, checks=no_iommu, said=eac(301, "Easy Anti-Cheat successfully loaded in-game")),
        example("A crash on a PC that also misses a requirement", "Game X", [entry()], crash=6, lasted=70, checks=no_iommu),
        example("A crash at the end of an evening", "Game X", OPEN, crash=11, lasted=3 * 3600),
        example("An error code", "Game X", OPEN, code=139, proton=False),
        example("An error after Easy Anti-Cheat had started", "Game X", OPEN, code=1, said=eac(301, "Easy Anti-Cheat successfully loaded in-game")),
        example("The PC's memory was full, and the system closed the game", '"Game X"', [], lasted=7200, code=137, memory=W.Full(T0 + 7199, "game.exe", 14680064, True)),
        example("The memory was full, and the system had closed another program", "Game X", OPEN, lasted=486, code=1, memory=W.Full(T0 + 436, "python3", 27262976)),
        example("The same, and the game ended without an error", '"Game X"', [], lasted=50, memory=W.Full(T0 + 40)),
        example("The drive with the game is gone", '"Game X"', [], lasted=2400, crash=7, code=135, drive_gone=True),
        example("The PC had just woken up", '"Game X"', [], lasted=8 * 3600 + 140, crash=11, code=139, woke=T0 + 8 * 3600 + 120.0),
        example("A crash of a game without an anti-cheat", '"Game X"', [], crash=11, lasted=40),
        example("A program that couldn't be started", '"Game X"', [], code=127, lasted=1, launcher="epic", checks=W.Checks()),
        example("The same for a game made for Linux", '"Game X"', [], code=127, lasted=1, proton=False),
        example("The same for a program that was added to Steam by hand", "A game that you added to Steam", [], code=127, lasted=1, app="3000000001"),
        example("Call of Duty, and Proton is missing", "Call of Duty", RICOCHET, code=127, lasted=1),
        example("Counter-Strike 2 through Proton", "Counter-Strike 2", cs2, code=1, lasted=3, native=True, known=W.games.when_it_closes(cs2[0], "steam")),
        example("7 Days to Die, which has a Linux version, through Proton", "7 Days to Die", [x for x in ENTRIES if x["id"] == "7-days-to-die"], code=1, lasted=2400, native=True),
        example("Counter-Strike 2, and its Linux version couldn't be started", "Counter-Strike 2", cs2, code=127, lasted=1, proton=False, native=True, known=W.games.when_it_closes(cs2[0], "steam")),
        example("A game whose Windows folder belongs to another account", '"Game X"', [], code=1, lasted=3, folder_of="another account on this PC"),
        example("The same, and it belongs to root", '"Game X"', [], code=1, lasted=3, folder_of="root"),
        example("Fortnite from the app store's launcher, without Epic's helper", "Fortnite", EPIC, launcher="epic", code=None, lasted=6, flatpak=True, crash=None, no_helper=True),
        example("Fortnite, and the graphics card stopped responding", "Fortnite", EPIC, launcher="epic", code=None, lasted=300, graphics=hung(5000, "FortniteClient"),
                known=W.games.when_it_closes(fortnite[0], "epic")),
        example("No reason found", "Game X", OPEN, crashed_before=0.0),
        example("No reason found, and the system's list of crashes can't be read", "Game X", OPEN, crash=None, said=eac(301, "Easy Anti-Cheat successfully loaded in-game")),
        example("No reason found, for a game that TGOS doesn't know", '"Game X"', [], crash=None, checks=W.Checks([i for i in ALL if i != "K-2"], [], ["K-2"])),
        example("A game with a story mode and closed online play", "Game X", story),
        example("The same, with an error code", "Game X", story, code=5),
        example("A game that only asks for Secure Boot in a part of it (on Windows)", "Rust", [x for x in ENTRIES if x["id"] == "rust"], checks=no_sb),
        example("A game that was seen to run on SteamOS only", "Game X", steamos, lasted=100),
        example("Call of Duty after a reset of the firmware: TPM, Secure Boot and IOMMU are off", "Call of Duty", RICOCHET,
                checks=measured_by_tgos(tpm_present=False, tpm_version=None, secure_boot_efivar=0, iommu_groups=0, dmar_or_ivrs_present=False)),
        example("General mode, and Secure Boot off as well", "Game X", [entry()], checks=a_pc("tgos-0.1.8-general", secure_boot=False, sig_enforce=False)),
        example("The game ran before the PC was restarted", "Call of Duty", RICOCHET, checks=W.Checks(restarted=True)),
        example("The launcher found something, and TGOS has no result", "Game X", [entry()], launcher="epic", checks=W.Checks(), ready=L.Readiness(T0 - 3, ["SecureBoot"])),
        example("The PC's clock was changed while the game ran", "Game X", OPEN, clock_moved=True, crash=None, said=eac(204, "No anti-cheat module has been found for this game and platform.")),
        example("The third short start in a row", '"Game X"', [], lasted=72, tries=3),
        example("A process of the game crashed before its end", "Game X", OPEN, lasted=50, crashed_before=T0 + 2),
        example("A number of Easy Anti-Cheat's that TGOS doesn't know", "Game X", OPEN, said=eac(999, "Something else.")),
        example("A game with EA Javelin", "Game X", [entry(anti_cheat=["javelin"], profile=None, status="blocked_proprietary_os_dependency")]),
        example("A game with Valve's own anti-cheat", "Game X", [entry(anti_cheat=["vac"])]),
        example("Epic's launcher names a signal", "Game X", OPEN, launcher="epic", code=None, by_signal=11),
        example("A crash an hour after Easy Anti-Cheat had not reached its server", "Game X", OPEN, crash=11, lasted=4000,
                said=eac(505, "Could not reach the Easy Anti-Cheat CDN, launching with null client")),
        example("The graphics card stopped responding, and the driver named the game", "Game X", OPEN, lasted=3000, crash=6, pids={5000}, graphics=hung(5000, at=T0 + 2988)),
        example("The whole graphics card had to be restarted", "Game X", OPEN, lasted=300, code=1, graphics=hung(4000, "kwin_wayland", whole=True)),
        example("The graphics card did not come back", '"Game X"', [], lasted=3000, code=137, graphics=hung(5000, at=T0 + 2910, failed=True)),
        example("Only a browser's work was stopped", "Game X", OPEN, code=1, graphics_other=hung(4000, "firefox", at=T0 + 3)),
        example("Fortnite closed in order after half a minute", "Fortnite", EPIC, launcher="epic", code=None, lasted=3000, shut=T0 + 30.0, crashed_after=T0 + 2990.0),
        example("The part of the desktop that shows the game crashed", "Game X", OPEN, lasted=3000, code=1, desktop="Xwayland", desktop_at=T0 + 2998),
        example("The game crashed while it was cleaning up, after its work", "Game X", OPEN, lasted=90, crash=11, leaving=True),
        example("The program around the game crashed, which a player puts there", "Game X", OPEN, lasted=90, crash=11, around_it="gamescope-wl"),
        example("The rest of a game that had crashed was stopped with Steam's button", "Game X", OPEN, code=143, lasted=640, crashed_before=T0 + 400.0),
        example("Steam's log has no exit code, and the PC records no crashes", "Game X", OPEN, code=None, lasted=40, crash=None, blind=L.NOT_RECORDED),
        example_of_the_card("While a game runs: the graphics card was restarted (a notice over the game)", W.graphics.in_the_game(hung(5000), "Game X")),
        example_of_the_card("While a game runs: the graphics card did not come back", W.graphics.in_the_game(hung(5000, failed=True), "Game X")),
        example_of_the_card("At the next login: the desktop had ended", W.graphics.at_the_login(hung(4000, "kwin_wayland", whole=True), True)),
        example_of_the_card("At the next login: the PC was restarted after that", W.graphics.at_the_login(hung(5000, failed=True), False)),
        *examples_of_programs()])


def test_what_a_player_reads_is_written_down(monkeypatch):
    """Every sentence in one place, so that a change of one is seen and read."""
    monkeypatch.setenv("TZ", "UTC")
    time.tzset()
    try:
        assert examples() == EXAMPLES.read_text(encoding="utf-8")
    finally:
        monkeypatch.undo()
        time.tzset()


# --- what the image runs --------------------------------------------------------------------------------------------------------------------

def test_it_never_touches_a_process():
    """D-256: log files only. No /proc of a process, no signal, no trace, no window of the game."""
    names = ("gamelogs.py", "whygame.py", "graphics.py", "whyprogram.py")
    for name in names:
        code = re.sub(r'"""[\s\S]*?"""', "", (REPO / "src/tgos" / name).read_text())
        assert set(re.findall(r"/proc[/\w]*", code)) <= {"/proc/uptime", "/proc/sys/kernel/core_pattern"}, name
        assert not re.search(r"os\.kill|ptrace|pidfd|/cmdline|/maps|LD_PRELOAD|/dev/|pkexec ", code), name
    ran = set(re.findall(r'\[\s*"([a-z-]+)", "--', "".join((REPO / "src/tgos" / n).read_text() for n in names)))
    assert ran == {"journalctl", "systemctl", "systemd-run"}


def example_of_a_program(title, crashed, around=None, **k):
    from tgos import whyprogram as X
    p, _ = X.report(crashed, around or X.Around(), **k)
    return f"## {title}\n\n```\n{P.as_text(p).strip()}\n```\n"


def examples_of_programs():
    from tgos import whyprogram as X

    def one(name, comm, exe, sig=11, n=0, app=None, **k):
        return X.Crashed(L.Record(4000 + n, sig, "", comm, exe, T0 + 50 + n, T0 + 51 + n), name, app and X.App(app, name, f"/usr/share/applications/{app}.desktop"), **k)
    kate, own = one("Kate", "kate", "/usr/bin/kate", 6, app="org.kde.kate"), one('"My tool"', "my-tool", "/opt/my-tool/my-tool", 11, 1)
    dead, bar, x = (one("x", c, f"/usr/bin/{c}", 6, 2, desktop=c, back=True) for c in ("kwin_wayland", "plasmashell", "Xwayland"))
    return [
        example_of_a_program("Any program that crashes (from here on: programs, not games)", [kate]),
        example_of_a_program("The same program on a third day: the last notice about it", [kate], last_time=True),
        example_of_a_program("A program that had finished, and crashed while it cleaned up (saved, no notice)", [kate], leaving=True),
        example_of_a_program("The same program again, inside the graphics driver, with its last words", [one("Kate", "kate", "/usr/bin/kate", 6, app="org.kde.kate", times=2)],
                             X.Around(library="libgallium-26.1.4.so", words=["terminate called after throwing an instance of 'std::bad_alloc'"])),
        example_of_a_program("A game that a launcher started which TGOS doesn't know", [one('"Celeste.bin.x86_64"', "Celeste.bin.x86", "~/Games/Celeste/Celeste.bin.x86_64", by="Lutris")]),
        example_of_a_program("A program, and the graphics card had stopped responding", [kate], X.Around(card=hung(4000, "kwin_wayland", whole=True))),
        example_of_a_program("A program, and the PC's memory was full", [kate], X.Around(memory=T0 + 49, memory_of="chrome")),
        example_of_a_program("A program, and the PC had just woken up", [kate], X.Around(woke=T0 + 45)),
        example_of_a_program("A program, and the disk is full", [kate], X.Around(disk_full=True)),
        example_of_a_program("Two programs within seconds", [kate, own]),
        example_of_a_program("The desktop, and what went with it", [dead, kate, own]),
        example_of_a_program("The part of the desktop that shows Steam and games", [x]),
        example_of_a_program("The taskbar", [bar]),
    ]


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
                                                 ("notices-on", 0, "why --notices on", 0), ("notices off", 0, "why --notices off", 0), ("notices on", 0, "why --notices on", 0), ("call of duty", 0, "why -- call of duty", 0), ("--watch", 1, "why -- --watch", 0),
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
        body = text.split('\ntgos-why *WHAT:\n', 1)[1].split("\n\n", 1)[0]
        assert "pkexec" not in body.replace("Not through pkexec", "") and "{{ WHAT }}" not in body
        body = body.replace("{{ quote(WHAT) }}", shlex.quote(what)).replace("/usr/bin/tgos", str(fake))
        cmd = ["bash", "-c", "\n".join(line.removeprefix("    ") for line in body.splitlines())]
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=tmp_path)
    assert (r.returncode, r.stdout.strip()) == (recipe, argv) and not (tmp_path / "pwned").exists(), r.stderr


# --- edge cases of the launchers' logs and of crashes that are none (E-814) ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("logs", [1, 2, 3, 5])
def test_the_last_end_in_old_logs_of_epics_launcher_is_no_news_at_a_login(pc, at_once, logs):
    log, seen = "EpicGamesLauncher_2026-12-1{}_05-00-00.log".format, []
    for n in range(logs):
        pc.epic_ran(start=T0 + n * 1000, lasted=9, name=log(n))
    with (pc.epic / "logs" / log(logs - 1)).open("a") as f:
        f.write(epic_lines(T0 + 9000, 5)[1] + "\n")                             # and a start without an end: the PC went off
    w = W.Watcher(pc.home, lambda s: seen.append(s.lasted))
    w.look()
    w.look()
    assert seen == [] and w.runs() is None
    pc.epic_ran(start=T0 + 20000, lasted=3, name=log(9))
    w.look()
    assert seen == [3.0]


@pytest.mark.parametrize("ahead", [0, 200 * 86400])
def test_logs_with_a_date_that_is_still_to_come_do_not_make_the_watcher_deaf(pc, at_once, ahead):
    """The PC's clock was wrong while the launcher ran three times. AHEAD: the times of the files themselves and those in them are still to come too."""
    seen = []
    for n in range(3):
        pc.epic_ran(start=time.time() + ahead + n if ahead else T0, lasted=9, name=f"EpicGamesLauncher_2027-07-0{n + 1}_05-00-00.log")
        os.utime(pc.epic / f"logs/EpicGamesLauncher_2027-07-0{n + 1}_05-00-00.log", (T0, time.time() + ahead if ahead else T0))
    w = W.Watcher(pc.home, lambda s: seen.append(s.lasted))
    w.look()
    lines = epic_lines(T0 + 100, 4)
    f = pc.epic / "logs/EpicGamesLauncher_2026-12-24_05-00-00.log"
    f.write_text("\n".join(lines[:2]) + "\n")
    w.look()
    with f.open("a") as g:
        g.write("\n".join(lines[2:]) + "\n")
    w.look()
    assert seen == [4.0] and W.sessions(pc.home)[-1].lasted == 4.0


@pytest.mark.parametrize("day,told", [(19, []), (25, [2.0])])
def test_an_old_log_in_place_of_all_known_ones_is_no_news(pc, at_once, day, told):
    """Somebody empties the folder and puts a log of another day there, between two looks."""
    log, seen = "EpicGamesLauncher_2026-12-{}_05-00-00.log".format, []
    for n in (20, 21, 22):
        pc.epic_ran(start=T0 + n, lasted=9, name=log(n))
    w = W.Watcher(pc.home, lambda s: seen.append(s.lasted))
    w.look()
    for n in (20, 21, 22):
        (pc.epic / "logs" / log(n)).unlink()
    pc.epic_ran(start=T0 + 5000, lasted=2, name=log(day))
    w.look()
    w.look()
    assert seen == told


@pytest.mark.parametrize("kib", [200, 300, 1500])
def test_a_watcher_that_was_started_again_knows_the_game_of_epics_launcher_that_runs(pc, at_once, kib):
    lines, seen = epic_lines(int(time.time()) - 3000, 2900), []
    (pc.epic / "logs").mkdir(parents=True)
    f = pc.epic / "logs/EpicGamesLauncher_2026-12-24_05-00-00.log"
    f.write_text("\n".join([*lines[:2], *[f"{lines[1][:27]}  INFO other: " + "x" * 984] * kib]) + "\n")
    w = W.Watcher(pc.home, lambda s: seen.append(s.lasted))
    w.look()
    assert seen == []
    with f.open("a") as g:
        g.write(lines[2] + "\n")
    w.look()
    w.look()
    assert seen == [2900.0]


@pytest.mark.parametrize("line,code", [("exit code 139", 139), ("exit code 0", 0), ("exit code 0x0000008b", None), ("(exit code 139)", None), ("exit code 139 (SIGSEGV)", None), ("status 139", None), ("", None)])
def test_an_exit_code_that_cannot_be_read_is_not_zero(pc, line, code):
    pc.game("5", "Zed")
    pc.ran("5", lasted=40, code=139)
    text = pc.log.read_text().replace("exit code 139", line)
    pc.log.write_text(text if line else text.replace(", \n", "\n"))
    s = W.sessions(pc.home)[-1]
    assert (s.exit_code, s.says_how, s.lasted) == (code, code is not None, 40)
    _, w, text = explained(pc)
    assert ("no error" in text) == (code == 0) and ("didn't write down how it ended" in text) == (code is None)


def test_only_the_first_process_has_the_games_code():
    log = L.SteamLog()
    for line in steam_lines("5", T0, 40)[:2]:
        log.feed(line)
    s = log.running["5"]
    stamp = steam_lines("5", T0 + 40, 0)[0][:22]
    for pid, code in ((s.root, 0), (5001, 4294967295), (5001, -1), (5001, 7)):
        log.feed(f"{stamp}AppID 5 no longer tracking PID {pid}, exit code {code}")
    assert (s.exit_code, s.first) == (0, s.root)


@pytest.mark.parametrize("form", ['as a tracked process, command "{}"', "as a tracked process {}", 'as a tracked process: "{}"'])
def test_a_start_line_with_another_end_is_still_a_start(pc, form):
    log = L.SteamLog()
    log.feed(steam_lines("5", T0, 40)[0][:22] + "AppID 5 adding PID 5000 " + form.format("/x/reaper SteamLaunch AppId=5 -- /x/proton waitforexitandrun g.exe"))
    assert log.running["5"].launched and log.running["5"].proton


def test_an_end_that_epics_launcher_cannot_see_is_not_called_without_error(pc, monkeypatch, capsys):
    pc.epic_ran(lasted=3000)
    _, _, _ = explained(pc)
    out = why(monkeypatch, capsys, "--home", str(pc.home))[1].out
    assert "no error" not in out and "It left no crash report, so it looks like a normal end." in out


@pytest.mark.parametrize("code,words,ok", [(301, "Easy Anti-Cheat successfully loaded in-game", True), (302, "Easy Anti-Cheat successfully loaded", True), (302, "Easy Anti-Cheat was not successfully loaded", False),
                                           (302, "Something new", False), (206, "Could not load", False), (302, "Easy Anti-Cheat couldn't be successfully loaded", False), (302, "Easy Anti-Cheat couldn\u2019t be successfully loaded", False),
                                           (302, "Easy Anti-Cheat cannot be loaded successfully", False), (302, "Easy Anti-Cheat loaded without success", False), (302, "Easy Anti-Cheat was never successfully loaded", False),
                                           (302, "Unable to load Easy Anti-Cheat successfully", False), (302, "Easy Anti-Cheat loaded successfully without a new download", True)])
def test_a_number_that_nobody_knows_beside_words_of_success_is_no_refusal(pc, code, words, ok):
    pc.game("5", "Zed")
    pc.ran("5", lasted=200)
    pc.eac("5", code=code, words=words)
    (said,) = explained(pc)[0].said
    assert said.ok == ok


def test_nothing_is_guessed_where_easy_anti_cheats_log_cannot_be_read(pc):
    """It wrote how it ended, in a new form: it can have let the game in."""
    pc.epic_ran(lasted=100, failing="SecureBoot")
    prefix = pc.epic / "compat/compatdata/Fortnite/pfx"
    f = pc.eac("Fortnite", prefix=prefix)
    os.utime(f, (T0 + 10, T0 + 10))
    text = f.read_text()
    f.write_text(text.replace("Launcher finished with: 301,", "Launcher finished, result 301:"))
    os.utime(f, (T0 + 10, T0 + 10))
    got, w, _ = explained(pc, checks=failing("SB-1"))
    assert got.eac_unclear and w.cause not in ("not_ready", "refused")
    f.write_text(re.sub(r".*Launcher finished.*\n", "", text))                    # it says nothing of its end: then what this PC misses is still the likely reason
    os.utime(f, (T0 + 10, T0 + 10))
    got, w, _ = explained(pc, checks=failing("SB-1"))
    assert not got.eac_unclear and w.cause == "not_ready"


def test_a_start_that_easy_anti_cheat_let_in_is_not_blamed_on_the_pc_if_its_result_reads_differently(pc):
    """The next line of its log, right after the result (evidence/physical/games-2026-12-11/goose-goose-duck-eac.txt), still says that it went well."""
    words = "Successfully initialized the Easy Anti-Cheat module"
    def new(f, end=f"[06:09:21:653] [Windows] [EAC Bootstrapper] [Info] {words}, waiting for game window to become visible.\n"):
        f.write_text(f.read_text().replace("Launcher finished with", "Launcher exited with").replace("[06:10:47:132]", end + "[06:10:47:132]"))
        os.utime(f, (T0 + 10, T0 + 10))
    pc.epic_ran(lasted=100)
    f = pc.eac("Fortnite", prefix=pc.epic / "compat/compatdata/Fortnite/pfx")
    new(f, "")
    assert explained(pc, checks=failing("SB-3"))[1].cause == "not_ready"                      # nothing there says how it ended
    new(f)
    got, w, _ = explained(pc, checks=failing("SB-3"))
    assert w.cause == "normal" and [(x.ok, W._wrote(x)) for x in got.said] == [(True, f'Easy Anti-Cheat wrote: "{words}".')]
    app = str(next(e for e in ENTRIES if e.get("profile") == "proton-runtime" and e.get("anti_cheat") == ["easy-anti-cheat"] and G.advice(e).kind == "open")["steam_appid"])
    pc.game(app, "Game E")                                                                    # Steam's tool for it isn't installed
    pc.ran(app, start=T0 + 200, lasted=100)
    f = pc.eac(app, opened=T0 + 202)
    new(f, "")
    os.utime(f, (T0 + 210, T0 + 210))
    assert explained(pc)[1].cause == "runtime"
    f = pc.eac(app, opened=T0 + 202)
    new(f)
    os.utime(f, (T0 + 210, T0 + 210))
    assert explained(pc)[1].cause == "normal"


def test_the_warning_that_a_player_went_past_does_not_undo_what_the_launcher_found(pc):
    """The words stand in the launcher's program (evidence/M7/eac/epic-launcher-eac-strings.txt)."""
    log = L.EpicLog()
    first, start, end = epic_lines(T0, 14, failing="SecureBoot, SetupMode")
    for line in (first, f"{zulu(T0 - 1)}  INFO launcher: EAC readiness warning acknowledged; continuing anyway", start):
        log.feed(line)
    assert log.running["Fortnite"].ready.failing == ["SecureBoot", "SetupMode"]
    log.feed(f"{zulu(T0 + 20)}  INFO launcher: EAC readiness check did not finish: timed out")
    assert log.ready is None


def test_a_check_of_epics_launcher_that_cannot_be_read_replaces_the_one_before(pc):
    log = L.EpicLog()
    first, start, *_ = epic_lines(T0, 14)
    assert " EAC readiness checked: 0 failing ([])" in first
    log.feed(first)
    assert log.ready is not None
    log.feed(first.replace("0 failing ([])", '2 failing (["SecureBoot", "Tpm.2"])'))
    log.feed(start)
    assert log.running["Fortnite"].ready is None and not log.odd                               # the game itself can be read


@pytest.mark.parametrize("unit,mine", [("app-Epic@autostart.service", True), ("app-com.epicgames.launcher-4242.scope", True), ("app-org.kde.konsole-4242.scope", False), ("app-org.other@autostart.service", False),
                                       ("app-Epic\\x20Games\\x20Launcher@0a1b.service", True), ("app-epic\\x2dgames\\x2dlauncher@0a1b.service", True), ("app-EpicGamesLauncher.AppImage@0a1b.service", True),
                                       ("app-epicgameslauncher-123.scope", True), ("app-flatpak-io.github.achetagames.epic_asset_manager-4711.scope", False), ("app-EpicPen@0a1b.service", False)])
def test_epics_launcher_can_have_been_started_in_other_ways(unit, mine):
    s = L.Session("epic", "0123456789abcdef0123456789abcdef", T0, T0 + 90)
    assert L.belongs(s, L.Record(7, 11, unit, "Game-Linux")) == mine


def crash(at, comm="zed", sig=11, pid=5000, code=1, stack=""):
    return {"COREDUMP_PID": str(pid), "COREDUMP_SIGNAL": str(sig), "COREDUMP_USER_UNIT": "app-steam-app5-1.scope", "COREDUMP_COMM": comm, "COREDUMP_CODE": str(code), "COREDUMP_TIMESTAMP": str(int(at * 1e6)),
            "__REALTIME_TIMESTAMP": str(int((at + 1) * 1e6)), "MESSAGE": "Stack trace of thread 1:\n" + stack}


def recorded(*rows, kernel=()):
    lines = journal(kernel=kernel)
    return lambda argv, **_k: lines(argv) if "_TRANSPORT=kernel" in argv else types.SimpleNamespace(returncode=0, stdout="".join(json.dumps(r) + "\n" for r in rows), stderr="")


@pytest.mark.parametrize("lasted,code,row,cause,notify,says", [
    (90, 0, crash(T0 + 90, stack="#1  0x00007f __run_exit_handlers (libc.so.6 + 0x1)\n"), "crash", False, "crashed while it was closing"),
    (90, 0, crash(T0 + 90), "crash", True, "If you were just closing it, nothing's wrong"),
    (90, 134, crash(T0 + 90, sig=6, code=0), "stopped", False, ""),                                           # KDE's "Terminate"
    (90, 0, crash(T0 + 90, sig=6, code=0), "stopped", False, ""),
    (90, 134, crash(T0 + 90, sig=6, code=-6), "crash", True, "crashed after 90 seconds"),
    (45, 143, crash(T0 + 44.5), "stopped", False, ""),                                                        # Steam's Stop button, and it crashed on the way out
    (45, 143, crash(T0 + 25), "crash", True, "crashed after 45 seconds"),
    (640, 143, crash(T0 + 400), "unknown", False, "a part of it had crashed"),                                # what was left of it was stopped
    (640, 143, crash(T0 + 20), "stopped", False, ""),
    (100, 0, crash(T0 + 99.5, comm="gamescope-wl", pid=9), "crash", True, 'closed after 100 seconds: "gamescope-wl" crashed'),
    (2400, 0, crash(T0 + 2399.5, comm="gamescope-wl", pid=9), "crash", True, "If you were just closing it, nothing's wrong"),
    (2400, 0, crash(T0 + 2399.5, comm="gamescope-wl", pid=9, stack="#1  0x00007f __run_exit_handlers (libc.so.6 + 0x1)\n"), "crash", False, "crashed while it was closing"),
    (2400, 0, crash(T0 + 2399, comm="Xwayland", pid=9), "crash", True, 'closed after 40 minutes: "Xwayland" crashed'),       # gamescope's own, in the game's unit: the desktop had no fault
    (90, 0, crash(T0 + 89, comm="gameoverlayui", pid=9), "normal", False, ""),
])
def test_what_a_crash_record_at_the_end_of_a_game_means(pc, lasted, code, row, cause, notify, says):
    pc.game("5", "Zed")
    pc.ran("5", lasted=lasted, code=code)
    _, w, text = explained(pc, recorded(row))
    assert (w.cause, w.notify) == (cause, notify) and says in text
    assert "gamescope" not in says or "launch options" in text and "check the game's files" not in text


@pytest.mark.parametrize("lasted,code", [(90, 0), (90, 1), (2400, 0), (2400, 1)])
def test_a_crash_of_wines_server_takes_the_game_with_it(pc, lasted, code):
    """Then the other processes of the game just end, and Steam notes a code that says nothing."""
    pc.game("5", "Zed")
    pc.ran("5", lasted=lasted, code=code)
    _, w, text = explained(pc, recorded(crash(T0 + lasted - 0.5, comm="wineserver", pid=9)))
    assert (w.cause, w.save, w.notify) == ("crash", True, True) and w.title.endswith(': "wineserver" crashed') and '"wineserver", a part of Proton, crashed and took the game with it.' in w.summary
    assert "try another Proton version" in w.summary and "launch options" not in text and len(w.summary) + len(" Click to see more.") <= W.LONGEST_BODY
    assert explained(pc, recorded(crash(T0 + lasted / 4, comm="wineserver", pid=9)))[1].cause != "crash"


@pytest.mark.parametrize("game,around,title", [(T0 + 89.5, T0 + 88, '"Zed" closed after 90 seconds: "gamescope-wl" crashed'), (T0 + 88, T0 + 89.5, '"Zed" crashed after 90 seconds'), (T0 + 89.5, T0 + 60, '"Zed" crashed after 90 seconds')])
def test_of_a_game_and_gamescope_the_one_that_crashed_first_is_named(pc, game, around, title):
    """A game that loses its window often gives up a moment later, and the other way around."""
    pc.game("5", "Zed")
    pc.ran("5", lasted=90, code=1)
    rows = sorted([crash(game, sig=6, code=-6), crash(around, comm="gamescope-wl", pid=9)], key=lambda x: x["__REALTIME_TIMESTAMP"], reverse=True)
    for each in (rows, rows[::-1])[:2 if abs(game - around) < 10 else 1]:         # saving a large game's memory takes longer: its record can come after the other one
        assert explained(pc, recorded(*each))[1].title == title


@pytest.mark.parametrize("gone,end,at,cause", [(45, 48, 45.3, "stopped"), (45, 57, 45.3, "stopped"), (2400, 2404, 2400.3, "stopped"), (45, 51, 25, "crash"), (45, 51, 42, "crash")])
def test_a_game_that_crashed_when_it_was_stopped_and_whose_memory_took_a_while_to_save(pc, gone, end, at, cause):
    """Steam's Stop button: the program that Steam launched is gone at once, the one that crashed on the way out only when its memory is saved."""
    pc.game("5", "Zed")
    lines = steam_lines("5", T0, end, 143)
    pc.log.write_text("\n".join([*lines[:2], lines[3].replace(stamp(T0 + end), stamp(T0 + gone)), lines[2], lines[4]]) + "\n")
    assert explained(pc, recorded(crash(T0 + at)))[1].cause == cause


@pytest.mark.parametrize("names,what", [(("Xwayland", "kwin_wayland"), "the desktop crashed"), (("kwin_wayland", "Xwayland"), "the desktop crashed"), (("Xwayland",), "a part of the desktop crashed")])
def test_what_draws_all_windows_counts_before_the_part_for_steam(pc, names, what):
    pc.game("5", "Zed")
    pc.ran("5", lasted=100)
    rows = [{**crash(T0 + 100 - n / 2, comm=comm, pid=9), "COREDUMP_USER_UNIT": "plasma-kwin_wayland.service"} for n, comm in enumerate(names)]
    assert explained(pc, recorded(*rows))[1].title.endswith(f"seconds: {what}")


@pytest.mark.parametrize("comm,named", [("reaper", True), ("zed.exe", True), ("gamescope-wl", True), ("GameThread", False)])
def test_the_details_name_the_program_that_crashed(pc, comm, named):
    """It can be another one in the game's unit, a script of the player's for example."""
    pc.game("5", "Zed")
    pc.ran("5", lasted=90)
    text = explained(pc, recorded(crash(T0 + 90, comm=comm, pid=9)))[2]
    assert (f'The system recorded the crash of "{comm}" (signal 11' in text) == named and "The system recorded the crash" in text and "GameThread" not in text


@pytest.mark.parametrize("at", [400, None])
def test_who_stopped_a_game_long_after_a_crash_in_it_hears_of_that(pc, at):
    pc.game("5", "Zed")
    pc.ran("5", lasted=1100, code=143)
    f, w, _ = explained(pc, recorded(*([crash(T0 + at)] if at else [])))
    line = W.in_a_line(f, w)
    assert w.cause == "stopped" and not w.save and line.startswith("It was stopped from outside, for example with Steam's Stop button.")
    assert ("One of its processes had crashed on " + P.local_time(P.utc(T0 + 400)) in line) == bool(at)


def test_why_an_empty_list_of_crashes_can_say_nothing(tmp_path, monkeypatch):
    pattern, asked = tmp_path / "core_pattern", []

    def run(argv, **_k):
        asked.append(argv)
        assert "--output=json" in argv                                            # with "cat" and one field, a record that lacks the field prints nothing: seen in the lab
        return types.SimpleNamespace(returncode=0, stdout=lines[0], stderr="")
    monkeypatch.setattr(L, "CORE_PATTERN", pattern)
    monkeypatch.setattr(L, "IN_MEMORY", tmp_path / "journal")
    monkeypatch.setattr(L, "MACHINE_ID", tmp_path / "machine-id")
    monkeypatch.setattr(L, "blind_spot", BLIND)
    s, lines = L.Session("steam", "5", T0, T0 + 20), ["a line\n"]
    for text, want in (("|/usr/lib/systemd/systemd-coredump %P\n", ""), ("@@/run/systemd/coredumpd/kernel\n", ""), ("|/bin/false\n", L.NOT_RECORDED), ("core\n", L.NOT_RECORDED),
                       ("/var/lib/systemd/coredump/core-%e-%p\n", L.NOT_RECORDED)):
        pattern.write_text(text)
        assert L.blind_spot(s.end, run) == want
    pattern.write_text("|/usr/lib/systemd/systemd-coredump\n")
    (tmp_path / "machine-id").write_text("0123abcd\n")
    (tmp_path / "journal/0123abcd").mkdir(parents=True)                           # the journal of this start stays in memory: only an administrator can open that folder
    assert L.blind_spot(s.end, run) == ""
    monkeypatch.setattr(os, "access", lambda path, mode: path != tmp_path / "journal/0123abcd")
    assert L.blind_spot(s.end, run) == L.NOT_READ
    (tmp_path / "journal/0123abcd").rmdir()
    lines[0] = ""                                                                 # the journal begins later, is damaged, or this account may not read it
    assert L.crash_of(s, run) == L.Crash(None, blind=L.TOO_OLD) and f"--until=@{T0 + 20}" in asked[-1]


@pytest.mark.parametrize("blind", ["NOT_READ", "TOO_MANY", "NOT_RECORDED", "TOO_OLD"])
def test_no_crash_report_is_only_said_where_tgos_could_look(pc, monkeypatch, capsys, blind):
    pc.game("5", "Zed")
    for lasted in (30, 3000):
        pc.ran("5", lasted=lasted)
        monkeypatch.setattr(L, "crash_of", lambda *a: L.Crash(None, blind=getattr(L, blind)))
        out = why(monkeypatch, capsys, "--home", str(pc.home))[1].out
        assert getattr(L, blind) in out and "no crash report" not in out and "normal end" not in out and "account" not in out


def test_a_journal_that_gives_no_answer_is_asked_once_more(pc):
    pc.game("5", "Zed")
    pc.ran("5", lasted=90)
    slept, answers = [], [None, recorded(crash(T0 + 90))]

    def run(argv, **k):
        if "_TRANSPORT=kernel" not in argv and not slept:
            raise subprocess.TimeoutExpired(argv, 20)
        return answers[1](argv, **k)
    told = []
    assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, told.append, run, slept.append) == 0
    assert slept == [W.JOURNAL_AGAIN] and [p.title for p in told] == ['"Zed" crashed after 90 seconds']


@pytest.mark.parametrize("late,waits", [(1, 1), (2, 1), (3, 1), (0, 0)])
def test_the_kernels_lines_are_asked_for_once_more_too(pc, monkeypatch, late, waits):
    """They hold the reason: the memory was full. The first LATE answers take too long."""
    monkeypatch.setattr(W.graphics, "can_read", lambda: True)
    pc.game("5", "Zed")
    pc.ran("5", lasted=40, code=137)
    line = "Killed process 5000 (zed) total-vm:9000000kB, anon-rss:8000000kB, file-rss:0kB, shmem-rss:0kB, UID:%d pgtables:9kB oom_score_adj:0" % os.getuid()
    answer, left, slept, told = journal(kernel=((T0 + 39, "Out of memory: " + line),)), [late], [], []

    def run(argv, **k):
        if "_TRANSPORT=kernel" in argv and left[0]:
            left[0] -= 1
            raise subprocess.TimeoutExpired(argv, 20)
        return answer(argv, **k)
    assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, told.append, run, slept.append) == 0
    assert [p.title for p in told] == ['"Zed" closed after 40 seconds: the PC ran out of memory'] and len(slept) <= waits


def test_an_end_of_long_ago_is_no_news(pc, monkeypatch, capsys):
    """A log that came back with the folder of an old PC."""
    monkeypatch.setattr(W, "_long_ago", LONG_AGO)
    pc.game("1938090", "Call of Duty")
    now = int(time.time())
    told = []
    for start, n in ((now - 3 * 86400, 0), (now - 3600, 1)):
        pc.ran("1938090", start=start)
        assert W.check(f"steam-1938090-{start}", pc.home, ENTRIES, told.append, journal()) == 0
        assert len(told) == n


@pytest.mark.parametrize("ago,told", [(20 * 3600, 0), (3 * 3600, 0), (600, 1)])
def test_an_end_from_before_this_pc_was_started_is_only_saved(pc, monkeypatch, tmp_path, ago, told):
    """Steam's folder came from another PC, on which the game was played a few hours ago."""
    (tmp_path / "uptime").write_text("1800.00 1")
    monkeypatch.setattr(W, "_started_before", lambda s: STARTED_BEFORE(s, tmp_path / "uptime"))
    pc.game("1938090", "Call of Duty")
    start, got = int(time.time()) - ago, []
    pc.ran("1938090", start=start, lasted=9)
    assert W.check(f"steam-1938090-{start}", pc.home, ENTRIES, got.append, journal()) == 0
    assert len(got) == told and len(P.read_folder(P.user_dir(pc.home), os.geteuid())[0]) == 1


def test_steams_log_in_another_time_zone(pc, monkeypatch):
    """Steam ran with another zone than the desktop, so its log is some hours off. The unit that it made for the game is not."""
    now = int(time.time())
    pc.game("5", "Zed")
    pc.ran("5", start=now - 100 - 5 * 3600, lasted=90)
    monkeypatch.setattr(L, "seen_by_systemd", lambda *a, **k: [L.Session("steam", "5", now - 100.4, now - 9.6, by_system=True)])
    told = []
    assert W.check(f"steam-5-{now - 100 - 5 * 3600}", pc.home, ENTRIES, told.append, recorded(crash(now - 10.5))) == 0
    assert [p.title for p in told] == ['"Zed" crashed after 90 seconds'] and abs(P.seconds(told[0].time) - now) < 60


def test_the_time_zone_changed_between_the_watcher_and_the_check(pc):
    pc.game("5", "Zed")
    pc.ran("5", lasted=9)
    told = []
    for off, n in ((0, 1), (3600, 2), (-19800, 3), (7, 3)):
        assert W.check(f"steam-5-{T0 + off}", pc.home, ENTRIES, told.append, journal((5000, 11, "", T0 + 9))) == (0 if off % 900 == 0 else 1)
        assert len(told) == n
        P_lately = P.user_dir(pc.home).parent / "game-told"
        P_lately.unlink(missing_ok=True)


def test_epics_launcher_wrote_a_lot_while_the_game_ran(pc, monkeypatch):
    monkeypatch.setattr(L, "MAX_TAIL", 5000)
    monkeypatch.setattr(W.read_logs, "__defaults__", (5000,))
    monkeypatch.setattr(W, "LONG_LOG", 100_000)
    first, start, end = epic_lines(T0, 9)[:3]
    (pc.epic / "logs").mkdir(parents=True)
    (pc.epic / "logs/EpicGamesLauncher_2026-12-16_05-00-00.log").write_text("\n".join([first, start, *["2026-12-16T05:03:46Z  INFO other: " + "x" * 90] * 100, end]) + "\n")
    told = []
    assert W.check(f"epic-Fortnite-{T0}", pc.home, ENTRIES, told.append, journal(), ) == 0 and len(told) == 1


@pytest.mark.parametrize("late,pid,cause", [(3, 5000, "memory"), (20, 5000, "memory"), (3, 4242, "error"), (40, 5000, "error")])
def test_the_kernels_line_about_the_memory_comes_late(pc, kernel_log, late, pid, cause):
    pc.game("5", "Zed")
    pc.ran("5", lasted=40, code=1)
    line = f"Out of memory: Killed process {pid} (zed) total-vm:9kB, anon-rss:9kB, file-rss:0kB, shmem-rss:0kB, UID:{os.getuid()} pgtables:1kB oom_score_adj:0"
    assert explained(pc, journal(kernel=[(T0 + 40 + late, line)]))[1].cause == cause


def test_the_kernels_name_for_a_game_of_unreal(pc, kernel_log):
    pc.epic_ran(lasted=600)
    line = f"Out of memory: Killed process 7 (GameThread) total-vm:9kB, anon-rss:9kB, file-rss:0kB, shmem-rss:0kB, UID:{os.getuid()} pgtables:1kB oom_score_adj:0"
    for before, own in ((6, True), (60, False)):
        f, w, text = explained(pc, journal(kernel=[(T0 + 600 - before, line)]))
        assert w.cause == "memory" and f.memory.game == own and "GameThread" not in text


def test_the_kernels_name_for_a_game_in_steams_flatpak(pc, kernel_log):
    """The numbers in that Steam's log are the sandbox's own, so the game is known by its name, or by what the kernel calls a game's first thread."""
    log = pc.home / ".var/app/com.valvesoftware.Steam/.local/share/Steam/logs/gameprocess_log.txt"
    log.parent.mkdir(parents=True)
    (log.parents[1] / "steamapps").mkdir()
    log.write_text("\n".join(steam_lines("5", T0, 600, code=137)) + "\n")
    line = f"Out of memory: Killed process 7 (GameThread) total-vm:9kB, anon-rss:9kB, file-rss:0kB, shmem-rss:0kB, UID:{os.getuid()} pgtables:1kB oom_score_adj:0"
    for before, own in ((6, True), (40, False)):
        f, w, _ = explained(pc, journal(kernel=[(T0 + 600 - before, line)]))
        assert f.session.flatpak and f.memory.game == own and w.notify == own


def test_the_end_of_a_unit_ends_a_start_that_steams_log_leaves_open(pc, monkeypatch, at_once):
    pc.ran("5", start=int(time.time()), lasted=40)
    pc.log.write_text("\n".join(pc.log.read_text().splitlines()[:2]) + "\n")
    w = W.Watcher(pc.home, lambda s: None)
    w.look()
    assert w.runs().app == "5"
    w.forget("7")
    assert w.runs().app == "5"
    w.forget("5")
    assert w.runs() is None


def test_a_notice_that_had_to_wait_says_when_it_was(monkeypatch):
    from tgos.dashboard import notice
    seen = []
    monkeypatch.setattr(notice, "show", lambda n, **_k: seen.append(n) or True)
    long = "This sentence is one of many. " * 20
    W._tell_card(P.Problem("game_quit", "x", P.utc(T0), "Title", long, text_file="x.txt"), urgent=False)
    (n,) = seen
    at, late = time.strftime("%H:%M", time.localtime(T0)), n.late()
    assert late.startswith(f"That was on {notice.on_the_clock(T0, day_only=True)} at {at}. This sentence") and max(len(late), len(n.body)) <= W.LONGEST_BODY and late.endswith(" Click to see more.") and "That was" not in n.body


@pytest.mark.parametrize("awake,asleep,says", [(60, 0, ""), (1200, 0, "That was at 19:03. "), (480, 14 * 3600, "That was yesterday at 19:03. "), (480, 60 * 3600, "That was on December 22 at 19:03. ")])
def test_a_notice_that_waited_while_the_pc_slept_says_the_day_too(monkeypatch, awake, asleep, says):
    """A game closes behind Steam's Big Picture, the PC sleeps, and Big Picture is left on another day. The clock of Python that nobody can set stands still while a PC sleeps."""
    from test_login_notice import fakes

    from tgos.dashboard import notice
    ended = time.mktime((2026, 12, 22, 19, 3, 0, 0, 0, -1))
    clock, gi, real = [ended], fakes(), notice.show
    monkeypatch.setattr(W.time, "time", lambda: clock[0])
    monkeypatch.setattr(W.time, "monotonic", lambda: min(clock[0], ended + awake))
    monkeypatch.setattr(W.time, "clock_gettime", lambda which: clock[0] if which == time.CLOCK_BOOTTIME else 0.0)
    gi[1].bus.full = [True] * (awake // notice.LOOK)

    def sleep(seconds):
        clock[0] += seconds + (asleep if len(gi[1].bus.full) == 5 else 0)
    monkeypatch.setattr(notice, "show", lambda n, **k: real(n, gi, sleep=sleep, **k))
    W._tell_card(P.Problem("game_quit", "x", P.utc(ended), "t", "Start it again.", text_file="x.txt"), urgent=False)
    assert [c[4].value[4] for c in gi[1].bus.calls] == [f"{says}Start it again. Click to see more."]


def test_a_notice_whose_first_try_failed_after_a_long_wait_says_when_it_was(monkeypatch):
    from test_login_notice import fakes

    from tgos.dashboard import notice
    began, real, bodies = time.time(), notice.show, []
    clock = [began]
    monkeypatch.setattr(W.time, "time", lambda: clock[0])
    monkeypatch.setattr(W.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(notice, "boot_clock", lambda: clock[0])

    def show(n, **k):
        gi = fakes(fail=OSError("the desktop starts anew") if not bodies else None)
        clock[0] += 0 if bodies else 5 * 3600
        ok = real(n, gi, clock=lambda: clock[0], **k)
        bodies.append([c[4].value[4] for c in gi[1].bus.calls])
        return ok
    monkeypatch.setattr(notice, "show", show)
    W._tell_card(P.Problem("game_quit", "x", P.utc(began), "t", "Start it again."), urgent=False)
    assert bodies[0] == [] and bodies[1][0].startswith("That was ")


def test_the_step_that_checks_a_games_files_warns_whoever_uses_mods():
    f = lambda *a, **k: W.Facts(L.Session(*a, T0, **k), "", [], [])      # noqa: E731
    for one in (f("steam", "5"), f("steam", "5", proton=True)):
        assert W.MODS in W.again(one)[0] and W.MODS in W.again(one, "If there's no message, ")[0]
    assert W.MODS not in " ".join(W.again(f("epic", "x"), "If there's no message, "))


@pytest.mark.parametrize("how", [dict(crash=11), dict(crash=11, leaving=True), dict(code=1), dict(code=127, lasted=1), {}], ids=["a crash", "while closing", "an error", "no start", "no reason"])
def test_whoever_is_told_to_install_a_game_again_reads_about_mods(how):
    _, p = notice_of(OPEN, "Game X", launcher="epic", **how)
    text = " ".join(P.as_text(p).split())
    assert "install the game again" in text and "If you use mods, switch them off first" in text and "this check" not in text


@pytest.mark.parametrize("launched,lasted,comm,stack,says,told", [
    (True, 90, "gamescope-wl", "", W.whyprogram.CLOSING, 1), (False, 90, "zed", "", W.CLOSING_IT, 1), (False, 7200, "zed", "", W.CLOSING_IT, 1),
    (False, 90, "zed", "#1  0x00007f __run_exit_handlers (libc.so.6 + 0x1)\n", "already finished", 0), (False, 7200, "gamescope-wl", "#1  0x00007f __run_exit_handlers (libc.so.6 + 0x1)\n", "already finished", 0)])
def test_whoever_was_just_closing_the_game_reads_that_nothing_is_wrong(pc, launched, lasted, comm, stack, says, told):
    """A program around the game that crashes while both close, and a game that Steam found running: nobody knows since when."""
    pc.game("5", "Zed")
    pc.ran("5", lasted=lasted)
    s = W.sessions(pc.home)[-1]
    s.launched = launched
    f, w, p = W.look_into(s, pc.home, ENTRIES, recorded(crash(T0 + lasted, comm=comm, stack=stack)))
    assert (w.cause, w.notify) == ("crash", bool(told)) and says in p.summary and f.timed is launched


# --- launch options, programs added by hand, a full graphics card, new names of Steam's units (E-815) ------------------------------------------------------

REAPER = "/home/a/.local/share/Steam/ubuntu12_32/reaper"
START = f"{REAPER} SteamLaunch AppId=5 -- /home/a/.local/share/Steam/steamapps/common/Zed/zed"


@pytest.mark.parametrize("before,is_one", [
    ("", False), ('"', False), ("/bin/sh -c ", False), ("DXVK_HUD=1 PROTON_LOG=1 ", False), ("env DXVK_HUD=1 ", False), ("/home/a/.local/share/Steam/ubuntu12_32/steam-launch-wrapper -- ", False),
    ("gamemoderrun ", True), ("/bin/sh -c gamemoderrun ", True), ("MANGOHUD=1 gamescope -W 2560 -- ", True), ("~/bin/my-tool ", True), ("/bin/sh -c mangohud /home/a/.local/share/Steam/ubuntu12_32/steam-launch-wrapper -- ", True),
    ('DXVK_CONFIG="dxgi.maxFrameRate = 60" ', False), ("WINEDLLOVERRIDES='a=n;b = n' PROTON_LOG=1 ", False), ("env -u LD_PRELOAD ", False), ("env -u LD_PRELOAD A=1 mangohud ", True), ('A="b c" mangohud ', True)])
def test_whether_a_player_put_a_program_around_the_game(before, is_one):
    assert L.wrapped(before + START) is is_one


def test_a_command_without_steams_own_program_says_nothing_about_launch_options():
    assert not L.wrapped("") and not L.wrapped("/usr/bin/tool --reaper-x") and not L.wrapped('"/lab/game.exe"')


@pytest.mark.parametrize("before,code,lasted,title,first", [
    ("gamemoderrun ", 127, 0, '"Zed" couldn\'t start', "A program in its launch options isn't there, or a file that the game needs is missing. Take them out"),
    ("gamescope --no-such -- ", 1, 1, '"Zed" closed after 1 second with an error (code 1)', "Its launch options can be why. Take them out"),
    ("gamescope -- ", 1, 60, '"Zed" closed after 60 seconds with an error (code 1)', "Start it again."),
    ("", 127, 0, '"Zed" couldn\'t start', "A file that it needs is most likely missing"),
    ("", 1, 1, '"Zed" closed after 1 second with an error (code 1)', "Start it again.")])
def test_a_wrong_launch_option_is_named(pc, before, code, lasted, title, first):
    pc.game("5", "Zed")
    lines = steam_lines("5", T0, lasted, code)
    pc.log.write_text("\n".join([lines[0].partition(" as a tracked process")[0] + f' as a tracked process "{before}{START}"', *lines[1:]]) + "\n")
    f, w, text = explained(pc)
    assert w.title == title.replace("after 1 second", W.length(f).strip() if lasted == 1 else "after 1 second") and w.summary.startswith(first)
    assert "gamemoderrun" not in text and "--no-such" not in text and ("General" in w.summary) == bool(before and lasted < 60)
    assert code != 127 or "check the game's files" in text


@pytest.mark.parametrize("code,comm", [(127, ""), (1, ""), (1, "gamescope-wl")])
def test_where_a_program_that_was_added_by_hand_has_its_launch_options(pc, code, comm):
    lines = steam_lines("3999999999", T0, 1, code)
    pc.log.write_text("\n".join([lines[0].partition(" as a tracked process")[0] + f' as a tracked process "gamescope -- {START}"', *lines[1:]]) + "\n")
    _f, w, text = explained(pc, recorded(crash(T0 + 1, comm=comm)) if comm else None)
    assert "Properties > Shortcut" in w.summary and "Properties > General" not in text


def shortcuts_of(pc, *games):
    from test_launchers import shortcuts
    return shortcuts(pc.root, *games)


def test_a_program_that_was_added_by_hand_has_its_name(pc, monkeypatch, capsys):
    shortcuts_of(pc, ("Other", "/x"), ("Metroid Prime (Dolphin)", "/usr/bin/dolphin-emu"))
    number = str(0x9ABCDEF1)
    for app in (number, str((0x9ABCDEF1 << 32) | 0x02000000)):
        pc.ran(app, lasted=20, code=1)
        f, w, text = explained(pc)
        assert w.title == '"Metroid Prime (Dolphin)" closed after 20 seconds with an error (code 1)'
        assert "install the game again" in w.summary and "without Steam" not in text and "Installed Files" not in text
        lines = steam_lines(app, T0, 20, 1)                                           # one made for Linux
        pc.log.write_text("\n".join([lines[0].partition(" as a tracked process")[0] + ' as a tracked process "/usr/bin/dolphin-emu"', *lines[1:]]) + "\n")
        text = " ".join(explained(pc)[1].summary.split())
        assert "open it without Steam and watch for a message" in text and "install the game again" not in text
    assert why(monkeypatch, capsys, "--home", str(pc.home), "metroid")[0] == 0
    pc.ran("3999999999", lasted=20, code=1)
    assert explained(pc)[1].title == "A game that you added to Steam closed after 20 seconds with an error (code 1)"


def test_the_end_of_a_program_that_was_added_by_hand_is_in_steams_log(pc, at_once):
    """Its number has three forms: 64 bits in the lines about its processes, a sign in the one about its end, and neither in the name of its unit."""
    now, seen, number = time.time(), [], "3581471518"
    lines = [x.replace("Remove 15382303041399029760", "Remove -713495778") for x in steam_lines("15382303041399029760", now - 60, 50, 139)]
    pc.log.write_text("")
    w = W.Watcher(pc.home, seen.append)
    w.look()
    pc.log.write_text("\n".join(lines[:2]) + "\n")
    w.look()
    assert w.runs().app == number and w.steams() == [number]
    with pc.log.open("a") as f:
        f.write("\n".join(lines[2:]) + "\n")
    w.look()
    assert [(s.app, s.exit_code, s.lasted) for s in seen] == [(number, 139, 50)] and w.runs() is None and list(w.wrote) == [number]
    assert [(app, round(end - start)) for app, start, end in L.starts_in_steams_log(pc.home)] == [(number, 50)]


def test_a_damaged_list_of_shortcuts_only_leaves_the_name_out(pc):
    shortcuts_of(pc, ("Tool", "/x")).write_bytes(b"\0shortcuts\0\x01")
    assert L.shortcut(pc.home, str(0x9ABCDEF0)) == ""


@pytest.mark.parametrize("command,code,lasted,saved", [("flatpak run net.lutris.Lutris lutris:rungameid/3", 0, 2, False), ("/usr/bin/heroic", 0, 2, False), ("/usr/bin/heroic", 1, 2, True), ("/usr/bin/dolphin-emu", 0, 2, True), ("/usr/bin/heroic", 0, 500, False),
    ("/x/proton waitforexitandrun /home/a/Games/Heroic/Zed/zed.exe", 0, 9, True), ("/home/a/.config/itch/apps/celeste/Celeste", 0, 3, True), ("/home/a/.var/app/com.usebottles.bottles/data/bottles/b/zed.exe", 0, 9, True),
    ("'/opt/Heroic/heroic' --no-gui heroic://launch/1", 0, 2, False), ("/home/a/Heroic-2.18.AppImage", 0, 2, False)])
def test_a_shortcut_that_only_wakes_another_launcher_is_no_problem(pc, command, code, lasted, saved):
    lines = steam_lines("3999999999", T0, lasted, code)
    pc.log.write_text("\n".join([lines[0].partition(" as a tracked process")[0] + f' as a tracked process "{command}"', *lines[1:]]) + "\n")
    assert explained(pc)[1].save is saved


@pytest.mark.parametrize("line", ["amdgpu 0000:03:00.0: [drm] *ERROR* Not enough memory for command submission!", "[drm:amdgpu_cs_ioctl [amdgpu]] *ERROR* Not enough memory for command submission!",
                                  "[drm] *ERROR* Not enough memory for command submission!", "amdgpu 0000:03:00.0: [drm] *ERROR* Failed to pin framebuffer: -ENOMEM"])
@pytest.mark.parametrize("before,code,signal,cause", [(1, 1, 0, "vram"), (1, 0, 11, "vram"), (0.2, 139, 0, "vram"), (60, 1, 0, "error"), (1, 0, 0, "normal"), (1, 143, 0, "stopped")])
def test_a_full_graphics_card(pc, kernel_log, line, before, code, signal, cause):
    pc.game("5", "Zed")
    pc.ran("5", lasted=600, code=code)
    _f, w, text = explained(pc, journal(*([(5000, signal, "", T0 + 600)] if signal else []), kernel=[(T0 + 600 - before, line)]))
    assert w.cause == cause
    if cause == "vram":
        assert w.title.endswith(": the graphics card's memory was full") and W.LIKELY in w.summary and "stopped responding" not in text and len(w.title) <= W.LONGEST_TITLE


@pytest.mark.parametrize("signal,lasted,stack,cause,told", [(6, 2400, "", "vram", 1), (11, 240, "", "vram", 1), (11, 100, "", "vram", 1), (0, 100, "", "vram", 1), (0, 2400, "", "vram", 0),
                                                            (11, 100, "#1  0x00007f __run_exit_handlers (libc.so.6 + 0x1)\n", "crash", 0)])
def test_a_crash_with_a_full_graphics_card_is_told_however_long_the_game_ran(pc, kernel_log, signal, lasted, stack, cause, told):
    pc.game("5", "Zed")
    pc.ran("5", start=time.time() - lasted - 5, lasted=lasted, code=1)
    end, shown = W.sessions(pc.home)[-1].end, []
    line = (end - 0.5, "amdgpu 0000:03:00.0: [drm] *ERROR* Not enough memory for command submission!")
    run = recorded(*([crash(end - 0.3, sig=signal, code=-signal, stack=stack)] if signal else []), kernel=[line])
    for _ in range(2):                                                                # once a day, as any crash
        assert W.check(W.instance(W.sessions(pc.home)[-1]), pc.home, ENTRIES, shown.append, run, lambda _: None) == 0
    assert W.look_into(W.sessions(pc.home)[-1], pc.home, ENTRIES, run)[1].cause == cause and len(shown) == told
    pc.ran("5", start=time.time() - lasted - 3, lasted=lasted, code=1)
    assert W.check(W.instance(W.sessions(pc.home)[-1]), pc.home, ENTRIES, shown.append, run, lambda _: None) == 0 and len(shown) == told


@pytest.mark.parametrize("ended,line,gone,cause", [(25, -0.2, "crash", "vram"), (115, -0.2, "crash", "vram"), (25, 12, "crash", "crash"), (25, -12, "crash", "crash"), (25, -0.2, "code", "vram"), (25, 12, "code", "error")])
def test_the_graphics_card_was_full_when_the_game_itself_was_gone(pc, kernel_log, ended, line, gone, cause):
    """A window about the crash can stay open, and the start ends only with that."""
    pc.game("5", "Zed")
    lines = steam_lines("5", T0, 600 + ended, 139 if gone == "crash" else 1)
    if gone == "code":
        lines = [*lines[:2], lines[3].replace(stamp(T0 + 600 + ended), stamp(T0 + 600)), lines[2], lines[4]]
    pc.log.write_text("\n".join(lines) + "\n")
    text = "amdgpu 0000:03:00.0: [drm] *ERROR* Not enough memory for command submission!"
    assert explained(pc, recorded(*([crash(T0 + 600)] if gone == "crash" else []), kernel=[(T0 + 600 + line, text)]))[1].cause == cause


class Units:
    """The journal as the watcher follows it, with these units of Steam's."""
    p = object()

    def __init__(self, *units):
        self.units = list(units)

    def rows(self):
        out, self.units = [L.UnitLine(u, u.split("-")[2].removeprefix("app"), time.time(), False) for u in self.units], []
        return out


@pytest.mark.parametrize("units,runs,says", [((), True, 1), (("app-steam-app5-77.scope",), True, 0), ((), False, 0)])
def test_steam_names_its_games_in_a_new_way(pc, monkeypatch, capsys, units, runs, says):
    """tgos-game-memory keeps a running game's memory by the name of its unit. With another name it does nothing, and nobody would notice."""
    now = [1000.0]
    monkeypatch.setattr(W.time, "monotonic", lambda: now[0])
    pc.log.write_text("\n")

    def sleep(_):
        if now[0] == 1000 and runs:
            pc.log.write_text("\n" + "\n".join(steam_lines("5", int(time.time()), 9)[:2]) + "\n")
        now[0] += 15
    assert W.watch(pc.home, lambda _: None, sleep, 5, log=types.SimpleNamespace(rows=list, close=lambda: None), crashes=Units(*units)) == 0
    out = capsys.readouterr().out
    assert out.count("no unit named app-steam-app") == says and W.names_mark(pc.home).exists() == bool(says)
    assert (W.NEW_NAMES in why(monkeypatch, capsys, "--home", str(pc.home))[1].out) == bool(says)
    if says:                                                     # an update of TGOS, or of Steam: the note goes
        W.names_are_known(pc.home, True)
        assert not W.names_mark(pc.home).exists() and W.NEW_NAMES not in why(monkeypatch, capsys, "--home", str(pc.home))[1].out


# --- the second round of edge cases (E-815) -------------------------------------------------------------------------------------------------------------------------

def test_a_library_on_a_network_drive_that_does_not_answer_holds_nothing_up(pc, monkeypatch):
    """Whoever looks at such a folder waits until the server is back."""
    share = pc.home / "share"
    listed = lambda **apps: "".join(f'"{n}"\n{{\n"path" "{lib}"\n"apps"\n{{\n' + "".join(f'"{a}" "1"\n' for a in has) + "}\n}\n" for n, (lib, has) in enumerate(((share, apps["there"]), (pc.root, apps["here"]))))  # noqa: E731
    (pc.root / "steamapps/libraryfolders.vdf").write_text('"libraryfolders"\n{\n' + listed(there=["9"], here=["5"]) + "}\n")
    pc.game("5", "Zed")
    (pc.root / "steamapps/compatdata/5/pfx").mkdir(parents=True)
    looked, real = [], L.steamapps_dir

    def look(folder):
        looked.append(folder)
        return None if folder == share else real(folder)
    monkeypatch.setattr(L, "steamapps_dir", look)
    assert L.installed(pc.home, "5") == L.Installed("Zed", pc.root / "steamapps/common/Zed", pc.root / "steamapps/compatdata/5/pfx", in_place=True) and share not in looked
    assert L.installed(pc.home, "9").gone and share in looked                         # Steam's list has it there


def left_over(pc, monkeypatch, tmp_path, kind="game_quit", age=600, still=lambda: True, **k):
    """A notice still waits behind a full screen when the session ends."""
    at = time.time() - age
    p = P.Problem(kind, P.make_id(("program/" if kind == "program" else "game/") + f"Zed{age}", int(at)), P.utc(at), f'"Zed" crashed {age}', "Start it again.")
    P.save(p, P.user_dir(pc.home))

    def end(*_a, still, **_k):
        assert still()
        raise SystemExit
    with monkeypatch.context() as m, pytest.raises(SystemExit):
        m.setattr(W, "_tell_card", end)
        W.tell_or_keep(pc.home, p, still=still, **k)
    return p


def next_login(pc, monkeypatch, seen=True, run=None, meanwhile=lambda: None):
    """What the login hands over, and which notices come: (title, whether it says when that was). MEANWHILE: what happens while the notice waits."""
    handed, shown = [], []

    def tell(p, on_sent, urgent=True, still=lambda: True, earlier=False, on_seen=lambda: None):
        meanwhile()
        if still():
            shown.append((p.title, earlier))
            if seen:
                on_sent()
                on_seen()
    nothing = lambda: types.SimpleNamespace(rows=lambda: [], close=lambda: None, p=None)  # noqa: E731
    with monkeypatch.context() as m:
        m.setattr(W, "_tell_card", tell)
        m.setattr(W, "start_check", handed.append)
        m.setenv("XDG_RUNTIME_DIR", str(pc.home / f"run{time.monotonic()}"))
        W.watch(pc.home, handed.append, lambda _: None, 1, nothing(), nothing())
        assert len(handed) == 1 and handed[0].startswith("graphics-login-")
        for name in handed:                                                           # the first one hands over the second
            assert W.check(name, pc.home, run=run or journal()) == 0
        assert len(handed) <= 2
    return shown


def test_a_notice_that_waited_when_the_session_ended_comes_at_the_next_login(pc, monkeypatch, tmp_path):
    left_over(pc, monkeypatch, tmp_path, age=900)
    left_over(pc, monkeypatch, tmp_path, age=600)
    assert next_login(pc, monkeypatch) == [('"Zed" crashed 600', True)]               # the newest one: the page Problems has both
    assert next_login(pc, monkeypatch) == [] and len(P.read_all(pc.home)[0]) == 2


@pytest.mark.parametrize("kind,age,told", [("game_quit", 23 * 3600, 1), ("game_quit", 25 * 3600, 0), ("program", 3000, 1), ("program", 4000, 0)])
def test_how_old_such_a_notice_can_be(pc, monkeypatch, tmp_path, kind, age, told):
    left_over(pc, monkeypatch, tmp_path, kind, age)
    assert len(next_login(pc, monkeypatch)) == told and list((P.user_dir(pc.home).parent / "waiting").iterdir()) == []


def test_such_a_notice_is_told_until_somebody_sees_it_and_not_if_notices_are_off(pc, monkeypatch, tmp_path):
    left_over(pc, monkeypatch, tmp_path)
    assert len(next_login(pc, monkeypatch, seen=False)) == 1 and len(next_login(pc, monkeypatch)) == 1 and next_login(pc, monkeypatch) == []
    left_over(pc, monkeypatch, tmp_path)
    W.set_notices(pc.home, False)
    assert next_login(pc, monkeypatch) == []
    W.set_notices(pc.home, True)
    assert next_login(pc, monkeypatch) == []


def test_what_the_next_login_tells_counts_as_told_only_then(pc, monkeypatch, tmp_path):
    file = P.user_dir(pc.home).parent / "game-told"
    left_over(pc, monkeypatch, tmp_path, "program", note=["program-Zed-11", "last-program-Zed"])
    assert W._lately(file) == [] and len(next_login(pc, monkeypatch, seen=False)) == 1 and W._lately(file) == []
    assert len(next_login(pc, monkeypatch)) == 1 and W._lately(file) == ["program-Zed-11", "last-program-Zed"]


BOOTS = "{0}{0}{0}{0}{0}{0}{0}{0}-{1}{1}{1}{1}-{2}{2}{2}{2}-{3}{3}{3}{3}-{4}{4}{4}{4}{4}{4}{4}{4}{4}{4}{4}{4}"


@pytest.mark.parametrize("says,boot,told", [
    ("The driver couldn't restart it. Restart the PC before you go on.", "b", 0), ("The driver couldn't restart it. Restart the PC before you go on.", "a", 1),
    ("TGOS is in General mode. " + W.MODE_FIX, "b", 0), ("Secure Boot is off. " + W.STEPS, "b", 0), ("TGOS's own check of it passed, so restart the PC and start the game again.", "b", 0),
    ("Start it again. If it keeps crashing, restart the PC.", "b", 1), ("Start it again.", "b", 1), ("Restart the PC before you go on.", "", 1)])
def test_a_restart_makes_the_advice_to_restart_old(pc, monkeypatch, tmp_path, says, boot, told):
    from tgos.dashboard import sources
    p = left_over(pc, monkeypatch, tmp_path)
    P.save(dataclasses.replace(p, summary=says, boot_id=BOOTS.format(*boot * 5) if boot else ""), P.user_dir(pc.home))
    left_over(pc, monkeypatch, tmp_path, age=900)                                     # an older one takes its place
    monkeypatch.setattr(sources, "local_boot_id", lambda: BOOTS.format(*"aaaaa"))
    assert next_login(pc, monkeypatch) == [('"Zed" crashed 600' if told else '"Zed" crashed 900', True)]


@pytest.mark.parametrize("again,told", [(None, 1), (300, 0), (-900, 1)])
@pytest.mark.parametrize("while_it_waits", [False, True])
def test_a_game_that_was_started_again_since_makes_its_kept_notice_old(pc, monkeypatch, tmp_path, again, told, while_it_waits):
    pc.game("5", "Zed")
    start = int(time.time()) - 620
    lines = steam_lines("5", start, 20, 139)
    more = steam_lines("5", start + again, 200, 0) if again else []
    pc.log.write_text("\n".join([*(more if again and again < 0 else []), *lines]) + "\n")
    left_over(pc, monkeypatch, tmp_path, name=f"steam-5-{start}")

    def play():
        pc.log.write_text("\n".join([*lines, *more] if not again or again > 0 else [*more, *lines]) + "\n")
    if not while_it_waits:
        play()
    assert len(next_login(pc, monkeypatch, meanwhile=play)) == told and not list(W._kept_in(pc.home).iterdir())


@pytest.mark.parametrize("kind,wait,told", [("program", 3000, 0), ("program", 60, 1), ("game_quit", 3000, 1), ("game_quit", 86000, 0)])
def test_a_kept_notice_that_waits_once_more_gets_old_too(pc, monkeypatch, tmp_path, kind, wait, told):
    left_over(pc, monkeypatch, tmp_path, kind, age=1200)
    real, late = time.time, [0]
    monkeypatch.setattr(W.time, "time", lambda: real() + late[0])
    assert len(next_login(pc, monkeypatch, meanwhile=lambda: late.__setitem__(0, wait))) == told


@pytest.mark.parametrize("ago,told", [(0, ["The graphics card stopped responding before the PC was restarted"]), (5000, ['"Zed" crashed 600'])])
def test_a_stop_of_the_card_is_told_once_after_a_login(pc, monkeypatch, tmp_path, ago, told):
    """By the login's own look at the card, if the PC was restarted soon after, else by the notice that was left over."""
    at = time.time() - 600

    def looks(home, boot, tell, now, run):
        if not ago:
            tell(P.Problem("graphics", "x", P.utc(at), told[0], "s"), lambda: graphics.note(home, (at, at), "login"))
        return 0
    monkeypatch.setattr(graphics, "after_a_login", looks)
    left_over(pc, monkeypatch, tmp_path, card=(at, at + 2, "game"))
    assert [t for t, _ in next_login(pc, monkeypatch)] == told and [w for *_, w in graphics.told(pc.home)] == ["game" if ago else "login"] and not list(W._kept_in(pc.home).iterdir())


def test_a_look_at_the_card_that_breaks_does_not_take_the_kept_notice_with_it(pc, monkeypatch, tmp_path):
    left_over(pc, monkeypatch, tmp_path)
    monkeypatch.setattr(graphics, "after_a_login", lambda *_: 1 / 0)
    handed = []
    monkeypatch.setattr(W, "start_check", handed.append)
    with pytest.raises(ZeroDivisionError):
        W.check(f"graphics-login-{int(time.time())}", pc.home)
    assert len(handed) == 1 and W.WAITED.fullmatch(handed[0])


def test_a_game_that_closed_with_the_graphics_card_has_its_notice_kept_too(pc, monkeypatch):
    pc.game("5", "Zed")
    start = int(time.time()) - 100
    pc.ran("5", start=start, lasted=90, code=1)
    stop = graphics.Stop(start + 85.0, start + 87.0, "amdgpu", "0000:03:00.0", state="recovered", card=True, seen=start + 87.0, begun=start + 85.0, words=["amdgpu: GPU reset begin!"])
    monkeypatch.setattr(W, "stopped_card", lambda *_: (stop, False, True))
    waits = []

    def tell(p, on_sent, urgent, still, on_seen):
        waits.append(([x.read_text().splitlines() for x in W._kept_in(pc.home).iterdir()], still()))
        on_sent()
        waits.append(len(list(W._kept_in(pc.home).iterdir())))
        on_seen()
    monkeypatch.setattr(W, "_tell_card", tell)
    assert W.check(f"steam-5-{start}", pc.home, ENTRIES, None, journal(), lambda _: None) == 0
    (((first, second, *_),), still), left = waits
    assert first == f"check steam-5-{start}" and second == f"card {start + 85.0} {start + 87.0} game" and still and left == 1 and not list(W._kept_in(pc.home).iterdir())
    assert graphics.was_told(pc.home, stop, ("game",)) and "start-steam-5-" in " ".join(W._lately(P.user_dir(pc.home).parent / "game-told"))


def test_the_report_and_the_notice_that_waits_are_on_the_disk_with_their_names(pc, monkeypatch):
    """Whatever ended the game can take the whole PC with it a moment later, and a notice that was seen must not come again after that."""
    pc.game("5", "Zed")
    pc.ran("5", start=time.time() - 30, lasted=20, code=139)
    synced, real = [], os.fsync
    monkeypatch.setattr(os, "fsync", lambda fd: (synced.append(os.path.basename(os.readlink(f"/proc/self/fd/{fd}"))), real(fd))[1])
    before = []

    def tell(p, on_sent, urgent, still, on_seen):
        before.append(list(synced))
        synced.clear()
        on_seen()
    monkeypatch.setattr(W, "_tell_card", tell)
    assert W.check(W.instance(W.sessions(pc.home)[-1]), pc.home, ENTRIES, None, journal(), lambda _: None) == 0
    assert before[0][-2:] == ["problems", "waiting"] and len(before[0]) == 4 and synced == ["waiting"]


def test_a_notice_that_is_no_news_any_more_is_not_kept(pc, monkeypatch):
    p = P.Problem("game_quit", P.make_id("game/Zed", int(time.time())), P.utc(time.time()), "t", "s")
    monkeypatch.setattr(W, "_tell_card", lambda p, sent, urgent, still, on_seen: still())
    W.tell_or_keep(pc.home, p, still=lambda: False)
    assert list((P.user_dir(pc.home).parent / "waiting").iterdir()) == []


def test_such_a_notice_says_when_it_was(pc, monkeypatch):
    from tgos.dashboard import notice
    said = []
    monkeypatch.setattr(notice, "show", lambda n, **_: said.append(n.body) or True)
    noon = time.mktime((*time.localtime()[:3], 12, 0, 0, 0, 0, -1))
    monkeypatch.setattr(W.time, "time", lambda: noon)
    for at in (noon - 600, noon - 13 * 3600):
        W._tell_card(P.Problem("game_quit", "x", P.utc(at), "t", "Start it again."), urgent=False, earlier=True)
    assert said[0].startswith("That was at 11:50. Start it again.") and said[1].startswith("That was yesterday at 23:00. Start it again.")
