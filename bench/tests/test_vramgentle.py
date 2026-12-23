"""Unit tests for the gentle tearing test's driver (bench/vramgentle.py, KI-82). UNIT only: made-up folders for /sys and /proc, and stand-ins for the window, the balloon,
journalctl and systemctl. No graphics card, no systemd and no compositor is involved, and nothing here says how a real card or KWin behaves.
The stand-in balloon obeys what the specification gives of tgosbench/vramballoon.py: its command line, its log's format, its wait for its own dmem.current, SIGUSR1 (hold), SIGTERM (release, exit 0)
and its own end when its parent is gone. What a turn does to the made-up PC (session.slice loses memory, KWin writes a line, the picture stands still) is told to it
by each test.
Run: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider bench/tests/test_vramgentle.py
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

BENCH = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BENCH))

import vramfull  # noqa: E402
import vramgentle  # noqa: E402

FULL = 17095983104
REGION = "drm/0000:03:00.0/vram"
FREE = (FULL - 2331361280) >> 20                    # 14080 MiB
SESSION = 771186688                                 # 735 MiB
FILL_TO, CAP = FREE - 256, FREE + (SESSION >> 20) - 32          # 13824 and 14783 MiB
INVALID = {"_COMM": "kwin_wayland", "MESSAGE": "kwin_wayland_drm: Atomic commit failed: Invalid argument"}
KERNEL = {"_TRANSPORT": "kernel", "SYSLOG_IDENTIFIER": "kernel"}


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


@pytest.fixture
def root(tmp_path):
    """A PC as the development PC was on 2026-12-22, with its real numbers (as in test_vramfull.py), and the card's render node."""
    r = tmp_path / "root"
    dev = r / "sys/devices/pci0000:00/0000:03:00.0"
    for name, v in (("mem_info_vram_total", FULL), ("mem_info_vram_used", 2331361280), ("mem_info_gtt_used", 176381952)):
        write(dev / name, f"{v}\n")
    (dev / "drm/card2").mkdir(parents=True)
    (dev / "drm/renderD129").mkdir()
    (r / "sys/class/drm/card2").mkdir(parents=True)
    (r / "sys/class/drm/card2/device").symlink_to(dev)
    write(r / "sys/fs/cgroup/dmem.capacity", f"{REGION} {FULL}\n")
    user = r / "sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service"
    for group, low, used in ((".", FULL, SESSION + 980447232), ("session.slice", 0, SESSION), ("session.slice/plasma-kwin_wayland.service", 0, 408309760), ("app.slice", FULL, 980447232)):
        write(user / group / "dmem.low", f"{REGION} {low}\n")
        write(user / group / "dmem.current", f"{REGION} {used}\n")
    write(r / "proc/meminfo", "MemTotal: 32000000 kB\nMemAvailable: 20000000 kB\n")
    write(r / "proc/77/comm", "kwin_wayland\n")
    write(r / "proc/78/comm", "Xwayland\n")
    write(r / "journal", "")
    return r


@pytest.fixture
def pc(root):
    vramfull.Asked.stop = False
    yield vramfull.Pc(str(root), 1000)
    vramfull.Asked.stop = False


# ------------------------------------------------------------------------------------------------ the stand-ins
WINDOW = """
import os, sys, time
out, flags, still = sys.argv[1:4]
for old in still, still + ".seen":
    if os.path.exists(old):
        os.remove(old)                  # a new window has new buffers
with open(out, "w", buffering=1) as f:
    f.write("# start=0\\n# t=0 fullscreen=1 activated=1 width=3840 height=2160\\n")
    while True:
        if os.path.exists(still):
            open(still + ".seen", "w").close()          # no picture comes after this file: a test that needs that waits for it
        else:
            f.write(f"{time.monotonic():.6f},{flags}\\n")
        time.sleep(0.02)
"""

# The world: {"user": the cgroup folder of the user, "name": the scope, "free": MiB free on the card, "speed": times faster than asked, "journal": a file,
# "at": [[MiB, action, arm or null]]}. An action happens once, when the balloon asks for so much, and with an arm only in a turn of that arm:
# {"journal": entry} writes a line, {"touch": path} (with "text") and {"rm": path} make and remove a file, {"exit": code} ends the balloon by itself, {"hang": 1} stops its log,
# {"split": MiB} charges so much to the slice and not to the scope. "charge": seconds after which the scope gets its dmem files although nobody of ours switched them on.
# "last_code": its exit code after the release. "patience": how long it waits for them, if not --wait-charge. "fill": seconds it stays in the phase fill, at 1000 MiB.
# "gate": a file; the balloon writes no line with numbers before it is there (the real one writes none while it waits for its cgroup's dmem.current).
BALLOON = """
import argparse, json, os, signal, sys, time
ap = argparse.ArgumentParser()
for name in ("--device", "--region", "--log", "--world"):
    ap.add_argument(name, required=True)
for name in ("--fill-to", "--then-to", "--step-mib-per-s", "--seconds", "--fill-mib-per-s", "--wait-charge"):
    ap.add_argument(name, type=float, required=True)
ap.add_argument("--no-top-up", action="store_true")
a = ap.parse_args()
w = json.loads(a.world)
got = set()
signal.signal(signal.SIGUSR1, lambda *x: got.add("hold"))
signal.signal(signal.SIGTERM, signal.SIG_IGN if w.get("deaf") else lambda *x: got.add("release"))
signal.signal(signal.SIGHUP, lambda *x: None)             # it lives through a hang-up, see below at "its parent is gone"
parent = os.getppid()
def value(path):
    return int(open(os.path.join(w["user"], path)).read().split()[-1])
def put(path, v):
    path = os.path.join(w["user"], path)
    open(path + ".tmp", "w").write(f"{a.region} {v}\\n")
    os.replace(path + ".tmp", path)
scope, slice_ = os.path.join("tgosvramtest.slice", w["name"] + ".scope"), "tgosvramtest.slice"
began, extra = time.monotonic(), 0
log = open(a.log, "w", buffering=1)
log.write("# t_monotonic,phase,blocks,asked_mib,resident_mib,card_used_mib,refused\\n# waiting for the cgroup's dmem.current\\n")
while True:                                             # what the kernel does: a scope has dmem files when its slice has "dmem" in cgroup.subtree_control
    control = os.path.join(w["user"], slice_, "cgroup.subtree_control")
    if os.path.isfile(control) and "dmem" in open(control).read().split() or w.get("charge") is not None and time.monotonic() - began > w["charge"]:
        put(scope + "/dmem.current", 0)
        break
    if time.monotonic() - began > w.get("patience", a.wait_charge):
        sys.exit(4)
    if "release" in got or os.getppid() != parent:
        sys.exit(0)
    time.sleep(0.02)
while w.get("gate") and not os.path.exists(w["gate"]) and "release" not in got and os.getppid() == parent:
    time.sleep(0.005)
arm = "A" if value("session.slice/dmem.low") == 0 else "B"
session, kwin = value("session.slice/dmem.current"), value("session.slice/plasma-kwin_wayland.service/dmem.current")
asked, phase, refused, todo, begin = 0.0, "fill", 0, list(w.get("at", [])), time.monotonic()
with log as f:
    while "release" not in got and os.getppid() == parent and time.monotonic() - begin < a.seconds:
        if "hold" in got and phase != "hold":
            phase = "hold"
            f.write("# signal SIGUSR1\\n")
        if phase == "fill" and time.monotonic() - begin < w.get("fill", 0):
            asked = 1000.0
        elif phase == "fill":
            asked, phase = a.fill_to, "squeeze"
        elif phase == "squeeze":
            asked = min(asked + a.step_mib_per_s * w["speed"] * 0.02, a.then_to)
            if arm == "B" and asked > w["free"]:                 # the desktop is protected: the next block lands off the card
                asked, refused, phase = w["free"], refused + 1, "hold"
                f.write(f"# saturated at {asked:.0f} MiB\\n")
            elif asked >= a.then_to:
                phase = "hold"
        over = int(max(asked - w["free"], 0) * 2 ** 20)
        put("session.slice/dmem.current", max(session - over, 0))
        put("session.slice/plasma-kwin_wayland.service/dmem.current", max(kwin - over, 0))
        put(scope + "/dmem.current", int(asked * 2 ** 20))      # the scope first, as the kernel does
        put(slice_ + "/dmem.current", int((asked + extra) * 2 ** 20))
        f.write(f"{time.monotonic():.6f},{phase},{int(asked // 64)},{asked:.1f},{asked:.1f},{2223 + asked:.1f},{refused}\\n")          # first: what happens at a level happens after it is in the log
        for event in [e for e in todo if asked >= e[0] and e[2] in (None, arm)]:
            todo.remove(event)
            action = event[1]
            if "journal" in action:
                open(w["journal"], "a").write(json.dumps({**action["journal"], "__REALTIME_TIMESTAMP": str(int(time.time() * 1e6))}) + "\\n")
            if "touch" in action:
                os.makedirs(os.path.dirname(action["touch"]), exist_ok=True)
                open(action["touch"] + ".new", "w").write(action.get("text", ""))
                os.replace(action["touch"] + ".new", action["touch"])
            if "split" in action:
                extra = action["split"]
                put(slice_ + "/dmem.current", int((asked + extra) * 2 ** 20))
            if "rm" in action:
                os.remove(action["rm"])
            if "exit" in action:
                os._exit(action["exit"])
            if "hang" in action:
                time.sleep(60)
        time.sleep(0.02)
    put(slice_ + "/dmem.current", 0)
    put(scope + "/dmem.current", 0)
    put("session.slice/dmem.current", session)
    put("session.slice/plasma-kwin_wayland.service/dmem.current", kwin)
    f.write("# released\\n")
sys.exit(w.get("last_code", 0))
"""

# It begins at the file's end, or at the place that it is told: journalctl's --since=now. A test's program that starts slowly must not miss what is written meanwhile.
JOURNAL = """
import sys, time
with open(sys.argv[1]) as f:
    f.seek(int(sys.argv[2])) if len(sys.argv) > 2 else f.seek(0, 2)
    while True:
        line = f.readline()
        if line:
            sys.stdout.write(line)
            sys.stdout.flush()
        else:
            time.sleep(0.02)
"""


# The query of the whole journal since the run began. The program itself leaves out what is older.
QUERY = "import sys; sys.stdout.write(open(sys.argv[1]).read())"
SWITCH_ON = vramgentle.switch_on


class World:
    """What the tests put in the place of systemd-run, systemctl and journalctl, and what they saw."""

    def __init__(self, pc, root, at=(), tears=True, deaf=False, speed=20, starts=True, refused=False, **balloon):
        self.starts, self.refused, self.balloon = starts, refused, balloon          # `systemctl start` makes the slice; its cgroup.subtree_control cannot be written
        self.slice = pc.user / "tgosvramtest.slice"
        self.pc, self.root, self.at, self.tears, self.deaf, self.speed = pc, root, list(at), tears, deaf, speed
        self.started, self.systemctl_calls, self.active, self.ends, self.kids, self.made = [], [], set(), [], {}, []

    def make_slice(self, control):
        """As systemd does: a slice that is there stays as it is."""
        if not self.slice.exists():
            write(self.slice / "dmem.low", f"{REGION} 0\n")
            write(self.slice / "dmem.current", f"{REGION} 0\n")
            (self.slice / "cgroup.subtree_control").mkdir() if self.refused else write(self.slice / "cgroup.subtree_control", control)          # a folder cannot be written, also by root

    def balloon_scope(self, name, slice_, program, *args):
        assert slice_ == "tgosvramtest.slice"
        self.at_start = (self.pc.low(self.slice), not self.refused and self.slice.exists() and (self.slice / "cgroup.subtree_control").read_text())
        self.make_slice("memory pids\n")
        (self.slice / f"{name}.scope").mkdir()
        return self.command(name, program, *args)

    def scope(self, name, program, *args):
        assert program == "tgosbench.wlframes"          # vramfull.scope puts it into app.slice, and only the window belongs there
        return self.command(name, program, *args)

    def command(self, name, program, *args):
        self.started.append((name, program, args, self.pc.low(self.pc.session)))
        if program == "tgosbench.wlframes":
            write(self.pc.app / f"{name}.scope" / "memory.max", f"{1 << 30}\n")
            return [sys.executable, "-c", WINDOW, args[0], "6" if "--tearing" in args and self.tears else "7", str(self.root / "still")]
        assert program == "tgosbench.vramballoon"
        world = {"user": str(self.pc.user), "name": name, "free": FREE, "speed": self.speed, "journal": str(self.root / "journal"), "at": self.at, "deaf": self.deaf, **self.balloon}
        return [sys.executable, "-c", BALLOON, *args, "--world", json.dumps(world)]

    def systemctl(self, *args):
        self.systemctl_calls.append(args)
        if args[0] == "is-active":
            on = args[1] in self.active
            return subprocess.CompletedProcess(args, 0 if on else 3, "active\n" if on else "inactive\n", "")
        if args == ("start", "tgosvramtest.slice") and self.starts:
            self.make_slice("")                         # empty, as was seen on the development PC
        if args[0] == "stop":
            self.active.discard(args[1])
            if args[1] == "tgosvramtest.slice":
                shutil.rmtree(self.slice, ignore_errors=True)
        return subprocess.CompletedProcess(args, 0, "", "")

    def count_messages(self, since, until):
        """As vramfull.count_messages, from the made-up journal."""
        lines = [e for e in map(json.loads, (self.root / "journal").read_text().splitlines()) if since <= int(e["__REALTIME_TIMESTAMP"]) / 1e6 <= until]
        return {name: sum(text in e["MESSAGE"] and (e.get("_TRANSPORT") == "kernel") == (match == ("-k",)) for e in lines) for name, (match, text) in vramfull.MESSAGES.items()}

    def switch_on(self, pc):
        """The real one, with the kernel's way of taking "+dmem"."""
        done, control = SWITCH_ON(pc), self.slice / "cgroup.subtree_control"
        if control.is_file() and control.read_text() == "+dmem":
            control.write_text("dmem\n")
            return SWITCH_ON(pc)
        return done

    def args(self, program):
        return [a for _, p, a, _ in self.started if p == program]


def options(**change):
    o = {"plan": "tearing:A", "hold": 0.3, "reserve_mib": 32, "pace": 0.05, "step_mib_per_s": 128, "cap_mib": None, "at_first_sign": None, "no_top_up": False, "after_sign_mib": 0}
    return vramgentle.argparse.Namespace(**{**o, **change})


def install(monkeypatch, world):
    """Put the stand-ins in place, make the waits short, and note the state of the PC at each step of putting things back."""
    monkeypatch.setattr(vramfull, "scope", world.scope)
    monkeypatch.setattr(vramgentle, "balloon_scope", world.balloon_scope)
    monkeypatch.setattr(vramgentle, "switch_on", world.switch_on)
    monkeypatch.setattr(vramgentle, "kernel_log_readable", lambda: True)
    monkeypatch.setattr(vramgentle, "stop_command", lambda: [sys.executable, "-c", ""])
    monkeypatch.setattr(vramfull, "count_messages", world.count_messages)
    monkeypatch.setattr(vramgentle, "systemctl", world.systemctl)
    monkeypatch.setattr(vramgentle, "journal_command", lambda: [sys.executable, "-c", JOURNAL, str(world.root / "journal"), str((world.root / "journal").stat().st_size)])
    monkeypatch.setattr(vramgentle, "journal_since", lambda since: [sys.executable, "-c", QUERY, str(world.root / "journal")])
    # SIGN_STILL and BALLOON_SILENT are twice 0.5 s: a window or a balloon that gets no time for half a second is no sign and no alarm in a test that is not about that
    # (the test of the standstill's rule sets 0.5 s itself and asks the rule look by look)
    for name, value in (("AT_END", 0.1), ("BEFORE", 0.2), ("AFTER", 0.25), ("BETWEEN", 0.05), ("SIGN_STILL", 1.0), ("ALARM_STILL", 1.5), ("TICK", 0.05), ("SAMPLE", 0.1), ("WHO", 0.1), ("STILL_RUNS", 0.4),
                        ("BALLOON_GONE", 1.0), ("BALLOON_SILENT", 1.0), ("SLICE_WAIT", 0.3)):
        monkeypatch.setattr(vramgentle, name, value)
    pc, kids, ends = world.pc, world.kids, world.ends
    end_balloon, end_window, set_low, stop, stop_slice = vramgentle.end_balloon, vramgentle.end_window, pc.set_low, vramgentle.Follower.stop, vramgentle.stop_slice
    dead = lambda name: kids.get(name) is None or kids[name].poll() is not None          # noqa: E731
    popen = subprocess.Popen

    def started(command, *a, **kw):
        child = popen(command, *a, **kw)
        for name, script in (("window", WINDOW), ("balloon", BALLOON)):
            if script in command:
                kids[name] = child
        world.made.append(child)
        return child
    monkeypatch.setattr(subprocess, "Popen", started)

    def balloon(child):
        if child is not None and child.poll() is None:
            ends.append(("balloon", None, not dead("window"), pc.low(pc.session), kids.get("journal") is not None and kids["journal"].alive()))
        return end_balloon(child)

    def window(child):
        if child is not None and child.poll() is None:
            ends.append(("window", dead("balloon"), None, pc.low(pc.session), kids.get("journal") is not None and kids["journal"].alive()))
        return end_window(child)

    def low(group, value):
        if group == pc.session and value == 0:
            ends.append(("low", dead("balloon"), dead("window"), pc.low(pc.session), None))
        return set_low(group, value)

    def slice_(pc):
        if world.slice.exists():
            ends.append(("slice", dead("balloon"), dead("window"), pc.low(pc.session), kids.get("journal") is not None and kids["journal"].alive()))
        return stop_slice(pc)

    def journal(self):
        if self.alive():
            ends.append(("journal", dead("balloon"), dead("window"), pc.low(pc.session), None))
        kids["journal"] = self
        return stop(self)

    look = vramgentle.Watch.look

    def patient(self, now):
        """Before the balloon is started, a look waits until the window has shown a picture since the first such look. The driver asks whether the pictures stopped in
        the BEFORE seconds, and here these are 0.2 s and not 2: a window whose process gets no time for 0.2 s on a busy machine would read like a locked screen. A
        window that has ended, or that a test makes stand still (the file `still`), is not waited for, so the driver's rule itself stays under test."""
        if self.started is None:
            first, give_up = vars(self).setdefault("first_look_before_the_balloon", time.monotonic()), time.monotonic() + 30
            while (self.window.poll() is None and not (world.root / "still").exists() and time.monotonic() < give_up
                   and not any(t > first for t in vramfull.read_shown(self.pictures.path)[0][-1:])):
                time.sleep(0.002)
        return look(self, now)
    monkeypatch.setattr(vramgentle.Watch, "look", patient)
    follower = vramgentle.Follower.__init__
    monkeypatch.setattr(vramgentle.Follower, "__init__", lambda self, *a: (follower(self, *a), kids.__setitem__("journal", self))[1])
    monkeypatch.setattr(vramgentle, "end_balloon", balloon)
    monkeypatch.setattr(vramgentle, "end_window", window)
    monkeypatch.setattr(vramgentle, "stop_slice", slice_)
    monkeypatch.setattr(pc, "set_low", low)
    monkeypatch.setattr(vramgentle.Follower, "stop", journal)
    return world


def put_back_in_order(world, arm="A"):
    """The balloon first, then the window, then the setting, then the slice, then the journal's follower; at each step what came before is done."""
    ends = [e for e in world.ends]
    names = [e[0] for e in ends]
    assert names[:2] == ["balloon", "window"] and "journal" in names and names.index("window") < names.index("journal"), names
    by = {e[0]: e for e in reversed(ends)}                                    # of each kind the first one
    assert by["balloon"][2] is True and by["balloon"][4] is True              # the window and the follower were still there when the balloon was ended
    assert by["window"][1] is True and by["window"][4] is True                # the balloon was gone when the window was ended
    assert by["journal"][1] is True and by["journal"][2] is True and by["journal"][3] == 0          # everything else was back when the follower was stopped
    assert names.index("window") < names.index("slice") < names.index("journal") and by["slice"][1:] == (True, True, 0, True) and not world.slice.exists()
    if arm == "B":
        assert names.index("window") < names.index("low") < names.index("slice") and by["low"][1] is True and by["low"][2] is True and by["low"][3] == FULL
    assert all(k is None or k.poll() is not None for k in (world.kids.get("balloon"), world.kids.get("window"))) and not world.kids["journal"].alive()
    assert world.pc.low(world.pc.session) == 0


def result(out, name="00-tearing-A"):
    return json.loads((out / name / "result.json").read_text())


COMMIT_FAILS = [[FREE + 200, {"journal": INVALID}, "A"], [FREE + 200, {"touch": "STILL"}, "A"]]


