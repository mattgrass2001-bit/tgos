"""A notice about a full memory or a graphics card that has to wait: behind the lock screen, another session, or for the next login (KI-562, KI-563, with what D-405 to D-408 say about notices that nobody saw)."""
from __future__ import annotations

import os
import types

import pytest
import test_graphics as cards
import test_why_game as games
from test_graphics import ASLEEP, BACK, BOOT, FLIPS, OLD, RM_INIT, rows
from test_why_game import CLOSED_IT, ENTRIES, KernelLines, beside_its_launcher, full, kernel_log, kill, stamp  # noqa: F401  (two are fixtures)
from test_why_game import pc as quiet  # noqa: F401  (a fixture)
from test_why_program import NOW, Desktop, by_the_clock, dump, firefox, journalctl, kernel, pc, systemd, unit_ran  # noqa: F401  (three are fixtures)

from tgos import gamelogs as L
from tgos import graphics as C
from tgos import problems as P
from tgos import whygame as W
from tgos import whyprogram as X

T0 = games.T0
BEGAN = int(NOW) - 600
FULL_LINE = "NVRM: intermapRegisterDmaMapping: Failed to insert new mapping node"
SLEPT = "the graphics card didn't wake up with the PC"


@pytest.fixture
def left(full, monkeypatch):  # noqa: F811
    """The kernel closed the game, its launcher is still open, and the screen is locked."""
    monkeypatch.setattr(L, "since_the_pc_started", lambda *_: True)
    beside_its_launcher(full, start=BEGAN)
    full.kernel = games.journal(kernel=[kill(BEGAN + 600.4, 5001)])
    return full


def look(pc, name):  # noqa: F811
    assert W.check(name, pc.home, ENTRIES, None, pc.kernel, lambda _s: None) == 0


def notices(pc):  # noqa: F811
    return sorted(x.name for x in W._kept_in(pc.home).iterdir()) if W._kept_in(pc.home).is_dir() else []


# --- the kernel closed the game ------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("closed,again,shown", [(False, False, [CLOSED_IT]), (True, False, [CLOSED_IT]), (True, True, [])], ids=["its launcher stays open", "its launcher is closed meanwhile", "it is started again"])
def test_a_game_that_the_kernel_closed_behind_the_lock_screen(left, monkeypatch, closed, again, shown):
    """Who comes back later hears of it once. Closing the launcher meanwhile brings no second notice, and who has started the game again, in another session for example, needs none."""
    desk = Desktop(left, monkeypatch, (0, 0), locked=[(0, 1500)])
    desk.now += 6

    def launcher():
        left.log.write_text("")
        beside_its_launcher(left, 1000, start=BEGAN)
        look(left, f"steam-5-{BEGAN}")
    desk.crash = lambda do: do()
    desk.later = [*([(400, {"do": launcher})] if closed else []), *([(900, {"do": lambda: beside_its_launcher(left, start=BEGAN + 1500, pid=6000)})] if again else [])]
    look(left, f"memory-{BEGAN + 600}-steam-5-{BEGAN}")
    assert [title for _, title in desk.shown] == shown and all(at >= 1500 for at, _ in desk.shown) and desk.later == []
    assert [p.title for p in P.read_all(left.home)[0]] == [CLOSED_IT] and notices(left) == []


def test_a_game_that_the_kernel_closed_before_a_logout_is_told_at_the_next_login(left, monkeypatch):
    """The session ended while the screen was locked."""
    def end(*_a, still, **_k):
        assert still()
        raise SystemExit
    with monkeypatch.context() as m, pytest.raises(SystemExit):
        m.setattr(W, "_tell_card", end)
        look(left, f"memory-{BEGAN + 600}-steam-5-{BEGAN}")
    assert len(notices(left)) == 1 and games.next_login(left, monkeypatch) == [(CLOSED_IT, True)] and games.next_login(left, monkeypatch) == []


# --- the graphics card -------------------------------------------------------------------------------------------------------------------------------------------

def at_the_end(pc, monkeypatch, *log, lasted=3000):  # noqa: F811
    """A game ends at NOW, and its session with it, before anybody saw the notice."""
    pc.game("5", "Game X")
    pc.ran("5", start=int(NOW) - lasted, lasted=lasted, code=1)

    def end(*_a, still, **_k):
        raise SystemExit
    pc.kernel = cards.kernel(*log)
    monkeypatch.setattr(L, "since_the_pc_started", lambda *_: True)
    with monkeypatch.context() as m, pytest.raises(SystemExit):
        m.setattr(W, "_tell_card", end)
        look(pc, f"steam-5-{int(NOW) - lasted}")
    return P.read_all(pc.home)[0][0]


