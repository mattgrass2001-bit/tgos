"""What a review of the second round of repairs found in tgos.whygame and tgos.whyprogram (E-818). Each case fails on the code before."""
from __future__ import annotations

import os
import subprocess
import time
import types
from pathlib import Path

import pytest
import test_why_game as games
from test_why_game import ENTRIES, T0, explained, journal, kernel_log, kill, left_over, next_login, shortcuts_of, steam_lines, zulu  # noqa: F401  (kernel_log is a fixture)
from test_why_program import (Desktop, FULL, HANG, HEX, LUTRIS, NOW, X, as_installed, by_the_clock, dump, firefox, journalctl, kernel, on_chromes_base, pc, quiet, systemd, three, unit_ran, said,  # noqa: F401  (four are fixtures)
                              why)

from tgos import gamelogs as L
from tgos import graphics
from tgos import problems as P
from tgos import whygame as W

LOST = (*HANG[:2], "amdgpu 0000:03:00.0: amdgpu: GPU reset(1) failed")
DAY = 86400
KWIN = X.DESKTOP["kwin_wayland"]
RUNS = {unit: ("active", 5, "") for unit in X.DESKTOP.values()}


def card(lines, at):
    return [kernel(x, at + i) for i, x in enumerate(lines)]


# --- something new that Epic asks for -------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("said", [[], [L.Said("Fortnite", False, "x", 1)], [L.Said("Easy Anti-Cheat", False, "x", 206)]], ids=["no word", "Fortnite", "Easy Anti-Cheat"])
@pytest.mark.parametrize("names,failed,says,steps", [
    (["MeasuredInitrd"], [], "TGOS doesn't check that yet: look for an update", ["ask Epic's support about \"MeasuredInitrd\""]),
    (["MeasuredInitrd"], ["IO-1"], "TGOS doesn't check that yet: look for an update", ["ask Epic's support about \"MeasuredInitrd\"", "How to turn on the memory protection (IOMMU)"]),
    (["SecureBoot", "MeasuredInitrd"], ["SB-1"], "You can fix Secure Boot yourself, step by step. TGOS doesn't check the rest yet", ["How to turn on Secure Boot: Turn it on.", "\"MeasuredInitrd\""]),
    (["SecureBoot", "MeasuredInitrd"], [], "TGOS doesn't check all of that yet: look for an update", ["\"MeasuredInitrd\""])],
    ids=["alone", "alone, and TGOS found something else", "beside one that is off", "beside one that TGOS found in order"])
def test_what_tgos_has_no_check_for_is_not_blamed_on_the_pc(names, failed, says, steps, said):
    """Epic's launcher named something that this version doesn't know. The report said that the PC isn't set up and to restart it, above a list in which each check had passed."""
    checks = games.failing(*failed, SB_1="Turn it on.", IO_1="Turn it on.") if failed else W.Checks(list(games.ALL))
    w, _ = games.of([games.entry()], checks=checks, ready=L.Readiness(T0, names), said=said)
    assert says in w.summary and "Restart the PC" not in w.summary and [x in y for x, y in zip(steps, w.todo, strict=True)] == [True] * len(steps)
    assert ("isn't fully set up" in w.title) is (len(names) == 2 and not said) and len(w.summary) + 20 <= W.LONGEST_BODY


# --- Steam itself doesn't open ------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("words,named", [([], True), (["steam"], True), (["Zed"], False)])
def test_the_command_helps_when_steam_itself_does_not_open(pc, monkeypatch, capsys, words, named):  # noqa: F811
    """There is no closed game then, and that was all it said."""
    rc, out = why(monkeypatch, capsys, pc, [], *words)
    assert rc == 1 and ("If Steam itself doesn't open, restart the PC." in out and "ujust fix-reset-steam" in out) is named


@pytest.mark.parametrize("exe,named", [("/home/a/.local/share/Steam/ubuntu12_32/steam", True), ("/home/a/.var/app/com.valvesoftware.Steam/.local/share/Steam/ubuntu12_32/steam", False)])
def test_a_steam_that_crashes_each_time_can_be_reset(pc, exe, named):  # noqa: F811
    """`ujust fix-reset-steam` cleans the folder of the Steam that belongs to the system, not the one of a Flatpak."""
    app = "steam" if named else "com.valvesoftware.Steam"
    pc.menu(app, "Steam")
    p, = pc.check(dump(unit=f"app-{app}@{HEX}.service", comm="steam", exe=exe))
    assert p.title == '"Steam" crashed' and ("ujust fix-reset-steam" in str(p.sections)) is named


def test_the_help_page_has_the_way_for_a_steam_that_does_not_open():
    page = (Path(__file__).parents[1] / "docs/when-something-goes-wrong.md").read_text(encoding="utf-8")
    part = page.partition("## Steam does not open")[2].partition("\n## ")[0]
    assert "`ujust fix-reset-steam`" in part and "is deleted" in part and part.index("Restart the PC") < part.index("fix-reset-steam") < part.index("go back a version")


# --- the last notice for two weeks -------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("comm,lasted,eac", [("zed", 3000, False), ("gamescope-wl", 3000, False), ("wineserver", 3000, False), ("zed", 200, True), ("zed", 3000, True)],
                         ids=["the game", "gamescope", "wineserver", "Easy Anti-Cheat, two minutes", "Easy Anti-Cheat, an evening"])
