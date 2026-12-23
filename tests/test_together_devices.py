"""What hangs at the PC while its screen is locked: a dock with many functions, and a controller (cases 13 and 14 of evidence/together/README.md).

tests/test_devices_while_locked.py shows what tgos-devices-while-locked does with one device, and tests/test_controller_activity.py each part of tgos-controller-activity. Here a whole dock comes, goes and comes back,
and hours of play run beside a desktop that locks after its configured time without input. The two programs are the real ones. The kernel, the desktop and the clock are stand-ins, and what is asserted is their state
and what arrived there, not what a program says about itself. UNIT: real docks, controllers and lock screens are not in it.
"""
from __future__ import annotations

import os
import select
import subprocess

import pytest

from test_card_wait import OPEN
from test_controller_activity import ABS_X, ABS_Y, ABS_Z, BTN_SOUTH, CONTROLLER, EV_ABS, EV_KEY, EV_SYN, Rig, ev, load
from test_devices_while_locked import ALL_KEYS, BY_KIND, DISK, HUB, KEYS, MOUSE_BUTTONS, held, no_readers, pc, told, types      # noqa: F401  (fixtures)

# --- case 13: a dock at the lock screen (KI-320, D-273) ------------------------------------------------------------------------------------------------------------------------------

NET = ("02",)


@pytest.fixture
def dock(request, monkeypatch):
    """The PC of tests/test_devices_while_locked.py, with a driver for network adapters."""
    monkeypatch.setitem(BY_KIND, "02", "cdc_ether")
    return request.getfixturevalue("pc")


def put_into_the_dock(dock, at: str) -> None:
    """What is behind a hub comes only once the hub has its driver, so the program looks in between, as it does after each news of the kernel."""
    for row in (((("", HUB, b"hub of the dock"),)), ((".1", KEYS, b"keyboard"), (".2", KEYS, b"mouse"), (".3", HUB, b"second hub")),
                ((".3.1", NET, b"network"), (".3.2", DISK, b"disk"), (".3.3", DISK, b"card reader"), (".3.4", ("03", "08"), b"keyboard with a disk in it"))):
        for name, kinds, says in row:
            dock.plug(at + name, kinds, says=says, product=says.decode())
        if dock.door.closed:
            dock.door.look()


def functions(at: str, *drivers: str) -> dict:
    return dict(zip((at + p for p in (":1.0", ".1:1.0", ".2:1.0", ".3:1.0", ".3.1:1.0", ".3.2:1.0", ".3.3:1.0", ".3.4:1.0", ".3.4:1.1")), drivers, strict=True))


WORKS = "hub", "usbhid", "usbhid", "hub", "cdc_ether", "usb-storage", "usb-storage", "usbhid", "usb-storage"
LOCKED = "hub", "usbhid", "usbhid", "hub", "", "", "", "usbhid", ""


def test_each_function_of_a_new_dock_waits_or_works_by_what_it_is(dock):
    """Keyboard, mouse and both hubs work at the lock screen; network, disk, card reader, and the disk inside a keyboard wait, and no driver had one of them for a moment. After the unlocking all of them work, so the
    wait was the program's doing, and only what can type is named."""
    dock.door.close()
    put_into_the_dock(dock, "1-1")
    assert dock.drivers() == functions("1-1", *LOCKED)
    assert {name for part, name in dock.had if part.startswith("1-1")} == {"hub", "usbhid"}
    assert held(dock) == ["1-1.3.1:1.0", "1-1.3.2:1.0", "1-1.3.3:1.0", "1-1.3.4:1.1"]
    for name, keys in (("1-1.1", ALL_KEYS), ("1-1.2", MOUSE_BUTTONS), ("1-1.3.4", MOUSE_BUTTONS)):
        types(dock, name, keys)
    dock.door.open()
    assert dock.drivers() == functions("1-1", *WORKS) and held(dock) == [] and told(dock) == ["keyboard"]


