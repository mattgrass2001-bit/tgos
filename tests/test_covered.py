"""src/tgos/dashboard/covered.py: does a program fill the screen with the notices, although the person works on another one? With stand-ins for the answers of KWin and Plasma, in the shape that the image's
own Plasma 6.8.4 gave them; and how tgos.dashboard.notice asks."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import types

import pytest

from test_audit2_updates import needs_node
from test_login_notice import fakes
from tgos.dashboard import covered, notice

LEFT, RIGHT = (0, 0, 1920, 1080), (1920, 0, 2560, 1440)
TWO, OTHER = "0e3f", "77aa"                                                  # virtual desktops


def window(screen=LEFT, *, full=True, layer=5, minimized=False, desktops=(TWO,), activities=("a1",)) -> dict:
    x, y, w, h = map(float, screen)
    return {"fullscreen": full, "layer": layer, "minimized": minimized, "x": x, "y": y, "width": w, "height": h, "desktops": list(desktops), "activities": list(activities), "caption": "x"}


GAME, CHAT = window(), window((2100, 200, 800, 600), full=False, layer=2)


class Desk:
    """KWin and Plasma: ASK(service, path, interface, method, *texts)."""
    def __init__(self, *windows, bar=LEFT, peek=False, fails=""):
        self.windows, self.bar, self.peek, self.fails, self.asked = {f"{{id-{i}}}": w for i, w in enumerate(windows)}, bar, peek, fails, []

    def __call__(self, service, path, interface, method, *texts):
        self.asked.append(method if method != "Get" else texts[1])
        if self.fails == self.asked[-1]:
            raise RuntimeError("org.freedesktop.DBus.Error.NoReply")
        match service, path, interface, method, *texts:
            case "org.kde.KWin", "/WindowsRunner", "org.kde.krunner1", "Match", "":
                rows = [f"0_{u}" for u in self.windows]
                return [*rows, f"8_{TWO}", *rows]                                                                            # once more for each virtual desktop
            case "org.kde.KWin", "/KWin", "org.kde.KWin", "getWindowInfo", uuid:
                return self.windows[uuid]
            case "org.kde.KWin", "/KWin", "org.freedesktop.DBus.Properties", "Get", "org.kde.KWin", "showingDesktop":
                return self.peek
            case "org.kde.KWin", "/VirtualDesktopManager", "org.freedesktop.DBus.Properties", "Get", "org.kde.KWin.VirtualDesktopManager", "current":
                return TWO
            case "org.kde.plasmashell", "/PlasmaShell", "org.kde.PlasmaShell", "evaluateScript", covered.WHERE:
                x, y, w, h = self.bar or (0, 0, 0, 0)
                return json.dumps([{"x": x, "y": y, "left": x, "top": y, "right": x + w, "bottom": y + h} if self.bar else None, "a1"])
        raise AssertionError((service, path, interface, method, *texts))


@pytest.mark.parametrize("desk, says", [
    (Desk(), False), (Desk(CHAT), False), (Desk(GAME, CHAT), True), (Desk(CHAT, GAME), True), (Desk(window(layer=2), CHAT), False), (Desk(window(RIGHT)), False), (Desk(window(RIGHT), bar=RIGHT), True),
    (Desk(window(minimized=True)), False), (Desk(window(desktops=(OTHER,))), False), (Desk(window(desktops=())), True), (Desk(window(activities=("a2",))), False), (Desk(window(activities=())), True),
    (Desk(window(desktops=(OTHER,)), window(RIGHT), GAME), True), (Desk(GAME, peek=True), False), (Desk(GAME, bar=None), False),
    *((Desk(GAME, fails=x), False) for x in ("Match", "getWindowInfo", "evaluateScript", "current"))], ids=[
    "no window", "no full screen", "a game, and a chat on the other screen", "in the other order", "a window of the same screen is in front of the game", "a film on the screen without the taskbar",
    "the taskbar is there", "minimized", "on another virtual desktop", "on all of them", "in another activity", "in all of them", "the third of three", "the desktop is shown", "no taskbar",
    "KWin gives no windows", "a window that is gone", "Plasma does not answer", "no virtual desktops"])
def test_whether_a_full_screen_lies_over_the_notices(desk, says, capsys):
    assert covered.covered(desk) is says
    assert (desk.fails != "" or desk.bar is None) is ("the desktop didn't say" in capsys.readouterr().err)                       # a new Plasma that answers otherwise doesn't stay unnoticed


@needs_node
@pytest.mark.parametrize("panels, screen", [
    ([("bottom", 0, "systemtray")], 0), ([("bottom", 0, ""), ("top", 1, "systemtray")], 1), ([("bottom", 1, "notifications"), ("bottom", 0, "systemtray")], 0), ([("bottom", 0, "systemtray"), ("bottom", 1, "systemtray")], 0),
    ([("left", 0, "systemtray"), ("bottom", 1, "systemtray")], 1), ([("top", 0, "systemtray"), ("bottom", 1, "systemtray")], 0), ([("bottom", -1, "systemtray"), ("left", 1, "systemtray")], 1), ([("bottom", 0, "")], None), ([], None)])
def test_the_question_to_plasma_finds_the_taskbar_that_shows_the_notices(panels, screen):
    """WHERE, run with stand-ins for Plasma's own words. Where two taskbars are as good, Plasma takes the first one."""
    stage = """const panels = () => JSON.parse(process.argv[1]).map(([location, screen, has]) => ({location, screen, widgets: n => "org.kde.plasma." + has === n ? [{}] : []}));
    const screenGeometry = n => ({left: n * 1000}), currentActivity = () => "a1", print = console.log;"""
    p = subprocess.run([shutil.which("node"), "-e", stage + covered.WHERE, json.dumps(panels)], capture_output=True, text=True, timeout=30)
    assert (json.loads(p.stdout), p.stderr) == ([None if screen is None else {"left": screen * 1000}, "a1"], "")


