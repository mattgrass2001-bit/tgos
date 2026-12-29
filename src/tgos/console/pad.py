"""Tells the console mode's screens which button of a controller was pressed: a direction, A, B, Y, X, Start, the center button. And whose signs the buttons carry.

It opens the same devices as tgos-controller-activity and by the same tests, read-only and without grabbing them, so a game sees every event as before.
Nothing is made up: no key, no pointer, no second controller. How much it listens is up to the screens:

  all       one of our screens is in front: every button counts.
  center    a game or another program is in front: the center button and nothing else. The kernel is told so (EVIOCSMASK), so nothing else reaches this
            program, and a stick that moves does not even wake it up.
  none      the PC is locked, or nobody can say whether it is: the devices are closed.

The screens hear of it on the session bus (service.py), where every program of the same person could listen too. That is why nothing of a game goes there.
"""
from __future__ import annotations

import ctypes
import fcntl
import importlib.machinery
import importlib.util
import os
import struct
import time
from pathlib import Path

from .buttons import Known, Layout, layout, number

HELPER = Path("/usr/libexec/tgos/tgos-controller-activity")
PATH, FACE = "/org/tgos/Pad", "org.tgos.Pad1"
LOCK = ("org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver")

EV_SYN, EV_KEY, EV_ABS, SYN_DROPPED = 0, 1, 3, 3
EVIOCGKEY = 0x80604518          # _IOC(_IOC_READ, 'E', 0x18, 96): which buttons are down
EVIOCSMASK = 0x40104593         # _IOW('E', 0x93, struct input_mask): which events of one kind the kernel gives to this reader, and to nobody else's harm
STICK_X, STICK_Y, HAT_X, HAT_Y = 0x00, 0x01, 0x10, 0x11
HOLD = 0.5                      # seconds after which the center button is held and not pressed
FIRST, NEXT = 0.42, 0.11        # seconds until a held direction goes on, and from then on
ON, OFF = 0.55, 0.35            # the way of the stick to one side at which a direction begins and ends
MIDDLE, STILL, RESTS = 0.2, 0.05, 0.3       # how near the middle a stick rests, how much it may tremble there, and the seconds after which we believe it: a pedal only passes the middle
LONG = 6.0                      # seconds that such a stick may be held: a foot can rest on half a pedal, too, and then the choice must not run without end
TWICE = 0.04                    # the same press from a second device within this time is one press: Steam shows some controllers a second time


