"""The console mode's other half, on the session bus: it reads the controllers (pad.py), has the pictures of a game counted (pictures.py) and the mouse's arrow hidden for whoever plays with a controller (pointer.py), and
answers what the screens ask (facts.py). The bus starts it when the screens ask for the first time, and it ends when they are gone. It is a process of its own so that no answer can hold up a frame.

At its start it goes back to the old picture when the last one ended before anybody said that the new one can be seen (facts.Picture). Then it can also be the next sign-in that starts it.
"""
from __future__ import annotations

import json
import os
import signal
import sys
import threading
from concurrent.futures import ThreadPoolExecutor

from . import facts, pad, pictures, pointer, tray

NAME, PATH, FACE = "org.tgos.ConsoleService", "/org/tgos/ConsoleService", "org.tgos.Console1"
LONGEST = 4096
READING = ("games", "updates", "security", "tray", "alone", "desktop")      # what can take long, because a disk, a server or another program does. It keeps nothing else waiting, and there is one of each at a time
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
    workers, readers = ThreadPoolExecutor(3), ThreadPoolExecutor(len(READING))
    reading = {}                                # what of READING is being answered; whoever asks for it meanwhile hears the same answer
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

    def stopped(*_):                            # the session ends, or somebody stops the service. What doesn't go back now does at the next start
        threading.Thread(target=lambda: (facts.PICTURE.restore(), GLib.idle_add(loop.quit)), daemon=True).start()

    def known(who):
        if who not in askers:
            askers[who] = Gio.bus_watch_name_on_connection(bus, who, Gio.BusNameWatcherFlags.NONE, None, gone)

    def call(_bus, sender, _path, _face, method, values, answer):
        if method == "Show":                    # a second start of console mode
            bus.emit_signal(None, PATH, FACE, "Wanted", None)
            answer.return_value(None)
            return
        known(sender)
        what, given = values.unpack()
        if what not in READING:
            done = workers.submit(reply, what, given)
        elif not (done := reading.get(what)) or done.done():
            done = reading[what] = readers.submit(reply, what, given)
        done.add_done_callback(lambda f: GLib.idle_add(lambda: answer.return_value(GLib.Variant("(s)", (f.result(),))) and False))

    bus.register_object_with_closures2(PATH, Gio.DBusNodeInfo.new_for_xml(ABOUT).interfaces[0], call, None, None)
    tray.shows(bus, os.getpid())
    used, shown = pointer.serve(bus)
    ends = [shown]
    for what, serve in {"controllers": lambda: pad.serve(bus, known, used), "count of the pictures": lambda: pictures.serve(bus, known)}.items():
        try:
            ends.append(serve() or (lambda: None))
        except Exception as e:  # noqa: BLE001 - without the controllers there is still a keyboard, and the settings still answer
            print(f"no {what}: {type(e).__name__}: {e}", file=sys.stderr)
    GLib.timeout_add_seconds(30, over)          # started by something that is not our screens
    signal.signal(signal.SIGTERM, stopped)
    Gio.bus_own_name_on_connection(bus, NAME, Gio.BusNameOwnerFlags.DO_NOT_QUEUE, lambda *_: facts.PICTURE.recover(), lambda *_: (print(f"another program has the name {NAME}", file=sys.stderr, flush=True), loop.quit()))
    loop.run()
    signal.signal(signal.SIGTERM, signal.SIG_DFL)
    for end in ends:
        end()
    sys.stdout.flush()
    os._exit(0)                                 # now, and the name with it: a question that is still being answered would keep both, and the next console mode would ask in vain


if __name__ == "__main__":
    sys.exit(main())
