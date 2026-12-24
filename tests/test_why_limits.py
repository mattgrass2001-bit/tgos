"""The limits in tgos.whyprogram, tgos.gamelogs and tgos.whygame: how near a cause must be to a crash, which start of a game a crash belongs to, and what one notice covers. A search planted 26 faults
at these places, one at a time, and no test noticed (E-817). Each of them fails a case here."""
from __future__ import annotations

import json
import os
import time
import types

import pytest
import test_why_game as games
from test_why_game import T0, at_once, epic_lines, explained, failing, zulu  # noqa: F401  (at_once is a fixture)
from test_why_program import FULL, HANG, HEX, NOW, ZED, as_installed, dump, firefox, journalctl, kernel, pc, quiet, systemd, three, unit_ran, why  # noqa: F401  (four are fixtures)

from tgos import gamelogs as L
from tgos import graphics
from tgos import whygame as W
from tgos import whyprogram as X

FULL_MEMORY = FULL.format(uid=os.getuid())
EPIC = f"app-com.epicgames.launcher@{HEX}.service"
XWAYLAND = X.DESKTOP["Xwayland"]
RUNS = ("active", 5, "")


def card_stops(at):
    return [kernel(x, at + i / 10) for i, x in enumerate(HANG)]


# --- a cause must be near, and before the crash -------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("rows", [[kernel(FULL_MEMORY, NOW + 30)], [kernel("PM: suspend exit", NOW + 30)], card_stops(NOW + 20), [kernel(FULL_MEMORY, NOW - 90)], card_stops(NOW - 90)],
                         ids=["memory after it", "woke after it", "card after it", "memory long before", "card long before"])
def test_what_came_after_a_crash_or_long_before_is_not_its_reason(firefox, rows):
    assert [p.title for p in firefox.check(*rows, dump())] == ["Firefox crashed"]


def test_a_disk_that_is_full_now_says_nothing_about_a_crash_two_hours_ago(firefox, monkeypatch):
    monkeypatch.setattr(X.shutil, "disk_usage", lambda _p: types.SimpleNamespace(free=1000))
    now, before = (X.crashed(L.record(json.dumps(dump(at=at))), firefox.home, systemd())[0] for at in (NOW, NOW - 7200))
    assert X.around([now], firefox.home, journalctl()).disk_full and not X.around([before], firefox.home, journalctl()).disk_full


def test_the_desktop_that_crashed_at_another_time_did_not_end_a_game(pc):
    pc.game("5", "Zed")
    pc.ran("5", lasted=7200)
    for at in (3000, 7230):
        row = games.crash(T0 + at, comm="Xwayland", pid=9) | {"COREDUMP_USER_UNIT": XWAYLAND}
        assert explained(pc, games.recorded(row))[1].cause == "normal"


def test_a_game_that_ended_long_before_the_desktop_crashed_does_not_tell_that(pc):
    pc.game("5", "Zed")
    pc.ran("5", start=int(NOW) - 9000, lasted=1000)
    assert len(pc.check(dump(pid=9, unit=XWAYLAND, comm="Xwayland", exe="/usr/bin/Xwayland"), units={XWAYLAND: RUNS})) == 1


# --- which start of which game -----------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("start,lasted", [(4, 30), (-5000, 1000)], ids=["it began after the crash", "it ended an hour before"])
def test_a_crash_under_epics_launcher_is_not_a_games_that_ran_at_another_time(pc, start, lasted):
    pc.menu("com.epicgames.launcher", "Epic Games Launcher", more="Categories=Game;", command="/home/a/EpicGamesLauncher.AppImage")
    pc.epic_ran(start=int(NOW) + start, lasted=lasted)
    assert len(pc.check(dump(unit=EPIC, comm="Other.exe", exe="/home/a/wine64-preloader"), units={EPIC: RUNS})) == 1


def test_of_two_starts_of_a_game_the_one_that_crashed_is_meant(pc):
    pc.game("5", "Zed")
    pc.ran("5", start=int(NOW) - 3000, lasted=1000)
    pc.ran("5", start=int(NOW) - 1000, lasted=1000)
    assert [p.title for p in pc.check(dump(pid=5001, unit=ZED, comm="zed", exe="/home/a/zed", took=25.0))] == ['"Zed" crashed after 17 minutes']