class Pad:
    """What one controller's events mean. `events` gives [("go", x, y)], [("press", True)], [("key", "back")] and so on."""

    def __init__(self, axes: dict[int, list], its: Layout | None = None):
        its = its or layout()
        self.axes = {code: axis for code, axis in axes.items() if code in its.stick or code not in (STICK_X, STICK_Y)}
        self.does, self.dpad, self.kind, self.sure = its.does, its.dpad, its.kind, its.sure
        self.counts = its.sure                          # X and Y give directions
        self.told = False                               # the controller has said something, so what Linux says of its axes is true
        self.calm: tuple | None = None                  # since when and where X and Y rest in the middle
        self.since = 0.0                                # when the direction began
        self.hat = [0, 0]
        self.stick = [0.0, 0.0]
        self.down: set[tuple[int, int]] = set()         # d-pads that are made of four buttons
        self.way = (0, 0)
        self.again = 0.0                                # when a held direction counts once more; 0: not at all
        self.center: float | None = None                # since when the center button is down; None: it is up, or it was held long enough and that has been told
        self.fresh = True                               # False: a direction was held when the listening began, and it counts for nothing until it is let go

    def rest(self, axes: dict[int, list] | None = None) -> None:
        """Begin again, from where the sticks stand now. What is held already belongs to whoever had the controller until now."""
        self.way, self.again, self.hat, self.stick, self.down = (0, 0), 0.0, [0, 0], [0.0, 0.0], set()
        self.counts, self.calm, axes = self.sure, None, axes or {}
        self.told = self.told or any(axis[2] for axis in axes.values())         # Linux says 0 for all of them until the first report, and for many sticks 0 is one end
        for code, axis in axes.items():
            if self.told or not self.sure:
                self.place(code, axis[2])
        if self.told and axes:
            self.look(-RESTS)                           # it has stood there for longer than we look
        self.fresh = self.heading() == (0, 0)

    def wanted(self, everything: bool) -> tuple[set[int], set[int]]:
        """The codes of its buttons and of its axes that count: all that mean something, or the center button alone."""
        return ({*self.does, *self.dpad}, {*self.axes} & {STICK_X, STICK_Y, HAT_X, HAT_Y}) if everything else ({code for code, what in self.does.items() if what == "center"}, set())

    def place(self, code: int, value: int | None) -> bool:
        """Where one axis is now. False: it moves nothing here."""
        if code in (HAT_X, HAT_Y):
            self.hat[code - HAT_X] = max(-1, min(1, value or 0))
        elif code in (STICK_X, STICK_Y) and code in self.axes and self.axes[code][1] > self.axes[code][0] and value is not None:
            low, high = self.axes[code][:2]
            self.stick[code] = (2 * value - low - high) / (high - low)
        else:
            return False
        return True

    def look(self, now: float) -> None:
        """Whether X and Y rest in the middle. Nothing but that tells a stick from a pedal, where the controller calls itself a joystick."""
        if max(map(abs, self.stick)) > MIDDLE:
            self.calm = None
        elif not self.calm or max(abs(is_ - was) for is_, was in zip(self.stick, self.calm[1])) > STILL:
            self.calm = now, tuple(self.stick)

    def heading(self) -> tuple[int, int]:
        for x, y in (tuple(self.hat), *sorted(self.down, key=lambda way: way[0] == 0)):
            if x or y:
                return (x, 0) if x else (0, y)          # a d-pad pressed on its corner goes sideways
        x, y = self.stick if self.counts else (0.0, 0.0)
        size = max(abs(x), abs(y))
        if size < (OFF if self.way != (0, 0) else ON):
            return (0, 0)
        if self.way != (0, 0) and abs(abs(x) - abs(y)) < 0.15:
            return self.way                             # on the diagonal it stays where it was going
        return ((1 if x > 0 else -1), 0) if abs(x) >= abs(y) else (0, (1 if y > 0 else -1))

    def event(self, kind: int, code: int, value: int, now: float) -> list[tuple]:
        if self.sure:
            return self.means(kind, code, value, now)
        self.counts = self.counts or kind == EV_ABS and code in (STICK_X, STICK_Y) and self.calm is not None and now - self.calm[0] >= RESTS
        what = self.means(kind, code, value, now)
        self.told = True
        self.look(now)
        return what

    def means(self, kind: int, code: int, value: int, now: float) -> list[tuple]:
        if kind == EV_KEY and code in self.dpad and value in (0, 1):
            (self.down.add if value else self.down.discard)(self.dpad[code])
        elif kind == EV_KEY:
            what = self.does.get(code)
            if what == "yes" and value in (0, 1):
                return [("press", value == 1)]
            if what == "center" and value in (0, 1):    # a press counts when it comes up: until then it may become a long one
                return self.middle(value == 1, now)
            return [("key", what)] if what and what != "yes" and value == 1 else []
        elif kind != EV_ABS or not self.place(code, value):
            return []
        return self.turn(now)

    def middle(self, down: bool, now: float) -> list[tuple]:
        """The center button. Pressed: the menu. Held: what is open."""
        was, self.center = self.center, now if down else None
        return [("key", "center")] if was is not None and not down else []

    def missed(self, axes: dict[int, list], keys: set[int], now: float) -> list[tuple]:
        """The kernel threw events away, and one that let go may have been among them. Where the axes are and which buttons are down it still knows."""
        self.down = {way for code, way in self.dpad.items() if code in keys}
        for code, axis in axes.items():
            self.place(code, axis[2])
        self.look(now)
        up = self.center is not None and not any(self.does.get(code) == "center" for code in keys)
        return (self.middle(False, now) if up else []) + self.turn(now)

    def turn(self, now: float) -> list[tuple]:
        way = self.heading()
        if not self.fresh:
            self.fresh = way == (0, 0)
            return []
        if way == self.way:
            return []
        self.way, self.since, self.again = way, now, now + FIRST if way != (0, 0) else 0.0
        return [("go", *way)] if way != (0, 0) else []

    def held(self, now: float) -> list[tuple]:
        if self.center is not None and now >= self.center + HOLD:
            self.center = None
            return [("key", "switch")]
        if not self.again or now < self.again:
            return []
        if not self.sure and now - self.since > LONG:
            self.counts = False
            if self.heading() != self.way:              # else it is the d-pad that is held
                return self.turn(now)
        self.again = now + NEXT                         # not self.again + NEXT: after a stall nothing is made up for
        return [("go", *self.way)]


