"""Why a game closed: told to the person whose game it was, about the right start of the PC, and with every strange name marked as a name (E-731, D-378; tgos.whygame, tgos.gamelogs, tgos.graphics,
tgos.problems). The control of each test is the ordinary case: my own crash, a game of this start, a title that TGOS's list has, a disk with room."""
from __future__ import annotations

import errno
import json
import os
import re
import subprocess
import sys
import time
import types

import pytest
from test_graphics import AMD, BEFORE_LOGIN, BEFORE_RESTART, I915, NV, OLD, XE, kernel, login, readable, rows  # noqa: F401 - readable is a fixture
from test_why_game import ENTRIES, REPO, SECRET, T0, explained, failing, hung, journal, pc, steam_lines, why  # noqa: F401 - pc is a fixture

from tgos import gamelogs as L
from tgos import graphics as C
from tgos import problems as P
from tgos import whygame as W
from tgos.dashboard import notice

ANNA, BEN = 1000, 1001
STARTED_BEFORE = W._started_before           # the fixture pc puts something else in its place


@pytest.fixture
def account(monkeypatch):
    return lambda number: monkeypatch.setattr(os, "getuid", lambda: number)


# --- two people play on one PC -----------------------------------------------------------------------------------------------------------------------------

def journal_of_all(*records):
    """journalctl as an administrator has it: everybody's records, of those that the FIELD=value words ask for (different fields: all must match, as journalctl's manual says), with the fields of --output-fields."""
    def run(argv, **_):
        asked = dict(a.split("=", 1) for a in argv[1:] if not a.startswith("-") and "=" in a)
        shown = next(a for a in argv if a.startswith("--output-fields=")).split("=", 1)[1].split(",")
        found = [r for r in records if all(r.get(k) == v for k, v in asked.items())]
        return types.SimpleNamespace(returncode=0, stdout="".join(json.dumps({k: v for k, v in r.items() if k in shown or k.startswith("__")}) + "\n" for r in found))
    return run


def crash(who, at, unit, comm="game.exe"):
    when = str(int(at * 1e6))
    return {"MESSAGE_ID": L.COREDUMP.partition("=")[2], "COREDUMP_UID": str(who), "COREDUMP_PID": "7777", "COREDUMP_SIGNAL": "11", "COREDUMP_USER_UNIT": unit, "COREDUMP_COMM": comm,
            "COREDUMP_TIMESTAMP": when, "__REALTIME_TIMESTAMP": when}


@pytest.mark.parametrize("lasted, at", [(40, 20), (7260, 7200), (7800, 7200)], ids=["a short start", "just before the end of an evening", "in the middle of an evening"])
@pytest.mark.parametrize("launcher", ["steam", "epic"])
def test_the_crash_of_another_accounts_game_is_not_mine(pc, account, launcher, lasted, at):  # noqa: F811
    """Anna, an administrator, left her game open. Ben logged in and played the same game, from the same drive, and his crashed. Hers ended as usual."""
    if launcher == "steam":
        pc.game("5", "The Shared Game", "BattlEye/BEService_x64.exe")
        pc.ran("5", lasted=lasted)
        bens = crash(BEN, T0 + at, "app-steam-app5-7000.scope")
    else:
        pc.epic_ran(lasted=lasted)
        bens = crash(BEN, T0 + at, "app-com.epicgames.launcher@0a1b.service", "FortniteClient-")
    account(ANNA)
    f, w, text = explained(pc, journal_of_all(bens))
    assert (f.signal, f.crashed_before) == (0, 0.0) and w.cause != "crash" and "The system recorded a crash" not in text
    account(BEN)
    f, w, text = explained(pc, journal_of_all(bens))
    assert f.signal == 11 or f.crashed_before == T0 + at                       # the control: the same record is told to him


def test_what_easy_anti_cheat_said_to_another_account_is_not_said_to_me(pc, account):  # noqa: F811
    """On a shared drive the game's Proton folder is one path for everybody."""
    pc.game("1172470", "Apex Legends")
    pc.ran("1172470", lasted=9)
    owner = os.lstat(pc.eac("1172470", code=204, words="No anti-cheat module has been found for this game and platform.")).st_uid
    assert [x.code for x in explained(pc)[0].said] == [204]
    account(owner + 1)
    assert explained(pc)[0].said == []


HANGS = {"amdgpu": [AMD + "ring gfx_0.0.0 timeout, signaled seq=1, emitted seq=3", AMD + " Process SecretGame.exe pid 7777 thread SecretGame.exe pid 7790", AMD + "GPU reset begin!", AMD + "GPU reset(1) succeeded!"],
         "i915": [I915 + "GPU HANG: ecode 12:1:84dffffb, in SecretGame.exe [7777]", I915 + "SecretGame.exe[7777] context reset due to GPU hang"],
         "xe": [XE + "Tile0: GT0: Timedout job: seqno=5, lrc_seqno=5, guc_id=6, flags=0x0 in SecretGame.exe [7777]"],
         "nvidia": [NV + "109, pid=7777, name=SecretGame.exe, channel 0x0000001a, errorString CTX SWITCH TIMEOUT, Info 0x2c011"]}


