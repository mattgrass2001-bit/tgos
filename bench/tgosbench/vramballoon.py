"""Hold the graphics card's memory full without using it, and give it back at once to whoever needs it. Plain Python; nothing to install. AMD cards (amdgpu) only.

This is the balloon of the gentle test for KI-82. It asks the kernel for blocks of the card's memory until the card is full, keeps them, and closes them at the end. It
never maps, reads, writes or submits anything and has no picture, so it cannot hang the card with work of its own. The kernel does work on the card for it: a copy engine clears
a new block that is not known to be clear, and wipes every block when it is freed (amdgpu_gem.c, amdgpu_object.c), so a release may take a moment. While the kernel makes room for a
block it holds the lock of the buffer it pushes out, as for any program. It is not a game: it stands for "a protected program has filled the card" and for nothing more.

    python3 -m tgosbench.vramballoon --device /dev/dri/renderD128 --region drm/0000:03:00.0/vram --fill-to 13000 --then-to 14500 --log OUT.csv

Why it does little to other programs: two facts about the kernel, read in the source of linux 7.3.6. Below each is what the development PC showed (E-446, PHYSICAL, 16 turns).
  1. Its blocks are "discardable" (AMDGPU_GEM_CREATE_DISCARDABLE). When the kernel needs room it looks at such blocks before ordinary ones that have the same protection
     (dmem.low), and it throws them away instead of copying them. So the balloon gives way quickly, and what it loses does not go into the PC's memory.
     Seen: in 8 of 8 turns with an unprotected desktop it held less at the end than it had asked for. Only read: the order, and that a lost block is not copied.
  2. A new block may lie on the card or in the PC's memory (domains VRAM and GTT). To make room for it the kernel pushes out memory of cgroups above their dmem.low, and
     only if the balloon's own cgroup is below its dmem.low (one without a value of its own gets a share of its parents'). If that gives no room, the block goes to the PC's memory. The balloon sees that its share of the card did not
     grow, closes the block at once and stops growing ("saturated"). So it does not push protected memory of other programs off the card. This holds while the PC's memory
     has room for the one block; if neither place had room, the kernel would search again with force.
     Seen: it stopped by itself in 8 of 8 turns with a protected desktop, and no buffer was moved off the card in the 7 of them that had a trace.
It does push out memory without protection. That is what the test needs, and it is why this program is not harmless to a desktop whose dmem.low is 0.

Before the first block it waits, at most --wait-charge seconds, until its OWN cgroup has a file dmem.current that names --region. In a new slice the kernel's accounting of
the card's memory is switched on a little after the start. A block made before that is charged to the slice instead, and then the balloon would push out its own blocks. The
device is opened only after the wait, because opening it already takes a few KiB of the card. It never reads the file of a cgroup above its own. The wait is part of --seconds.

Phases:
  fill      blocks of --block-mib, --fill-mib-per-s, up to --fill-to
  squeeze   blocks of --small-mib, --step-mib-per-s, up to --then-to
  hold      from --then-to, from SIGUSR1, or from "saturated" on: keeps everything. While the card has room for a small block and less than --then-to was asked for, it takes
            one more per tick, so the card stays full when somebody else gives memory back. --no-top-up switches this off.
  release   closes every block and ends: at SIGTERM or SIGINT, after --seconds, or when the program that started it is gone. If it hangs, SIGALRM ends it 10 seconds after
            that, and the kernel frees everything when a program ends.

What it cannot handle: SIGSTOP. (Ctrl+Z, SIGTSTP, is ignored.) No program can catch or ignore SIGSTOP, and while the balloon is stopped, neither --seconds nor SIGALRM nor
SIGTERM ends it, and it does not see that its parent is gone. SIGKILL ends it at once, also while it is stopped, and the kernel then frees everything. That is what whoever
started it has to send when it does not end after a SIGTERM. SIGCONT lets it go on, and then it ends by itself if its time is over or a SIGTERM waits. If nobody sends either,
it keeps its handles; the kernel can still push its blocks off the card, because that needs nothing from the program.

The log has one line per tick:
  t_monotonic    seconds of CLOCK_MONOTONIC, the clock of the kernel's traces
  phase          fill, squeeze or hold
  blocks         how many blocks the balloon has handles for
  asked_mib      the size of those blocks together
  resident_mib   how much of the card the balloon's cgroup has (dmem.current). If this falls while `blocks` stays the same, somebody pushed blocks of the balloon out
  card_used_mib  how much of the card all programs together use (mem_info_vram_used)
  refused        how many new blocks got no memory on the card so far (all closed again), errors of the kernel included
resident_mib and card_used_mib are empty when the kernel's file could not be read. Lines with # are the header, which is the first line and is written before the wait, and
events: "# waiting for the cgroup's dmem.current" (only if it is not there at the first look), "# charge is read from PATH", "# saturated at N MiB asked: why", "# signal ...",
"# released: ...". The first line without # comes after the wait.

Exit codes: 0 released in order; 1 it broke off because of an error, after giving everything back; 3 refused before anything was allocated; 4 its own cgroup did
not show within --wait-charge how much of the card it has, and nothing was allocated. A signal that arrives in the first moments, before Python has started this program, ends it in the usual way of that signal.
"""
from __future__ import annotations

