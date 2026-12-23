"""The gentle test's two parts together (KI-82): the real driver (bench/vramgentle.py) starts the real balloon (tgosbench/vramballoon.py). UNIT only: the card is the made-up
one of test_vramballoon.py, here with the files that the driver reads too. `systemd-run`, `systemctl` and `journalctl` are small programs in a folder at the front of PATH, so
the driver's own command lines are what is run. The window is a stand-in. No graphics card, no systemd and no compositor is involved: this shows that the two parts understand
each other, and not what a real card, systemd or KWin does.

The made-up PC follows what was measured on the development PC on 2026-12-22 (a slice starts without "dmem" for its scopes and with dmem.low 0; a scope has dmem files only after
"+dmem" is in the slice's cgroup.subtree_control; an empty slice stays until it is stopped) and, for the rest, the claim under test: a balloon whose slice is protected pushes
session.slice's memory off the card when that has no protection (setting A). When 200 MiB of it are gone, every second picture of the window is refused ("Atomic commit failed:
Invalid argument" in the journal) and the one after it is shown without tearing. It ends when the balloon has given everything back.
Run: PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider bench/tests/test_vramgentle_with_balloon.py
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
BENCH = TESTS.parent
sys.path[:0] = [str(BENCH), str(TESTS)]

import test_vramballoon as made_up  # noqa: E402
import vramfull  # noqa: E402
import vramgentle  # noqa: E402

MIB = 1 << 20
REGION = made_up.REGION
TOTAL, SESSION, KWIN, OTHERS = 4096, 735, 389, 300          # MiB: the card, session.slice, KWin's part of it, and what app.slice holds
FREE = TOTAL - SESSION - OTHERS
FILL_TO, CAP = FREE - 256, FREE + SESSION - 32
FAILS_AT = 200                                              # so much of session.slice is off the card when KWin's pictures begin to fail
PCI = f"sys/devices/pci0000:00/{made_up.PCI}"
USER = "user.slice/user-1000.slice/user@1000.service"
SLICE, SCOPE = "tgosvramtest.slice", "tgos-ki82-balloon.scope"          # written out here: the names are part of the specification


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    put(path, text)


def put(path: Path, text: str) -> None:
    """Like write, but never makes a folder: a cgroup that is gone stays gone."""
    new = path.with_name(path.name + ".new")                # several processes read these files while one writes them
    new.write_text(text)
    new.replace(path)


# ------------------------------------------------------------------------------------------------ what runs in the children
class SharedCard(made_up.Card):
    """The balloon's made-up card, whose files are those of the driver's made-up PC."""

    def __init__(self, root: Path, group: str):
        self.root, self.group, self.cgroup = root, group, root / "sys/fs/cgroup" / group
        self.pci, self.session = root / PCI, root / "sys/fs/cgroup" / USER / "session.slice"
        low = lambda folder: vramfull.region_value(folder / "dmem.low", REGION)          # noqa: E731
        pushes = low(self.cgroup.parent) == TOTAL * MIB and low(self.session) == 0          # the balloon is protected (by its slice), and the desktop is not
        self.total, self.unprotected, self.protected = TOTAL, SESSION if pushes else 0, OTHERS + (0 if pushes else SESSION)
        self.had = self.unprotected
        self.blocks, self.next, self.calls, self.closed = {}, 1, [], []
        self.fail_create = self.fail_close = self.most_off_card = 0

    def show(self) -> None:
        pushed_out, own, whole = self.had - self.unprotected, self.cgroup / "dmem.current", self.cgroup.parent / "dmem.current"
        charged = [whole] if (self.root / "charge-the-slice").exists() or not own.exists() else [own, whole]
        if vramfull.region_value(whole, REGION) > self.resident * MIB:
            charged.reverse()                               # so that the slice never seems to hold more than its scope, however slow this process is
        for path, mib in (*((path, self.resident) for path in charged), (self.session / "dmem.current", SESSION - pushed_out),
                          (self.session / "plasma-kwin_wayland.service/dmem.current", max(KWIN - pushed_out, 0))):
            put(path, f"{REGION} {mib * MIB}\n")
        put(self.pci / "mem_info_vram_used", f"{self.used * MIB}\n")
        if pushed_out >= FAILS_AT and not (self.root / "off-the-card").exists():
            (self.root / "off-the-card").touch()
            if (self.root / "stand-still").exists():        # a busy machine: KWin's pictures fail, and this program gets no time to write its next log line
                time.sleep(float((self.root / "stand-still").read_text()))

    def ioctl(self, fd: int, number: int, argument: bytearray) -> None:
        with open(self.root / "calls", "a") as f:
            f.write("create\n" if number == made_up.vb.GEM_CREATE else "close\n")
        super().ioctl(fd, number, argument)

    def read(self, path: Path) -> str:
        return f"0::/{self.group}\n" if str(path) == "/proc/self/cgroup" else path.read_text()


def balloon(root: Path, group: str, argv: list[str]) -> int:
    """The real program with the driver's real arguments. Only where the made-up card is comes on top, and one thing about SIGHUP. The kernel hangs up on a stopped
    member of a process group whose leader is killed (tools/stall.py stops processes; a busy machine does not). The real balloon dies of that and the kernel frees its
    memory. The made-up card is in this process and can only be given back while it lives, so it lives through a hang-up; the balloon then sees that its parent is gone."""
    signal.signal(signal.SIGHUP, lambda *a: None)
    card = SharedCard(root, group)
    made_up.vb.ioctl, made_up.vb.read = card.ioctl, card.read
    device = argv[argv.index("--device") + 1]
    code = made_up.vb.main([*argv, "--device", f"{root}{device}", "--card-sysfs", str(root / "sys/class/drm" / Path(device).name / "device"), "--cgroup-root", str(root / "sys/fs/cgroup")])
    assert not card.blocks
    card.unprotected = card.had                             # the desktop's memory comes back
    if card.calls:
        card.show()
    (root / "off-the-card").unlink(missing_ok=True)
    return code


SYSTEMD_RUN = """
import os, sys
from pathlib import Path
root, args = Path(os.environ["MADE_UP_PC"]), sys.argv[1:]
cut = args.index("--")
options, command = args[:cut], args[cut + 1:]
given = dict(o.split("=", 1) for o in options if "=" in o)
assert "--user" in options and "--scope" in options and command[1] == "-m", args
group = f"{user}/{given['--slice']}/{given['--unit']}.scope"
folder = root / "sys/fs/cgroup" / group
if not folder.parent.exists():
    t.make_slice(root, given["--slice"], "memory pids")