def test_an_earlier_unit_of_the_game_is_not_the_one_that_crashed(pc):
    pc.game("5", "Zed")
    assert [p.title for p in pc.check(*unit_ran(NOW - 8000, NOW - 7000), dump(pid=1, unit="app-steam-app5-99.scope", comm="zed", exe="/home/a/zed"))] == ['"Zed" crashed']


def test_a_start_three_days_before_is_not_the_same_start():
    s = L.Session("steam", "5", NOW, NOW + 60)
    assert L.same_start(NOW, NOW + 60, s) and L.same_start(NOW - 7 * 3600, NOW - 7 * 3600 + 60, s) and not L.same_start(NOW - 3 * 86400, NOW - 3 * 86400 + 60, s)


def test_a_start_that_only_the_older_half_of_steams_log_has_is_not_unwritten(pc):
    pc.ran("5", start=int(NOW) - 20, lasted=20)
    pc.log.rename(pc.log.with_name("gameprocess_log.previous.txt"))
    pc.log.write_text("")
    assert L.unwritten(pc.home, NOW - 100, NOW + 100, journalctl(*unit_ran(NOW - 20, NOW))) == []


def test_the_end_of_another_game_ends_no_game_in_epics_log():
    log = L.EpicLog()
    log.feed(f"{zulu(NOW)}  INFO Spawning game process category=Launch.GameSpawning app_id=a:b:Two ")
    assert log.feed(f"{zulu(NOW + 9)}  INFO Game session ended category=Launch.SessionEnded app_id=a:b:One result=unobservable") is None and "Two" in log.running


def test_what_easy_anti_cheat_wrote_before_this_start_says_nothing_about_it(pc):
    pc.epic_ran(lasted=14, failing="SecureBoot")
    log = pc.eac("Fortnite", prefix=pc.epic / "compat/compatdata/Fortnite/pfx")
    log.write_text(log.read_text().replace("Launcher finished with: 301,", "Launcher finished, result 301:"))
    os.utime(log, (T0 - 9000, T0 - 9000))
    assert explained(pc, checks=failing("SB-1"))[1].cause == "not_ready"


def test_the_command_takes_what_ended_last_from_both_lists(pc, monkeypatch, capsys):
    pc.game("5", "Zed")
    pc.game("6", "Yan")
    monkeypatch.setattr(L.unwritten, "__defaults__", (journalctl(*unit_ran(NOW - 9000, NOW - 8000)),))
    pc.ran("6", start=int(NOW) - 300, lasted=200)
    assert '"Yan"' in why(monkeypatch, capsys, pc, [])[1]


# --- the watcher --------------------------------------------------------------------------------------------------------------------------------------------

def test_a_game_with_a_second_unit_still_runs_when_the_first_one_ends(monkeypatch):
    clock, got, rows = [100.0], [], []
    monkeypatch.setattr(X.time, "monotonic", lambda: clock[0])
    log = types.SimpleNamespace(rows=lambda: [L.unit_line(json.dumps(rows.pop(0))) for _ in list(rows)], p=object())
    p = X.Programs(got.append, log, gone=lambda _unit: False)
    first, second = unit_ran(NOW - 300, NOW - 200, "app-steam-app5-1.scope"), unit_ran(NOW - 299, NOW, "app-steam-app5-2.scope")
    for step in ([first[0], second[0]], [first[1]], []):
        rows += step
        p.look({})
        clock[0] += 100
    assert got == []


def test_a_game_whose_end_steams_log_does_not_have_runs_no_more(pc, at_once, monkeypatch):
    """Else a later notice about the graphics card would name it."""
    pc.game("5", "Zed")
    pc.ran("5", start=int(time.time()), lasted=40)
    pc.log.write_text("\n".join(pc.log.read_text().splitlines()[:2]) + "\n")
    seen = []
    monkeypatch.setattr(W, "Card", lambda *_: types.SimpleNamespace(look=lambda s: seen.append(s and s.app)))
    monkeypatch.setattr(X.Programs, "look", lambda self, wrote: ["5"] if len(seen) == 1 else [])
    W.watch(pc.home, lambda _: None, lambda _: None, 3)
    assert seen == ["5", None, None]