def login(pc, monkeypatch, log, boot=BOOT, **k):  # noqa: F811
    """The titles of all notices at a login, those of the card and what was left over."""
    shown = []
    with monkeypatch.context() as m:
        m.setattr("tgos.dashboard.sources.local_boot_id", lambda: boot)
        m.setattr(W, "_tell_card", lambda p, sent=None, still=lambda: True, **_k: shown.append(p.title) if still() else None)
        handed = [f"graphics-login-{int(NOW) + 300}"]
        m.setattr(W, "start_check", handed.append)
        for name in handed:
            W.check(name, pc.home, ENTRIES, None, cards.kernel(*log, last={OLD: NOW + 100}, **k), lambda _s: None)
    return shown


@pytest.mark.parametrize("lines,at,game,card", [
    (ASLEEP, 20, SLEPT, "The graphics card didn't wake up with the PC"), ([RM_INIT, RM_INIT], 20, SLEPT, "The graphics card didn't wake up with the PC"),
    ([FLIPS["amdgpu"]] * 3, 50, "the graphics card stopped updating the screen", "The graphics card stopped updating the screen before the PC was restarted"),
    ([FULL_LINE] * 30, 25, "the graphics driver had an error", "The graphics driver had an error before the PC stopped")], ids=["amdgpu", "NVIDIA", "the screen", "NVIDIA's error"])
def test_what_the_card_did_is_told_once_at_the_next_login(quiet, monkeypatch, kernel_log, lines, at, game, card):  # noqa: F811
    """A notice about the game was left over, and the login has one of its own about the same lines of the driver."""
    step = {2: 0.1, 3: 10, 30: 0.8}[len(lines)]
    log = lambda boot: [rows([W.WOKE], NOW - at - 1, boot) if game == SLEPT else [], rows(lines, NOW - at, boot, step)]  # noqa: E731
    cards.unclean(monkeypatch, NOW + 100)
    p = at_the_end(quiet, monkeypatch, *log(BOOT), lasted=100 if lines[0] == FULL_LINE else 3000)                    # of a game that ran for long only a crash is told
    assert p.title.endswith(game) and len(notices(quiet)) == 1
    assert login(quiet, monkeypatch, log(OLD)) == [card] and notices(quiet) == []


@pytest.mark.parametrize("since,told", [([], True), ([*BACK, W.WOKE], False), (BACK, False)], ids=["it stays away", "the next sleep brought it back", "it came back by itself"])
def test_a_card_that_is_back_asks_for_no_restart_at_the_login(quiet, monkeypatch, kernel_log, since, told):  # noqa: F811
    """The notice that was left over says to restart the PC, and that is over. The person has logged in again in the same start of the PC."""
    log = [rows([*ASLEEP, W.WOKE], NOW - 20)]
    p = at_the_end(quiet, monkeypatch, *log)
    assert "Restart the PC before you play again." in p.summary
    monkeypatch.setattr(C, "after_a_login", lambda *_a: 0)                  # what the login says by itself is tried elsewhere
    now = W.time.time()
    monkeypatch.setattr(W.time, "time", lambda: now + 3600)
    assert login(quiet, monkeypatch, [*log, rows(since, NOW + 1800)]) == ([p.title] if told else []) and (notices(quiet) == []) is not told


@pytest.mark.parametrize("name", ["the game's end", "in the game", "a program"])
@pytest.mark.parametrize("back", [False, True], ids=["it stays away", "the next sleep brought it back"])
def test_a_card_that_comes_back_behind_the_lock_screen(firefox, monkeypatch, name, back):  # noqa: F811
    """The PC wakes up with a locked screen, without its card, and goes to sleep again. After the next wake-up the card works, and the person unlocks the screen: "Restart the PC" would be wrong then."""
    monkeypatch.setattr(L, "since_the_pc_started", lambda *_: True)
    monkeypatch.setattr(L, "unit_gone", lambda *_: True)
    firefox.game("5", "Game X")
    start = int(NOW) - 3000
    firefox.kernel = journalctl(*[kernel(x, NOW - 5 + i / 10) for i, x in enumerate([*ASLEEP, W.WOKE])], *([kernel(x, NOW + 600 + i / 10) for i, x in enumerate([*BACK, W.WOKE])] if back else []),
                                *([dump()] if name == "a program" else []))
    desk = Desktop(firefox, monkeypatch, (0, 0), locked=[(0, 1200)])
    desk.now += 15
    if name == "in the game":
        firefox.log.write_text("\n".join(games.steam_lines("5", start, 3000)[:2]) + "\n")
        look(firefox, f"graphics-now-{int(NOW) - 5}-steam-5-{start}")
    elif name == "a program":
        assert X.check(X.INSTANCE.fullmatch(f"program-{int(NOW + 1)}-{int(NOW + 1)}"), firefox.home, None, firefox.kernel, systemd(), lambda _s: None) == 0
    else:
        firefox.ran("5", start=start, lasted=3000, code=1)
        look(firefox, f"steam-5-{start}")
    (p,) = P.read_all(firefox.home)[0]
    assert "didn't wake up with the PC" in p.title and [title for _, title in desk.shown] == ([] if back else [p.title]) and all(at >= 1200 for at, _ in desk.shown)
    assert bool(C.told(firefox.home)) is not back


