#!/usr/bin/env python3
"""Does the picture stand still when a program fills the graphics card's memory, and does a share kept for the desktop help? (KI-82, D-205)

  vramfull.py check                       what this PC has, and whether a run could start (reads only)
  vramfull.py run --out DIR [--runs 5 --seconds 25 --over-mib 512] [--tearing] [--only A|B]
  vramfull.py report DIR

`run` compares two settings of the desktop's cgroup `session.slice`, in the order A B B A ...:
  A  dmem.low = 0                  as Bazzite and TGOS are: a program with the focus may push the desktop's pictures off the card
  B  dmem.low = the whole card     the desktop's pictures stay, like those of the program with the focus
In each turn it fills the card (tgosbench/vkload.py), asks the compositor when it showed each picture of a small window (tgosbench/wlframes.py), and counts the
kernel's and KWin's messages. It needs no root and installs nothing. It puts the old setting back, also when it is stopped, its terminal is closed or it is killed; if
that fails it says so. The setting is gone after a restart of the PC in any case.

`--tearing` makes the test's window fullscreen and asks KWin to show its pictures with tearing, as a game without VSync does in a borderless window. KWin then hands each
picture to the kernel with DRM_MODE_PAGE_FLIP_ASYNC, and the kernel has conditions for such a picture that it does not have for one shown at the monitor's refresh. Whether
one of them is behind KWin's "Atomic commit failed: Invalid argument" of KI-82 is what this option is for. KWin tears only for the active window. So before the filling
starts the tool waits up to 5 seconds until the window is fullscreen and active and one picture came without the VSYNC flag. If that does not happen the turn is void: it
is stopped with the reason, the card is not filled, and no further turn starts. Every turn's result, with or without `--tearing`, says how many pictures were shown without
the VSYNC flag while the card was filled (tearing_pictures), whether the window was the active one at the end (window_activated), and how many of KWin's failed commits were
"Invalid argument" (commit_invalid) and "Cannot allocate memory" (commit_nomem). `--only A` or `--only B` runs turns of that one setting, --runs of them, for a look at one
turn with other tools (evidence/fixes/vram-full/tearing/).

**The picture may freeze for some seconds, and Xwayland may end, with Steam and every X11 program (KI-82).** Save everything first. A turn is stopped when the picture
stands still for 15 seconds. It ends when Wine or Proton starts, and refuses to start when the card is in use already. The screen has to be on and unlocked and the small
window in view: a hidden window shows no pictures, and then the test does not start. It never unlocks or wakes a screen.

From a remote shell start it as a service of the desktop's user, so that it does not depend on that shell:
  systemd-run --user --unit=tgos-vramfull --same-dir python3 bench/vramfull.py run --out DIR

Memory: what does not fit on the card goes into the PC's memory. At most 6 GiB may (OFF_CARD), and the two programs get 1 GiB each, without swap: 8 GiB in all.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

BENCH = Path(__file__).resolve().parent
sys.path.insert(0, str(BENCH))
from tgosbench import abtest  # noqa: E402

GIB = 1 << 30
STILL_LIMIT = 15.0                      # seconds without a new picture that end a turn
OFF_CARD = 6 * GIB                      # the most that may be pushed off the card into the PC's memory
TOO_LONG = 45                           # seconds that the filling program may need beyond its time
PROGRAM_CAP = GIB                       # the most that each of the two programs may take of the PC's memory
GAP = 0.1                               # a picture that stays longer than this counts as standing still (the monitor shows one every 4 to 17 ms)
TEARING_WAIT = 5.0                      # seconds in which KWin has to show the fullscreen window with tearing before the card is filled
VSYNC = 1                               # the flag of a picture that was shown at a refresh of the monitor (wp_presentation_feedback.kind)
NOT_OFFERED = "the compositor does not offer tearing to its windows (wp_tearing_control_manager_v1), so --tearing tests nothing here; see programs.txt"          # wlframes ended with 3
WINE = {name[:15] for name in ("wineserver", "wineserver64", "wine-preloader", "wine64-preloader")}          # the kernel keeps 15 characters of a program's name
MESSAGES = {"pin_failed": (("-k",), "Failed to pin framebuffer"), "commands_refused": (("-k",), "Not enough memory for command submission"),
            "commit_failed": (("_COMM=kwin_wayland",), "Atomic commit failed"), "xwayland_ended": (("_COMM=kwin_wayland",), "The X11 connection broke"),
            "commit_invalid": (("_COMM=kwin_wayland",), "Atomic commit failed: Invalid argument"),          # the kernel's check refused the picture (-EINVAL)
            "commit_nomem": (("_COMM=kwin_wayland",), "Atomic commit failed: Cannot allocate memory")}      # the picture could not be pinned on the card (-ENOMEM)


# The program that puts the setting back when this one cannot. It waits until the pipe from this program closes, which the kernel does at any end, also at a kill. It leaves
# this program's family and session and ignores the signals that end those, because whoever stops a shell stops all that it started.
GUARD = """
import os, signal, sys
if os.fork():
    os._exit(0)