t.put(root / "units" / folder.name, str(os.getpid()))          # before the folder: the made-up kernel removes a folder whose program ended
folder.mkdir()                          # its dmem files are that kernel's business
t.put(folder / "memory.max", given["MemoryMax"] + "\\n")
with open(root / "commands", "a") as f:
    f.write(repr(command[2:]) + "\\n")
what = {"tgosbench.vramballoon": "sys.exit(t.balloon(t.Path(sys.argv[1]), sys.argv[2], sys.argv[3:]))", "tgosbench.wlframes": "t.window(t.Path(sys.argv[1]), sys.argv[3:])"}[command[2]]
code = f"import sys; sys.path[:0] = [{tests!r}]; import test_vramgentle_with_balloon as t; {what}"
os.execv(command[0], [command[0], "-c", code, str(root), group, *command[3:]])          # the same process, as with the real `systemd-run --scope`
"""

SYSTEMCTL = """
import os, sys
from pathlib import Path
root, (option, verb, *units) = Path(os.environ["MADE_UP_PC"]), sys.argv[1:]
assert option == "--user" and verb in ("start", "stop", "is-active") and (verb == "stop" or len(units) == 1), sys.argv
with open(root / "systemctl", "a") as f:
    f.write(f"{verb} {' '.join(units)}\\n")
code = 0
for unit in units:
    folder = root / "sys/fs/cgroup" / user / unit
    if verb == "is-active":
        code = 0 if t.unit_pid(root, unit) else 3
        print("inactive" if code else "active")
    elif verb == "start":
        assert unit.endswith(".slice")
        if not folder.exists():
            t.make_slice(root, unit, "")
    elif unit.endswith(".slice"):
        for scope in [p.name for p in folder.glob("*.scope")]:
            t.stop_unit(root, scope)
        if folder.exists():
            t.remove(root, folder)
    elif not t.stop_unit(root, unit):
        code = 5                        # systemd does not know it any more; it goes on with the others