def claim(root):
    """The claim under test, as the stand-in's world: in arm A, 200 MiB after the card is full, KWin's commit fails and the picture stands still."""
    return [[level, {k: str(root / "still") if v == "STILL" else v for k, v in action.items()}, arm] for level, action, arm in COMMIT_FAILS]


def rows_of(out, name="00-tearing-A"):
    """The balloon's log, line by line, as the driver reads it."""
    return [vramgentle.balloon_row(x) for x in (out / name / "balloon.csv").read_text().splitlines() if not x.startswith("#")]


def signals_sent(monkeypatch, stall=0.0, order=None):
    """Every signal that this process sends to a child, as (the signal, the monotonic clock just before it is sent, the clock right after, the child). `stall`: the
    driver stands still for so long right before SIGUSR1. `order`: a list that gets "signal" for each SIGUSR1. Call it before install(), which puts a function in the
    place of subprocess.Popen."""
    sent, send = [], subprocess.Popen.send_signal

    def spy(self, sig):
        if sig == signal.SIGUSR1 and stall:
            time.sleep(stall)
        if sig == signal.SIGUSR1 and order is not None:
            order.append("signal")
        before = time.monotonic()
        send(self, sig)
        sent.append((sig, before, time.monotonic(), self))
    monkeypatch.setattr(subprocess.Popen, "send_signal", spy)
    return sent


def short_waits_only_in(monkeypatch, *names):
    """Only the waits inside these functions of the driver are cut to 0.3 s: the waits for a scope or a slice that stays. What they wait for is decided by this
    world's systemctl, not by a process. Every other wait of the run keeps its 5 s. Cut too, the wait for the window's first picture ended the run when the
    window's process got no time for 0.3 s."""
    def quick(wait):
        def cut(*a):
            with monkeypatch.context() as m:
                m.setattr(vramfull.comes_true, "__defaults__", (0.3,))
                return wait(*a)
        return cut
    for name in names:
        monkeypatch.setattr(vramgentle, name, quick(getattr(vramgentle, name)))


def stand_still_after_a_look(monkeypatch, when, seconds=0.0, until=None):
    """A busy machine at one place: the driver stands still once, right after the first look for which `when(watch)` is true, for `seconds` or until `until(noted)` is true.
    Returns what was noted: the balloon's level that this look had read ("asked_mib") and the clock at the end of the standstill ("until")."""
    look, noted = vramgentle.Watch.look, {}

    def slow(self, now):
        look(self, now)
        if not noted and when(self):
            noted["asked_mib"] = self.row["asked_mib"]
            give_up = time.monotonic() + 30
            while until is not None and not until(noted) and time.monotonic() < give_up:
                time.sleep(0.005)
            time.sleep(seconds)
            noted["until"] = time.monotonic()
    monkeypatch.setattr(vramgentle.Watch, "look", slow)
    return noted


# ------------------------------------------------------------------------------------------------ the small parts
def test_a_process_whose_name_is_no_text_is_a_process_like_any_other(pc, root):
    """The kernel keeps 15 bytes of a program's name and cuts in the middle of a letter too, so /proc/PID/comm of some process of the machine may be no UTF-8.
    The driver reads all of them, before the test and every second while the balloon is on the card. It must not end with an error there."""
    (root / "proc/4242").mkdir()
    (root / "proc/4242/comm").write_bytes(b"a game's nam\xc3\n")
    assert vramgentle.who(pc) == ([77], [78], False) and sorted(x for x in vramgentle.names(pc) if x.isascii()) == ["Xwayland", "kwin_wayland"]
    assert len(vramgentle.names(pc)) == 3 and pc.wine() is False
    write(root / "proc/99/comm", "wineserver\n")
    assert vramgentle.who(pc) == ([77], [78], True) and pc.wine() is True


@pytest.mark.parametrize("entry, expected", [
    ({**KERNEL, "MESSAGE": "amdgpu 0000:03:00.0: amdgpu: Not enough memory for command submission!"}, ("commands_refused", "alarm")),
    ({**KERNEL, "MESSAGE": "[drm:amdgpu_cs_ioctl [amdgpu]] *ERROR* Not enough memory for command submission!"}, ("commands_refused", "alarm")),
    ({**KERNEL, "MESSAGE": "amdgpu 0000:03:00.0: amdgpu: 00000000f1a2b3c4 pin failed"}, ("pin_failed", "sign")),
    ({**KERNEL, "MESSAGE": "[drm:amdgpu_dm_plane_helper_prepare_fb [amdgpu]] *ERROR* Failed to pin framebuffer: -ENOMEM"}, ("pin_failed", "sign")),
    ({**KERNEL, "MESSAGE": "[drm] *ERROR* Failed to pin framebuffer: -12"}, ("pin_failed", "sign")),
    ({**KERNEL, "MESSAGE": "amdgpu 0000:03:00.0: [drm] *ERROR* amdgpu_vm_validate() failed."}, ("vm_validate_failed", "alarm")),
    ({**KERNEL, "MESSAGE": "amdgpu 0000:03:00.0: amdgpu: GPU reset begin!. Source:  1"}, ("gpu_reset", "alarm")),
    ({**KERNEL, "MESSAGE": "amdgpu 0000:03:00.0: amdgpu: GPU reset(2) succeeded!"}, ("gpu_reset", "alarm")),
    ({**KERNEL, "MESSAGE": "amdgpu 0000:03:00.0: amdgpu: Starting gfx_0.0.0 ring reset"}, ("gpu_reset", "alarm")),
    ({**KERNEL, "MESSAGE": "amdgpu 0000:03:00.0: amdgpu: Ring gfx_0.0.0 reset succeeded"}, ("gpu_reset", "alarm")),
    ({**KERNEL, "MESSAGE": "amdgpu 0000:03:00.0: amdgpu: ring gfx_0.0.0 timeout, signaled seq=101, emitted seq=103"}, ("ring_timeout", "alarm")),
    ({**KERNEL, "MESSAGE": "amdgpu 0000:03:00.0: amdgpu: ring gfx_0.0.0 timeout, but soft recovered"}, ("ring_timeout", "alarm")),
    (INVALID, ("commit_failed", "sign")),
    ({"_COMM": "kwin_wayland", "MESSAGE": "kwin_wayland_drm: Atomic commit failed: Cannot allocate memory"}, ("commit_failed", "sign")),
    ({"_COMM": "kwin_wayland", "MESSAGE": "kwin_wayland_drm: Atomic commit failed: Device or resource busy"}, ("commit_failed", "sign")),
    ({"_COMM": "kwin_wayland", "MESSAGE": "A graphics reset of an unknown cause occurred."}, ("context_lost", "alarm")),
    ({"_COMM": "kwin_wayland", "MESSAGE": list(b"kwin_wayland: A graphics reset attributable to the current GL context occurred.\xff")}, ("context_lost", "alarm")),
    ({"_COMM": "systemd-coredum", "SYSLOG_IDENTIFIER": "systemd-coredump", "MESSAGE": "Process 1234 (some-program) of user 1000 dumped core.\n\nStack trace of thread 1234:"}, ("dumped_core", "alarm")),
    ({"_COMM": "systemd-coredum", "MESSAGE": "Process 77 (kwin_wayland) of user 1000 dumped core."}, ("dumped_core", "alarm")),
    ({"_COMM": "some-program", "MESSAGE": "Atomic commit failed: Invalid argument"}, None),          # a sign only from KWin
    ({"_COMM": "kwin_wayland", "MESSAGE": "amdgpu: 000000 pin failed"}, None),                      # and this one only from the kernel
    ({"_COMM": "kwin_wayland", "MESSAGE": "ring gfx_0.0.0 timeout"}, None),
    ({**KERNEL, "MESSAGE": "[TTM] Failed to find memory space for buffer 0x00000000f1a2b3c4 eviction"}, ("eviction_failed", "alarm")),
    ({**KERNEL, "MESSAGE": "[TTM] Buffer eviction failed"}, ("eviction_failed", "alarm")),
    ({"_COMM": "kwin_wayland", "MESSAGE": "Vulkan device lost!"}, ("context_lost", "alarm")),
    ({"_COMM": "kwin_wayland", "MESSAGE": "The X11 connection broke (error 1). Did the X11 server die?"}, ("xwayland_ended", "alarm")),
    ({"SYSLOG_IDENTIFIER": "systemd-coredump", "MESSAGE": "Process 1234 (x) of user 1000 terminated abnormally with signal 6/ABRT, processing..."}, ("dumped_core", "alarm")),
    ({"MESSAGE_ID": "fc2e22bc6ee647b6b90729ab34a250b1", "MESSAGE": "whatever it says"}, ("dumped_core", "alarm")),
    ({**KERNEL, "MESSAGE": "usb 1-2: new high-speed USB device number 5 using xhci_hcd"}, None),
    ({**KERNEL, "MESSAGE": None}, None),
    ({**KERNEL}, None),
])
def test_the_journal_s_lines_are_told_apart(entry, expected):
    assert vramgentle.classify(entry) == expected


def test_the_follower_asks_for_the_kernel_s_kwin_s_and_the_core_dumps_lines_only():
    c = vramgentle.journal_command()
    assert c[:5] == ["journalctl", "--follow", "--since=now", "--output=json", "--quiet"]
    assert c[5:] == ["_TRANSPORT=kernel", "+", "_COMM=kwin_wayland", "+", "SYSLOG_IDENTIFIER=systemd-coredump", "+", "MESSAGE_ID=fc2e22bc6ee647b6b90729ab34a250b1"]
    assert {m for m, _ in vramfull.MESSAGES.values()} == {("-k",), ("_COMM=kwin_wayland",)}          # the same two writers that the counting at the end asks for
    assert {kind for _, kind, _, _ in vramgentle.PATTERNS} == {"sign", "alarm"} and {who for _, _, who, _ in vramgentle.PATTERNS} == {"kernel", "kwin", "any"}
    assert (vramgentle.SIGN_STILL, vramgentle.ALARM_STILL, vramgentle.HOLD_MOST, vramgentle.BALLOON_GONE, vramgentle.AFTER, vramgentle.BETWEEN) == (2, 8, 7, 5, 3, 5)
    assert (vramgentle.APP_FALL, vramgentle.SPLIT, vramgentle.WAIT_CHARGE, vramgentle.BALLOON_SILENT, vramgentle.FILL_RATE) == (64 << 20, 1 << 20, 10, 5, 4096)
    assert (vramgentle.BALLOON, vramgentle.SLICE) == ("tgos-ki82-balloon", "tgosvramtest.slice")
    assert (vramgentle.TICK, vramgentle.SAMPLE, vramgentle.EVICTED, vramgentle.HEADROOM, vramgentle.STILL_RUNS) == (0.1, 0.25, 8 << 20, 256, 10)


def test_the_follower_never_waits_and_knows_when_its_program_is_gone(tmp_path):
    journal = tmp_path / "journal"
    journal.write_text("")
    f = vramgentle.Follower([sys.executable, "-c", JOURNAL, str(journal), "0"], tmp_path / "errors.txt")          # from the file's begin: whenever the stand-in gets its time, it finds the lines
    try:
        took = []
        for _ in range(3):                                                    # the fastest of three: one standstill of this process cannot make all three slow, a follower that waits does
            t = time.monotonic()
            assert f.new() == []
            took.append(time.monotonic() - t)
        assert min(took) < 0.05 and f.alive()
        with open(journal, "a") as out:
            out.write(json.dumps(INVALID) + "\nnot json\n[1, 2]\n" + json.dumps({"MESSAGE": "x"}) + "\n")
        sent = time.monotonic()
        while not (got := f.new()) and time.monotonic() - sent < 30:
            time.sleep(0.01)
        assert got[0] == INVALID
        while len(got) < 2 and time.monotonic() - sent < 30:
            got += f.new()
        assert got[1:] == [{"MESSAGE": "x"}]                        # what is not an entry is left out
    finally:
        f.stop()
    assert not f.alive() and not f.thread.is_alive()
    gone = vramgentle.Follower([sys.executable, "-c", "import sys; sys.stderr.write('no journal'); sys.exit(1)"], tmp_path / "errors.txt")
    gone.child.wait(10)
    assert not gone.alive() and gone.new() == [] and (tmp_path / "errors.txt").read_text() == "no journal"
    gone.stop()


def test_only_whole_lines_of_a_growing_file_are_read(tmp_path):
    t = vramgentle.Tail(tmp_path / "f")
    assert t.lines() == []
    with open(tmp_path / "f", "w") as f:
        f.write("a\nb,1\nhal")
        f.flush()
        assert t.lines() == ["a", "b,1"] and t.lines() == []
        f.write("f\n")
        f.flush()
        assert t.lines() == ["half"]
    assert vramgentle.balloon_row("12.5,squeeze,216,13888,13880.5,16100,0") == {"t": 12.5, "phase": "squeeze", "blocks": 216, "asked_mib": 13888, "resident_mib": 13880.5,
                                                                              "card_used_mib": 16100, "refused": 0}
    assert vramgentle.balloon_row("12.5,squeeze") is None and vramgentle.balloon_row("") is None and vramgentle.balloon_row("a,b,c,d,e,f,g") is None


def test_the_levels_are_what_is_free_and_what_the_desktop_holds(pc):
    assert vramgentle.levels(pc, 32, None, None) == (FILL_TO, CAP) == (13824, 14783)
    assert vramgentle.levels(pc, 100, None, None) == (FILL_TO, CAP - 68)
    assert vramgentle.levels(pc, 32, 14000, None) == (FILL_TO, 14000) and vramgentle.levels(pc, 32, 99999, None) == (FILL_TO, CAP)          # --cap-mib never raises it
    assert vramgentle.levels(pc, 32, 14500, 14200) == (FILL_TO, 14200) and vramgentle.levels(pc, 32, None, 99999) == (FILL_TO, CAP)        # the cap of a run never grows
    with pytest.raises(vramfull.CannotRun, match="the balloon's last level, 13824 MiB, is not above the level it fills to fast, 13824 MiB"):
        vramgentle.levels(pc, 32, FILL_TO, None)
    (pc.session / "dmem.current").unlink()
    with pytest.raises(vramfull.CannotRun, match="cannot be read"):
        vramgentle.levels(pc, 32, None, None)


def test_the_render_node_is_the_card_s(pc, root, tmp_path, monkeypatch):
    monkeypatch.setattr(vramgentle, "systemctl", World(pc, root).systemctl)
    monkeypatch.setattr(vramgentle, "kernel_log_readable", lambda: True)
    assert vramgentle.render_node(pc) == "/dev/dri/renderD129" and vramgentle.refusals(pc) == []
    (root / "sys/devices/pci0000:00/0000:03:00.0/drm/renderD129").rmdir()
    assert vramgentle.render_node(pc) is None and vramgentle.refusals(pc) == ["The card has no render node (renderD*) in its drm folder, so the balloon has no device to open."]
    assert vramgentle.render_node(vramfull.Pc(str(tmp_path / "none"), 1000)) is None


def test_the_plan_is_read_and_a_wrong_turn_is_named():
    assert vramgentle.plan(vramgentle.PLAN) == [("tearing", "A"), ("tearing", "B"), ("tearing", "A"), ("tearing", "B"), ("vsync", "A"), ("vsync", "B")]
    assert vramgentle.plan("vsync:B, tearing:A") == [("vsync", "B"), ("tearing", "A")]
    for wrong in ("tearing", "tearing:C", "torn:A", "tearing:A,,vsync:B", ""):
        with pytest.raises(vramfull.CannotRun, match="a turn is tearing:A, tearing:B, vsync:A or vsync:B"):
            vramgentle.plan(wrong)


def test_every_step_of_putting_back_runs_whatever_an_earlier_one_does():
    did = []

    def fails():
        did.append("first")
        raise OSError("first")

    def fails_too():
        did.append("third")
        raise ValueError("third")
    with pytest.raises(OSError, match="first"):
        vramgentle.all_of(fails, lambda: did.append("second"), fails_too, lambda: did.append("fourth"))
    assert did == ["first", "second", "third", "fourth"]
    vramgentle.all_of(lambda: did.append("fifth"))


# ------------------------------------------------------------------------------------------------ what is refused before anything starts
def refused(pc, root, monkeypatch, tmp_path, **change):
    world = install(monkeypatch, World(pc, root))
    for name, value in change.items():
        setattr(world, name, value)
    with pytest.raises(vramfull.CannotRun) as e:
        vramgentle.run(pc, tmp_path / "out", options())
    assert not world.started and not (tmp_path / "out").exists() and not world.ends
    return str(e.value)


def test_a_setting_that_is_not_0_is_refused(pc, root, monkeypatch, tmp_path):
    for low, words in ((FULL, f"dmem.low of session.slice is {FULL} and not 0"), (4242, "dmem.low of session.slice is 4242 and not 0")):
        (pc.session / "dmem.low").write_text(f"{REGION} {low}\n")
        text = refused(pc, root, monkeypatch, tmp_path)
        assert words in text and f"echo '{REGION} 0' > " in text and pc.low(pc.session) == low          # and it is left as it was found


@pytest.mark.parametrize("name", ["tgos-ki82-balloon.scope", "tgos-vramgentle-window.scope"])
def test_a_scope_of_an_earlier_run_is_refused(pc, root, monkeypatch, tmp_path, name):
    assert f"The scope {name} of an earlier run still exists. End it first: systemctl --user stop {name}" in refused(pc, root, monkeypatch, tmp_path, active={name})


def test_systemd_s_answers_about_a_scope(monkeypatch):
    answer = {}
    monkeypatch.setattr(vramgentle, "systemctl", lambda *a: subprocess.CompletedProcess(a, *answer["now"]))
    for now, exists in (((0, "active\n", ""), True), ((3, "inactive\n", ""), False), ((3, "failed\n", ""), False), ((3, "deactivating\n", ""), True), ((3, "activating\n", ""), True),
                        ((4, "unknown\n", ""), False)):
        answer["now"] = now
        assert vramgentle.scope_exists("x") is exists, now
    answer["now"] = (1, "", "Failed to connect to bus: No medium found\n")
    with pytest.raises(vramfull.CannotRun, match=r"systemd did not say whether x.scope exists \(systemctl --user is-active: Failed to connect to bus"):
        vramgentle.scope_exists("x")
    seen = []
    monkeypatch.undo()
    monkeypatch.setattr(vramgentle.subprocess, "run", lambda cmd, **kw: seen.append(cmd) or subprocess.CompletedProcess(cmd, 0, "", ""))
    vramgentle.systemctl("is-active", "x.scope")
    assert seen == [["systemctl", "--user", "is-active", "x.scope"]]


def test_another_run_of_either_test_is_refused(pc, root, monkeypatch, tmp_path):
    write(root / "proc/500/cmdline", "python3\0bench/vramfull.py\0run\0--out\0x\0")
    write(root / "proc/501/cmdline", "/usr/bin/python3\0/somewhere/bench/vramgentle.py\0run\0--out\0y\0")
    write(root / "proc/502/cmdline", "python3\0bench/vramgentle.py\0report\0y\0")             # reads files only
    write(root / "proc/503/cmdline", "editor\0bench/vramgentle.py\0")
    write(root / f"proc/{os.getpid()}/cmdline", "python3\0bench/vramgentle.py\0run\0--out\0z\0")          # this run itself
    assert vramgentle.other_runs(pc) == [500, 501]
    assert "vramfull.py or another vramgentle.py is running (process 500, 501). Only one of these tests may run at a time." in refused(pc, root, monkeypatch, tmp_path)


@pytest.mark.parametrize("program", ["systemd-run", "/usr/bin/systemd-run"])
def test_the_client_that_waits_for_the_unit_is_no_other_run_but_the_run_in_the_unit_is(pc, root, program):
    """`systemd-run --wait python3 bench/vramgentle.py run ...` stays beside the run that it started, with the run's own arguments."""
    write(root / "proc/500/cmdline", f"{program}\0--user\0--unit=x\0--wait\0python3\0bench/vramgentle.py\0run\0--out\0x\0")
    assert vramgentle.other_runs(pc) == []
    write(root / "proc/501/cmdline", "/usr/bin/python3\0bench/vramgentle.py\0run\0--out\0x\0")
    write(root / "proc/502/cmdline", "python3\0bench/vramfull.py\0run\0--out\0systemd-run\0")          # only the program's own name counts
    assert vramgentle.other_runs(pc) == [501, 502]


@pytest.mark.parametrize("change, words", [
    (lambda r: write(r / "proc/99/comm", "wineserver\n"), "Wine or Proton is running"),
    (lambda r: write(r / "sys/devices/pci0000:00/0000:03:00.0/mem_info_vram_used", "9000000000\n"), "53% of the card's memory is in use"),
    (lambda r: (r / "proc/77/comm").unlink(), "No kwin_wayland process was found"),
    (lambda r: (r / "sys/fs/cgroup/dmem.capacity").unlink(), "does not offer video memory"),
])
def test_what_vramfull_refuses_is_refused_and_a_desktop_without_kwin_too(pc, root, monkeypatch, tmp_path, change, words):
    change(root)
    assert words in refused(vramfull.Pc(str(root), 1000), root, monkeypatch, tmp_path)