def test_a_card_that_nobody_was_told_of_behind_the_lock_screen_is_told_after_the_restart(quiet, monkeypatch, kernel_log):  # noqa: F811
    """The notice in the game waits until somebody sees the desktop. The person restarts the PC before that."""
    monkeypatch.setattr(L, "since_the_pc_started", lambda *_: True)
    quiet.game("5", "Game X")
    quiet.log.write_text("\n".join(games.steam_lines("5", int(NOW) - 3000, 3000)[:2]) + "\n")
    quiet.kernel = cards.kernel(rows([*ASLEEP, W.WOKE], NOW))
    desk = Desktop(quiet, monkeypatch, (0, 0), locked=[(0, 10**6)])
    desk.now += 15

    def off():
        raise SystemExit
    desk.crash, desk.later = lambda do: do(), [(90, {"do": off})]
    with pytest.raises(SystemExit):
        look(quiet, f"graphics-now-{int(NOW)}-steam-5-{int(NOW) - 3000}")
    assert C.told(quiet.home) == [] and desk.shown == []
    assert login(quiet, monkeypatch, [rows([*ASLEEP, W.WOKE], NOW, OLD)]) == ["The graphics card didn't wake up with the PC"]


@pytest.mark.parametrize("lines,told", [([RM_INIT, RM_INIT], True), ([cards.WEDGED], True), (ASLEEP, False)], ids=["NVIDIA", "i915", "amdgpu"])
def test_a_program_that_crashes_with_a_card_that_the_watcher_does_not_tell(firefox, monkeypatch, lines, told):  # noqa: F811
    """While a game runs, the watcher tells what happens to the card, and a program that crashes with it says nothing. NVIDIA's and i915's own lines about a card that can't be started mean nothing to the watcher."""
    monkeypatch.setattr(L, "unit_gone", lambda *_: False)
    monkeypatch.setattr(L, "since_the_pc_started", lambda *_: True)
    firefox.game("5", "Game X")
    firefox.log.write_text("\n".join(games.steam_lines("5", int(NOW) - 5000, 5)[:2]) + "\n")
    got = firefox.check(*[kernel(x, NOW - 5 + i / 10) for i, x in enumerate([W.WOKE, *lines])], dump())
    assert [p.title for p in got] == (["Firefox crashed: the graphics card didn't wake up with the PC"] if told else [])
    assert any(C.begins(x) for x in lines) is not told


@pytest.mark.parametrize("lines,woke,says", [(ASLEEP, True, "The graphics card hadn't woken up, and the driver couldn't restart it. Restart the PC before you play again."),
                                             ([FLIPS["amdgpu"]] * 3, False, "so just start the game again. If it keeps happening, restart the PC.")], ids=["it didn't wake up", "its screen had stopped"])
def test_the_desktop_that_crashed_with_the_card(firefox, by_the_clock, lines, woke, says):  # noqa: F811
    """The notice about the game said that the card had stopped responding, whatever it had done."""
    firefox.game("5", "Zed")
    start, kwin = int(NOW) - 3000, X.DESKTOP["kwin_wayland"]
    firefox.ran("5", start=start, lasted=3001, code=1)
    log = [dump(pid=9, unit=kwin, comm="kwin_wayland", exe="/usr/bin/kwin_wayland"), *unit_ran(start, NOW + 1), *[kernel(x, NOW - 28 + 10 * i) for i, x in enumerate(lines)], *([kernel(W.WOKE, NOW - 29)] if woke else [])]
    by_the_clock(log, (8, f"program-{int(NOW + 1)}-{int(NOW + 1)}"), (9, f"steam-5-{start}"), units={unit: ("active", 5, "") for unit in X.DESKTOP.values()})
    (p,) = firefox.saved()
    assert p.title.endswith("the desktop crashed") and p.summary.endswith(says) and "stopped responding" not in P.as_text(p) and len(p.summary) + 20 <= W.LONGEST_BODY