os.setsid()
for s in (signal.SIGHUP, signal.SIGINT, signal.SIGTERM):
    signal.signal(s, signal.SIG_IGN)
path, old = sys.argv[1:]
print("ready", flush=True)
sys.stdin.read()
open(path, "w").write(old)
"""


class CannotRun(RuntimeError):
    pass


class Void(Exception):
    """This turn would test nothing; `stopped` says why."""


class Asked:
    """Ctrl+C, a closed terminal or a kill set `stop`. It is looked at between the steps, so no step is cut in half, however many signals come."""
    stop = False


def ask_to_stop(signum, frame):
    Asked.stop = True


def pause(seconds: float) -> None:
    end = time.monotonic() + seconds
    while not Asked.stop and (left := end - time.monotonic()) > 0:
        time.sleep(min(left, 0.25))


def comes_true(what, seconds: float = 5) -> bool:
    end = time.monotonic() + seconds
    while not what():
        if time.monotonic() > end:
            return bool(what())                             # asked once more: this program may have stood still since its last question
        time.sleep(0.05)
    return True


def number(path: Path) -> int | None:
    try:
        return int(path.read_text())
    except (OSError, ValueError):
        return None


def region_value(path: Path, region: str) -> int | None:
    """The number of one memory region in a dmem file; 'max' -> -1. None: no such file or region."""
    try:
        for line in path.read_text().splitlines():
            name, _, value = line.rpartition(" ")
            if name == region:
                return -1 if value == "max" else int(value)
    except (OSError, ValueError):
        pass
    return None


class Pc:
    """Where the numbers are. `root` is another folder than / only in the tests."""

    def __init__(self, root: str = "/", uid: int | None = None):
        r, uid = Path(root), os.getuid() if uid is None else uid
        cards = [d for d in sorted(r.glob("sys/class/drm/card[0-9]*/device")) if number(d / "mem_info_vram_total")]
        self.card = max(cards, key=lambda d: number(d / "mem_info_vram_total"), default=None)
        self.cg = r / "sys/fs/cgroup"
        self.proc = r / "proc"
        self.user = self.cg / f"user.slice/user-{uid}.slice/user@{uid}.service"
        self.session, self.app = self.user / "session.slice", self.user / "app.slice"
        self.kwin = self.session / "plasma-kwin_wayland.service"
        self.region = f"drm/{self.card.resolve().name}/vram" if self.card else ""
        self.capacity = region_value(self.cg / "dmem.capacity", self.region) if self.card else None

    def low(self, group: Path) -> int | None:
        return region_value(group / "dmem.low", self.region)

    def low_line(self, value: int) -> str:
        return f"{self.region} {value if value >= 0 else 'max'}"

    def low_is(self, group: Path, value: int) -> bool:
        got = self.low(group)
        return got == value or {got, value} == {self.capacity, -1}

    def set_low(self, group: Path, value: int) -> None:
        (group / "dmem.low").write_text(self.low_line(value))
        if not self.low_is(group, value):
            raise CannotRun(f"dmem.low of {group.name} is {self.low(group)} after writing {value}")

    def sample(self, scope: Path | None = None) -> dict:
        used = {n: region_value(g / "dmem.current", self.region) for n, g in (("session", self.session), ("kwin", self.kwin), ("app", self.app))}
        return {"vram": number(self.card / "mem_info_vram_used"), "gtt": number(self.card / "mem_info_gtt_used"), **used,
                "load": region_value(scope / "dmem.current", self.region) if scope else None}

    def wine(self) -> bool:
        for comm in self.proc.glob("[0-9]*/comm"):
            try:
                if comm.read_text(errors="replace").strip() in WINE:              # a name need not be text: the kernel cuts it at 15 bytes
                    return True
            except OSError:
                pass
        return False

    def capped(self, group: Path) -> bool:
        return number(group / "memory.max") == PROGRAM_CAP

    def problems(self, over_mib: int = 512) -> list[str]:
        """Why a turn cannot start, in sentences. Empty: it can."""
        if not self.card:
            return ["No AMD graphics card with its own memory was found (mem_info_vram_total)."]
        out = []
        total, used = number(self.card / "mem_info_vram_total"), number(self.card / "mem_info_vram_used")
        if total < 2 << 30:
            out.append(f"The card has only {total >> 20} MiB of its own memory; this looks like a graphics unit inside the processor.")
        if used is None or used > total * 0.35:
            out.append(f"{'An unknown part' if used is None else f'{used / total:.0%}'} of the card's memory is in use already. Close games and large programs.")
        elif used + (over_mib << 20) > OFF_CARD:
            out.append(f"Up to {(used >> 20) + over_mib} MiB could be pushed into the PC's memory, and at most {OFF_CARD >> 20} may. Close programs, or give a smaller --over-mib.")
        if self.capacity is None:
            out.append("The kernel does not offer video memory as a cgroup setting (dmem.capacity).")
        elif self.low(self.session) is None or self.low(self.app) is None:
            out.append("The desktop's cgroups have no dmem.low: is dmemcg-booster-user.service running, and is this a Plasma session?")
        elif not os.access(self.session / "dmem.low", os.W_OK):
            out.append("dmem.low of session.slice cannot be written by this account.")
        if self.wine():
            out.append("Wine or Proton is running. Close the game and its launcher first: this test must never run beside a game.")
        free = next((int(x.split()[1]) >> 10 for x in _lines(self.proc / "meminfo") if x.startswith("MemAvailable:")), 0)
        if free < 8192:
            out.append(f"Only {free} MiB of the PC's memory are free; what does not fit on the card goes there. 8192 are wanted.")
        return out


def _lines(path: Path) -> list[str]:
    try:
        return path.read_text().splitlines()
    except OSError:
        return []


# ------------------------------------------------------------------------------------------------ one turn's numbers
def read_pictures(path: Path) -> tuple[list[tuple[float, int | None]], dict]:
    """The shown pictures as (time, flags) and the numbers of the lines that begin with #; of a number that comes twice the last one counts. Files written before the
    flags were recorded have the time only, and their flags are None."""
    pictures, head = [], {}
    for line in _lines(path):
        if line.startswith("#"):
            head |= {k: float(v) for k, _, v in (w.partition("=") for w in line[1:].split())}
        elif line:
            t, _, kind = line.partition(",")
            pictures.append((float(t), int(kind) if kind else None))
    return pictures, head


def read_shown(path: Path) -> tuple[list[float], dict]:
    pictures, head = read_pictures(path)
    return [t for t, _ in pictures], head


def no_tearing(path: Path, seconds: float = TEARING_WAIT) -> str | None:
    """Why KWin does not show the test's window with tearing, after waiting for it. None: it does. KWin 6.8.4 tears only for the active window, and only when that window
    is fullscreen and asks for it (src/compositor.cpp); a picture shown so comes without the VSYNC flag."""
    def now() -> tuple[bool, bool, bool]:
        pictures, head = read_pictures(path)
        return head.get("fullscreen") == 1, head.get("activated") == 1, any(kind is not None and not kind & VSYNC for _, kind in pictures)
    if comes_true(lambda: all(now()), seconds):
        return None
    fullscreen, activated, torn = now()
    if not fullscreen:
        return "no tearing: KWin did not make the test's window fullscreen"
    if not activated:
        return "no tearing: the test's window is not the active one, and KWin tears only for the active window"
    return None if torn else f"no tearing: the window is fullscreen and active, and still no picture came without the VSYNC flag in {seconds:.0f} s"


def tearing_pictures(pictures: list[tuple[float, int | None]], begin: float, end: float) -> int | None:
    """How many pictures between begin and end were shown with tearing. None: the file does not say (it has no flags)."""
    inside = [kind for t, kind in pictures if begin < t < end]
    return None if inside and all(kind is None for kind in inside) else sum(kind is not None and not kind & VSYNC for kind in inside)


def stillness(shown: list[float], begin: float, end: float) -> dict:
    """How long the picture stood still between begin and end. The time before the first and after the last picture counts too."""
    inside = [t for t in shown if begin < t < end]
    gaps = [b - a for a, b in zip([begin, *inside], [*inside, end])]
    long = [g for g in gaps if g > GAP]
    return {"longest_still_s": round(max(gaps), 3), "still_s": round(sum(long), 3), "still_over_1s": sum(g > 1 for g in gaps),
            "pictures_per_s": round(len(inside) / (end - begin), 2)}


def load_speed(path: Path) -> dict:
    """The filling program's own speed while it holds the most memory: what the setting costs the game."""
    rows = [tuple(map(float, x.split(","))) for x in _lines(path) if x and not x.startswith("#")]
    if not rows:
        return {"load_mib": 0, "load_frames_per_s": None}
    top = max(m for _, m in rows)
    held = [t for t, m in rows if m == top]
    return {"load_mib": int(top), "load_frames_per_s": round((len(held) - 1) / (held[-1] - held[0]), 2) if len(held) > 1 else None}