def test_a_game_that_crashes_each_evening_is_told_three_times_whatever_the_text(quiet, monkeypatch, comm, lasted, eac):  # noqa: F811
    """The longer texts had no room for the sentence that this is the last notice, so there was one each evening for good."""
    app = "1568590" if eac else "5"
    quiet.game(app, "Goose Goose Duck")
    told = []
    for day in range(16):
        start = T0 + day * (DAY + 60)
        quiet.ran(app, start=start, lasted=lasted, code=0, pid=5000 + 10 * day)
        if eac:
            quiet.eac(app, opened=start + 2, written=start + 10)
        monkeypatch.setattr(W.time, "time", lambda now=start + lasted + 8.0: now)
        row = games.crash(start + lasted - 0.5, comm=comm, pid=5000 + 10 * day if comm == "zed" else 9) | {"COREDUMP_USER_UNIT": f"app-steam-app{app}-1.scope"}
        got = []
        W.check(W.instance(W.sessions(quiet.home)[-1]), quiet.home, ENTRIES, got.append, games.recorded(row))
        told.append(got)
    assert [len(x) for x in told] == [1] * 3 + [0] * 13
    assert [X.LAST_TIME in x[0].summary for x in told[:3]] == [False, False, True]
    assert W._body(told[2][0], "That was yesterday at 23:59. ").endswith(f"{X.LAST_TIME} Click to see more.")         # also when it is told at the next login


def test_the_sentence_about_the_last_notice_takes_the_place_of_the_one_about_closing():
    long = "A" * 180 + "."
    assert W.says_it_is_the_last(f"Zed crashed. {W.CLOSING_IT}") == f"Zed crashed. {W.CLOSING_IT} {X.LAST_TIME}"
    assert W.says_it_is_the_last(f"{long} {W.CLOSING_IT} If not, start it again.") == f"{long} Start it again. {X.LAST_TIME}"
    assert W.says_it_is_the_last(f"{long} {X.CLOSING}") == f"{long} {X.LAST_TIME}"
    assert W.says_it_is_the_last("B" * 280) == "B" * 280                                                             # no room at all: then it isn't the last one either


@pytest.mark.parametrize("cause,told", [("", 0), ("card", 1), ("disk", 1), ("memory", 1)])
def test_after_the_last_notice_a_crash_with_something_to_do_is_told(firefox, monkeypatch, cause, told):  # noqa: F811
    clock = [NOW]
    monkeypatch.setattr(W.time, "time", lambda: clock[0])
    for day in range(6):
        clock[0], more = NOW + day * DAY + 60, []
        at = clock[0] - 30
        if day == 5:
            more = card(LOST, at - 5) if cause == "card" else [kernel(FULL.format(uid=os.getuid()), at - 5)] if cause == "memory" else []
            if cause == "disk":
                monkeypatch.setattr(X.shutil, "disk_usage", lambda _p: types.SimpleNamespace(free=1000))
        got = firefox.check(*more, dump(pid=100 + day, at=at))
        assert len(got) == (told if day == 5 else day < 3)


# --- the desktop, the card and the game ----------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("took", [1, 5, 9, 12, 20])
@pytest.mark.parametrize("comm", ["Xwayland", "kwin_wayland"])
@pytest.mark.parametrize("code", [0, 1])
def test_a_crash_of_the_desktop_that_is_written_down_after_the_game_was_looked_at(pc, by_the_clock, comm, took, code):  # noqa: F811
    pc.game("5", "Zed")
    start = int(NOW) - 1000
    pc.ran("5", start=start, lasted=1001, code=code)
    row = dump(pid=9, unit=X.DESKTOP[comm], comm=comm, exe=f"/usr/bin/{comm}", took=took)
    told = by_the_clock([row], (8, f"steam-5-{start}"), (took + 7, f"program-{int(NOW + took)}-{int(NOW + took)}"), units=RUNS)
    assert len(told) == 1 and "desktop crashed" in told[0]


BACK = "amdgpu 0000:03:00.0: amdgpu: GPU reset(1) succeeded!"
COULD_NOT = "the driver couldn't restart it"
NO_SIGN = "there's no sign that it came back"


@pytest.mark.parametrize("lines,later,says", [(LOST, None, COULD_NOT), (HANG[:2], (40, LOST[2]), COULD_NOT), (HANG[:2], None, NO_SIGN), (["NVRM: Xid (PCI:0000:01:00): 119, Timeout waiting for RPC from GSP"], None, NO_SIGN),
                                              (["NVRM: Xid (PCI:0000:01:00): 79, GPU has fallen off the bus."], None, "only a restart of the PC brings it back"), (HANG, None, ""), (HANG[:2], (40, BACK), "")],
                         ids=["it failed", "it failed after 40 seconds", "no last word", "NVIDIA 119", "NVIDIA 79", "it came back", "it came back after 40 seconds"])