sys.exit(code)
"""

JOURNALCTL = """
import json, os, sys, time
args, path = sys.argv[1:], os.path.join(os.environ["MADE_UP_PC"], "journal")
if "-k" in args and "-n" in args:
    assert args == ["-k", "-n", "1", "--output=json", "--quiet"], args
    print(json.dumps({"_TRANSPORT": "kernel", "MESSAGE": "something of the kernel"}))
    sys.exit()
ours = lambda e: "_COMM=kwin_wayland" in args and e.get("_COMM") == "kwin_wayland"          # the made-up journal has no other lines
if "--follow" in args:
    assert "--output=json" in args and "--since=now" in args and "_TRANSPORT=kernel" in args, args
    parent = os.getppid()
    with open(path) as f:
        f.seek(0, 2)
        while os.getppid() == parent:   # the real one (255) ends when nobody reads its output any more
            line = f.readline()
            if not line:
                time.sleep(0.02)
            elif ours(json.loads(line)):
                print(line, end="", flush=True)
    sys.exit(1)
if "--output=json" in args:             # since the run began
    since = float(next(a for a in args if a.startswith("--since=")).partition("@")[2])
    assert "_TRANSPORT=kernel" in args, args
    for e in map(json.loads, open(path)):
        if ours(e) and since <= e["at"]:
            print(json.dumps(e))
    sys.exit()
since, until = (float(next(a for a in args if a.startswith(x)).partition("@")[2]) for x in ("--since=", "--until="))
for e in map(json.loads, open(path)):
    if ours(e) and since <= e["at"] <= until:
        print(e["MESSAGE"])
"""


def window(root: Path, argv: list[str]) -> None:
    """The stand-in for the window, and for KWin's answer to each of its pictures."""
    assert "--fullscreen" in argv and "--tearing" in argv, argv
    pace, refused = float(argv[argv.index("--pace") + 1]), False
    with open(argv[0], "w", buffering=1) as shown, open(root / "journal", "a", buffering=1) as journal:
        shown.write("# start=0\n# t=0 fullscreen=1 activated=1 width=3840 height=2160\n")
        while True:
            off = (root / "off-the-card").exists()
            if off and not refused:
                journal.write(json.dumps({"_COMM": "kwin_wayland", "MESSAGE": "kwin_wayland_drm: Atomic commit failed: Invalid argument", "at": time.time()}) + "\n")
            else:
                shown.write(f"{time.monotonic():.6f},{7 if refused else 6}\n")          # after a refused picture one without tearing
            refused = off and not refused
            time.sleep(pace)


# ------------------------------------------------------------------------------------------------ the made-up systemd and the kernel's part of the cgroups
def make_slice(root: Path, name: str, control: str) -> None:
    """All its files are there when the folder is, as in the kernel."""
    new = root / f"new-{os.getpid()}"
    for file, text in (("dmem.low", f"{REGION} 0\n"), ("dmem.current", f"{REGION} 0\n"), ("cgroup.subtree_control", f"{control}\n")):
        write(new / file, text)
    new.rename(root / "sys/fs/cgroup" / USER / name)


def remove(root: Path, folder: Path) -> None:
    old = root / f"old-{os.getpid()}-{time.monotonic_ns()}"
    try:
        folder.rename(old)                                  # gone at once, also for somebody who is just writing into it
    except FileNotFoundError:
        return
    shutil.rmtree(old)


def unit_pid(root: Path, unit: str) -> int | None:
    """The process of a scope, if it still runs."""
    try:
        pid = int((root / "units" / unit).read_text())
        return pid if Path(f"/proc/{pid}/stat").read_text().rpartition(")")[2].split()[0] != "Z" else None
    except (OSError, ValueError):
        return None


def stop_unit(root: Path, unit: str) -> bool:
    if (pid := unit_pid(root, unit)) is None:
        return False
    os.kill(pid, signal.SIGTERM)
    return vramfull.comes_true(lambda: unit_pid(root, unit) is None, 30)


