"""What of a controller is console mode's alone.

The center button, for as long as console mode is open. Steam reads every controller too: for as long as that button is down its shortcuts work (B held quits the game, Y turns
the controller off), and its own setting for the button doesn't end that.

The kernel keeps a table for such a controller: which code each of its buttons has. udev changes it for keyboards, and we change two lines of it for as long as console mode is open. Xbox controllers over Bluetooth
announce fifteen buttons and have thirteen: "button 3" is one that nobody can press, and its code is BTN_C. The center button and this one swap their codes. The controller has the same list of buttons as before, so
whoever opens it finds everything at its place, and nothing is made up, held back or grabbed. A press of the center button is BTN_C then, which means nothing to Steam and to games, and which we listen for.

`give` puts both back. It goes by what the table says and not by what somebody remembers, so it can also be done after a crash. The kernel forgets the change when the controller disconnects.

Not for Xbox controllers by cable or by Microsoft's receiver, nor for PlayStation's and Nintendo's: their drivers have no such table (docs/decisions.md, D-614).

And all of it, for as long as the menu lies over a game (`hold`; D-615). The game stays the window in use there, because many a game leaves the full screen when it isn't anymore, and so it would hear every press
that is meant for the menu. The kernel gives the events of a controller to one program alone when that program asks for it (EVIOCGRAB), and to everybody again when it lets go, closes the file or ends in
whatever way. Nobody hears anything that wasn't pressed. While somebody plays, nothing is held.
"""
from __future__ import annotations

import fcntl
import os
import signal
import struct
import sys
from pathlib import Path

from .buttons import C, CENTER, HOME, number
from .devices import HELPER, helper

READ, WRITE = 0x80284504, 0x40284504            # EVIOCGKEYCODE_V2, EVIOCSKEYCODE_V2: _IOR and _IOW('E', 0x04, struct input_keymap_entry)
GRAB = 0x40044590                               # EVIOCGRAB: _IOW('E', 0x90, int)
HANGS = 8.0                                     # seconds that this program may stand still while it holds a controller
LINE = struct.Struct("@BBHI32s")                # flags, length of the scan code, index, code, scan code
BY_INDEX = 1
LINES = 512                                     # the kernel says where the table ends. No controller is near this
SPARE = 0x90003                                 # "button 3", as the controller calls it
HAS = {(5, 0x045e, 0x0b13): (0x9000d, CENTER), (5, 0x045e, 0x0b20): (0x9000d, CENTER), (5, 0x045e, 0x02fd): (0xc0223, HOME)}      # Bluetooth, maker, product: the center button, as the controller calls it, and its code


def table(fd: int, ioctl=fcntl.ioctl) -> list[tuple[int, int]]:
    """The controller's own number of each button, and the code that Linux gives it."""
    found = []
    for index in range(LINES):
        try:
            _flags, size, _index, code, scan = LINE.unpack(ioctl(fd, READ, LINE.pack(BY_INDEX, 32, index, 0, b"")))
        except OSError:
            break
        if code:
            found.append((int.from_bytes(scan[:size], sys.byteorder), code))
    return found


def put(fd: int, scan: int, code: int, ioctl=fcntl.ioctl) -> None:
    ioctl(fd, WRITE, LINE.pack(0, 4, 0, code, scan.to_bytes(4, sys.byteorder)))


def lines(fd: int, ioctl) -> tuple[int, int, list[int], list[int], list[int]] | None:
    """The center button and its code, the codes that it and the spare one have now, and those of all others. None: not such a controller."""
    its = number(fd, ioctl)
    if (its.bus, its.maker, its.product) not in HAS:
        return None
    button, code = HAS[its.bus, its.maker, its.product]
    now = table(fd, ioctl)
    return button, code, [c for scan, c in now if scan == button], [c for scan, c in now if scan == SPARE], [c for scan, c in now if scan not in (button, SPARE)]


def take(fd: int, ioctl=fcntl.ioctl) -> bool:
    """The center button has the spare code from now on. False: it stays as it is, with a controller that has no such table, or another one than we know."""
    found = lines(fd, ioctl)
    if not found:
        return False
    button, code, now, spare, others = found
    if {C, code} & set(others):
        return False
    if (now, spare) == ([C], [code]):
        return True                             # already: our program has crashed, and here is the next one
    if (now, spare) != ([code], [C]):
        give(fd, ioctl)
        return False
    try:
        put(fd, button, C, ioctl)               # first: a button that is held comes up for everybody in this moment, by the kernel's own rule
        put(fd, SPARE, code, ioctl)
        return True
    except OSError:
        give(fd, ioctl)
        return False


def taken(fd: int, ioctl=fcntl.ioctl) -> bool:
    """Whether something of ours stands in the table, all of it or a half. What somebody else has changed there isn't."""
    found = lines(fd, ioctl)
    if not found:
        return False
    _button, code, now, spare, others = found
    return len(now) == len(spare) == 1 and not {C, code} & set(others) and {*now, *spare} <= {C, code} and (now, spare) != ([code], [C])


def give(fd: int, ioctl=fcntl.ioctl) -> bool:
    """Both have their own codes again. True: something had to be put back."""
    if not taken(fd, ioctl):
        return False
    button, code = lines(fd, ioctl)[:2]
    try:
        put(fd, button, code, ioctl)
        put(fd, SPARE, C, ioctl)
    except OSError:                             # the controller is gone, and the change with it
        return False
    return True


def hold(fd: int, on: bool, ioctl=fcntl.ioctl) -> bool:
    """Nobody else hears this controller from now on, or everybody does. False: another program has it for itself already."""
    try:
        ioctl(fd, GRAB, int(on))
    except OSError:
        return False
    return True


def only(node: str, sys_input: Path = Path("/sys/class/input"), dev: Path = Path("/dev")) -> bool:
    """Whether everybody hears this controller where we do. Steam and Proton may read a PlayStation controller in another way, past its buttons as Linux tells them, and there nobody can hold it."""
    return not any(os.access(dev / raw.name, os.R_OK) for raw in (sys_input / Path(node).name).glob("device/device/hidraw/hidraw*"))


def alarm(on) -> None:
    """The kernel ends this program in a while, and a controller that it holds is everybody's again. Whoever isn't stuck puts that off in time."""
    signal.setitimer(signal.ITIMER_REAL, HANGS if on else 0)


def close(fd: int) -> None:
    """How the program that listens closes a controller, for whatever reason."""
    try:
        give(fd)
    finally:
        os.close(fd)


def back(path: Path = HELPER) -> int:
    """Console mode has ended, in whatever way: every controller has its center button again. How many had to be put back."""
    about = helper(path)
    done = 0
    devices = about.Watcher(poke=lambda: (True, ""))
    devices.scan()
    for node, opened in list(devices.devices.items()):
        done += give(opened[0])
        devices.close(node)
    return done