def test_a_card_that_stays_away_and_takes_the_desktop_and_the_game_with_it(pc, monkeypatch, by_the_clock, lines, later, says):  # noqa: F811
    pc.game("5", "Zed")
    start = int(NOW) - 3000
    pc.ran("5", start=start, lasted=3001, code=1)
    rows = [dump(pid=9, unit=KWIN, comm="kwin_wayland", exe="/usr/bin/kwin_wayland"), *unit_ran(start, NOW + 1), *card(lines, NOW - 4), *([kernel(later[1], NOW - 4 + later[0])] if later else [])]
    by_the_clock(rows, (8, f"program-{int(NOW + 1)}-{int(NOW + 1)}"), (9, f"steam-5-{start}"), units=RUNS)
    p, = pc.saved()
    end = f"The graphics card had stopped responding, and {says}. Restart the PC before you play again." if says else "so you can start the game again. If it keeps happening, restart the PC."
    assert p.title.endswith("the desktop crashed") and p.summary.endswith(end) and len(p.summary) + 20 <= W.LONGEST_BODY
    kept = []
    P.remove(P.user_dir(pc.home), lambda _p: True)
    (P.user_dir(pc.home).parent / "game-told").unlink(missing_ok=True)
    monkeypatch.setattr(W, "tell_or_keep", lambda *_a, card, **_k: kept.append(card))
    W.check(f"steam-5-{start}", pc.home, ENTRIES, None, journalctl(*rows), lambda _s: None)
    assert [x[2] for x in kept] == ["desktop"] and kept[0][0] == NOW - 4                # by this the next login knows that its own notice about the card says it already


@pytest.mark.parametrize("code,lasted", [(137, 3000), (1, 3000), (1, 40), (0, 40), (5, 9)])
def test_a_slow_journal_is_asked_once_more_whatever_the_first_look_said(games_pc, monkeypatch, kernel_log, code, lasted):  # noqa: F811
    """The kernel had closed the game because the memory was full, and right after that journalctl gives no answer."""
    games_pc.game("5", "Zed")
    games_pc.ran("5", lasted=lasted, code=code)
    answer, late, told = journal(kernel=(kill(T0 + lasted - 1, 5001),)), [2], []

    def run(argv, **k):
        if "_TRANSPORT=kernel" in argv and late[0]:
            late[0] -= 1
            raise subprocess.TimeoutExpired(argv, 20)
        return answer(argv, **k)
    W.check(f"steam-5-{T0}", games_pc.home, ENTRIES, told.append, run, lambda _s: None)
    assert [p.title.partition(": ")[2] for p in told] == ["the PC ran out of memory"]


@pytest.fixture
def games_pc(quiet, monkeypatch):  # noqa: F811
    monkeypatch.setattr(W.time, "time", lambda: T0 + 4000.0)
    return quiet


@pytest.mark.parametrize("fine,told_before,silent", [(True, True, False), (True, False, True), (False, True, True)], ids=["the second stop", "the first one", "it stays away"])
def test_a_program_that_crashes_at_the_second_stop_of_the_card_in_one_game(firefox, monkeypatch, fine, told_before, silent):  # noqa: F811
    """The watcher tells only the first stop of each start that ended well."""
    monkeypatch.setattr(L, "unit_gone", lambda *_: False)
    monkeypatch.setattr(L, "since_the_pc_started", lambda *_: True)
    firefox.game("5", "Zed")
    firefox.log.write_text("\n".join(steam_lines("5", int(NOW) - 5000, 5)[:2]) + "\n")
    if told_before:
        graphics.note(firefox.home, (NOW - 3600, NOW - 3598), "game")
    got = firefox.check(*card(HANG if fine else LOST, NOW - 4), dump())
    assert [p.title for p in got] == ([] if silent else ["Firefox crashed: the graphics card stopped responding"])


# --- what the notice about a game says -----------------------------------------------------------------------------------------------------------------------

DEAD = ("amdgpu 0000:03:00.0: amdgpu: ring gfx_0.0.0 timeout, signaled seq=1, emitted seq=2", "amdgpu 0000:03:00.0: amdgpu:  Process OthersGame pid 77 thread OthersGame:cs0 pid 78", *LOST[1:])


@pytest.fixture
def a_dead_card(games_pc, monkeypatch, kernel_log):  # noqa: F811
    monkeypatch.setattr(W.time, "time", lambda: T0 + 30.0)
    monkeypatch.setattr(L, "pc_started", lambda *_: T0 - 5000.0)

    def starts(app, name):
        games_pc.game(app, name)
        games_pc.ran(app, lasted=9, code=1)
        got = []
        W.check(f"steam-{app}-{T0}", games_pc.home, ENTRIES, lambda p, *_: got.append(p), journalctl(*card(DEAD, T0 - 400)), lambda _s: None)
        return got[0]
    return starts


def test_a_card_that_had_stopped_before_the_game_names_nobodys_program(a_dead_card):
    """The kernel's lines have no account: that can have been another person's game, hours before (D-378)."""
    p = a_dead_card("5", "Zed")
    assert "the graphics card hasn't come back" in p.title and "ring gfx_0.0.0 timeout" in P.as_text(p) and "OthersGame" not in P.as_text(p)