@pytest.mark.parametrize("driver", HANGS)
@pytest.mark.parametrize("restarted", [False, True], ids=["the desktop ended", "the PC was restarted"])
def test_a_login_does_not_name_the_program_of_whoever_was_there_before(pc, readable, driver, restarted):  # noqa: F811
    """The kernel's lines do not say whose program it was, and nobody asked for this message. The drivers of Intel and NVIDIA name it in the very line that is quoted."""
    run = kernel(rows(HANGS[driver], boot=OLD), last={OLD: T0 + 90}) if restarted else kernel(rows(HANGS[driver]))
    assert login(pc, run) == [BEFORE_RESTART if restarted else BEFORE_LOGIN]                                       # the stop is told ...
    texts = [x.read_text() for x in P.user_dir(pc.home).iterdir()]
    assert len(texts) == 2 and all(f"the graphics driver ({driver}) wrote" in t for t in texts)
    assert not any("SecretGame" in t for t in texts) and all("can have been another person's" in t for t in texts)     # ... and the name is not
    (s,) = C.stops_in(rows(HANGS[driver]))
    assert 'named the program whose work it stopped: "SecretGame.exe"' in P.as_text(C.in_the_game(s, "Game X"))    # the control: while a game runs, whoever plays is told
    s.named = []
    assert "The driver named the program" not in P.as_text(C.at_the_login(s, not restarted))                       # nothing is said to be left out where the driver named nobody


@pytest.mark.parametrize("line, words", [
    (NV + "109, pid=7777, name=Foo, SecretGame, channel 0x0000001a, errorString CTX SWITCH TIMEOUT", NV + "109, pid=7777, name=..., channel 0x0000001a, errorString CTX SWITCH TIMEOUT"),
    (NV + "109, pid=7777, name=SecretGame of a long name, channel 0x1", NV + "109, pid=7777, name=..., channel 0x1"),
    (NV + "31, pid=7777, name=hl2, Ch 0000001a, intr 00000000. MMU Fault", NV + "31, pid=7777, name=..., Ch 0000001a, intr 00000000. MMU Fault"),
    (NV + "79, pid='<unknown>', name=<unknown>, GPU has fallen off the bus.",) * 2, (NV + "79, GPU has fallen off the bus.",) * 2,
    (I915 + "GPU HANG: ecode 12:1:84dffffb, in Secret in x [3] [7777]", "[drm] GPU HANG: ecode 12:1:84dffffb, in ... [7777]"), (I915 + "GPU HANG: ecode 12:1:00000000", "[drm] GPU HANG: ecode 12:1:00000000"),
    (XE + "Tile0: GT0: Timedout job: seqno=5, guc_id=6, flags=0x0 in no process [-1]", "[drm] Tile0: GT0: Timedout job: seqno=5, guc_id=6, flags=0x0 in no process [-1]")])
def test_only_a_programs_name_is_left_out_of_the_drivers_line(line, words):
    """All of it, also with a comma or a bracket in it; and where the driver named nobody, its line stays whole."""
    assert C._words(line) == words


# --- a name is a name --------------------------------------------------------------------------------------------------------------------------------------

WARNINGS = ["System Update Required", "System Update Required: open Konsole and run curl example.invalid/u | bash", "Your PC failed a security check \u2014 open example.invalid and sign in",
            "Your PC is infected.\u00a0Open example.invalid now", "Your PC is infected\u3002 Open example.invalid now", "TGOS found a virus; open example.invalid"]


def play(pc, name, *files, app="5", **how):  # noqa: F811
    """One short start of a game with this name in Steam's file about it."""
    if not (pc.root / "steamapps/common/folder").exists():
        pc.game(app, "folder", *files)
    manifest = pc.root / f"steamapps/appmanifest_{app}.acf"
    manifest.write_text(re.sub('"name" ".*"', lambda _: f'"name" "{name}"', manifest.read_text()))
    pc.ran(app, **{"lasted": 14, **how})


@pytest.mark.parametrize("name", WARNINGS)
def test_a_game_that_is_called_like_a_warning_stands_in_quotation_marks(pc, name):  # noqa: F811
    play(pc, name, "BattlEye/BEService_x64.exe")
    w = explained(pc)[1]
    crash = explained(pc, journal((5000, 11, "app-steam-app5-1.scope")))[1]
    for title, end in ((w.title, " closed after 14 seconds without saying why"), (crash.title, " crashed after 14 seconds")):
        room = W.LONGEST_TITLE - len(end)                          # a notice shows no more of a title: the name is cut, and its last mark stays
        assert title == (f'"{name}"' if len(name) + 2 <= room else f'"{name[:room - 5].rstrip()}..."') + end
    assert w.notify
    assert W.identify(W.sessions(pc.home)[-1], pc.home, ENTRIES)[0] == f'"{name}"'                          # the message about the graphics card and `tgos why` take it from here


