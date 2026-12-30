"""No arrow of the mouse over a game that is played with a controller.

Many games keep the arrow on the screen, or never say that they want none, and then it stays where the mouse was left. KWin can hide it: its effect "Hide Cursor" does that some seconds after the mouse was
last moved, and shows it again at the next movement (/etc/xdg/kwinrc has the seconds, packaging/console/install.sh). KWin gets the effect at the first press of a controller in console mode, and it goes with
console mode. So somebody who plays with mouse and keyboard only never has it, and neither has the desktop.

Nothing of this is in a game, and nothing moves the mouse. An arrow that a game draws into its own picture stays: KWin doesn't know of it. The effect draws nothing, so a game's picture still goes to the
screen as it is.

Whoever has switched the effect on in the settings keeps it as it is.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

EFFECT = "hidecursor"
KWIN = "org.kde.KWin", "/Effects", "org.kde.kwin.Effects"


class Arrow:
    """ASK(member, answered) asks KWin's part for effects about ours; ANSWERED hears yes or no, or nothing at all when KWin is gone. NOTE keeps which KWin has it from us: when this program is killed, the next one
    takes it away."""

    def __init__(self, ask, note: Path):
        self.ask, self.note = ask, note
        self.kwin = ""                          # its own name on the bus: another one after a crash, and that one has no effect of ours
        self.ours = self.asked = False

    def kwin_is(self, name: str) -> None:
        self.kwin, self.asked = name, False
        try:
            self.ours = bool(name) and self.note.read_text(errors="replace") == name
        except OSError:
            self.ours = False

    def used(self) -> None:
        """Somebody has pressed something on a controller. Only the first time counts."""
        if self.kwin and not self.asked and not self.ours:
            self.asked = True
            self.ask("isEffectLoaded", self.there)

    def there(self, is_: bool) -> None:
        if is_ or self.ours or not self.kwin:
            return
        self.ours = True
        self.keep(self.kwin)
        self.ask("loadEffect", lambda loaded: loaded or print(f"pointer: KWin has not loaded {EFFECT}", file=sys.stderr, flush=True))

    def end(self) -> bool:
        """True: there was something to take away."""
        was, self.ours, self.kwin = self.ours, False, ""
        if was:
            self.ask("unloadEffect", lambda _: None)
            self.keep("")
        return was

    def keep(self, name: str) -> None:
        try:
            if name:
                self.note.write_text(name)
            else:
                self.note.unlink(missing_ok=True)
        except OSError as e:
            print(f"pointer: {e}", file=sys.stderr, flush=True)


def serve(bus):
    """What has to be called at each press of a controller, and what at the end."""
    from gi.repository import Gio, GLib

    def ask(member, answered):
        def said(source, result):
            try:
                value = source.call_finish(result)
            except GLib.Error as e:
                print(f"pointer: {member}: {e.message}", file=sys.stderr, flush=True)
            else:
                answered(bool(value and value.n_children() and value.unpack()[0]))
        bus.call(*KWIN, member, GLib.Variant("(s)", (EFFECT,)), None, Gio.DBusCallFlags.NO_AUTO_START, 5000, None, said)

    arrow = Arrow(ask, Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "tgos-console-pointer")
    Gio.bus_watch_name_on_connection(bus, KWIN[0], Gio.BusNameWatcherFlags.NONE, lambda _bus, _name, owner: arrow.kwin_is(owner), lambda *_: arrow.kwin_is(""))

    def end():
        if arrow.end():
            bus.flush_sync(None)                # this program is gone in a moment, and what it says last with it
    return arrow.used, end