@pytest.mark.parametrize("app,name", [("252490", "Rust"), ("1938090", "Call of Duty")])
def test_a_dead_card_does_not_push_windows_out_of_the_notice(a_dead_card, app, name):
    p = a_dead_card(app, name)
    assert W._body(p).endswith(f"{W.USE_WINDOWS} Click to see more.") and "Restart the PC before you play again." in W._body(p) and "graphics card" in p.title


@pytest.mark.parametrize("lines", [DEAD, [*DEAD[:2], "amdgpu 0000:03:00.0: amdgpu: GPU reset(1) succeeded!"], [DEAD[0], "amdgpu 0000:03:00.0: amdgpu: Ring gfx_0.0.0 reset succeeded"]], ids=["it stays away", "it came back", "a part of it came back"])
def test_whatever_became_of_the_card_the_word_about_windows_stays(games_pc, kernel_log, lines):  # noqa: F811
    """37 games of the list are kept out like that; the longest of their texts lost its last sentence."""
    said = []
    for e in ENTRIES:
        if app := e.get("steam_appid"):
            games_pc.game(str(app), e["title"])
            games_pc.ran(str(app), lasted=9, code=1)
            f, w, _ = explained(games_pc, games.journal(kernel=[(T0 + 5 + i, x) for i, x in enumerate(lines)]))
            assert w.cause == "graphics"
            if "doesn't support Linux" in w.summary:
                said.append(w.summary)
    assert len(said) > 30 and all(x.endswith(W.USE_WINDOWS) and len(x) + 20 <= W.LONGEST_BODY for x in said)


@pytest.mark.parametrize("app,name", [("252490", "Rust"), ("1938090", "Call of Duty")])
def test_a_wrong_launch_option_of_a_game_that_needs_windows(games_pc, app, name):
    """"Take them out and start it again", and then "it doesn't support Linux anyway", were two pieces of advice for one game."""
    games_pc.game(app, name)
    games_pc.log.write_text("\n".join(x.replace('"/x/.local', '"gamemoderrun /x/.local') for x in steam_lines(app, T0, 1, 127)) + "\n")
    f, w, _ = explained(games_pc)
    p = W.report(f, w)
    assert f.session.wrapped and "launch options" not in p.summary and p.summary.endswith(W.USE_WINDOWS) and len(p.summary) + 20 <= W.LONGEST_BODY


def test_a_windows_game_that_was_added_by_hand_has_the_word_about_mods(games_pc):
    games_pc.ran("3000000001", lasted=14, code=139)
    _f, w, text = explained(games_pc)
    assert "install the game again" in w.summary and W.MODS_TOO in text and "Verify integrity" not in text


@pytest.mark.parametrize("command,says", [("proton", "a part of Proton"), ("none", "a part of Proton"), ("linux", "a part of Wine")])
def test_a_wine_that_steam_did_not_choose_is_not_changed_in_steam(games_pc, command, says):
    """Lutris or Heroic was added to Steam by hand, and runs the game with a Wine of its own."""
    shortcuts_of(games_pc, ("Other", "/x"), ("Lutris", "/usr/bin/lutris"))
    number = str(0x9ABCDEF1)
    lines = steam_lines(number, T0, 2400, 0)
    if command != "proton":
        lines[0] = lines[0].partition(" as a tracked process")[0] + " as a tracked process" + (' "/usr/bin/lutris"' if command == "linux" else "")
    games_pc.log.write_text("\n".join(lines) + "\n")
    row = games.crash(T0 + 2399.5, comm="wineserver", pid=9) | {"COREDUMP_USER_UNIT": f"app-steam-app{number}-1.scope"}
    f, w, _ = explained(games_pc, games.recorded(row))
    how = "look for an update of the launcher that starts it." if command == "linux" else "try another Proton version: in Steam, open the game's Properties > Compatibility."
    assert f.around_it == "wineserver" and says in w.summary and w.summary.endswith(how) and ("Proton" in w.summary) == (command != "linux")


@pytest.mark.parametrize("leaving", [True, False])
def test_a_game_that_had_finished_after_the_pc_woke_up(games_pc, kernel_log, leaving):  # noqa: F811
    games_pc.game("5", "Zed")
    games_pc.ran("5", lasted=3000)
    row = games.crash(T0 + 2999.5, stack="#1  0x00007f __run_exit_handlers (libc.so.6 + 0x1)\n" if leaving else "")
    _f, w, text = explained(games_pc, games.recorded(row, kernel=((T0 + 2930, "PM: suspend exit"),)))
    assert (w.cause, w.notify) == (("crash", False) if leaving else ("wake", True)) and "The PC woke up at" in text


@pytest.mark.parametrize("leaving", [True, False])
def test_a_game_that_had_finished_after_another_program_was_closed_for_memory(games_pc, kernel_log, leaving):  # noqa: F811
    games_pc.game("5", "Zed")
    games_pc.ran("5", lasted=90)
    row = games.crash(T0 + 89.5, stack="#1  0x00007f __run_exit_handlers (libc.so.6 + 0x1)\n" if leaving else "")
    _f, w, text = explained(games_pc, games.recorded(row, kernel=(kill(T0 + 60, 77),)))
    assert (w.cause, w.notify) == (("crash", False) if leaving else ("memory", True)) and "memory" in text


