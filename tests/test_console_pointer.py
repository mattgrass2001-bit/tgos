"""No arrow of the mouse over a game that is played with a controller (src/tgos/console/pointer.py): when KWin gets its effect for that, and when it goes."""
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from consolebus import Bus
from tgos.console import facts, pad, pointer, service

REPO = Path(__file__).resolve().parents[1]
EFFECT = pointer.EFFECT
LOADED, HAD, GONE = ("loadEffect", EFFECT), ("isEffectLoaded", EFFECT), ("unloadEffect", EFFECT)


class Ended(BaseException):
    pass


@pytest.fixture
def serving(monkeypatch, tmp_path):
    """service.main() on a made-up bus (consolebus.py) with a KWin on it. Its controllers are the list that it gives back: each entry is a function that presses something."""
    def end(code):
        raise Ended(code)
    pressed = []
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    monkeypatch.setattr(service.os, "_exit", end)
    monkeypatch.setattr(service.pad, "serve", lambda bus, known, used: pressed.append(used))
    monkeypatch.setattr(facts, "PICTURE", facts.Picture(ask=lambda: "", tell=None))
    monkeypatch.setitem(facts.ANSWERS, "quick", lambda v: {})

    def main(plan, effects=()):
        bus = Bus(monkeypatch)
        bus.kwin_is, bus.effects = ":1.5", set(effects)
        bus.at(1, bus.call, ":1.7", service.PATH, "Ask", "quick", "{}")
        bus.at(60, bus.leaves, ":1.7")
        plan(bus, lambda second: bus.at(second, lambda: pressed[-1]()))
        with pytest.raises(Ended, match="0"):
            service.main()
        return bus
    return main


def test_kwin_hides_the_arrow_from_the_first_press_to_the_end_of_console_mode(serving, tmp_path):
    during = []

    def plan(bus, press):
        bus.at(2, lambda: during.append(set(bus.effects)))
        for second in (3, 4, 5, 30):
            press(second)
        bus.at(40, lambda: during.append(set(bus.effects)))
    bus = serving(plan)
    assert during == [set(), {EFFECT}] and bus.effects == set()
    assert bus.kwin == [HAD, LOADED, GONE, "sent"], "each of them has KWin draw the whole screen once more"
    assert not list(tmp_path.glob("tgos-console-pointer"))


def test_somebody_with_mouse_and_keyboard_never_gets_it(serving):
    assert serving(lambda bus, press: None).kwin == []


def test_whoever_has_switched_it_on_for_the_desktop_keeps_it(serving):
    bus = serving(lambda bus, press: (press(3), press(9)), effects=[EFFECT])
    assert bus.kwin == [HAD] and bus.effects == {EFFECT}


def test_a_kwin_that_starts_anew_gets_it_at_the_next_press(serving):
    seen = []

    def plan(bus, press):
        press(3)
        bus.at(10, bus.kwin_starts_anew, ":1.90")
        press(12)
        bus.at(20, lambda: seen.append(set(bus.effects)))
    bus = serving(plan)
    assert seen == [{EFFECT}] and bus.effects == set() and bus.kwin == [HAD, LOADED, HAD, LOADED, GONE, "sent"]


def test_the_effect_of_a_service_that_was_killed_goes_with_the_next_one(serving, tmp_path):
    (tmp_path / "tgos-console-pointer").write_text(":1.5")
    bus = serving(lambda bus, press: press(3), effects=[EFFECT])
    assert bus.effects == set() and bus.kwin == [GONE, "sent"] and not (tmp_path / "tgos-console-pointer").exists()


def test_a_note_about_a_kwin_that_is_gone_counts_for_nothing(serving, tmp_path):
    """The one that runs now may have the effect from its person."""
    (tmp_path / "tgos-console-pointer").write_text(":1.4")
    bus = serving(lambda bus, press: press(3), effects=[EFFECT])
    assert bus.effects == {EFFECT} and bus.kwin == [HAD]


def test_a_kwin_that_does_not_load_it_is_named_in_the_journal(tmp_path, capsys):
    arrow = pointer.Arrow(lambda member, answered: answered(False), tmp_path / "note")
    arrow.kwin_is(":1.5")
    arrow.used()
    assert "KWin has not loaded hidecursor" in capsys.readouterr().err


def test_a_folder_that_takes_no_note_stops_nothing(tmp_path, capsys):
    asked = []
    arrow = pointer.Arrow(lambda member, answered: (asked.append(member), answered(member == "loadEffect")), tmp_path / "gone/note")
    arrow.kwin_is(":1.5")
    arrow.used()
    assert arrow.end() and asked == ["isEffectLoaded", "loadEffect", "unloadEffect"] and "pointer:" in capsys.readouterr().err


@pytest.mark.parametrize("what, counts", [(("go", 1, 0), True), (("press", True), True), (("key", "center"), True), (("key", "drop"), False), (("kind", "xbox"), False), (("battery", 50), False), (("here", True), False)])
def test_only_a_press_is_one(monkeypatch, what, counts):
    """That a controller is there says nothing about who uses it. A game's own presses never come this far (pad.py)."""
    used, told = [], []

    class Pads:
        locked, mode, pads, last, kind, center, ours = False, "center", {}, "", "", True, set()

        def __init__(self, _watcher, tell, *_a, **_k):
            told.append(tell)
        lock = own = listen = lambda self, _: None
        scan = held = quiet = lambda self: None
        here = grasp = alone_ = lambda self: False
        wait = lambda self: None
        battery = lambda self: -1
    monkeypatch.setattr(pad, "Pads", Pads)
    monkeypatch.setattr(pad.own, "alarm", lambda _: None)
    monkeypatch.setattr(pad, "helper", lambda _: type("Helper", (), {"Watcher": lambda **_: None}))
    pad.serve(Bus(monkeypatch), lambda who: None, lambda: used.append(1))
    told[0](*what)
    assert bool(used) is counts


def test_the_seconds_are_in_the_settings_that_every_account_starts_from(tmp_path):
    """And they are there once, also when the image is built from one that has them, and beside what the look writes into the same file."""
    text = (REPO / "packaging/console/install.sh").read_text()
    part = text[text.index('kwinrc="$DESTDIR'):text.index("put 0755 launcher.py.in /usr/bin/tgos-console")]
    for _ in range(2):
        assert subprocess.run(["bash", "-euo", "pipefail", "-c", part], env=os.environ | {"DESTDIR": str(tmp_path)}).returncode == 0
    is_ = (tmp_path / "etc/xdg/kwinrc").read_text()
    assert is_ == "\n[Effect-hidecursor]\nInactivityDuration=3\nHideOnTyping=false\n"
    look = (REPO / "packaging/look/install.sh").read_text()
    put = re.search(r"^def put\(.*?(?=^def )", look, re.M | re.S)[0]
    code = f"import re, sys\nfrom pathlib import Path\nroot, written = Path(sys.argv[1]), []\n{put}\nput('etc/xdg/kwinrc', 'Plugins', {{'shakecursorEnabled': 'false'}})\n"
    subprocess.run([sys.executable, "-c", code, str(tmp_path)], check=True)
    assert (tmp_path / "etc/xdg/kwinrc").read_text().split("\n\n") == [is_.rstrip("\n"), "[Plugins]\nshakecursorEnabled=false\n"]