import argparse
import errno
import fcntl
import os
import signal
import struct
import sys
import time
from pathlib import Path

# The numbers of the two calls, by the kernel's formula _IOC(direction, 'd', number, size) = direction << 30 | size << 16 | ord('d') << 8 | number
GEM_CREATE = 0xC0206440                 # _IOWR('d', 0x40, 32): DRM_IOCTL_AMDGPU_GEM_CREATE; 0x40 is DRM_COMMAND_BASE, amdgpu's own calls start there
GEM_CLOSE = 0x40086409                  # _IOW('d', 0x09, 8): DRM_IOCTL_GEM_CLOSE
CREATE_ARG = "=QQQQ"                    # size, alignment, domains, flags; the kernel writes the handle (u32) over the first 4 bytes
CLOSE_ARG = "=II"                       # handle, padding
ALIGNMENT = 4096
DOMAINS = 0x4 | 0x2                     # VRAM, or else GTT (the PC's memory)
FLAGS = 1 << 1 | 1 << 12                # NO_CPU_ACCESS, DISCARDABLE

MIB = 1 << 20
FILL_MOST, STEP_MOST = 16384, 1024      # MiB per second: the most that --fill-mib-per-s and --step-mib-per-s take
POLL = 0.05                             # seconds between two looks for dmem.current
LATE = 10                               # seconds after which SIGALRM ends a release that hangs
COLUMNS = "t_monotonic,phase,blocks,asked_mib,resident_mib,card_used_mib,refused"


class Refusal(Exception):
    """The balloon does not start. `code` is the exit code."""

    def __init__(self, sentence: str, code: int = 3):
        super().__init__(sentence)
        self.code = code


class Asked:
    """What the signals asked for. The loop looks at it, so no call to the kernel is left half recorded."""
    hold = False
    end = ""


def on_signal(signum, frame):
    if signum == signal.SIGUSR1:
        Asked.hold = True
    else:
        Asked.end = f"signal {signal.Signals(signum).name}"


# ------------------------------------------------------------------------------------------------ all access to the kernel (the tests replace these two)
def ioctl(fd: int, number: int, argument: bytearray) -> None:
    fcntl.ioctl(fd, number, argument, True)


def read(path: Path) -> str:
    return path.read_text()


def number(path: Path) -> int | None:
    try:
        return int(read(path))
    except (OSError, ValueError):
        return None


def region_value(path: Path, region: str) -> int | None:
    """The bytes of one memory region in a dmem file. None: no such file, region or number."""
    try:
        for line in read(path).splitlines():
            name, _, value = line.rpartition(" ")
            if name == region:
                return int(value)
    except (OSError, ValueError):
        pass
    return None


def own_cgroup(root: Path) -> Path:
    try:
        path = next(line[3:] for line in read(Path("/proc/self/cgroup")).splitlines() if line.startswith("0::"))
    except (OSError, StopIteration):
        raise Refusal("cannot see where my memory is: /proc/self/cgroup names no cgroup of version 2", 4) from None
    return root / path.lstrip("/")