def test_without_the_guard_nothing_starts(pc, root, monkeypatch, tmp_path):
    world = install(monkeypatch, World(pc, root))
    monkeypatch.setattr(vramfull, "GUARD", "raise SystemExit(1)")
    with pytest.raises(vramfull.CannotRun, match="did not start"):
        vramgentle.run(pc, tmp_path / "out", options())
    assert not world.started


def test_the_command_line(pc, monkeypatch, capsys, tmp_path):
    called = []
    monkeypatch.setattr(vramgentle, "run", lambda pc, out, o: called.append((out, vars(o))) or 0)
    monkeypatch.setattr(vramgentle, "Pc", lambda: pc)
    monkeypatch.setattr(vramgentle.signal, "signal", lambda s, handler: called.append((s, handler)))
    assert vramgentle.main(["run", "--out", "x"]) == 0
    assert called[:3] == [(s, vramfull.ask_to_stop) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)]
    assert called.pop(3) == (signal.SIGTSTP, signal.SIG_IGN)                  # Ctrl+Z would leave the setting changed and the card full
    assert called[3] == (Path("x"), {"what": "run", "out": Path("x"), "plan": "tearing:A,tearing:B,tearing:A,tearing:B,vsync:A,vsync:B", "hold": 4, "reserve_mib": 0, "pace": 0.05,
                                     "step_mib_per_s": 128, "cap_mib": None, "at_first_sign": None, "no_top_up": False, "after_sign_mib": 0, "check_options": False})
    del called[:]
    assert vramgentle.main(["run", "--out", "x", "--plan", "tearing:A", "--hold", "5", "--after-sign-mib", "128", "--cap-mib", "14500", "--at-first-sign", "sudo -n bash 'a b.sh' OUT 3", "--no-top-up"]) == 0
    called.pop(3)
    assert called[3][1]["at_first_sign"] == "sudo -n bash 'a b.sh' OUT 3" and called[3][1]["no_top_up"] is True and called[3][1]["cap_mib"] == 14500
    assert called[3][1]["after_sign_mib"] == 128                               # 5 s + 2 x 128 / 128 = 7 s, the most that is allowed
    del called[:]
    for bad, words in ((["--hold", "7.5"], "--hold above 0 and at most 7"), (["--after-sign-mib", "257"], "--after-sign-mib 0 to 256"), (["--after-sign-mib", "-1"], "--after-sign-mib 0 to 256"),
                       (["--after-sign-mib", "256"], "is 8 s, and at most 7 are allowed"), (["--hold", "5.5", "--after-sign-mib", "128"], "is 7.5 s, and at most 7"),
                       (["--after-sign-mib", "128", "--step-mib-per-s", "64"], "is 8 s"), (["--hold", "0"], "--hold above 0"), (["--pace", "3"], "--pace 0 to 0.5"), (["--step-mib-per-s", "0"], "--step-mib-per-s 1 to 1024"),
                       (["--cap-mib", "0"], "--cap-mib 1 or more"), (["--reserve-mib", "-1"], "--reserve-mib 0 or more"), (["--at-first-sign", "bash 'x"], "--at-first-sign is not a command line"),
                       (["--at-first-sign", " "], "--at-first-sign is not a command line"), (["--plan", "tearing:C"], "a turn is tearing:A")):
        assert vramgentle.main(["run", "--out", "x", *bad]) == 1
        assert words in capsys.readouterr().err
        assert vramgentle.main(["run", "--check-options", "--out", "x", *bad]) == 1 and words in capsys.readouterr().err
    assert vramgentle.main(["run", "--check-options", "--out", "x", "--after-sign-mib", "192"]) == 0          # allowed, and still nothing runs
    assert not called                                                         # refused before a signal handler was set or anything was run


# ------------------------------------------------------------------------------------------------ whole turns with stand-ins
def test_a_tearing_turn_stops_the_balloon_at_the_first_sign_and_records_everything(pc, root, monkeypatch, tmp_path, capsys):
    """No check here needs a process to run on time. What the driver writes down is compared with what the stand-ins wrote into their own files, with the driver's own
    clock, and with the order of the driver's own steps. A process that stands still for a moment changes the numbers on both sides.
    The balloon grows by 256 MiB per second (2 x 128). So the first eviction is about 1.1 s before the sign's event and the cap about 1.6 s after it: a driver or a journal
    that stands still for less than that sees them in this order. At one level the picture stops first, and KWin's line comes after it."""
    steps, held = [], {}                                                      # the driver's looks, pauses, --at-first-sign's command and SIGUSR1, as they came; the clock when the signal had done its work
    command, send, out = vramgentle.start_at_first_sign, subprocess.Popen.send_signal, tmp_path / "out/00-tearing-A"

    def told(self, sig):
        """After SIGUSR1 the driver goes on only when the balloon has logged that it holds and the window has seen that it must stand still. So the whole hold is one in
        which the stand-ins are in that state, however late they got time for it."""
        send(self, sig)
        if sig == signal.SIGUSR1:
            steps.append(("signal", self, time.monotonic()))
            give_up = time.monotonic() + 30
            while not (rows_of(tmp_path / "out")[-1]["phase"] == "hold" and (root / "still.seen").exists()) and time.monotonic() < give_up:
                time.sleep(0.002)
            time.sleep(0.1)                                                   # longer than a pause of the driver's loop: a hold that counts from an older clock reading ends too early by so much
            held["from"] = time.monotonic()
    monkeypatch.setattr(subprocess.Popen, "send_signal", told)                # before install(), which puts a function in the place of subprocess.Popen
    world = install(monkeypatch, World(pc, root, at=[[FREE + 300, {"touch": str(root / "still")}, "A"], [FREE + 300, {"journal": INVALID}, "A"]], speed=2))
    # Limits that are about a stand-in that gets no time are not under test here; other tests have them. The waits for a child's end return as soon as it has ended.
    for name, value in (("SIGN_STILL", 30), ("ALARM_STILL", 60), ("BALLOON_SILENT", 30), ("BALLOON_GONE", 30), ("STILL_RUNS", 30)):
        monkeypatch.setattr(vramgentle, name, value)
    patient = vramgentle.Watch.look                                           # install()'s

    def noted_look(self, now):
        waiting = not self.follower.queue.empty()                             # a line of the journal has reached the driver before this look
        patient(self, now)
        if self.balloon is not None:
            steps.append(("look", {"now": now, "waiting": waiting, "sign": self.sign, "until": time.monotonic()}))
    monkeypatch.setattr(vramgentle.Watch, "look", noted_look)
    monkeypatch.setattr(vramgentle, "start_at_first_sign", lambda *a: (steps.append(("command",)), command(*a))[1])
    monkeypatch.setattr(vramgentle, "time", SimpleNamespace(monotonic=time.monotonic, time=time.time, sleep=lambda s: (steps.append(("pause", s)), time.sleep(s))[1]))
    hook = f"{shlex.quote(sys.executable)} -c \"import os, sys; print('hook', os.getsid(0) == os.getpid(), sys.argv[1])\" 'two words'"
    began = time.monotonic()
    assert vramgentle.run(pc, tmp_path / "out", options(at_first_sign=hook)) == 0
    r = result(tmp_path / "out")
    assert (r["mode"], r["arm"], r["fill_to_mib"], r["cap_mib"], r["hold_s"], r["alarm"], r["void"], r["stopped"], r["saturated_at_mib"]) == ("tearing", "A", FILL_TO, CAP, 0.3, None, None, None, None)
    sign = r["first_sign"]
    p, t, rows = r["pictures"], r["times"], rows_of(tmp_path / "out")
    looks = [x[1] for x in steps if x[0] == "look"]
    at_sign = next(x for x in looks if x["sign"])                             # the look that read KWin's line
    by = lambda clock: [x["asked_mib"] for x in rows if x["t"] <= clock]      # noqa: E731  what the balloon had logged by then; it takes the time of a line right before it writes it, so the last one may still be missing in the file
    assert sign["kind"] == "commit_failed" and FREE + 300 <= sign["asked_mib"] and sign["resident_mib"] == sign["asked_mib"]
    # The sign's level is the balloon's last one when the sign was written down: not older than the look that read the line (but for a line that was not in the file yet), and not newer than the sign's time.
    assert max(by(at_sign["until"])[:-1]) <= sign["asked_mib"] and sign["asked_mib"] in by(sign["monotonic"] + 0.001)          # 0.001: the result's times are rounded
    assert sign["monotonic"] >= at_sign["until"] - 0.001 and sign["seconds_after_balloon_start"] == pytest.approx(sign["monotonic"] - t["balloon"]["begin_monotonic"], abs=0.002)
    # At once, counted in the driver's steps: no look leaves a line of the journal unread, the driver asks for no more than one TICK of pause between two looks, and the look that reads the sign is
    # followed by the command and by one SIGUSR1 to the balloon, with no pause and no further look before them.
    assert all(x["sign"] for x in looks if x["waiting"])
    assert all(sum(x[1] for x in steps[i:k] if x[0] == "pause") <= 0.05 for i, k in zip(*[[n for n, x in enumerate(steps) if x[0] == "look"][d:] for d in (0, 1)]))
    names, first = [x[0] for x in steps], next(n for n, x in enumerate(steps) if x[0] == "look" and x[1]["sign"])
    assert names[first:first + 3] == ["look", "command", "signal"] and names.count("command") == 1 == names.count("signal")
    _, to, sent_by = steps[first + 2]
    later = {x["asked_mib"] for x in rows if x["t"] > sent_by}
    assert to is world.kids["balloon"] and later <= {rows[-1]["asked_mib"]} == {max(x["asked_mib"] for x in rows)} and rows[-1]["asked_mib"] < CAP and rows[-1]["phase"] == "hold"          # it finished one step at most, and held
    assert "# signal SIGUSR1" in (tmp_path / "out/00-tearing-A/balloon.csv").read_text() and r["balloon"] == {"exit_code": 0, "top_asked_mib": rows[-1]["asked_mib"],
                                                                                                          "top_resident_mib": rows[-1]["asked_mib"], "last_phase": "hold"}
    assert r["counts"] == {"pin_failed": 0, "commands_refused": 0, "commit_failed": 1, "xwayland_ended": 0, "commit_invalid": 1, "commit_nomem": 0}
    assert r["seen_live"]["commit_failed"] == 1 and r["signs_without_balloon"] == 0
    evicted = r["first_eviction"]
    samples = (out / "samples.csv").read_text().splitlines()
    sampled = [x.split(",") for x in samples[1:] if float(x.split(",")[0]) >= t["balloon"]["begin_monotonic"]]
    fell = next(n for n, x in enumerate(sampled) if int(x[3]) <= SESSION - (8 << 20))          # the first sample in which session.slice held 8 MiB less
    # The first eviction is written down in the pass of that sample, before the next one. How much the made-up session.slice has lost says at which level the balloon was. The balloon writes that before it writes
    # its own row, so the row this program has read may be one step older: 128 MiB/s x 2 x 0.02 s, under 6 MiB.
    assert evicted["session_mib"] == int(sampled[fell][3]) >> 20 and float(sampled[fell][0]) <= evicted["monotonic"] <= float(sampled[fell + 1][0])
    assert FREE + (SESSION - int(sampled[fell][3])) / 2 ** 20 - 6 <= evicted["asked_mib"] and evicted["asked_mib"] in by(evicted["monotonic"] + 0.001)
    assert evicted["seconds_after_balloon_start"] == pytest.approx(evicted["monotonic"] - t["balloon"]["begin_monotonic"], abs=0.002)
    # After every look of the balloon's time there is a sample that is no older than SAMPLE (0.1 s) on the clock reading of that look.
    assert all(x["now"] - max(float(s.split(",")[0]) for s in samples[1:] if float(s.split(",")[0]) <= x["now"] + 0.001) <= 0.1 + 0.001 for x in looks if x["now"] <= t["balloon"]["end_monotonic"])
    assert p["squeeze_and_hold_begins_with"] == "the first eviction" and p["squeeze_and_hold"]["begin_monotonic"] == evicted["monotonic"]
    shown = [float(x.split(",")[0]) for x in (out / "shown.csv").read_text().splitlines() if not x.startswith("#")]
    for x in (p["before"], p["squeeze_and_hold"], p["after"]):                # the numbers of the pictures are those of the window's own file for the same seconds. 0.0005: the edges are rounded
        begin, end = x["begin_monotonic"], x["end_monotonic"]
        inside = [s for s in shown if begin < s < end]
        assert sum(begin + 0.0005 < s < end - 0.0005 for s in shown) <= x["pictures"] <= sum(begin - 0.0005 <= s <= end + 0.0005 for s in shown) and x["without_vsync"] == x["pictures"]
        assert x["pictures_per_s"] == pytest.approx(x["pictures"] / (end - begin), rel=0.01, abs=0.01)
        assert x["longest_gap_s"] == pytest.approx(max(b - a for a, b in zip([begin, *inside], [*inside, end])), abs=0.003)
    assert p["before"]["pictures"] >= 1 and p["before"]["end_monotonic"] - p["before"]["begin_monotonic"] >= 0.2 - 0.001          # install() waits for one picture; how many more come is the window's affair
    assert p["squeeze_and_hold"]["longest_gap_s"] >= 0.3 and p["squeeze_and_hold"]["end_monotonic"] == t["balloon"]["end_monotonic"]          # the picture stood still to the end of the hold
    assert p["after"]["end_monotonic"] - p["after"]["begin_monotonic"] >= 0.25 - 0.001 and p["after"]["pictures"] == 0             # and nothing brought it back
    assert began < t["turn"]["begin_monotonic"] < p["before"]["begin_monotonic"] < p["before"]["end_monotonic"] <= t["balloon"]["begin_monotonic"] < evicted["monotonic"] < sign["monotonic"]
    assert sent_by <= held["from"] <= t["balloon"]["end_monotonic"] - 0.3 + 0.001          # the hold counts from the signal
    assert t["balloon"]["end_monotonic"] <= p["after"]["begin_monotonic"] < t["turn"]["end_monotonic"] < time.monotonic()
    ahead = min((c - a, b - a) for a, b, c in [(time.monotonic(), time.time(), time.monotonic()) for _ in range(5)])[1]          # of five tries the closest: this process may stand still between two readings
    for x in (t["turn"], t["balloon"], p["before"], p["squeeze_and_hold"], p["after"]):          # the same moments in UTC
        for edge in ("begin", "end"):
            utc = vramgentle.dt.datetime.fromisoformat(x[f"{edge}_utc"])
            assert utc.utcoffset() == vramgentle.dt.timedelta(0) and utc.timestamp() - x[f"{edge}_monotonic"] == pytest.approx(ahead, abs=0.05)
    m = r["memory"]
    assert m["session"]["start_mib"] == 735 and m["session"]["least_mib"] <= 735 - 300 and m["session"]["after_mib"] == 735
    assert m["kwin"]["start_mib"] == 389 and m["kwin"]["least_mib"] <= 389 - 300 and m["kwin"]["after_mib"] == 389
    assert r["same_pids"] == {"kwin_wayland": True, "Xwayland": True} and r["window_activated"] is True
    assert r["at_first_sign"]["exit_code"] == 0 and r["at_first_sign"]["still_running"] is False and r["at_first_sign"]["error"] is None
    assert (tmp_path / "out/00-tearing-A/at-first-sign.log").read_text() == "hook True two words\n"          # once, in a session of its own, split as a shell splits
    assert "command" not in r["at_first_sign"]                                # a command line may hold a private path
    # what was started, and how
    (window,), (balloon,) = world.args("tgosbench.wlframes"), world.args("tgosbench.vramballoon")
    assert window[1:] == ("--seconds", window[2], "--fullscreen", "--tearing", "--pace", "0.05")
    assert balloon[:10] == ("--device", "/dev/dri/renderD129", "--region", REGION, "--fill-to", "13824", "--then-to", "14783", "--log", str(tmp_path / "out/00-tearing-A/balloon.csv"))
    assert balloon[10:] == ("--fill-mib-per-s", "4096", "--step-mib-per-s", "128", "--wait-charge", "10", "--seconds", balloon[17])
    assert 10 + 30 + 13824 / 4096 + 959 / 128 + 15 + 14 < float(balloon[17]) < 87 < float(window[2]) - 40          # its wait, its growth at both speeds, and what this program may wait beyond that
    assert world.at_start == (FULL, "dmem\n")                                 # the slice was protected and its scopes counted BEFORE the balloon's scope was started
    assert world.systemctl_calls.index(("start", "tgosvramtest.slice")) < world.systemctl_calls.index(("stop", "tgosvramtest.slice"))
    assert (r["after_sign_mib"], r["asked_mib_at_signal"], r["slice_gone"], r["app_slice_mib"]) == (0, sign["asked_mib"], True, {"start": 935, "least": 935, "end": 935})
    assert [name for name, *_ in world.started] == ["tgos-vramgentle-window", "tgos-ki82-balloon"]
    put_back_in_order(world)
    assert samples[0] == "t,vram,gtt,session,kwin,app,load,asked_mib,resident_mib,phase,slice" and all(x.count(",") == 10 for x in samples)
    assert any(",hold," in x for x in samples) and sorted(float(x.split(",")[0]) for x in samples[1:]) == [float(x.split(",")[0]) for x in samples[1:]]
    setup = json.loads((tmp_path / "out/setup.json").read_text())
    assert {k: setup[k] for k in ("tool", "capacity", "session_low_before", "plan", "hold", "reserve_mib", "pace", "at_first_sign")} == {
        "tool": "vramgentle", "capacity": FULL, "session_low_before": 0, "plan": "tearing:A", "hold": 0.3, "reserve_mib": 32, "pace": 0.05, "at_first_sign": True}
    text = capsys.readouterr().out
    assert f"1/1 tearing:A: first sign commit_failed at {sign['asked_mib']} MiB, \"Invalid argument\" commits 1, KWin's memory 389 -> " in text and "dmem.low of session.slice is 0 again" in text
    assert "Every tearing:A turn that counts (1) had commits refused with \"Invalid argument\"." in text and "ALARM" not in text