class Kernel(threading.Thread):
    """What the kernel and systemd do by themselves: "+dmem" is taken into cgroup.subtree_control, a scope gets its dmem files only when its slice has it, and the folder of a scope
    whose program ended goes away. `takes`: False: "+dmem" has no effect."""

    def __init__(self, root: Path):
        super().__init__(daemon=True)
        self.root, self.takes, self.over = root, True, threading.Event()

    def run(self) -> None:
        while not self.over.wait(0.01):
            for control in (self.root / "sys/fs/cgroup" / USER).glob("*.slice/cgroup.subtree_control"):
                try:
                    if control.read_text() == "+dmem":
                        put(control, "memory pids dmem\n" if self.takes else "memory pids\n")
                    for scope in control.parent.glob("*.scope"):
                        if unit_pid(self.root, scope.name) is None and (self.root / "units" / scope.name).exists():
                            remove(self.root, scope)
                        elif "dmem" in control.read_text().split() and not (scope / "dmem.current").exists():
                            put(scope / "dmem.low", f"{REGION} 0\n")
                            put(scope / "dmem.current", f"{REGION} 0\n")
                except FileNotFoundError:
                    pass                                    # it went away in this moment


# ------------------------------------------------------------------------------------------------ the tests
@pytest.fixture
def pc(tmp_path, monkeypatch):
    root = tmp_path / "root"
    for name, mib in (("mem_info_vram_total", TOTAL), ("mem_info_vram_used", SESSION + OTHERS), ("mem_info_gtt_used", 168)):
        write(root / PCI / name, f"{mib * MIB}\n")
    (root / "sys/bus/pci/drivers/amdgpu").mkdir(parents=True)
    (root / PCI / "driver").symlink_to(root / "sys/bus/pci/drivers/amdgpu")
    for name in ("card2", "renderD129"):                    # as on a PC: /sys/class/drm/NAME leads to the card's folder drm/NAME, and `device` in it back to the card
        (root / PCI / "drm" / name).mkdir(parents=True)
        (root / PCI / "drm" / name / "device").symlink_to("../..")
        (root / "sys/class/drm").mkdir(parents=True, exist_ok=True)
        (root / "sys/class/drm" / name).symlink_to(root / PCI / "drm" / name)
    write(root / "dev/dri/renderD129", "")
    write(root / "sys/fs/cgroup/dmem.capacity", f"{REGION} {TOTAL * MIB}\n")
    for group, low, used in ((".", TOTAL, SESSION + OTHERS), ("session.slice", 0, SESSION), ("session.slice/plasma-kwin_wayland.service", 0, KWIN), ("app.slice", TOTAL, OTHERS)):
        write(root / "sys/fs/cgroup" / USER / group / "dmem.low", f"{REGION} {low * MIB}\n")
        write(root / "sys/fs/cgroup" / USER / group / "dmem.current", f"{REGION} {used * MIB}\n")
    write(root / "sys/fs/cgroup" / USER / "app.slice/cgroup.subtree_control", "cpu io memory pids dmem\n")
    write(root / "proc/meminfo", "MemTotal: 32000000 kB\nMemAvailable: 20000000 kB\n")
    write(root / "proc/77/comm", "kwin_wayland\n")
    write(root / "proc/78/comm", "Xwayland\n")
    for name in ("journal", "calls", "commands", "systemctl"):
        write(root / name, "")
    (root / "units").mkdir()
    head = f"#!{sys.executable}\nimport sys\nsys.path[:0] = [{str(TESTS)!r}]\nimport test_vramgentle_with_balloon as t\ntests, user, region = {str(TESTS)!r}, {USER!r}, {REGION!r}\n"
    for name, code in (("systemd-run", head + SYSTEMD_RUN), ("systemctl", head + SYSTEMCTL), ("journalctl", f"#!{sys.executable}\n{JOURNALCTL}")):
        write(tmp_path / "bin" / name, code)
        (tmp_path / "bin" / name).chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path / 'bin'}:{os.environ['PATH']}")
    monkeypatch.setenv("MADE_UP_PC", str(root))
    monkeypatch.setattr(vramgentle, "BETWEEN", 0.2)
    monkeypatch.setattr(vramgentle, "AT_END", 0.2)         # every other time is the real one, unless a test says so
    vramfull.Asked.stop = False
    kernel = Kernel(root)
    kernel.start()
    pc = vramfull.Pc(str(root), 1000)
    pc.kernel = kernel
    yield pc
    kernel.over.set()
    kernel.join()
    vramfull.Asked.stop = False


def options(**change):
    return vramgentle.argparse.Namespace(**{"plan": "tearing:A", "hold": 1.0, "reserve_mib": 32, "pace": 0.05, "step_mib_per_s": 256, "cap_mib": None, "at_first_sign": None,
                                            "no_top_up": False, "after_sign_mib": 0, **change})