class Balloon:
    def __init__(self, fd: int | None, log, current: Path, region: str, card: Path, a: argparse.Namespace):
        self.fd, self.log, self.current, self.region, self.card = fd, log, current, region, card
        self.fill_to, self.then_to, self.block, self.small = a.fill_to, a.then_to, a.block_mib, a.small_mib
        self.fill_rate, self.rate, self.tick, self.top_up = a.fill_mib_per_s, a.step_mib_per_s, a.tick, not a.no_top_up
        self.blocks: list[tuple[int, int]] = []             # (handle, MiB)
        self.phase, self.credit, self.refused = "fill", 0.0, 0
        self.stuck = False                                  # a block could not be closed: then no new one is asked for

    # -------------------------------------------------------------------------------------------- numbers and the log
    @property
    def asked(self) -> int:
        return sum(mib for _, mib in self.blocks)

    def resident(self) -> int | None:
        return region_value(self.current, self.region)

    def room(self) -> int:
        """Free MiB on the card; 0 when that cannot be read, so that nothing is taken."""
        total, used = number(self.card / "mem_info_vram_total"), number(self.card / "mem_info_vram_used")
        return 0 if total is None or used is None else (total - used) // MIB

    def write(self, line: str) -> None:
        self.log.write(line + "\n")
        self.log.flush()

    def event(self, text: str) -> None:
        resident = self.resident()
        self.write(f"# {text}; t={time.monotonic():.3f} asked_mib={self.asked} resident_mib={'' if resident is None else resident // MIB}")

    def write_tick(self) -> None:
        resident, used = (("" if v is None else v // MIB) for v in (self.resident(), number(self.card / "mem_info_vram_used")))
        self.write(f"{time.monotonic():.3f},{self.phase},{len(self.blocks)},{self.asked},{resident},{used},{self.refused}")

    # -------------------------------------------------------------------------------------------- one block
    def close(self, handle: int) -> str:
        """Close one block. Returns what went wrong, or nothing."""
        for _ in range(3):                                  # a signal may interrupt a call; the block is still there then
            try:
                ioctl(self.fd, GEM_CLOSE, bytearray(struct.pack(CLOSE_ARG, handle, 0)))
                return ""
            except OSError as e:
                why = f"block {handle} could not be closed: {errno.errorcode.get(e.errno, e.errno)}"
                if e.errno != errno.EINTR:
                    break
        return why

    def take(self, mib: int) -> str:
        """Ask for one block. Returns why it was refused, or nothing: it is on the card, or a signal came first and nothing was made."""
        before = self.resident()                            # read each time: somebody may have pushed blocks out since the last one
        argument = bytearray(struct.pack(CREATE_ARG, mib * MIB, ALIGNMENT, DOMAINS, FLAGS))
        try:
            ioctl(self.fd, GEM_CREATE, argument)
        except InterruptedError:
            return ""
        except OSError as e:
            self.refused += 1
            return f"the kernel answered {errno.errorcode.get(e.errno, e.errno)}"
        handle = struct.unpack_from("=I", argument)[0]
        self.blocks.append((handle, mib))                   # first of all, so that whatever fails from here on, the block is closed at the end
        after = self.resident()
        if before is not None and after is not None and after - before >= mib * MIB // 2:
            return ""
        self.refused += 1
        if wrong := self.close(handle):
            self.stuck = True
            self.event(wrong)
        else:
            self.blocks.pop()
        return "dmem.current could not be read" if before is None or after is None else "a new block got no memory on the card"

    # -------------------------------------------------------------------------------------------- the phases
    def to(self, phase: str) -> None:
        self.phase, self.credit = phase, 0.0

    def step(self) -> None:
        """What one tick does."""
        if self.phase == "fill" and self.asked >= self.fill_to:
            self.to("squeeze")
        if self.phase == "squeeze" and self.asked >= self.then_to:
            self.to("hold")
            self.event(f"hold at {self.asked} MiB asked: --then-to is reached")
        if self.phase == "hold":
            left = min(self.small, self.then_to - self.asked)
            if self.top_up and not self.stuck and left > 0 and self.room() >= self.small:
                self.take(left)                             # refused: nothing to do, the next tick looks again
            return
        goal, size, rate = (self.fill_to, self.block, self.fill_rate) if self.phase == "fill" else (self.then_to, self.small, self.rate)
        self.credit += rate * self.tick                     # by ticks and not by the clock: after a delay it does not catch up with a burst
        while (left := min(size, goal - self.asked)) > 0 and self.credit >= left and not (Asked.hold or Asked.end):
            self.credit -= left
            if why := self.take(left):
                self.to("hold")
                self.event(f"saturated at {self.asked} MiB asked: {why}")
                return

    @staticmethod
    def ended(end: float, parent: int) -> str:
        """What ends the balloon now, or nothing."""
        if Asked.end:
            return Asked.end
        if time.monotonic() >= end:
            return "the time is over"
        return "the program that started the balloon is gone" if os.getppid() != parent else ""

    def wait_for_charge(self, seconds: float, end: float, parent: int) -> str:
        """Until this program's own cgroup shows its share of the card. Returns what ended the balloon in the meantime, or nothing. Nothing is allocated here.

        The file has to be there at two looks in a row: the kernel makes it a moment before it moves the programs of the cgroup over to the new accounting
        (cgroup_apply_control: first cgroup_apply_control_enable, then cgroup_update_dfl_csses)."""
        latest, looks, waiting = time.monotonic() + seconds, 0, False
        while True:
            if why := self.ended(end, parent):
                return why
            looks = looks + 1 if self.resident() is not None else 0
            if looks == 2:
                self.write(f"# charge is read from {self.current}")
                return ""
            if not looks:
                if time.monotonic() >= latest:
                    raise Refusal(f"cannot see where my memory is: dmem.current of my own cgroup did not name {self.region} within {seconds:g} s", 4)
                if not waiting:
                    self.write("# waiting for the cgroup's dmem.current")
                    waiting = True
            time.sleep(POLL)

    def run(self, end: float, parent: int) -> str:
        """Tick until something ends it. Returns what did."""
        following = time.monotonic()
        while True:
            if why := self.ended(end, parent):
                return why
            if Asked.hold:
                Asked.hold = False
                if self.phase != "hold":
                    self.to("hold")
                self.event(f"signal SIGUSR1: hold at {self.asked} MiB asked")
            self.step()
            self.write_tick()
            now, following = time.monotonic(), following + self.tick
            if following <= now:                            # the tick took too long: a whole pause, never a loop without one
                following = now + self.tick
            time.sleep(max(0.0, min(following, end) - now))

    def release(self, why: str) -> None:
        """Close everything. Nothing in here may stop it: neither a block that does not close nor a full disk."""
        signal.setitimer(signal.ITIMER_REAL, LATE)
        closed, wrong, count = 0, [], len(self.blocks)
        while self.blocks:
            if problem := self.close(self.blocks.pop()[0]):
                wrong.append(problem)
            else:
                closed += 1
        try:
            if self.fd is not None:
                os.close(self.fd)                           # the kernel frees what is left with the device
        except OSError as e:
            wrong.append(f"the device could not be closed: {e.strerror}")
        try:
            for problem in wrong:
                self.write(f"# {problem}")
            self.event(f"released: {closed} of {count} blocks closed, because: {why}")
        except (OSError, ValueError) as e:
            print(f"vramballoon: the log could not be finished: {e}", file=sys.stderr)


# ------------------------------------------------------------------------------------------------ start
class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Refusal(f"wrong arguments: {message}")


def arguments(argv) -> argparse.Namespace:
    ap = Parser(prog="vramballoon", description="Hold the graphics card's memory full without using it, and give it back to whoever needs it.")
    ap.add_argument("--device", type=Path, required=True, help="the card's render node, /dev/dri/renderD...")
    ap.add_argument("--region", required=True, help="the card's name in the dmem files, drm/<PCI address>/vram")
    ap.add_argument("--fill-to", type=int, required=True, metavar="MIB")
    ap.add_argument("--then-to", type=int, required=True, metavar="MIB", help="never ask for more than this")
    ap.add_argument("--log", type=Path, required=True)
    ap.add_argument("--fill-mib-per-s", type=float, default=4096, help="how fast it grows up to --fill-to")
    ap.add_argument("--step-mib-per-s", type=float, default=128, help="how fast it grows from --fill-to to --then-to")
    ap.add_argument("--block-mib", type=int, default=64)
    ap.add_argument("--small-mib", type=int, default=16)
    ap.add_argument("--tick", type=float, default=0.125, help="seconds")
    ap.add_argument("--seconds", type=float, default=60, help="it ends by itself after this time")
    ap.add_argument("--wait-charge", type=float, default=10, metavar="SECONDS", help="how long it waits, before it takes anything, for dmem.current of its own cgroup")
    ap.add_argument("--no-top-up", action="store_true", help="take nothing more in the phase hold")
    ap.add_argument("--cgroup-root", type=Path, default=Path("/sys/fs/cgroup"))
    ap.add_argument("--card-sysfs", type=Path, help="the card's folder in /sys (for the tests)")
    a = ap.parse_args(argv)
    # Written so that "nan" fails too.
    for good, sentence in ((a.then_to >= a.fill_to >= 0, "--then-to must be at least --fill-to, and --fill-to at least 0"),
                           (a.block_mib >= a.small_mib >= 1, "--small-mib must be at least 1 and at most --block-mib"),
                           (0 < a.fill_mib_per_s <= FILL_MOST, f"--fill-mib-per-s must be more than 0 and at most {FILL_MOST}"),
                           (0 < a.step_mib_per_s <= STEP_MOST, f"--step-mib-per-s must be more than 0 and at most {STEP_MOST}"),
                           (0 <= a.wait_charge <= 60, "--wait-charge must be between 0 and 60 seconds"),
                           (0.01 <= a.tick <= 1, "--tick must be between 0.01 and 1 second"),
                           (0 < a.seconds <= 3600, "--seconds must be more than 0 and at most 3600")):
        if not good:
            raise Refusal(sentence)
    return a


def check_card(a: argparse.Namespace) -> Path:
    """The card's folder in /sys, or a refusal."""
    card = a.card_sysfs or Path("/sys/class/drm") / a.device.name / "device"
    try:
        driver = Path(os.readlink(card / "driver")).name
    except OSError:
        raise Refusal(f"{a.device} is not a graphics card's render node, or its driver cannot be read") from None
    if driver != "amdgpu":
        raise Refusal(f"the driver of {a.device} is {driver}; only amdgpu is supported")
    if a.region != f"drm/{card.resolve().name}/vram":       # on a PC with two cards: it would fill one and look at the other
        raise Refusal(f"--region {a.region} does not belong to {a.device}, which is {card.resolve().name}")
    if number(card / "mem_info_vram_total") is None or number(card / "mem_info_vram_used") is None:
        raise Refusal(f"cannot read how much memory {a.device} has and uses (mem_info_vram_total, mem_info_vram_used)")
    return card


def main(argv=None) -> int:
    start, parent = time.monotonic(), os.getppid()
    Asked.hold, Asked.end = False, ""
    for s in (signal.SIGUSR1, signal.SIGTERM, signal.SIGINT):
        signal.signal(s, on_signal)
    signal.signal(signal.SIGALRM, signal.SIG_DFL)
    signal.signal(signal.SIGTSTP, signal.SIG_IGN)           # Ctrl+Z stops every program of the terminal: a stopped balloon would keep the card full, and not even SIGALRM ends it
    try:
        a = arguments(argv)
        signal.setitimer(signal.ITIMER_REAL, a.seconds + LATE)          # the end of this program, whatever hangs
        card = check_card(a)
        current = own_cgroup(a.cgroup_root) / "dmem.current"
        try:
            log = open(a.log, "w")
        except OSError as e:
            raise Refusal(f"cannot write the log {a.log}: {e.strerror}") from None
    except Refusal as e:
        signal.setitimer(signal.ITIMER_REAL, 0)
        print(f"vramballoon: {e}", file=sys.stderr)
        return e.code
    balloon, why, code = Balloon(None, log, current, a.region, card, a), "an error", 1
    try:
        balloon.write(f"# {COLUMNS}")
        why = balloon.wait_for_charge(a.wait_charge, start + a.seconds, parent)
        if not why:
            try:                                            # not earlier: the kernel makes the program's first page table on the card at once (amdgpu_driver_open_kms)
                balloon.fd = os.open(a.device, os.O_RDWR | os.O_CLOEXEC)
            except OSError as e:
                raise Refusal(f"cannot open {a.device}: {e.strerror}") from None
            why = balloon.run(start + a.seconds, parent)
        code = 0
    except Refusal as e:                                    # nothing was allocated
        why, code = str(e), e.code
        print(f"vramballoon: {e}", file=sys.stderr)
    except Exception as e:                                  # whatever it is, the memory goes back first
        why = f"an error: {type(e).__name__}: {e}"
        print(f"vramballoon: {why}", file=sys.stderr)
    finally:
        balloon.release(why)
        signal.setitimer(signal.ITIMER_REAL, 0)
    try:
        log.close()
    except OSError:
        pass                                                # release() has said it already
    return code


if __name__ == "__main__":
    sys.exit(main())