# --- which program it was ------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("after", [20, 60, 3000])
@pytest.mark.parametrize("words", [["firefox"], []])
def test_firefoxs_own_window_about_its_crash_is_not_the_rest_of_firefox(firefox, monkeypatch, capsys, after, words):  # noqa: F811
    """It keeps the program's unit for as long as it is open, and "Restart" in it starts Firefox in the same unit."""
    rows = [dump(at=NOW - 7200), unit_ran(0, NOW - 7200 + after, games_unit := dump()["COREDUMP_USER_UNIT"])[1]]
    assert games_unit.startswith("app-flatpak-org.mozilla.firefox") and why(monkeypatch, capsys, firefox, rows, *words)[1].startswith("Firefox crashed\n")


@pytest.mark.parametrize("closed,says", [(3600, "A part of Google Chrome (\"chrome\") crashed on"), (0, "Google Chrome crashed\n")], ids=["it ran on for an hour", "it went with the page"])
def test_a_page_of_a_browser_from_flathub_that_was_closed_since(pc, monkeypatch, capsys, closed, says):  # noqa: F811
    as_installed(monkeypatch, pc)
    on_chromes_base(pc, monkeypatch, "com.google.Chrome")
    pc.menu("com.google.Chrome", "Google Chrome", "flatpak/exports/share/applications", "Categories=Network;WebBrowser;")
    browser, page, later = (f"app-flatpak-com.google.Chrome-{n}.scope" for n in (4000, 5000, 6000))
    rows = [dump(pid=5003, unit=page, comm="chrome", exe="/app/extra/chrome", at=NOW - 7200), *unit_ran(NOW - 9000, NOW - 7199 + closed, browser), *unit_ran(NOW - 8000, NOW - 7199, page),
            *unit_ran(NOW - 7100, NOW - 600, later),                                        # started again after that: no sign of anything
            *[x for n in range(300) for x in unit_ran(NOW - 7000 + n, NOW - 6900 + n, f"app-flatpak-com.google.Chrome-{7000 + n}.scope")]]          # and many more pages
    assert why(monkeypatch, capsys, pc, rows, "chrome")[1].startswith(says)
    assert why(monkeypatch, capsys, pc, rows)[1].startswith("Google Chrome crashed") == (not closed)


@pytest.mark.parametrize("gamescope,game,title,says", [(0, 1, '"gamescope" crashed', "It runs around a game, which closed with it."), (1, 0, '"Celeste.bin.x86_64" crashed', 'Lutris had started it.'),
                                                       (0, 0, '"gamescope" crashed', "It runs around a game, which closed with it.")], ids=["gamescope first", "the game first", "in one second"])
def test_of_gamescope_and_the_game_in_it_the_first_one_counts(pc, monkeypatch, gamescope, game, title, says):  # noqa: F811
    as_installed(monkeypatch, pc)
    pc.menu("net.lutris.Lutris", "Lutris", "usr/applications", "Categories=Game;PackageManager;", "lutris %U")
    p, = pc.check(dump(pid=7, unit=LUTRIS, comm="gamescope-wl", exe="/usr/bin/gamescope", at=NOW + gamescope), dump(pid=8, unit=LUTRIS, comm="Celeste.bin.x86", exe="/home/a/Games/Celeste/Celeste.bin.x86_64", at=NOW + game, took=2),
                  units={LUTRIS: ("active", 5, "")})
    assert p.title == title and says in p.summary and "one common cause" not in p.summary


def test_two_processes_of_the_game_and_then_gamescope(pc, monkeypatch):  # noqa: F811
    as_installed(monkeypatch, pc)
    pc.menu("net.lutris.Lutris", "Lutris", "usr/applications", "Categories=Game;PackageManager;", "lutris %U")
    of = lambda pid, at, comm: dump(pid=pid, unit=LUTRIS, comm=comm, exe=f"/usr/bin/{comm.removesuffix('-wl')}" if comm.startswith("gamescope") else "/home/a/Games/Celeste/Celeste", at=NOW + at)  # noqa: E731
    p, = pc.check(of(7, 0, "Celeste"), of(8, 0.4, "Celeste-render"), of(9, 1, "gamescope-wl"), of(10, 1, "gamescopereaper"), units={LUTRIS: ("active", 5, "")})
    assert "Celeste" in p.title and "gamescope" not in p.title + p.summary
    p, = pc.check(of(17, 101, "Celeste"), of(19, 100, "gamescope-wl"), of(20, 100, "gamescopereaper"), units={LUTRIS: ("active", 5, "")}, first=int(NOW + 99))
    assert p.title == '"gamescope" crashed' and "It runs around a game, which closed with it." in p.summary


@pytest.mark.parametrize("x11", [0, 1])
def test_a_late_record_after_a_crash_of_both_parts_of_the_desktop_is_no_second_notice(pc, monkeypatch, x11):  # noqa: F811
    a, _, _ = three(pc)
    rows = [dump(pid=9, unit=KWIN, comm="kwin_wayland", exe="/usr/bin/kwin_wayland", took=2), dump(pid=10, unit=X.DESKTOP["Xwayland"], comm="Xwayland", exe="/usr/bin/Xwayland", at=NOW + x11, took=2), a]
    late = dump(pid=20, unit=f"app-c@{HEX}.service", comm="c", exe="/usr/bin/c", at=NOW + 1, took=25)
    assert len(pc.check(*rows, units=RUNS)) == 1
    assert pc.check(*rows, late, units=RUNS, first=int(NOW + 26), last=int(NOW + 26)) == []
    p, = pc.saved()
    assert p.title == "The desktop crashed and came back" and '"Alpha" and "Gamma" went with it.' in p.summary


