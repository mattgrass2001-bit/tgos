"""Unit tests for the balloon of the gentle test (bench/tgosbench/vramballoon.py, KI-82). UNIT only: the card is made up (class Card below). It answers the two calls to
the kernel and keeps the files dmem.current and mem_info_vram_used as the kernel would. No graphics card and no real memory of one is involved, so these tests show what
the program does with the kernel's answers, and not that the kernel answers so.

Most tests run the state machine in this process with a clock that jumps. The tests of signals, of the time limit and of a parent that is gone run the program's real
main() in a child process: a child imports this file and puts the made-up card in the place of vramballoon.ioctl and vramballoon.read. The program itself has no switch
for a made-up card.
Run: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider bench/tests/test_vramballoon.py
"""
from __future__ import annotations

import errno
import os
import signal
import struct
import subprocess
import sys
import time
from pathlib import Path

import pytest

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH))

from tgosbench import vramballoon as vb  # noqa: E402

MIB = 1 << 20
PCI = "0000:03:00.0"
REGION = f"drm/{PCI}/vram"


class Card:
    """A card of `total` MiB. `protected` and `unprotected` are what other programs have on it."""

    def __init__(self, root: Path, total=2048, protected=256, unprotected=256):
        self.total, self.protected, self.unprotected = total, protected, unprotected
        self.blocks: dict[int, list] = {}                   # handle -> [MiB, is it on the card]
        self.next, self.calls, self.closed = 1, [], []
        self.fail_create = self.fail_close = 0              # an error number: the kernel's answer from now on
        self.most_off_card = 0
        self.accounted = True                               # does the balloon's own cgroup have dmem.current? If not, its slice is charged
        self.pci, self.cgroup, self.device = root / "devices" / PCI, root / "cgroup/app.slice/balloon.scope", root / "renderD128"
        for folder in (self.pci, self.cgroup, root / "drivers/amdgpu"):
            folder.mkdir(parents=True)
        (self.pci / "driver").symlink_to(root / "drivers/amdgpu")
        self.device.touch()
        self.root = root
        self.show()

    @property
    def resident(self) -> int:
        return sum(mib for mib, on_card in self.blocks.values() if on_card)

    @property
    def used(self) -> int:
        return self.protected + self.unprotected + self.resident

    def show(self) -> None:
        if not self.accounted:
            (self.cgroup / "dmem.current").unlink(missing_ok=True)
        charged = self.cgroup if self.accounted else self.cgroup.parent
        for path, text in ((self.pci / "mem_info_vram_total", f"{self.total * MIB}\n"), (self.pci / "mem_info_vram_used", f"{self.used * MIB}\n"),
                           (charged / "dmem.current", f"drm/0000:12:00.0/vram 0\n{REGION} {self.resident * MIB}\n")):
            new = path.with_name(path.name + ".new")        # the tests read these files while a child process writes them
            new.write_text(text)
            new.replace(path)

    def push_out(self, count: int) -> None:
        """Somebody needs room: the oldest blocks of the balloon go, and their handles stay."""
        for block in [b for b in self.blocks.values() if b[1]][:count]:
            block[1] = False
            self.protected += block[0]
        self.show()

    def ioctl(self, fd: int, number: int, argument: bytearray) -> None:
        os.fstat(fd)                                        # a closed device is an error here too
        if number == vb.GEM_CREATE:
            size, alignment, domains, flags = struct.unpack("=QQQQ", argument)
            self.calls.append((size, alignment, domains, flags))
            if self.fail_create:
                raise OSError(self.fail_create, os.strerror(self.fail_create))
            mib = size // MIB
            lack = mib - (self.total - self.used)
            on_card = lack <= self.unprotected
            if on_card:
                self.unprotected -= max(0, lack)
            self.blocks[self.next] = [mib, on_card]
            struct.pack_into("=I", argument, 0, self.next)
            self.next += 1
            self.most_off_card = max(self.most_off_card, sum(not b[1] for b in self.blocks.values()))
        elif number == vb.GEM_CLOSE:
            handle, _ = struct.unpack("=II", argument)
            if self.fail_close or handle not in self.blocks:
                raise OSError(self.fail_close or errno.EINVAL, "no")
            del self.blocks[handle]
            self.closed.append(handle)
        else:
            raise OSError(errno.ENOTTY, "not a call this card knows")
        self.show()

    def read(self, path: Path) -> str:
        return "1:name=systemd:/other\n0::/app.slice/balloon.scope\n" if str(path) == "/proc/self/cgroup" else path.read_text()

    def arguments(self, fill=512, then=1024, **more) -> list[str]:
        given = {"device": self.device, "region": REGION, "fill-to": fill, "then-to": then, "log": self.root / "log.csv", "cgroup-root": self.root / "cgroup",
                 "card-sysfs": self.pci, "seconds": 20, **{k.replace("_", "-"): v for k, v in more.items()}}
        return [f"--{k}" if v is True else f"--{k}={v}" for k, v in given.items()]


