"""The console mode's controller (tgos.console.pad): what the events of a controller mean, and what is heard while a game is in front or the PC is locked."""
import gc
import os
import random
import struct
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from consolebus import Bus
from tgos.console import buttons as T
from tgos.console import devices as D
from tgos.console import own as O
from tgos.console import pad as P

ROOT = Path(__file__).resolve().parents[1]
ABOUT = P.helper(ROOT / "image/files/usr/libexec/tgos/tgos-controller-activity")
KEY, ABS = P.EV_KEY, P.EV_ABS
XBOX = {0: [-32768, 32767, 0, 1], 1: [-32768, 32767, 0, 1], P.HAT_X: [-1, 1, 0, 1], P.HAT_Y: [-1, 1, 0, 1]}
SONY = {0: [0, 255, 128, 1], 1: [0, 255, 127, 1], P.HAT_X: [-1, 1, 0, 1], P.HAT_Y: [-1, 1, 0, 1]}


A, B, NORTH, WEST, START, CENTER, HOME = 0x130, 0x131, 0x133, 0x134, 0x13b, 0x13c, 0xac


def one(axes=XBOX, driver="xpad", **more):
    return P.Pad({k: list(v) for k, v in axes.items()}, T.layout(driver, axes=axes, **more))


def test_the_d_pad_moves_once_and_goes_on_when_it_is_held():
    pad = one()
    assert pad.event(ABS, P.HAT_X, 1, 0.0) == [("go", 1, 0)]
    assert pad.held(0.41) == [] and pad.held(0.42) == [("go", 1, 0)] and pad.held(0.43) == [] and pad.held(0.54) == [("go", 1, 0)]
    assert pad.held(9.0) == [("go", 1, 0)] and pad.held(9.01) == []           # after a stall nothing is made up for
    assert pad.event(ABS, P.HAT_X, 0, 9.1) == [] and pad.held(20.0) == []


