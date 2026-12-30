"""The session bus and GLib's main loop for the tests of console mode's service, fifty times as fast as real ones and without GLib: `gi` is not there where the unit tests run.

Its clock counts only the time that the loop waits. What a test or the program does in between takes no time, so nothing is late on a slow machine or in a large process."""
import itertools
import os
import queue
import select
import sys
import threading
import time
import weakref
from types import ModuleType, SimpleNamespace

FAST = 50


class Error(Exception):
    message = "no such name"


class Variant:
    def __init__(self, form, values):
        self.form, self.values = form, values

    def unpack(self):
        return self.values


class Answer(Variant):
    def __init__(self, values):
        super().__init__("", values)

    def n_children(self):
        return len(self.values)


class Monitor:
    def connect(self, what, fn):
        setattr(self, what, fn)


class Bus:
    """`at(seconds, fn)` plans what happens from outside while the program's main loop runs."""

    def __init__(self, monkeypatch, lock=False):
        self.lock, self.names, self.said, self.objects, self.subscribed, self.watches, self.monitors = lock, set(), [], {}, [], {}, []      # lock: None: nobody says whether the screen is locked
        self.taken, self.ended, self.asked = False, False, 0
        self.kwin, self.kwin_is, self.effects = [], "", set()           # what KWin was asked for, its own name on the bus ("": it isn't there), and the effects it has
        self.numbers, self.timers, self.files, self.idle = itertools.count(1), {}, {}, queue.Queue()
        self.poke, self.now = os.pipe(), 0.0
        self.main = threading.current_thread()
        gio = SimpleNamespace(
            BusType=SimpleNamespace(SESSION=2), bus_get_sync=lambda *_: self, DBusNodeInfo=SimpleNamespace(new_for_xml=lambda text: SimpleNamespace(interfaces=[text])), DBusSignalFlags=SimpleNamespace(NONE=0),
            DBusCallFlags=SimpleNamespace(NONE=0, NO_AUTO_START=1), BusNameWatcherFlags=SimpleNamespace(NONE=0), BusNameOwnerFlags=SimpleNamespace(NONE=0, DO_NOT_QUEUE=4), FileMonitorFlags=SimpleNamespace(NONE=0),
            bus_watch_name_on_connection=self.watch, bus_unwatch_name=lambda n: self.watches.pop(n, None), bus_own_name_on_connection=self.own, File=SimpleNamespace(new_for_path=lambda path: SimpleNamespace(monitor_directory=self.monitor)))
        glib = SimpleNamespace(
            Error=Error, Variant=Variant, VariantType=str, PRIORITY_HIGH=-100, IO_IN=1, IO_HUP=16, IO_ERR=8, MainLoop=lambda: self, idle_add=self.later, source_remove=self.remove,
            timeout_add=lambda ms, fn: self.timer(ms / 1000, fn), timeout_add_seconds=self.timer)
        repository = ModuleType("gi.repository")
        repository.Gio, repository.GLib, repository.GLibUnix = gio, glib, SimpleNamespace(fd_add_full=self.wait_on)
        top = ModuleType("gi")
        top.repository = repository
        monkeypatch.setitem(sys.modules, "gi", top)
        monkeypatch.setitem(sys.modules, "gi.repository", repository)

    # --- the loop
    def later(self, fn, *a):
        self.idle.put((fn, a))
        os.write(self.poke[1], b"x")

    def timer(self, seconds, fn, *a):
        n = next(self.numbers)
        self.timers[n] = (self.now + seconds / FAST, seconds, fn, a)
        return n

    at = timer

    def wait_on(self, _priority, fd, _condition, fn, *a):
        n = next(self.numbers)
        self.files[n] = (fd, fn, a)
        return n

    def remove(self, n):
        assert self.timers.pop(n, None) or self.files.pop(n, None), "GLib warns of a number that it does not know"

    def quit(self):
        self.ended = True

    def run(self, limit=20.0):
        end = time.monotonic() + limit
        while not self.ended:
            assert time.monotonic() < end, "it did not end"
            due = min((when for when, *_ in self.timers.values()), default=self.now + 1.0)
            before = time.monotonic()
            got = select.select([self.poke[0], *(fd for fd, *_ in self.files.values())], [], [], max(0.0, due - self.now))[0]
            self.now = min(due, self.now + time.monotonic() - before)
            if self.poke[0] in got:
                os.read(self.poke[0], 4096)
            while not self.idle.empty() and not self.ended:
                fn, a = self.idle.get()
                fn(*a)
            for n, (fd, fn, a) in list(self.files.items()):
                if fd in got and n in self.files and not fn(fd, 1, *a):
                    self.files.pop(n, None)
            n = min(self.timers, key=lambda n: self.timers[n][0], default=None)          # one at a time: what it brings about comes before the next one
            if n is None or self.ended or self.timers[n][0] > self.now:
                continue
            _when, seconds, fn, a = self.timers[n]
            if fn(*a) is True:
                self.timers[n] = (self.now + seconds / FAST, seconds, fn, a)
            else:
                self.timers.pop(n, None)

    # --- the bus
    def watch(self, _bus, name, _flags, came, went):
        n = next(self.numbers)
        self.watches[n] = (name, came, went)
        if name == "org.kde.KWin" and self.kwin_is:
            self.later(came, self, name, self.kwin_is)
        elif name.startswith(":") or self.lock is not None and "ScreenSaver" in name:
            if came:
                self.later(came)
        elif went:
            self.later(went)
        return n

    def own(self, _bus, name, _flags, _got, lost):
        if self.taken and lost:
            self.later(lost)
        self.names.add(name)
        return next(self.numbers)

    def monitor(self, *_):
        seen = Monitor()
        self.monitors.append(weakref.ref(seen))         # like GLib: whoever made it has to keep it
        return seen

    def call_sync(self, name, _path, _face, method, *_):
        assert (name, method) == ("org.freedesktop.ScreenSaver", "GetActive")
        self.asked += 1
        if self.lock is None:
            raise Error
        return Variant("(b)", (self.lock,))

    def flush_sync(self, _):
        self.kwin.append("sent")

    def emit_signal(self, to, path, _face, name, values):
        assert threading.current_thread() is self.main and to is None
        self.said.append((name, *(values.unpack() if values else ())))

    def register_object_with_closures2(self, path, _about, call, get, _set):
        self.objects[path] = call, get

    def signal_subscribe(self, _who, _face, signal, _path, _arg, _flags, fn):
        self.subscribed.append((signal, fn))

    # --- what others do
    def call(self, who, path, method, *values):
        """Calls a method of the program under test. What it answers comes into the list that this gives back. Or the program itself asks KWin for something."""
        if who == "org.kde.KWin":
            self.kwin.append((values[0], *(values[1].unpack() if values[1] else ())))
            if path == "/Effects":
                self.effect(*self.kwin[-1], values[-1])
            return None
        got = []
        self.objects[path][0](self, who, path, "", method, Variant("", values), SimpleNamespace(return_value=lambda v: got.append(v.unpack() if v else ())))
        return got

    def effect(self, method, name, said):
        is_ = method == "loadEffect" or name in self.effects
        {"loadEffect": self.effects.add, "unloadEffect": self.effects.discard}.get(method, len)(name)
        self.later(said, SimpleNamespace(call_finish=lambda _: Answer(() if method == "unloadEffect" else (is_,))), None)

    def kwin_starts_anew(self, name):
        self.kwin_is, self.effects = name, set()
        for asked, came, went in list(self.watches.values()):
            if asked == "org.kde.KWin":
                went(self, asked)
                came(self, asked, name)

    def get(self, path, name):
        return self.objects[path][1](self, ":1.9", path, "", name).unpack()

    def leaves(self, who):
        for name, _came, went in list(self.watches.values()):
            if name == who and went:
                went(self, name)

    def locks(self, locked):
        self.lock = locked
        for signal, fn in self.subscribed:
            if signal == "ActiveChanged":
                fn(self, "", "", "", signal, Variant("(b)", (locked,)))
