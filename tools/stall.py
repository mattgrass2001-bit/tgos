#!/usr/bin/env python3
"""Stall the processes of a test run at random, as a busy machine does, to find tests that depend on timing.

  python3 tools/stall.py [--stall 0.05,0.3] [--every 0.1] [--rest 1.0] [--seed 1] [--not-self] -- COMMAND...

  PYTHONPATH=src python3 tools/stall.py --seed 3 -- python3 -m pytest -q -p no:cacheprovider bench/tests/test_vramgentle.py

COMMAND is started as a child. Every --every seconds one process is drawn from COMMAND's own process and all its descendants, stopped with SIGSTOP for a time drawn
evenly from --stall, and continued with SIGCONT when that time is over (the tool wakes for it; a few milliseconds late at most, the time of one look at /proc).
A process that was continued is left alone for --rest seconds, so no process stands still longer than the larger number of --stall in one piece. Zombies and
processes that somebody else stopped are left out; what runs below a stopped process is still drawn. --not-self leaves COMMAND's own process alone and stalls
only its descendants. The same --seed draws the same lengths in the same order. Which process each one hits, and when, still differs from run to run, because
the processes come and go: a seed does not repeat a run.

What it shows and what not: a test that fails under it failed because one of its processes stood still for at most the larger number of --stall, once or several
times. That happens on a busy machine too: two tests failed on a 4-core GitHub runner with 4 test workers, and the numbers of one fit a process that got no time
for 0.13 s (nobody watched the runner). A test that passes N runs under it can still fail in a schedule that these N runs did not draw: it is a search, not a
proof. A test that cannot survive ANY stall at some place (it measures real time on purpose) has to say so and be made as short and as tolerant as its purpose allows.

A program that is stopped by this tool cannot handle any signal until it is continued. Do not use it on a program that holds something that others wait for.
And one thing happens to a stopped program that does not happen to one that only gets no time: when the leader of its process group is killed and the group has
no other tie to its session, the kernel hangs up on the group (SIGHUP, then SIGCONT). A program that does not handle SIGHUP ends there, and a test that kills
such a leader can fail under this tool for that reason alone.

How it ends. When COMMAND ends, every process that is still stopped is continued. When this tool gets Ctrl+C, SIGTERM or SIGHUP (a closed terminal), or fails by a
fault of its own, it continues them too and then ends COMMAND, so that no test run goes on unwatched: after Ctrl+C it first gives COMMAND 10 s to end in its own
way (Ctrl+C in a terminal goes to COMMAND as well, and a test runner then still cleans up), then SIGTERM, and SIGKILL 30 s later. Only a SIGKILL of this tool
leaves what it had stopped standing still: look for state T in `ps -eo pid,stat,cmd` and continue such a process with `kill -CONT PID`.

Exit code: COMMAND's own; 128 + N if COMMAND died of signal N (137 for SIGKILL); and 128 + N if this tool itself was told to end by signal N (130 after Ctrl+C,
143 after SIGTERM), whatever COMMAND answered, so that a run that was broken off never reads as passed. One line with the number of stalls goes to stderr.
Linux only (it reads /proc).
"""
from __future__ import annotations

import argparse
import os
import random
import signal
import subprocess
import sys
import time
from pathlib import Path


def stat_fields(pid: int | str) -> list[str] | None:
    """The fields of /proc/PID/stat after the program's name: the state, the parent, ... None: the process is gone. Read as bytes: a name is cut to 15 bytes,
    also in the middle of a letter, and any process of the machine may have a name that is no text at all."""
    try:
        fields = (Path("/proc") / str(pid) / "stat").read_bytes().rpartition(b")")[2].split()
    except OSError:
        return None                                         # it ended in this moment
    return [x.decode("ascii", "replace") for x in fields] if len(fields) > 1 else None


def family(root: int) -> list[int]:
    """The process ids of all descendants of `root` that are neither zombies nor stopped, read from /proc. What is below a stopped process is found too."""
    children: dict[int, list[int]] = {}
    left_out = set()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        fields = stat_fields(entry.name)
        if fields is None or not fields[1].isdigit():
            continue
        children.setdefault(int(fields[1]), []).append(int(entry.name))
        if fields[0] in ("Z", "T", "t", "X"):
            left_out.add(int(entry.name))
    found, todo = [], [root]
    while todo:
        for child in children.get(todo.pop(), []):
            if child not in left_out:
                found.append(child)
            todo.append(child)
    return found


def state(pid: int) -> str | None:
    fields = stat_fields(pid)
    return fields[0] if fields else None