@pytest.mark.parametrize("axes, far, middle", [(XBOX, 32767, 0), (SONY, 255, 128)])
def test_the_stick_moves_once_and_a_trembling_hand_does_not_move_twice(axes, far, middle):
    pad = one(axes)
    span = far - middle
    assert pad.event(ABS, 0, middle + span // 3, 0) == []                      # not far enough
    assert pad.event(ABS, 0, far, 0) == [("go", 1, 0)]
    for share in (0.5, 0.6, 0.45, 0.54, 0.4, 0.9):
        assert pad.event(ABS, 0, middle + int(span * share), 0) == []         # still the same push
    assert pad.event(ABS, 0, middle, 0) == [] and pad.event(ABS, 0, far, 0) == [("go", 1, 0)]


def test_the_diagonal_does_not_jump_between_two_directions():
    pad = one()
    assert pad.event(ABS, 0, 30000, 0) == [("go", 1, 0)]
    assert pad.event(ABS, 1, 29000, 0) == [] and pad.event(ABS, 1, 31000, 0) == []
    assert pad.event(ABS, 0, 9000, 0) == [("go", 0, 1)]


@pytest.mark.parametrize("driver, yes, no, more, other", [("xpad", 0x130, 0x131, 0x134, 0x133), ("microsoft", 0x130, 0x131, 0x134, 0x133),
                                                          ("playstation", 0x130, 0x131, 0x133, 0x134), ("nintendo", 0x131, 0x130, 0x133, 0x134),
                                                          ("hid-steam", 0x130, 0x131, 0x134, 0x133)])
def test_the_buttons_of_each_maker(driver, yes, no, more, other):
    pad = one(driver=driver)
    assert pad.event(KEY, yes, 1, 0) == [("press", True)] and pad.event(KEY, yes, 2, 0) == [] and pad.event(KEY, yes, 0, 0) == [("press", False)]
    assert pad.event(KEY, no, 1, 0) == [("key", "back")] and pad.event(KEY, no, 0, 0) == []
    assert pad.event(KEY, more, 1, 0) == [("key", "more")] and pad.event(KEY, other, 1, 0) == [("key", "x")]
    assert pad.event(KEY, CENTER, 1, 0) == [] and pad.event(KEY, CENTER, 0, 0.1) == [("key", "center")] and pad.event(KEY, START, 1, 0) == [("key", "start")]
    assert pad.kind == {"playstation": "playstation", "nintendo": "nintendo", "hid-steam": "steam"}.get(driver, "xbox")


# what drivers/hid/hid-steam.c of Linux 7.3 gives each of Valve's controllers: BTN_THUMB and BTN_THUMB2 are a finger on a pad, and the "hats" are where it lies there
VALVE = {*range(0x130, 0x132), 0x133, 0x134, *range(0x136, 0x13f), *range(0x220, 0x224), 0x121, 0x122, 0x2c0, 0x2c1}


@pytest.mark.parametrize("product, kind", [(0x1102, "steam-2015"), (0x1142, "steam-2015"), (0x1205, "steam"), (0x1302, "steam"), (0x1303, "steam"), (0x1304, "steam"), (0x1305, "steam")])
@pytest.mark.parametrize("listed", [True, False])
def test_valves_own_controllers(product, kind, listed, known):
    axes = {code: [-32767, 32767, 0, 0] for code in (0x00, 0x01, 0x03, 0x04, 0x10, 0x11, 0x12, 0x13)}
    its = T.layout("hid-steam", VALVE, axes, T.Number(3, 0x28de, product, 0x111, b"Steam Controller"), known if listed else None)
    assert (its.kind, its.does) == (kind, {0x130: "yes", 0x131: "back", 0x133: "x", 0x134: "more", START: "start", CENTER: "center"}) and its.sure
    pad = P.Pad(axes, its)
    pad.rest(axes)
    assert pad.event(ABS, 0x10, 9000, 0) == [] == pad.event(ABS, 0x11, -32767, 0)           # a thumb rests on the left pad
    assert pad.event(KEY, 0x223, 1, 0) == [("go", 1, 0)] and pad.event(KEY, 0x223, 0, 0) == []        # and presses it down
    assert pad.event(ABS, 0, 32767, 1) == [("go", 1, 0)]
    assert not {0x10, 0x11} & pad.wanted(True)[1] and pad.wanted(False) == ({CENTER}, set())


def test_what_was_held_before_we_listen_does_not_count():
    pad = one()
    pad.rest({0: [-32768, 32767, 32000, 1], 1: [-32768, 32767, 0, 1]})        # a player runs to the right and presses the center button
    assert pad.event(ABS, 0, 31000, 0) == [] and pad.held(5) == []
    assert pad.event(ABS, 0, 0, 0) == [] and pad.event(ABS, 0, 32000, 0) == [("go", 1, 0)]


# Some of the lines that the build takes out of SDL 3.4.22, and its numbers of controllers made for the consoles
SDL = [
    "03000000c82d00001590000011010000,8BitDo N30 Pro 2,a:b1,b:b0,back:b10,dpdown:h0.4,dpleft:h0.8,dpright:h0.2,dpup:h0.1,guide:b2,leftx:a0,lefty:a1,start:b11,x:b4,y:b3,hint:!SDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1,",
    "03000000790000001100000010010000,Elecom Gamepad,crc:e86c,a:b2,b:b3,back:b6,dpdown:+a1,dpleft:-a0,dpright:+a0,dpup:-a1,leftshoulder:b4,rightshoulder:b5,start:b7,x:b0,y:b1,",
    "03000000341a000005f7000010010000,GameCube {HuiJia USB box},a:b1,b:b0,dpdown:b14,dpleft:b15,dpright:b13,dpup:b12,lefttrigger:a3,leftx:a0,lefty:a1,start:b9,x:b2,y:b3,",
    "030000000d0f00006600000011010000,HORIPAD 4 (PS4),a:b1,b:b2,back:b8,dpdown:h0.4,dpleft:h0.8,dpright:h0.2,dpup:h0.1,guide:b12,leftshoulder:b4,leftstick:b10,leftx:a0,lefty:a1,rightstick:b11,start:b9,x:b0,y:b3,",
    "030000000d0f0000aa00000011010000,HORI Real Arcade Pro,a:b2,b:b1,back:b8,dpdown:h0.4,dpleft:h0.8,dpright:h0.2,dpup:h0.1,guide:b12,leftx:a0,lefty:a1,start:b9,x:b3,y:b0,",
    "030000006d04000019c2000011010000,Logitech F710 Gamepad (DInput),a:b1,b:b2,back:b8,dpdown:h0.4,dpleft:h0.8,dpright:h0.2,dpup:h0.1,leftstick:b10,leftx:a0,lefty:a1,rightstick:b11,start:b9,x:b0,y:b3,",
    "050000007e0500000920000001000000,Nintendo Switch Pro Controller,a:b1,b:b0,back:b8,guide:b12,leftx:a0,lefty:a1,start:b9,x:b3,y:b2,hint:!SDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1,",
    "050000007e0500000920000001800000,Nintendo Switch Pro Controller,a:b0,b:b1,back:b9,guide:b11,leftx:a0,lefty:a1,start:b10,x:b3,y:b2,hint:!SDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1,",
    "03000000790000001100000010010000,Retrolink SNES Controller,a:b2,b:b1,back:b8,dpdown:+a1,dpleft:-a0,dpright:+a0,dpup:-a1,leftshoulder:b4,rightshoulder:b5,start:b9,x:b3,y:b0,hint:!SDL_GAMECONTROLLER_USE_BUTTON_LABELS:=1,",
    "050000005e040000fd02000003090000,Xbox One Wireless Controller,a:b0,b:b1,back:b15,dpdown:h0.4,dpleft:h0.8,dpright:h0.2,dpup:h0.1,guide:b12,guide:b16,leftx:a0,lefty:a1,start:b11,x:b3,y:b4,",
    "03000000503200000110000000000000,Atari Classic Controller,a:b0,back:b2,dpdown:h0.4,dpleft:h0.8,dpright:h0.2,dpup:h0.1,guide:b4,start:b3,x:b1,",
    "030000004f04000055b6000000010000,Thrustmaster FGT Rumble 3-in-1,a:b1,b:b2,x:b0,y:b3,dpleft:h0.8,dpright:h0.2,dpup:h0.1,dpdown:h0.4,leftx:a0,lefttrigger:a1~,righttrigger:a2~,back:b8,start:b9,guide:b12,",
    "03000000c01600008704000011010000,Serial/Keyboard/Mouse/Joystick,a:b0,b:b2,back:b4,dpdown:h0.4,dpleft:h0.8,dpright:h0.2,dpup:h0.1,leftx:a1,lefty:a0,start:b5,x:b1,y:b3,",
    # two lines where SDL forgot the comma between them, so they are one text in the library
    "03000000632500007805000011010000,Retro Fighters D6,a:b2,b:b1,back:b8,crc:80d7,guide:b12,leftx:a0,lefty:a1,start:b9,x:b3,y:b0"
    "03000000790000001600000011010000,Retro Fighters D6,a:b1,b:b2,back:b8,crc:80d7,leftx:a0,lefty:a1,start:b9,x:b0,y:b3,",
    "030000000d0f0000d800000072056800,HORI Real Arcade Pro S,a:b0,b:b1,back:b4,dpdown:h0.4,dpleft:h0.8,dpright:h0.2,dpup:h0.1,guide:b5,leftx:a0,lefty:a1,start:b6,x:b2,y:b3,",       # for a driver of SDL's own
]
MAKES = {(0x0f0d, 0x0066): 34, (0x0f0d, 0x00aa): 42, (0x0f0d, 0x00c1): 42, (0x146b, 0x0d02): 34, (0x054c, 0x05c4): 34, (0x054c, 0x0df2): 48, (0x045e, 0x028e): 31, (0x057e, 0x2009): 38}


def library(lines=SDL, makes=MAKES):
    """What the build looks at in libSDL3: the lines as strings, and the table of makes between other things."""
    table = b"".join(struct.pack("<HHIQ", product, maker, kind, 0) for (maker, product), kind in makes.items())
    return b"\x7fELF\1\0a:b0,b:b1,no number\0" + b"\0".join(line.encode() for line in lines) + bytes(24) + table + bytes(40)


@pytest.fixture
def known(tmp_path):
    """The file as the build writes it, from a library that has what the build asks for."""
    (tmp_path / "usr/lib64").mkdir(parents=True)
    more = [f"0300000011110000{n:02x}00000011010000,Made-up,a:b1,b:b2," for n in range(100)]
    (tmp_path / "usr/lib64/libSDL3.so.0").write_bytes(library(SDL + more, MAKES | {(0x1111, n): 33 for n in range(50)}))
    subprocess.run([sys.executable, "-I", "-B", str(ROOT / "packaging/console/controllers.py"), str(tmp_path), str(tmp_path / "controllers.txt")], check=True)
    return T.Known(tmp_path / "controllers.txt")


def meaning(pad):
    """Which of its buttons does what, by the numbers from its first one."""
    first = min((code for code in pad.does if code >= 0x120), default=0) & ~0xf
    return {what: [code - first if code >= 0x120 else hex(code) for code in sorted(pad.does, key=lambda code: (code < 0x120, code)) if pad.does[code] == what] for what in pad.does.values()}


COUNTED = frozenset(range(0x130, 0x13e))            # fourteen buttons, counted by Linux
BY_CABLE = {"x": [0], "yes": [1], "back": [2], "more": [3], "start": [9], "center": [12]}
ON_THE_RIGHT = BY_CABLE | {"yes": [2], "back": [1]}


@pytest.mark.parametrize("driver, its, keys, does, kind", [
    ("hid-generic", (3, 0x0f0d, 0x0066, 0x111), COUNTED, BY_CABLE, "playstation"),                                           # HORIPAD 4
    ("hid-generic", (3, 0x0f0d, 0x0066, 0x999), COUNTED, BY_CABLE, "playstation"),                                           # the same with another version
    ("hid-generic", (3, 0x0f0d, 0x0066, 0x111), range(0x120, 0x12d), BY_CABLE, "playstation"),                               # one that calls itself a joystick
    ("hid-generic", (3, 0x146b, 0x0d02, 0x111), range(0x130, 0x13f), BY_CABLE, "playstation"),                               # without a line, but made for the PlayStation 4
    ("hid-generic", (3, 0x0f0d, 0x00c1, 0x111), COUNTED, ON_THE_RIGHT, "nintendo"),                                          # made for the Switch, by cable
    ("hid-generic", (3, 0x0f0d, 0x00aa, 0x111), COUNTED, ON_THE_RIGHT, "nintendo"),                                          # SDL's line goes by the letters
    ("logitech", (3, 0x046d, 0xc219, 0x111), range(0x130, 0x13c), {k: v for k, v in BY_CABLE.items() if k != "center"}, "xbox"),       # F710, switch on D
    ("hid-generic", (3, 0x2dc8, 0x9015, 0x111), range(0x130, 0x140), {"yes": [0], "back": [1], "more": [3], "x": [4], "start": [11], "center": [2]}, "nintendo"),       # 8BitDo N30 Pro 2
    ("hid-generic", (3, 0x2dc8, 0x9015, 0x222), range(0x130, 0x140), {"yes": [0], "back": [1], "more": [3], "x": [4], "start": [11], "center": [2]}, "nintendo"),       # and with another version
    ("hid-generic", (3, 0x3250, 0x1001, 0x111), range(0x120, 0x125), {"yes": [0], "back": [2], "x": [1], "start": [3], "center": [4]}, "xbox"),              # Atari's says no b
    ("hid-generic", (3, 0x2563, 0x0578, 0x111, b"Joy-Con (R)"), COUNTED, BY_CABLE, "xbox"),                                  # another controller with the number of the D6
    ("hid-generic", (3, 0x0f0d, 0x00d8, 0x111), COUNTED, BY_CABLE, "xbox"),                                                  # only SDL's own driver counts them as its line says
    ("hid-generic", (3, 0x1a34, 0xf705, 0x110), range(0x130, 0x140), {"yes": [1], "back": [0], "x": [2], "more": [3], "start": [9]}, "xbox"),       # its d-pad's up is number 12
    ("hid-generic", (3, 0x0079, 0x0011, 0x110, b"SNES"), range(0x120, 0x12a), {"yes": [1], "back": [2], "x": [3], "more": [0], "start": [9]}, "nintendo"),
    ("microsoft", (5, 0x045e, 0x02fd, 0x903), {*range(0x130, 0x13f), 0x9e, HOME}, {"yes": [0], "back": [1], "x": [3], "more": [4], "start": [11], "center": [12, "0xac"]}, "xbox"),
    ("microsoft", (5, 0x045e, 0x0b05, 0x903), {*range(0x130, 0x13f), 0x9e, HOME}, {"yes": [0], "back": [1], "x": [3], "more": [4], "start": [11], "center": [12, "0xac"]}, "xbox"),
    ("", (5, 0x057e, 0x2009, 0x8001), T.NAMED - {HOME} | {0x135}, {"yes": [1], "back": [0], "more": [3], "x": [4], "start": [11], "center": [12]}, "nintendo"),       # a copy that a program made
    ("", (3, 0x054c, 0x0df2, 0x8111), T.NAMED - {HOME}, {"yes": [0], "back": [1], "x": [4], "more": [3], "start": [11], "center": [12]}, "playstation"),       # another copy: DualSense Edge
    ("hid-generic", (3, 0x1a2b, 0x3c4d, 0x111), COUNTED, BY_CABLE, "xbox"),                                                  # nobody lists it: the order that most have
    ("hid-generic", (3, 0x1a2b, 0x3c4d, 0x111), range(0x120, 0x12d), BY_CABLE, "xbox"),
    ("hid-generic", (5, 0x1a2b, 0x3c4d, 0x111), range(0x130, 0x13f), {"yes": [0], "back": [1], "x": [3], "more": [4], "start": [11], "center": [12]}, "xbox"),       # the order of Android
    ("xone-gip-gamepad", (0, 0, 0, 0), T.NAMED - {HOME}, {"yes": [0], "back": [1], "x": [3], "more": [4], "start": [11], "center": [12]}, "xbox"),
    ("playstation", (3, 0x054c, 0x0ce6, 0x8111), T.NAMED - {HOME}, {"yes": [0], "back": [1], "x": [4], "more": [3], "start": [11], "center": [12]}, "playstation"),
    ("nintendo", (5, 0x057e, 0x2007, 0x8001), {A, B, 0x136, 0x137, 0x13a, START}, {"yes": [0], "back": [1], "start": [11]}, "nintendo"),                    # the one for NES
    ("nintendo", (5, 0x057e, 0x2019, 0x8001), {*range(0x130, 0x13d)}, {"yes": [0], "back": [1], "more": [3], "x": [4], "start": [11], "center": [12]}, "nintendo"),     # Nintendo 64
    ("nintendo", (5, 0x057e, 0x201e, 0x8001), {A, B, NORTH, WEST, 0x135, 0x136, 0x137, 0x13a, START, CENTER}, {"yes": [4], "back": [0], "x": [1], "more": [3], "start": [11], "center": [12]}, "nintendo"),
])
def test_where_the_buttons_are(known, driver, its, keys, does, kind):
    pad = one(driver=driver, its=T.Number(*its), keys=frozenset(keys), known=known)
    assert meaning(pad) == does and pad.kind == kind


def test_controllers_with_the_same_number_are_told_apart_by_the_name(known):
    assert T.checksum(b"Joy-Con (R)") == 0xa06e and T.checksum(b"USB Gamepad") == 0xe86c                # SDL's own sums
    assert known.line(T.Number(3, 0x0079, 0x0011, 0x110, b"USB Gamepad"))["y"] == "b1" and known.line(T.Number(3, 0x0079, 0x0011, 0x110, b"SNES"))["y"] == "b0"


def test_two_lines_without_a_comma_between_them_are_two(known, monkeypatch):
    monkeypatch.setattr(T, "checksum", lambda name: 0x80d7)
    for its, does in (((3, 0x2563, 0x0578, 0x111), ON_THE_RIGHT | {"x": [3], "more": [0]}), ((3, 0x0079, 0x0016, 0x111), BY_CABLE)):
        pad = one(driver="hid-generic", its=T.Number(*its), keys=COUNTED, known=known)
        assert meaning(pad) == does


def test_without_the_list_the_codes_decide(tmp_path):
    known = T.Known(tmp_path / "not-there")
    assert meaning(one(driver="hid-generic", its=T.Number(3, 0x0f0d, 0x0066, 0x111), keys=COUNTED, known=known)) == BY_CABLE


def test_a_d_pad_of_buttons_in_the_makers_order(known):
    pad = one(driver="hid-generic", its=T.Number(3, 0x1a34, 0xf705, 0x110), keys=range(0x130, 0x140), known=known)
    assert pad.event(KEY, 0x13c, 1, 0) == [("go", 0, -1)] and 0x13c in pad.wanted(True)[0] and 0x13c not in pad.wanted(False)[0]


@pytest.mark.parametrize("lines, makes", [(SDL[:0], MAKES), (SDL, {})], ids=["no lines", "no numbers"])
def test_a_library_that_says_it_in_another_way_stops_the_build(tmp_path, lines, makes):
    (tmp_path / "usr/lib64").mkdir(parents=True)
    for data in (None, library(lines, makes)):
        if data:
            (tmp_path / "usr/lib64/libSDL3.so.0").write_bytes(data)
        p = subprocess.run([sys.executable, "-I", "-B", str(ROOT / "packaging/console/controllers.py"), str(tmp_path), str(tmp_path / "out")], capture_output=True, text=True)
        assert p.returncode != 0 and "SDL" in p.stderr and not (tmp_path / "out").exists()


def test_the_center_button_of_an_xbox_one_s_controller_over_bluetooth():
    pad = one(driver="microsoft")
    assert pad.event(KEY, HOME, 1, 0) == [] and pad.event(KEY, HOME, 0, 0.1) == [("key", "center")]
    assert pad.wanted(False) == ({CENTER, HOME}, set())


PEDALS = {0: [0, 255, 255, 1], 1: [0, 255, 255, 1], 2: [0, 255, 255, 1]}


@pytest.mark.parametrize("keys", [(), range(0x120, 0x12c)], ids=["pedals", "a wheel"])
def test_a_pedal_is_no_stick(keys):
    """A pedal rests at one end of its way. Without any button nobody even has to look where."""
    pad = one(PEDALS | {P.HAT_X: [-1, 1, 0, 1], P.HAT_Y: [-1, 1, 0, 1]}, "hid-generic", keys=frozenset(keys))
    pad.rest(PEDALS)
    for value in (0, 128, 255):
        assert pad.event(ABS, 1, value, 0) == pad.event(ABS, 0, value, 0) == pad.held(5) == []
    assert not T.layout("hid-generic", range(0x120, 0x140), PEDALS).sure                                   # a joystick with so many buttons that it has those of a game pad, too
    assert (1 in pad.wanted(True)[1]) == bool(keys) and pad.event(ABS, P.HAT_X, 1, 0) == [("go", 1, 0)]                # its d-pad is one


def test_a_d_pad_that_says_x_and_y_is_no_pedal(known):
    axes = {0: [0, 255, 127, 1], 1: [0, 255, 127, 1]}
    for its, list_ in ((T.Number(3, 0x0079, 0x0011, 0x110), known), (T.Number(), None)):
        pad = one(axes, "hid-generic", keys=frozenset(range(0x120, 0x12a)), its=its, known=list_)
        assert pad.event(ABS, 0, 255, 0) == [("go", 1, 0)]


def test_a_thumb_that_rolls_over_the_corner_of_four_single_buttons_goes_sideways():
    for sideways, way in ((0x223, 1), (0x222, -1)):
        for corner in (0x220, 0x221):
            pad = one(driver="sony", keys=T.NAMED | {*T.DPAD})
            assert pad.event(KEY, sideways, 1, 0) == [("go", way, 0)]
            assert pad.event(KEY, corner, 1, 0) == [] and pad.event(KEY, corner, 0, 0) == [] and pad.held(1) == [("go", way, 0)]


class Room:
    """Controllers as pipes, in place of the helper's Watcher."""

    def __init__(self, count=1):
        self.alarms = []
        self.devices, self.ends, self.said, self.masks, self.now, self.scans = {}, [], [], [], 0.0, 0
        self.is_, self.held = {}, []                    # held: each time a controller was taken away from everybody else, or given back
        for n in range(count):
            self.plug(n)
        self.pads = P.Pads(self, lambda *what: self.said.append(what), self, lambda: self.now, lambda fd, keys, axes: self.masks.append(bool(axes)))
    EVENT = ABOUT.EVENT

    def plug(self, n, axes=XBOX, driver="xpad", keys=T.NAMED, its=T.Number()):
        r, w = os.pipe2(os.O_NONBLOCK)
        self.is_[r] = self.is_[f"event{n}"] = SimpleNamespace(name=n, axes={k: list(v) for k, v in axes.items()}, driver=driver, keys=keys, its=its, down=set(), end=w)
        self.devices[f"/dev/input/event{n}"] = (r, n, self.is_[r].axes)
        self.ends.append(w)

    def ioctl(self, fd, request, room):
        its = self.is_[fd].its
        if request == O.GRAB:
            self.held.append((self.is_[fd].name, bool(room)))
            return 0
        if request == O.READ:
            raise OSError(22, "its driver has no such table")
        if request == D.EVIOCGKEY:                      # the kernel says which are down and throws the waiting events of buttons away (evdev.c, evdev_handle_get_val)
            try:
                os.write(self.is_[fd].end, b"".join(self.EVENT.pack(*e) for e in self.EVENT.iter_unpack(os.read(fd, 1 << 16)) if e[2] != KEY))
            except BlockingIOError:
                pass
            return bytes(sum(1 << code % 8 for code in self.is_[fd].down if code // 8 == at) for at in range(len(room)))
        return {T.EVIOCGID: struct.pack("@4H", *its[:4]), T.EVIOCGNAME: its.name.ljust(128, b"\0")}[request]

    def read_axes(self, fd, ioctl): return self.is_[fd].axes
    bits_from_bytes = staticmethod(ABOUT.bits_from_bytes)
    def fd_capabilities(self, fd, ioctl): return self.is_[fd].keys, set(self.is_[fd].axes), set()
    def driver_of(self, node): return self.is_[node.name].driver
    def scan(self): self.scans += 1
    def close(self, node): os.close(self.devices.pop(node)[0])

    def send(self, n, *events):
        os.write(self.ends[n], b"".join(self.EVENT.pack(0, 0, *e) for e in events))
        return self.pads.read(f"/dev/input/event{n}")


def ready(count=1, mode="all"):
    room = Room(count)
    room.pads.lock(False)
    room.pads.scan()
    room.pads.listen(mode)
    room.said.clear()
    return room


def test_over_a_game_only_the_center_button_is_told_and_the_kernel_is_asked_for_no_more():
    room = ready(mode="center")
    assert room.masks == [False]
    room.send(0, (KEY, A, 1), (ABS, 0, 32767), (ABS, P.HAT_X, 1), (KEY, B, 1), (KEY, CENTER, 1), (KEY, CENTER, 0))
    room.now = 9
    room.pads.held()
    assert room.said == [("kind", "xbox"), ("key", "center")] and room.pads.wait() is None      # whose signs the buttons carry, before the first press
    room.pads.listen("all")
    assert room.masks == [False, True]


def test_the_center_button_pressed_and_held_are_two_things():
    pad = one()
    assert pad.event(KEY, CENTER, 1, 0) == [] and pad.held(0.4) == [] and pad.event(KEY, CENTER, 0, 0.49) == [("key", "center")]
    assert pad.held(9) == [] and pad.event(KEY, CENTER, 0, 9) == []            # it is up: nothing more comes of it
    assert pad.event(KEY, CENTER, 1, 10) == [] and pad.event(KEY, CENTER, 2, 10.4) == [] and pad.held(10.5) == [("key", "switch")]
    assert pad.held(11) == pad.held(99) == [] and pad.event(KEY, CENTER, 0, 99) == []                  # told once, and letting go is no press


def test_a_center_button_whose_end_was_lost_is_not_held_for_ever():
    still = {0: [-32768, 32767, 0, 1], 1: [-32768, 32767, 0, 1]}
    pad = one()
    pad.event(KEY, CENTER, 1, 0)
    assert pad.missed(still, {CENTER}, 0.1) == [] and pad.held(0.5) == [("key", "switch")]
    assert pad.missed(still, set(), 0.6) == []
    pad.event(KEY, CENTER, 1, 1)
    assert pad.missed(still, set(), 1.1) == [("key", "center")] and pad.held(9) == []


@pytest.mark.parametrize("mode", ["all", "center"])
def test_holding_the_center_button_wakes_us_once_also_over_a_game(mode):
    room = ready(2, mode)
    room.now = 1
    room.send(0, (KEY, CENTER, 1))
    assert room.pads.wait() == pytest.approx(P.HOLD)
    room.now = 1.2
    room.send(1, (KEY, CENTER, 1), (KEY, CENTER, 0))                           # the other one is only pressed
    assert [said for said in room.said if said[0] == "key"] == [("key", "center")] and room.pads.wait() == pytest.approx(P.HOLD - 0.2)
    room.now = 1.5
    room.pads.held()
    assert room.said[-1] == ("key", "switch") and room.pads.wait() is None
    room.send(0, (KEY, CENTER, 0))
    assert room.said[-1] == ("key", "switch")


def test_a_lock_while_the_center_button_is_held_leaves_nothing_behind():
    room = ready()
    room.send(0, (KEY, CENTER, 1))
    room.pads.lock(True)
    room.now = 9
    room.pads.held()
    assert room.pads.wait() is None and not [said for said in room.said if said[0] == "key" and said[1] in ("center", "switch")]
    room.pads.lock(False)
    room.pads.scan()
    room.pads.held()
    assert not [said for said in room.said if said[0] == "key" and said[1] in ("center", "switch")]


def test_nothing_is_open_while_the_pc_is_locked_or_nobody_knows():
    room = Room()
    room.pads.scan()
    assert room.pads.locked and room.scans == 0 and not room.pads.pads         # nobody has said yet that it is not locked
    room.pads.lock(False)
    room.pads.scan()
    assert room.pads.pads
    room.pads.lock(True)
    assert not room.pads.pads and not room.devices
    room.pads.listen("all")
    room.pads.scan()
    assert room.scans == 1


def test_a_word_it_does_not_know_changes_nothing():
    room = ready()
    room.pads.listen("everything, please")
    assert room.pads.mode == "all"


def test_a_controller_that_the_system_shows_twice_presses_once():
    room = ready(2)
    room.send(0, (KEY, B, 1))
    room.now = 0.004
    room.send(1, (KEY, B, 1))
    assert room.said == [("kind", "xbox"), ("key", "back")]
    room.now = 0.5
    room.send(1, (KEY, B, 1))
    assert room.said[1:] == [("key", "back")] * 2


def test_the_signs_are_those_of_the_controller_that_was_used_last():
    room = ready(2)
    room.pads.pads["/dev/input/event1"][1].kind = "playstation"
    for n in (1, 1, 0, 1):
        room.now += 1
        room.send(n, (KEY, B, 1))
    assert room.said == [("kind", "playstation"), ("key", "back"), ("key", "back"), ("kind", "xbox"), ("key", "back"), ("kind", "playstation"), ("key", "back")]


def test_two_people_press_a_at_the_same_time():
    room = ready(2)
    room.send(0, (KEY, A, 1))
    room.now = 0.1
    room.send(1, (KEY, A, 1), (KEY, A, 0))
    room.now = 0.2
    room.send(0, (KEY, A, 0))
    assert room.said == [("kind", "xbox"), ("press", True), ("press", False)]


def test_two_people_let_go_of_a_at_the_same_moment():
    room = ready(2)
    room.send(0, (KEY, A, 1))
    room.now = 0.06
    room.send(1, (KEY, A, 1))
    room.now = 1
    room.send(1, (KEY, A, 0))
    room.now = 1.02
    room.send(0, (KEY, A, 0))
    room.now = 2
    room.send(1, (KEY, A, 1), (KEY, A, 0))
    assert room.said == [("kind", "xbox")] + [("press", True), ("press", False)] * 2


def test_a_controller_that_comes_with_its_stick_at_the_end_goes_nowhere():
    room = ready(0)
    room.plug(0, XBOX | {0: [-32768, 32767, 32767, 1]})
    room.pads.scan()
    room.send(0, (ABS, 0, 32000))
    room.now = 5
    room.pads.held()
    assert room.said == []
    room.send(0, (ABS, 0, 0), (ABS, 0, 32000))
    assert ("go", 1, 0) in room.said


def test_the_first_press_of_a_controller_that_has_said_nothing_yet_counts():
    """Linux says 0 for each axis until then, and for a stick of 0 to 255 that is the end of its way. This one tells its d-pad before its sticks."""
    room = ready(0)
    room.plug(0, {k: [*v[:2], 0, 1] for k, v in SONY.items()}, "playstation")
    room.pads.scan()
    room.send(0, (ABS, P.HAT_X, 1), (ABS, 0, 128), (ABS, 1, 127))
    assert room.said == [("kind", "playstation"), ("go", 1, 0)]


def joystick(x, y, its=T.Number(), known=None, low=0, high=255):
    """One that calls itself a joystick, with four axes, a d-pad and twelve buttons. X, Y: what Linux says of them when it is found, 0 as long as it has said nothing."""
    room = ready(0)
    room.pads.known = known
    room.plug(0, {0: [low, high, x, 1], 1: [low, high, y, 1], 2: [low, high, x and 127, 1], 5: [low, high, x and 127, 1], P.HAT_X: [-1, 1, 0, 1], P.HAT_Y: [-1, 1, 0, 1]}, "hid-generic",
              frozenset(range(0x120, 0x12c)), its)
    room.pads.scan()
    return room


def ways(room, seconds=0.0):
    """Where the choice went since the last look, after SECONDS in which nobody touches anything."""
    end = room.now + seconds
    while (wait := room.pads.wait()) is not None and room.now + wait <= end:
        room.now += wait + 0.001
        room.pads.held()
    room.now = end
    went = [said[1:] for said in room.said if said[0] == "go"]
    room.said.clear()
    return went


END = (P.EV_SYN, 0, 0)
DROPPED = (P.EV_SYN, P.SYN_DROPPED, 0)


@pytest.mark.parametrize("low, high, middle", [(0, 255, 127), (0, 255, 135), (-127, 127, 0)])
def test_a_pad_in_no_list_that_calls_itself_a_joystick_keeps_its_stick(low, high, middle):
    """Many cheap ones by USB and the boards of arcade sticks, for example 0079:0006."""
    found = joystick(middle, middle, low=low, high=high)                # it has said where they rest
    silent = joystick(0, 0, low=low, high=high)
    silent.send(0, (KEY, 0x121, 1), (ABS, 0, middle), (ABS, 1, middle), END)       # a button is the first that it says
    silent.now = 1
    for room in (found, silent) if middle else (silent,):               # who says 0 may not have said anything
        room.send(0, (ABS, 0, high), END)
        assert ways(room, 0.6) == [(1, 0)] * 3
        room.send(0, (ABS, 0, middle), END)
        room.send(0, (ABS, 1, high), END)
        assert ways(room) == [(0, 1)]
    pushed = joystick(0, 0, low=low, high=high)
    pushed.send(0, (ABS, 0, high), (ABS, 1, middle), END)               # the stick is the first: nobody knows yet that it is one
    pushed.now = 0.2
    pushed.send(0, (ABS, 0, middle), END)
    pushed.now = 0.6
    pushed.send(0, (ABS, 0, high), END)
    assert ways(pushed) == [(1, 0)]


@pytest.mark.parametrize("its, rest, low, high", [((3, 0x044f, 0xb655, 0x100), 255, 0, 255), ((3, 0x16c0, 0x0487, 0x111), 255, 0, 255), ((3, 0x1a2b, 0x3c4d, 0x111), 0, 0, 1023), ((3, 0x1a2b, 0x3c4d, 0x111), -127, -127, 127)],
                         ids=["FGT Rumble", "a home-made one", "rests at 0", "from below 0"])
@pytest.mark.parametrize("told", [True, False])
def test_the_pedal_of_a_wheel_never_moves_the_choice(known, its, rest, low, high, told):
    middle, far = (low + high) // 2, low + high - rest
    room = joystick(middle * told, rest * told, T.Number(*its), known, low, high)
    room.send(0, *[(ABS, 0, middle)] * (middle != 0), *[(ABS, 1, rest)] * (rest != 0), (KEY, 0x125, 1), END)
    assert ways(room, 20) == []
    for step in (0.01, 0.003, 0.04):                    # it goes down in a second and comes up again, with the wheel straight, then faster and slower
        for n in range(200):
            room.now += step
            room.send(0, (ABS, 1, rest + (far - rest) * (n if n < 100 else 199 - n) // 99), END)
        assert ways(room, 20) == []
    assert 1 not in room.pads.pads["/dev/input/event0"][1].axes or its[1] != 0x044f                    # SDL's line says what this one is
    room.send(0, (ABS, 1, middle or 1), END)
    room.is_["event0"].axes[0][2], room.is_["event0"].axes[1][2] = middle, rest
    room.send(0, DROPPED)                               # it came up, and the kernel threw that away
    room.now += 1
    room.send(0, (ABS, 1, rest + (rest < far) - (rest > far)), END)
    assert ways(room, 20) == []


def test_a_controller_that_only_ever_says_0_at_rest_is_known_to_when_the_screens_come_back():
    room = joystick(0, 0, low=-127, high=127)
    room.send(0, (KEY, 0x121, 1), (KEY, 0x121, 0), END)
    room.pads.listen("center")
    room.pads.listen("all")
    room.send(0, (ABS, 0, 127), END)
    assert ways(room) == [(1, 0)]


def test_the_stick_of_a_game_pad_in_no_list_counts_from_its_first_word():
    room = ready(0)
    room.plug(0, {0: [0, 255, 0, 1], 1: [0, 255, 0, 1], 2: [0, 255, 0, 1]}, "hid-generic", frozenset(range(0x130, 0x13f)))
    room.pads.scan()
    room.send(0, (ABS, 0, 255), (ABS, 1, 128), END)
    assert ways(room) == [(1, 0)]


def test_a_foot_that_rests_on_half_a_pedal_does_not_send_the_choice_away_for_ever():
    room = joystick(127, 255)
    room.send(0, (ABS, 1, 130), END)
    room.now = 1
    room.send(0, (ABS, 1, 255), END)
    assert len(ways(room, 60)) < 60 and room.pads.wait() is None
    room = joystick(127, 127)
    room.send(0, (ABS, 0, 255), END)
    assert 40 < len(ways(room, 60)) < 60                # a stick that is held for so long stops, too
    room.send(0, (ABS, 0, 127), END)
    room.now += 0.5
    room.send(0, (ABS, 0, 255), END)
    assert ways(room) == [(1, 0)]                       # and goes on when it is pushed again
    room.send(0, (ABS, 0, 127), (ABS, P.HAT_X, -1), END)
    assert len(ways(room, 20)) > 150                    # its d-pad never stops


def test_a_direction_that_was_let_go_while_the_kernel_dropped_events_ends():
    room = ready()
    room.send(0, (ABS, P.HAT_X, 1))
    assert room.said == [("kind", "xbox"), ("go", 1, 0)]
    room.send(0, DROPPED)                               # the axis reads 0 now
    room.now = 9
    room.pads.held()
    assert len(room.said) == 2 and room.pads.wait() is None


def test_a_direction_that_is_still_held_goes_on_when_the_kernel_dropped_events():
    room = ready()
    room.send(0, (ABS, P.HAT_X, 1))
    room.is_["event0"].axes[P.HAT_X][2] = 1
    room.send(0, DROPPED)
    room.now = 0.5
    room.pads.held()
    room.is_["event0"].axes[P.HAT_X][2] = 0
    room.is_["event0"].axes[P.HAT_Y][2] = 1            # let go and pressed again, another way, and both are lost
    room.send(0, DROPPED, (ABS, P.HAT_Y, 1))
    assert room.said == [("kind", "xbox"), ("go", 1, 0), ("go", 1, 0), ("go", 0, 1)]


def test_a_press_that_the_kernel_dropped_the_end_of_is_none():
    room = ready()
    room.send(0, (KEY, A, 1), DROPPED, (KEY, A, 1), (KEY, A, 0))
    assert room.said == [("kind", "xbox"), ("press", True), ("key", "drop"), ("press", True), ("press", False)]
    for more in (1, 62):                                # and when as many waited as one look reads
        room.said.clear()
        room.now += 1
        room.send(0, (KEY, A, 1), DROPPED, *[(ABS, 0, 300)] * more)
        assert room.said == [("press", True), ("key", "drop")]


@pytest.mark.parametrize("waiting", [2, 300], ids=["it comes later", "it waits behind many others"])
def test_a_press_whose_end_the_kernel_did_not_drop_counts(waiting):
    """A trembling stick fills the kernel's buffer while A is held."""
    room = ready()
    room.is_["event0"].down = {A} if waiting < 64 else set()
    tremble = [(ABS, 0, 300 + n % 2) for n in range(waiting)]
    room.send(0, (KEY, A, 1), DROPPED, *tremble, *[(KEY, A, 0)] * (waiting > 64))
    room.now = 0.1
    if waiting < 64:
        room.send(0, (KEY, A, 0))
    assert room.said == [("kind", "xbox"), ("press", True), ("press", False)]


def test_a_d_pad_of_four_buttons_when_the_kernel_dropped_events():
    room = ready(0)
    room.plug(0, driver="sony", keys=T.NAMED | {*T.DPAD})
    room.pads.scan()
    room.is_["event0"].down = {0x223}
    room.send(0, (KEY, 0x223, 1), DROPPED)
    room.now = 0.5
    room.pads.held()
    assert room.said == [("kind", "playstation"), ("go", 1, 0), ("go", 1, 0)]              # still held
    room.is_["event0"].down = set()
    room.send(0, DROPPED)
    assert room.pads.wait() is None and len(room.said) == 3


def test_a_controller_without_a_center_button_is_said_to_have_none():
    room = ready(2)
    room.plug(2, driver="hid-generic", keys=frozenset(range(0x120, 0x12a)))
    room.pads.scan()
    for n in (1, 2, 1):
        room.now += 1
        room.send(n, (KEY, A if n < 2 else 0x121, 1), (KEY, A if n < 2 else 0x121, 0))
    assert [said for said in room.said if said[0] == "center"] == [("center", False), ("center", True)]


def test_a_controller_that_goes_away_presses_nothing():
    room = ready()
    room.send(0, (KEY, A, 1))
    os.close(room.ends[0])
    assert room.pads.read("/dev/input/event0") is False
    assert room.said == [("kind", "xbox"), ("press", True), ("key", "drop")] and not room.pads.pads and not room.devices


def test_any_events_at_all_end_with_nothing_held():
    rng = random.Random(7)
    for driver in ("xpad", "playstation", "nintendo", ""):
        pad = one(driver=driver)
        for n in range(4000):
            kind = rng.choice((0, KEY, ABS, 2, 4, 21))
            code = rng.choice((0, 1, 2, 3, 0x10, 0x11, 0x130, 0x131, 0x133, 0x134, 0x13b, 0x13c, 0x220, 0x221, 0x222, 0x223, 0x2ff))
            for what in pad.event(kind, code, rng.choice((0, 1, 2, -1, 32767, -32768, 2 ** 31 - 1, -2 ** 31)), n / 100) + pad.held(n / 100):
                assert what[0] in ("go", "press", "key") and (what[0] != "go" or sorted(map(abs, what[1:])) == [0, 1])
        for code in (*T.DPAD,):
            pad.event(KEY, code, 0, 99)
        for code in (CENTER, HOME):
            pad.event(KEY, code, 0, 99)
        for code in (0, 1, P.HAT_X, P.HAT_Y):
            pad.event(ABS, code, 0, 99)
        assert pad.way == (0, 0) and pad.held(1e9) == []


def test_the_masks_as_the_kernel_reads_them():
    import ctypes
    seen = {}

    def ioctl(fd, request, raw):
        kind, size, at = struct.unpack("@IIQ", raw)
        assert request == D.EVIOCSMASK and size % 8 == 0                       # drivers/input/evdev.c takes whole words only
        seen[kind] = ctypes.string_at(at, size)
    assert P.mask(3, *one().wanted(False), ioctl)
    assert ABOUT.bits_from_bytes(seen[KEY]) == {CENTER, HOME} and not any(seen[ABS]) and not any(seen[2]) and not any(seen[4])
    assert P.mask(3, *one(keys=T.NAMED | {*T.DPAD}).wanted(True), ioctl)
    assert ABOUT.bits_from_bytes(seen[KEY]) == {A, B, NORTH, WEST, START, CENTER, HOME, *T.DPAD}
    assert ABOUT.bits_from_bytes(seen[ABS]) == {0, 1, P.HAT_X, P.HAT_Y} and not any(seen[2]) and not any(seen[4])


def test_with_the_real_program_that_knows_controllers_and_one_that_types_too(tmp_path):
    """The Watcher of tgos-controller-activity itself, whose own notes on a device grew once. The second controller has letter keys (KI-570): they never reach us."""
    import ctypes
    buttons, ends, masks, said = {0x130, 0x131, 0x133, 0x134, 0x13b, 0x13c}, {}, {}, []
    caps = {"event1": (buttons, {0, 1, 16, 17}, set()), "event2": (buttons | set(range(1, 120)), {0, 1, 16, 17}, set())}
    for name in caps:
        (tmp_path / name).write_text("")

    def opener(node):
        out, into = os.pipe()
        os.set_blocking(out, False)
        ends[node.name], names[out] = into, node.name
        return out

    def ioctl(fd, request, raw):
        if request == D.EVIOCSMASK:
            kind, size, at = struct.unpack("@IIQ", raw)
            masks.setdefault(names[fd], {})[kind] = ABOUT.bits_from_bytes(ctypes.string_at(at, size))
            return raw
        keys, axes, rel = caps[names[fd]]
        bits = {ABOUT.EVIOCGBIT_KEY: keys, ABOUT.EVIOCGBIT_ABS: axes, ABOUT.EVIOCGBIT_REL: rel}.get(request)
        if bits is None:
            return ABOUT.ABSINFO.pack(0, -32768, 32767, 0, 0, 0)
        return bytes(sum(1 << code % 8 for code in bits if code // 8 == at) for at in range(len(raw)))
    names = {}
    watcher = ABOUT.Watcher(dev_input=tmp_path, properties=lambda n: {"ID_INPUT_JOYSTICK": "1", **({"ID_INPUT_KEYBOARD": "1"} if n.name == "event2" else {})},
                            capabilities=lambda n: caps[n.name], driver_of=lambda n: "xpad", opener=opener, closer=os.close, ioctl=ioctl, poke=lambda: (True, ""),
                            access=lambda n: True, identity=lambda n: n.name, fd_identity=lambda fd: names[fd], name_of=lambda n: "Made-up")
    pads = P.Pads(watcher, lambda *what: said.append(what), ABOUT, lambda: 0.0, lambda fd, keys, axes: P.mask(fd, keys, axes, ioctl))
    pads.lock(False)
    pads.scan()
    assert len(pads.pads) == 2
    pads.listen("all")
    for name in caps:
        assert not {code for code in masks[name][KEY] if code < 0x130}, name
        os.write(ends[name], ABOUT.EVENT.pack(0, 0, KEY, B, 1))
        node = str(tmp_path / name)
        assert pads.read(node)
    assert said == [("kind", "xbox"), ("key", "back")]                                           # the second within the same moment is the same press
    pads.listen("center")
    assert all(masks[name][KEY] == {CENTER} and not masks[name][ABS] for name in caps)
    pads.lock(True)
    assert not watcher.devices


@pytest.fixture
def serving(monkeypatch, tmp_path):
    """serve() on a made-up bus (consolebus.py) with one controller. Call it with what happens: it runs until the plan ends the loop."""
    def main(plan, lock=False):
        bus, room = Bus(monkeypatch, lock), Room()
        about = SimpleNamespace(Watcher=lambda poke, closer: room, EVENT=ABOUT.EVENT, read_axes=room.read_axes, fd_capabilities=room.fd_capabilities, bits_from_bytes=ABOUT.bits_from_bytes)
        monkeypatch.setattr(P, "helper", lambda path: about)
        monkeypatch.setattr(P.Pads.here, "__defaults__", (tmp_path,))              # not what this PC has under the same names
        monkeypatch.setattr(O.only, "__defaults__", (tmp_path, tmp_path))
        monkeypatch.setattr(O, "alarm", lambda on: room.alarms.append(bool(on)))
        P.serve(bus)
        plan(bus, room)
        bus.run()
        return bus, room
    return main


def press(room, n, *events):
    os.write(room.ends[n], b"".join(room.EVENT.pack(0, 0, *e) for e in events))


def test_the_program_tells_the_screens_and_only_while_the_screen_is_not_locked(serving):
    got = {}

    def plan(bus, room):
        bus.at(1, bus.call, ":1.7", P.PATH, "Listen", "all")
        bus.at(2, press, room, 0, (KEY, START, 1), (ABS, P.HAT_X, 1))
        bus.at(2.3, press, room, 0, (ABS, P.HAT_X, 0))
        bus.at(3, lambda: got.update(open=bus.get(P.PATH, "Front")))
        bus.at(4, bus.locks, True)
        bus.at(5, lambda: got.update(locked=(bus.get(P.PATH, "Front"), dict(room.devices))))
        bus.at(6, bus.quit)
    bus, room = serving(plan)
    assert bus.said == [("Here", True), ("Alone", True), ("Battery", -1), ("Here", True), ("Alone", True), ("Battery", -1), ("Kind", "xbox"), ("Key", "start"), ("Go", 1, 0), ("Alone", False)] and got == {"open": True, "locked": (False, {})}


@pytest.mark.parametrize("lock", [True, None], ids=["locked", "nobody can say"])
def test_nothing_is_opened_before_the_lock_says_that_the_pc_is_open(serving, lock):
    def plan(bus, room):
        bus.at(1, bus.call, ":1.7", P.PATH, "Listen", "all")
        bus.at(40, lambda: got.append((room.scans, bus.get(P.PATH, "Front"))))
        bus.at(41, bus.locks, False)
        bus.at(42, lambda: got.append((room.scans, bus.get(P.PATH, "Front"))))
        bus.at(43, bus.quit)
    got = []
    bus, room = serving(plan, lock)
    assert got[0] == (0, False) and got[1][0] > 0 and got[1][1] is True and bus.asked >= 3                 # it asks again: the lock may come later than we do


def test_a_controller_that_is_turned_on_now_is_heard_at_once(serving):
    """The watch on /dev/input was thrown away as garbage, so a new controller did nothing for up to 15 seconds."""
    def plan(bus, room):
        def plug():
            gc.collect()
            assert bus.monitors[0]() is not None
            room.plug(1)
            bus.monitors[0]().changed()
        bus.at(1, bus.call, ":1.7", P.PATH, "Listen", "all")
        bus.at(2, plug)
        bus.at(4, press, room, 1, (KEY, B, 1))
        bus.at(5, bus.quit)
    bus, _room = serving(plan)
    assert ("Key", "back") in bus.said


def test_a_game_in_front_or_no_screens_leave_only_the_center_button(serving):
    def plan(bus, room):
        bus.at(1, bus.call, ":1.7", P.PATH, "Listen", "all")
        bus.at(2, bus.call, ":1.7", P.PATH, "Listen", "center")
        bus.at(3, press, room, 0, (KEY, B, 1), (KEY, CENTER, 1), (KEY, CENTER, 0))
        bus.at(4, bus.call, ":1.7", P.PATH, "Listen", "all")
        bus.at(5, bus.leaves, ":1.7")                                              # console mode crashed while it was in front
        bus.at(6, press, room, 0, (KEY, B, 1))
        bus.at(7, bus.quit)
    bus, _room = serving(plan)
    assert [said for said in bus.said if said[0] == "Key"] == [("Key", "center")] and bus.said.count(("Kind", "xbox")) == 3      # the signs are told to whoever listens now


def test_the_signs_stay_those_of_the_controller_in_hand_when_the_screens_come_back(serving):
    def plan(bus, room):
        room.plug(1, SONY, "playstation")
        bus.monitors[0]().changed()
        bus.at(2, bus.call, ":1.7", P.PATH, "Listen", "all")
        bus.at(3, press, room, 1, (KEY, B, 1))
        bus.at(4, bus.call, ":1.7", P.PATH, "Listen", "center")
        bus.at(5, bus.call, ":1.7", P.PATH, "Listen", "all")
        bus.at(6, lambda: got.append([kind for name, *kind in bus.said if name == "Kind"][-1]))
        bus.at(7, lambda: os.close(room.ends[1]))
        bus.at(8, bus.call, ":1.7", P.PATH, "Listen", "all")
        bus.at(9, bus.quit)
    got = []
    bus, _room = serving(plan)
    assert got == [["playstation"]] and [said for said in bus.said if said[0] == "Kind"][-1] == ("Kind", "xbox")            # and when it is gone, those of one that is there


def test_the_service_looks_the_controller_up_in_sdl_s_list(serving, known, tmp_path, monkeypatch):
    monkeypatch.setattr(T, "TABLE", tmp_path / "controllers.txt")

    def plan(bus, room):
        room.plug(1, driver="hid-generic", keys=frozenset(range(0x130, 0x140)), its=T.Number(3, 0x2dc8, 0x9015, 0x111))           # 8BitDo N30 Pro 2
        bus.monitors[0]().changed()
        bus.at(2, bus.call, ":1.7", P.PATH, "Listen", "center")
        bus.at(3, press, room, 1, (KEY, 0x132, 1), (KEY, 0x132, 0))
        bus.at(4, bus.quit)
    bus, _room = serving(plan)
    assert bus.said[-2:] == [("Kind", "nintendo"), ("Key", "center")]


def test_who_begins_to_listen_hears_that_there_is_no_center_button(serving):
    def plan(bus, room):
        room.close("/dev/input/event0")
        room.plug(1, driver="hid-generic", keys=frozenset(range(0x120, 0x12a)))
        bus.at(2, bus.call, ":1.7", P.PATH, "Listen", "all")
        bus.at(3, lambda: before.extend(bus.said))
        bus.at(3, bus.call, ":1.9", P.PATH, "Listen", "all")
        bus.at(4, bus.quit)
    before = []
    bus, _room = serving(plan)
    assert ("Center", False) in before and ("Center", False) in bus.said[len(before):]


def test_the_last_controller_that_goes_is_told_and_one_that_is_back(serving):
    def plan(bus, room):
        def change(at, what, *values):
            bus.at(at, lambda: (what(*values), bus.monitors[0]().changed()))
        ends = room.ends
        bus.at(1, bus.call, ":1.7", P.PATH, "Listen", "center")
        bus.at(2, bus.said.clear)
        change(3, room.plug, 1)                                 # a second one comes, and one of the two goes
        change(5, lambda: os.close(ends[0]))
        change(20, lambda: os.close(ends[1]))                   # a cable is put in: away for a second, and back
        change(21, room.plug, 2)
        bus.at(30, lambda: got.append([said for said in bus.said if said[0] == "Here"]))
        change(40, lambda: os.close(ends[2]))
        bus.at(41.9, lambda: got.append(("Here", False) in bus.said))
        bus.at(42.5, lambda: got.append(bus.said.count(("Here", False))))
        bus.at(60, bus.call, ":1.7", P.PATH, "Listen", "all")   # who listens hears how it is
        change(70, room.plug, 3)
        bus.at(71, bus.quit)
    got = []
    bus, _room = serving(plan)
    assert got == [[], False, 1] and [said for said in bus.said if said[0] == "Here"] == [("Here", False), ("Here", False), ("Here", True)]


def test_a_locked_pc_says_nothing_about_its_controllers(serving):
    """There the devices are closed, and none of them has gone."""
    def plan(bus, room):
        bus.at(1, bus.call, ":1.7", P.PATH, "Listen", "center")
        bus.at(2, bus.said.clear)
        bus.at(3, bus.locks, True)
        bus.at(40, room.plug, 0)
        bus.at(41, bus.locks, False)
        bus.at(50, lambda: (os.close(room.ends[1]), bus.monitors[0]().changed()))
        bus.at(51, bus.locks, True)                             # within the two seconds
        bus.at(70, bus.quit)
    bus, _room = serving(plan)
    assert [said for said in bus.said if said[0] == "Here"] == []


def test_a_controller_that_a_program_has_made_is_not_one_that_is_there(tmp_path):
    room = ready(2)
    for n, place in ((0, "virtual/input/input30"), (1, "virtual/misc/uhid/0005:045E:0B13.0001/input/input31")):       # Steam's copy, and a Bluetooth controller
        (tmp_path / "devices" / place / f"event{n}").mkdir(parents=True)
        (tmp_path / f"event{n}").symlink_to(tmp_path / "devices" / place / f"event{n}")
    assert room.pads.here(tmp_path) is True
    room.pads.gone("/dev/input/event1")
    assert room.pads.here(tmp_path) is False


def test_the_charge_is_the_lowest_one(tmp_path):
    room = ready(3)
    for n, charge in ((0, "80\n"), (1, "35\n"), (2, "nothing")):
        folder = tmp_path / f"event{n}/device/device/power_supply/pad{n}"
        folder.mkdir(parents=True)
        (folder / "capacity").write_text(charge)
    assert room.pads.battery(tmp_path) == 35
    assert ready(1).pads.battery(tmp_path / "none") == -1


# While the menu lies over a game, the game stays the window in use, and nobody but us hears the controller (own.py, D-615)

def test_under_the_menu_a_game_hears_nothing_and_the_menu_everything():
    room = ready(2, "center")
    room.pads.listen("hold")
    assert room.masks[-2:] == [True, True] and not room.held
    assert room.pads.grasp() is False and room.held == [(0, True), (1, True)] and room.pads.ours == {*room.pads.pads}
    room.send(0, (KEY, B, 1), (KEY, B, 0), (ABS, P.HAT_Y, 1), (ABS, P.HAT_Y, 0), (KEY, A, 1), (KEY, A, 0), (KEY, CENTER, 1), (KEY, CENTER, 0))
    assert room.said == [("kind", "xbox"), ("key", "back"), ("go", 0, 1), ("press", True), ("press", False), ("key", "center")]
    room.pads.listen("center")
    assert room.pads.grasp() is False and room.held[2:] == [(0, False), (1, False)] and not room.pads.ours
    room.send(0, (KEY, B, 1))
    assert room.said[-1] == ("key", "center")


@pytest.mark.parametrize("what", ["a button", "a stick", "the right one", "the d-pad", "a trigger"])
def test_a_controller_is_taken_once_nothing_on_it_is_held(what):
    """What is down in that moment would stay down for the game: it hears no end of it. Until then a press is the game's, and does nothing in the menu."""
    room = ready(mode="center")
    its = room.is_["event0"]
    its.axes.update({3: [-32768, 32767, 0, 1], 4: [-32768, 32767, 0, 1], 2: [0, 1023, 0, 1]})
    code, at = {"a stick": (1, -32768), "the right one": (3, 20000), "the d-pad": (P.HAT_X, 1), "a trigger": (2, 900)}.get(what, (None, 0))
    before = its.axes[code][2] if code is not None else 0
    if code is None:
        its.down = {CENTER}
    else:
        its.axes[code][2] = at
    room.pads.listen("hold")
    room.now = 1
    assert room.pads.grasp() is True and not room.held
    room.send(0, (KEY, B, 1), (KEY, B, 0))
    assert not room.said
    its.down = set()
    if code is not None:
        its.axes[code][2] = before
    assert room.pads.grasp() is False and room.held == [(0, True)]
    room.send(0, (KEY, B, 1))
    assert room.said[-1] == ("key", "back")


def test_a_stick_that_never_rests_or_a_switch_that_stays_down_does_not_keep_the_menu_from_working():
    room = ready(mode="center")
    room.is_["event0"].axes[1][2], room.is_["event0"].down = 30000, {START}
    room.pads.listen("hold")
    room.now = P.LATE - 0.1
    assert room.pads.grasp() is True and not room.held
    room.now = P.LATE
    assert room.pads.grasp() is False and room.held == [(0, True)]
    room.pads.listen("center")
    assert room.pads.grasp() is True and len(room.held) == 1                    # the button that closed the menu is still down: its end isn't for the game either
    room.now += P.LET
    assert room.pads.grasp() is False and room.held[-1] == (0, False)


def test_the_long_press_that_opened_what_is_open_ends_without_closing_it():
    room = ready(mode="center")
    room.send(0, (KEY, CENTER, 1))
    room.is_["event0"].down = {CENTER}
    room.now = P.HOLD
    room.pads.held()
    room.pads.listen("hold")
    assert room.said[-1] == ("key", "switch") and room.pads.grasp() is True
    room.is_["event0"].down = set()                                             # it comes up, and asking the kernel throws that away
    assert room.pads.grasp() is False and room.said[-1] == ("key", "switch")
    room.send(0, (KEY, CENTER, 1))
    room.is_["event0"].down = {CENTER}
    room.pads.listen("center")                                                  # closed in between
    assert room.pads.grasp() is True
    room.is_["event0"].down = set()
    assert room.pads.grasp() is False and room.said[-1] == ("key", "center")    # and a press whose end is thrown away like that still counts


@pytest.mark.parametrize("how", ["the screens are gone", "locked", "it is gone"])
def test_whatever_happens_everybody_hears_the_controller_again(how):
    room = ready(mode="hold")
    assert not room.pads.grasp() and room.held == [(0, True)]
    if how == "the screens are gone":                                           # at once, whatever is held
        room.is_["event0"].down = {B}
        room.pads.own(True)
        assert room.held == [(0, True), (0, False)]
        room.pads.grasp()
        room.pads.listen("center")
        room.pads.own(False)
        assert room.held[-1] == (0, False)
    elif how == "locked":
        room.pads.lock(True)
        assert not room.devices                                                 # closed, and with the file goes the hold
    else:
        os.close(room.ends[0])
        room.send = None
        assert room.pads.grasp() is False
        assert room.pads.read("/dev/input/event0") is False
    assert not room.pads.ours


def test_a_second_controller_that_comes_while_the_menu_is_open_is_taken_too():
    room = ready(mode="hold")
    room.pads.grasp()
    room.plug(1)
    room.pads.scan()
    assert room.pads.grasp() is False and room.held == [(0, True), (1, True)]


def test_only_controllers_that_nobody_can_read_in_another_way_are_enough():
    """A PlayStation controller: its raw reports are there for the person's own programs, too, and Steam reads those."""
    room = ready(2)
    room.pads.owner = SimpleNamespace(only=lambda node: node.endswith("0"))
    assert room.pads.alone_() is False
    room.close("/dev/input/event1")
    room.pads.scan()
    assert room.pads.alone_() is True
    room.close("/dev/input/event0")
    room.pads.scan()
    assert room.pads.alone_() is False


def test_the_program_takes_the_controller_as_soon_as_it_rests_and_lets_go_when_the_screens_crash(serving):
    def plan(bus, room):
        its = room.is_["event0"]
        bus.at(1, bus.call, ":1.7", P.PATH, "Listen", "center")
        bus.at(2, setattr, its, "down", {CENTER})
        bus.at(3, bus.call, ":1.7", P.PATH, "Listen", "hold")
        bus.at(5, lambda: got.append((list(room.held), bus.get(P.PATH, "Front"))))
        bus.at(5, setattr, its, "down", set())
        bus.at(6, lambda: got.append(list(room.held)))
        bus.at(7, press, room, 0, (KEY, B, 1), (KEY, B, 0))
        bus.at(20, bus.leaves, ":1.7")
        bus.at(21, lambda: got.append(list(room.held)))
        bus.at(22, bus.quit)
    got = []
    bus, room = serving(plan)
    assert got == [([], True), [(0, True)], [(0, True), (0, False)]] and ("Alone", True) in bus.said and ("Key", "back") in bus.said
    assert room.alarms.count(True) >= 5 and room.alarms[-1] is False                     # put off again and again while it is ours, and then there is none