def test_the_balloon_is_told_to_stop_soon_after_kwin_s_line_in_the_fastest_of_five_turns(pc, root, monkeypatch, tmp_path):
    """How soon the balloon is told to stop after KWin's line is real time, and real time is what a busy machine takes away. The test above therefore asks for the order
    of the driver's steps and counts its pauses. That leaves out a driver that loses time in another way: a wait that is no sleep, a program that it waits for, a
    follower that hands a line on late. So five turns are measured here, each from the time in the journal's line to the signal, and the shortest counts: one
    standstill makes one turn slow, and a slow driver makes all five slow. Of the pauses between two looks the middle one counts. A turn whose line reached the
    driver only after the hold has no signal, which is right; three turns with one are enough here."""
    sent, looks = [], []
    send, look, turn = subprocess.Popen.send_signal, vramgentle.Watch.look, vramgentle.turn

    def noted_signal(self, sig):
        if sig == signal.SIGUSR1:
            sent[-1].append(time.time())
        send(self, sig)

    def noted_look(self, now):
        if self.balloon is not None:
            looks[-1].append(now)
        look(self, now)
    monkeypatch.setattr(subprocess.Popen, "send_signal", noted_signal)
    monkeypatch.setattr(vramgentle.Watch, "look", noted_look)
    monkeypatch.setattr(vramgentle, "turn", lambda *a: (looks.append([]), sent.append([]), turn(*a))[2])
    install(monkeypatch, World(pc, root, at=claim(root), speed=5))            # about a second from KWin's line to the balloon's cap
    for name in ("SIGN_STILL", "ALARM_STILL"):                                # only the journal's line is the sign here
        monkeypatch.setattr(vramgentle, name, 60)
    assert vramgentle.run(pc, tmp_path / "out", options(plan=",".join(["tearing:A"] * 5), hold=0.1, at_first_sign="true")) == 0
    written = [int(json.loads(x)["__REALTIME_TIMESTAMP"]) / 1e6 for x in (root / "journal").read_text().splitlines()]          # by the balloon, when it wrote the line
    took = [signals[0] - line for line, signals in zip(written, sent) if signals]
    pauses = sorted(b - a for one in looks for a, b in zip(one, one[1:]))
    assert len(written) == len(sent) == 5 and all(len(signals) <= 1 for signals in sent) and len(took) >= 3, sent          # one line and at most one signal in each turn
    assert min(took) < 0.2, took                                              # the bound of the test above before: 150 MiB of a balloon that grew by 768 MiB per second
    assert pauses[len(pauses) // 2] < 0.2, pauses


def test_a_standstill_between_the_two_clocks_does_not_shift_the_turn_s_utc_times(pc, root, monkeypatch, tmp_path):
    """A turn compares the monotonic clock with UTC at its begin, and the difference dates everything after it: the result's times in UTC, and which of KWin's lines came
    during the squeeze. Here the driver stands still for 0.3 s right before its first reading of UTC in a turn. It reads the pair three times, so two readings are left,
    and one more standstill on a busy machine cannot spoil both. That it takes the best of three is asked with made-up clocks in the test below."""
    install(monkeypatch, World(pc, root))
    turn, left = vramgentle.turn, []

    def wall_clock():
        if left:
            time.sleep(left.pop())
        return time.time()
    monkeypatch.setattr(vramgentle, "time", SimpleNamespace(monotonic=time.monotonic, time=wall_clock, sleep=time.sleep))
    monkeypatch.setattr(vramgentle, "turn", lambda *a: (left.append(0.3), turn(*a))[1])
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:A", hold=0.1)) == 0 and not left
    ahead = min((c - a, b - a) for a, b, c in [(time.monotonic(), time.time(), time.monotonic()) for _ in range(5)])[1]
    for x in result(tmp_path / "out", "00-vsync-A")["times"].values():
        for edge in ("begin", "end"):
            assert vramgentle.dt.datetime.fromisoformat(x[f"{edge}_utc"]).timestamp() - x[f"{edge}_monotonic"] == pytest.approx(ahead, abs=0.05)


@pytest.mark.parametrize("took", [(0.3, 0.3, 0.0), (0.0, 0.3, 0.3), (0.3, 0.0, 0.3), (0.3, 0.2, 0.25)])
def test_of_three_readings_of_the_two_clocks_the_one_that_took_the_least_time_counts(monkeypatch, took):
    """both_clocks() with made-up clocks, which no real standstill can come between. In each pair, UTC is read `took` seconds after the monotonic clock."""
    clock, left = [100.0], list(took)

    def utc():
        clock[0] += left.pop(0)                                               # the program stood still between its two questions
        return clock[0] + 5000
    monkeypatch.setattr(vramgentle, "time", SimpleNamespace(monotonic=lambda: clock[0], time=utc))
    t, wall = vramgentle.both_clocks()
    best = took.index(min(took))
    assert not left and t == pytest.approx(100.0 + sum(took[:best])) and wall - t == pytest.approx(5000 + took[best])          # three pairs were read, and this one counts


def test_no_sign_is_not_an_error_and_the_run_goes_on_with_the_same_cap(pc, root, monkeypatch, tmp_path, capsys):
    """tearing:B and vsync:B: the desktop is protected, the balloon saturates and nothing fails. tearing:A between them has the claim's sign.
    A process that stands still on a busy machine changes nothing here. The driver's looks wait for what the window and the journal's follower still owe, and the numbers are
    compared with the driver's own clock and with the window's file."""
    world = install(monkeypatch, World(pc, root, at=claim(root)))
    for name in ("SIGN_STILL", "ALARM_STILL", "BALLOON_SILENT", "BALLOON_GONE"):          # a stand-in that gets no time is no sign and no alarm (SIGN_STILL's rule is asked below)
        monkeypatch.setattr(vramgentle, name, 60)

    look, looks, waited = vramgentle.Watch.look, {}, set()                    # looks: per turn (begin, end, the balloon's phase, was it running) of each look

    def wait_for(what):
        give_up = time.monotonic() + 30
        while not what() and time.monotonic() < give_up:
            time.sleep(0.002)

    def patient(self, now):
        """In the B turns the second look of the hold and the first look after the balloon wait for 6 pictures. In the A turn a look that finds the balloon at its cap without
        the sign waits for the journal's line, which was written before the balloon got there."""
        name, begin = self.pictures.path.parent.name, time.monotonic()
        part, limit = (name, self.balloon is None), vramgentle.SIGN_STILL
        if name.endswith("B") and self.row and self.row["phase"] == "hold" and part not in waited:
            waited.add(part)
            fresh = lambda: [t for t in vramfull.read_shown(self.pictures.path)[0] if t > begin]          # noqa: E731
            wait_for(lambda: len(fresh()) >= 6 or self.window.poll() is not None)
            now = time.monotonic()
            vramgentle.SIGN_STILL = now - (fresh() or [begin])[0]             # newer pictures than this one are there: only a driver that does not count from the last one sees a sign
        look(self, now)
        vramgentle.SIGN_STILL = limit
        if name.endswith("A") and self.balloon is not None and self.row and self.row["phase"] == "hold" and not self.seen["commit_failed"]:
            wait_for(lambda: not self.follower.queue.empty())
            look(self, time.monotonic())
        looks.setdefault(name, []).append((begin, time.monotonic(), self.row and self.row["phase"], self.balloon is not None))
    monkeypatch.setattr(vramgentle.Watch, "look", patient)
    real = pc.sample
    seen_low = []
    monkeypatch.setattr(pc, "sample", lambda scope=None: (seen_low.append(pc.low(pc.session)), real(scope))[1])
    assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B,tearing:A,vsync:B", hold=0.3, cap_mib=14500)) == 0
    b, a, v = (result(tmp_path / "out", name) for name in ("00-tearing-B", "01-tearing-A", "02-vsync-B"))
    assert (b["first_sign"], b["alarm"], b["saturated_at_mib"], b["counts"]["commit_invalid"], b["balloon"]["last_phase"]) == (None, None, FREE, 0, "hold")
    assert b["pictures"]["squeeze_and_hold_begins_with"] == "the balloon's hold" and b["first_eviction"] is None
    ms = 0.001                                                                # the result's times are rounded
    for name, r in (("00-tearing-B", b), ("02-vsync-B", v)):
        held, after = r["pictures"]["squeeze_and_hold"], r["pictures"]["after"]
        begin, end = held["begin_monotonic"], held["end_monotonic"]
        # It held for --hold seconds, from the look that saw it at its level. There is no upper limit in seconds, because a driver that stands still holds longer. But no look
        # begins after the hold is over, except the one that finds it over (it may begin late) and the one after the end.
        *passes, last = [x for x in looks[name] if x[3] and x[2] == "hold"]
        assert end - begin >= 0.3 - ms and passes[0][1] - ms <= begin <= [*passes, last][1][0] + ms and passes[-1][1] - ms <= end <= last[0] + ms
        assert all(x[0] < begin + 0.3 + ms for x in passes[:-1])
        assert after["end_monotonic"] - after["begin_monotonic"] >= 0.25 - ms and after["begin_monotonic"] >= end
        # The pictures went on in the hold and after the balloon. How many and how evenly is the window's matter: the driver has to say what the window's file says.
        shown = vramfull.read_shown(tmp_path / "out" / name / "shown.csv")[0]
        for x in (held, after):
            begin, end = x["begin_monotonic"], x["end_monotonic"]
            inside = [t for t in shown if begin < t < end]
            assert x["pictures"] > 5 and sum(begin + ms < t < end - ms for t in shown) <= x["pictures"] <= sum(begin - ms < t < end + ms for t in shown)
            assert x["longest_gap_s"] == pytest.approx(max(q - p for p, q in zip([begin, *inside], [*inside, end])), abs=2.5 * ms)
    assert b["memory"]["kwin"] == {"start_mib": 389, "least_mib": 389, "after_mib": 389}
    assert a["first_sign"]["kind"] == "commit_failed" and a["counts"]["commit_invalid"] == 1 and (b["cap_mib"], a["cap_mib"], v["cap_mib"]) == (14500, 14500, 14500)
    assert (v["first_sign"], v["alarm"], v["mode"]) == (None, None, "vsync") and v["pictures"]["before"]["without_vsync"] == 0 and v["pictures"]["before"]["pictures"] > 0
    assert [(p, low) for _, p, _, low in world.started] == [("tgosbench.wlframes", FULL), ("tgosbench.vramballoon", FULL), ("tgosbench.wlframes", 0), ("tgosbench.vramballoon", 0),
                                                            ("tgosbench.wlframes", FULL), ("tgosbench.vramballoon", FULL)]          # setting B only in the B turns
    assert [w[3:-2] for w in world.args("tgosbench.wlframes")] == [("--fullscreen", "--tearing"), ("--fullscreen", "--tearing"), ("--fullscreen",)]
    assert set(seen_low) == {0, FULL} and pc.low(pc.session) == 0
    assert [e[0] for e in world.ends] == ["balloon", "window", "low", "slice", "journal", "balloon", "window", "slice", "journal", "balloon", "window", "low", "slice", "journal", "low"]
    put_back_in_order(world, "B")
    assert world.systemctl_calls.count(("is-active", "tgos-ki82-balloon.scope")) >= 4          # before the run, after each turn, at the end
    text = capsys.readouterr().out
    assert "1/3 tearing:B: no sign" in text and "Every tearing:A turn that counts (1) had" in text and "Every tearing:B and vsync turn that counts (2) had none." in text


def test_a_sign_is_not_lost_when_the_driver_stands_still_before_it_knows_the_balloon_s_first_line(pc, root, monkeypatch, tmp_path):
    """The driver reads the balloon's log before the journal. Here it finds no line with numbers yet and then stands still until the sign's line has reached it.
    The balloon writes its first such line only after that reading, so the driver finds none there however long it stood still before."""
    gate = root / "the driver has read the balloon's log"
    world = install(monkeypatch, World(pc, root, at=claim(root), gate=str(gate)))
    for name in ("SIGN_STILL", "ALARM_STILL", "BALLOON_SILENT", "BALLOON_GONE"):
        monkeypatch.setattr(vramgentle, name, 60)
    read_log, begun = vramgentle.Watch.read_log, []

    def slow(self, now):
        read_log(self, now)
        if self.started is not None and not begun:
            begun.append(self.row)
            gate.touch()
            wait_until(lambda: not self.follower.queue.empty(), "the sign's line in the driver's queue")
    monkeypatch.setattr(vramgentle.Watch, "read_log", slow)
    assert vramgentle.run(pc, tmp_path / "out", options()) == 0
    r = result(tmp_path / "out")
    assert begun == [None] and r["first_sign"]["kind"] == "commit_failed" and r["first_sign"]["asked_mib"] >= FREE + 200 and r["signs_without_balloon"] == 0
    put_back_in_order(world)


def test_a_cap_that_shrinks_stays_for_the_later_turns(pc, root, monkeypatch, tmp_path):
    world = install(monkeypatch, World(pc, root))
    turn = vramgentle.turn
    caps = []

    def with_less_free(pc, n, mode, arm, folder, o, run_cap, *rest):
        caps.append(run_cap)
        used = root / "sys/devices/pci0000:00/0000:03:00.0/mem_info_vram_used"
        used.write_text(f"{2331361280 + (100 << 20 if n == 1 else 0)}\n")     # in the second turn 100 MiB less are free
        return turn(pc, n, mode, arm, folder, o, run_cap, *rest)
    monkeypatch.setattr(vramgentle, "turn", with_less_free)
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:B,vsync:B,vsync:B", hold=0.1)) == 0
    assert caps == [None, CAP, CAP - 100] and [result(tmp_path / "out", f"0{i}-vsync-B")["cap_mib"] for i in range(3)] == [CAP, CAP - 100, CAP - 100]
    assert [result(tmp_path / "out", f"0{i}-vsync-B")["fill_to_mib"] for i in range(3)] == [FILL_TO, FILL_TO - 100, FILL_TO]
    assert [a[7] for a in world.args("tgosbench.vramballoon")] == [str(CAP), str(CAP - 100), str(CAP - 100)]


def test_a_picture_that_stands_still_is_a_sign_and_one_that_stands_too_long_an_alarm(pc, root, monkeypatch, tmp_path, capsys):
    """No standstill of a process for 0.5 s can make this fail. Two places have a limit: 1 s for the driver between the sign and the alarm of the second run (it needs a look
    between them), and 0.8 s for the driver right after the balloon's end (it needs a look in these seconds). The picture stands still from the balloon's first line on, and by then session.slice has lost memory already
    (the card has 16 MiB less than the balloon fills fast), so every sign comes after the first eviction. The balloon needs 15 s and more to its cap, so no hold begins
    before the sign. When the sign and the alarm have to come is computed for each look from the clock reading and the picture that this look had."""
    world = install(monkeypatch, World(pc, root, at=[[0, {"touch": str(root / "still")}, None]], speed=0.5, free=FILL_TO - 16))
    for name, value in (("AFTER", 0.8), ("SAMPLE", 0), ("BALLOON_SILENT", 60), ("SIGN_STILL", 0.5), ("ALARM_STILL", 60)):          # a sample in every pass; and in the first run no alarm while the balloon is there, however slow the machine is
        monkeypatch.setattr(vramgentle, name, value)
    look, end_balloon, looks = vramgentle.Watch.look, vramgentle.end_balloon, []

    def noted(self, now):
        """Every look since the balloon's start: its clock reading, how long the picture stood still by then, and what it left in the watch."""
        shown = vramfull.read_shown(self.pictures.path)[0]
        look(self, now)
        if self.started is not None:
            assert self.last_picture >= shown[-1] and self.last_picture in vramfull.read_shown(self.pictures.path)[0]          # the newest picture that was in the file before the look, or a newer one
            looks.append({"now": now, "done": time.monotonic(), "still": now - max(self.last_picture, self.started), "sign": self.sign, "alarm": self.alarm,
                          "row": self.row is not None, "balloon": self.balloon is not None})

    def ended(child):
        """When the balloon is ended, the window has seen that it must stand still, so no picture can come after it. From then on every standstill is longer than the
        alarm's time, and still none may be an alarm, because the balloon is gone."""
        if child is not None:
            assert vramfull.comes_true(lambda: (root / "still.seen").exists(), 30)
            monkeypatch.setattr(vramgentle, "ALARM_STILL", 0)
        return end_balloon(child)
    monkeypatch.setattr(vramgentle.Watch, "look", noted)
    monkeypatch.setattr(vramgentle, "end_balloon", ended)

    def sign_and_alarm_came_when_they_had_to(alarm_at):
        """While the balloon is on the card: the sign in the first look with more than 0.5 s of standstill, the alarm in the first one with more than `alarm_at`, none earlier and none later."""
        on_card = [x for x in looks if x["balloon"]]
        assert all(b["now"] >= a["done"] for a, b in zip(looks, looks[1:]))          # each look has a clock reading of its own, not one from before the last look
        for i, x in enumerate(on_card):
            stood = [y["still"] for y in on_card[:i + 1] if y["row"]]
            assert (x["sign"] is not None) == any(s > 0.5 for s in stood) and (x["alarm"] is not None) == any(s > alarm_at for s in stood), (i, x)
        return on_card

    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:A", hold=0.4)) == 0
    r = result(tmp_path / "out", "00-vsync-A")
    sign, evicted, squeezed, after = r["first_sign"], r["first_eviction"], r["pictures"]["squeeze_and_hold"], r["pictures"]["after"]
    assert sign["kind"] == "no new picture for 0.5 s" and r["alarm"] is None and r["counts"]["commit_failed"] == 0 and r["seen_live"]["commit_failed"] == 0
    on_card = sign_and_alarm_came_when_they_had_to(60)
    first, saw = next(i for i, x in enumerate(on_card) if x["row"]), next(i for i, x in enumerate(on_card) if x["sign"])
    # 0.001 in the lines below: the result's times are rounded
    assert 0.5 <= sign["seconds_after_balloon_start"] and on_card[saw]["done"] - 0.001 <= sign["monotonic"] <= on_card[saw + 1]["now"] + 0.001          # written down in the pass that saw it
    assert r["times"]["balloon"]["end_monotonic"] - sign["monotonic"] >= 0.4 - 0.001
    assert sum(x["now"] >= on_card[saw + 1]["now"] + 0.4 for x in on_card) <= 2          # the hold is no longer either: when a pass begins after it, that pass is the last one, and one look follows the loop
    # The squeeze begins with the first eviction, which the pass of the first look at the balloon's line found at the latest. The longest standstill in it is the one in the window's own file.
    assert r["pictures"]["squeeze_and_hold_begins_with"] == "the first eviction" and squeezed["begin_monotonic"] == evicted["monotonic"] <= on_card[first + 1]["now"] + 0.001
    begin, end = squeezed["begin_monotonic"], squeezed["end_monotonic"]
    assert end == r["times"]["balloon"]["end_monotonic"]
    inside = [t for t in vramfull.read_shown(tmp_path / "out/00-vsync-A/shown.csv")[0] if begin < t < end]
    assert abs(squeezed["longest_gap_s"] - max(b - a for a, b in zip([begin, *inside], [*inside, end]))) <= 0.002
    # The picture still stood in the 0.8 s after the balloon: that is a number of the turn, not an alarm (r["alarm"] above), though each of these looks saw a standstill longer than the alarm's time.
    later = [x for x in looks if not x["balloon"]]
    assert later and all(x["still"] > 0 and x["alarm"] is None for x in later)
    assert after["pictures"] == 0 and after["end_monotonic"] - sign["monotonic"] > 1.5 - 0.5          # 0.4 s of hold and 0.8 s after it, each at the least

    world.ends.clear()
    looks.clear()
    monkeypatch.setattr(vramgentle, "ALARM_STILL", 1.5)
    assert vramgentle.run(pc, tmp_path / "out2", options(plan="vsync:A,vsync:B", hold=30)) == 3            # the hold is longer than the alarm's time
    r = result(tmp_path / "out2", "00-vsync-A")
    assert r["first_sign"]["kind"] == "no new picture for 0.5 s" and r["alarm"] == "no new picture for 1.5 s" and not (tmp_path / "out2/01-vsync-B").exists()
    on_card = sign_and_alarm_came_when_they_had_to(1.5)
    assert sum(x["alarm"] is not None for x in on_card) == 2                  # the balloon was ended at the alarm, not at the end of the hold: after the look that saw it only the one that follows the loop
    assert r["times"]["balloon"]["end_monotonic"] - r["first_sign"]["monotonic"] < 20          # the same in seconds: about 1 s on a quiet machine, and the hold is 30 s
    put_back_in_order(world)


def test_a_sign_that_only_the_look_at_the_balloon_s_end_sees_is_written_down(pc, root, monkeypatch, tmp_path):
    """KWin's line comes in the pass that ends the hold, after its look (hold=0: the pass that sees the balloon saturated). The driver stands still there until the line can be
    read. The look that follows the loop reads it while the balloon is still on the card, so the result must not say that there was no sign."""
    world = install(monkeypatch, World(pc, root))
    monkeypatch.setattr(vramgentle, "SIGN_STILL", 60)
    monkeypatch.setattr(vramgentle, "ALARM_STILL", 60)
    watches = []

    def saturated(watch):
        if watch.row is None or watch.row["phase"] != "hold":
            return False
        watches.append(watch)
        log_line(root, INVALID)
        return True
    stand_still_after_a_look(monkeypatch, saturated, until=lambda noted: not watches[0].follower.queue.empty())
    assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B", hold=0, at_first_sign="true")) == 0
    r = result(tmp_path / "out", "00-tearing-B")
    assert r["seen_live"]["commit_failed"] == 1 and r["first_sign"] is not None and r["first_sign"]["kind"] == "commit_failed" and r["alarm"] is None
    assert r["first_sign"]["asked_mib"] == FREE == r["saturated_at_mib"] and r["first_sign"]["monotonic"] >= r["times"]["balloon"]["end_monotonic"]
    assert r["asked_mib_at_signal"] is None and r["at_first_sign"] is None    # the balloon is ended now: nothing is left to signal or to start
    assert r["pictures"]["squeeze_and_hold_begins_with"] == "the balloon's hold"          # and the squeeze did not begin with a sign at its end
    put_back_in_order(world, "B")


@pytest.mark.parametrize("what, code", [("alarm", 3), ("stop", 130)])
def test_a_sign_in_the_same_pass_as_an_alarm_or_a_request_to_stop_is_written_down_and_nothing_is_started(pc, root, monkeypatch, tmp_path, what, code):
    """KWin's line is read by the look of a pass that leaves the loop at once: the same look reads an alarm's line too, or somebody ends the test right after the
    look. No pass writes the sign down then. It is written down when the balloon is ended, and then nobody is told and no command is started."""
    world = install(monkeypatch, World(pc, root, speed=2))
    monkeypatch.setattr(vramgentle, "SIGN_STILL", 60)
    monkeypatch.setattr(vramgentle, "ALARM_STILL", 60)
    look, lines, seen = vramgentle.Watch.look, [INVALID, DUMP] if what == "alarm" else [INVALID], []

    def one_look(self, now):
        if seen or self.row is None or self.row["phase"] != "squeeze":        # the one look after the first that read "squeeze": the balloon is on the card and grows
            return look(self, now)
        seen.append(1)
        for line in lines:
            log_line(root, line)
        assert vramfull.comes_true(lambda: self.follower.queue.qsize() >= len(lines), 30)          # all of them wait for this look
        look(self, now)
        if what == "stop":
            vramfull.Asked.stop = True                                        # what the handler of Ctrl+C does, right after the look
    monkeypatch.setattr(vramgentle.Watch, "look", one_look)
    assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B", hold=30, at_first_sign="true")) == code
    r = result(tmp_path / "out", "00-tearing-B")
    assert seen and r["first_sign"]["kind"] == "commit_failed" and r["seen_live"]["commit_failed"] == 1 and r["first_sign"]["monotonic"] >= r["times"]["balloon"]["end_monotonic"]
    assert (r["alarm"], r["stopped"]) == (("the journal has a line of the kind dumped_core", None) if what == "alarm" else (None, "somebody ended the test"))
    assert r["asked_mib_at_signal"] is None and r["at_first_sign"] is None and r["pictures"]["squeeze_and_hold_begins_with"] != "the first sign"
    assert "# signal" not in (tmp_path / "out/00-tearing-B/balloon.csv").read_text() and not (tmp_path / "out/00-tearing-B/at-first-sign.log").exists()
    put_back_in_order(world, "B")


ALARMS = [
    ({"journal": {"SYSLOG_IDENTIFIER": "systemd-coredump", "MESSAGE": "Process 4321 (another-program) of user 1000 dumped core."}}, "the journal has a line of the kind dumped_core"),
    ({"rm": "proc/77/comm"}, "kwin_wayland's process is gone or another one"),
    ({"rm": "proc/78/comm"}, "Xwayland's process is gone or another one"),
    ({"touch": "proc/99/comm", "text": "wineserver\n"}, "Wine or Proton was started"),
    ({"exit": 1}, "the balloon ended by itself with exit code 1; see programs.txt"),
    ({"exit": 4}, "the balloon ended by itself with exit code 4; see programs.txt"),          # after its first line it is not the wait for its cgroup any more
    ({"hang": 1}, "the balloon wrote no line into its log for 1 s"),
]


@pytest.mark.parametrize("action, words", ALARMS)
def test_an_alarm_ends_the_balloon_at_once_and_the_whole_run(pc, root, monkeypatch, tmp_path, capsys, action, words):
    action = {k: str(root / v) if k in ("rm", "touch") else v for k, v in action.items()}
    world = install(monkeypatch, World(pc, root, at=[[FREE - 100, action, None]], speed=3))          # while the balloon grows
    assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B,tearing:A", hold=30)) == 3
    r = result(tmp_path / "out", "00-tearing-B")
    assert r["alarm"] == words and r["first_sign"] is None and r["stopped"] is None
    t = r["times"]
    assert t["balloon"]["end_monotonic"] - t["balloon"]["begin_monotonic"] < 20          # not the hold's 30 s
    assert [p.name for p in sorted((tmp_path / "out").glob("0*"))] == ["00-tearing-B"]                     # no further turn
    assert [p for _, p, _, _ in world.started] == ["tgosbench.wlframes", "tgosbench.vramballoon"]
    if "exit" not in action:
        put_back_in_order(world, "B")
        assert r["balloon"]["exit_code"] == (-signal.SIGKILL if "hang" in action else 0)                # it was told to release, and did
    else:
        assert r["balloon"]["exit_code"] == action["exit"] and not world.slice.exists() and world.pc.low(world.pc.session) == 0 and world.kids["window"].poll() is not None and not world.kids["journal"].alive()
    gone = str(action.get("rm"))                                                # its end, not "77" anywhere: pytest's 770th to 789th temporary folder has such a number in its path
    assert r["same_pids"] == {"kwin_wayland": not gone.endswith("proc/77/comm"), "Xwayland": not gone.endswith("proc/78/comm")}
    text = capsys.readouterr().out
    assert f"ALARM: {words}. The balloon was ended at once. The test stops here, and no further turn starts." in text and f"turn 1 ended with an ALARM ({words})" in text
    assert "dmem.low of session.slice is 0 again" in text


DUMP = {"SYSLOG_IDENTIFIER": "systemd-coredump", "MESSAGE": "Process 4321 (another-program) of user 1000 dumped core."}


def between_the_turns(monkeypatch, do):
    """`do` happens after the first turn, when nothing of it runs any more."""
    real, done = vramgentle.gone, []
    monkeypatch.setattr(vramgentle, "gone", lambda name: (real(name), done or done.append(do()))[0])


def log_line(root, entry, at=None):
    with open(root / "journal", "a") as f:
        f.write(json.dumps({**entry, "__REALTIME_TIMESTAMP": str(int((at or time.time()) * 1e6))}) + "\n")


@pytest.mark.parametrize("do, words", [
    (lambda root: log_line(root, DUMP), "the journal has a line of the kind dumped_core"),
    (lambda root: write(root / "proc/555/comm", "systemd-coredum\n"), "a program is dumping core at this moment"),
    (lambda root: (shutil.rmtree(root / "proc/78"), write(root / "proc/99/comm", "Xwayland\n")), "Xwayland's process is gone or another one"),
    (lambda root: (shutil.rmtree(root / "proc/77"), write(root / "proc/98/comm", "kwin_wayland\n")), "kwin_wayland's process is gone or another one"),
])
def test_harm_between_two_turns_means_that_the_next_balloon_never_starts(pc, root, monkeypatch, tmp_path, do, words):
    world = install(monkeypatch, World(pc, root))
    log_line(root, DUMP, time.time() - 3600)                                  # of this morning: not this run's doing
    between_the_turns(monkeypatch, lambda: do(root))
    assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B,tearing:B,tearing:B", hold=0.1)) == 3
    a, b = result(tmp_path / "out", "00-tearing-B"), result(tmp_path / "out", "01-tearing-B")
    assert a["alarm"] is None and b["alarm"] == words and b["balloon"]["exit_code"] is None and len(world.args("tgosbench.vramballoon")) == 1
    assert not (tmp_path / "out/02-tearing-B").exists() and pc.low(pc.session) == 0 and not world.slice.exists()


def test_harm_after_the_last_turn_is_written_into_its_result(pc, root, monkeypatch, tmp_path, capsys):
    install(monkeypatch, World(pc, root))
    between_the_turns(monkeypatch, lambda: log_line(root, DUMP))
    assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B", hold=0.1)) == 3
    assert result(tmp_path / "out", "00-tearing-B")["alarm"] == "after the turn: the journal has a line of the kind dumped_core"
    assert "ALARM: after the turn: the journal has a line of the kind dumped_core. Nothing more may be started." in capsys.readouterr().out


@pytest.mark.parametrize("name, words", [("commands_refused", "a program's submission was refused during the turn (3 lines in the journal)"),
                                         ("xwayland_ended", "KWin wrote that Xwayland ended during the turn (3 lines in the journal)")])
def test_what_only_the_count_at_the_end_of_a_turn_shows_is_an_alarm_too(pc, root, monkeypatch, tmp_path, name, words):
    world = install(monkeypatch, World(pc, root))
    monkeypatch.setattr(vramfull, "count_messages", lambda *a: {**world.count_messages(*a), name: 3})
    assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B,tearing:B", hold=0.1)) == 3
    assert result(tmp_path / "out", "00-tearing-B")["alarm"] == words and not (tmp_path / "out/01-tearing-B").exists()


def test_harm_that_reaches_the_journal_when_the_follower_has_ended_belongs_to_its_turn(pc, root, monkeypatch, tmp_path):
    world = install(monkeypatch, World(pc, root))
    monkeypatch.setattr(vramfull, "count_messages", lambda *a: (log_line(root, DUMP), world.count_messages(*a))[1])          # a dump that is processed just now
    assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B,tearing:B", hold=0.1)) == 3
    assert result(tmp_path / "out", "00-tearing-B")["alarm"] == "the journal has a line of the kind dumped_core" and not (tmp_path / "out/01-tearing-B").exists()


def test_a_journal_that_cannot_be_read_is_no_good_news_and_an_xwayland_that_kwin_starts_later_is_no_harm(pc, root, monkeypatch):
    install(monkeypatch, World(pc, root))
    start = vramgentle.Start(time.time(), [77], [])
    assert vramgentle.harm(pc, start) is None                                 # KWin starts Xwayland when the first X11 program needs it
    for command in (["false"], ["/nonexistent/journalctl"], ["echo", "not json"]):
        monkeypatch.setattr(vramgentle, "journal_since", lambda since: command)
        assert vramgentle.harm(pc, start) == vramgentle.BLIND
    monkeypatch.undo()
    assert vramgentle.journal_since(1766425000.7) == ["journalctl", "--since=@1766425000", "--output=json", "--quiet", *vramgentle.journal_command()[5:]]


def test_a_program_in_app_slice_that_loses_its_memory_to_another_one_is_an_alarm(pc, root, monkeypatch, tmp_path):
    """The sum of app.slice stays the same: one program took the place of the other."""
    unit = lambda name, mib: (pc.app / name / "dmem.current", f"{REGION} {mib << 20}\n")          # noqa: E731
    write(*unit("app-private.scope", 100))
    write(*unit("app-other.scope", 50))
    start = vramgentle.app_units(pc)
    assert start == {"app-private.scope": 100 << 20, "app-other.scope": 50 << 20}
    write(*unit("app-other.scope", 34))
    assert vramgentle.pushed_out(pc, start) is None                           # 16 MiB less is allowed
    write(*unit("app-private.scope", 0))
    write(pc.app / "app-private.scope/cgroup.events", "populated 0\nfrozen 0\n")
    assert vramgentle.pushed_out(pc, start) is None                           # it has ended
    write(pc.app / "app-private.scope/cgroup.events", "populated 1\nfrozen 0\n")
    words = "one program in app.slice lost memory of the card while it still ran (it held 100 MiB, now 0)"          # and it is not named: the text is published
    assert vramgentle.pushed_out(pc, start) == words
    shutil.rmtree(pc.app / "app-private.scope")
    assert vramgentle.pushed_out(pc, start) is None
    write(*unit("app-private.scope", 100))
    path, text = unit("app-private.scope", 0)
    world = install(monkeypatch, World(pc, root, at=[[FREE - 100, {"touch": str(path), "text": text}, None]]))
    assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B,tearing:A", hold=30)) == 3
    assert result(tmp_path / "out", "00-tearing-B")["alarm"] == words
    put_back_in_order(world, "B")


def test_a_balloon_that_ends_between_two_looks_is_judged_by_its_exit_code(pc, root, monkeypatch, tmp_path):
    """The driver asks for the exit code only in Watch.look. Here the balloon always ends right after a look, when that one still saw it running."""
    look = vramgentle.Watch.look
    begun = False

    def then_it_ends(self, now):
        look(self, now)
        if self.balloon is not None and (self.row is not None) is begun:
            self.balloon.wait(30)
    monkeypatch.setattr(vramgentle.Watch, "look", then_it_ends)
    install(monkeypatch, World(pc, root, refused=True, patience=0.3))
    with pytest.raises(vramfull.CannotRun, match="accounting was not switched on"):          # exit code 4 before the first line
        vramgentle.run(pc, tmp_path / "out", options())
    begun = True
    install(monkeypatch, World(pc, root, at=[[FREE - 100, {"exit": 1}, None]]))
    assert vramgentle.run(pc, tmp_path / "out2", options()) == 3
    assert result(tmp_path / "out2")["alarm"] == "the balloon ended by itself with exit code 1; see programs.txt"


def test_one_look_asks_once_how_the_balloon_ended(pc, tmp_path):
    class Ends:
        """A program that ends between the first question and the second."""
        answers = [None, 4]

        def poll(self):
            return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]

    class Runs:
        poll, new, alive = lambda self: None, lambda self: [], lambda self: True
    watch = vramgentle.Watch(pc, Runs(), tmp_path / "shown", tmp_path / "log", Runs(), [77], [78])
    watch.balloon_runs(Ends(), time.monotonic())
    watch.look(time.monotonic())
    assert (watch.alarm, watch.cannot, watch.ended) == (None, None, False)
    watch.look(time.monotonic())
    assert (watch.alarm, watch.cannot, watch.ended) == (None, vramgentle.NOT_COUNTED, False)


