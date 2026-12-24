"""The limits in tgos.whyprogram, tgos.gamelogs and tgos.whygame: how near a cause must be to a crash, which start of a game a crash belongs to, and what one notice covers. A search planted 26 faults
at these places, one at a time, and no test noticed (E-817); a review found 31 more in the second round (E-818). Each of them fails a case here."""
from __future__ import annotations

import json
import os
import time
import types

import pytest
import test_graphics as cards
import test_why_game as games
from test_why_game import T0, at_once, epic_lines, explained, failing, journal, left_over, next_login, steam_lines, zulu  # noqa: F401  (at_once is a fixture)
from test_why_program import FIREFOX, FULL, HANG, HEX, NOW, ZED, as_installed, dump, firefox, journalctl, kernel, pc, quiet, systemd, three, unit_ran, why  # noqa: F401  (four are fixtures)

from tgos import gamelogs as L
from tgos import graphics
from tgos import problems as P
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


# --- 31 more (E-818) ---------------------------------------------------------------------------------------------------------------------------------------

def test_a_part_that_the_kernel_closed_long_before_is_not_kdes_message(firefox):
    line = f"oom-kill:constraint=CONSTRAINT_NONE,nodemask=(null),cpuset=/,mems_allowed=0,global_oom,task_memcg=/user.slice/user-1000.slice/user@1000.service/app.slice/{FIREFOX},task=Web,pid=101,uid=1000"
    assert firefox.check(dump(), kernel(line, NOW - 5)) == [] and len(firefox.check(dump(at=NOW + 1), kernel(line, NOW - 90))) == 1


def test_a_card_that_stopped_most_of_a_minute_before_is_the_reason(firefox):
    assert "graphics card" in firefox.check(*[kernel(x, NOW - 45 + i / 10) for i, x in enumerate(HANG)], dump())[0].title


def test_which_two_records_are_the_same_start():
    s = L.Session("steam", "5", NOW, NOW + 60)
    assert not L.same_start(NOW - 4000, NOW - 3940, s) and L.same_start(NOW - 400, NOW + 60, s)


def test_each_program_of_a_group_counts_as_crashed_before(pc):
    pc.check(*three(pc)[:2])
    pc.check(dump(pid=12, unit=f"app-b@{HEX}.service", comm="b", exe="/usr/bin/b", at=NOW + 30))
    assert '"Beta" crashed again' in [p.title for p in pc.saved()]


# a notice that is kept for the next login
def test_a_start_that_steam_wrote_without_its_command_is_no_new_start(pc, monkeypatch, tmp_path):
    pc.game("5", "Zed")
    start = int(time.time()) - 620
    left_over(pc, monkeypatch, tmp_path, name=f"steam-5-{start}")
    more = steam_lines("5", start + 300, 20, 0)
    more[0] = more[0].partition(" as a tracked process")[0] + " as a tracked process"
    pc.log.write_text("\n".join([*steam_lines("5", start, 20, 139), *more]) + "\n")
    assert len(next_login(pc, monkeypatch)) == 1


def test_a_kept_notice_from_a_day_that_is_still_to_come_is_no_news(pc, monkeypatch, tmp_path):
    left_over(pc, monkeypatch, tmp_path, age=-7200)
    assert next_login(pc, monkeypatch) == []


def test_a_kept_notice_does_not_get_old_while_nobody_sits_there(pc, monkeypatch, tmp_path):
    from tgos.dashboard import notice
    left_over(pc, monkeypatch, tmp_path, "program", age=3000)
    real, late = time.time, [0]
    monkeypatch.setattr(W.time, "time", lambda: real() + late[0])
    monkeypatch.setattr(notice, "away", [0.0])

    def locked():
        late[0], notice.away[0] = 2000, 2000.0
    assert len(next_login(pc, monkeypatch, meanwhile=locked)) == 1


def test_a_kept_notice_that_is_kept_once_more_still_knows_its_game(pc, monkeypatch, tmp_path):
    pc.game("5", "Zed")
    start = int(time.time()) - 620
    pc.log.write_text("\n".join(steam_lines("5", start, 20, 139)) + "\n")
    left_over(pc, monkeypatch, tmp_path, name=f"steam-5-{start}", card=(start + 1.0, start + 2.0, "game"), note=["start-steam-5"])
    assert len(next_login(pc, monkeypatch, seen=False)) == 1
    assert [x.read_text().splitlines()[:-1] for x in W._kept_in(pc.home).iterdir()] == [[f"check steam-5-{start}", f"card {start + 1.0} {start + 2.0} game", "start-steam-5"]]
    pc.log.write_text("\n".join([*steam_lines("5", start, 20, 139), *steam_lines("5", start + 300, 200, 0)]) + "\n")
    assert next_login(pc, monkeypatch) == []


