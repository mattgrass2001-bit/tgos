#!/usr/bin/env python3
"""Where the buffers of one program lie, read from the kernel's own list several times a second (KI-82). Run as root. It only reads.

    python3 -I gemwatch.py --pid PID --out FILE --stop-file PATH [--interval 0.25] [--seconds 300] [--min-bytes 1048576] [--debugfs /sys/kernel/debug]
    python3 -I gemwatch.py dump [--debugfs /sys/kernel/debug]                       the whole list of every card, once, on standard output
    python3 -I gemwatch.py programs LIST NAMES [--compare NAMES_BEFORE] [--proc /proc]      no root: which programs a saved list names, without their names

The list is <debugfs>/dri/<card>/amdgpu_gem_info. The kernel prints it in amdgpu_debugfs_gem_info_show() (drivers/gpu/drm/amd/amdgpu/amdgpu_gem.c) and
amdgpu_bo_print_info() (amdgpu_object.c), Linux 7.3.6:

    pid     1200 command kwin_wayland:
    \t\t0x00000001:     33423360 byte VRAM VISIBLE pin count 1 exported as ino:1234 CPU_ACCESS_REQUIRED VRAM_CLEARED\twrite fence:...
    \tread fence:...

One section for each open file of the graphics device, so a process can have several. The placement is VRAM, "VRAM VISIBLE" (two words), GTT (the PC's memory), CPU,
NONE (the buffer has no memory now), UNKNOWN (the kernel could not look, because the buffer was in use at that moment) or one of some rarer ones. "pin count" is there
only when the buffer is pinned: a picture that is on the screen is. The fences follow a tab, the first one on the buffer's own line; they are left out here.

THIS PROGRAM OPENS NO OTHER FILE OF debugfs THAN amdgpu_gem_info, and that one for reading only. The folder beside it holds files that act when they are read
(amdgpu_gpu_recover, amdgpu_evict_vram, amdgpu_evict_gtt, amdgpu_test_ib, amdgpu_benchmark, ttm/tt_shrink, ttm/page_pool_shrink): `read_list` refuses every other
name, and it is the only place where a file of debugfs is opened. The folder dri/ has the card's folder and links to it under the numbers of its device files, so
each list is taken once, by its real path. While the kernel prints the list it holds the device's list of open files and, for each file, the lock of its table of
buffers; it only tries the buffers' own locks. That is why the interval has a lower limit.

The watch writes one line for each buffer of PID of at least --min-bytes at every sample:

    t_monotonic,handle,bytes,placement,pin_count,flags

t_monotonic is CLOCK_MONOTONIC in seconds, taken just before the list is read: the clock "mono" of trace.sh's kernel trace. handle is SECTION:0xHANDLE, with the
PID's sections counted from 0 in the order of the list, because every open file numbers its buffers from 1. flags are the kernel's words joined by "+", after
"exported" or "imported" if the buffer is shared with another program. Two more kinds of line:

    t,smaller,BYTES,PLACEMENT,PINNED,count=N         the buffers below --min-bytes in one placement together: their bytes, how many of them are pinned, how many they are
    t,sample,BYTES,all,PINNED,count=N+sections=S+read_ms=M      every sample has one: all buffers of PID, and how long the reading took

Lines that begin with "#" are remarks; the last one is "# end: ...". It ends when the stop file exists (not before its first sample), after --seconds, or at SIGTERM, SIGINT or SIGHUP. The output
holds sizes and places of one program's buffers and no name of any program.

Exit codes: 0 ended as asked. 2 wrong call. 3 no list has a section for PID (nothing was sampled).
"""
from __future__ import annotations

import argparse
import os
import re
import signal
import sys
import time

LIST = "amdgpu_gem_info"                # the one file of debugfs that this program opens
SECTION = re.compile(r"^pid\s+(\d+) command (.*):$")
BUFFER = re.compile(r"^\t\t0x([0-9a-fA-F]{8}):\s*(\d+) byte (.*)$")
TWO_WORDS = ("VRAM VISIBLE", "MMIO REMAP")
PIN = re.compile(r" pin count (\d+)")
SHARED = re.compile(r" (imported) from ino:\d+| (exported) as ino:\d+")
SHORTEST, LONGEST = 0.05, 3600.0        # the interval's lower limit and the time's upper limit, in seconds


