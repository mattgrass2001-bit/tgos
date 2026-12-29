#!/usr/bin/python3
"""How often tgos-controller-activity wakes, and what it costs, with 1000 made-up reports a second (E-966, KI-579). UNIT: no controller, no kernel's part.

Run from the repository's root, with a Python that has pytest: PYTHONPATH=src python3 evidence/fixes/controller-activity/how-often-it-wakes.py PROGRAM...
For the version before: git show 847dacbe:image/files/usr/libexec/tgos/tgos-controller-activity > FILE
For each program: (1) a minute with a made-up clock and the stand-in for evdev.c from tests/test_controller_activity.py; (2) ten minutes with one flick of a stick every 1.37 s; (3) 200 evenings of
random play; (4) 30 seconds of real time with a pipe that leaves out what the program has refused, and a real child process for each call: `true` in place of busctl.
"""
import ctypes
import mmap
import os
import resource
import struct
import sys
import tempfile
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path.cwd() / "tests"))
import test_controller_activity as t  # noqa: E402

SECONDS = 30


def simulated(m, plays, seconds):
    with tempfile.TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as patch:
        pad = t.Kernel(m, Path(folder), patch, plays)
        pad.runs(seconds)
        return f"{len(pad.looks)} waits, {pad.reads} reads, {len(pad.pokes)} calls"


def flick(last):
    """`last` milliseconds in all: a third out, a third there, a third back; 250 reports a second, and none while the stick lies still."""
    place = lambda ms: round(32767 * max(0.0, min(3 * ms / last, 1.0, 3 * (last - ms) / last)))      # noqa: E731

    def plays(now):
        ms = round(now * 1000) % 1370
        return [(t.EV_ABS, t.ABS_X, place(ms))] if ms and not ms % 4 and place(ms) != place(ms - 4) else []
    return plays


def evenings(m):
    bad = 0
    for seed in range(6, 206):
        with tempfile.TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as patch:
            try:
                t.test_evenings_of_random_play_are_told_in_time_and_nothing_else_is(m, Path(folder), patch, seed, True)
            except AssertionError:
                bad += 1
    return bad


def used(who):
    r = resource.getrusage(who)
    return r.ru_utime + r.ru_stime


def real(m, plays):
    sent = mmap.mmap(-1, 8 + 4 * 64)                               # what the program still wants to have, and where each axis is
    sent[:8] = b"\xff" * 8
    with tempfile.TemporaryDirectory() as folder:
        rig, calls = t.Rig(m, Path(folder), {"event1": t.CONTROLLER}), []

        def ioctl(fd, request, buffer):
            if request == getattr(m, "EVIOCSMASK", None) and struct.unpack("@IIQ", buffer)[0] == t.EV_ABS:
                sent[:8] = ctypes.string_at(struct.unpack("@IIQ", buffer)[2], 8)
                return buffer
            code = request - m.EVIOCGABS_BASE
            if code in rig.abs:
                rig.at["event1", code] = struct.unpack("i", sent[8 + 4 * code:12 + 4 * code])[0]
            return rig.ioctl(fd, request, buffer)
        w = rig.watcher()
        w.ioctl, w.clock, w.poke = ioctl, time.monotonic, lambda: calls.append(1) or m.run_poke(command=["/usr/bin/env", "true"])
        w.scan()
        pipe, child = rig.pipes["event1"], os.fork()
        if not child:
            os.set_blocking(pipe, False)
            begun, n = time.monotonic(), 0
            while time.monotonic() < begun + SECONDS + 1:
                n += 1
                events = plays(n / 1000)
                for _type, code, value in events:
                    sent[8 + 4 * code:12 + 4 * code] = struct.pack("i", value)
                left = b"".join(t.ev(*e) for e in events if sent[e[1] // 8] >> (e[1] % 8) & 1)
                try:
                    left and os.write(pipe, left + t.ev(0, 0, 0))
                except BlockingIOError:
                    pass
                time.sleep(max(0.0, begun + n / 1000 - time.monotonic()))
            os._exit(0)
        own, children, woke, begun = used(resource.RUSAGE_SELF), used(resource.RUSAGE_CHILDREN), resource.getrusage(resource.RUSAGE_SELF).ru_nvcsw, time.monotonic()
        while time.monotonic() < begun + SECONDS:
            w.run(steps=1)
        took = time.monotonic() - begun
        cost, woke = used(resource.RUSAGE_SELF) - own + used(resource.RUSAGE_CHILDREN) - children, resource.getrusage(resource.RUSAGE_SELF).ru_nvcsw - woke
        os.kill(child, 9)
        os.waitpid(child, 0)
        return f"{100 * cost / took:.2f} % of a processor core, {woke / took:.1f} wakes a second, {len(calls)} calls"


for program in sys.argv[1:]:
    m = t.load(Path(program))
    print(f"== {program}")
    for what, plays in (("a stick goes in circles", t.circles), ("the sticks tremble", t.trembles), ("the controller says nothing", lambda now: [])):
        print(f"a minute, {what}: {simulated(m, plays, 60)}")
    for last in (120, 150, 200, 240, 300):
        print(f"ten minutes with a flick of {last} ms every 1.37 s: {simulated(m, flick(last), 600)}")
    print(f"200 evenings of random play: {evenings(m)} with a press that was told too late, or a call without a reason")
    for what, plays in (("a stick goes in circles", t.circles), ("the sticks tremble", t.trembles)):
        print(f"{SECONDS} s of real time, {what}: {real(m, plays)}")