def turn_files(folder: Path) -> tuple[dict, list[dict], list[str]]:
    """(result.json, the balloon's lines as the driver reads them, its events)"""
    lines = (folder / "balloon.csv").read_text().splitlines()
    assert lines[0] == "# " + made_up.vb.COLUMNS
    ticks = [vramgentle.balloon_row(x) for x in lines if not x.startswith("#")]
    assert len(ticks) > 5 and None not in ticks             # the driver can read every line that the balloon writes
    assert (folder / "programs.txt").read_text() == "" == (folder / "journal-errors.txt").read_text()
    events = [x for x in lines[1:] if x.startswith("#") and not x.startswith("# waiting for the cgroup's dmem.current")]          # that one only if the kernel was slow
    assert events[0].startswith("# charge is read from ") and events[0].endswith(f"/{USER}/{SLICE}/{SCOPE}/dmem.current")
    return json.loads((folder / "result.json").read_text()), ticks, events[1:]


def nothing_stays(pc, root: Path) -> None:
    assert pc.low(pc.session) == 0 and not (pc.user / SLICE).exists() and not list(pc.app.glob("tgos-*"))
    assert vramfull.number(pc.card / "mem_info_vram_used") == (SESSION + OTHERS) * MIB and vramfull.region_value(pc.session / "dmem.current", REGION) == SESSION * MIB
    assert unit_pid(root, SCOPE) is None and unit_pid(root, "tgos-vramgentle-window.scope") is None
    calls = (root / "calls").read_text().split()
    assert calls.count("create") == calls.count("close")