def parse(text: str) -> list[dict]:
    """The sections of a list, in its order: {"pid", "command", "buffers": [{"handle", "bytes", "placement", "pin_count", "flags"}]}."""
    sections: list[dict] = []
    for line in text.split("\n"):
        if m := SECTION.match(line):
            sections.append({"pid": int(m[1]), "command": m[2], "buffers": []})
        elif sections and (m := BUFFER.match(line)):
            rest = m[3].split("\t", 1)[0]                                     # a fence follows a tab
            placement = next((p for p in TWO_WORDS if rest == p or rest.startswith(p + " ")), rest.split(" ", 1)[0])
            rest = rest[len(placement):]
            pin, flags = 0, []
            if p := PIN.match(rest):
                pin, rest = int(p[1]), rest[p.end():]
            if p := SHARED.match(rest):
                flags, rest = [p[1] or p[2]], rest[p.end():]
            sections[-1]["buffers"].append({"handle": int(m[1], 16), "bytes": int(m[2]), "placement": placement, "pin_count": pin, "flags": flags + rest.split()})
    return sections


def lists(debugfs: str) -> list[str]:
    """The amdgpu_gem_info files below <debugfs>/dri, each once by its real path. Nothing is opened here."""
    dri = os.path.join(debugfs, "dri")
    found: dict[str, str] = {}
    try:
        names = sorted(os.listdir(dri))
    except OSError:
        return []
    for name in names:
        if name.startswith("client-"):                                       # a folder for each open file of a device; the list is not there
            continue
        path = os.path.join(dri, name, LIST)
        real = os.path.realpath(path)
        if os.path.basename(real) == LIST and os.path.isfile(real):
            found.setdefault(real, path)
    return sorted(found)


def read_list(path: str) -> str:
    """The only place where a file of debugfs is opened: amdgpu_gem_info, for reading."""
    if os.path.basename(path) != LIST:
        raise ValueError(f"{path} is not {LIST}; this program opens nothing else")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        parts = []
        while chunk := os.read(fd, 1 << 20):
            parts.append(chunk)
    finally:
        os.close(fd)
    return b"".join(parts).decode("utf-8", "replace")


def give(path: str) -> None:
    """Called through sudo: the file this program made goes to the one who called it."""
    if os.environ.get("SUDO_UID", "").isdigit():
        try:
            os.chown(path, int(os.environ["SUDO_UID"]), int(os.environ.get("SUDO_GID", "") or os.environ["SUDO_UID"]))
        except (OSError, ValueError):
            pass


def sample_lines(t: float, sections: list[dict], min_bytes: int, took: float) -> list[str]:
    """The lines of one sample; `sections` are those of the watched process only."""
    out, small = [], {}
    total = pinned = count = 0
    for n, s in enumerate(sections):
        for b in s["buffers"]:
            total, pinned, count = total + b["bytes"], pinned + (b["pin_count"] > 0), count + 1
            if b["bytes"] >= min_bytes:
                out.append(f"{t:.6f},{n}:0x{b['handle']:08x},{b['bytes']},{b['placement']},{b['pin_count']},{'+'.join(b['flags'])}")
            else:
                agg = small.setdefault(b["placement"], [0, 0, 0])
                agg[0], agg[1], agg[2] = agg[0] + b["bytes"], agg[1] + (b["pin_count"] > 0), agg[2] + 1
    out += [f"{t:.6f},smaller,{v[0]},{place},{v[1]},count={v[2]}" for place, v in sorted(small.items())]
    out.append(f"{t:.6f},sample,{total},all,{pinned},count={count}+sections={len(sections)}+read_ms={took * 1000:.3f}")
    return out