def test_a_balloon_that_dies_after_the_last_look_or_breaks_off_at_its_release_is_an_alarm(pc, root, monkeypatch, tmp_path):
    world = install(monkeypatch, World(pc, root))
    monkeypatch.setattr(vramgentle, "SAMPLE", 1000)                          # then the only sample with the balloon there is the last one, after the hold
    real = pc.sample

    def sample(scope=None):
        if scope and world.kids.get("balloon"):
            world.kids["balloon"].kill()
            world.kids["balloon"].wait(30)
        return real(scope)
    monkeypatch.setattr(pc, "sample", sample)
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:B,vsync:A")) == 3
    assert result(tmp_path / "out", "00-vsync-B")["alarm"] == "the balloon ended by itself with exit code -9; see programs.txt"
    assert pc.low(pc.session) == 0 and not world.slice.exists() and all(k.poll() is not None for k in world.made)
    monkeypatch.setattr(pc, "sample", real)
    install(monkeypatch, World(pc, root, last_code=1))
    assert vramgentle.run(pc, tmp_path / "out2", options(plan="vsync:B,vsync:A")) == 3
    r = result(tmp_path / "out2", "00-vsync-B")
    assert r["alarm"] == "the balloon met an error at its end (exit code 1); see programs.txt" and r["balloon"]["exit_code"] == 1 and pc.low(pc.session) == 0


@pytest.mark.parametrize("what, words", [("window", "the window's program ended; see programs.txt"), ("journal", "cannot watch the journal: the program that follows it ended; see journal-errors.txt")])
def test_the_end_of_the_window_or_of_the_journal_s_follower_is_an_alarm(pc, root, monkeypatch, tmp_path, what, words):
    world = install(monkeypatch, World(pc, root, speed=1))
    seen = {}
    real = pc.sample

    def sample(scope=None):
        if (group := pc.user / "tgosvramtest.slice/tgos-ki82-balloon.scope" / "dmem.current").exists() and vramfull.region_value(group, REGION) and what not in seen:
            seen[what] = (world.kids["journal"].child if what == "journal" else world.kids["window"]).kill()
        return real(scope)
    monkeypatch.setattr(pc, "sample", sample)
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:A,vsync:B", hold=30)) == 3
    r = result(tmp_path / "out", "00-vsync-A")
    assert r["alarm"] == words and not (tmp_path / "out/01-vsync-B").exists() and r["balloon"]["exit_code"] == 0
    assert r["times"]["balloon"]["end_monotonic"] - r["times"]["balloon"]["begin_monotonic"] < 20
    assert len(world.made) == 6 and all(k.poll() is not None for k in world.made) and pc.low(pc.session) == 0          # the two guards, the window, the follower, the look at the journal, the balloon


def test_a_turn_in_which_kwin_does_not_tear_is_void_and_ends_the_run(pc, root, monkeypatch, tmp_path, capsys):
    world = install(monkeypatch, World(pc, root, tears=False))
    monkeypatch.setattr(vramfull.no_tearing, "__defaults__", (0.5,))
    assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B,tearing:A")) == 4
    r = result(tmp_path / "out", "00-tearing-B")
    words = "no tearing: the window is fullscreen and active, and still no picture came without the VSYNC flag in 0 s"
    assert (r["void"], r["alarm"], r["first_sign"], r["balloon"]["exit_code"], r["pictures"]["before"], r["times"]["balloon"]) == (words, None, None, None, None, None)
    assert [p for _, p, _, _ in world.started] == ["tgosbench.wlframes"] and pc.low(pc.session) == 0          # the balloon never started, and setting B was put back
    assert [e[0] for e in world.ends] == ["window", "low", "low"] and world.ends[1][2] is True and [p.name for p in sorted((tmp_path / "out").glob("0*"))] == ["00-tearing-B"]
    text = capsys.readouterr().out
    assert f"This turn is void: {words}. The test stops here, because going on would test nothing." in text and f"turn 1 is void and counts for nothing ({words})" in text
    assert "No tearing:A turn has a result that counts" in text


def test_an_error_inside_a_turn_puts_everything_back_in_order(pc, root, monkeypatch, tmp_path):
    world = install(monkeypatch, World(pc, root, speed=1))
    real = pc.sample
    calls = []

    def sample(scope=None):
        calls.append(scope)
        if (pc.user / "tgosvramtest.slice/tgos-ki82-balloon.scope/dmem.current").exists() and len(calls) > 8 and vramfull.region_value(pc.user / "tgosvramtest.slice/tgos-ki82-balloon.scope/dmem.current", REGION):
            raise RuntimeError("a fault of the test itself")
        return real(scope)
    monkeypatch.setattr(pc, "sample", sample)
    with pytest.raises(RuntimeError, match="a fault of the test itself"):
        vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B,tearing:A"))
    assert [p for _, p, _, _ in world.started] == ["tgosbench.wlframes", "tgosbench.vramballoon"]          # the balloon was on the card
    assert [e[0] for e in world.ends] == ["balloon", "window", "low", "slice", "journal", "low"]
    put_back_in_order(world, "B")
    assert not (tmp_path / "out/00-tearing-B/result.json").exists()
    assert "cut off" in vramgentle.report(tmp_path / "out")


def test_a_program_that_cannot_be_ended_does_not_keep_the_rest_from_going_back(pc, root, monkeypatch, tmp_path):
    world = install(monkeypatch, World(pc, root))
    balloon = vramgentle.end_balloon

    def fails(child):
        balloon(child)
        raise vramfull.CannotRun("the balloon (process 1) did not end")
    monkeypatch.setattr(vramgentle, "end_balloon", fails)
    with pytest.raises(vramfull.CannotRun, match="the balloon .process 1. did not end"):
        vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B", hold=0.2))
    put_back_in_order(world, "B")
    assert ("stop", "tgos-ki82-balloon.scope") not in world.systemctl_calls          # the stand-in systemd says the scope is gone


def test_a_balloon_that_ignores_sigterm_is_killed_and_its_scope_stopped(pc, root, monkeypatch, tmp_path):
    world = install(monkeypatch, World(pc, root, deaf=True))
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:B", hold=0.2)) == 0
    r = result(tmp_path / "out", "00-vsync-B")
    assert r["balloon"]["exit_code"] == -signal.SIGKILL and ("stop", "tgos-ki82-balloon.scope") in world.systemctl_calls and r["alarm"] is None
    assert 1.0 <= r["pictures"]["after"]["begin_monotonic"] - r["times"]["balloon"]["end_monotonic"]          # BALLOON_GONE, here 1 s
    put_back_in_order(world, "B")


def test_a_scope_that_stays_after_its_turn_is_stopped_and_one_that_cannot_be_stopped_ends_the_run(pc, root, monkeypatch, tmp_path):
    world = install(monkeypatch, World(pc, root))
    turn = vramgentle.turn
    short_waits_only_in(monkeypatch, "gone", "stop_slice")
    monkeypatch.setattr(vramgentle, "turn", lambda *a: (turn(*a), world.active.add("tgos-vramgentle-window.scope"))[0])
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:B,vsync:B", hold=0.1)) == 0
    assert world.systemctl_calls.count(("stop", "tgos-vramgentle-window.scope")) == 2 and len(world.args("tgosbench.vramballoon")) == 2
    stop = world.systemctl
    monkeypatch.setattr(vramgentle, "systemctl", lambda *a: stop(*a) if a[0] != "stop" else subprocess.CompletedProcess(a, 1, "", "refused"))
    with pytest.raises(vramfull.CannotRun, match="the scope tgos-vramgentle-window.scope did not end; it may still hold the card's memory"):
        vramgentle.run(pc, tmp_path / "out2", options(plan="vsync:B,vsync:B", hold=0.1))
    assert [p.name for p in sorted((tmp_path / "out2").glob("0*"))] == ["00-vsync-B"] and pc.low(pc.session) == 0


def wait_until(what, words):
    """For the driver's own process, at a place where a test makes it wait for another one. Not a time that is measured: 30 s are the end of a test that hangs."""
    give_up = time.monotonic() + 30
    while not what():
        assert time.monotonic() < give_up, f"30 s are over, and still not: {words}"
        time.sleep(0.005)


def handed_over(world):
    """Wait until a line of the journal is in the driver's queue, where the driver's next look finds it. Only the driver's own thread takes lines out, and that waits here."""
    follower, give_up = world.kids["journal"], time.monotonic() + 30
    while not follower.queue.qsize() and follower.alive() and time.monotonic() < give_up:
        time.sleep(0.002)
    assert follower.queue.qsize(), "the journal's follower did not hand the line over"


def line_before_the_balloon(pc, root, monkeypatch, world, entry):
    """Write a line into the made-up journal while the window is up and the balloon is not, and wait until the journal's follower has handed it to the driver. The
    driver looks at least once between this place and the balloon's start, so it reads the line before the balloon, however slow a process is."""
    real = pc.sample
    done = []

    def sample(scope=None):
        if not done and not (pc.user / "tgosvramtest.slice/tgos-ki82-balloon.scope").exists() and (pc.app / "tgos-vramgentle-window.scope").exists() and world.kids.get("journal"):
            done.append(log_line(root, entry))
            handed_over(world)
        return real(scope)
    monkeypatch.setattr(pc, "sample", sample)
    return done


