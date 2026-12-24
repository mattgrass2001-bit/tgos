"""The console mode's controller (tgos.console.pad): what the events of a controller mean, and what is heard while a game is in front or the PC is locked."""
import os
import random
import struct
from pathlib import Path

import pytest

from tgos.console import pad as P

ABOUT = P.helper(Path(__file__).resolve().parents[1] / "image/files/usr/libexec/tgos/tgos-controller-activity")
KEY, ABS = P.EV_KEY, P.EV_ABS
XBOX = {0: [-32768, 32767, 0, 1], 1: [-32768, 32767, 0, 1], P.HAT_X: [-1, 1, 0, 1], P.HAT_Y: [-1, 1, 0, 1]}
SONY = {0: [0, 255, 128, 1], 1: [0, 255, 127, 1], P.HAT_X: [-1, 1, 0, 1], P.HAT_Y: [-1, 1, 0, 1]}


def one(axes=XBOX, driver="xpad"):
    return P.Pad({k: list(v) for k, v in axes.items()}, driver)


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
                                                          ("playstation", 0x130, 0x131, 0x133, 0x134), ("nintendo", 0x131, 0x130, 0x133, 0x134)])
def test_the_buttons_of_each_maker(driver, yes, no, more, other):
    pad = one(driver=driver)
    assert pad.event(KEY, yes, 1, 0) == [("press", True)] and pad.event(KEY, yes, 2, 0) == [] and pad.event(KEY, yes, 0, 0) == [("press", False)]
    assert pad.event(KEY, no, 1, 0) == [("key", "back")] and pad.event(KEY, no, 0, 0) == []
    assert pad.event(KEY, more, 1, 0) == [("key", "more")] and pad.event(KEY, other, 1, 0) == [("key", "x")]
    assert pad.event(KEY, P.CENTER, 1, 0) == [("key", "center")]


def test_what_was_held_before_we_listen_does_not_count():
    pad = one()
    pad.rest({0: [-32768, 32767, 32000, 1], 1: [-32768, 32767, 0, 1]})        # a player runs to the right and presses the center button
    assert pad.event(ABS, 0, 31000, 0) == [] and pad.held(5) == []
    assert pad.event(ABS, 0, 0, 0) == [] and pad.event(ABS, 0, 32000, 0) == [("go", 1, 0)]


class Room:
    """Controllers as pipes, in place of the helper's Watcher."""

    def __init__(self, count=1):
        self.devices, self.ends, self.said, self.masks, self.now, self.scans = {}, [], [], [], 0.0, 0
        self.ioctl = None
        for n in range(count):
            self.plug(n)
        self.pads = P.Pads(self, lambda *what: self.said.append(what), self, lambda: self.now, lambda fd, all_: self.masks.append(all_))
    EVENT = ABOUT.EVENT

    def plug(self, n):
        r, w = os.pipe2(os.O_NONBLOCK)
        self.devices[f"/dev/input/event{n}"] = (r, n, XBOX)
        self.ends.append(w)

    def read_axes(self, fd, ioctl): return XBOX
    def driver_of(self, node): return "xpad"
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
    room.send(0, (KEY, P.A, 1), (ABS, 0, 32767), (ABS, P.HAT_X, 1), (KEY, P.B, 1), (KEY, P.CENTER, 1))
    room.now = 9
    room.pads.held()
    assert room.said == [("key", "center")] and room.pads.wait() is None
    room.pads.listen("all")
    assert room.masks == [False, True]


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
    room.send(0, (KEY, P.B, 1))
    room.now = 0.004
    room.send(1, (KEY, P.B, 1))
    assert room.said == [("key", "back")]
    room.now = 0.5
    room.send(1, (KEY, P.B, 1))
    assert room.said == [("key", "back")] * 2


def test_two_people_press_a_at_the_same_time():
    room = ready(2)
    room.send(0, (KEY, P.A, 1))
    room.now = 0.1
    room.send(1, (KEY, P.A, 1), (KEY, P.A, 0))
    room.now = 0.2
    room.send(0, (KEY, P.A, 0))
    assert room.said == [("press", True), ("press", False)]


def test_a_controller_that_goes_away_presses_nothing():
    room = ready()
    room.send(0, (KEY, P.A, 1))
    os.close(room.ends[0])
    assert room.pads.read("/dev/input/event0") is False
    assert room.said == [("press", True), ("key", "drop")] and not room.pads.pads and not room.devices


def test_any_events_at_all_end_with_nothing_held():
    rng = random.Random(7)
    for driver in ("xpad", "playstation", "nintendo", ""):
        pad = one(driver=driver)
        for n in range(4000):
            kind = rng.choice((0, KEY, ABS, 2, 4, 21))
            code = rng.choice((0, 1, 2, 3, 0x10, 0x11, 0x130, 0x131, 0x133, 0x134, 0x13b, 0x13c, 0x220, 0x221, 0x222, 0x223, 0x2ff))
            for what in pad.event(kind, code, rng.choice((0, 1, 2, -1, 32767, -32768, 2 ** 31 - 1, -2 ** 31)), n / 100) + pad.held(n / 100):
                assert what[0] in ("go", "press", "key") and (what[0] != "go" or sorted(map(abs, what[1:])) == [0, 1])
        for code in (*P.DPAD,):
            pad.event(KEY, code, 0, 99)
        for code in (0, 1, P.HAT_X, P.HAT_Y):
            pad.event(ABS, code, 0, 99)
        assert pad.way == (0, 0) and pad.held(1e9) == []


def test_the_masks_as_the_kernel_reads_them():
    import ctypes
    seen = {}

    def ioctl(fd, request, raw):
        kind, size, at = struct.unpack("@IIQ", raw)
        assert request == P.EVIOCSMASK and size % 8 == 0                       # drivers/input/evdev.c takes whole words only
        seen[kind] = ctypes.string_at(at, size)
    assert P.mask(3, False, ioctl)
    assert ABOUT.bits_from_bytes(seen[KEY]) == {P.CENTER} and not any(seen[ABS]) and not any(seen[2]) and not any(seen[4])
    assert P.mask(3, True, ioctl)
    assert {P.A, P.B, P.CENTER, *P.DPAD} <= ABOUT.bits_from_bytes(seen[KEY]) and seen[ABS] == b"\xff" * 8


def test_the_charge_is_the_lowest_one(tmp_path):
    room = ready(3)
    for n, charge in ((0, "80\n"), (1, "35\n"), (2, "nothing")):
        folder = tmp_path / f"event{n}/device/device/power_supply/pad{n}"
        folder.mkdir(parents=True)
        (folder / "capacity").write_text(charge)
    assert room.pads.battery(tmp_path) == 35
    assert ready(1).pads.battery(tmp_path / "none") == -1