def order(runs: int, only: str | None = None) -> str:
    return only * runs if only else "".join("AB" if i % 2 == 0 else "BA" for i in range(runs))


# ------------------------------------------------------------------------------------------------ the run
def count_messages(since: float, until: float) -> dict:
    """How many lines of each kind the journal has. The lines are not kept: a journal holds private things."""
    out = {}
    for name, (match, text) in MESSAGES.items():
        r = subprocess.run(["journalctl", "-q", "-o", "cat", f"--since=@{since:.0f}", f"--until=@{until + 1:.0f}", *match],
                           capture_output=True, text=True, errors="replace", timeout=60)
        out[name] = sum(text in line for line in r.stdout.splitlines()) if r.returncode == 0 else None
    return out


def scope(name: str, *command: str) -> list[str]:
    return ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--slice=app.slice", f"--unit={name}", "-p", f"MemoryMax={PROGRAM_CAP}",
            "-p", "MemorySwapMax=0", "--", sys.executable, "-m", *command]


def end_programs(children: list) -> None:
    for c in children:
        if c.poll() is None:
            c.terminate()
    for c in children:
        for last in (False, True):
            try:
                c.wait(10)
                break
            except subprocess.TimeoutExpired:
                if last:
                    raise CannotRun(f"program {c.pid} of this test did not end after SIGKILL; it may still hold the card's memory") from None
                c.kill()