def test_a_sign_before_the_balloon_holds_anything_is_counted_and_not_acted_on(pc, root, monkeypatch, tmp_path):
    """The driver reads the line before it starts the balloon."""
    sent = signals_sent(monkeypatch)
    world = install(monkeypatch, World(pc, root))
    for name in ("SIGN_STILL", "ALARM_STILL", "BALLOON_SILENT"):              # a window or a balloon that gets no time is no sign and no alarm here: this test is about the journal
        monkeypatch.setattr(vramgentle, name, 60)
    runs, by_then = vramgentle.Watch.balloon_runs, []                         # how many such signs the driver had counted when it started the balloon
    monkeypatch.setattr(vramgentle.Watch, "balloon_runs", lambda self, *a: (by_then.append(self.other_signs), runs(self, *a))[1])
    done = line_before_the_balloon(pc, root, monkeypatch, world, INVALID)
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:B", hold=0.2, at_first_sign="false")) == 0
    r = result(tmp_path / "out", "00-vsync-B")
    assert done and by_then == [1]
    assert (r["first_sign"], r["at_first_sign"], r["signs_without_balloon"], r["seen_live"]["commit_failed"], r["counts"]["commit_invalid"]) == (None, None, 1, 1, 1)
    assert "# signal" not in (tmp_path / "out/00-vsync-B/balloon.csv").read_text()
    # The balloon writes a signal down only while it grows, and only if it gets time for one more step. So the driver's side is looked at too.
    assert r["asked_mib_at_signal"] is None and signal.SIGUSR1 not in [sig for sig, *_ in sent]


@pytest.mark.parametrize("written", ["before the balloon", "after its first line"])
def test_a_sign_that_is_read_after_the_balloon_s_first_line_stops_it_whenever_it_was_written(pc, root, monkeypatch, tmp_path, written):
    """The driver stands still right after it has started the balloon, until the balloon has logged a line and the journal's line has come. Its next look reads both at once.
    A line is judged by when it is read. One that was written just before the balloon began is then taken for the balloon's doing: that is not exact, and it is the
    cautious side, because the balloon is stopped and not let grow. The driver's description of signs_without_balloon says so."""
    world = install(monkeypatch, World(pc, root))
    for name in ("SIGN_STILL", "ALARM_STILL", "BALLOON_SILENT"):              # as above: only the journal's line can be a sign here
        monkeypatch.setattr(vramgentle, name, 60)
    node, runs = vramgentle.render_node, vramgentle.Watch.balloon_runs

    def before(pc):                                                           # with the follower there, the driver asks for it only after its last look before the balloon, to start the balloon
        if written == "before the balloon" and world.kids.get("journal"):
            log_line(root, INVALID)
        return node(pc)

    def stand_still(self, balloon, now):
        runs(self, balloon, now)
        log, give_up = tmp_path / "out/00-vsync-B/balloon.csv", time.monotonic() + 30
        while not (log.exists() and rows_of(tmp_path / "out", "00-vsync-B")) and time.monotonic() < give_up:
            time.sleep(0.002)
        if written != "before the balloon":
            log_line(root, INVALID)
        handed_over(world)
    monkeypatch.setattr(vramgentle, "render_node", before)
    monkeypatch.setattr(vramgentle.Watch, "balloon_runs", stand_still)
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:B", hold=0.2)) == 0
    r = result(tmp_path / "out", "00-vsync-B")
    kind = r["first_sign"] and r["first_sign"]["kind"]
    assert (kind, r["signs_without_balloon"], r["seen_live"]["commit_failed"]) == ("commit_failed", 0, 1)


def test_pictures_that_stop_before_the_balloon_mean_that_it_never_starts(pc, root, monkeypatch, tmp_path):
    """The window stands still from the moment the driver begins to watch, as behind a locked screen."""
    world = install(monkeypatch, World(pc, root))
    command = vramgentle.journal_command                                      # the driver asks for it right before its watch begins

    def stand_still():
        (root / "still").touch()
        give_up = time.monotonic() + 30
        while not (root / "still.seen").exists() and time.monotonic() < give_up:          # the window may be between its question and its picture: one more would come
            time.sleep(0.002)
        return command()
    monkeypatch.setattr(vramgentle, "journal_command", stand_still)
    with pytest.raises(vramfull.CannotRun, match="the pictures of the test's window stopped before the balloon was started: is the screen locked, or the window hidden"):
        vramgentle.run(pc, tmp_path / "out", options())
    assert world.args("tgosbench.vramballoon") == [] and not (tmp_path / "out/00-tearing-A/result.json").exists()
    assert world.kids["window"].poll() is not None and not world.kids["journal"].alive() and pc.low(pc.session) == 0 and not world.slice.exists()


def test_an_alarm_before_the_balloon_starts_means_that_it_never_starts(pc, root, monkeypatch, tmp_path, capsys):
    world = install(monkeypatch, World(pc, root))
    monkeypatch.setattr(vramgentle, "BEFORE", 0.6)
    done = line_before_the_balloon(pc, root, monkeypatch, world, {"SYSLOG_IDENTIFIER": "systemd-coredump", "MESSAGE": "Process 4321 (another-program) of user 1000 dumped core."})
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:B,vsync:A")) == 3
    r = result(tmp_path / "out", "00-vsync-B")
    assert done and (r["alarm"], r["times"]["balloon"], r["balloon"]["exit_code"]) == ("the journal has a line of the kind dumped_core", None, None)
    assert [p for _, p, _, _ in world.started] == ["tgosbench.wlframes"] and pc.low(pc.session) == 0 and [e[0] for e in world.ends] == ["window", "low", "journal", "low"]
    assert "ALARM: the journal has a line of the kind dumped_core. The balloon was not started. The test stops here, and no further turn starts." in capsys.readouterr().out


def test_a_later_turn_that_cannot_run_ends_the_run_and_the_turns_before_it_are_reported(pc, root, monkeypatch, tmp_path, capsys):
    world = install(monkeypatch, World(pc, root))
    turn = vramgentle.turn

    def with_more_free(pc, n, *a):
        if n:
            (root / "sys/devices/pci0000:00/0000:03:00.0/mem_info_vram_used").write_text(f"{2331361280 - (1000 << 20)}\n")          # a program gave 1000 MiB back
        return turn(pc, n, *a)
    monkeypatch.setattr(vramgentle, "turn", with_more_free)
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:B,vsync:B", hold=0.1)) == 1
    text = capsys.readouterr().out
    assert f"The test stops here. Turn 2 could not run: the balloon's last level, {CAP} MiB, is not above the level it fills to fast, {FILL_TO + 1000} MiB" in text
    assert "| 1 | vsync | B | none |" in text and "dmem.low of session.slice is 0 again" in text and len(world.args("tgosbench.vramballoon")) == 1
    assert [p.name for p in sorted((tmp_path / "out").glob("0*"))] == ["00-vsync-B"]


def test_the_command_at_the_first_sign_is_never_ended_and_one_that_cannot_start_is_said(pc, root, monkeypatch, tmp_path, capsys):
    """The balloon grows by 256 MiB per second here (2 x 128), so its cap is about 2 s after the sign's event, and only the journal's line can be the sign: a follower of
    the journal or a window that gets no time for a moment changes nothing."""
    world = install(monkeypatch, World(pc, root, at=claim(root), speed=2))
    for name in ("SIGN_STILL", "ALARM_STILL"):
        monkeypatch.setattr(vramgentle, name, 60)
    order, around = [], []                                                    # the driver's looks, each with whether it knew a sign after it, and the command's start, as they came
    look, command = vramgentle.Watch.look, vramgentle.start_at_first_sign

    def started(*a):
        order.append("command")
        before = time.monotonic()
        hook = command(*a)
        around.append((before, time.monotonic()))                             # the driver's clock right before and right after this step
        return hook
    monkeypatch.setattr(vramgentle.Watch, "look", lambda self, now: (look(self, now), order.append(("look", bool(self.sign))))[0])
    monkeypatch.setattr(vramgentle, "start_at_first_sign", started)
    flag = tmp_path / "flag"
    slow = f"{shlex.quote(sys.executable)} -c \"import os, sys, time; open(sys.argv[1], 'w').write(str(os.getpid())); time.sleep(30)\" {shlex.quote(str(flag))}"          # the temp folder's name may hold a space or a quote
    t = time.monotonic()
    assert vramgentle.run(pc, tmp_path / "out", options(at_first_sign=slow)) == 0
    r = result(tmp_path / "out")
    began = order.index("command")
    assert time.monotonic() - t < 25 and vramfull.comes_true(lambda: flag.exists() and flag.read_text().isdigit(), 30)          # not waited for by the driver; the command itself may get its time late
    pid = int(flag.read_text())
    try:
        assert r["at_first_sign"]["still_running"] is True and r["at_first_sign"]["exit_code"] is None
        os.kill(pid, 0)                                                      # it runs on
        assert os.getsid(pid) == pid != os.getsid(0)                         # in a session of its own
        # It was started once, in the pass of the first look that read the sign, after the sign was written down: by the order of the driver's steps and on its own clock.
        assert order[began - 1] == ("look", True) and ("look", True) not in order[:began - 1] and order.count("command") == 1
        assert r["first_sign"]["monotonic"] <= r["at_first_sign"]["started_monotonic"]
        assert round(around[0][0], 3) <= r["at_first_sign"]["started_monotonic"] <= round(around[0][1], 3)          # and its start is dated within that step
    finally:
        os.kill(pid, signal.SIGKILL)
    assert "turn 1: the command of --at-first-sign was still running" in capsys.readouterr().out
    assert vramgentle.run(pc, tmp_path / "out2", options(at_first_sign="/nonexistent/tool --x")) == 0
    r = result(tmp_path / "out2")
    assert r["at_first_sign"] == {"started_monotonic": r["at_first_sign"]["started_monotonic"], "exit_code": None, "still_running": False, "error": "it could not be started: No such file or directory"}
    assert r["first_sign"]["kind"] == "commit_failed" and r["alarm"] is None and "the command of --at-first-sign did not run" in capsys.readouterr().out


def test_a_signal_ends_the_balloon_and_the_window_and_puts_everything_back(pc, root, monkeypatch, tmp_path, capsys):
    world = install(monkeypatch, World(pc, root, speed=0.5))
    old = signal.signal(signal.SIGTERM, vramfull.ask_to_stop)
    real = pc.sample
    sent = []

    def sample(scope=None):
        if not sent and vramfull.region_value(pc.user / "tgosvramtest.slice/tgos-ki82-balloon.scope/dmem.current", REGION):
            sent.append(time.monotonic())
            os.kill(os.getpid(), signal.SIGTERM)
        return real(scope)
    monkeypatch.setattr(pc, "sample", sample)
    try:
        assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B,tearing:A", hold=30)) == 130
    finally:
        signal.signal(signal.SIGTERM, old)
    r = result(tmp_path / "out", "00-tearing-B")
    assert (r["stopped"], r["alarm"], r["balloon"]["exit_code"]) == ("somebody ended the test", None, 0) and r["times"]["turn"]["end_monotonic"] - sent[0] < 20
    assert r["pictures"]["after"] is None or r["pictures"]["after"]["end_monotonic"] - r["pictures"]["after"]["begin_monotonic"] < 0.2          # no 3 more seconds for somebody who wants out
    assert [p.name for p in sorted((tmp_path / "out").glob("0*"))] == ["00-tearing-B"]
    assert [e[0] for e in world.ends] == ["balloon", "window", "low", "slice", "journal", "low"]
    put_back_in_order(world, "B")
    assert "stopped: somebody ended the test" in capsys.readouterr().out


# ------------------------------------------------------------------------------------------------ the balloon's own slice (amendments 1 and 2)
def test_the_balloon_s_scope_is_in_its_own_slice_and_the_window_s_is_not(pc):
    command = vramgentle.balloon_scope("tgos-ki82-balloon", "tgosvramtest.slice", "tgosbench.vramballoon", "--x")
    window = vramfull.scope("tgos-ki82-balloon", "tgosbench.vramballoon", "--x")
    assert [a for a in command if "slice" in a] == ["--slice=tgosvramtest.slice"] and [a for a in window if "slice" in a] == ["--slice=app.slice"]
    assert [a for a in command if "slice" not in a] == [a for a in window if "slice" not in a] and command[:4] == ["systemd-run", "--user", "--scope", "--quiet"]
    assert vramgentle.stop_command() == ["systemctl", "--user", "stop", "tgos-ki82-balloon.scope", "tgos-vramgentle-window.scope", "tgosvramtest.slice"]
    assert vramgentle.slice_folder(pc) == pc.app.parent / "tgosvramtest.slice"          # beside app.slice, not in it


def test_the_slice_is_protected_before_its_scopes_are_counted(pc, root):
    world = World(pc, root)
    assert vramgentle.switch_on(pc) is False and not world.slice.exists()          # no slice yet: nothing is made up
    world.make_slice("memory pids\n")
    order = []
    real = pc.set_low
    pc.set_low = lambda *a: (order.append((world.slice / "cgroup.subtree_control").read_text()), real(*a))
    vramgentle.switch_on(pc)
    assert order == ["memory pids\n"] and pc.low(world.slice) == FULL and (world.slice / "cgroup.subtree_control").read_text() == "+dmem"
    (world.slice / "cgroup.subtree_control").write_text("memory pids dmem\n")
    assert vramgentle.switch_on(pc) is True and len(order) == 1 and (world.slice / "cgroup.subtree_control").read_text() == "memory pids dmem\n"          # nothing is written twice

    def refuses(*a):
        raise PermissionError(13, "Permission denied")
    pc.set_low = refuses
    write(world.slice / "dmem.low", f"{REGION} 0\n")
    with pytest.raises(vramfull.CannotRun, match="dmem.low of tgosvramtest.slice could not be written .Permission denied."):
        vramgentle.switch_on(pc)


@pytest.mark.parametrize("change", [
    {"starts": False},                                                       # the slice comes only with the scope, with "memory pids" in cgroup.subtree_control
    {"refused": True, "charge": 1.6},                                        # it cannot be written, and somebody else switches the accounting on, later than BALLOON_SILENT (here 1 s)
])
def test_the_balloon_s_cgroup_is_counted_whoever_is_first(pc, root, monkeypatch, tmp_path, change):
    world = install(monkeypatch, World(pc, root, at=claim(root), speed=2, **change))
    for name in ("SIGN_STILL", "ALARM_STILL"):                                # only the journal's line is the sign here, and at 256 MiB per second it has about 2 s to come before the cap
        monkeypatch.setattr(vramgentle, name, 60)
    assert vramgentle.run(pc, tmp_path / "out", options()) == 0
    r = result(tmp_path / "out")
    assert r["first_sign"]["kind"] == "commit_failed" and r["alarm"] is None and r["slice_gone"] is True
    if "charge" in change:
        assert r["first_sign"]["seconds_after_balloon_start"] > 1.6 and world.at_start == (FULL, False)
    else:
        assert world.at_start == (None, False)
    put_back_in_order(world)


@pytest.mark.parametrize("change, words", [
    ({"refused": True, "patience": 0.3}, "the kernel's video-memory accounting was not switched on for the test's cgroup"),          # exit code 4
    ({"refused": True, "patience": 99}, "the balloon did not begin within 1.5 s; see programs.txt and balloon.csv"),
])
def test_a_balloon_that_never_begins_is_no_alarm_and_the_turn_cannot_run(pc, root, monkeypatch, tmp_path, capsys, change, words):
    world = install(monkeypatch, World(pc, root, **change))
    monkeypatch.setattr(vramgentle, "WAIT_CHARGE", 0.5)
    with pytest.raises(vramfull.CannotRun, match=words.replace("(", ".")):
        vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B,tearing:A"))
    assert not (tmp_path / "out/00-tearing-B/result.json").exists() and not (tmp_path / "out/01-tearing-A").exists() and "ALARM" not in capsys.readouterr().out
    assert not world.slice.exists() and pc.low(pc.session) == 0 and all(k.poll() is not None for k in world.made)


def test_what_is_wrong_with_the_balloon_s_place(pc, root):
    world = World(pc, root)
    world.make_slice("memory pids dmem\n")
    scope = world.slice / "tgos-ki82-balloon.scope"
    app, low = 980447232, lambda group, v: write(group / "dmem.low", f"{REGION} {v}\n")
    low(world.slice, FULL)
    write(scope / "dmem.current", f"{REGION} {1000 << 20}\n")
    write(world.slice / "dmem.current", f"{REGION} {1001 << 20}\n")           # 1 MiB more is allowed
    row = lambda phase, asked=1000: {"phase": phase, "asked_mib": asked}          # noqa: E731
    look = lambda row, now=app: vramgentle.trouble(pc, scope, row, now, app)          # noqa: E731
    assert look(row("fill")) is None and look(row("squeeze")) is None and look(row("hold"), app - (64 << 20)) is None
    assert look(row("hold"), app - (64 << 20) - 4096) == ("memory of a program in app.slice was pushed off the card (it held 935 MiB, now 871)", True)
    assert look(row("fill"), None) == ("how much of the card app.slice holds can no longer be read", True)
    write(world.slice / "dmem.current", f"{REGION} {(1001 << 20) + 4096}\n")
    text = "1 MiB of the balloon's memory were charged to tgosvramtest.slice and not to the balloon's own scope, so the balloon would push out its own blocks"
    assert look(row("fill")) == (text, False) and look(row("squeeze")) == look(row("hold")) == (text, True)          # nothing was pushed out before the squeeze
    write(world.slice / "dmem.current", f"{REGION} {1000 << 20}\n")
    for wrong in (0, FULL - 4096):
        low(world.slice, wrong)
        text = f"dmem.low of tgosvramtest.slice is {wrong} and not the whole card any more"
        assert look(row("squeeze")) == (text, True) and look(row("fill", 0)) == (text, False) and look(row("fill")) == (text, True)
    assert look(None) is None                                                # before its first line it holds nothing
    (world.slice / "dmem.low").unlink()
    assert look(row("squeeze"))[0].startswith("dmem.low of tgosvramtest.slice is None")
    low(world.slice, "max")
    low(pc.app, "max")
    assert look(row("squeeze")) is None
    low(pc.app, 0)
    assert look(row("squeeze")) == ("dmem.low of app.slice is 0 and no longer the whole card, so the balloon could push the programs in it off the card", True)
    low(pc.app, FULL)
    (scope / "dmem.current").unlink()
    assert look(row("fill")) == ("the kernel's video-memory accounting was not switched on for the test's cgroup (dmem.current of tgosvramtest.slice or of the balloon's scope cannot be read)", False)


def test_a_difference_of_one_moment_is_not_a_split_charge(pc, root, monkeypatch):
    """The slice's number is still the old one when the scope has already lost a block."""
    answers = iter([1016, 1000, 1000, 1000])
    monkeypatch.setattr(vramfull, "region_value", lambda *a: next(answers) << 20)
    assert vramgentle.split(pc, pc.user / "x") == 0
    answers = iter([1016, 1000] * 3)
    assert vramgentle.split(pc, pc.user / "x") == 16 << 20 and next(answers, None) is None


def in_app(root, mib):
    return {"touch": str(root / "sys/fs/cgroup/user.slice/user-1000.slice/user@1000.service/app.slice/dmem.current"), "text": f"{REGION} {mib << 20}\n"}


@pytest.mark.parametrize("sample", [0.1, 1000])                               # 1000: no sample falls due again, and the one at the balloon's end has to notice it
def test_another_program_that_is_pushed_off_the_card_ends_the_run(pc, root, monkeypatch, tmp_path, sample):
    world = install(monkeypatch, World(pc, root, at=[[FREE + 50, in_app(root, 935 - 70), None]]))
    monkeypatch.setattr(vramgentle, "SAMPLE", sample)
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:A,vsync:B", hold=0.5 if sample > 1 else 30)) == 3
    r = result(tmp_path / "out", "00-vsync-A")
    assert r["alarm"] == "memory of a program in app.slice was pushed off the card (it held 935 MiB, now 865)" and r["app_slice_mib"] == {"start": 935, "least": 865, "end": 865}
    assert not (tmp_path / "out/01-vsync-B").exists()
    put_back_in_order(world)


def test_a_protection_that_changes_during_the_turn_ends_the_run(pc, root, monkeypatch, tmp_path):
    world = install(monkeypatch, World(pc, root, at=[[FREE + 50, {"touch": str(pc.user / "tgosvramtest.slice/dmem.low"), "text": f"{REGION} 0\n"}, None]]))
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:A,vsync:B", hold=30)) == 3
    assert result(tmp_path / "out", "00-vsync-A")["alarm"] == "dmem.low of tgosvramtest.slice is 0 and not the whole card any more"
    put_back_in_order(world)


