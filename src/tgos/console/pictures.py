"""How many pictures a second the window in front hands to the screen, for the performance overlay (Meter.qml).

KWin counts them. It tells its scripts when a window has handed over a new picture, and pictures.js, a script of ours, adds them up. So nothing of ours is in a game: no layer, no library, no file
of it is opened, and it runs the same with the overlay as without. KWin has the script only while the overlay is over a game. It is loaded for that and taken away again here.

What it says once a second goes to the name NAME on the session bus. No file of the bus belongs to that name, so a script that is left over, because this program was killed, starts nothing. It hears
no answer then and stops counting.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

NAME, PATH, FACE = "org.tgos.ConsolePictures", "/org/tgos/Pictures", "org.tgos.Pictures1"
SCRIPT = Path("/usr/share/tgos/console/pictures.js")
KWIN = "org.kde.KWin", "/Scripting", "org.kde.kwin.Scripting"
LONGEST = 200                   # letters in what the script says
MOST = 10**6
ABOUT = """<node><interface name="org.tgos.Pictures1">
<method name="Count"><arg name="on" type="b" direction="in"/></method>
<method name="Say"><arg name="what" type="s" direction="in"/></method>
<signal name="Came"><arg name="rate" type="u"/><arg name="longest" type="u"/></signal>
</interface></node>"""


def means(said: str) -> tuple[int, int] | None:
    """What the script says: how many pictures came in how many milliseconds, and the longest wait for one. As pictures a second, and milliseconds."""
    try:
        if len(said) > LONGEST or not isinstance(value := json.loads(said), dict):
            return None
        pictures, ms, longest = (int(value[key]) for key in ("pictures", "ms", "longest"))
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return None
    if not (0 <= pictures <= MOST and 0 < ms <= MOST and 0 <= longest):
        return None
    return min(MOST, round(pictures * 1000 / ms)), min(MOST, longest)


class Script:
    """Our script in KWin. CALL(member, form, values) asks KWin's part for scripts something, one after the other, and waits for no answer."""

    def __init__(self, call, file: Path = SCRIPT, who: int | None = None):
        self.call, self.file, self.who = call, file, os.getpid() if who is None else who
        self.name, self.times = "", 0

    def count(self, on: bool) -> None:
        """Again while it counts already: a new one in its place, because KWin may have started anew, and the old one with it."""
        if self.name:
            self.call("unloadScript", "(s)", (self.name,))
            self.name = ""
        if on:
            self.times += 1
            self.name = f"tgos-pictures-{self.who}-{self.times}"        # KWin takes a while to put the last one away, and loads none with the same name until then
            self.call("loadScript", "(ss)", (str(self.file), self.name))
            self.call("start", None, ())                          # all that don't run yet. By its number KWin may mix it up with the one that is being put away


def serve(bus, known=lambda who: None):
    """Counts when the screens ask for it, and tells them. KNOWN hears who asks. It returns what has to be called at the end."""
    from gi.repository import Gio, GLib

    def call(member, form, values):
        def said(source, result):
            try:
                source.call_finish(result)
            except GLib.Error as e:
                print(f"pictures: {member}: {e.message}", file=sys.stderr, flush=True)
        bus.call(*KWIN, member, GLib.Variant(form, values) if form else None, None, Gio.DBusCallFlags.NO_AUTO_START, 5000, None, said)

    script = Script(call)

    def asked(_bus, sender, _path, _face, method, values, answer):
        if method == "Count":
            known(sender)
            script.count(values.unpack()[0])
        elif script.name and (is_ := means(values.unpack()[0])):
            bus.emit_signal(None, PATH, FACE, "Came", GLib.Variant("(uu)", is_))
        answer.return_value(None)

    def end():
        if script.name:
            script.count(False)
            bus.flush_sync(None)                # this program is gone in a moment, and what it says last with it

    bus.register_object_with_closures2(PATH, Gio.DBusNodeInfo.new_for_xml(ABOUT).interfaces[0], asked, None, None)
    Gio.bus_own_name_on_connection(bus, NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE, None, None)
    return end