def test_a_program_beside_a_desktop_that_had_been_ended_from_outside(pc, monkeypatch):  # noqa: F811
    """Then nothing went with the desktop: the late one is told by itself, and what was told before stays out of it."""
    a, _, _ = three(pc)
    kwin = dump(pid=9, unit=KWIN, comm="kwin_wayland", exe="/usr/bin/kwin_wayland", took=2)
    late = dump(pid=20, unit=f"app-c@{HEX}.service", comm="c", exe="/usr/bin/c", at=NOW + 1, took=25)
    monkeypatch.setattr(X, "ended_from_outside", lambda rows, *_: {id(r): "it was ended" for r in rows if r.comm == "kwin_wayland"})
    assert [p.title for p in pc.check(kwin, a, units=RUNS)] == ['"Alpha" crashed']
    assert [p.title for p in pc.check(kwin, a, late, units=RUNS, first=int(NOW + 26), last=int(NOW + 26))] == ['"Gamma" crashed']


def test_a_late_record_does_not_take_the_others_out_of_the_desktops_report(pc, monkeypatch):  # noqa: F811
    a, b, _ = three(pc)
    kwin = dump(pid=9, unit=KWIN, comm="kwin_wayland", exe="/usr/bin/kwin_wayland", took=2)
    big = dump(pid=20, unit=f"app-c@{HEX}.service", comm="c", exe="/usr/bin/c", at=NOW + 1, took=25)
    first = pc.check(kwin, a, b, units=RUNS)
    assert len(first) == 1 and '"Alpha" and "Beta" went with it.' in pc.saved()[0].summary
    assert pc.check(kwin, a, b, big, units=RUNS, first=int(NOW + 26), last=int(NOW + 26)) == []
    assert [p.summary.count('"Alpha", "Beta" and "Gamma" went with it.') for p in pc.saved()] == [1]


@pytest.mark.parametrize("edited", [False, True])
@pytest.mark.parametrize("app,name,command", [("com.heroicgameslauncher.hgl", "Heroic Games Launcher", "heroic-run"), ("net.lutris.Lutris", "Lutris", "lutris"), ("org.prismlauncher.PrismLauncher", "Prism Launcher", "prismlauncher")])
@pytest.mark.parametrize("state", ["active", "inactive"])
def test_a_flatpak_launcher_whose_menu_entry_was_edited_is_still_a_launcher(pc, monkeypatch, edited, app, name, command, state):  # noqa: F811
    as_installed(monkeypatch, pc)
    words = f"/usr/bin/flatpak run --branch=stable --arch=x86_64 --command={command} --file-forwarding {app} @@u %U @@"
    pc.menu(app, name, "flatpak/exports/share/applications", "Categories=Game;", words)
    if edited:                                                                              # KDE's Edit Application puts a copy into the person's own folder
        pc.menu(app, name, ".local/share/applications", "Categories=Game;\nPrefersNonDefaultGPU=true", words)
    unit = f"app-flatpak-{app}-1.scope"
    p, = pc.check(dump(unit=unit, comm="Hades2.exe", exe="/home/a/.var/app/x/wine/bin/wine64-preloader"), units={unit: (state, 0, "")})
    assert p.title == '"Hades2.exe" crashed' and "had started it." in p.summary


# --- what the login finds, and what is said about Steam's names ----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("ahead", [1, 3600, -18000], ids=["the clock is right", "the network puts it on by an hour", "... and back by five"])
def test_a_login_with_a_slow_disk_and_a_program_that_crashes_at_once(pc, monkeypatch, ahead):  # noqa: F811
    """0 s: login. 5 s: a program that starts with the desktop crashes. 12 s: its notice is on the screen. The login's look at a week of the kernel's log ends only then, and what it finds in the folder isn't left over."""
    pc.menu("a", "Alpha")
    login = time.time()
    clock, shown = [login + 12], []
    monkeypatch.setattr(W.time, "time", lambda: clock[0])
    row = dump(pid=5, unit=f"app-a@{HEX}.service", comm="a", exe="/usr/bin/a", at=login + 5)

    def slow(argv, **_k):
        clock[0] += L.JOURNAL_SECONDS / 2
        raise subprocess.TimeoutExpired(argv, L.JOURNAL_SECONDS)

    def tell(p, on_sent, urgent=True, still=lambda: True, earlier=False, on_seen=lambda: None):
        if not still():
            return
        shown.append((p.title, earlier))
        on_sent()
        if len(shown) == 1:
            handed, clock[0] = [], login + ahead
            monkeypatch.setattr(W, "start_check", handed.append)
            W.check(f"graphics-login-{int(login)}", pc.home, run=slow)
            assert W.check(handed[0], pc.home) == 0
        on_seen()
    monkeypatch.setattr(W, "_tell_card", tell)
    at = int(int(row["__REALTIME_TIMESTAMP"]) / 1e6)
    assert X.check(X.INSTANCE.fullmatch(f"program-{at}-{at}"), pc.home, None, journalctl(row), systemd(), lambda _: None) == 0
    assert shown == [('"Alpha" crashed', False)]