def turn(pc: Pc, n: int, arm: str, folder: Path, seconds: float, mib: int, tearing: bool = False) -> dict:
    pc.set_low(pc.session, pc.capacity if arm == "B" else 0)
    name, shown, load = f"tgos-vramfull-{os.getpid()}-{n}", folder / "shown.csv", folder / "load.csv"
    group, window = pc.app / f"{name}.scope", pc.app / f"{name}-window.scope"
    folder.mkdir()
    env = {**os.environ, "PYTHONPATH": str(BENCH), "PYTHONDONTWRITEBYTECODE": "1"}
    began, children, samples, stopped = time.time(), [], [], None
    try:
        with open(folder / "programs.txt", "w") as out:
            children.append(subprocess.Popen(scope(name + "-window", "tgosbench.wlframes", str(shown), "--seconds", str(seconds + 60), *(("--fullscreen", "--tearing") if tearing else ())),
                                             env=env, stdout=out, stderr=out))
            if not comes_true(lambda: pc.capped(window)):
                raise CannotRun(NOT_OFFERED if tearing and children[0].poll() == 3 else "the window's program did not start, or the limit on its memory is not in force (memory.max); see programs.txt")
            if not comes_true(lambda: read_shown(shown)[0]):
                raise CannotRun(NOT_OFFERED if tearing and children[0].poll() == 3 else "the pictures of the test's window are not shown: the screen is off or locked, or the window is hidden")
            if tearing:
                start = time.monotonic()
                stopped = no_tearing(shown)
                end = time.monotonic()
                if stopped:
                    raise Void
            pause(2)
            start = time.monotonic()
            children.append(subprocess.Popen(scope(name, "tgosbench.vkload", "--mib", str(mib), "--seconds", str(seconds), "--log", str(load)), env=env, stdout=out, stderr=out))
            if not comes_true(lambda: pc.capped(group) and pc.low(group) is not None):
                raise CannotRun("the filling program did not start, or the limit on its memory is not in force (memory.max); see programs.txt")
            pc.set_low(group, pc.capacity)                                   # what plasma-foreground-booster does for the window with the focus
            while children[1].poll() is None:
                now = time.monotonic()
                samples.append({"t": round(now, 3), **pc.sample(group)})
                last = read_shown(shown)[0][-1:] or [start]
                if Asked.stop:
                    break
                elif children[0].poll() is not None:
                    stopped = "the window's program ended"
                elif now - max(last[0], start) > STILL_LIMIT:
                    stopped = f"the picture stood still for {STILL_LIMIT:.0f} s"
                elif now - start > seconds + TOO_LONG:
                    stopped = "the filling program did not end"
                elif len(samples) % 8 == 0 and pc.wine():
                    stopped = "Wine or Proton was started"
                if stopped:
                    break
                time.sleep(0.25)
            end = time.monotonic()
            if Asked.stop:
                stopped = "somebody ended the test"
    except Void:
        pass                                                                  # the card was not filled
    finally:
        end_programs(children)
    with open(folder / "samples.jsonl", "w") as f:
        f.writelines(json.dumps(s) + "\n" for s in samples)
    top = max((s["vram"] or 0 for s in samples), default=0)
    kwin = [s["kwin"] for s in samples if s["kwin"] is not None]
    pictures, head = read_pictures(shown)
    r = {"arm": arm, "stopped": stopped, "stood_still": bool(stopped and stopped.startswith("the picture")), "load_ended_well": len(children) > 1 and children[1].returncode == 0, "vram_top_share": round(top / pc.capacity, 4),
         "gtt_top_mib": max((s["gtt"] or 0 for s in samples), default=0) >> 20, "kwin_first_mib": kwin[0] >> 20 if kwin else None, "kwin_least_mib": min(kwin) >> 20 if kwin else None,
         **stillness(read_shown(shown)[0], start, end), **load_speed(load), "tearing_pictures": tearing_pictures(pictures, start, end),
         "window_activated": bool(head["activated"]) if "activated" in head else None, **count_messages(began, time.time())}
    (folder / "result.json").write_text(json.dumps(r, indent=1) + "\n")
    return r