def test_a_known_dock_comes_back_whole_and_what_is_new_in_it_waits(dock):
    """The PC wakes up at the lock screen and the whole dock comes anew. A disk that somebody changed meanwhile waits, though its numbers, its serial number and its place are those of the old one. At another socket of
    the PC the dock is a new one but for its keyboards: a device is known at its port only."""
    put_into_the_dock(dock, "1-1")
    dock.door.close()
    dock.pull("1-1")
    dock.door.look()
    assert dock.drivers() == {}
    put_into_the_dock(dock, "1-1")
    assert dock.drivers() == functions("1-1", *WORKS) and held(dock) == []
    dock.pull("1-1.3.2")
    dock.plug("1-1.3.2", DISK, says=b"disk of a stranger")
    dock.door.look()
    assert dock.drivers() == functions("1-1", *WORKS) | {"1-1.3.2:1.0": ""}
    dock.pull("1-1")
    put_into_the_dock(dock, "1-2")
    assert dock.drivers() == functions("1-2", *LOCKED)
    dock.door.open()
    assert dock.drivers() == functions("1-2", *WORKS)


@pytest.mark.parametrize("how", ["the keyboard of the house leaves and comes back", "a new keyboard leaves and comes back", "a new keyboard changes and stays"])
def test_a_keyboard_that_becomes_a_network_adapter_waits(dock, how):
    """It works as a keyboard and is a network adapter a moment later: at the same port, with the same numbers and serial number, and before the program has looked again. A device can also choose another configuration:
    then it stays the same device, and only its parts are made anew, under the same names. What the keyboard was allowed counts for neither."""
    if "house" in how:
        dock.plug("1-1", KEYS)
    dock.door.close()
    if "new" in how:
        dock.plug("1-1", KEYS)
    dock.door.look()
    assert dock.drivers() == {"1-1:1.0": "usbhid"}
    if "leaves" in how:
        dock.pull("1-1")
        dock.plug("1-1", NET)
    else:
        dock.empty(dock.root / "devices/1-1:1.0")
        dock.parts("1-1", NET)
    dock.door.look()
    assert dock.drivers() == {"1-1:1.0": ""} and held(dock) == ["1-1:1.0"] and ("1-1:1.0", "cdc_ether") not in dock.had
    dock.door.open()
    assert dock.drivers() == {"1-1:1.0": "cdc_ether"}


@pytest.mark.parametrize("front, locked, is_open", [("5", ("3",), True), ("3", ("3",), False), ("5", (), True), ("5", ("5",), False), ("1", (), False)],
                         ids=["the other one is locked", "the one in front is locked", "nobody is locked", "the one in front is locked, the other one open", "the login screen is in front of two open ones"])
def test_of_two_people_the_one_in_front_counts(tmp_path, front, locked, is_open):
    """The real tgos-screen-open, which says whether new devices wait. Two people (sessions 3 and 5) are logged in, and each locked session has its own lock screen running."""
    who = {"1": ("greeter", "979"), "3": ("user", "1000"), "5": ("user", "1001")}
    lockers = " ".join(who[s][1] for s in locked)
    (tmp_path / "loginctl").write_text(f"#!/bin/bash\ncase \"$1 $2\" in\n  'show-seat seat0') echo {front};;\n" + "".join(
        f"  'show-session {s}') printf 'Class={kind}\\nState={'active' if s == front else 'online'}\\nLockedHint={'yes' if s in locked else 'no'}\\nUser={uid}\\n';;\n" for s, (kind, uid) in who.items()) + "  *) exit 2;;\nesac\n")
    (tmp_path / "pgrep").write_text(f"#!/bin/bash\n[[ $1 == -u ]] && set -- \"$2\" || set -- {lockers}\nfor uid in {lockers}; do for asked; do [[ $asked == \"$uid\" ]] && exit 0; done; done\nexit 1\n")
    for name in ("loginctl", "pgrep"):
        (tmp_path / name).chmod(0o755)
    ran = subprocess.run(["bash", OPEN], env={**os.environ, "PATH": f"{tmp_path}:{os.environ['PATH']}"}, stdin=subprocess.DEVNULL, timeout=60)
    assert ran.returncode == (0 if is_open else 1)


# --- case 14: a controller and the clock of the lock screen (D-057) ---------------------------------------------------------------------------------------------------------------

COUNTS_AS_INPUT = ["org.freedesktop.ScreenSaver", "/org/freedesktop/ScreenSaver", "org.freedesktop.ScreenSaver", "SimulateUserActivity"]