def watch(a: argparse.Namespace) -> int:
    if not SHORTEST <= a.interval <= 60 or not 0 < a.seconds <= LONGEST or a.min_bytes < 0 or a.pid < 1:
        print(f"gemwatch: give --interval {SHORTEST:g} to 60, --seconds above 0 and at most {LONGEST:g}, --min-bytes 0 or more and a --pid above 0", file=sys.stderr)
        return 2
    asked: list[str] = []
    for s in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(s, lambda n, _frame: asked.append(signal.Signals(n).name))
    with open(a.out, "w", buffering=1) as out:
        give(a.out)
        out.write(f"# gemwatch.py, process {os.getpid()}: the buffers of pid {a.pid} in {LIST}, every {a.interval:g} s, for {a.seconds:g} s at most; clock: CLOCK_MONOTONIC\n"
                  f"# t_monotonic,handle,bytes,placement,pin_count,flags   (handle: SECTION:0xHANDLE; 'smaller': the buffers below {a.min_bytes} bytes of one placement together, "
                  "pin_count: how many of them are pinned; 'sample': all buffers)\n")
        mine = lambda text: [s for s in parse(text) if s["pid"] == a.pid]          # noqa: E731
        chosen, errors = [], 0
        for path in lists(a.debugfs):
            try:
                if mine(read_list(path)):
                    chosen.append(path)
            except OSError as e:
                out.write(f"# a list could not be read: {e.strerror}\n")
        if not chosen:
            out.write(f"# end: no {LIST} below {a.debugfs}/dri has a section for pid {a.pid}; 0 samples\n")
            print(f"gemwatch: no {LIST} below {a.debugfs}/dri can be read that has a section for pid {a.pid}", file=sys.stderr)
            return 3
        out.write(f"# lists with a section for the pid: {len(chosen)}\n")
        began = due = time.monotonic()
        samples = 0
        while True:
            now = time.monotonic()
            if asked:
                reason = f"signal {asked[0]}"
                break
            if samples and os.path.exists(a.stop_file):                       # not before the first sample: on a busy PC the stop file can be there before this program has started
                reason = "the stop file is there"
                break
            if now - began >= a.seconds:
                reason = f"{a.seconds:g} s are over"
                break
            if now >= due:
                sections = []
                for path in chosen:
                    try:
                        sections += mine(read_list(path))
                    except OSError as e:
                        errors += 1
                        out.write(f"# {now:.6f}: a list could not be read: {e.strerror}\n")
                out.write("\n".join(sample_lines(now, sections, a.min_bytes, time.monotonic() - now)) + "\n")
                samples += 1
                due = max(due + a.interval, time.monotonic())                 # a late sample is not made up for by two quick ones
            time.sleep(max(0.0, min(0.02, due - time.monotonic())))
        out.write(f"# end: {reason}; {samples} samples in {time.monotonic() - began:.3f} s; {errors} readings failed\n")
    return 0


def dump(a: argparse.Namespace) -> int:
    paths = lists(a.debugfs)
    for n, path in enumerate(paths):
        print(f"== list {n}")
        sys.stdout.write(read_list(path))
    if not paths:
        print(f"gemwatch: no {LIST} below {a.debugfs}/dri", file=sys.stderr)
        return 3
    return 0


# ------------------------------------------------------------------------------------------------ which programs a saved list names
def process(proc: str, pid: int) -> tuple[str, str] | None:
    """(name, start time in clock ticks since the boot) of a process that runs now; None: there is none with this id. A reused id has another start time."""
    try:
        with open(os.path.join(proc, str(pid), "stat")) as f:
            stat = f.read()
    except OSError:
        return None
    name, _, rest = stat.partition("(")[2].rpartition(")")                    # the name may hold spaces and brackets
    fields = rest.split()
    return (name, fields[19]) if len(fields) > 19 and fields[0] != "Z" else None          # field 22 of proc(5); a zombie does not run any more