@pytest.mark.parametrize("ago", [0, 5000])
def test_the_kept_notice_is_handed_over_once_and_before_the_cards_own_waits(pc, monkeypatch, tmp_path, ago):
    at, seen = time.time() - 600, []
    left_over(pc, monkeypatch, tmp_path, card=(at - ago, at - ago + 2, "game"))
    left_over(pc, monkeypatch, tmp_path, age=900)
    monkeypatch.setattr(W, "start_check", lambda name: seen.append("kept"))
    monkeypatch.setattr(graphics, "after_a_login", lambda home, boot, tell, now, run: tell(P.Problem("graphics", "x", P.utc(at), "t", "s"), lambda: None) or 0)
    W.check(f"graphics-login-{int(time.time())}", pc.home, tell=lambda *_: seen.append("card"))
    assert seen == ["kept", "card"] and len(list(W._kept_in(pc.home).iterdir())) == (2 if ago else 1)


# vram
@pytest.mark.parametrize("app,code,cause", [("5", 127, "error"), ("252490", 1, "pending"), ("5", 1, "vram")])
def test_a_full_card_is_not_the_reason_of_a_game_that_could_not_start_anyway(pc, monkeypatch, app, code, cause):
    monkeypatch.setattr(graphics, "can_read", lambda: True)
    pc.game(app, "Zed")
    pc.ran(app, lasted=8, code=code)
    full = "amdgpu 0000:03:00.0: [drm] *ERROR* Not enough memory for command submission!"
    assert games.explained(pc, journal(kernel=[(T0 + 7.5, full)]))[1].cause == cause