def test_blocks_charged_to_the_slice_end_the_turn_before_the_squeeze(pc, root, monkeypatch, tmp_path, capsys):
    world = install(monkeypatch, World(pc, root, at=[[1000, {"split": 64}, None]], fill=60))
    with pytest.raises(vramfull.CannotRun, match="64 MiB of the balloon's memory were charged to tgosvramtest.slice and not to the balloon's own scope"):
        vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B,tearing:A"))
    rows = [vramgentle.balloon_row(x) for x in (tmp_path / "out/00-tearing-B/balloon.csv").read_text().splitlines() if not x.startswith("#")]
    assert {x["phase"] for x in rows} == {"fill"} and "# released" in (tmp_path / "out/00-tearing-B/balloon.csv").read_text()
    put_back_in_order(world, "B")


def test_an_empty_slice_of_an_earlier_run_is_stopped_first_and_one_in_use_is_refused(pc, root, monkeypatch, tmp_path):
    world = World(pc, root)
    world.make_slice("dmem\n")
    write(world.slice / "mark", "")
    install(monkeypatch, world)
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:B", hold=0.1)) == 0
    calls = [c for c in world.systemctl_calls if c[1] == "tgosvramtest.slice"]
    assert calls == [("stop", "tgosvramtest.slice"), ("start", "tgosvramtest.slice"), ("stop", "tgosvramtest.slice")]
    world.make_slice("dmem\n")
    (world.slice / "somebody.scope").mkdir()
    del world.systemctl_calls[:], world.started[:], world.ends[:]
    with pytest.raises(vramfull.CannotRun, match=r"tgosvramtest.slice of an earlier run still has something in it \(somebody.scope\). End it first: systemctl --user stop tgosvramtest.slice"):
        vramgentle.run(pc, tmp_path / "out2", options())
    with pytest.raises(vramfull.CannotRun, match="still has something in it"):          # and so before every later turn
        vramgentle.clean_slice(pc)
    assert not world.started and world.slice.exists() and not any(c[0] == "stop" for c in world.systemctl_calls)          # it is somebody's: left alone


def test_a_slice_that_stays_is_said_and_no_further_turn_starts(pc, root, monkeypatch, tmp_path, capsys):
    world = install(monkeypatch, World(pc, root))
    short_waits_only_in(monkeypatch, "gone", "stop_slice")
    real = world.systemctl

    def hangs(*a):
        if a == ("stop", "tgosvramtest.slice"):
            shutil.rmtree(world.slice / "tgos-ki82-balloon.scope", ignore_errors=True)          # the scope is gone, the slice is not
            raise subprocess.TimeoutExpired(a, 30)
        return real(*a)
    monkeypatch.setattr(vramgentle, "systemctl", hangs)
    assert vramgentle.run(pc, tmp_path / "out", options(plan="vsync:B,vsync:A", hold=0.1)) == 1
    r = result(tmp_path / "out", "00-vsync-B")
    text = capsys.readouterr().out
    assert r["slice_gone"] is False and r["alarm"] is None and "tgosvramtest.slice is still there after this turn" in text
    assert "Turn 2 could not run: the empty tgosvramtest.slice of an earlier run could not be stopped" in text and not (tmp_path / "out/01-vsync-A").exists() and pc.low(pc.session) == 0


def test_without_protection_for_the_balloon_or_for_the_other_programs_nothing_is_squeezed(pc, root, monkeypatch, tmp_path):
    write(pc.user / "dmem.low", f"{REGION} {FULL - 4096}\n")
    assert f"dmem.low of user@1000.service is {FULL - 4096} and not the whole card ({FULL}): neither the balloon's protection nor that of app.slice could be relied on." in refused(pc, root, monkeypatch, tmp_path)
    write(pc.user / "dmem.low", f"{REGION} max\n")
    write(pc.app / "dmem.low", f"{REGION} 0\n")
    world = install(monkeypatch, World(pc, root))
    with pytest.raises(vramfull.CannotRun, match="dmem.low of app.slice is 0 and not the whole card: the balloon could push the PC's other programs off the card"):
        vramgentle.run(pc, tmp_path / "out", options())
    assert not world.args("tgosbench.vramballoon") and not world.slice.exists()
    write(pc.app / "dmem.low", f"{REGION} {FULL}\n")
    (pc.app / "dmem.current").unlink()
    with pytest.raises(vramfull.CannotRun, match="how much of the card app.slice holds cannot be read"):
        vramgentle.run(pc, tmp_path / "out2", options())
    assert not world.args("tgosbench.vramballoon") and not world.slice.exists()


def test_a_follower_that_ended_while_the_slice_was_made_means_no_balloon(pc, root, monkeypatch, tmp_path):
    world = install(monkeypatch, World(pc, root))
    real = world.systemctl

    def kills(*a):
        if a[0] == "start":
            world.kids["journal"].child.kill()
            world.kids["journal"].child.wait(30)
        return real(*a)
    monkeypatch.setattr(vramgentle, "systemctl", kills)
    assert vramgentle.run(pc, tmp_path / "out", options()) == 3
    assert result(tmp_path / "out")["alarm"].startswith("cannot watch the journal") and not world.args("tgosbench.vramballoon") and not world.slice.exists()


def test_the_pc_s_memory_has_a_rule_of_its_own(pc, root, monkeypatch, tmp_path):
    have = lambda mib: write(root / "proc/meminfo", f"MemTotal: 32000000 kB\nMemAvailable: {mib * 1024} kB\n")          # noqa: E731
    have(3000)
    assert any("8192 are wanted" in p for p in pc.problems(0)) and vramgentle.problems(pc) == []
    have(2 * 735 + 1024)
    assert vramgentle.problems(pc) == []
    have(2 * 735 + 1023)
    assert vramgentle.problems(pc) == ["Only 2493 MiB of the PC's memory are available. 2494 are wanted: what the balloon pushes off the card goes there."]
    write(pc.session / "dmem.current", f"{REGION} {100 << 20}\n")
    assert "2048 are wanted" not in str(vramgentle.problems(pc))
    have(2047)
    assert "Only 2047 MiB" in vramgentle.problems(pc)[0] and "2048 are wanted" in vramgentle.problems(pc)[0]          # never less than that
    write(pc.session / "dmem.current", f"{REGION} {SESSION}\n")
    have(1500)
    assert "Only 1500 MiB of the PC's memory are available" in refused(pc, root, monkeypatch, tmp_path)
    (root / "proc/meminfo").unlink()
    assert "Only 0 MiB" in vramgentle.problems(pc)[0]
    assert vramgentle.problems(vramfull.Pc(str(tmp_path / "none"), 1000)) == ["No AMD graphics card with its own memory was found (mem_info_vram_total)."]


@pytest.mark.parametrize("output, code, readable", [
    ('{"_TRANSPORT": "kernel", "MESSAGE": "x"}\n', 0, True), ("", 0, False), ('{"_TRANSPORT": "syslog", "MESSAGE": "x"}\n', 0, False), ("-- No entries --\n", 1, False), ("[1]\n", 0, False)])
def test_a_kernel_s_log_that_cannot_be_read_is_refused(pc, root, monkeypatch, tmp_path, output, code, readable):
    write(tmp_path / "bin/journalctl", f"#!{sys.executable}\nimport sys\nassert sys.argv[1:] == ['-k', '-n', '1', '--output=json', '--quiet']\nprint({output!r}, end='')\nsys.exit({code})\n")
    (tmp_path / "bin/journalctl").chmod(0o755)
    real = vramgentle.kernel_log_readable
    world = install(monkeypatch, World(pc, root))
    monkeypatch.setattr(vramgentle, "kernel_log_readable", real)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    assert vramgentle.kernel_log_readable() is readable
    if not readable:
        with pytest.raises(vramfull.CannotRun, match="This account cannot read the kernel's log, so the test could not see a failed pin or a refused submission"):
            vramgentle.run(pc, tmp_path / "out", options())
        assert not world.started
    monkeypatch.setenv("PATH", str(tmp_path / "none"))
    assert vramgentle.kernel_log_readable() is False


@pytest.mark.parametrize("stall", [0, 0.2])
def test_with_after_sign_mib_the_balloon_grows_on_before_it_is_told_to_stop(pc, root, monkeypatch, tmp_path, stall):
    """`stall`: the driver stands still for so long on its way to the signal, as on a busy machine. The hold counts from the signal all the same.
    The balloon grows by 256 MiB per second here (16 x 16), so its cap is about 2 s after the sign's event and the time limit of the growth is 6.25 s: room for a driver
    that gets to the sign late."""
    order = []                                                                # the driver's looks (each with the balloon's level that it read), the start of --at-first-sign's command and SIGUSR1, as they came
    sent = signals_sent(monkeypatch, stall, order)
    world = install(monkeypatch, World(pc, root, at=claim(root), speed=16))
    monkeypatch.setattr(vramgentle, "ALARM_STILL", 60)
    look, command = vramgentle.Watch.look, vramgentle.start_at_first_sign
    monkeypatch.setattr(vramgentle.Watch, "look", lambda self, now: (look(self, now), order.append(("look", self.row and self.row["asked_mib"])))[0])
    monkeypatch.setattr(vramgentle, "start_at_first_sign", lambda *a: (order.append("command"), command(*a))[1])
    assert vramgentle.run(pc, tmp_path / "out", options(after_sign_mib=50, step_mib_per_s=16, at_first_sign="true")) == 0
    r = result(tmp_path / "out")
    sign, at = r["first_sign"], r["asked_mib_at_signal"]
    assert r["after_sign_mib"] == 50 and sign["asked_mib"] + 50 <= at <= r["cap_mib"] and at <= r["balloon"]["top_asked_mib"]
    [(told, sent_by, to)] = [(before, after, child) for sig, before, after, child in sent if sig == signal.SIGUSR1]
    assert to is world.kids["balloon"]                                        # one SIGUSR1, and to the balloon
    log = (tmp_path / "out/00-tearing-A/balloon.csv").read_text().partition("# signal SIGUSR1")
    before = [vramgentle.balloon_row(x) for x in log[0].splitlines() if not x.startswith("#")]
    # The signal came only then. The stand-in writes the signal down at its next step, and only while it grows. So the line is missing when the balloon was at its cap
    # already (the driver got to the signal that late), and when the balloon got no time for a further step before it was ended (at most the line of the step in which
    # the signal came is later than the signal then). Both happen on a busy machine only.
    assert log[1] or r["balloon"]["top_asked_mib"] == r["cap_mib"] or sum(x["t"] > sent_by for x in rows_of(tmp_path / "out")) <= 1
    assert before[-1]["asked_mib"] >= sign["asked_mib"] + 50
    assert r["times"]["balloon"]["end_monotonic"] - sent_by >= 0.3 - 0.001    # and the hold of 0.3 s counts from it (0.001: the result's times are rounded)
    assert sign["monotonic"] <= r["at_first_sign"]["started_monotonic"] < told
    assert order.count("command") == 1 == order.count("signal")
    levels = [x[1] for x in order[order.index("command") + 1:order.index("signal")]]          # what the driver's looks read between the sign's command and the signal
    # The signal is sent in the pass of the first look that reads the 50 MiB, not at the sign, not a pass later and not at a higher level. Counted are looks and levels,
    # no seconds: a driver that stands still has fewer looks, and the first one that reads so much is still the last one before the signal.
    assert levels and all(x < sign["asked_mib"] + 50 for x in levels[:-1]) and levels[-1] >= sign["asked_mib"] + 50
    put_back_in_order(world)


def test_the_first_sign_s_level_and_time_are_those_of_the_moment_it_was_seen(pc, root, monkeypatch, tmp_path):
    """The driver stands still between the look that reads the journal's line and the place where it writes the sign down, and the balloon logs more lines in that time."""
    world = install(monkeypatch, World(pc, root, at=claim(root), speed=2))
    monkeypatch.setattr(vramgentle, "ALARM_STILL", 60)
    noted = stand_still_after_a_look(monkeypatch, lambda watch: watch.sign, until=lambda noted: rows_of(tmp_path / "out")[-1]["asked_mib"] > noted["asked_mib"])
    assert vramgentle.run(pc, tmp_path / "out", options()) == 0
    sign = result(tmp_path / "out")["first_sign"]
    by_then = [x["asked_mib"] for x in rows_of(tmp_path / "out") if x["t"] <= sign["monotonic"] + 0.001]          # 0.001: the result's times are rounded
    assert noted["asked_mib"] < sign["asked_mib"] <= by_then[-1] and sign["asked_mib"] in by_then          # the balloon's level by then, not the one of the look before
    assert sign["monotonic"] >= round(noted["until"], 3) and sign["resident_mib"] == sign["asked_mib"]     # and the time is that of the moment, not of the pass's begin
    put_back_in_order(world)


@pytest.mark.parametrize("arm, plan", [("B", "tearing:B"), ("A", "vsync:A")])
def test_the_hold_of_a_balloon_at_its_level_counts_from_the_moment_it_was_seen_there(pc, root, monkeypatch, tmp_path, arm, plan):
    """No sign: the balloon saturates (B) or reaches its cap (A; this world has no event). The driver stands still for 0.2 s right after it has read "hold" in the balloon's
    log, wherever it reads it. That is in a look, or (A) where it writes the first eviction down and reads the log once more: this cap is 120 MiB above the level at which
    the eviction begins, which this balloon asks for in less than 0.05 s."""
    world = install(monkeypatch, World(pc, root))
    read_log, noted = vramgentle.Watch.read_log, {}

    def slow(self, now):
        read_log(self, now)
        if not noted and self.row is not None and self.row["phase"] == "hold":
            time.sleep(0.2)
            noted["until"] = time.monotonic()
    monkeypatch.setattr(vramgentle.Watch, "read_log", slow)
    assert vramgentle.run(pc, tmp_path / "out", options(plan=plan, cap_mib=14200)) == 0
    r = result(tmp_path / "out", f"00-{plan.replace(':', '-')}")
    assert r["first_sign"] is None and r["alarm"] is None and r["asked_mib_at_signal"] is None and r["balloon"]["last_phase"] == "hold"
    assert r["times"]["balloon"]["end_monotonic"] - noted["until"] >= 0.3 - 0.001          # 0.001: the result's times are rounded
    if arm == "B":                                                            # nothing was pushed out, so these seconds begin with the hold: when it was seen, not at the pass's begin
        assert r["pictures"]["squeeze_and_hold_begins_with"] == "the balloon's hold" and r["pictures"]["squeeze_and_hold"]["begin_monotonic"] >= round(noted["until"], 3)
    put_back_in_order(world, arm)


def test_a_slow_pass_is_not_added_to_the_hold_a_second_time(pc, root, monkeypatch, tmp_path):
    """From the look that sees the balloon at its level on, every look takes 0.3 s, as on a very busy machine, and the hold is 0.3 s. The next pass ends the hold: when
    it has looked, more than 0.3 s are over. A driver that compares the hold's end with the clock reading of the pass's begin goes through one more pass with the card
    full. Counted are looks and not seconds, so a machine that is busier still cannot make this fail: it can only make the looks fewer."""
    world = install(monkeypatch, World(pc, root))
    look, end_balloon, seen = vramgentle.Watch.look, vramgentle.end_balloon, []

    def slow(self, now):
        look(self, now)
        if "the balloon is ended" not in seen and (seen or (self.row is not None and self.row["phase"] == "hold")):
            seen.append("look")
            time.sleep(0.3)

    def ended(child):
        seen.append("the balloon is ended")
        return end_balloon(child)
    monkeypatch.setattr(vramgentle.Watch, "look", slow)
    monkeypatch.setattr(vramgentle, "end_balloon", ended)
    assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B", cap_mib=14200)) == 0
    r = result(tmp_path / "out", "00-tearing-B")
    assert r["first_sign"] is None and r["alarm"] is None and r["hold_s"] == 0.3
    assert 2 <= seen.index("the balloon is ended") <= 3          # the look that saw the level, the one of the next pass, and the one after the loop; never a fourth
    put_back_in_order(world, "B")


def test_the_first_eviction_s_level_and_time_are_those_of_the_moment_it_was_seen(pc, root, monkeypatch, tmp_path):
    """The driver stands still between the sample that shows that session.slice lost memory and the moment it writes that down, and the balloon logs more lines in that
    time. The standstill sits in that very sample: the driver's own reading decides where, and not a second reading by the test, which a moment later can say otherwise."""
    world = install(monkeypatch, World(pc, root, speed=2))                    # no event: the balloon grows to its cap, and nothing is a sign
    monkeypatch.setattr(vramgentle, "SAMPLE", 0)                              # a sample in every pass
    look, sample, read, noted = vramgentle.Watch.look, pc.sample, [], {}
    monkeypatch.setattr(vramgentle.Watch, "look", lambda self, now: (look(self, now), read.append(self.row))[0])          # what each pass's look knew of the balloon's log

    def slow(scope=None):
        s = sample(scope)
        if not noted and read and read[-1] is not None and s["session"] <= SESSION - vramgentle.EVICTED:          # at this sample the driver writes the first eviction down
            noted["asked_mib"] = read[-1]["asked_mib"]
            wait_until(lambda: rows_of(tmp_path / "out")[-1]["asked_mib"] > noted["asked_mib"], "a line of the balloon after the one that the look read")
            noted["until"] = time.monotonic()
        return s
    monkeypatch.setattr(pc, "sample", slow)
    assert vramgentle.run(pc, tmp_path / "out", options(cap_mib=FREE + 200)) == 0
    r = result(tmp_path / "out")
    evicted = r["first_eviction"]
    by_then = [x["asked_mib"] for x in rows_of(tmp_path / "out") if x["t"] <= evicted["monotonic"] + 0.001]          # 0.001: the result's times are rounded
    assert r["first_sign"] is None and noted["asked_mib"] < evicted["asked_mib"] <= by_then[-1] and evicted["asked_mib"] in by_then
    assert evicted["monotonic"] >= round(noted["until"], 3) and r["pictures"]["squeeze_and_hold"]["begin_monotonic"] == evicted["monotonic"]
    put_back_in_order(world)


def test_children_that_end_because_somebody_ended_the_test_are_no_alarm(pc, root, monkeypatch, tmp_path):
    """Ctrl+C reaches the test's children too. Here it comes after the look has asked "did somebody end the test?" and before it asks whether its children live."""
    world = install(monkeypatch, World(pc, root, speed=0.5))
    alive, came = vramgentle.Follower.alive, []

    def asked(self):
        if not came and vramfull.region_value(pc.user / "tgosvramtest.slice/tgos-ki82-balloon.scope/dmem.current", REGION):
            came.append(True)
            self.child.terminate()                                            # what the signal does to the journal's follower
            self.child.wait(10)
            vramfull.Asked.stop = True                                        # and what this program's own handler does at the same signal
        return alive(self)
    monkeypatch.setattr(vramgentle.Follower, "alive", asked)
    assert vramgentle.run(pc, tmp_path / "out", options(hold=30)) == 130
    r = result(tmp_path / "out")
    assert came and (r["stopped"], r["alarm"], r["balloon"]["exit_code"]) == ("somebody ended the test", None, 0)
    assert pc.low(pc.session) == 0 and not world.slice.exists() and all(k.poll() is not None for k in (world.kids["balloon"], world.kids["window"]))


def test_the_growth_after_the_sign_ends_by_time_or_at_the_balloon_s_own_level(pc, root, monkeypatch, tmp_path):
    """The driver stands still for 0.2 s after the look that reads the sign: the second of growth counts from the time written down for the sign, not from the pass's begin."""
    install(monkeypatch, World(pc, root, at=[[FILL_TO, {"journal": INVALID}, None]], speed=0.01))          # so slow that it never gets there: 2 x 100 / 200 = 1 s
    noted = stand_still_after_a_look(monkeypatch, lambda watch: watch.sign, seconds=0.2)
    assert vramgentle.run(pc, tmp_path / "out", options(after_sign_mib=100, step_mib_per_s=200, hold=0.2)) == 0
    r = result(tmp_path / "out")
    assert r["asked_mib_at_signal"] < r["first_sign"]["asked_mib"] + 100 and r["alarm"] is None and r["first_sign"]["monotonic"] >= round(noted["until"], 3)
    assert r["times"]["balloon"]["end_monotonic"] - r["first_sign"]["monotonic"] >= 1.2 - 0.001          # 1 s of growth and 0.2 s of hold (0.001: the result's times are rounded)


def test_a_balloon_at_its_level_is_not_waited_for_after_the_sign(pc, root, monkeypatch, tmp_path):
    install(monkeypatch, World(pc, root, at=claim(root)))
    monkeypatch.setattr(vramgentle, "ALARM_STILL", 60)
    assert vramgentle.run(pc, tmp_path / "out", options(after_sign_mib=256, step_mib_per_s=8, cap_mib=FREE + 210, hold=0.2)) == 0          # by time it would be 64 s
    r = result(tmp_path / "out")
    assert r["asked_mib_at_signal"] == FREE + 210 == r["balloon"]["top_asked_mib"] and r["times"]["balloon"]["end_monotonic"] - r["first_sign"]["monotonic"] < 30


