"""Where the buttons of a controller are: which code is the one for yes, for back and so on.

A driver made for a controller gives each button the code of its place or its name. Without one Linux only counts: the first button of the maker's list is BTN_SOUTH, wherever it is and
whatever is printed on it, and a controller that calls itself a joystick counts from BTN_TRIGGER. So three things are asked, in this order:

  1. the driver, where its codes are known here.
  2. SDL's list by the maker's and product number, which the build took out of the base's library (packaging/console/controllers.py), and its list of what is a PlayStation or Nintendo
     controller: everything made for those consoles by cable counts its buttons in the same order.
  3. the codes themselves. A controller that leaves codes out, or has fifteen buttons and more, means their names. For any other the order that most have is taken.

The axes X and Y are the stick or the d-pad of a game pad. On what calls itself a joystick they may as well be a pedal, which rests at one end of its way: there pad.py looks where they rest.
"""
from __future__ import annotations

import re
import struct
from pathlib import Path
from typing import NamedTuple

TABLE = Path("/usr/share/tgos/console/controllers.txt")
SOUTH, EAST, C, NORTH, WEST, Z = range(0x130, 0x136)                 # linux/input-event-codes.h, BTN_*
RIGHT_TRIGGER, START, CENTER, RIGHT_STICK = 0x139, 0x13b, 0x13c, 0x13e
JOYSTICK = 0x120                                                    # BTN_JOYSTICK, where SDL begins to count
STICK = {0x00, 0x01}                                                # ABS_X and ABS_Y
HOME = 0xac                                                         # KEY_HOMEPAGE: the center button of an Xbox One S controller over Bluetooth, and of many made for Android
NAMED = frozenset({SOUTH, EAST, NORTH, WEST, *range(0x136, 0x13f), HOME})
DPAD = {0x220: (0, -1), 0x221: (0, 1), 0x222: (-1, 0), 0x223: (1, 0)}
DRIVERS = {"playstation": "playstation", "sony": "playstation", "nintendo": "nintendo", "xpad": "xbox", "hid-steam": "steam"}      # whose codes are known here, and what is printed on the buttons
ARROWS = {0x1102, 0x1142}                                           # Valve's controller of 2015, by cable and by its receiver: Start is an arrow there. The later ones and the Steam Deck have three lines
MOST = {"a": "b1", "b": "b2", "x": "b0", "y": "b3", "start": "b9", "guide": "b12"}      # left, bottom, right, top: 86 of SDL's 243 lines for controllers without a driver
AIMS = ("leftx", "lefty", "dpup", "dpdown", "dpleft", "dpright")         # what SDL's lines call the stick and the d-pad
EVIOCGID, EVIOCGNAME = 0x80084502, 0x80804506                       # _IOR('E', 0x02, struct input_id), _IOC(_IOC_READ, 'E', 0x06, 128)


class Number(NamedTuple):
    """What a controller says it is."""
    bus: int = 0
    maker: int = 0
    product: int = 0
    version: int = 0
    name: bytes = b""


class Layout(NamedTuple):
    does: dict[int, str]                # code -> yes, back, more (the top one), x (the left one), start, center
    dpad: dict[int, tuple[int, int]]    # a d-pad that is made of four buttons
    kind: str                           # whose signs the buttons carry: xbox, playstation, nintendo, steam, steam-2015
    stick: frozenset[int]               # which of its axes X and Y may be a stick or a d-pad
    sure: bool                          # and are one. False: it may be a pedal, and where it rests has to say
    hat: bool = True                    # the axes called hat are a d-pad. On Valve's controllers they say where a finger lies on the left pad, and the d-pad is four buttons


def number(fd: int, ioctl) -> Number:
    try:
        said = struct.unpack_from("@4H", ioctl(fd, EVIOCGID, bytes(8)))
        return Number(*said, bytes(ioctl(fd, EVIOCGNAME, bytes(128))).split(b"\0")[0])
    except OSError:
        return Number()


def checksum(name: bytes) -> int:
    """Of the name, as SDL has it for controllers that share a number (CRC-16/ARC)."""
    crc = 0
    for byte in name:
        crc ^= byte
        for _ in range(8):
            crc = crc >> 1 ^ (0xA001 if crc & 1 else 0)
    return crc