def helper(path: Path = HELPER):
    """The module of tgos-controller-activity, which knows what a controller is."""
    loader = importlib.machinery.SourceFileLoader("tgos_controller_activity", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def mask(fd: int, keys: set[int], axes: set[int], ioctl=fcntl.ioctl) -> bool:
    """Tell the kernel which buttons and axes of this controller we want. False: it did not take it."""
    done = True
    for kind, size, wanted in ((EV_KEY, 96, keys), (EV_ABS, 8, axes), (2, 8, set()), (4, 8, set())):        # sizes: KEY_CNT / 8, ABS_CNT / 8. EV_REL and EV_MSC never:
        codes = bytes(sum(1 << code % 8 for code in wanted if code // 8 == at) for at in range(size))         # some controllers type too, and that is none of ours
        room = ctypes.create_string_buffer(codes, len(codes))
        try:
            ioctl(fd, EVIOCSMASK, struct.pack("@IIQ", kind, len(codes), ctypes.addressof(room)))
        except OSError:
            done = False
    return done


class Pads:
    """Every controller together, and how much of it is told on."""

    def __init__(self, devices, tell, about, clock=time.monotonic, masks=mask, known: Known | None = None):
        self.devices, self.tell, self.about, self.clock, self.masks, self.known = devices, tell, about, clock, masks, known     # devices: a Watcher of the helper, about: the helper
        self.pads: dict[str, tuple[int, Pad]] = {}
        self.mode = "center"
        self.locked = True                              # until the lock says otherwise
        self.said: dict[tuple, tuple[float, str]] = {}
        self.pressed = ""                               # the controller whose A is down
        self.lost: set[str] = set()                     # the controllers of which the kernel threw events away, until all that still waits is read
        self.last = ""                                  # the controller that was used last
        self.kind = ""                                  # its signs
        self.center = True                              # whether it has a center button

    def listen(self, mode: str) -> None:
        if mode in ("all", "center") and mode != self.mode:
            self.mode = mode
            self.quiet()

    def lock(self, locked: bool) -> None:
        self.locked = locked
        self.pressed = ""
        if locked:
            for node in list(self.devices.devices):
                self.devices.close(node)
            self.pads.clear()
            self.lost.clear()

    def quiet(self) -> None:
        for fd, pad in self.pads.values():
            self.begin(fd, pad)
        self.pressed = ""

    def begin(self, fd: int, pad: Pad) -> None:
        everything = self.mode == "all"
        self.masks(fd, *pad.wanted(everything))
        pad.rest(self.about.read_axes(fd, self.devices.ioctl) if everything else None)

    def scan(self) -> None:
        if self.locked:
            return
        self.devices.scan()
        now = {node: opened[0] for node, opened in self.devices.devices.items()}
        self.pads = {node: known for node, known in self.pads.items() if now.get(node) == known[0]}
        for node, fd in now.items():
            if node not in self.pads:
                axes, ioctl = self.devices.devices[node][2], self.devices.ioctl
                pad = Pad(axes, layout(self.devices.driver_of(Path(node)), self.about.fd_capabilities(fd, ioctl)[0], axes, number(fd, ioctl), self.known))
                self.pads[node] = (fd, pad)
                self.begin(fd, pad)

    def read(self, node: str) -> bool:
        """What waits on one controller. False: it is gone."""
        fd, pad = self.pads[node]
        event = self.about.EVENT
        size = event.size
        for _ in range(16):                             # a device that floods must not hold the others up
            try:
                data = os.read(fd, size * 64)
            except BlockingIOError:
                self.found(node)
                return True
            except InterruptedError:
                continue
            except OSError:
                data = b""
            if not data:
                self.gone(node)
                return False
            for at in range(0, len(data) - size + 1, size):
                kind, code, value = event.unpack_from(data, at)[2:]
                if kind == EV_SYN and code == SYN_DROPPED:
                    self.lost.add(node)
                for what in pad.event(kind, code, value, self.clock()):
                    self.say(node, what)
            if len(data) < size * 64:
                self.found(node)
                return True
        return True

    def found(self, node: str) -> None:
        """All that waited is read. Where events were lost, ask how things stand now, and not before: asking for the buttons throws their waiting events away."""
        if node not in self.lost:
            return
        self.lost.discard(node)
        fd, pad = self.pads[node]
        try:
            keys = self.about.bits_from_bytes(self.devices.ioctl(fd, EVIOCGKEY, bytes(96)))
        except OSError:
            keys = set()
        for what in pad.missed(self.about.read_axes(fd, self.devices.ioctl), keys, self.clock()):
            self.say(node, what)
        if not any(pad.does.get(code) == "yes" for code in keys):
            self.drop(node)

    def gone(self, node: str) -> None:
        self.pads.pop(node, None)
        self.lost.discard(node)
        if node in self.devices.devices:
            self.devices.close(node)
        self.drop(node)

    def drop(self, node: str) -> None:
        """Nobody will say that A of this one came up, because its battery ran out or the event is lost: that was no press."""
        if self.pressed == node:
            self.pressed = ""
            self.tell("key", "drop")

    def say(self, node: str, what: tuple) -> None:
        if self.locked or self.mode != "all" and what not in (("key", "center"), ("key", "switch")):
            return
        if what == ("press", False):                    # A comes up on the controller whose press counts, and never on another one: that one must not hide it as the same event
            if self.pressed == node:
                self.pressed = ""
                self.tell(*what)
            return
        now, before = self.clock(), self.said.get(what)
        self.said[what] = (now, node)
        if before and before[1] != node and now - before[0] < TWICE:
            return
        self.hold(node)
        if what[0] == "press":
            if node in self.lost:
                self.drop(node)                         # it is down again, so it came up in between, and that is what was lost
            if self.pressed:
                return                                  # a second A while the first is down
            self.pressed = node
        self.tell(*what)

    def hold(self, node: str) -> None:
        """This controller is the one in somebody's hands now."""
        if node not in self.pads:
            return
        pad, self.last = self.pads[node][1], node
        if pad.kind != self.kind:
            self.kind = pad.kind
            self.tell("kind", self.kind)
        if (center := "center" in pad.does.values()) != self.center:
            self.center = center
            self.tell("center", center)

    def held(self) -> None:
        now = self.clock()
        for node, (_fd, pad) in list(self.pads.items()):
            for what in pad.held(now):
                self.say(node, what)

    def wait(self) -> float | None:
        """Seconds until something that is held counts, a direction again or the center button for the first time; None: nothing is held, so nobody has to wake up."""
        times = [pad.again for _fd, pad in self.pads.values() if pad.again and self.mode == "all"] + [pad.center + HOLD for _fd, pad in self.pads.values() if pad.center is not None]
        return max(0.0, min(times) - self.clock()) if times else None

    def battery(self, sys_input: Path = Path("/sys/class/input")) -> int:
        """The lowest charge among the controllers that tell one, in percent; -1: none does."""
        found = []
        for node in self.pads:
            for file in sys_input.glob(f"{Path(node).name}/device/device/power_supply/*/capacity"):
                try:
                    found.append(int(file.read_text()))
                except (OSError, ValueError):
                    pass
        return min((n for n in found if 0 <= n <= 100), default=-1)


ABOUT = """<node><interface name="org.tgos.Pad1">
<method name="Listen"><arg name="how" type="s" direction="in"/></method>
<signal name="Go"><arg name="x" type="i"/><arg name="y" type="i"/></signal>
<signal name="Press"><arg name="down" type="b"/></signal>
<signal name="Key"><arg name="what" type="s"/></signal>
<signal name="Battery"><arg name="percent" type="i"/></signal>
<signal name="Kind"><arg name="kind" type="s"/></signal>
<signal name="Center"><arg name="there" type="b"/></signal>
<property name="Front" type="b" access="read"/>
</interface></node>"""


def serve(bus, known=lambda who: None) -> None:
    """Read the controllers for as long as GLib's main loop runs, and tell on this bus. KNOWN hears who listens."""
    from gi.repository import Gio, GLib, GLibUnix

    about = helper(Path(os.environ.get("TGOS_PAD_HELPER") or HELPER))
    kinds = {"go": ("Go", "(ii)"), "press": ("Press", "(b)"), "key": ("Key", "(s)"), "battery": ("Battery", "(i)"), "kind": ("Kind", "(s)"), "center": ("Center", "(b)")}

    def tell(what, *values):
        name, form = kinds[what]
        bus.emit_signal(None, PATH, FACE, name, GLib.Variant(form, values))

    pads = Pads(about.Watcher(poke=lambda: (True, "")), tell, about, known=Known())
    heard: dict[str, tuple[int, int]] = {}      # controller -> (its file, GLib's number for waiting on it)
    later = {"held": 0, "scan": 0, "asker": 0, "battery": None}

    def sync():
        for node, (fd, source) in list(heard.items()):
            if pads.pads.get(node, (None,))[0] != fd:
                GLib.source_remove(source)
                del heard[node]
        for node, (fd, _pad) in pads.pads.items():
            if node not in heard:
                heard[node] = (fd, GLibUnix.fd_add_full(GLib.PRIORITY_HIGH, fd, GLib.IO_IN | GLib.IO_HUP | GLib.IO_ERR, ready, node))
        charge = pads.battery()
        if charge != later["battery"]:
            later["battery"] = charge
            tell("battery", charge)

    def ready(_fd, _state, node):
        if not pads.read(node):
            heard.pop(node, None)               # returning False takes the wait away
            return False
        hold()
        return True

    def hold():
        if later["held"]:
            GLib.source_remove(later["held"])
            later["held"] = 0
        wait = pads.wait()
        if wait is not None:
            later["held"] = GLib.timeout_add(max(1, round(wait * 1000)), again)

    def again():
        later["held"] = 0
        pads.held()
        hold()
        return False

    def look(*_):
        if pads.locked:
            ask()
        pads.scan()
        sync()
        return True

    def soon(*_):                               # a device came, or the right to read it
        if not later["scan"]:
            def now():
                later["scan"] = 0
                look()
                return False
            later["scan"] = GLib.timeout_add(150, now)

    def ask():
        try:
            pads.lock(bus.call_sync(*LOCK, "GetActive", None, GLib.VariantType("(b)"), Gio.DBusCallFlags.NO_AUTO_START, 2000, None).unpack()[0])
        except GLib.Error:
            pads.lock(True)

    def lock(_bus, _sender, _path, _face, _signal, values):
        pads.lock(values.unpack()[0])
        pads.scan()
        sync()
        hold()

    def left(*_):                               # the screens are gone
        pads.listen("center")
        hold()

    def call(_bus, sender, _path, _face, _method, values, answer):
        known(sender)
        if later["asker"]:
            Gio.bus_unwatch_name(later["asker"])
        later["asker"] = Gio.bus_watch_name_on_connection(bus, sender, Gio.BusNameWatcherFlags.NONE, None, left)
        pads.listen(values.unpack()[0])
        hold()
        later["battery"], pads.kind = None, ""  # say both again: the one who listens may have come just now
        sync()
        if not pads.center:                     # the screens take it for granted
            tell("center", False)
        if pads.pads:
            pads.hold(pads.last if pads.last in pads.pads else next(iter(pads.pads)))
        answer.return_value(None)

    def front(*_):                              # one of our screens is in front: TGOS's notices ask, because a program that fills the screen hides them
        return GLib.Variant("b", pads.mode == "all" and not pads.locked)

    bus.register_object_with_closures2(PATH, Gio.DBusNodeInfo.new_for_xml(ABOUT).interfaces[0], call, front, None)
    bus.signal_subscribe(LOCK[0], LOCK[2], "ActiveChanged", LOCK[1], None, Gio.DBusSignalFlags.NONE, lock)
    Gio.bus_watch_name_on_connection(bus, LOCK[0], Gio.BusNameWatcherFlags.NONE, lambda *_: (ask(), look()), lambda *_: (pads.lock(True), sync()))
    folder = Gio.File.new_for_path("/dev/input").monitor_directory(Gio.FileMonitorFlags.NONE, None)
    folder.connect("changed", soon)
    later["folder"] = folder                    # nothing else keeps it, and without it a new controller is only found at the next look
    GLib.timeout_add_seconds(15, look)
    look()