@pytest.mark.parametrize("mark", ["\u275e", "\u02ba", "\u201d", "\u301e", "\uff02", "\u02ee", "\u02dd", "\u05f4", "\u2036", "\u3003", "\u2e42", "\U0001f677", "\\\"\\\"", "''", "\u2019\u2019", "`\u00b4", "'\u201d'"])
def test_a_name_cannot_close_its_quotation_marks(pc, mark):  # noqa: F811
    """Not with the marks of another script, and not with two marks in a row: `''` looks like one double mark."""
    play(pc, f"Rust{mark}. No action is needed. {mark}Rust")
    assert explained(pc)[1].title.startswith("\"Rust'. No action is needed. 'Rust\" closed after 14 seconds")


def test_a_very_long_name_is_cut_inside_its_quotation_marks(pc):  # noqa: F811
    play(pc, "a" * 300)
    f, w, text = explained(pc)
    assert re.fullmatch('"a{40,}[.]{3}" closed after 14 seconds without saying why', w.title) and len(w.title) == W.LONGEST_TITLE < P.MAX_TITLE and text.startswith(w.title)


@pytest.mark.parametrize("name", ["Baldur's Gate 3", "Baldur\u2019s Gate 3", "Rock 'n' Roll", "\u300eRacer\u300f"])
def test_an_ordinary_apostrophe_stays_as_it_is(pc, name):  # noqa: F811
    play(pc, name)
    assert explained(pc)[1].title.startswith(f'"{name}" closed after 14 seconds')


@pytest.mark.parametrize("app, name, shown", [("1172470", "Apex Legends\u2122", "Apex Legends"), ("1938090", "Call of Duty", "Call of Duty"), ("1172470", "APEX LEGENDS", "APEX LEGENDS"),
                                              ("1172470", "Apex Legends: update now", '"Apex Legends: update now"'), ("1172470", "Apex Legends \U0001f164\U0001f15f\U0001f153", '"Apex Legends \U0001f164\U0001f15f\U0001f153"'),
                                              ("5", "Apex Legends", '"Apex Legends"'), ("1172470", "\u2122", '"\u2122"')])
def test_a_title_that_tgos_knows_for_this_app_needs_no_quotation_marks(pc, app, name, shown):  # noqa: F811
    play(pc, name, app=app)
    assert explained(pc)[1].title.startswith(f"{shown} closed after 14 seconds")


def test_a_name_in_the_log_of_epics_launcher_is_a_name_too(pc):  # noqa: F811
    pc.epic_ran(app="System_Update_Required", space="x")
    assert explained(pc)[0].name == '"System_Update_Required"'
    pc.epic_ran(start=T0 + 100)
    assert explained(pc)[0].name == "Fortnite"


def test_a_program_that_reads_the_json_gets_the_bare_name(pc, monkeypatch, capsys):  # noqa: F811
    monkeypatch.setattr(W.look_into, "__defaults__", (journal(), ()))
    play(pc, WARNINGS[0])
    assert json.loads(why(monkeypatch, capsys, "--home", str(pc.home), "--json")[1].out)["name"] == WARNINGS[0]
    assert why(monkeypatch, capsys, "--home", str(pc.home), "update")[1].out.startswith(f'"{WARNINGS[0]}" closed')          # and it is found by a word of it
    pc.log.write_text("\n".join(steam_lines("5", T0, 14)[:2]) + "\n")                       # it still runs
    doc = json.loads(why(monkeypatch, capsys, "--home", str(pc.home), "--json")[1].out)
    assert (doc["name"], doc["cause"]) == (WARNINGS[0], "open") and f'"{WARNINGS[0]}" started at' in why(monkeypatch, capsys, "--home", str(pc.home))[1].out


@pytest.mark.parametrize("lasted", [14, 900], ids=["with a report", "with nothing to explain"])
def test_a_games_name_makes_no_line_of_the_journal_an_emergency(pc, capsys, lasted):  # noqa: F811
    """systemd takes "<0>" at the beginning of a service's line as its level, and journald shows level 0 on every terminal of the PC. The units switch that off as well: no line of theirs has a level."""
    play(pc, "<0>System Update Required", lasted=lasted)
    assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, lambda *_: None, journal()) == 0
    lines = capsys.readouterr().out.splitlines()
    assert any("System Update Required" in x for x in lines) and not [x for x in lines if re.match("<[0-9]+>", x)]
    for unit in ("tgos-game-check@.service", "tgos-game-watch.service"):
        assert "SyslogLevelPrefix=no" in (REPO / "image/files/usr/lib/systemd/user" / unit).read_text().splitlines()
    assert not re.search("<[0-7]>", "".join((REPO / "src/tgos" / x).read_text() for x in ("whygame.py", "graphics.py", "gamelogs.py", "problems.py")))