def test_what_a_kept_notice_is_about_is_on_the_disk(pc, monkeypatch):  # noqa: F811
    """After a reset the file would be there by its name, and empty: then the next login tells the same stop of the card twice."""
    synced, real = [], os.fdatasync
    monkeypatch.setattr(os, "fdatasync", lambda fd: (synced.append(open(f"/proc/self/fd/{fd}").read()), real(fd))[1])
    monkeypatch.setattr(W, "_tell_card", lambda *_a, **_k: None)
    W.tell_or_keep(pc.home, W.Problem("game_quit", "game-1", "2026-12-24T18:00:00Z", "t", "s"), note=["start-steam-5"], card=(1.0, 2.0, "game"), name="steam-5-100")
    assert len(synced) == 1 and synced[0].startswith("check steam-5-100\ncard 1.0 2.0 game\nstart-steam-5\nlook ")


def test_a_game_that_went_with_the_desktop_and_the_card_is_one_message_at_the_login(pc, monkeypatch, tmp_path):  # noqa: F811
    """No notice could be shown then. The one about the card says to restart the PC, and the game's said to "just start the game again"."""
    stop, seen = time.time() - 600, []
    left_over(pc, monkeypatch, tmp_path, age=597, card=(stop, stop + 1, "desktop"))
    left_over(pc, monkeypatch, tmp_path, age=595)                                        # what has another reason isn't said by the card's notice
    left_over(pc, monkeypatch, tmp_path, kind="program", age=590)
    monkeypatch.setattr(W, "start_check", seen.append)
    monkeypatch.setattr(graphics, "after_a_login", lambda home, boot, tell, now, run: tell(P.Problem("graphics", "x", P.utc(stop), "t", "s"), lambda: None) or 0)
    W.check(f"graphics-login-{int(time.time())}", pc.home, tell=lambda *_: seen.append("card"))
    assert seen[1:] == ["card"] and seen[0].startswith("waiting-") and sorted(x.name.rpartition("-")[2] for x in W._kept_in(pc.home).iterdir()) == ["zed590", "zed595"]


@pytest.mark.parametrize("says", [X.STAYS_AWAY, X.KEEP_RUNNING])
def test_a_login_makes_the_advice_about_the_taskbar_old(pc, monkeypatch, says):  # noqa: F811
    """"Log out and in again" is what the person has just done, and "your open programs keep running" isn't so anymore."""
    p = P.Problem("program", P.make_id("program/desktop", time.time() - 600), P.utc(time.time() - 600), "The taskbar crashed", f"The program behind the taskbar crashed. {says}")
    P.save(p, P.user_dir(pc.home))
    with monkeypatch.context() as m:
        m.setattr(W, "_tell_card", lambda *_a, **_k: None)
        W.tell_or_keep(pc.home, p)
    assert len(list(W._kept_in(pc.home).iterdir())) == 1 and next_login(pc, monkeypatch) == [] and not list(W._kept_in(pc.home).iterdir())


def test_of_two_looks_at_the_end_of_one_game_the_later_one_is_told(pc, monkeypatch):  # noqa: F811
    """The crash was written down late, and both notices wait behind the next game: chance decided which of the two reasons the player read."""
    asks = []
    monkeypatch.setattr(W, "_tell_card", lambda p, sent, urgent, still, on_seen: asks.append((still, on_seen)))
    p = W.Problem("game_quit", "game-1", "2026-12-24T18:00:00Z", "t", "s")
    for note in (["start-steam-5"], ["start-steam-5"]):
        W.tell_or_keep(pc.home, p, note=note, name="steam-5-100")
    assert [still() for still, _ in asks] == [False, True] and len(list(W._kept_in(pc.home).iterdir())) == 1
    asks[1][1]()
    assert not list(W._kept_in(pc.home).iterdir())


def test_notices_that_were_switched_off_while_one_waits(pc, monkeypatch, capsys):  # noqa: F811
    asks = []
    monkeypatch.setattr(W, "_tell_card", lambda p, sent, urgent, still, on_seen: asks.append(still))
    W.tell_or_keep(pc.home, W.Problem("game_quit", "game-1", "2026-12-24T18:00:00Z", "t", "s"))
    assert asks[0]() and why(monkeypatch, capsys, pc, [], "--notices", "off")[0] == 0 and not asks[0]()


@pytest.mark.parametrize("hours", [20, 40, 200])
def test_a_crash_behind_the_lock_screen_of_a_pc_that_then_sleeps_for_days(firefox, monkeypatch, hours):  # noqa: F811
    desk = Desktop(firefox, monkeypatch, (0, 0), locked=[(0, hours * 3600)])
    looks, sleep = [], desk.sleep

    def asleep(seconds):
        looks.append(seconds)
        sleep(hours * 3600 - 600 if len(looks) == 60 else seconds)
    desk.sleep = asleep
    desk.now -= 9
    desk.crash()
    assert [title for _, title in desk.shown] == ["Firefox crashed"]