@pytest.mark.parametrize("desk, code", [(Desk(GAME, CHAT), 0), (Desk(CHAT), 1), (Desk(GAME, fails="Match"), 1)], ids=["yes", "no", "no answer"])
def test_the_file_by_itself_answers_with_its_exit_status(desk, code, monkeypatch):
    monkeypatch.setitem(sys.modules, "gi", types.ModuleType("gi"))
    monkeypatch.setitem(sys.modules, "gi.repository", types.SimpleNamespace(Gio=types.SimpleNamespace(BusType=types.SimpleNamespace(SESSION=2), bus_get_sync=lambda kind, _c: {2: "the bus"}[kind]), GLib="GLib"))
    monkeypatch.setattr(covered, "asker", lambda bus, _gio, glib: {("the bus", "GLib"): desk}[bus, glib])
    assert covered.main() == code


def test_plasma_is_not_asked_when_no_window_fills_a_screen():
    desk = Desk(CHAT, window(full=False, layer=5))
    assert not covered.covered(desk) and desk.asked == ["Match", "getWindowInfo", "getWindowInfo"]          # each window once


# --- tgos.dashboard.notice asks --------------------------------------------------------------------------------------------------------------

class NotRead:
    """The pictures of the windows: KWin sends them along."""
    def __getattr__(self, name):
        raise AssertionError(name)


class Clock:
    def __init__(self):
        self.now = 1000.0

    def sleep(self, seconds):
        self.now += seconds


def shown(desk, clock, on_sleep=lambda: None, urgent=False, **looks):
    """What notice.show() did with a desktop like this: how long it waited."""
    gi, sent = fakes(), []
    gi[1].bus.desk = lambda *question: [(x, "title", "icon", 10, .8, NotRead()) for x in desk(*question)] if question[3] == "Match" else desk(*question)
    for k, v in looks.items():
        setattr(gi[1].bus, k, v)
    assert notice.show(notice.LoginNotice("t", "b", urgent=urgent), gi, on_sent=lambda: sent.append(clock.now - 1000), sleep=lambda s: (clock.sleep(s), on_sleep()), clock=lambda: clock.now)
    assert [c[3] for c in gi[1].bus.calls] == ["Notify"]
    return sent


def test_a_notice_waits_while_a_game_fills_the_screen_with_the_notices_and_the_person_works_on_another():
    """The desktop says that nothing is held back; the notice appeared behind the game, and counted as told."""
    desk, clock = Desk(GAME, CHAT), Clock()

    def over():
        if clock.now >= 1600:
            desk.windows = {"{id-1}": CHAT}
    (after,) = shown(desk, clock, over)
    assert 600 <= after <= 600 + covered.AGAIN + 3 * notice.LOOK
    assert desk.asked.count("Match") <= 600 / covered.AGAIN + 3                                          # a game is running: KWin is not asked at every look


def test_a_game_that_stays_there_all_evening_has_not_seen_the_notice():
    desk, clock = Desk(GAME, CHAT), Clock()
    assert shown(desk, clock) == [] and clock.now == 1000 + notice.HELD


def test_an_urgent_notice_does_not_ask():
    desk = Desk(GAME, CHAT)
    assert shown(desk, Clock(), urgent=True) == [0] and desk.asked == []


@pytest.mark.parametrize("looks", [{"full": [True] * 20}, {"locked": [True] * 20}, {"away": [True] * 20}], ids=["the game is in front", "the screen is locked", "another person's session"])
def test_kwin_is_not_asked_while_the_notice_waits_for_another_reason(looks):
    desk, clock = Desk(CHAT), Clock()
    assert shown(desk, clock, lambda: None if clock.now >= 1040 else (_ for _ in ()).throw(AssertionError("asked")) if desk.asked else None, **looks) == [42]
    assert desk.asked.count("Match") == 2


def test_from_the_game_to_the_chat_and_back_kwin_is_asked_now_and_then_only():
    desk, clock = Desk(GAME, CHAT), Clock()
    shown(desk, clock, lambda: desk.windows.clear() if clock.now > 1300 else None, full=[x for _ in range(75) for x in (True, False)])
    assert desk.asked.count("Match") <= 300 / covered.AGAIN + 3