def arguments(argv: list[str] | None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(prog="stall.py", description="Stall the processes of a test run at random, as a busy machine does.")
    ap.add_argument("--stall", default="0.05,0.3", metavar="MIN,MAX", help="how long one stall lasts, in seconds, drawn evenly between the two")
    ap.add_argument("--every", type=float, default=0.1, metavar="SECONDS", help="how often one process is drawn")
    ap.add_argument("--rest", type=float, default=1.0, metavar="SECONDS", help="how long a process is left alone after it was continued")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--not-self", action="store_true", help="never stall COMMAND's own process, only its descendants")
    ap.add_argument("command", nargs=argparse.REMAINDER, metavar="-- COMMAND...")
    a = ap.parse_args(argv)
    try:
        a.shortest, a.longest = (float(x) for x in a.stall.split(","))
    except ValueError:
        ap.error("--stall takes two numbers with a comma between them, for example 0.05,0.3")
    if a.command[:1] == ["--"]:
        a.command = a.command[1:]
    if not a.command:
        ap.error("no COMMAND was given after --")
    if not (0 < a.shortest <= a.longest <= 10 and 0.005 <= a.every <= 60 and 0 <= a.rest <= 600):
        ap.error("give --stall MIN,MAX with 0 < MIN <= MAX <= 10, --every 0.005 to 60 and --rest 0 to 600")
    return a


GRACE = 10.0                                               # seconds that COMMAND gets to end in its own way after Ctrl+C, before this tool ends it


def main(argv: list[str] | None = None) -> int:
    a = arguments(argv)
    lengths, who = random.Random(a.seed), random.Random(f"{a.seed} who")          # two, so that the lengths do not depend on how many processes there were to draw from
    stopped: dict[int, float] = {}                          # process id: when it is continued
    rests: dict[int, float] = {}                            # process id: until when it is left alone
    asked: list[int] = []                                   # the signals that told this tool to end
    stalls = 0

    def carry_on(pid: int) -> None:
        try:
            os.kill(pid, signal.SIGCONT)
        except (ProcessLookupError, PermissionError):
            pass                                            # it is gone

    def ended_within(seconds: float, impatient: bool = False) -> bool:
        """Has COMMAND ended by then? With `impatient` a second signal to this tool ends the wait."""
        end = time.monotonic() + seconds
        while child.poll() is None and time.monotonic() < end and not (impatient and len(asked) > 1):
            time.sleep(0.02)
        return child.poll() is not None

    for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):          # only noted, and the loop ends in its own time: a signal never finds a stop half written down
        signal.signal(number, lambda n, frame: asked.append(n))
    child = subprocess.Popen(a.command)
    next_draw = time.monotonic()
    try:
        while child.poll() is None and not asked:
            now = time.monotonic()
            for pid, until in list(stopped.items()):
                if now >= until:
                    carry_on(pid)
                    del stopped[pid]
                    rests[pid] = now + a.rest
            if now >= next_draw:
                next_draw = now + a.every
                rests = {pid: until for pid, until in rests.items() if until > now}
                pool = [pid for pid in family(child.pid) + ([] if a.not_self else [child.pid]) if pid not in stopped and pid not in rests]
                if pool:
                    pid = who.choice(sorted(pool))
                    if state(pid) not in (None, "Z", "T", "t", "X"):          # not one that somebody else stopped: this tool would continue it
                        length = lengths.uniform(a.shortest, a.longest)
                        stopped[pid] = now + length                           # written down before the stop, so that it is continued whatever comes next
                        try:
                            os.kill(pid, signal.SIGSTOP)
                            stopped[pid] = time.monotonic() + length          # and counted from the stop itself, not from the round's begin
                            stalls += 1
                        except (ProcessLookupError, PermissionError):
                            del stopped[pid]
            wake = min([next_draw, *stopped.values()])                        # the next draw, or the first process that is due
            time.sleep(max(0.0, min(wake - time.monotonic(), 0.05)))          # never long, so that a signal to this tool is answered soon
    finally:
        for pid in stopped:                                 # first, so that COMMAND can handle its own end
            carry_on(pid)
        stopped.clear()
        if child.poll() is None:                            # told to end, or a fault of this tool: COMMAND must not run on without it
            if asked[:1] != [signal.SIGINT] or not ended_within(GRACE, impatient=True):          # Ctrl+C in a terminal went to COMMAND too
                child.terminate()
                if not ended_within(30):
                    child.kill()
                    child.wait()
    print(f"stall.py: {stalls} stalls of {a.shortest:g} to {a.longest:g} s, exit code {child.returncode}", file=sys.stderr)
    if asked:
        return 128 + asked[0]                               # a run that was broken off never reads as passed
    return child.returncode if child.returncode >= 0 else 128 - child.returncode


if __name__ == "__main__":
    sys.exit(main())