@pytest.mark.parametrize("own,later,says", [("That was at %s, and the driver restarted it.", 1200, "That was at %s, and the"), ("That was at %s, and the driver restarted it.", 2 * DAY, "That was on December "),
                                            ("That was on December 2 at 10:00. Play on.", 1200, "That was on December 2 at 10:00. Play"), ("It hit an error.", 1200, "That was at %s. It hit")])
def test_a_notice_that_waited_says_only_once_when_it_was(pc, monkeypatch, own, later, says):  # noqa: F811
    from tgos.dashboard import notice
    got, at = [], T0
    clock = graphics.clock(at)
    monkeypatch.setattr(notice, "show", lambda n, **_k: got.append(n.late()) or True)
    monkeypatch.setattr(W.time, "time", lambda: at + later)
    W._tell_card(P.Problem("graphics", "x", P.utc(at), "t", own.replace("%s", clock)))
    assert got[0].startswith(says.replace("%s", clock)) and got[0].count("That was") == 1


@pytest.mark.parametrize("text,later,says", [("It hit an error at %s and had to stop.", 1200, "It hit"), ("It hit an error at %s and had to stop.", 2 * DAY, "That was on December"), ("It hit an error at 25:00.", 1200, "That was at %s. It hit")])
def test_a_notice_that_names_the_time_needs_no_second_sentence_for_it_on_the_same_day(pc, monkeypatch, text, later, says):  # noqa: F811
    """After the restart of a lab PC: "That was at 23:09. It hit an error at 23:09 and had to stop." (E-819)"""
    from tgos.dashboard import notice
    got, clock = [], graphics.clock(T0)
    monkeypatch.setattr(notice, "show", lambda n, **_k: got.append(n.body) or True)
    monkeypatch.setattr(W.time, "time", lambda: T0 + later)
    W._tell_card(P.Problem("program", "x", P.utc(T0), "t", text.replace("%s", clock)), urgent=False, earlier=True)
    assert got[0].startswith(says.replace("%s", clock))


@pytest.mark.parametrize("unit,comm,told", [(KWIN, "kwin_wayland", False), (f"app-a@{HEX}.service", "a", True)])
def test_that_kwin_is_gone_is_not_among_kwins_own_last_words(pc, unit, comm, told):  # noqa: F811
    """A helper in KWin's unit writes it, and three runs in the lab had it in KWin's report. For any other program it's the reason."""
    pc.menu("a", "Alpha")
    words = "The Wayland connection broke. Did the Wayland compositor die?"
    pc.check(said(unit, words), said(unit, "double free or corruption (out)"), dump(pid=9, unit=unit, comm=comm, exe=f"/usr/bin/{comm}"), units={KWIN: ("active", 9, "")})
    text = " ".join(P.as_text(pc.saved()[0]).split())
    assert "double free" in text and (words in text) == told


@pytest.mark.parametrize("command,unit,unknown", [('"/home/a/zed.sh # %s"', False, False), ('"/home/a/zed.sh"', False, False), ('"%s"', True, False), ('"%s"', False, True), ('"mangohud %s"', False, True)],
                         ids=["launch options that start something else", "nothing of Steam's", "the journal is silent", "a new name", "a new name, with launch options"])
def test_steam_changed_its_names_only_if_nothing_else_explains_it(pc, monkeypatch, command, unit, unknown):  # noqa: F811
    pc.game("5", "Zed")
    clock = [1000.0]
    monkeypatch.setattr(W.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(L, "unit_runs", lambda name, *_: unit and name == "app-steam-app5-*.scope")
    monkeypatch.delenv("XDG_RUNTIME_DIR", raising=False)
    silent = lambda: types.SimpleNamespace(rows=lambda: [], close=lambda: None, p=object())  # noqa: E731
    pc.log.write_text("")

    def sleep(s):
        clock[0] += s
        if clock[0] < 1004:
            first = steam_lines("5", int(time.time()), 40)[0].partition(" as a tracked process")[0]
            pc.log.write_text(f"{first} as a tracked process " + command.replace("%s", "/home/a/.local/share/Steam/ubuntu12_32/reaper SteamLaunch AppId=5 -- /home/a/zed") + "\n")
    W.watch(pc.home, lambda _: None, sleep, 12, silent(), silent())
    assert W.names_mark(pc.home).exists() == unknown


@pytest.mark.parametrize("behind", [0, 60 * DAY])
def test_reports_of_both_kinds_stand_by_their_time_while_the_clock_is_behind(tmp_path, monkeypatch, behind):
    now, folder = time.time(), tmp_path / "system"
    folder.mkdir(mode=0o700)
    for days, kind in ((20, "unclean-end"), (2, "system-crash"), (9, "system-crash"), (5, "unclean-end")):
        p = P.Problem("system_crash", P.make_id(kind, now - days * DAY), P.utc(now - days * DAY), f"{days} days ago", "s")
        file = P.save(p, folder)
        os.utime(file, (now - days * DAY,) * 2)
    monkeypatch.setattr(P.time, "time", lambda: now - behind)
    assert [p.title for p in P.read_all(tmp_path, {}, folder, os.getuid())[0]] == ["2 days ago", "5 days ago", "9 days ago", "20 days ago"]
