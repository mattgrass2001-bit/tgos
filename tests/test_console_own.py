"""What of a controller is console mode's alone (tgos.console.own): the center button while console mode is open, and all of it while the menu lies over a game. The kernel's side of it is made up here."""
import os
import signal
import struct
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from tgos.console import buttons as T
from tgos.console import own as O

ROOT = Path(__file__).resolve().parents[1]
MODE, SOUTH, EAST = 0x13c, 0x130, 0x131
NEW, OLD, ELITE, REAL = (5, 0x045e, 0x0b13), (5, 0x045e, 0x02fd), (5, 0x045e, 0x0b22), (5, 0x045e, 0x02e0)


class Kernel:
    """A controller's table, as drivers/hid/hid-input.c and drivers/input/input.c keep it: a code that no button has anymore is not one of the controller's, and comes up if it was down."""

    def __init__(self, its=NEW, broken=0):
        self.its, self.down, self.heard, self.writes, self.broken = its, set(), [], 0, broken           # broken: the write that fails
        self.table = {0x90001 + n: 0x130 + n for n in range(15)}
        if its == OLD:
            del self.table[0x9000d]
            self.table |= {0xc0223: T.HOME}

    def codes(self): return {*self.table.values()}

    def ioctl(self, _fd, request, room):
        if request == T.EVIOCGID:
            return struct.pack("@4H", *self.its, 0x517)
        if request == T.EVIOCGNAME:
            return b"Xbox Wireless Controller".ljust(128, b"\0")
        flags, size, index, code, scan = O.LINE.unpack(room)
        if request == O.READ:
            assert flags == O.BY_INDEX
            if index >= len(self.table):
                raise OSError(22, "no such line")
            at = list(self.table)[index]
            return O.LINE.pack(0, 4, index, self.table[at], struct.pack("@I", at))
        assert request == O.WRITE and size == 4 and not flags
        self.writes += 1
        if self.writes == self.broken:
            raise OSError(19, "it is gone")
        at = struct.unpack_from("@I", scan)[0]
        was, self.table[at] = self.table[at], code
        if was not in self.table.values() and was in self.down:
            self.down.discard(was)
            self.heard.append((was, 0))
        return room

    def press(self, scan, down):
        self.heard.append((self.table[scan], int(down)))


CENTERS = {NEW: (0x9000d, MODE), OLD: (0xc0223, T.HOME)}


@pytest.mark.parametrize("its", [NEW, OLD])
def test_the_center_button_gets_a_code_that_means_nothing_and_everything_else_stays(its):
    pad, (scan, code) = Kernel(its), CENTERS[its]
    before = dict(pad.table)
    assert not O.taken(0, pad.ioctl) and O.take(0, pad.ioctl) and O.taken(0, pad.ioctl)
    assert pad.table[scan] == T.C and pad.table[O.SPARE] == code and pad.codes() == {*before.values()}          # the same list of buttons, so nobody finds another one at its place
    assert {k: v for k, v in pad.table.items() if k not in (scan, O.SPARE)} == {k: v for k, v in before.items() if k not in (scan, O.SPARE)}
    pad.press(scan, True)
    assert pad.heard == [(T.C, 1)]
    assert O.give(0, pad.ioctl) and pad.table == before and not O.give(0, pad.ioctl) and not O.taken(0, pad.ioctl)


def test_a_center_button_that_is_held_comes_up_for_steam_and_not_only_for_us():
    pad = Kernel()
    pad.down = {MODE}
    O.take(0, pad.ioctl)
    assert pad.heard == [(MODE, 0)]


def test_after_a_crash_the_next_one_finds_it_taken_and_anybody_can_give_it_back():
    pad = Kernel()
    before = dict(pad.table)
    O.take(0, pad.ioctl)
    writes = pad.writes
    assert O.take(0, pad.ioctl) and pad.writes == writes
    assert O.give(0, pad.ioctl) and pad.table == before