class Known:
    """SDL's lines, and which numbers are PlayStation or Nintendo controllers. Without the file nothing is known, and the codes decide."""

    def __init__(self, path: Path | None = None):
        try:
            rows = [row for row in (path or TABLE).read_text(encoding="utf-8", errors="replace").splitlines() if not row.startswith("#")]
        except OSError:
            rows = []
        self.lines = [row for row in rows if "," in row]
        self.makes = dict(row.split() for row in rows if "," not in row and row.count(" ") == 1)

    def make(self, its: Number) -> str:
        return self.makes.get(f"{its.maker:04x}:{its.product:04x}", "")

    def line(self, its: Number) -> dict[str, str]:
        """As SDL looks it up (SDL_gamepad.c): the line with the same version, else the first one with any version."""
        body = struct.pack("<6H", its.maker, 0, its.product, 0, its.version, 0) if its.maker else its.name[:11].ljust(12, b"\0")
        mine, best = struct.pack("<2H", its.bus, 0).hex() + body.hex(), ""
        for length in (32, 24) if its.maker and its.product else (32,):
            for line in self.lines:
                if line[:4] + "0000" + line[8:length] == mine[:length]:
                    check = re.search(r",crc:([0-9a-f]{4}),", line)
                    if check and int(check[1], 16) == checksum(its.name):
                        return parts(line)
                    if not check:
                        best = best or line
            if best:
                return parts(best)
        return {}


def parts(line: str) -> dict[str, str]:
    """SDL's line as a dictionary. A controller with two center buttons has both under "guide"."""
    found: dict[str, str] = {}
    for part in line.split(",")[2:]:
        name, _, value = part.partition(":")
        found[name] = f"{found[name]} {value}" if name in found else value
    return found


def layout(driver: str = "", keys=NAMED, axes=(), its: Number = Number(), known: Known | None = None) -> Layout:
    """KEYS and AXES: the codes that the device has."""
    make, line = known.make(its) if known else "", {}
    counted = {SOUTH, C, Z} <= set(keys) or JOYSTICK in keys and SOUTH not in keys                          # no code left out
    if driver not in DRIVERS:
        line = known.line(its) if known and make != "switch" else {}     # SDL's line for one of these goes by what is printed on the buttons, and they are all alike
        if not line and counted and (make in ("switch", "playstation") or RIGHT_STICK not in keys):
            line = MOST
    letters = "!SDL_GAMECONTROLLER_USE_BUTTON_LABELS" in line.get("hint", "")          # SDL's way to say that A is on the right
    kind = DRIVERS.get(driver) or ("nintendo" if letters or make == "switch" else make or "xbox")
    codes = [code for code in sorted(keys) if code >= JOYSTICK] + [code for code in sorted(keys) if code < JOYSTICK]       # the order in which SDL numbers them

    def at(name: str) -> set[int]:
        return {codes[int(n)] for n in re.findall(r"\bb(\d+)", line.get(name, "")) if int(n) < len(codes)}

    if line:
        bottom, right, left, top, start, center = (at(name) for name in ("a", "b", "x", "y", "start", "guide"))
        center = center or {CENTER} - set().union(*(at(name) for name in line))
    else:
        bottom, right, left, top, start, center = {SOUTH}, {EAST}, {WEST}, {NORTH}, {START}, {CENTER}
        if kind in ("xbox", "steam"):
            left, top = top, left       # BTN_X, the left one there, is the same code as BTN_NORTH
    yes, no = (right, bottom) if kind == "nintendo" else (bottom, right)       # its A is on the right, and that is what its players press for yes
    no = no or at("back") or left                                              # Atari's has no second one, but a button that is called back
    if driver == "nintendo" and (NORTH not in keys or C in keys):
        yes, no = bottom, right         # on the ones for NES and Nintendo 64 hid-nintendo gives A the first code
    elif driver == "nintendo" and Z in keys and RIGHT_TRIGGER not in keys:
        yes, no, left = left, bottom, right                                    # the one for Genesis: A, B, C in a row
    does = {}
    for what, which in (("x", left), ("more", top), ("start", start), ("back", no), ("yes", yes), ("center", center | {HOME})):
        does |= {code: what for code in which if code in keys}
    dpad = {code: way for name, way in (("dpup", (0, -1)), ("dpdown", (0, 1)), ("dpleft", (-1, 0)), ("dpright", (1, 0))) for code in at(name)}
    plain = len(codes) > 3 and set(axes) == STICK                              # buttons, X and Y and nothing else: that is its d-pad
    sure = driver in DRIVERS or bool(make) or SOUTH in keys and JOYSTICK not in keys or plain

    def uses(names) -> set[int]:
        return {int(n) for name in names for n in re.findall(r"\ba([01])\b", line.get(name, ""))}       # SDL numbers the axes in the order of their codes, so X and Y are the first two
    pedals = uses(line.keys() - {*AIMS}) - uses(AIMS) if STICK <= set(axes) else set()
    if kind == "steam" and its.product in ARROWS:
        kind = "steam-2015"
    return Layout(does, {code: way for code, way in DPAD.items() if code in keys} | dpad, kind, frozenset(STICK - pedals if codes or sure else ()), sure, driver != "hid-steam")
