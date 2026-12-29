"""Opens console mode when somebody holds the center button of a controller (Xbox, PS, home) for three seconds on the desktop, also with a game in front.

tgos-console-button.service runs it for as long as the desktop session is there. It opens the controllers as pad.py does and by the same tests, and has the kernel hand over the center button and
nothing else: a stick that moves in a game doesn't even wake it up. While the PC is locked, or nobody can say whether it is, no controller is open. It writes nothing to one, takes nothing away
from anybody, and does nothing about a shorter press: that one is Steam's.

From half a second on, a notice in the corner of the screen shows how much is left (Holding.qml of the look). It says that the button is heard, and it goes when the button is let go too early.

Console mode is started by the person's systemd and is no child of this program. To switch it off: Settings, Console Mode, which masks the unit, and then none of this runs (facts.py).

It has no GLib, because that would take more memory than all the rest: systemd's own library speaks with the session bus.
"""
from __future__ import annotations

import ctypes
import math
import os
import select
import sys
import time
from pathlib import Path

from . import own
from .buttons import Known
from .devices import EV_KEY, EV_SYN, GONE, HELPER, LOCK, READ, SYN_DROPPED, are_down, centers, helper, its_layout, mask, waiting
from .shell import SESSION, UNIT, first, state, systemctl

HOLD = 3.0                      # seconds
SHOWS = 0.5                     # seconds until the notice comes: a press that was meant for Steam is over by then
NOTICES = ("org.freedesktop.Notifications", "/org/freedesktop/Notifications", "org.freedesktop.Notifications")
SESSION_ENDS = ("org.kde.ksmserver", "/KSMServer", "org.kde.KSMServerInterface", "isShuttingDown")
INPUT = Path("/dev/input")
SOON, LATER = 0.15, 2.0         # seconds after something has changed there: a new controller is no controller yet until udev has written down what it is
ASKS_AGAIN = 10.0               # and when nobody has said whether the PC is locked
LOOKS_AGAIN = 15.0              # and when the folder can't be watched
NEVER = math.inf