def run(pc: Pc, out: Path, runs: int, seconds: float, over_mib: int, tearing: bool = False, only: str | None = None) -> int:
    if p := pc.problems(over_mib):
        raise CannotRun(" ".join(p))
    if pc.low_is(pc.session, pc.capacity):
        raise CannotRun("session.slice has the whole card already, which is setting B. Did an earlier run end without putting it back? Then restart the PC first, or: "
                        f"echo '{pc.low_line(0)}' > {pc.session / 'dmem.low'}")
    out.mkdir(parents=True)
    before = pc.low(pc.session)
    mib = (pc.capacity >> 20) + over_mib
    (out / "setup.json").write_text(json.dumps({"made": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "kernel": os.uname().release, "capacity": pc.capacity,
                                                "session_low_before": before, "load_mib": mib, "seconds": seconds, "runs": runs, "order": order(runs, only), "tearing": tearing},
                                               indent=1) + "\n")
    guard = subprocess.Popen([sys.executable, "-I", "-c", GUARD, str(pc.session / "dmem.low"), pc.low_line(before)], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    if guard.stdout.readline() != b"ready\n":
        raise CannotRun("the program that puts the setting back at the end did not start")
    guard.wait()                                                              # its first half; the second one stays
    try:
        for n, arm in enumerate(order(runs, only)):
            if n and (p := pc.problems(over_mib)):
                print("The test stops here. " + " ".join(p), flush=True)
                break
            r = turn(pc, n, arm, out / f"{n:02d}-{arm}", seconds, mib, tearing)
            print(f"{n + 1}/{len(order(runs, only))} {arm}: longest still {r['longest_still_s']} s, pin failures {r['pin_failed']}, KWin's memory {r['kwin_first_mib']} -> {r['kwin_least_mib']} MiB"
                  + (f", stopped: {r['stopped']}" if r["stopped"] else ""), flush=True)
            if r["xwayland_ended"]:
                print("Xwayland ended, and every X11 program with it. The test stops here.", flush=True)
                break
            if r["stopped"] and not r["stood_still"]:
                print("The test stops here.", flush=True)
                break
            pause(5)
            if Asked.stop:
                break
    finally:
        put_back(pc, before, guard)
    print(report(out))
    return 130 if Asked.stop else 0 if any(counts(r, "still_s") for _, r in results(out)) else 1


def put_back(pc: Pc, before: int, guard: subprocess.Popen) -> None:
    """The old setting, written by this program and once more by the guard, then read back. Says so if it is not there."""
    try:
        pc.set_low(pc.session, before)
    except (OSError, CannotRun):
        pass                                                                  # the guard tries too, and the reading below decides
    guard.stdin.close()
    guard.stdout.read()                                                       # until the guard has ended
    if not pc.low_is(pc.session, before):
        raise CannotRun(f"the old setting could NOT be put back: dmem.low of session.slice is {pc.low(pc.session)}, it was {before}. It is gone after a restart of the PC, or with: "
                        f"echo '{pc.low_line(before)}' > {pc.session / 'dmem.low'}")
    print(f"dmem.low of session.slice is {before} again, as before.", flush=True)


# ------------------------------------------------------------------------------------------------ the report
METRICS = ("longest_still_s", "still_s", "still_over_1s", "pictures_per_s", "pin_failed", "commands_refused", "commit_failed", "xwayland_ended", "kwin_least_mib",
           "load_frames_per_s", "vram_top_share")
LATER = ("commit_invalid", "commit_nomem", "tearing_pictures", "window_activated")        # a folder written before these were recorded gets no rows for them


def counts(r: dict, name: str) -> bool:
    """May this number of this turn be compared? Only from a turn that ran to its end; the longest standstill also when it was what ended the turn (it is then at least so long)."""
    return bool(r["load_ended_well"] and not r["stopped"] or r["stood_still"] and name == "longest_still_s")


def results(folder: Path) -> list[tuple[int, dict]]:
    return [(int(p.parent.name[:2]) + 1, json.loads(p.read_text())) for p in sorted(folder.glob("[0-9][0-9]-[AB]/result.json"))]


def report(folder: Path) -> str:
    turns = results(folder)
    a, b = ([r for _, r in turns if r["arm"] == x] for x in "AB")
    L = [f"{len(a)} turns A (desktop not protected), {len(b)} turns B (desktop protected).", "", "| Per turn | A | B | p (permutation test, two-sided) |", "|---|---|---|---|"]
    for name in (*METRICS, *(x for x in LATER if any(x in r for _, r in turns))):
        cells = [", ".join(f"{r.get(name)}{'' if counts(r, name) else '*'}" for r in g) for g in (a, b)]
        xa, xb = ([r[name] for r in g if r.get(name) is not None and counts(r, name)] for g in (a, b))
        L.append(f"| {name} | {cells[0]} | {cells[1]} | {f'{abtest.perm_p(xa, xb):.3g}' if len(xa) > 1 and len(xb) > 1 else 'too few'} |")
    notes = []
    for i, r in turns:
        if r["stopped"]:
            notes.append(f"turn {i} was stopped: {r['stopped']}")
        elif not r["load_ended_well"]:
            notes.append(f"turn {i}: the filling program failed (see its programs.txt)")
        if r["xwayland_ended"]:
            notes.append(f"turn {i}: Xwayland ended, and every X11 program with it")
        if r["vram_top_share"] < 0.95:
            notes.append(f"turn {i}: the card was never full ({r['vram_top_share']:.0%})")
    if any(not counts(r, "still_s") for _, r in turns):
        L += ["", "\\* This turn did not run to its end. The number is shown and not compared."]
    refused = [r["pin_failed"] for _, r in turns]
    if None in refused:
        L += ["", "**The kernel's log could not be read in every turn, so it is not known whether a picture was refused.**"]
    elif refused and not any(refused):
        L += ["", "**No picture was refused in any turn. The fault of KI-82 did not happen here, so this run does not say whether the setting helps against it.**"]
    return "\n".join(L + (["", "Notes: " + "; ".join(notes) + "."] if notes else [])) + "\n"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Does the picture stand still when the card's memory is full? Compares two settings.")
    sub = ap.add_subparsers(dest="what", required=True)
    sub.add_parser("check")
    r = sub.add_parser("run")
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--runs", type=int, default=5, help="turns of each setting")
    r.add_argument("--seconds", type=float, default=25, help="of filling per turn")
    r.add_argument("--over-mib", type=int, default=512, help="how much more than the card holds the program asks for")
    r.add_argument("--tearing", action="store_true", help="the test's window is fullscreen and asks KWin for tearing; a turn in which KWin does not tear is void")
    r.add_argument("--only", choices=("A", "B"), help="turns of this one setting, --runs of them")
    sub.add_parser("report").add_argument("folder", type=Path)
    a = ap.parse_args(argv)
    if a.what == "report":
        print(report(a.folder))
        return 0
    pc = Pc()
    try:
        if a.what == "check":
            p = pc.problems()
            if pc.card:
                print(json.dumps({"region": pc.region, "capacity": pc.capacity, "session.slice dmem.low": pc.low(pc.session), "app.slice dmem.low": pc.low(pc.app), **pc.sample()}, indent=1))
            print("\n".join(p) or "A run could start.")
            return 1 if p else 0
        if a.runs < 1 or a.seconds < 6 or not 0 <= a.over_mib <= 4096:
            raise CannotRun("give at least 1 run, 6 seconds, and 0 to 4096 MiB")
        for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            signal.signal(s, ask_to_stop)
        return run(pc, a.out, a.runs, a.seconds, a.over_mib, a.tearing, a.only)
    except (CannotRun, OSError, subprocess.SubprocessError) as e:
        print(f"vramfull: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