def test_a_game_in_an_older_log_of_epics_launcher_is_followed_to_its_end(pc, at_once):
    seen, folder = [], pc.epic / "logs"
    folder.mkdir(parents=True)
    log, lines = folder / "EpicGamesLauncher_2026-12-16_01.log", epic_lines(T0, 90)
    log.write_text("")
    w = W.Watcher(pc.home, seen.append)
    w.look()
    log.write_text("\n".join(lines[:2]) + "\n")
    w.look()
    for n in range(2, 6):                                                             # the launcher was started again, more often than the watcher reads logs
        other = folder / f"EpicGamesLauncher_2026-12-16_0{n}.log"
        other.write_text("x\n")
        os.utime(other, (NOW + n, NOW + n))
    os.utime(log, (T0, T0))
    w.look()
    with log.open("a") as f:
        f.write("\n".join(lines[2:]) + "\n")
    os.utime(log, (T0, T0))
    w.look()
    w.look()
    assert len(seen) == 1


# --- what one notice covers ---------------------------------------------------------------------------------------------------------------------------------

def test_a_check_tells_only_the_crashes_that_were_handed_to_it(pc):
    alpha, beta, _ = three(pc)
    beta["__REALTIME_TIMESTAMP"], beta["COREDUMP_TIMESTAMP"] = str(int((NOW + 3) * 1e6)), str(int((NOW + 2) * 1e6))
    assert [p.title for p in pc.check(alpha, beta, first=int(NOW) + 1, last=int(NOW) + 1)] == ['"Alpha" crashed']


def test_each_program_of_a_group_counts_as_told(pc):
    alpha, beta, _ = three(pc)
    assert len(pc.check(alpha, beta)) == 1 and pc.check(beta) == []


def test_the_stop_of_the_card_that_a_program_crashed_with_counts_as_told(firefox):
    run = journalctl(*card_stops(NOW - 5), dump())
    X.check(X.INSTANCE.fullmatch(f"program-{int(NOW) + 1}-{int(NOW) + 1}"), firefox.home, lambda p, sent: sent(), run, systemd(), lambda _: None)
    assert graphics.was_told(firefox.home, graphics.stops(NOW - 60, NOW, run)[0], ("program",))


def test_a_window_manager_that_somebody_opened_as_a_program_is_not_the_desktop(pc):
    pc.menu("org.test.nested", "Nested")
    told = pc.check(dump(unit=f"app-org.test.nested@{HEX}.service", comm="kwin_wayland", exe="/usr/bin/kwin_wayland"))
    assert not any("desktop" in p.title for p in told)


def test_a_helper_that_the_login_starts_and_that_nobody_sees_is_not_told(pc):
    entry, unit = pc.menu("helper", "Helper", ".config/autostart"), "app-helper@autostart.service"
    assert pc.check(dump(unit=unit, comm="helper", exe="/usr/bin/helper"), units={unit: ("inactive", 0, str(entry))}) == []


def test_a_game_that_fails_right_after_its_start_was_not_closing(pc):
    pc.game("5", "Zed")
    pc.ran("5", lasted=5)
    w = explained(pc, games.recorded(games.crash(T0 + 5, stack="#1  0x00007f __run_exit_handlers (libc.so.6 + 0x1)\n")))[1]
    assert w.notify and "while it was closing" not in w.title


def test_a_program_that_was_closed_in_kdes_window_leaves_no_report(firefox, monkeypatch, capsys):
    """It catches the signal and sends it to itself once more, so its record doesn't show who sent it first."""
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    folder = firefox.home / ".cache/drkonqi/application-not-responding"
    folder.mkdir(parents=True)
    note = folder / "firefox.0123abcd.100.1797000000.json"
    note.write_text("{}")
    os.utime(note, (NOW - 1, NOW - 1))
    assert firefox.check(dump(sig=6, code=-6)) == [] and firefox.saved() == [] and "ended from outside" in capsys.readouterr().out