class Clock:
    """Time that passes only in sleep(). `at` holds what happens at a time."""

    def __init__(self):
        self.now, self.at, self.sleeps = 1000.0, [], []

    def monotonic(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        assert seconds >= 0 and len(self.sleeps) < 5000, "a loop that does not pause"
        self.sleeps.append(seconds)
        self.now += seconds
        while self.at and self.at[0][0] <= self.now - 1000:
            self.at.pop(0)[1]()


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(vb, "time", c)
    return c


@pytest.fixture(autouse=True)
def signals_as_before():
    kept = {s: signal.getsignal(s) for s in (signal.SIGUSR1, signal.SIGTERM, signal.SIGINT, signal.SIGALRM, signal.SIGTSTP)}
    yield
    signal.setitimer(signal.ITIMER_REAL, 0)
    for s, handler in kept.items():
        signal.signal(s, handler)


@pytest.fixture
def make(tmp_path, monkeypatch):
    def card(**numbers) -> Card:
        c = Card(tmp_path, **numbers)
        monkeypatch.setattr(vb, "ioctl", c.ioctl)
        monkeypatch.setattr(vb, "read", c.read)
        return c
    return card


def read_log(root: Path) -> tuple[list[dict], list[str]]:
    """The ticks as dicts, and the events from the first tick on (the lines of the wait before it have their own tests)."""
    lines = (root / "log.csv").read_text().splitlines()
    names = lines[0].removeprefix("# ").split(",")
    ticks = [dict(zip(names, line.split(","), strict=True)) for line in lines if not line.startswith("#")]
    return ([{k: v if k == "phase" else float(v) if k.startswith("t_") else int(v) if v else None for k, v in t.items()} for t in ticks],
            [line for line in lines[1:] if line.startswith("#") and not line.startswith(("# waiting for", "# charge is read from"))])


# ------------------------------------------------------------------------------------------------ what goes to the kernel
def test_the_numbers_of_the_calls_follow_the_kernels_formula():
    def ioc(direction, kind, number, size):                 # include/uapi/asm-generic/ioctl.h
        return direction << 30 | size << 16 | ord(kind) << 8 | number
    write, read_and_write = 1, 3
    assert vb.GEM_CREATE == ioc(read_and_write, "d", 0x40, struct.calcsize(vb.CREATE_ARG)) == 0xC0206440
    assert vb.GEM_CLOSE == ioc(write, "d", 0x09, struct.calcsize(vb.CLOSE_ARG)) == 0x40086409


def test_the_argument_has_the_four_values_in_order_and_the_handle_is_read_from_its_start(make, clock, monkeypatch):
    seen = []

    def kernel(fd, number, argument):
        assert type(argument) is bytearray
        seen.append((number, bytes(argument)))
        if number == vb.GEM_CREATE:
            argument[:] = b"\x44\x33\x22\x11" + b"\xff" * 28         # only the first 4 bytes are the handle
    card = make()
    monkeypatch.setattr(vb, "ioctl", kernel)                # dmem.current never grows, so the block is closed again
    assert vb.main(card.arguments()) == 0
    assert seen[0] == (0xC0206440, b"".join(v.to_bytes(8, "little") for v in (64 * MIB, 4096, 0x6, 0x1002))) and len(seen[0][1]) == 32
    assert seen[1] == (0x40086409, b"\x44\x33\x22\x11" + bytes(4))


def test_the_real_ioctl_hands_the_kernels_answer_back():
    """fcntl.ioctl changes the bytearray in place. A pipe answers FIONREAD without any special device."""
    import termios
    r, w = os.pipe()
    try:
        os.write(w, b"12345")
        argument = bytearray(4)
        vb.ioctl(r, termios.FIONREAD, argument)
        assert struct.unpack("=i", argument)[0] == 5
    finally:
        os.close(r)
        os.close(w)


# ------------------------------------------------------------------------------------------------ the phases
def test_fill_then_squeeze_then_hold_then_everything_back(make, clock):
    card = make()
    assert vb.main(card.arguments(fill=512, then=1024)) == 0
    ticks, events = read_log(card.root)
    assert [p for i, p in enumerate(t["phase"] for t in ticks) if i == 0 or ticks[i - 1]["phase"] != p] == ["fill", "squeeze", "hold"]
    fill = [t["asked_mib"] for t in ticks if t["phase"] == "fill"]
    squeeze = [t["asked_mib"] for t in ticks if t["phase"] == "squeeze"]
    assert fill == [512]                                    # 4096 MiB per second at 8 ticks per second
    assert squeeze == list(range(528, 1025, 16))            # 128 MiB per second
    assert {c[0] // MIB for c in card.calls} == {64, 16} and max(t["asked_mib"] for t in ticks) == 1024
    assert ticks[-1]["resident_mib"] == 1024 and ticks[-1]["card_used_mib"] == 1536 and ticks[-1]["refused"] == 0
    assert not card.blocks and len(card.closed) == len(card.calls)
    assert "hold at 1024 MiB asked" in events[0] and events[-1].startswith("# released: 40 of 40 blocks closed") and "the time is over" in events[-1]
    assert "resident_mib=0" in events[-1]
    assert 19.8 < clock.now - 1000 <= 20.001                # --seconds


@pytest.mark.parametrize("rate, levels", [(1024, [128, 256, 384, 512]), (2048, [256, 512]), (256, [0, 64, 64, 128, 128, 192, 192, 256, 256, 320, 320, 384, 384, 448, 448, 512])])
def test_the_speed_of_the_fill_is_an_option_and_the_squeeze_keeps_its_own(make, clock, rate, levels):
    card = make()
    assert vb.main(card.arguments(fill=512, then=1024, fill_mib_per_s=rate)) == 0
    ticks, _ = read_log(card.root)
    assert [t["asked_mib"] for t in ticks if t["phase"] == "fill"] == levels
    assert [t["asked_mib"] for t in ticks if t["phase"] == "squeeze"] == list(range(528, 1025, 16))


def test_it_never_asks_for_more_than_then_to_also_with_odd_numbers(make, clock):
    card = make()
    assert vb.main(card.arguments(fill=100, then=205, small_mib=30, block_mib=70)) == 0
    assert sum(c[0] for c in card.calls) == 205 * MIB and [c[0] // MIB for c in card.calls][:2] == [70, 30]
    assert max(t["asked_mib"] for t in read_log(card.root)[0]) == 205


def test_unprotected_memory_is_pushed_out_and_the_balloon_goes_on(make, clock):
    card = make(total=1024, protected=256, unprotected=256)
    assert vb.main(card.arguments(fill=448, then=704)) == 0
    ticks, _ = read_log(card.root)
    full = [t for t in ticks if t["card_used_mib"] == 1024]
    assert full[0]["resident_mib"] == 512 and full[-1]["resident_mib"] == 704        # it grew while the card's use stayed the same
    assert full[-1]["refused"] == 0 and card.unprotected == 64


def test_a_block_off_the_card_is_closed_at_once_and_ends_growth(make, clock):
    card = make(total=1024, protected=512, unprotected=0)
    assert vb.main(card.arguments(fill=256, then=1024)) == 0
    ticks, events = read_log(card.root)
    assert len(card.calls) == 4 + 16 + 1 and card.most_off_card == 1          # one refused block, and never a second one: the card has no room for a top-up
    assert ticks[-1] | {"t_monotonic": 0} == {"t_monotonic": 0, "phase": "hold", "blocks": 20, "asked_mib": 512, "resident_mib": 512, "card_used_mib": 1024, "refused": 1}
    assert events[0].startswith("# saturated at 512 MiB asked: a new block got no memory on the card")
    assert card.closed[0] == 21                             # the refused block itself, long before the others
    assert card.protected == 512


def test_a_refusal_in_fill_ends_growth_too(make, clock):
    card = make(total=512, protected=400, unprotected=0)
    assert vb.main(card.arguments(fill=256, then=300, no_top_up=True)) == 0
    assert [c[0] // MIB for c in card.calls] == [64, 64] and read_log(card.root)[0][0]["phase"] == "hold"


def test_an_error_of_the_kernel_ends_growth_and_its_name_is_logged(make, clock):
    card = make()
    clock.at.append((1.0, lambda: setattr(card, "fail_create", errno.ENOMEM)))
    assert vb.main(card.arguments(no_top_up=True)) == 0
    ticks, events = read_log(card.root)
    assert "saturated at" in events[0] and "ENOMEM" in events[0]
    assert ticks[-1]["refused"] == 1 and ticks[-1]["phase"] == "hold" and ticks[-1]["resident_mib"] == ticks[-1]["asked_mib"] > 512
    assert not card.blocks


def test_a_call_that_a_signal_interrupts_is_not_a_refusal(make, clock):
    card = make()
    clock.at += [(1.0, lambda: setattr(card, "fail_create", errno.EINTR)), (2.0, lambda: setattr(card, "fail_create", 0))]
    assert vb.main(card.arguments()) == 0
    ticks, events = read_log(card.root)
    assert ticks[-1]["refused"] == 0 and ticks[-1]["asked_mib"] == 1024 and not any("saturated" in e for e in events)


def test_dmem_current_that_vanishes_counts_as_no_memory(make, clock):
    card = make()
    show = card.show

    def gone():
        card.show = lambda: (show(), (card.cgroup / "dmem.current").unlink())
        card.show()
    clock.at.append((1.0, gone))
    assert vb.main(card.arguments(no_top_up=True)) == 0
    ticks, events = read_log(card.root)
    assert "dmem.current could not be read" in events[0] and ticks[-1]["resident_mib"] is None and ticks[-1]["refused"] == 1 and not card.blocks


# ------------------------------------------------------------------------------------------------ hold
def test_blocks_pushed_out_show_as_resident_falling_and_are_not_replaced_beyond_then_to(make, clock):
    card = make()

    def free_room():
        card.protected -= 128
        card.show()
    clock.at += [(8.0, lambda: card.push_out(2)), (10.0, free_room)]
    assert vb.main(card.arguments()) == 0
    ticks, _ = read_log(card.root)
    assert (ticks[-1]["blocks"], ticks[-1]["asked_mib"], ticks[-1]["resident_mib"]) == (40, 1024, 1024 - 128)
    assert sum(c[0] for c in card.calls) == 1024 * MIB


def saturated_then_room(card, clock, mib):
    def leaves():
        card.protected -= mib
        card.show()
    clock.at.append((8.0, leaves))


def test_top_up_takes_the_room_that_appears_one_small_block_per_tick(make, clock):
    card = make(total=1024, protected=512, unprotected=0)
    saturated_then_room(card, clock, 100)
    assert vb.main(card.arguments(fill=256, then=1024)) == 0
    asked = [t["asked_mib"] for t in read_log(card.root)[0] if t["t_monotonic"] >= 1007.9]
    assert asked[:8] == [512, 528, 544, 560, 576, 592, 608, 608] and asked[-1] == 608          # 4 MiB of room are left: less than a small block
    assert read_log(card.root)[0][-1]["refused"] == 1


def test_top_up_stops_at_then_to(make, clock):
    card = make(total=1024, protected=512, unprotected=0)
    saturated_then_room(card, clock, 400)
    assert vb.main(card.arguments(fill=256, then=540)) == 0
    assert read_log(card.root)[0][-1]["asked_mib"] == 540 and card.total - card.used > 300


def test_no_top_up(make, clock):
    card = make(total=1024, protected=512, unprotected=0)
    saturated_then_room(card, clock, 400)
    assert vb.main(card.arguments(fill=256, then=1024, no_top_up=True)) == 0
    assert read_log(card.root)[0][-1]["asked_mib"] == 512


def test_a_refusal_in_hold_closes_the_block_and_the_next_tick_tries_again(make, clock):
    card = make(total=1024, protected=512, unprotected=0)
    real = card.ioctl

    def off_the_card(fd, number, argument):
        real(fd, number, argument)
        if number == vb.GEM_CREATE and 1008 < clock.now < 1009:              # somebody else was faster
            card.blocks[card.next - 1][1] = False
            card.show()
    vb.ioctl = off_the_card                                 # the fixture puts the old one back
    saturated_then_room(card, clock, 64)
    assert vb.main(card.arguments(fill=256, then=1024)) == 0
    last = read_log(card.root)[0][-1]
    assert last["refused"] > 2 and last["asked_mib"] == last["resident_mib"] == 576 and card.most_off_card == 1


# ------------------------------------------------------------------------------------------------ giving back
def test_blocks_that_do_not_close_are_logged_and_the_program_still_ends(make, clock):
    card = make()
    clock.at.append((10.0, lambda: setattr(card, "fail_close", errno.EINVAL)))
    before = os.listdir("/proc/self/fd")
    assert vb.main(card.arguments()) == 0
    _, events = read_log(card.root)
    assert sum("could not be closed: EINVAL" in e for e in events) == 40 and events[-1].startswith("# released: 0 of 40 blocks closed")
    assert len(os.listdir("/proc/self/fd")) == len(before)  # the device is closed, and with it the kernel frees the blocks


def test_a_refused_block_that_does_not_close_stops_every_new_one(make, clock):
    card = make(total=1024, protected=512, unprotected=0)
    card.fail_close = errno.EIO
    saturated_then_room(card, clock, 400)
    assert vb.main(card.arguments(fill=256, then=1024)) == 0
    assert len(card.calls) == 21 and len(card.blocks) == 21


def test_an_interrupted_close_is_tried_again(make, clock):
    card = make()
    real, interrupted = card.ioctl, []

    def first_time_interrupted(fd, number, argument):
        handle = bytes(argument[:4])
        if number == vb.GEM_CLOSE and handle not in interrupted:
            interrupted.append(handle)
            raise InterruptedError(errno.EINTR, "signal")
        real(fd, number, argument)
    vb.ioctl = first_time_interrupted
    assert vb.main(card.arguments()) == 0
    assert not card.blocks and len(interrupted) == 40


@pytest.mark.parametrize("breaks", ["log", "program"])
def test_an_error_in_the_middle_gives_everything_back_and_ends_with_1(make, clock, monkeypatch, capsys, breaks):
    card = make()
    if breaks == "log":                                     # as on a full disk: every later line fails too
        write = vb.Balloon.write

        def full(self, line):
            if clock.now > 1002:
                raise OSError(errno.ENOSPC, "No space left on device")
            write(self, line)
        monkeypatch.setattr(vb.Balloon, "write", full)
    else:
        clock.at.append((2.0, lambda: monkeypatch.setattr(vb.Balloon, "step", None)))
    assert vb.main(card.arguments()) == 1
    assert len(card.calls) > 10 and not card.blocks
    assert "an error" in capsys.readouterr().err


# ------------------------------------------------------------------------------------------------ time
def test_every_tick_sleeps_and_a_late_one_is_not_made_up_for(make, clock):
    card = make()
    real = card.ioctl

    def slow(fd, number, argument):                         # each call takes longer than a tick
        real(fd, number, argument)
        if number == vb.GEM_CREATE:
            clock.now += 0.3
    vb.ioctl = slow
    assert vb.main(card.arguments()) == 0
    ticks, _ = read_log(card.root)
    assert len(clock.sleeps) == 1 + len(ticks) and min(clock.sleeps[1:-1]) > 0.1          # the first pause is the one of the wait for dmem.current
    assert max(b["asked_mib"] - a["asked_mib"] for a, b in zip(ticks, ticks[1:]) if b["phase"] == "squeeze") == 16


def test_ticks_do_not_drift(make, clock):
    card = make()
    assert vb.main(card.arguments()) == 0
    assert len(read_log(card.root)[0]) == 160               # 20 seconds, 8 per second


# ------------------------------------------------------------------------------------------------ refusals
@pytest.mark.parametrize("change, words", [
    ({"fill": 1025}, "--then-to must be at least"), ({"fill": -1}, "--fill-to at least 0"), ({"small_mib": 65}, "--small-mib"), ({"small_mib": 0}, "--small-mib"),
    ({"step_mib_per_s": 0}, "--step-mib-per-s"), ({"step_mib_per_s": "nan"}, "--step-mib-per-s"), ({"fill_mib_per_s": 0}, "--fill-mib-per-s"), ({"fill_mib_per_s": "inf"}, "--fill-mib-per-s"),
    ({"wait_charge": -1}, "--wait-charge"), ({"wait_charge": "nan"}, "--wait-charge"), ({"tick": 0}, "--tick"), ({"tick": "nan"}, "--tick"),
    ({"seconds": "inf"}, "--seconds"), ({"seconds": 0}, "--seconds"), ({"then": "much"}, "wrong arguments"), ({"surprise": 1}, "wrong arguments"),
    ({"region": "drm/0000:12:00.0/vram"}, "does not belong to"), ({"log": "/proc/none/log.csv"}, "cannot write the log"), ({"device": "/none/renderD128"}, "cannot open"),
])
def test_wrong_arguments_are_refused_in_one_sentence(make, clock, capsys, change, words):
    card = make()
    assert vb.main(card.arguments(**change)) == 3
    err = capsys.readouterr().err
    assert words in err and err.count("\n") == 1 and not card.calls


def test_another_driver_or_no_card_is_refused(make, clock, capsys):
    card = make()
    (card.pci / "driver").unlink()
    assert vb.main(card.arguments()) == 3 and "driver cannot be read" in capsys.readouterr().err
    (card.pci / "driver").symlink_to(card.root / "drivers/i915")
    assert vb.main(card.arguments()) == 3 and "is i915; only amdgpu" in capsys.readouterr().err
    (card.pci / "driver").unlink()
    (card.pci / "driver").symlink_to(card.root / "drivers/amdgpu")
    (card.pci / "mem_info_vram_used").unlink()
    assert vb.main(card.arguments()) == 3 and "cannot read how much memory" in capsys.readouterr().err
    assert not card.calls


# ------------------------------------------------------------------------------------------------ the wait for its own cgroup's dmem.current
@pytest.fixture
def opened(monkeypatch, clock):
    """When the device was opened, in seconds since the start."""
    times, real = [], os.open

    def note(path, flags, *more, **named):
        if Path(path).name == "renderD128" and flags & os.O_RDWR:           # Card's touch() opens it only for writing
            times.append(clock.now - 1000)
        return real(path, flags, *more, **named)
    monkeypatch.setattr(os, "open", note)
    return times


def raw_log(root: Path) -> list[str]:
    return (root / "log.csv").read_text().splitlines()


@pytest.mark.parametrize("more, waited", [({}, 10), ({"wait_charge": 3}, 3), ({"wait_charge": 0}, 0)])
@pytest.mark.parametrize("own", ["no file", "another card"])
def test_without_its_own_number_it_takes_nothing_and_ends_with_4(make, clock, capsys, opened, own, more, waited):
    card = make()
    if own == "no file":                                    # the slice's own file names the card, and must not be taken for the balloon's
        card.accounted = False
        card.show()
        assert vb.region_value(card.cgroup.parent / "dmem.current", REGION) == 0
    else:
        (card.cgroup / "dmem.current").write_text("drm/0000:12:00.0/vram 0\n")
    assert vb.main(card.arguments(**more)) == 4
    err = capsys.readouterr().err
    assert "cannot see where my memory is" in err and err.count("\n") == 1
    assert waited <= clock.now - 1000 < waited + 0.1
    assert not card.calls and not opened
    log = raw_log(card.root)
    assert log[:-1] == ["# " + vb.COLUMNS] + ["# waiting for the cgroup's dmem.current"] * (waited > 0) and log[-1].startswith("# released: 0 of 0 blocks closed")


def test_it_starts_when_its_own_file_appears_and_not_before(make, clock, opened):
    card = make()
    card.accounted = False
    card.show()

    def switched_on():
        assert not card.calls and not opened
        card.accounted = True
        card.show()
    clock.at.append((4.01, switched_on))
    assert vb.main(card.arguments()) == 0
    # Looks every 50 ms; and one more look after the first that saw the file, because the kernel makes the file before it moves the program to the new accounting.
    assert len(opened) == 1 and 4.05 + 0.049 < opened[0] < 4.05 + 0.051
    log = raw_log(card.root)
    assert log[:3] == ["# " + vb.COLUMNS, "# waiting for the cgroup's dmem.current", f"# charge is read from {card.cgroup / 'dmem.current'}"]
    assert not log[3].startswith("#") and sum(line.startswith("# waiting") for line in log) == 1
    ticks, _ = read_log(card.root)
    assert ticks[-1]["resident_mib"] == ticks[-1]["asked_mib"] == 1024 and ticks[-1]["refused"] == 0


def test_a_file_that_is_there_from_the_start_is_not_waited_for(make, clock, opened):
    card = make()
    assert vb.main(card.arguments(wait_charge=0)) == 0
    assert raw_log(card.root)[:2] == ["# " + vb.COLUMNS, f"# charge is read from {card.cgroup / 'dmem.current'}"] and opened[0] < 0.06


def test_the_time_limit_ends_the_wait_too(make, clock, opened):
    card = make()
    card.accounted = False
    card.show()
    assert vb.main(card.arguments(seconds=2, wait_charge=10)) == 0
    assert 2 <= clock.now - 1000 < 2.1 and not opened and "the time is over" in raw_log(card.root)[-1]


def test_no_cgroup_of_version_2_ends_with_4(make, clock, capsys, monkeypatch, opened):
    card = make()
    monkeypatch.setattr(vb, "read", lambda path: "1:name=systemd:/x\n" if str(path) == "/proc/self/cgroup" else path.read_text())
    assert vb.main(card.arguments()) == 4 and "cannot see where my memory is" in capsys.readouterr().err
    assert not card.calls and not opened


def test_the_docstring_says_what_cannot_be_handled():
    assert "What it cannot handle: SIGSTOP." in vb.__doc__ and "It is not a game" in vb.__doc__


def test_the_real_program_refuses_a_device_that_is_no_card(tmp_path):
    """As it is started on a PC, with nothing replaced."""
    r = subprocess.run([sys.executable, "-m", "tgosbench.vramballoon", "--device", "/dev/null", "--region", REGION, "--fill-to", "1", "--then-to", "2",
                        "--log", str(tmp_path / "log.csv")], cwd=BENCH, capture_output=True, text=True, timeout=30)
    assert r.returncode == 3 and r.stderr.startswith("vramballoon: /dev/null is not a graphics card") and r.stderr.count("\n") == 1
    assert not (tmp_path / "log.csv").exists()


def test_it_imports_only_the_standard_library_and_no_ctypes():
    import ast
    names = set()
    for node in ast.walk(ast.parse(Path(vb.__file__).read_text())):
        if isinstance(node, ast.Import):
            names |= {n.name for n in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module)
    assert names <= sys.stdlib_module_names and "ctypes" not in names


# ------------------------------------------------------------------------------------------------ the real program as a child process, with real time and real signals
def child(root: str, how: str, *argv: str) -> int:
    card = Card(Path(root))
    if how == "unaccounted":
        card.accounted = False
        card.show()
    vb.read = card.read
    vb.ioctl = card.ioctl
    if how == "hangs":                                      # the release never ends
        vb.LATE = 1

        def hang(fd, number, argument):
            while number == vb.GEM_CLOSE:
                time.sleep(1)
            card.ioctl(fd, number, argument)
        vb.ioctl = hang
    return vb.main(argv)


def command(root: Path, *more: str, how: str = "") -> list[str]:
    argv = ["--device", f"{root}/renderD128", "--region", REGION, "--fill-to", "512", "--then-to", "1500", "--log", f"{root}/log.csv", "--cgroup-root", f"{root}/cgroup",
            "--card-sysfs", f"{root}/devices/{PCI}", *(more or ("--seconds", "30"))]
    code = f"import sys; sys.path[:0] = [{str(BENCH)!r}, {str(BENCH / 'tests')!r}]; import test_vramballoon as t; sys.exit(t.child(*sys.argv[1:]))"
    return [sys.executable, "-c", code, str(root), how, *argv]


def wait_for(what, seconds=30):
    end = time.monotonic() + seconds
    while not what():
        assert time.monotonic() < end, "it did not come true in time"
        time.sleep(0.02)


def on_the_card(root: Path) -> int:
    return (vb.region_value(root / "cgroup/app.slice/balloon.scope/dmem.current", REGION) or 0) // MIB


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_sigusr1_holds_and_sigterm_or_sigint_gives_back(tmp_path, sig):
    p = subprocess.Popen(command(tmp_path))
    try:
        wait_for(lambda: on_the_card(tmp_path) >= 560)
        p.send_signal(signal.SIGUSR1)
        wait_for(lambda: "# signal SIGUSR1: hold" in (tmp_path / "log.csv").read_text())
        time.sleep(0.5)
        assert p.poll() is None and on_the_card(tmp_path) >= 560
        p.send_signal(sig)
        assert p.wait(20) == 0                              # its own time limit is 30 seconds
    finally:
        p.kill()
        p.wait()
    ticks, events = read_log(tmp_path)
    assert on_the_card(tmp_path) == 0 and f"because: signal {sig.name}" in events[-1]
    assert any(t["phase"] == "hold" for t in ticks)


def test_sigusr1_without_top_up_stops_growth_within_one_tick(tmp_path):
    p = subprocess.Popen(command(tmp_path, "--seconds", "60", "--no-top-up"))
    log = tmp_path / "log.csv"
    try:
        wait_for(lambda: on_the_card(tmp_path) >= 560)
        p.send_signal(signal.SIGUSR1)
        wait_for(lambda: log.read_text().partition("# signal SIGUSR1")[2].count(",hold,") >= 5)
        p.terminate()
        assert p.wait(30) == 0
    finally:
        p.kill()
        p.wait()
    ticks, events = read_log(tmp_path)
    at, asked = (float(events[0].partition(name)[2].split()[0]) for name in ("; t=", "asked_mib="))
    assert {t["asked_mib"] for t in ticks if t["t_monotonic"] >= at} == {asked}


def test_it_ends_after_its_time(tmp_path):
    begin = time.monotonic()
    assert subprocess.run(command(tmp_path, "--seconds", "1"), timeout=30).returncode == 0
    assert time.monotonic() - begin >= 1
    assert on_the_card(tmp_path) == 0 and "the time is over" in read_log(tmp_path)[1][-1]


def test_ctrl_z_does_not_stop_it_with_the_card_full(tmp_path):
    """Ctrl+Z in the driver's terminal reaches the balloon too. It must go on, so that its time limit still gives the memory back."""
    p = subprocess.Popen(command(tmp_path, "--seconds", "3"), process_group=0)          # a group of its own whose parent is in the same session, as a shell's job
    try:
        wait_for(lambda: on_the_card(tmp_path) >= 128)
        p.send_signal(signal.SIGTSTP)
        assert p.wait(30) == 0
    finally:
        p.kill()
        p.wait()
    assert on_the_card(tmp_path) == 0 and "the time is over" in read_log(tmp_path)[1][-1]


def test_a_release_that_hangs_is_ended_by_the_alarm(tmp_path):
    p = subprocess.Popen(command(tmp_path, "--seconds", "30", how="hangs"))
    try:
        wait_for(lambda: on_the_card(tmp_path) >= 128)
        p.terminate()
        assert p.wait(30) == -signal.SIGALRM                # one second after the SIGTERM here, 10 on a PC
    finally:
        p.kill()
        p.wait()


def test_it_gives_back_when_its_parent_is_gone(tmp_path):
    middle = "import subprocess, sys, time; print(subprocess.Popen(sys.argv[1:]).pid, flush=True); time.sleep(60)"
    p = subprocess.Popen([sys.executable, "-c", middle, *command(tmp_path)], stdout=subprocess.PIPE, text=True)
    balloon = int(p.stdout.readline())
    try:
        wait_for(lambda: on_the_card(tmp_path) >= 128)
        p.kill()
        p.wait()
        wait_for(lambda: "# released" in (tmp_path / "log.csv").read_text(), 20)              # its own time limit is 30 seconds
    finally:
        p.kill()
        p.stdout.close()
        try:
            os.kill(balloon, signal.SIGKILL)
        except ProcessLookupError:
            pass
    assert on_the_card(tmp_path) == 0 and "the program that started the balloon is gone" in read_log(tmp_path)[1][-1]


def waits(root: Path) -> bool:
    return (root / "log.csv").exists() and "# waiting for the cgroup's dmem.current" in (root / "log.csv").read_text()


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGINT])
def test_a_signal_ends_the_wait(tmp_path, sig):
    p = subprocess.Popen(command(tmp_path, "--seconds", "100", "--wait-charge", "60", how="unaccounted"))
    try:
        wait_for(lambda: waits(tmp_path))
        p.send_signal(sig)
        assert p.wait(30) == 0
    finally:
        p.kill()
        p.wait()
    assert f"# released: 0 of 0 blocks closed, because: signal {sig.name}" in raw_log(tmp_path)[-1]


def test_a_parent_that_is_gone_ends_the_wait(tmp_path):
    middle = "import subprocess, sys, time; print(subprocess.Popen(sys.argv[1:]).pid, flush=True); time.sleep(100)"
    p = subprocess.Popen([sys.executable, "-c", middle, *command(tmp_path, "--seconds", "100", "--wait-charge", "60", how="unaccounted")], stdout=subprocess.PIPE, text=True)
    balloon = int(p.stdout.readline())
    try:
        wait_for(lambda: waits(tmp_path))
        p.kill()
        p.wait()
        wait_for(lambda: "# released" in (tmp_path / "log.csv").read_text())
    finally:
        p.kill()
        p.stdout.close()
        try:
            os.kill(balloon, signal.SIGKILL)
        except ProcessLookupError:
            pass
    assert "the program that started the balloon is gone" in raw_log(tmp_path)[-1]