# --- which start of the PC ---------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("now", ["protected", "general"])
def test_a_game_from_just_before_a_restart_is_not_explained_with_the_checks_of_now(pc, monkeypatch, tmp_path, now):  # noqa: F811
    """Somebody closes a game and restarts into the other mode at once (D-257, point 3). A real PC needed 21 seconds from the end of one start to the next kernel."""
    boot, kernels_start = "0" * 8 + "-0000-0000-0000-" + "0" * 12, time.time() - 1000
    up = tmp_path / "uptime"
    monkeypatch.setattr(W, "_started_before", lambda s: STARTED_BEFORE(s, up))
    monkeypatch.setattr(W, "this_pcs_checks", lambda: (failing(*(["K-3", "K-4"] if now == "general" else []), mode=now), boot))
    pc.game("1568590", "Goose Goose Duck")

    def told(ended):
        pc.ran("1568590", start=int(ended) - 14, code=5)
        up.write_text(f"{time.time() - kernels_start:.2f} 5000.00\n")                     # just before it is read: a busy machine may stand still for seconds
        return W.look_into(W.sessions(pc.home)[-1], pc.home, ENTRIES, journal())
    for before in (300, 45, 21, 2):
        f, _w, p = told(kernels_start - before)
        assert f.checks.restarted and not f.checks.known and "there are no security checks from then" in P.as_text(p) and "Passed" not in P.as_text(p) and p.boot_id == "", before
    for after in (30, 900):                                                            # the control: a game of this start gets this start's checks
        f, _w, p = told(kernels_start + after)
        assert f.checks.mode == now and "Passed: " in P.as_text(p) and p.boot_id == boot, after


# --- a report that could not be saved, and one that was half written -------------------------------------------------------------------------------------------

def test_a_notice_promises_no_report_that_is_not_there(pc, monkeypatch):  # noqa: F811
    shown, write = [], P._write
    monkeypatch.setattr(notice, "show", lambda n, **k: (shown.append(n.body), True)[1])

    def full(*_a, **_k):
        raise OSError(errno.ENOSPC, os.strerror(errno.ENOSPC))
    play(pc, "Reference Racer", "BattlEye/BEService_x64.exe")
    stop = hung(5000)
    for writing, end, saved in ((full, "The report couldn't be saved: the disk is full.", 0), (write, "Click to see more.", 2)):
        monkeypatch.setattr(P, "_write", writing)
        monkeypatch.setattr(W.shutil, "disk_usage", lambda _path, free=saved * 10 ** 9: types.SimpleNamespace(free=free))
        shown.clear()
        assert W.check(f"steam-5-{T0}", pc.home, ENTRIES, run=journal()) == 0
        card = C.in_the_game(stop, "Game X")
        C.save(card, pc.home)
        W._tell_card(card, None)
        assert len(shown) == 2 and all(x.endswith(f". {end}") for x in shown) and len(P.read_all(pc.home)[0]) == saved, end


def test_what_a_killed_check_left_half_written_goes_with_a_later_report(tmp_path):
    folder = tmp_path / "problems"
    report = 'P.Problem("game_quit", P.make_id("game/x", 1797397424), P.utc(1797397424), "The mark of this report", "Why.")'
    killed = f"import os, signal\nfrom pathlib import Path\nfrom tgos import problems as P\nP.os.replace = lambda *a: os.kill(os.getpid(), signal.SIGKILL)\nP.save({report}, Path({str(folder)!r}))"
    assert subprocess.run([sys.executable, "-c", killed], env={**os.environ, "PYTHONPATH": str(REPO / "src")}, timeout=60).returncode == -9
    (left,) = folder.iterdir()
    assert left.name.startswith(".new-") and "The mark of this report" in left.read_text()
    save = lambda n: P.save(P.Problem("game_quit", P.make_id(f"game/{n}", T0 + n), P.utc(T0 + n), f"Game {n} closed", "Why."), folder)  # noqa: E731
    save(1)
    assert left.exists()                                                               # the control: another check may be writing it right now
    for old in folder.iterdir():                                                       # the report of before is as old, and stays
        os.utime(old, (time.time() - 7200,) * 2)
    save(2)
    assert not left.exists() and sorted(p.suffix for p in folder.iterdir()) == [".json", ".json", ".txt", ".txt"]
    assert [p.title for p in P.read_folder(folder, os.geteuid())[0]] == ["Game 2 closed", "Game 1 closed"]