# the names of Steam's units
def test_a_game_must_run_for_a_while_without_a_unit_before_its_name_is_unknown(monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(X.time, "monotonic", lambda: clock[0])
    listens = X.Programs(lambda _: None, types.SimpleNamespace(rows=list, p=object()))
    deaf = X.Programs(lambda _: None, types.SimpleNamespace(rows=list, p=None))
    assert listens.names_known(["5"]) is None and deaf.names_known(["5"]) is None
    clock[0] += X.LOG_LATE
    assert listens.names_known([]) is None and listens.names_known(["5"]) is None                    # it was started again
    clock[0] += X.LOG_LATE
    assert listens.names_known(["5"]) is False and deaf.names_known(["5"]) is None


def test_only_games_that_steam_starts_while_the_watcher_listens_need_a_unit(pc):
    lines = steam_lines("5", int(time.time()) - 5000, 9)[:2]
    pc.log.write_text("\n".join(lines) + "\n")
    w = W.Watcher(pc.home, lambda _: None)
    w.look()
    assert w.steams() == []                                                                          # from before the login: its line about the unit was never heard
    other = pc.home / ".var/app/com.valvesoftware.Steam/.local/share/Steam/logs/gameprocess_log.txt"
    other.parent.mkdir(parents=True)
    (other.parents[1] / "steamapps").mkdir()
    other.write_text("")
    w.look()
    other.write_text("\n".join(steam_lines("6", int(time.time()), 9)[:2]) + "\n")
    with pc.log.open("a") as f:
        f.write("\n".join(steam_lines("7", int(time.time()), 9)[:2]) + "\n")
    w.look()
    assert w.runs().app in "67" and w.steams() == ["7"]


def test_the_report_of_the_login_about_the_card_stays_when_a_later_start_fails_over_it(pc, monkeypatch):
    start = int(time.time()) - 60
    pc.game("5", "Zed")
    pc.ran("5", start=start, lasted=20, code=1)
    stop = graphics.Stop(start - 400.0, start - 398.0, "amdgpu", "0000:03:00.0", state="failed", card=True, seen=start - 398.0, begun=start - 400.0, words=["amdgpu: device lost from bus!"])
    P.save(P.Problem("graphics", P.make_id("graphics", start - 400), P.utc(start - 400), "The graphics card stopped responding", "s"), P.user_dir(pc.home))
    monkeypatch.setattr(W, "stopped_card", lambda *_: (stop, None, True))
    assert W.check(f"steam-5-{start}", pc.home, games.ENTRIES, lambda *_: None, journal(), lambda _: None) == 0
    assert sorted(p.kind for p in P.read_all(pc.home)[0]) == ["game_quit", "graphics"]


# a program whose record came later than the desktop's
@pytest.mark.parametrize("nested,at,told", [(False, 30, 1), (True, 0.4, 1), (False, 0.4, 0)])
def test_only_what_went_with_the_desktop_itself_is_silent(pc, nested, at, told):
    pc.menu("a", "Alpha")
    pc.menu("b", "Beta")
    pc.menu("org.test.nested", "Nested")
    unit = f"app-org.test.nested@{HEX}.service" if nested else X.DESKTOP["kwin_wayland"]
    desktop = dump(pid=9, unit=unit, comm="kwin_wayland", exe="/usr/bin/kwin_wayland")
    alpha = dump(pid=10, unit=f"app-a@{HEX}.service", comm="a", exe="/usr/bin/a", at=NOW + 0.2, took=31)
    beta = dump(pid=11, unit=f"app-b@{HEX}.service", comm="b", exe="/usr/bin/b", at=NOW + at, took=31.5 - at)
    assert len(pc.check(desktop, alpha, beta, units={} if nested else {unit: ("active", 5, "")}, first=int(NOW) + 31, last=int(NOW) + 32)) == told


def test_a_game_that_went_with_an_earlier_stop_of_the_card_says_nothing_about_this_one(firefox):
    firefox.game("5", "Zed")
    firefox.ran("5", start=int(NOW) - 4000, lasted=1000, code=1)
    rows = [*(kernel(x, NOW - 3002 + i / 10) for i, x in enumerate(HANG)), *(kernel(x, NOW - 5 + i / 10) for i, x in enumerate(HANG)), dump()]
    assert [p.title for p in firefox.check(*rows)] == ["Firefox crashed: the graphics card stopped responding"]


def test_the_third_day_counts_whatever_the_signals_were(firefox):
    file = P.user_dir(firefox.home).parent / "game-told"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(f"{int(time.time()) - 2 * 86400} program-Firefox-6\n{int(time.time()) - 86400} program-Firefox-7\n")
    assert X.LAST_TIME in firefox.check(dump(sig=11))[0].summary


def test_a_launcher_whose_name_the_kernel_cut():
    record = L.Record(1, 11, "", "averylonglaunch", "/usr/bin/python3.14")
    assert X.is_itself(record, X.App("x", "X", command="/opt/averylonglauncher")) and not X.is_itself(L.Record(1, 11, "", "avery", "/usr/bin/python3.14"), X.App("x", "X", command="/opt/averylonglauncher"))


def test_a_clock_that_was_put_right_makes_no_new_start_of_a_program():
    at = time.time() - 60
    answer = f"ActiveState=active\nExecMainPID=5\nSourcePath=\nActiveEnterTimestampMonotonic={int((time.monotonic() - 3000) * 1e6)}\nInactiveExitTimestamp=@{int(at) + 30}\n"
    assert X.state("app-a@autostart.service", lambda *_a, **_k: types.SimpleNamespace(stdout=answer), at=at)[0]


def test_a_flood_on_both_sides_of_the_line_that_says_so(monkeypatch):
    monkeypatch.setattr(graphics, "can_read", lambda: True)
    flood = [cards.NV.replace(": ", ":", 1).split("Xid")[0] + "nvAssertOkFailedNoLog: Assertion failed"] * 2500
    gone = cards.NV + "79, GPU has fallen off the bus."
    run = cards.kernel(cards.rows(flood, T0, step=0.01), cards.rows([gone], T0 + 30), cards.rows(flood, T0 + 31, step=0.01), cards.rows([gone], T0 + 57))
    found = graphics.kernel_rows(T0 - 60, T0 + 200, run)
    assert [x.at for x in found if "fallen" in x.text] == [T0 + 30, T0 + 57]


def test_only_a_report_about_this_crash_says_that_the_program_did_not_go_on(pc, monkeypatch):
    unit, at = f"app-chromium@{HEX}.service", NOW - 7200
    x = X.Crashed(L.record(json.dumps(dump(unit=unit, comm="chromium", exe="/usr/bin/chromium", at=at))), "Chromium", X.App("chromium", "Chromium", "/usr/share/applications/chromium.desktop"))
    run = journalctl(unit_ran(0, at + 3000, unit)[1])
    for name, when in (("Firefox", at), ("Chromium", at + 5000)):
        P.save(P.Problem("program", P.make_id(f"program/{name}", when), P.utc(when), f"{name} crashed", "s"), P.user_dir(pc.home))
        assert X.went_on(x, pc.home, run)
    P.save(P.Problem("program", P.make_id("program/Chromium", at), P.utc(at), "Chromium crashed", "s"), P.user_dir(pc.home))
    assert not X.went_on(x, pc.home, run)


@pytest.mark.parametrize("longest,said", [(W.LONGEST_BODY, True), (200, False)])
def test_the_last_sentence_comes_only_if_there_is_room_for_it(pc, monkeypatch, longest, said):
    pc.game("5", "Zed")
    end = int(time.time()) - 20
    pc.ran("5", start=end - 1000, lasted=1000, code=139)
    file = P.user_dir(pc.home).parent / "game-told"
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text("".join(f"{int(time.time()) - n * 86400 - 60} steam-5-crash-139-11\n" for n in (2, 1)))
    monkeypatch.setattr(W, "LONGEST_BODY", longest)
    got = []
    assert W.check(f"steam-5-{end - 1000}", pc.home, games.ENTRIES, got.append, games.recorded(games.crash(end - 0.5)), lambda _: None) == 0
    assert [X.LAST_TIME in p.summary for p in got] == [said]