class Buttons:
    """The center button of every controller, and since when it is down."""

    def __init__(self, devices, about, opens, clock=time.monotonic, masks=mask, known: Known | None = None, shows=lambda rest: None, hides=lambda seconds: None, comes=lambda fd: None):
        self.devices, self.about, self.opens, self.clock, self.masks, self.known = devices, about, opens, clock, masks, known        # devices: a Watcher of the helper, about: the helper
        self.comes = comes                                      # a controller is open from now on
        self.shows, self.hides = shows, hides                   # the notice, with the seconds that are left, and that the button was let go, after how many seconds
        self.told = False                                       # the notice was asked for
        self.codes: dict[str, tuple[int, set[int]]] = {}        # controller -> its file, and which codes its center button has
        self.since: dict[str, float] = {}                       # those that are held, and since when. The clock stands still while the PC sleeps
        self.spent: set[str] = set()                            # those that have been held for long enough already. Nothing more comes of them until they are let go
        self.locked = True                                      # until the lock says otherwise

    def lock(self, locked: bool) -> bool:
        """True: the PC has just been unlocked, so there are controllers to look for."""
        was, self.locked = self.locked, locked
        if locked:
            for node in list(self.devices.devices):
                self.devices.close(node)
            for node in list(self.codes):
                self.gone(node)
        return was and not locked

    def scan(self) -> None:
        if self.locked:
            return
        self.devices.scan()
        now = {node: opened[0] for node, opened in self.devices.devices.items()}
        for node in [node for node, (fd, _codes) in self.codes.items() if now.get(node) != fd]:
            self.gone(node)
        for node, fd in now.items():
            if node not in self.codes:
                self.comes(fd)
                codes = centers(its_layout(self.devices, node, self.about, self.known).does)
                if self.masks(fd, codes, set()):
                    self.codes[node] = fd, codes
                else:                                           # a kernel that can't would hand over every button and each movement
                    self.devices.close(node)

    def gone(self, node: str) -> None:
        self.codes.pop(node, None)
        self.up(node)

    def up(self, node: str) -> None:
        since = self.since.pop(node, None)
        self.spent.discard(node)
        if self.told and self.first() == NEVER:
            self.told = False
            self.hides(self.clock() - since if since is not None else 0.0)

    def read(self, node: str) -> None:
        fd, codes = self.codes[node]
        lost = False
        for got in waiting(fd, self.about.EVENT):
            if got is GONE:
                self.gone(node)
                self.devices.close(node)
            elif got is READ:
                if lost and not are_down(self.devices, fd, self.about) & codes:
                    self.up(node)
                elif lost and node not in self.spent:           # the kernel threw something away. It may have been let go and pressed again, so the time begins anew
                    self.up(node)
                    self.since[node] = self.clock()
            elif got[:2] == (EV_SYN, SYN_DROPPED):
                lost = True
            elif got[0] == EV_KEY and got[1] in codes and got[2] in (0, 1):
                self.up(node)
                if got[2]:
                    self.since[node] = self.clock()

    def first(self) -> float:
        """Since when a button is down that nothing has come of yet."""
        return min((since for node, since in self.since.items() if node not in self.spent), default=NEVER)

    def wait(self) -> float:
        """Seconds until a button has been held for long enough, for the notice or for console mode."""
        return max(0.0, self.first() + (HOLD if self.told else SHOWS) - self.clock())

    def held(self) -> bool:
        """Once for all that are down by now: Steam shows a controller a second time, and that one says the same. True: something came of it."""
        mark = HOLD if self.told else SHOWS

        def due(node):
            return node in self.since and node not in self.spent and self.clock() >= self.since[node] + mark
        for node in [node for node in self.since if due(node)]:
            self.read(node)                                     # what came meanwhile, for example that it was let go
            if due(node):
                fd, codes = self.codes[node]
                if not are_down(self.devices, fd, self.about) & codes:
                    self.up(node)
        if not any(due(node) for node in self.since):
            return False
        if mark == HOLD:
            self.told = False
            self.spent |= set(self.since)
            self.opens()
        else:
            self.told = True
            self.shows(max(0.0, self.first() + HOLD - self.clock()))
        return True