class Desktop:
    """Plasma, as far as the lock goes: it locks when AFTER seconds have passed since the last input that it knows of. Its bus knows KWin's SimulateUserActivity, which starts that time again and does nothing else,
    and logind's UnlockSessions, which opens the screen."""

    def __init__(self, now: float, after: float):
        self.after, self.now, self.last, self.locked_at, self.heard = after, now, now, None, []

    def time_passes(self, now: float) -> None:
        self.now = now
        if self.locked_at is None and now >= self.last + self.after:
            self.locked_at = self.last + self.after

    def bus(self, command, **how) -> subprocess.CompletedProcess:
        """/usr/bin/busctl, by the words that the program gives it."""
        asked = command[command.index("call") + 1:]
        self.heard.append(asked)
        if command[:2] == ["/usr/bin/busctl", "--user"] and asked == COUNTS_AS_INPUT:
            self.last = self.now
        elif asked[-1:] == ["UnlockSessions"]:
            self.locked_at = None
        else:
            return subprocess.CompletedProcess(command, 1, "", "Call failed: Unknown method")
        return subprocess.CompletedProcess(command, 0, "", "")

    def lock(self) -> None:
        self.locked_at = self.now

    def unlock_with_the_password(self) -> None:
        self.locked_at, self.last = None, self.now


