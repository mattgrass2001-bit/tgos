"""The console mode's other half, on the session bus: it reads the controllers (pad.py) and answers what the screens ask (facts.py). The bus starts it when the
screens ask for the first time, and it ends when they are gone. It is a process of its own so that no answer can hold up a frame.
"""
from __future__ import annotations

import json
import os
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from . import facts, pad

NAME, PATH, FACE = "org.tgos.ConsoleService", "/org/tgos/ConsoleService", "org.tgos.Console1"
LONGEST = 4096
ABOUT = """<node><interface name="org.tgos.Console1">
<method name="Ask"><arg name="what" type="s" direction="in"/><arg name="with" type="s" direction="in"/><arg name="answer" type="s" direction="out"/></method>
<method name="Show"/>
<signal name="Wanted"/>
</interface></node>"""


def reply(what: str, given: str) -> str:
    try:
        value = json.loads(given) if given and len(given) <= LONGEST else {}
    except ValueError:
        value = None
    said = facts.answer(what, value) if isinstance(value, dict) else {"error": "not a dictionary"}
    if "error" in said:                         # the screens only say that it didn't work; the journal says why
        print(f"{what[:20]!r}: {said['error']}", file=sys.stderr, flush=True)
    return json.dumps(said)


def main() -> int:
    from gi.repository import Gio, GLib

    bus, loop = Gio.bus_get_sync(Gio.BusType.SESSION, None), GLib.MainLoop()
    workers = ThreadPoolExecutor(3)
    askers: dict[str, int] = {}                 # who asked -> the number of the watch that says when they are gone

    def gone(_bus, name):
        Gio.bus_unwatch_name(askers.pop(name, 0))
        if not askers:                          # the screens have ended, or crashed
            threading.Thread(target=lambda: (facts.PICTURE.restore(), GLib.idle_add(over)), daemon=True).start()

    def over(tries=30):                         # a picture that nobody has confirmed goes back first, also when its TV is off for a moment
        if askers:
            return False
        if facts.PICTURE.back and tries:
            GLib.timeout_add_seconds(2, over, tries - 1)
        else:
            loop.quit()
        return False

    def known(who):
        if who not in askers:
            askers[who] = Gio.bus_watch_name_on_connection(bus, who, Gio.BusNameWatcherFlags.NONE, None, gone)

    def call(_bus, sender, _path, _face, method, values, answer):
        if method == "Show":                    # a second start of console mode
            bus.emit_signal(None, PATH, FACE, "Wanted", None)
            answer.return_value(None)
            return
        known(sender)
        done = workers.submit(reply, *values.unpack())
        done.add_done_callback(lambda f: GLib.idle_add(lambda: answer.return_value(GLib.Variant("(s)", (f.result(),))) and False))

    bus.register_object_with_closures2(PATH, Gio.DBusNodeInfo.new_for_xml(ABOUT).interfaces[0], call, None, None)
    try:
        pad.serve(bus, known)
    except Exception as e:  # noqa: BLE001 - without the controllers there is still a keyboard, and the settings still answer
        print(f"no controllers: {type(e).__name__}: {e}", file=sys.stderr)
    GLib.timeout_add_seconds(30, lambda: not askers and loop.quit() or False)       # started by something that is not our screens
    Gio.bus_own_name_on_connection(bus, NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE, None, lambda *_: (print(f"another program has the name {NAME}", file=sys.stderr, flush=True), loop.quit()))
    loop.run()
    sys.stdout.flush()
    os._exit(0)                                 # now, and the name with it: a question that is still being answered would keep both, and the next console mode would ask in vain


if __name__ == "__main__":
    sys.exit(main())