@pytest.mark.parametrize("stall", [0, 0.4])
def test_the_driver_and_the_balloon_together(pc, tmp_path, monkeypatch, stall):
    """`stall`: the balloon stands still for so long right after the block that makes KWin's pictures fail, before it writes that level into its log. The hold is longer
    by as much, so that the balloon has the same time for its hold in both cases."""
    root, out = tmp_path / "root", tmp_path / "out"
    if stall:
        write(root / "stand-still", str(stall))
    told, send = [], subprocess.Popen.send_signal          # when the driver, which runs in this process, has told the balloon to stop growing

    def spy(self, sig):
        send(self, sig)
        if sig == signal.SIGUSR1:
            told.append(time.monotonic())                   # after the signal is sent: every line of the balloon that is later than this was written with the signal there
    monkeypatch.setattr(subprocess.Popen, "send_signal", spy)
    assert vramgentle.run(pc, out, options(plan="tearing:A,tearing:B", hold=1.0 + stall)) == 0
    a, held_a, events_a = turn_files(out / "00-tearing-A")
    b, ticks_b, events_b = turn_files(out / "01-tearing-B")

    # tearing:A: the desktop's memory goes, KWin's pictures are refused, and the balloon is told to stop growing, holds, and is ended
    assert (a["fill_to_mib"], a["cap_mib"], a["alarm"], a["void"], a["note"], a["saturated_at_mib"]) == (FILL_TO, CAP, None, None, None, None)
    # The first sign's level is a line of the balloon's log: not older than its last line before the block that made the pictures fail (the balloon logs a level only
    # when it has the blocks, so the journal's line can be read first), and not newer than its last line when the sign was written down.
    sign, levels = a["first_sign"], [t["asked_mib"] for t in held_a]
    last_before = max(x for x in levels if x < FREE + FAILS_AT)
    by_then = [t["asked_mib"] for t in held_a if t["t"] <= sign["monotonic"] + 0.001]          # 0.001: both times are rounded
    assert sign["kind"] == "commit_failed" and last_before <= sign["asked_mib"] <= by_then[-1] < CAP and sign["asked_mib"] in by_then and sign["resident_mib"] == sign["asked_mib"]
    assert FREE + FAILS_AT - 32 <= last_before and max(levels) >= FREE + FAILS_AT          # 32: what the balloon takes in one of its ticks at 256 MiB per second
    assert len(events_a) == 2 and events_a[0].startswith("# signal SIGUSR1: hold at ") and events_a[1].startswith("# released: ") and "because: signal SIGTERM" in events_a[1]
    held = [t for t in held_a if t["phase"] == "hold"]
    assert {t["asked_mib"] for t in held} == {a["balloon"]["top_asked_mib"]} and a["balloon"]["top_asked_mib"] < CAP          # it stopped growing, and not because it was at its level
    assert a["asked_mib_at_signal"] == sign["asked_mib"] and a["after_sign_mib"] == 0          # it was told at the sign
    assert len(told) == 1 and a["times"]["balloon"]["end_monotonic"] - told[0] >= 1.0 + stall - 0.001          # the hold counts from the signal (0.001: the result's times are rounded)
    grew_on = [t for t in held_a if t["phase"] != "hold" and t["t"] > told[0] + 0.001]          # counted and not timed, so that a busy machine changes nothing (0.001: the log's times are rounded)
    assert len(grew_on) <= 1                                # the balloon obeys at once: at most the line of the tick in which the signal came
    assert held and a["balloon"]["exit_code"] == 0 and a["balloon"]["last_phase"] == "hold"
    assert max(y["t"] - x["t"] for x, y in zip(held_a, held_a[1:])) >= stall - 0.001          # and with `stall` it did stand still
    assert all(t["card_used_mib"] == TOTAL for t in held)
    assert a["counts"]["commit_invalid"] == a["counts"]["commit_failed"] >= 3 and a["counts"]["pin_failed"] == 0 and a["seen_live"]["commit_failed"] >= 3
    assert a["first_eviction"]["asked_mib"] >= FREE and a["memory"]["session"]["least_mib"] <= SESSION - FAILS_AT and a["memory"]["session"]["after_mib"] == SESSION
    assert a["app_slice_mib"] == {"start": OTHERS, "least": OTHERS, "end": OTHERS} and a["slice_gone"] is True
    assert 0 < a["invalid_while_squeezed"] <= a["counts"]["commit_invalid"] and a["card"] == {"total_mib": TOTAL, "most_used_mib": TOTAL}
    during, after = a["pictures"]["squeeze_and_hold"], a["pictures"]["after"]
    assert 0 < during["without_vsync"] < during["pictures"] and after["pictures"] > 5          # refused ones and ones without tearing in turn, and then the pictures come again

    # tearing:B: the desktop is protected, so the balloon is full at what was free, and nothing fails
    assert (b["first_sign"], b["alarm"], b["note"], b["first_eviction"], b["cap_mib"], b["slice_gone"], b["asked_mib_at_signal"]) == (None, None, None, None, CAP, True, None)
    assert FREE - 16 < b["saturated_at_mib"] <= FREE and b["counts"]["commit_failed"] == 0 and b["memory"]["session"]["least_mib"] == SESSION
    assert events_b[0].startswith("# saturated at ") and ticks_b[-1]["refused"] == 1 and b["balloon"]["exit_code"] == 0
    assert b["balloon"]["top_asked_mib"] == b["saturated_at_mib"] and not any("SIGUSR1" in x for x in events_b)

    nothing_stays(pc, root)
    said = (root / "systemctl").read_text().splitlines()
    assert said.count(f"start {SLICE}") == 2 == said.count(f"stop {SLICE}")          # once per turn; no scope had to be stopped, each program ended when it was told to
    assert [x for x in said if x.startswith("stop")] == [f"stop {SLICE}"] * 2 + [f"stop {SCOPE} tgos-vramgentle-window.scope {SLICE}"]          # the last one: the second helper
    assert vramgentle.suggested_cap(out) == sign["asked_mib"] + 64
    assert "Every tearing:A turn that counts (1) had commits refused" in vramgentle.report(out) and "Every tearing:B and vsync turn that counts (1) had none." in vramgentle.report(out)


def test_the_balloon_grows_on_after_the_sign(pc, tmp_path):
    assert vramgentle.run(pc, tmp_path / "out", options(after_sign_mib=64, step_mib_per_s=64)) == 0          # 64 MiB take 1 s, and the driver waits 2 s for them at most
    r, ticks, events = turn_files(tmp_path / "out/00-tearing-A")
    sign, at = r["first_sign"]["asked_mib"], r["asked_mib_at_signal"]
    assert r["after_sign_mib"] == 64 and sign + 64 <= at < sign + 64 + 192 and r["alarm"] is None          # 192: 3 s of a machine that is busy with something else
    before, held = ([t["asked_mib"] for t in ticks if (t["phase"] == "hold") is hold] for hold in (False, True))
    assert before[-1] >= sign + 64 and set(held) == {r["balloon"]["top_asked_mib"]} and at <= held[0] < CAP
    assert len(events) == 2 and events[0].startswith("# signal SIGUSR1: hold at ") and events[1].startswith("# released: ")
    nothing_stays(pc, tmp_path / "root")