class Evening(Rig):
    """The program's own loop from 1000 s on; the plan says what happens at which second. The kernel's side is Rig's."""

    def __init__(self, tmp_path, after: float = 300, pads=("event1",)):
        super().__init__(load(), tmp_path, {})
        self.plan, self.plugged = [], 0
        for pad in pads:
            self.plug(pad)
        self.desktop = Desktop(self.now, after)
        self.poke = lambda: self.m.run_poke(run=self.desktop.bus)
        self.program = self.watcher()

    def plug(self, pad: str) -> None:
        self.plugged += 1
        self.add(pad, CONTROLLER, ident=(3392, self.plugged))                                # the kernel makes a new inode each time

    def pull(self, pad: str) -> None:
        self.remove(pad)
        os.close(self.pipes.pop(pad))

    def report(self, pad: str, *events: bytes) -> None:
        if pad in self.pipes:                                                                # nobody hears what a controller says before it is opened
            self.send(pad, *events, ev(EV_SYN, 0, 0))

    def press(self, pad: str = "event1") -> None:
        self.report(pad, ev(EV_KEY, BTN_SOUTH, 1), ev(EV_SYN, 0, 0), ev(EV_KEY, BTN_SOUTH, 0))

    def rest(self, pad: str, turn: int) -> None:
        """What a controller on the table says: sticks a little off their middle that never stand quite still."""
        self.report(pad, ev(EV_ABS, ABS_X, 900 + 700 * (turn % 2)), ev(EV_ABS, ABS_Y, -1100 + 500 * (turn % 3)), ev(EV_ABS, ABS_Z, 12 + turn % 4))

    def every(self, seconds: float, start: float, end: float, what) -> None:
        for turn in range(int((end - start) // seconds) + 1):
            self.plan.append((start + turn * seconds, lambda turn=turn: what(turn)))

    def goes_on_until(self, end: float) -> None:
        class Over(Exception):
            pass

        self.plan.sort(key=lambda x: x[0])

        def wait(fds, _w, _x, timeout):
            if self.now >= end:
                raise Over
            self.now = max(self.now, min(self.now + timeout, end, *(at for at, _ in self.plan[:1])))
            self.desktop.time_passes(self.now)
            while self.plan and self.plan[0][0] <= self.now:
                self.plan.pop(0)[1]()
            return select.select(fds, [], [], 0)
        with pytest.raises(Over):
            self.program.run(wait)


@pytest.mark.parametrize("after", [60, 900], ids=["locks after a minute", "locks after 15 minutes"])
def test_play_holds_the_lock_off_and_the_configured_time_counts_from_its_end(tmp_path, after):
    """Two hours with a press every 40 s. Then the controller lies on the table, and the lock comes when the settings say, at most the 5 s later that the program may keep a call back."""
    pc = Evening(tmp_path, after)                                                            # noqa: F811
    end = 1000 + 7200
    pc.every(40, 1010, end, lambda turn: pc.press())
    pc.every(1, end + 1, end + 2000, lambda turn: pc.rest("event1", turn))
    pc.goes_on_until(end)
    assert pc.desktop.locked_at is None and len(pc.desktop.heard) >= 180
    pc.goes_on_until(end + 2000)
    last_press = 1010 + 40 * ((end - 1010) // 40)
    assert last_press + after <= pc.desktop.locked_at <= last_press + after + 5


def test_the_same_play_locks_the_screen_where_the_program_does_not_run(tmp_path):
    """The control for the test above: it is the program that holds the lock off, not the stand-in."""
    pc = Evening(tmp_path)                                                                   # noqa: F811
    pc.program.scan = lambda: None
    pc.every(40, 1010, 3000, lambda turn: pc.press())
    pc.goes_on_until(3000)
    assert pc.desktop.locked_at == 1300 and not pc.desktop.heard


@pytest.mark.parametrize("second_press", [None, 3602], ids=["one press before", "a call still owed"])
def test_a_controller_that_leaves_takes_its_activity_with_it(tmp_path, second_press):
    """Play, and then the battery is empty: at most the one call that was still owed, and the lock comes on time. The controller comes back, is used, and counts again."""
    pc = Evening(tmp_path)                                                                   # noqa: F811
    pc.every(20, 1010, 3600, lambda turn: pc.press())
    pc.plan.append((3600.5, pc.press))
    if second_press:
        pc.plan.append((second_press, pc.press))
    pc.plan.append((3602.5, lambda: pc.pull("event1")))
    last = second_press or 3600.5
    pc.goes_on_until(5000)
    assert last + 300 <= pc.desktop.locked_at <= last + 305
    assert not pc.program.devices and pc.closed == ["event1"]
    pc.desktop.unlock_with_the_password()
    pc.plug("event1")
    pc.every(100, 5010, 7000, lambda turn: pc.press())
    pc.goes_on_until(7000)
    assert pc.desktop.locked_at is None


@pytest.mark.parametrize("what", ["on the table", "two of them", "comes back every minute"])
def test_a_controller_that_nobody_touches_does_not_hold_the_lock_off(tmp_path, what):
    """Its sticks tremble all the time. Two of them: the real one, and the one that Steam makes from it. Or it goes and comes back every minute. A button afterwards counts, so it was heard all along."""
    pads = ("event1", "event2") if what == "two of them" else ("event1",)
    pc = Evening(tmp_path, pads=pads)                                                        # noqa: F811
    pc.plan.append((1010, pc.press))
    if what == "comes back every minute":
        pc.every(60, 1060, 3000, lambda turn: pc.pull("event1"))
        pc.every(60, 1065, 3005, lambda turn: pc.plug("event1"))
    pc.every(1, 1011, 3000, lambda turn: [pc.rest(pad, turn) for pad in pads])
    pc.goes_on_until(3010)
    assert 1310 <= pc.desktop.locked_at <= 1315 and len(pc.desktop.heard) == 1
    assert pc.opened.count("event1") > 30 or what != "comes back every minute"
    pc.desktop.unlock_with_the_password()
    pc.plan.append((3200, lambda: pc.press(pads[-1])))
    pc.goes_on_until(3400)
    assert pc.desktop.locked_at is None and len(pc.desktop.heard) == 2


def test_a_screen_locked_by_hand_stays_locked_whatever_the_controller_does(tmp_path):
    """In the middle of play somebody locks the screen. Ten minutes of presses, a controller that goes and comes back, and more presses: locked since then. The only thing that ever reaches the desktop is "somebody is
    there", which wakes the screen and opens nothing. After the password play holds the lock off as before, and its end does not."""
    pc = Evening(tmp_path)                                                                   # noqa: F811
    pc.every(7, 1005, 1500, lambda turn: pc.press())
    pc.plan += [(1503, pc.press), (1503.5, pc.desktop.lock)]                                 # a call for the press at 1503 is still owed
    pc.every(7, 1510, 2100, lambda turn: pc.press())
    pc.plan += [(2110, lambda: pc.pull("event1")), (2120, lambda: pc.plug("event1"))]
    pc.every(7, 2130, 2200, lambda turn: pc.press())
    pc.goes_on_until(1503.5)
    before = len(pc.desktop.heard)
    pc.goes_on_until(2200)
    assert pc.desktop.locked_at == 1503.5
    assert len(pc.desktop.heard) > before + 50 and all(asked == COUNTS_AS_INPUT for asked in pc.desktop.heard)
    pc.desktop.unlock_with_the_password()
    pc.every(100, 2210, 3500, lambda turn: pc.press())
    pc.goes_on_until(3500)
    assert pc.desktop.locked_at is None
    pc.goes_on_until(4500)
    assert 3410 + 300 <= pc.desktop.locked_at <= 3410 + 400 + 5