def programs(a: argparse.Namespace) -> int:
    """Number the processes that a saved list names. NAMES gets a line for each with its id, start time and name; that file is not for publication. Standard output
    gets the same without ids and names."""
    try:
        with open(a.list, errors="replace") as f:
            sections = parse(f.read())
    except OSError as e:
        print(f"gemwatch: {a.list}: {e.strerror}", file=sys.stderr)
        return 2
    held: dict[int, list[int]] = {}                                           # pid -> buffers, bytes on the card, bytes elsewhere
    listed: dict[int, str] = {}                                               # pid -> the name in the list
    for s in sections:
        h = held.setdefault(s["pid"], [0, 0, 0])
        listed.setdefault(s["pid"], s["command"])
        for b in s["buffers"]:
            h[0] += 1
            h[1 if b["placement"].startswith("VRAM") else 2] += b["bytes"]
    now = {pid: process(a.proc, pid) for pid in held}
    rows = [(pid, *(now[pid] or (listed[pid], "-")), *held[pid]) for pid in sorted(held) if held[pid][0]]          # an open file without a buffer holds nothing
    with open(a.names, "w") as f:
        f.write("# number\tpid\tstart\tname\tbuffers\tbytes_on_the_card\tbytes_elsewhere       NOT FOR PUBLICATION: the names of the programs that ran\n")
        for n, (pid, name, start, count, card, other) in enumerate(rows, 1):
            f.write(f"{n}\t{pid}\t{start}\t{name}\t{count}\t{card}\t{other}\n")
    if not a.compare:
        for n, (pid, name, start, count, card, other) in enumerate(rows, 1):
            print(f"program {n}: {count} buffer{'s' if count != 1 else ''}, {card >> 20} MiB on the card, {other >> 20} MiB elsewhere" + ("" if now[pid] else "; no process with its id runs"))
        print(f"{len(rows)} programs hold buffers of the card's driver; {sum(r[4] > 0 for r in rows)} of them hold memory on the card.")
        return 0
    try:
        with open(a.compare) as f:
            before = [line.rstrip("\n").split("\t") for line in f if line.strip() and not line.startswith("#")]
    except OSError as e:
        print(f"gemwatch: {a.compare}: {e.strerror}", file=sys.stderr)
        return 2
    changed, ran = [], 0
    for number, pid, start, name, *_ in before:
        if start == "-":
            print(f"program {number}: pid-unchanged not known (no process with its id ran before either)")
            continue
        ran += 1
        same = (process(a.proc, int(pid)) or ("", ""))[1] == start             # the same id and the same start: the same process, whatever it calls itself now
        print(f"program {number}: pid-unchanged {'yes' if same else 'no'}" + ("" if int(pid) in held and held[int(pid)][0] or not same else "; it holds no buffer any more"))
        if not same:
            changed.append(number)
    new = len({r[0] for r in rows} - {int(b[1]) for b in before})
    if changed:
        print(f"{len(changed)} OF THE {ran} PROGRAMS THAT HELD BUFFERS BEFORE THE TEST DO NOT RUN ANY MORE WITH THE SAME PROCESS ID: program {', program '.join(changed)}.")
    else:
        print(f"All {ran} programs that held buffers before the test still ran afterwards with the same process id.")
    print(f"{new} programs hold buffers now that held none before.")
    return 0


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["dump"]:
        ap = argparse.ArgumentParser(prog="gemwatch.py dump", description=f"Print every {LIST} once.")
        ap.add_argument("--debugfs", default="/sys/kernel/debug")
        return dump(ap.parse_args(argv[1:]))
    if argv[:1] == ["programs"]:
        ap = argparse.ArgumentParser(prog="gemwatch.py programs", description="Number the programs that a saved list names; the names go into NAMES only.")
        ap.add_argument("list")
        ap.add_argument("names")
        ap.add_argument("--compare", help="the NAMES file of an earlier call: say for each of its programs whether it still runs with the same process id")
        ap.add_argument("--proc", default="/proc")
        return programs(ap.parse_args(argv[1:]))
    ap = argparse.ArgumentParser(description=f"Write where the buffers of one process lie, from {LIST}, several times a second. It only reads.")
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--stop-file", required=True, help="the watch ends when this file exists")
    ap.add_argument("--interval", type=float, default=0.25)
    ap.add_argument("--seconds", type=float, default=300, help="the watch ends after this time at the latest")
    ap.add_argument("--min-bytes", type=int, default=1 << 20, help="smaller buffers are summed per placement")
    ap.add_argument("--debugfs", default="/sys/kernel/debug")
    return watch(ap.parse_args(argv))


if __name__ == "__main__":
    sys.exit(main())