@pytest.mark.parametrize("broken", [1, 2])
def test_a_half_that_is_left_is_put_back(broken):
    pad = Kernel(broken=broken)
    before = dict(pad.table)
    assert not O.take(0, pad.ioctl) and pad.table == before
    pad.table[0x9000d] = T.C                    # killed between the two
    assert O.taken(0, pad.ioctl) and O.give(0, pad.ioctl) and pad.table == before


@pytest.mark.parametrize("its", [ELITE, REAL, (3, 0x045e, 0x0b12), (5, 0x054c, 0x0ce6)])
def test_other_controllers_are_left_alone(its):
    """With some, "button 3" is a real one; the drivers of others have no table."""
    pad = Kernel(its)
    assert not O.take(0, pad.ioctl) and not O.taken(0, pad.ioctl) and not O.give(0, pad.ioctl) and not pad.writes


@pytest.mark.parametrize("change", [{0x9000d: 0x2c0}, {0x90001: T.C}, {O.SPARE: 0x2c0}, {0x9000d: SOUTH, O.SPARE: EAST}])
def test_a_table_that_somebody_else_has_changed_is_left_alone(change):
    pad = Kernel()
    pad.table |= change
    before = dict(pad.table)
    assert not O.take(0, pad.ioctl) and not O.taken(0, pad.ioctl) and not O.give(0, pad.ioctl) and pad.table == before


def test_a_controller_without_a_table_is_no_error():
    def ioctl(_fd, request, _room):
        if request == T.EVIOCGID:
            return struct.pack("@4H", *NEW, 0)
        raise OSError(22, "no")
    assert not O.take(0, ioctl) and not O.give(0, ioctl) and not O.taken(0, ioctl)


def test_when_console_mode_has_ended_every_controller_is_looked_at(monkeypatch):
    pads, closed = {n: Kernel() for n in range(3)}, []
    before = dict(pads[0].table)
    O.take(0, pads[0].ioctl)
    O.take(2, pads[2].ioctl)
    watcher = SimpleNamespace(devices={f"event{n}": (n,) for n in pads}, scan=lambda: None, close=lambda node: closed.append(node))
    monkeypatch.setattr(O, "helper", lambda path: SimpleNamespace(Watcher=lambda poke: watcher))
    give = O.give
    monkeypatch.setattr(O, "give", lambda fd: give(fd, pads[fd].ioctl))
    assert O.back() == 2 and all(pad.table == before for pad in pads.values()) and len(closed) == 3


def test_a_file_that_is_closed_gives_the_button_back_first(monkeypatch):
    done, (r, w) = [], os.pipe()
    monkeypatch.setattr(O, "give", lambda fd: done.append(os.fstat(fd) and fd))
    O.close(r)
    assert done == [r]
    with pytest.raises(OSError):
        os.fstat(r)
    os.close(w)


def test_steam_s_other_way_to_a_controller_is_seen(tmp_path):
    for n, there in ((1, True), (2, False)):
        raw = tmp_path / f"input/event{n}/device/device/hidraw/hidraw{n}"
        raw.mkdir(parents=True)
        if there:
            (tmp_path / f"hidraw{n}").touch()               # the rights are the person's. For the other one there is nothing that this person may read
    (tmp_path / "input/event3/device/device").mkdir(parents=True)
    assert [O.only(f"/dev/input/event{n}", tmp_path / "input", tmp_path) for n in (1, 2, 3)] == [False, True, True]


def test_a_program_that_hangs_while_it_holds_a_controller_is_ended_by_the_kernel():
    """And with it the hold. Python's own part of the program doesn't have to run for that."""
    code = "import sys, time; sys.path.insert(0, sys.argv[1]); from tgos.console import own; own.HANGS = 0.3; own.alarm(True); time.sleep(0.1); own.alarm({'a': 1}); time.sleep(20)"
    ended = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT / "src")], timeout=15)
    assert ended.returncode == -signal.SIGALRM
    free = subprocess.run([sys.executable, "-I", "-c", code.replace("own.alarm({'a': 1}); time.sleep(20)", "own.alarm(set()); time.sleep(0.6)"), str(ROOT / "src")], timeout=15)
    assert free.returncode == 0