def test_a_scope_that_is_never_counted_means_no_block_and_no_turn(pc, tmp_path, monkeypatch):
    root, out = tmp_path / "root", tmp_path / "out"
    pc.kernel.takes = False
    monkeypatch.setattr(vramgentle, "WAIT_CHARGE", 1)
    with pytest.raises(vramfull.CannotRun, match="^the kernel's video-memory accounting was not switched on for the test's cgroup$"):
        vramgentle.run(pc, out, options())
    log = (out / "00-tearing-A/balloon.csv").read_text()
    assert "# waiting for the cgroup's dmem.current\n" in log and "# charge is read from" not in log and log.splitlines()[-1].startswith("# released: 0 of 0 blocks closed")
    assert f"did not name {REGION} within 1 s" in (out / "00-tearing-A/programs.txt").read_text()          # the balloon's own words
    assert (root / "calls").read_text() == "" and not (out / "00-tearing-A/result.json").exists()          # nothing was allocated
    nothing_stays(pc, root)


def test_a_charge_that_lands_on_the_slice_ends_the_turn_before_the_squeeze(pc, tmp_path):
    root, out = tmp_path / "root", tmp_path / "out"
    (root / "charge-the-slice").touch()                     # the scope has its file, and the kernel still charges its programs to the slice
    with pytest.raises(vramfull.CannotRun, match=f"^the balloon got no more of the card at 0 MiB, below the {FILL_TO} MiB that were free for it"):
        vramgentle.run(pc, out, options())
    log = (out / "00-tearing-A/balloon.csv").read_text()
    assert "# saturated at 0 MiB asked: a new block got no memory on the card" in log and ",squeeze," not in log
    calls = (root / "calls").read_text().split()            # one block, given back at once; while it holds, the balloon may try one more per tick until it is ended
    assert calls and calls == ["create", "close"] * (len(calls) // 2)
    nothing_stays(pc, root)


# A run in a process of its own, to be killed.
DRIVER = """
import sys
sys.path[:0] = [{bench!r}]
import vramfull, vramgentle
pc = vramfull.Pc({root!r}, 1000)
vramgentle.Pc = lambda: pc
sys.exit(vramgentle.main(["run", "--out", {out!r}, "--plan", "tearing:B", "--hold", "7"]))
"""


def test_after_a_kill_of_the_driver_everything_goes_back_and_nothing_runs_on(pc, tmp_path):
    root, out = tmp_path / "root", tmp_path / "out"
    p = subprocess.Popen([sys.executable, "-c", DRIVER.format(bench=str(BENCH), root=str(root), out=str(out))], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, process_group=0)
    try:
        assert vramfull.comes_true(lambda: vramfull.region_value(pc.user / SLICE / SCOPE / "dmem.current", REGION), 30) and pc.low(pc.session) == TOTAL * MIB
        def stat(pid):
            """The process's state and the numbers after it. Every process of the machine is read here: one may end between two looks, and a name need not be text."""
            try:
                return Path(f"/proc/{pid}/stat").read_text(errors="replace").rpartition(")")[2].split()
            except OSError:
                return ["Z", "", ""]
        mine = [int(x.name) for x in Path("/proc").glob("[0-9]*") if stat(x.name)[2] == str(p.pid)]
        assert len(mine) >= 4                               # the driver, the window, the balloon, the journal's follower
        p.kill()
        p.wait(30)
        assert vramfull.comes_true(lambda: f"stop {SCOPE} tgos-vramgentle-window.scope {SLICE}" in (root / "systemctl").read_text() and not (pc.user / SLICE).exists(), 30)
        assert vramfull.comes_true(lambda: all(stat(pid)[0] == "Z" for pid in mine) and pc.low(pc.session) == 0 and not list(pc.app.glob("tgos-*")), 30)          # the window too
        assert "# released: " in (out / "00-tearing-B/balloon.csv").read_text()
        nothing_stays(pc, root)
    finally:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        p.wait(10)