def test_the_module_s_text_names_every_field_of_the_result(pc, root, monkeypatch, tmp_path):
    install(monkeypatch, World(pc, root, at=claim(root)))
    assert vramgentle.run(pc, tmp_path / "out", options(at_first_sign="true")) == 0
    text = vramgentle.__doc__.partition("result.json, every field.")[2]
    listed = [line.split()[0] for line in text.splitlines() if line.startswith("  ") and line[2:3].strip()]
    r = result(tmp_path / "out")
    assert sorted(listed) == sorted(r)
    for field in ("first_sign", "first_eviction", "app_slice_mib", "balloon", "at_first_sign", "same_pids", "counts"):
        assert all(key in text for key in r[field]), field
    assert all(key in text for key in [*r["pictures"], *r["pictures"]["after"], *r["memory"]["kwin"], *r["times"], *r["times"]["turn"]])


# In the place of the second helper's `systemctl --user stop`: the balloon ends by itself here when its parent is gone, and then the slice goes.
STOPPER = """
import os, shutil, sys, time
root, slice_ = sys.argv[1:]
current, end = os.path.join(slice_, "tgos-ki82-balloon.scope/dmem.current"), time.monotonic() + 20
while os.path.exists(current) and not open(current).read().endswith(" 0\\n") and time.monotonic() < end:
    time.sleep(0.05)
shutil.rmtree(slice_, ignore_errors=True)
open(os.path.join(root, "stopped"), "w").close()
"""


# A whole run in a process of its own, so that it can be stopped as a person, the desktop or the kernel would. Before the balloon is started each look waits for a new picture,
# as in install(): a window that gets no time for the 0.3 s of BEFORE would read like a locked screen. At each of the `steps` (functions of vramgentle) the driver says once
# that it is there, with a file of the step's name (in it: whether it was asked to stop), and goes on when the test has made the file NAME.go: so a signal comes at that step and not some time after another one.
DRIVER = """
import sys
sys.path[:0] = [{tests!r}]
import test_vramgentle as t
pc = t.vramfull.Pc({root!r}, 1000)
world = t.World(pc, t.Path({root!r}), speed=0.2)
t.vramfull.scope, t.vramfull.count_messages, t.vramgentle.systemctl = world.scope, world.count_messages, world.systemctl
t.vramgentle.balloon_scope, t.vramgentle.switch_on, t.vramgentle.kernel_log_readable = world.balloon_scope, world.switch_on, lambda: True
t.vramgentle.stop_command = lambda: [sys.executable, "-c", t.STOPPER, {root!r}, str(world.slice)]
t.vramgentle.journal_command = lambda: [sys.executable, "-c", t.JOURNAL, {root!r} + "/journal"]
t.vramgentle.journal_since = lambda since: [sys.executable, "-c", t.QUERY, {root!r} + "/journal"]
t.vramgentle.AT_END = 0.1
t.vramgentle.Pc = lambda: pc
t.vramgentle.BEFORE, t.vramgentle.AFTER = 0.3, 0.4
look = t.vramgentle.Watch.look
def patient(self, now):
    if self.started is None:
        since = t.time.monotonic()
        t.vramfull.comes_true(lambda: any(x > since for x in t.vramfull.read_shown(self.pictures.path)[0][-1:]), 30)
    return look(self, now)
t.vramgentle.Watch.look = patient
def waits(name, step):
    here = t.Path({root!r}) / name
    def waiting(*a):
        if not here.exists():
            t.vramgentle.write_whole(here, str(t.vramfull.Asked.stop))
            t.vramfull.comes_true(here.with_name(name + ".go").exists, 30)
        return step(*a)
    return waiting
for name in {steps!r}:
    setattr(t.vramgentle, name, waits(name, getattr(t.vramgentle, name)))
sys.exit(t.vramgentle.main(["run", "--out", {out!r}, "--plan", "tearing:B,tearing:A", "--hold", "7"]))
"""


@pytest.mark.parametrize("signals, whole_group", [((signal.SIGTSTP, signal.SIGINT), True), ((signal.SIGHUP, signal.SIGTERM), False), ((signal.SIGKILL,), False)])
def test_everything_goes_back_however_the_test_is_ended(pc, root, tmp_path, signals, whole_group):
    out = tmp_path / "out"
    steps = ("end_balloon", "finish_guard") if signals[0] == signal.SIGHUP else ()          # the first and the last step of putting everything back

    def stat(pid):
        """The process's state and the numbers after it. One that is gone, also between two looks at it, reads like one that has ended."""
        try:
            return Path(f"/proc/{pid}/stat").read_text(errors="replace").rpartition(")")[2].split()          # every process of the machine is read, and a name need not be text
        except OSError:
            return ["Z", "", ""]

    def lines():
        return [(log.parent / name).read_text().count("\n") for name in ("balloon.csv", "shown.csv", "samples.csv")]          # written by the balloon, the window and the driver
    p = subprocess.Popen([sys.executable, "-c", DRIVER.format(tests=str(Path(__file__).parent), root=str(root), out=str(out), steps=steps)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         process_group=0, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    try:
        log = out / "00-tearing-B/balloon.csv"
        assert vramfull.comes_true(lambda: log.exists() and log.read_text().count("\n") > 8, 30)          # the balloon is on the card, in a turn with setting B
        assert pc.low(pc.session) == FULL
        mine = [int(x.name) for x in Path("/proc").glob("[0-9]*") if stat(x.name)[2] == str(p.pid)]          # everything in its process group
        assert len(mine) >= 4                                                # the driver, the window, the balloon, the journal's follower
        if whole_group:                                                      # Ctrl+Z and Ctrl+C in a terminal go to all of them at once
            os.killpg(p.pid, signals[0])
            then = lines()
            assert vramfull.comes_true(lambda: all(now >= n + 2 for now, n in zip(lines(), then)), 30)          # nobody was stopped: each one goes on writing (one line may have been under way)
            os.killpg(p.pid, signals[1])
        else:
            os.kill(p.pid, signals[0])
        for step in steps:                                                   # a second signal in the middle of putting back. Not later: Python takes its handlers away when a program
            vramfull.comes_true(lambda: (root / step).exists() or p.poll() is not None, 30)          # ends, and a signal in those last moments gives another exit code, though everything is back
            assert (p.poll(), (root / step).read_text()) == (None, "True"), step          # it still runs, and it is here because of the first signal
            os.kill(p.pid, signals[1])
            (root / f"{step}.go").touch()
        text = p.communicate(timeout=60)[0]
        assert vramfull.comes_true(lambda: (root / "stopped").exists() and not (pc.user / "tgosvramtest.slice").exists(), 30)          # and the second helper stops the slice
        assert vramfull.comes_true(lambda: pc.low(pc.session) == 0, 30)       # after a kill the guard is the one who writes
        # The balloon gave everything back: told to, or because its parent was gone. The stand-in handles SIGHUP for this line alone: the kernel hangs up on a member of a
        # process group that is stopped when the group's leader is killed (tools/stall.py stops processes; a busy machine does not). The real balloon dies of that and the
        # kernel frees its memory. A stand-in whose "card" is files can only give back while it lives, so it lives through the hang-up and then sees that its parent is gone.
        assert vramfull.comes_true(lambda: "# released" in log.read_text() or whole_group, 30)
        if signal.SIGKILL in signals:
            assert p.returncode == -signal.SIGKILL
        else:
            assert p.returncode == 130 and "Traceback" not in text and "dmem.low of session.slice is 0 again" in text and "ALARM" not in text
            r = result(out, "00-tearing-B")
            assert (r["stopped"], r["alarm"]) == ("somebody ended the test", None) and [x.name for x in sorted(out.glob("0*"))] == ["00-tearing-B"]
            assert vramfull.comes_true(lambda: all(stat(pid)[0] == "Z" for pid in mine), 30)
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)                                 # after a kill of the driver the stand-in window runs on, as the real one does until its --seconds
        except ProcessLookupError:
            pass
        p.wait(10)


# ------------------------------------------------------------------------------------------------ report and cap, from files only
def turn_result(folder, name, **change):
    """A turn that counts, unless told otherwise: the card was full, and pictures were torn meanwhile. `counts` alone says that its refused commits came in the squeeze."""
    if "counts" in change:
        change = {"invalid_while_squeezed": change["counts"]["commit_invalid"], **change}
    r = {"mode": name[3:-2], "arm": name[-1], "fill_to_mib": 13824, "cap_mib": 14783, "first_sign": None, "alarm": None, "saturated_at_mib": 14080, "hold_s": 4, "invalid_while_squeezed": 0, "card": {"total_mib": 16304, "most_used_mib": 16300}, "first_eviction": None, "void": None, "stopped": None,
         "note": None, "counts": {"pin_failed": 0, "commands_refused": 0, "commit_failed": 0, "xwayland_ended": 0, "commit_invalid": 0, "commit_nomem": 0},
         "pictures": {"before": {"pictures_per_s": 20.0, "longest_gap_s": 0.05}, "squeeze_and_hold": {"pictures_per_s": 19.5, "longest_gap_s": 0.06, "without_vsync": 70}, "after": {"pictures_per_s": 20.0, "longest_gap_s": 0.05}},
         "memory": {"session": {"start_mib": 735, "least_mib": 735, "after_mib": 735}, "kwin": {"start_mib": 389, "least_mib": 389, "after_mib": 389}}, "at_first_sign": None}
    write(folder / name / "result.json", json.dumps({**r, **change}))


def failing(at, invalid=900):
    return {"first_sign": {"kind": "commit_failed", "seconds_after_balloon_start": 17.2, "asked_mib": at, "resident_mib": at - 40},
            "counts": {"pin_failed": 0, "commands_refused": 0, "commit_failed": invalid, "xwayland_ended": 0, "commit_invalid": invalid, "commit_nomem": 0},
            "pictures": {"before": {"pictures_per_s": 20.0, "longest_gap_s": 0.05}, "squeeze_and_hold": {"pictures_per_s": 0.4, "longest_gap_s": 4.6, "without_vsync": 2}, "after": {"pictures_per_s": 18.1, "longest_gap_s": 0.3}},
            "memory": {"session": {"start_mib": 735, "least_mib": 310, "after_mib": 700}, "kwin": {"start_mib": 389, "least_mib": 12, "after_mib": 380}}}


def test_the_report_has_a_row_per_turn_and_says_whether_the_claim_held(tmp_path):
    turn_result(tmp_path, "00-tearing-A", **failing(14312.5))
    turn_result(tmp_path, "01-tearing-B", saturated_at_mib=14080)
    turn_result(tmp_path, "02-tearing-A", **failing(14280))
    turn_result(tmp_path, "03-vsync-A")
    text = vramgentle.report(tmp_path)
    lines = text.splitlines()
    assert lines[0].startswith("| turn | mode | arm | first sign | at MiB | \"Invalid argument\" commits | of them while the card was being squeezed | \"Cannot allocate memory\" commits | failed pins")
    assert lines[2] == "| 1 | tearing | A | commit_failed | 14312.5 | 900 | 900 | 0 | 0 | 0 | 16300 of 16304 | 14080 | 2 | 4.6 | 20.0, 0.4, 18.1 | 389 -> 12 |  |"
    assert lines[3] == "| 2 | tearing | B | none |  | 0 | 0 | 0 | 0 | 0 | 16300 of 16304 | 14080 | 70 | 0.06 | 20.0, 19.5, 20.0 | 389 -> 389 |  |" and len(lines) == 9 and lines[1].count("---") == lines[0].count("|") - 1 == 17
    assert lines[7:] == ["Every tearing:A turn that counts (2) had commits refused with \"Invalid argument\".", "Every tearing:B and vsync turn that counts (2) had none."] and "Notes" not in text
    turn_result(tmp_path, "02-tearing-A", **failing(14280, invalid=0))
    turn_result(tmp_path, "03-vsync-A", **{**failing(14100, invalid=3), "alarm": "no new picture for 8 s"})
    text = vramgentle.report(tmp_path)
    assert "NOT every tearing:A turn had commits refused with \"Invalid argument\": turn 3 had none." in text
    assert "NOT every tearing:B and vsync turn was free of them: turn 4 (vsync:A) had 3." in text
    assert "| 4 | vsync | A | commit_failed | 14100 | 3 | 3 | 0 | 0 | 0 | 16300 of 16304 | 14080 | 2 | 4.6 | 20.0, 0.4, 18.1 | 389 -> 12 | no new picture for 8 s |" in text
    assert "Notes: turn 4 ended with an ALARM (no new picture for 8 s), and the run ended with it." in text


def test_the_report_counts_a_turn_only_if_it_tested_something(tmp_path):
    torn = lambda n: {"before": None, "squeeze_and_hold": {"pictures_per_s": 20.0, "longest_gap_s": 0.05, "without_vsync": n}, "after": None}          # noqa: E731
    used = lambda mib: {"saturated_at_mib": None, "card": {"total_mib": 16304, "most_used_mib": mib}}          # noqa: E731
    count = lambda n: {"pin_failed": 0, "commands_refused": 0, "commit_failed": n, "xwayland_ended": 0, "commit_invalid": n, "commit_nomem": 0}          # noqa: E731
    turn_result(tmp_path, "00-tearing-A", **used(16303))                       # full, and the balloon was at its cap: KWin's pictures may still have been on the card
    turn_result(tmp_path, "01-tearing-B", **used(9000))
    turn_result(tmp_path, "02-tearing-B", pictures=torn(0))
    turn_result(tmp_path, "03-tearing-A", counts=count(2), invalid_while_squeezed=0)
    turn_result(tmp_path, "04-tearing-B", counts=count(1), invalid_while_squeezed=0)
    turn_result(tmp_path, "05-vsync-A", **used(16303))
    turn_result(tmp_path, "06-tearing-B", counts=count(1), **used(9000))
    text = vramgentle.report(tmp_path)
    for words in ("turn 1 (tearing:A) is not counted below: NOT REACHED: the balloon came to its last level", "turn 2 (tearing:B) is not counted below: the card was not full",
                  "turn 3 (tearing:B) is not counted below: no picture was shown with tearing while the card was full", "turn 4: 2 \"Invalid argument\" lines came before the squeeze or after it",
                  "turn 6 (vsync:A) is not counted below: nothing of the desktop left the card", "turn 7 (tearing:B) is not counted below: the card was not full",
                  "NOT every tearing:A turn had commits refused with \"Invalid argument\": turn 4 had none.", "Every tearing:B and vsync turn that counts (1) had none."):
        assert words in text, (words, text)
    turn_result(tmp_path, "00-tearing-A", **{**failing(14300), "after_sign_mib": 96, "asked_mib_at_signal": 14320, **used(16303)})
    assert "turn 1: after the first sign the balloon grew 20 MiB of the 96 asked for (its last level bounds it)" in vramgentle.report(tmp_path)


def test_only_what_kwin_refused_during_the_squeeze_counts(pc, root, monkeypatch, tmp_path):
    """The line comes while the window is up and the balloon is not: with setting A it would have confirmed the claim, with setting B refuted it.
    A turn with setting B counts only if the balloon filled the card (so no sign may stop it earlier) and a torn picture was shown in its hold. So this test's driver waits
    for the line before the balloon and for a picture in the hold, and a child that stands still is no sign and no alarm here: other tests are about that."""
    def patient():
        for name in ("SIGN_STILL", "ALARM_STILL", "BALLOON_SILENT"):
            monkeypatch.setattr(vramgentle, name, 60)
    world = install(monkeypatch, World(pc, root))
    patient()
    assert line_before_the_balloon(pc, root, monkeypatch, world, INVALID) == []
    holds = []                                                                # when the driver's looks that read "hold" were over; the hold begins after the first one

    def second_look_in_the_hold(watch):
        if watch.row is not None and watch.row["phase"] == "hold":
            holds.append(time.monotonic())
        return len(holds) == 2
    shown = tmp_path / "out/00-tearing-B/shown.csv"
    stand_still_after_a_look(monkeypatch, second_look_in_the_hold, until=lambda noted: vramfull.read_shown(shown)[0][-1] > holds[1])
    # 0.6 s: there is no second look in the hold if the driver stands still for the whole hold after the first one. The window shows its pictures in that time then.
    assert vramgentle.run(pc, tmp_path / "out", options(plan="tearing:B", hold=0.6)) == 0
    r = result(tmp_path / "out", "00-tearing-B")
    assert (r["first_sign"], r["signs_without_balloon"], r["seen_live"]["commit_failed"]) == (None, 1, 1)          # the driver read the line, and before the balloon
    assert (r["counts"]["commit_invalid"], r["invalid_while_squeezed"]) == (1, 0) and "Every tearing:B and vsync turn that counts (1) had none." in vramgentle.report(tmp_path / "out")
    assert r["card"] == {"total_mib": FULL >> 20, "most_used_mib": 2331361280 >> 20}
    world = install(monkeypatch, World(pc, root, at=claim(root)))
    patient()
    look = vramgentle.Watch.look

    def reads_the_line(self, now):
        """The balloon has KWin's line written right after its own line of that level. From there on the driver waits until the line is in its follower's queue, so its next
        look reads it, at the latest the one after the hold."""
        look(self, now)
        if self.row is not None and self.row["asked_mib"] >= FREE + 200 and not self.seen["commit_failed"]:
            wait_until(self.follower.queue.qsize, "KWin's line is in the follower's queue")
    monkeypatch.setattr(vramgentle.Watch, "look", reads_the_line)
    assert vramgentle.run(pc, tmp_path / "out2", options()) == 0 and result(tmp_path / "out2")["invalid_while_squeezed"] == 1


def test_the_report_of_a_run_that_was_cut_off_or_void_or_without_a_journal(tmp_path):
    turn_result(tmp_path, "00-tearing-A", **failing(14300))
    (tmp_path / "01-tearing-B").mkdir()                                      # the run was cut off in this turn: no result.json
    write(tmp_path / "02-tearing-A/result.json", '{"mode": "tearing", "arm"')          # and one that is not whole
    write(tmp_path / "setup.json", "{}")
    (tmp_path / "03-other-A").mkdir()                                        # not a turn's folder
    text = vramgentle.report(tmp_path)
    assert "| 2 | tearing | B | cut off: the turn has no result |" + " |" * 13 in text and "| 3 | tearing | A | cut off: the turn has no result |" in text and "| 4 |" not in text
    assert "Every tearing:A turn that counts (1) had commits" in text and "No tearing:B or vsync turn has a result that counts, so nothing is compared." in text
    assert "turn 2 was cut off and has no result.json; turn 3 was cut off and has no result.json" in text
    turn_result(tmp_path, "00-tearing-A", void="no tearing: KWin did not make the test's window fullscreen")
    text = vramgentle.report(tmp_path)
    assert "No tearing:A turn has a result that counts, so this run says nothing about commits refused" in text and "turn 1 is void and counts for nothing (no tearing: KWin did not make" in text
    none = {name: None for name in vramfull.MESSAGES}
    turn_result(tmp_path, "00-tearing-A", counts=none, stopped="somebody ended the test")
    turn_result(tmp_path, "01-tearing-B", counts=none, note="the balloon ended by itself before the hold was over")
    text = vramgentle.report(tmp_path)
    assert "The journal could not be read in every tearing:A turn, so it is not known" in text and "The journal could not be read in every tearing:B and vsync turn" in text
    assert "turn 1 was stopped: somebody ended the test; turn 2: the balloon ended by itself before the hold was over" in text
    assert vramgentle.report(tmp_path / "02-tearing-A").count("\n") == 5      # a folder without turns: the table's head and the two sentences
    assert vramgentle.main(["report", str(tmp_path)]) == 0 and vramgentle.main(["report", str(tmp_path / "none")]) == 2


def test_cap_is_the_largest_first_sign_of_the_tearing_a_turns_plus_64(tmp_path, capsys):
    turn_result(tmp_path, "00-tearing-A", **failing(14312.5))
    turn_result(tmp_path, "01-tearing-B", **failing(15000))                  # not a tearing:A turn
    turn_result(tmp_path, "02-tearing-A", **failing(14280))
    turn_result(tmp_path, "03-vsync-A", **failing(16000))
    (tmp_path / "04-tearing-A").mkdir()                                      # cut off
    write(tmp_path / "05-tearing-A/result.json", '{"first_sign": {"asked_mib": 99999')
    turn_result(tmp_path, "06-tearing-A")                                    # no sign
    assert vramgentle.suggested_cap(tmp_path) == 14313 + 64
    assert vramgentle.main(["cap", str(tmp_path)]) == 0 and capsys.readouterr().out == "14377\n"
    turn_result(tmp_path, "00-tearing-A")
    turn_result(tmp_path, "02-tearing-A", first_sign={"kind": "commit_failed", "asked_mib": None})
    assert vramgentle.suggested_cap(tmp_path) is None and vramgentle.main(["cap", str(tmp_path)]) == 1
    assert capsys.readouterr() == ("", "")                                   # nothing: a shell's $(...) stays empty
    assert vramgentle.main(["cap", str(tmp_path / "none")]) == 2 and "is not a folder" in capsys.readouterr().err