class Bus:
    """The session bus, as far as we need it: questions that are answered with yes or no, and the lock's own word."""

    def __init__(self):
        self.lib, self.libc, self.bus = ctypes.CDLL("libsystemd.so.0"), ctypes.CDLL(None), ctypes.c_void_p()
        self.asked, self.number, self.wanted = 0, 0, False      # of the notice: which answer has its number, that number, and whether it still has something to say
        self.must("the session bus", self.lib.sd_bus_open_user(ctypes.byref(self.bus)))
        name, path, face = LOCK
        self.listen(f"type='signal',sender='{name}',path='{path}',interface='{face}',member='ActiveChanged'")
        self.listen(f"type='signal',sender='org.freedesktop.DBus',interface='org.freedesktop.DBus',member='NameOwnerChanged',arg0='{name}'")         # KWin has crashed, and comes back

    @staticmethod
    def must(what: str, code: int) -> int:
        if code < 0:
            raise OSError(-code, f"{what}: {os.strerror(-code)}")
        return code

    def listen(self, rule: str) -> None:
        self.must("AddMatch", self.lib.sd_bus_call_method(self.bus, b"org.freedesktop.DBus", b"/org/freedesktop/DBus", b"org.freedesktop.DBus", b"AddMatch", None, None, b"s", rule.encode()))

    def fileno(self) -> int:
        return self.must("the session bus", self.lib.sd_bus_get_fd(self.bus))

    def news(self) -> bool:
        """Whether the lock has said something. It is asked then: a signal can come from anybody, and the answer to a question can't."""
        some = False
        while True:
            message = ctypes.c_void_p()
            if not self.must("the session bus", self.lib.sd_bus_process(self.bus, ctypes.byref(message))):
                return some
            if message:
                some = some or any(self.lib.sd_bus_message_is_signal(message, None, member) > 0 for member in (b"ActiveChanged", b"NameOwnerChanged"))
                self.heard(message)
                self.lib.sd_bus_message_unref(message)

    def yes(self, name: str, path: str, face: str, method: str, seconds: float = 2.0) -> bool | None:
        """None: there is no answer. Nothing is started for one."""
        asks, says, value = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_int()
        try:
            if (self.lib.sd_bus_message_new_method_call(self.bus, ctypes.byref(asks), *(word.encode() for word in (name, path, face, method))) < 0 or self.lib.sd_bus_message_set_auto_start(asks, 0) < 0
                    or self.lib.sd_bus_call(self.bus, asks, ctypes.c_uint64(int(seconds * 1e6)), None, ctypes.byref(says)) < 0 or self.lib.sd_bus_message_read_basic(says, ctypes.c_char(b"b"), ctypes.byref(value)) <= 0):
                return None
            return bool(value.value)
        finally:
            for message in (asks, says):
                self.lib.sd_bus_message_unref(message)

    def locked(self) -> bool | None:
        return self.yes(*LOCK, "GetActive")

    def tell(self, method: str, types: str, *values, answer: bool = False) -> int:
        """Says something to the notices and doesn't wait: the button is what counts, and a desktop that hangs must not stop the clock. The number that its answer will have."""
        says, cookie = ctypes.c_void_p(), ctypes.c_uint64()
        try:
            if (self.lib.sd_bus_message_new_method_call(self.bus, ctypes.byref(says), *(word.encode() for word in (*NOTICES, method))) < 0 or self.lib.sd_bus_message_set_auto_start(says, 0) < 0
                    or self.lib.sd_bus_message_append(says, types.encode(), *(value.encode() if isinstance(value, str) else ctypes.c_int(value) for value in values)) < 0
                    or self.lib.sd_bus_send(self.bus, says, ctypes.byref(cookie) if answer else None) < 0):
                return 0
            return cookie.value
        finally:
            self.lib.sd_bus_message_unref(says)

    def show(self, rest: float) -> None:
        """The notice that fills up while the button is held. It comes over a game and with "Do not disturb" on, because somebody asks for it right now, and it's in no list afterward."""
        hints = ("urgency", "y", 2, "transient", "b", 1, "desktop-entry", "s", "org.tgos.Console", "x-tgos-hold", "i", int(rest * 1000))
        self.number, self.wanted = 0, True
        self.asked = self.tell("Notify", "susssasa{sv}i", "Console mode", 0, "org.tgos.Console", "Console mode", "Keep holding to open", 0, len(hints) // 3, *hints, 0, answer=True)            # how long it stays is Popup.qml's: KDE gives urgent ones no end

    def heard(self, message) -> None:
        """The number of our notice. The button may have been let go before it came."""
        cookie, number = ctypes.c_uint64(), ctypes.c_uint32()
        if self.asked and self.lib.sd_bus_message_get_reply_cookie(message, ctypes.byref(cookie)) >= 0 and cookie.value == self.asked:
            self.asked = 0
            if self.lib.sd_bus_message_read_basic(message, ctypes.c_char(b"u"), ctypes.byref(number)) > 0:
                self.number = number.value
                if not self.wanted:
                    self.hide()

    def hide(self) -> bool:
        """False: there was none."""
        was, self.wanted = self.wanted, False
        if self.number:
            self.tell("CloseNotification", "u", self.number)
            self.number = 0
        return was

    def leave(self) -> None:
        """Console mode opens: the notice is the desktop's now, and goes as soon as console mode has a window, or four seconds after the dial is full (Popup.qml of the look). Console mode has notices of its own with
        the same numbers, so ours must not be used again."""
        self.asked, self.number, self.wanted = 0, 0, False

    def in_front(self) -> bool:
        """Whether this person's desktop is the one on the screen, by what systemd knows of it. Another person can be signed in at the same time."""
        session = ctypes.c_void_p()
        if self.lib.sd_uid_get_display(ctypes.c_uint(os.getuid()), ctypes.byref(session)) < 0:
            return False
        try:
            return self.lib.sd_session_is_active(session) > 0
        finally:
            self.libc.free(session)


def why_not(bus) -> str:
    """What speaks against opening console mode now; "": nothing."""
    if bus.locked() is not False:
        return "the PC is locked"
    if not bus.in_front():
        return "another person's desktop is on the screen"
    if state(SESSION) != "active" or bus.yes(*SESSION_ENDS):
        return "the session is not complete, or it ends"
    if state(UNIT) not in ("inactive", "failed") or first().exists():
        return "console mode is open"
    return ""


def shows(bus, rest: float) -> None:
    if not why_not(bus):
        bus.show(rest)


def hides(bus, seconds: float) -> None:
    if bus.hide():
        print(f"the center button was let go after {seconds:.1f} seconds: nothing opens, it takes {HOLD:g}", file=sys.stderr, flush=True)


def opens(bus) -> None:
    """As the start menu does it: systemd starts console mode, and brings the desktop back when it doesn't open. We don't wait for it."""
    why = why_not(bus)
    code, said = (0, "") if why else systemctl("start", "--no-block", UNIT)
    bus.hide() if why or code else bus.leave()
    print(f"the center button was held for {HOLD:g} seconds: " + (f"nothing opens, {why}" if why else f"systemctl: {said}" if code else "console mode opens"), file=sys.stderr, flush=True)


def comes(fd: int) -> None:
    """Console mode may have been killed together with everything that gives the center button back (own.py), for example with the whole session."""
    if own.taken(fd) and state(UNIT) in ("inactive", "failed"):
        own.give(fd)


def eye(folder: Path = INPUT) -> int | None:
    """A file that has something to say when a device comes or goes there, or somebody gets the right to read it. None: the folder can't be watched."""
    libc = ctypes.CDLL(None)
    fd = libc.inotify_init1(os.O_NONBLOCK | os.O_CLOEXEC)
    if fd >= 0 and libc.inotify_add_watch(fd, os.fsencode(folder), 0x4 | 0x100 | 0x200) >= 0:           # IN_ATTRIB, IN_CREATE, IN_DELETE
        return fd
    if fd >= 0:
        os.close(fd)
    return None


def serve(bus, buttons: Buttons, sees: int | None, clock=time.monotonic, going=lambda: True) -> None:
    """Waits until something happens. Nothing does while nobody touches a center button, the lock or a plug."""
    ask, soon, later = 0.0, NEVER, NEVER if sees is not None else 0.0       # when to ask for the lock again, unless it speaks before, and when to look for controllers
    while going():
        if bus.news() or clock() >= ask:
            locked = bus.locked()
            ask = clock() + ASKS_AGAIN if locked is None else NEVER
            if buttons.lock(locked is not False):
                soon = 0.0
            continue                                            # the lock may have spoken while we waited for its answer
        if clock() >= min(soon, later):
            soon, later = NEVER, later if clock() < later else NEVER if sees is not None else clock() + LOOKS_AGAIN
            buttons.scan()
        if buttons.held():
            continue                                            # the bus was asked for something, and what else it said meanwhile is here already: no poll would tell
        waits = select.poll()
        for fd in (bus.fileno(), *(() if sees is None else (sees,)), *(fd for fd, _codes in buttons.codes.values())):
            waits.register(fd, select.POLLIN)
        seconds = min(ask - clock(), soon - clock(), later - clock(), buttons.wait())
        said = {fd for fd, _how in waits.poll(None if seconds == NEVER else max(0, math.ceil(seconds * 1000)))}
        if sees in said:
            os.read(sees, 65536)
            soon, later = min(soon, clock() + SOON), clock() + LATER
        for node, (fd, _codes) in list(buttons.codes.items()):
            if fd in said:
                buttons.read(node)


def main() -> int:
    about = helper(Path(os.environ.get("TGOS_PAD_HELPER") or HELPER))
    bus = Bus()
    serve(bus, Buttons(about.Watcher(poke=lambda: (True, "")), about, lambda: opens(bus), known=Known(), shows=lambda rest: shows(bus, rest), hides=lambda seconds: hides(bus, seconds), comes=comes), eye())
    return 0


if __name__ == "__main__":
    sys.exit(main())
