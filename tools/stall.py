#!/usr/bin/env python3
"""Stall the processes of a test run at random, as a busy machine does, to find tests that depend on timing.

  python3 tools/stall.py [--stall 0.05,0.3] [--every 0.1] [--rest 1.0] [--seed 1] [--not-self] -- COMMAND...

  PYTHONPATH=src python3 tools/stall.py --seed 3 -- python3 -m pytest -q -p no:cacheprovider bench/tests/test_vramgentle.py

COMMAND is started as a child. Every --every seconds one process is drawn from COMMAND's own process and all its descendants, stopped with SIGSTOP for a time drawn
evenly from --stall, and continued with SIGCONT. It is continued at the tool's first round after that time, so a stall can last longer than drawn by up to --every
and the time the tool needs to read /proc (measured: 3 ms for 144 processes). A process that was continued is left alone for --rest seconds, so no process
stands still longer than that in one piece. Zombies and processes that are stopped already are left out. --not-self leaves COMMAND's own process alone and
stalls only its descendants. The same --seed draws the same numbers; which process they hit still differs from run to run, because the processes come and go.

What it shows and what not: a test that fails under it failed because one of its processes stood still for at most the larger number of --stall (and one round
more, as said above), once or several times. That happens on a busy machine too, and a 4-core GitHub runner with 4 test workers was seen to stall single processes
for 0.13 s. A test that passes N runs under it can still fail in a schedule that these N runs did not draw: it is a search, not a proof. A test that cannot
survive ANY stall at some place (it measures real time on purpose) has to say so and be made as short and as tolerant as its purpose allows.

A program that is stopped by this tool cannot handle any signal until it is continued. Do not use it on a program that holds something that others wait for.
At the end, and when this tool is ended with Ctrl+C or SIGTERM or fails by a fault of its own, every process it stopped is continued, and in the last three cases
COMMAND is ended too (SIGTERM, after 30 s SIGKILL), so that it does not run on unwatched. Only a SIGKILL of this tool leaves what it had stopped standing still:
continue those processes by hand with `kill -CONT`. Exit code: COMMAND's own. One line with the number of stalls goes to stderr. Linux only (it reads /proc).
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
    """The process ids of all descendants of `root` that are neither zombies nor stopped, read from /proc."""
    children: dict[int, list[int]] = {}
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        fields = stat_fields(entry.name)
        if fields is None:
            continue
        if fields[0] not in ("Z", "T", "t", "X"):
            children.setdefault(int(fields[1]), []).append(int(entry.name))
        else:
            children.setdefault(int(fields[1]), [])
    found, todo = [], [root]
    while todo:
        for child in children.get(todo.pop(), []):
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


def main(argv: list[str] | None = None) -> int:
    a = arguments(argv)
    draw = random.Random(a.seed)
    stopped: dict[int, float] = {}                          # process id: when it is continued
    rests: dict[int, float] = {}                            # process id: until when it is left alone
    stalls = 0

    def carry_on(pid: int) -> None:
        try:
            os.kill(pid, signal.SIGCONT)
        except (ProcessLookupError, PermissionError):
            pass                                            # it is gone

    def give_up(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM, give_up)
    child = subprocess.Popen(a.command)
    try:
        while child.poll() is None:
            now = time.monotonic()
            for pid, until in list(stopped.items()):
                if now >= until:
                    carry_on(pid)
                    del stopped[pid]
                    rests[pid] = now + a.rest
            rests = {pid: until for pid, until in rests.items() if until > now}
            pool = [pid for pid in family(child.pid) + ([] if a.not_self else [child.pid]) if pid not in stopped and pid not in rests]
            if pool:
                pid = draw.choice(sorted(pool))
                if state(pid) not in (None, "Z", "T", "t", "X"):          # not one that somebody else stopped: this tool would continue it
                    try:
                        os.kill(pid, signal.SIGSTOP)
                        stopped[pid] = now + draw.uniform(a.shortest, a.longest)
                        stalls += 1
                    except (ProcessLookupError, PermissionError):
                        pass
            time.sleep(a.every)
    except BaseException as error:                          # Ctrl+C, SIGTERM, or a fault of this tool: COMMAND must not run on without it
        for pid in stopped:                                 # first, so that COMMAND can handle its own end
            carry_on(pid)
        stopped.clear()
        child.terminate()
        try:
            child.wait(30)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
        if not isinstance(error, KeyboardInterrupt):
            raise
    finally:
        for pid in stopped:
            carry_on(pid)
    print(f"stall.py: {stalls} stalls of {a.shortest:g} to {a.longest:g} s, exit code {child.returncode}", file=sys.stderr)
    return child.returncode if child.returncode is not None and child.returncode >= 0 else 1


if __name__ == "__main__":
    sys.exit(main())
