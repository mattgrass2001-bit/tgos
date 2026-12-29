#!/usr/bin/env python3
"""Do the pictures of a full-screen game reach the screen evenly, does KWin draw them a second time, how long does that wait behind the game, and what else works on the PC meanwhile?

  sudo screenpace.py watch --hz 240 [--fps 120] [--after 15] [--seconds 120] [--note TEXT] [--out RESULT.json]    a real game on a graphics card of AMD's: only listens, for as long as it is told
  screenpace.py again RESULT.trace.gz [--hz 240] [--fps 120]                                  the same recording, worked out once more
  screenpace.py beside [--seconds 120] [--rounds 5] [--pace 0.0166] [--out RESULT.json]       a window that fills the screen (tgosbench/wlframes.py), and what works beside it
  screenpace.py compare BEFORE.json AFTER.json                                            two results of the same kind side by side

`watch` runs as root beside a game that somebody plays. It starts nothing, changes nothing in the game and draws nothing. It switches on trace events of the kernel and switches them off again:
drm_vblank_event_delivered comes for each flip, that is each time the screen took over what KWin gave it, with the number of the refresh; the scheduler's drm_sched_job_queue, _run and _done say for each
piece of work when a program handed it in, when the card's queue took it and when it was done. A picture that KWin hands on as it is costs no work on the card. One that KWin draws again does.
What the kernel said is only written down during the game, packed, beside the result (RESULT.trace.gz), and worked out afterward. That file names the programs that used the card: it is for this PC.
A flip is not always a new picture of the game: a mouse pointer that moves, a message or a window behind the game bring flips of their own. --fps, the game's own frame rate, tells them apart.
Whoever uses the trace already is left alone: then it ends with a message.
`beside` runs in the person's session, as the person. It says nothing about a graphics card, HDR or a variable refresh rate: the window's pictures come from the processor.
docs/game-performance-measurement.md, section 9. Standard library only. Exit codes: 0 measured, 1 could not measure (also when the kernel lost events), 2 wrong use.
"""
from __future__ import annotations

import argparse
import gzip
import json
import os
import re
import signal
import statistics
import subprocess
import sys
import tempfile
import time
from array import array
from collections import Counter
from itertools import accumulate, chain
from pathlib import Path

FORMAT = "tgos-screenpace/4"
CGROUP, TRACE = Path("/sys/fs/cgroup"), Path("/sys/kernel/tracing")
EVENTS = "drm/drm_vblank_event_delivered", "gpu_scheduler/drm_sched_job_queue", "gpu_scheduler/drm_sched_job_run", "gpu_scheduler/drm_sched_job_done"
MORE = ("drm/drm_vblank_event", "amdgpu_dm/amdgpu_dm_atomic_commit_tail_begin", "amdgpu_dm/amdgpu_dm_atomic_commit_tail_finish", "amdgpu/amdgpu_bo_move", "gpu_scheduler/drm_sched_job_unschedulable",
        "compaction/mm_compaction_begin", "compaction/mm_compaction_end", "vmscan/mm_vmscan_direct_reclaim_begin", "vmscan/mm_vmscan_direct_reclaim_end")
"""Only written down, for whoever has a question later that the lines of the result don't answer, so that nobody has to play again. A kernel without one of them records the others."""
ENDS = signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT, signal.SIGINT
NOT_WHOLE = "not at whole refreshes (adaptive sync or tearing)"


class Cannot(RuntimeError):
    """It could not be measured, and why."""


def evenness(shown: list[tuple[float, int | None]], hz: float = 0) -> dict:
    """Of the flips, each with its moment in seconds and the number of the refresh it came with (None: not known): how even they are. HZ is the screen's highest rate.

    A screen with a fixed rate shows a picture for whole refreshes only. A game with an even 200 pictures a second on a screen with 240 therefore has some that stay for one refresh and some for two: that is even.
    `uneven` counts the changes from one picture to the next that no even rate has: two refreshes or more. Where pictures don't come at whole refreshes (adaptive sync, tearing), their moments are rounded to
    refreshes first, so that the same game has about the same number in both cases.
    `stops` are the pictures that stayed at least twice as long as the ones around them, and by more than one refresh.
    `pace_changes` sees what these two can't, a frame rate that falls for a moment: it compares each fifth of a second with the next one. The same number of pictures takes the same time in both, up to one
    refresh, with any even rate. It counts when they differ by more than two refreshes and a tenth, and pace_change_p99 says by how much the time differs in the worst hundredth."""
    gaps = [1000 * (b[0] - a[0]) for a, b in zip(shown, shown[1:])]
    if len(gaps) < 100:
        raise Cannot(f"only {len(shown)} pictures reached the screen in this time")
    steps = [0 if a[1] is None or b[1] is None else max(0, b[1] - a[1]) for a, b in zip(shown, shown[1:])]    # 0: not known; the same number twice, or a counter that began again
    ordered, result, beware = sorted(gaps), {"pictures": len(shown), "per_second": round(1000 * len(gaps) / sum(gaps), 1)}, ""
    usual = statistics.median(gaps)
    whole = [(g, n) for g, n in zip(gaps, steps) if n]
    step = sum(g for g, _ in whole) / sum(n for _, n in whole) if len(whole) >= 0.95 * len(gaps) else 0       # one refresh in ms, if the rate is fixed
    fits = lambda some: sum(abs(g - n * step) < step / 4 for g, n in some) / max(1, len(some))
    if step and fits(whole) < 0.95:
        step = 0
    if step and hz and abs(step * hz - 1000) > 20:
        several = [(g, n) for g, n in whole if n > 1]
        if len(several) >= 5 and fits(several) >= 0.9:                       # pictures of one and of two refreshes that both fit. With adaptive sync a picture that is late looks the same: the screen shows the old one again
            beware = f"the pictures fit a screen with {1000 / step:.0f} Hz, not {hz:g}: either adaptive sync is on, or --hz is wrong. If it is wrong, work the recording out again with --hz {1000 / step:.0f}"
        step = 0                                                             # else each picture is one refresh, however long: the screen waits for the game
    if step:
        unit = step
        long = [n if n and abs(g - n * step) < step / 2 else g / step for g, n in zip(gaps, steps)]
        many = Counter(min(n, 9) for _, n in whole)
        result |= {"refresh_hz": round(1000 / step, 1), "refreshes_each": ", ".join(f"{n}{'+' if n == 9 else ''}: {100 * c / len(whole):.1f}%" for n, c in sorted(many.items()))}
        stays = long
    else:
        unit = 1000 / hz if hz else max(at(ordered, 0.01), 0.001)
        long = [g / unit for g in gaps]
        if whole:
            result["refresh_hz"] = NOT_WHOLE
        moments = [round(1000 * (t - shown[0][0]) / unit) for t, _ in shown]
        stays = [b - a for a, b in zip(moments, moments[1:])]
    uneven = sum(abs(b - a) > 1.5 for a, b in zip(stays, stays[1:]))
    stops = []
    for n, now in enumerate(long):
        around = statistics.median(long[max(0, n - 10):n] + long[n + 1:n + 11])
        if now > 2 * around - 0.5 and now > around + 1.5:
            stops.append(n)
    until = [0.0, *accumulate(long)]
    run = max(4, round(200 * len(gaps) / sum(gaps)))                         # the pictures of a fifth of a second
    pairs = [(until[n + run] - until[n], until[n + 2 * run] - until[n + run]) for n in range(len(until) - 2 * run)]
    differ = sorted(abs(b - a) / min(a, b) for a, b in pairs)
    changes = sum(abs(b - a) > max(2.5, min(a, b) / 10) for a, b in pairs)
    return {"beware": beware} | result | {"median_ms": round(usual, 2), "p95_ms": at(ordered, 0.95), "p99_ms": at(ordered, 0.99), "p999_ms": at(ordered, 0.999), "worst_ms": at(ordered, 1),
                     "stops": len(stops), "stops_in_1000": round(1000 * len(stops) / len(gaps), 2), "uneven_in_1000": round(1000 * uneven / len(gaps), 2),
                     "pace_changes_in_1000": round(1000 * changes / max(1, len(pairs)), 2), "pace_change_p99_percent": round(100 * at(differ, 0.99, 4), 1) if differ else 0.0,
                     "stops_at_s": ", ".join(f"{shown[n][0] - shown[0][0]:.1f} ({gaps[n]:.0f} ms)" for n in stops[:20]) + (", ..." if len(stops) > 20 else "")}


def at(values: list[float], share: float, digits: int = 2) -> float:
    """Of sorted values the one below which this share of them lies."""
    return round(values[min(len(values) - 1, int(share * len(values)))], digits)


# --- what works on the PC ----------------------------------------------------------------------------------------------------------------------------------

def used(root: Path = CGROUP) -> dict[str, int]:
    """The processor time of each control group so far in microseconds, with that of the groups in it."""
    found = {}
    for file in root.rglob("cpu.stat"):
        try:
            found["/" + "/".join(file.parent.relative_to(root).parts)] = int(file.read_text().split(None, 2)[1])
        except (OSError, ValueError, IndexError):
            continue                                                         # ended meanwhile
    return found


def worked(before: dict[str, int], after: dict[str, int], seconds: float) -> dict[str, float]:
    """What each group itself used between the two, in per mille of one processor. What was used in a group that ended since is only in the group above it, and stands there."""
    own = {name: total - before.get(name, 0) for name, total in after.items()}
    for name in after:
        above = name.rpartition("/")[0] or "/"
        if name != "/" and above in own:
            own[above] -= after[name] - before.get(name, 0)
    units: dict[str, float] = {}
    for name, us in own.items():                                             # numbers in names differ at each start
        short = re.sub(r"\d+", "N", name.rpartition("/")[2] or "/")
        units[short] = units.get(short, 0) + us / seconds / 1000
    return {name: round(share, 2) for name, share in sorted(units.items(), key=lambda x: -x[1]) if share >= 0.01}


def of_systemd(names: str) -> dict[str, tuple[str, int, int]]:
    """Of each service and scope with such a name, also one that has ended: which start of it this was, the processor time of that start in ns, and how often systemd started it again after a failure.
    The groups above lose what ended between two looks."""
    found = {}
    for manager in [], ["--user"]:
        said = subprocess.run(["systemctl", *manager, "show", "--all", names, "-p", "Id,InvocationID,CPUUsageNSec,NRestarts"], capture_output=True, text=True)
        if said.returncode:
            raise Cannot(f"systemd does not say what its units used: {said.stderr.strip()}")
        for block in said.stdout.split("\n\n"):
            unit = dict(x.split("=", 1) for x in block.splitlines() if "=" in x)
            if unit.get("Id", "").endswith((".service", ".scope")) and unit.get("CPUUsageNSec", "").isdigit():
                found[unit["Id"]] = unit.get("InvocationID", ""), int(unit["CPUUsageNSec"]), int(unit.get("NRestarts") or 0)
    if not found:
        raise Cannot(f"systemd knows no service with a name like {names}")
    return found


def ours(looks: list[dict[str, tuple[str, int, int]]], seconds: float) -> dict:
    """Of the units over these looks: the processor time in per mille of one processor, how often each was seen to start, and how often systemd started one again after a failure.
    systemd keeps the time of the last start only, so what a unit used between the last look at one start and its end is missing; with looks every few seconds that is little."""
    ns, starts = Counter(), Counter()
    for before, after in zip(looks, looks[1:]):
        for unit, (start, so_far, _) in after.items():
            then = before.get(unit, ("", 0, 0))
            ns[unit] += so_far - (then[1] if then[0] == start else 0)
            starts[unit] += then[0] != start
    again = {unit: n - looks[0].get(unit, ("", 0, 0))[2] for unit, (_, _, n) in looks[-1].items()}
    return {"asked": {unit: round(x / seconds / 1e6, 2) for unit, x in ns.items() if x}, "starts": {unit: n for unit, n in starts.items() if n}, "restarts": {unit: n for unit, n in again.items() if n > 0}}


def counted(proc: Path = Path("/proc")) -> dict[str, int]:
    """Programs started, switches between programs, how often a program had to wait until the kernel found memory or had put memory in order, and how long programs waited, all since the start of the PC."""
    stat, memory = (dict(line.split(None, 1) for line in (proc / name).read_text().splitlines()) for name in ("stat", "vmstat"))
    found = {"programs_started": int(stat["processes"]), "switches": int(stat["ctxt"]), "memory_stalls": sum(int(n) for name, n in memory.items() if name.startswith("allocstall")), "compactions": int(memory.get("compact_stall", 0))}
    for what in "cpu", "memory", "io":
        pressure = proc / "pressure" / what
        found[f"waited_for_{what}_ms"] = int(pressure.read_text().split("total=")[1].split()[0]) // 1000 if pressure.exists() else 0
    return found


def processor(proc: Path = Path("/proc")) -> dict[tuple[int, int], tuple[str, int]]:
    """The processor time of each program so far, in hundredths of a second. A program is its number and the moment it began: its name can change, and the kernel's workers carry the name of what they did last."""
    found = {}
    for file in proc.glob("[0-9]*/stat"):
        try:
            name, _, rest = file.read_text(errors="replace").partition("(")[2].rpartition(")")
        except OSError:
            continue
        rest = rest.split()
        found[int(file.parent.name), int(rest[19])] = "the kernel's workers" if name.startswith("kworker/") else re.sub(r"\d+", "N", name), sum(int(x) for x in rest[11:13])
    return found


def busiest(before: dict[tuple[int, int], tuple[str, int]], after: dict[tuple[int, int], tuple[str, int]], seconds: float) -> str:
    """The programs that used the processors most in this time, in percent of one processor."""
    many = Counter()
    for which, (name, ticks) in after.items():
        many[name] += ticks - before.get(which, (name, 0))[1]
    return ", ".join(f"{name} {100 * ticks / os.sysconf('SC_CLK_TCK') / seconds:.1f}%" for name, ticks in many.most_common(8) if ticks > 0)


# --- beside: a window that fills the screen, and what else works -------------------------------------------------------------------------------------------

def pictures(file: Path) -> tuple[list[float], list[tuple[float, dict[str, str]]], dict[str, str]]:
    """The moments in the file of tgosbench/wlframes.py, what became of the window and when, and the last line."""
    lines = file.read_text().splitlines()
    words = [dict(w.partition("=")[::2] for w in x.split()[1:]) for x in lines if x.startswith("#")]
    return [float(x.split(",")[0]) for x in lines if x and x[0] != "#"], [(float(w["t"]), w) for w in words if "t" in w], words[-1] if words else {}


def beside(a) -> dict:
    rounds = []
    fills = lambda state: (state.get("fullscreen"), state.get("activated")) == ("1", "1")
    with tempfile.TemporaryDirectory(prefix="screenpace-") as folder:
        for n in range(a.rounds):
            out = Path(folder) / f"{n}.csv"
            window = subprocess.Popen([sys.executable, "-m", "tgosbench.wlframes", str(out), "--seconds", str(a.seconds + 6), "--fullscreen", "--pace", str(a.pace)],
                                      cwd=Path(__file__).resolve().parent, stdout=subprocess.DEVNULL)
            time.sleep(4)                                                    # the desktop's own movement when a window fills the screen
            units, looks, counts, begun = used(), [of_systemd(a.units)], counted(), time.monotonic()
            while (left := begun + a.seconds - time.monotonic()) > 0:
                time.sleep(min(left, 10))
                looks.append(of_systemd(a.units))
            ended, later, units = time.monotonic(), counted(), (units, used())
            try:
                if window.wait(30):
                    raise Cannot("the window ended with an error")
            except subprocess.TimeoutExpired:
                raise Cannot("the window did not end") from None
            shown, states, last = pictures(out)
            meanwhile = [s for t, s in states if t < begun][-1:] + [s for t, s in states if begun <= t <= ended] + [last]
            if not all(map(fills, meanwhile)) or last.get("closed") != "0":
                raise Cannot("the window did not fill the screen all the time")
            even = evenness([(t, None) for t in shown if begun <= t <= ended], a.hz)
            del even["beware"]
            rounds.append(even | {"dropped": int(last["dropped"])} | {k: later[k] - counts[k] for k in counts} | {"units": worked(*units, ended - begun)} | ours(looks, ended - begun))
            print(json.dumps({k: v for k, v in rounds[-1].items() if k != "units"}), flush=True)
    return {"format": FORMAT, "kind": "beside", "seconds": a.seconds, "pace": a.pace, "rounds": rounds}


# --- watch: a real game ------------------------------------------------------------------------------------------------------------------------------------

def clients(proc: Path = Path("/proc")) -> dict[int, str]:
    """The program behind each client of a graphics card."""
    found: dict[int, str] = {}
    for folder in proc.glob("[0-9]*/fdinfo"):
        try:
            name = (folder.parent / "comm").read_text(errors="replace").strip()    # the kernel cuts a long name, also in the middle of a letter
            files = list(folder.iterdir())
        except OSError:
            continue
        for file in files:
            try:
                client = re.search(r"^drm-client-id:\s*(\d+)", file.read_text(errors="replace"), re.M)
            except OSError:
                continue
            if client:
                found[int(client[1])] = name
    return found


def kept_by_kwin(proc: Path = Path("/proc"), cards: Path = Path("/sys/class/drm")) -> dict[str, float]:
    """What can grow while somebody is signed in: how long KWin has run (as long as the person is signed in), the memory of the card that it holds, its open files, and the memory of the card that is in use."""
    found = []
    for folder in proc.glob("[0-9]*"):
        try:
            if not (folder / "comm").read_text(errors="replace").startswith("kwin_wayland"):
                continue
            began = int((folder / "stat").read_text(errors="replace").rpartition(")")[2].split()[19]) / os.sysconf("SC_CLK_TCK")
            files = list((folder / "fdinfo").iterdir())
        except OSError:
            continue
        holds = {}                                                           # a client has several files, and each says the same
        for file in files:
            try:
                said = file.read_text(errors="replace")
            except OSError:
                continue
            if (client := re.search(r"^drm-client-id:\s*(\d+)", said, re.M)) and (memory := re.search(r"^drm-memory-vram:\s*(\d+) KiB", said, re.M)):
                holds[client[1]] = int(memory[1])
        if holds:                                                            # not the small program that starts KWin
            found.append((sum(holds.values()), began, len(files)))
    if not found:
        return {}
    memory, began, files = max(found)
    result = {"kwin_has_run_h": round((float((proc / "uptime").read_text().split()[0]) - began) / 3600, 1), "kwin_card_memory_mib": memory // 1024, "kwin_open_files": files}
    if in_use := [int(x.read_text()) for x in cards.glob("card*/device/mem_info_vram_used")]:
        result["card_memory_in_use_mib"] = max(in_use) >> 20
    return result


LINE = re.compile(r"^.*?\s\[\d+\]\s+(?:\S+\s+)?(\d+\.\d+): (\w+): (.*)$")
FLIP, JOB, DONE = re.compile(r"file=(\S+), crtc=(\d+), seq=(\d+)"), re.compile(r"dev=(\S+), fence=(\d+:\d+), ring=(\S+),.*client_id:(\d+)"), re.compile(r"fence=(\d+:\d+)")
ONE_DRAWING = 0.002            # KWin gives the card its work for a picture in pieces, one right after the other; the next picture comes 4.17 ms later at 240 Hz
KERNELS = 1 << 63              # client numbers from here on are the kernel's own (amdgpu_job.h: they count down from 2^64 - 1)


def read(lines, kwin: set[int]) -> dict:
    """The trace: the flips of each screen; of each piece of KWin's drawing the card, when it was handed in, when the card began with it and when it was done; how long each client's pieces took in the queue
    that draws; how long each card's queue that draws was busy; how much work each client gave; the events that the kernel had no room for.

    The queue that draws takes one piece after the other, in the order in which they came to it. So the card begins with a piece when it came to the queue (_run) or when the one before it was done, whichever is later.
    The first piece of each queue, and those that were handed in before the recording, only say when the next one could begin."""
    screens, waiting, last, work, took, busy, given, lost = {}, {}, {}, [], {}, Counter(), Counter(), 0
    for line in lines:
        if m := re.search(r"\[LOST (\d+) EVENTS\]", line):
            lost += int(m[1])
            continue
        if not (m := LINE.match(line)):
            continue
        t, event, rest = float(m[1]), m[2], m[3]
        if event == "drm_vblank_event_delivered" and (m := FLIP.search(rest)):
            screens.setdefault((m[1], int(m[2])), []).append((t, int(m[3])))
        elif event == "drm_sched_job_queue" and (m := JOB.search(rest)):
            given[int(m[4])] += 1
            if m[3].startswith("gfx"):
                waiting[m[2]] = [(m[1], m[3]), int(m[4]), t, t]
        elif event == "drm_sched_job_run" and (m := JOB.search(rest)) and m[3].startswith("gfx"):
            waiting.setdefault(m[2], [(m[1], m[3]), int(m[4]), None, t])[3] = t
        elif event == "drm_sched_job_done" and (m := DONE.search(rest)) and m[1] in waiting:
            queue, client, queued, came = waiting.pop(m[1])
            before, last[queue] = last.get(queue), t
            if before is None or queued is None:
                continue
            begun = min(t, max(came, before))
            busy[queue] += t - begun
            took.setdefault(client, array("d")).append(1000 * (t - begun))
            if client in kwin:
                work.append((queue[0], queued, begun, t))
    return {"screens": screens, "work": work, "took": took, "busy": busy, "given": given, "lost": lost}


def drawings(work: list[tuple[str, float, float, float]]) -> list[tuple[float, float, float]]:
    """KWin's pieces of work, put together to pictures: when the first piece was handed in, when the last one was done, and how long the card worked on them. The rest of the time they waited."""
    found: list[list[float]] = []
    last = float("-inf")
    for _, queued, begun, done in sorted(work, key=lambda x: x[1]):
        if queued - last > ONE_DRAWING:
            found.append([queued, done, done - begun])
        else:
            found[-1][1:] = max(found[-1][1], done), found[-1][2] + done - begun
        last = queued
    return [(a, b, c) for a, b, c in found]


def judged(found: dict, hz: float = 0, fps: float = 0, names: dict[int, str] | None = None) -> dict:
    """The screen with the most flips, KWin's part in them, and the program that drew most."""
    if not found["screens"]:
        raise Cannot("no picture reached a screen in this time")
    called = lambda client: ("the kernel" if client >= KERNELS else (names or {}).get(client, f"client {client}, a program that has ended"))
    shown = sorted(max(found["screens"].values(), key=len))
    result = evenness(shown, hz)
    beware, seconds = [result.pop("beware")], shown[-1][0] - shown[0][0]
    screens = sum(len(x) > 0.02 * len(shown) for x in found["screens"].values())
    drawn, cards = drawings(found["work"]), len({card for card, *_ in found["work"]})
    a_second, share = len(drawn) / seconds, len(drawn) / len(shown)
    if found["lost"]:
        says = "cannot tell: events were lost"
    elif screens > 1:
        says = f"cannot tell: {screens} screens changed"
    elif cards > 1:
        says = f"cannot tell: KWin worked on {cards} cards"
    elif fps and result["per_second"] > 1.1 * fps:
        says = "cannot tell: not every flip was a picture of the game"
        beware.append(f"the screen changed {result['per_second']:.0f} times a second, and --fps says that the game drew {fps:g} pictures. Either a pointer moved or something lay over the game, and then the lines below are not about "
                      "the game alone; or --fps is too low: then work the recording out again with the right one, or with --fps 0")
    elif a_second < max(2, 0.05 * result["per_second"]):
        says = "no"                                                          # now and then something small, such as a clock
    elif share > 1.5:
        says = "cannot tell: KWin draws more often than the screen changes"  # a recording or a shared screen
    else:
        says = "yes" if share >= 0.9 else "partly"
    if fps and result["per_second"] < 0.95 * fps:
        beware.append(f"the screen showed {result['per_second']:.0f} pictures a second, and --fps says that the game drew {fps:g}: the rest never reached the screen, or the game did not hold its rate")
    result |= {"flips_for_s": round(seconds, 1), "drawn_by_kwin": says, "kwin_draws_per_second": round(a_second, 1), "lost_events": found["lost"]}
    if says != "no" and len(drawn) >= 10:
        result["drawn_but_not_shown_percent"] = round(max(0, 100 - 100 / share), 1)
        for what, ms in ("", [b - a for a, b, _ in drawn]), ("waited_", [b - a - c for a, b, c in drawn]), ("drew_", [c for *_, c in drawn]):
            ms = sorted(1000 * x for x in ms)
            result |= {f"kwin_{what}median_ms": round(statistics.median(ms), 2), f"kwin_{what}p99_ms": at(ms, 0.99), f"kwin_{what}worst_ms": at(ms, 1)}
    who, pieces = Counter(), {}
    for client, ms in found["took"].items():
        name = called(client)
        who[name] += sum(ms)
        pieces.setdefault(name, array("d")).extend(ms)
    if game := next((name for name, _ in who.most_common() if not name.startswith(("kwin_wayland", "the kernel"))), None):
        ms = sorted(pieces[game])
        result |= {"most_drawn_by": game, "its_pieces_per_flip": round(len(ms) / len(shown), 2), "its_piece_median_ms": round(statistics.median(ms), 2), "its_piece_p99_ms": at(ms, 0.99), "its_piece_worst_ms": at(ms, 1)}
    if found["busy"]:
        result["card_draws_percent"] = round(100 * max(found["busy"].values()) / seconds, 1)
    given = Counter()
    for client, n in found["given"].items():
        given[re.sub("^client .*, ", "", called(client))] += n
    return {"beware": "; ".join(x for x in beware if x)} | result | {"work_for_the_card": ", ".join(f"{name} {n}" for name, n in given.most_common(5))}


class Listening:
    """The kernel's trace with these events, and then everything as it was."""

    def __init__(self, trace: Path = TRACE):
        self.trace, self.clock, self.pipe, self.stopped = trace, None, None, False
        self.events = [*EVENTS, *(e for e in MORE if (trace / "events" / e / "enable").exists())]

    def __enter__(self):
        t = self.trace
        if missing := [e for e in EVENTS if not (t / "events" / e / "enable").exists()]:
            raise Cannot(f"the kernel has no {', '.join(missing)}")
        if (t / "current_tracer").read_text().strip() != "nop" or (t / "set_event").read_text().strip():
            raise Cannot("something else uses the kernel's trace. If a run of this program was killed (kill -9), a restart of the PC puts it right")
        if (t / "tracing_on").read_text().strip() != "1":
            raise Cannot("somebody switched the kernel's trace off")
        self.clock = re.search(r"\[(\S+)\]", (t / "trace_clock").read_text())[1]
        try:                                                                 # before anything is written: the kernel lets only one program read
            self.pipe = os.open(t / "trace_pipe", os.O_RDONLY | os.O_NONBLOCK)
        except OSError as why:
            raise Cannot(f"something else reads the kernel's trace ({why.strerror})") from None
        try:
            (t / "trace_clock").write_text("mono")                           # this also empties the buffer
            for e in self.events:
                (t / "events" / e / "enable").write_text("1")
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        """A closed terminal sends its signal twice, and the second one must not end this in the middle."""
        before = {s: signal.signal(s, signal.SIG_IGN) for s in ENDS}
        failed = []
        for file, word in [(self.trace / "events" / e / "enable", "0") for e in self.events] + [(self.trace / "trace_clock", self.clock)]:
            try:
                file.write_text(word)
            except OSError as why:
                failed.append(f"{file}: {why.strerror}")
        os.close(self.pipe)
        for s, then in before.items():
            signal.signal(s, then or signal.SIG_DFL)
        if failed:
            raise Cannot(f"the kernel's trace is not as it was before; a restart of the PC puts it right: {'; '.join(failed)}")

    def write_down(self, seconds: float, file) -> float:
        """What the kernel says goes to FILE as it is, and once a second what is counted. It looks twenty times a second and does not wait for the events: that would wake it with each of them, thousands of times a
        second, beside the game."""
        begun = told = time.monotonic()
        rest = b""                                                           # a line that has come only in part: the counts go between two lines
        while (now := time.monotonic()) < begun + seconds and not self.stopped:
            if now >= told:
                file.write(b"# " + json.dumps({"t": round(now, 3)} | counted()).encode() + b"\n")
                told += 1
            time.sleep(0.05)
            while True:
                try:
                    got = os.read(self.pipe, 1 << 18)
                except BlockingIOError:
                    break
                if not got:
                    break
                whole, end, rest = (rest + got).rpartition(b"\n")
                file.write(whole + end)
        file.write(rest)
        if [(self.trace / x).read_text().strip() for x in ("tracing_on", *(f"events/{e}/enable" for e in EVENTS))] != ["1"] * (1 + len(EVENTS)):
            raise Cannot("somebody switched the kernel's trace off meanwhile")
        return now - begun


def watch(a) -> dict:
    if os.geteuid():
        raise Cannot("the kernel's trace needs root (sudo)")
    names = clients()
    kwin = [n for n, name in names.items() if name.startswith("kwin_wayland")]
    if not kwin:
        raise Cannot("no KWin with a graphics card")
    recording = Path(a.out).with_suffix(".trace.gz") if a.out else None
    if there := [str(x) for x in (recording, a.out and Path(a.out)) if x and x.exists()]:
        raise Cannot(f"{' and '.join(there)}: there already. Choose another name")
    folder = Path(a.out).absolute().parent if a.out else Path("/var/tmp")
    handle, part = tempfile.mkstemp(prefix="screenpace-", suffix=".part", dir=folder)    # before the game: whether something can be written there at all
    try:
        with os.fdopen(handle, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb", compresslevel=1) as file:
            with Listening() as trace, open(os.devnull, "wb") as nowhere:    # and whether the trace can be used
                trace.write_down(0.2, nowhere)
            print(f"screenpace: the recording begins in {a.after:g} seconds and lasts {a.seconds:g}: go to the game", file=sys.stderr, flush=True)
            time.sleep(a.after)
            told = {"format": FORMAT, "note": a.note, "hz": a.hz, "fps": a.fps or 0, "kernel": os.uname().release, "kwin": kwin}
            file.write(b"# " + json.dumps(told).encode() + b"\n")
            counts, programs = counted(), processor()
            with Listening() as trace:
                signal.signal(signal.SIGINT, lambda *_: setattr(trace, "stopped", True))    # Ctrl+C: enough recorded. It stays so until the recording has its name
                listened = trace.write_down(a.seconds, file)
            print("screenpace: the recording has ended\a", file=sys.stderr, flush=True)
            later, kept = counted(), kept_by_kwin()
            told = {"listened_s": round(listened, 1), "names": names | clients(), "programs": busiest(programs, processor(), max(listened, 0.1))} | kept | {k: later[k] - counts[k] for k in counts}
            file.write(b"# " + json.dumps(told).encode() + b"\n")
        if recording:
            os.chmod(part, 0o644)
            os.replace(part, recording)
        signal.signal(signal.SIGINT, signal.default_int_handler)
        try:
            return again(str(recording or part))
        except KeyboardInterrupt:
            raise Cannot(f"stopped. The recording is in {recording}; `screenpace.py again` works it out" if recording else "stopped") from None
    finally:
        Path(part).unlink(missing_ok=True)


def again(path: str, hz: float | None = None, fps: float | None = None) -> dict:
    """What a recording of `watch` says. HZ and FPS: other ones than were told then."""
    told: list[dict] = []

    def events(file):
        for x in file:
            if x.startswith("# {"):
                if "t" not in (line := json.loads(x[2:])):                   # those of each second are for later questions
                    told.append(line)
            else:
                yield x
    try:
        with gzip.open(path, "rt", errors="replace") as file:
            lines = events(file)
            first = next(lines, "")
            if not told or told[0].get("format") != FORMAT:
                raise Cannot(f"{path} is no recording of this program")
            found = read(chain([first], lines), set(told[0]["kwin"]))
    except (EOFError, gzip.BadGzipFile):
        raise Cannot(f"{path} is no whole recording") from None
    if len(told) != 2:
        raise Cannot(f"{path} is no whole recording")
    begin, end = told
    names = {int(n): name for n, name in end.pop("names").items()}
    hz, fps = begin["hz"] if hz is None else hz, begin["fps"] if fps is None else fps
    return {"format": FORMAT, "kind": "watch", "note": begin["note"], "kernel": begin["kernel"], "hz": hz, "fps": fps, "rounds": [judged(found, hz, fps, names) | end]}


# --- what comes out ----------------------------------------------------------------------------------------------------------------------------------------

def middle(result: dict, name: str) -> float | None:
    values = [r[name] for r in result["rounds"] if isinstance(r.get(name), (int, float))]
    return statistics.median(values) if values else None


def by_unit(result: dict) -> dict[str, float]:
    """The median over the rounds. A unit that did not work in a round has 0 there."""
    names = dict.fromkeys(n for r in result["rounds"] for n in r.get("units", {}))
    return {n: statistics.median(r.get("units", {}).get(n, 0.0) for r in result["rounds"]) for n in names}


def side_by_side(*results: dict) -> str:
    entries = dict.fromkeys(n for r in results for x in r["rounds"] for n in x if not isinstance(x[n], dict))
    lines = []
    for n in entries:
        cells = [middle(r, n) if middle(r, n) is not None else r["rounds"][0].get(n, "-") or "-" for r in results]
        if any(len(c) > 13 for c in cells if isinstance(c, str)):
            lines += [f"{n:28}" + "".join(f"\n    {c}" for c in cells)]
        else:
            lines.append(f"{n:28}" + "".join(f"{c:14.2f}" if isinstance(c, (int, float)) else f"{c:>14}" for c in cells))
    units = [by_unit(r) for r in results]
    most = lambda n: max(u.get(n, 0) for u in units) - (min(u.get(n, 0) for u in units) if len(units) > 1 else 0)
    if rows := sorted({n for u in units for n in u}, key=most, reverse=True)[:30]:
        lines += ["", "per mille of one processor, the median of the rounds:"] + [f"{n[:46]:46}" + "".join(f"{u.get(n, 0):12.2f}" for u in units) for n in rows]
    return "\n".join(lines)


def not_alike(one: dict, two: dict) -> list[str]:
    """What makes two results hard to compare."""
    said = [f"worked out with --{x} {one.get(x):g} and {two.get(x):g}" for x in ("hz", "fps") if one.get(x) != two.get(x) and None not in (one.get(x), two.get(x))]
    rates = [r["rounds"][0].get("refresh_hz") for r in (one, two)]
    if (NOT_WHOLE in rates) and rates[0] != rates[1]:
        said.append("in one of them the pictures came at whole refreshes and in the other they did not: adaptive sync or tearing was not the same. The times in ms and refreshes_each can't be compared")
    pace = [middle(r, "per_second") for r in (one, two)]
    if None not in pace and abs(pace[0] - pace[1]) > 0.05 * max(pace):
        said.append(f"{pace[0]:.0f} pictures a second against {pace[1]:.0f}: how even a normal game is depends on its frame rate. Compare with a limit that both runs hold")
    return said


def result_of(path: str) -> dict:
    r = json.loads(Path(path).read_text())
    if not isinstance(r, dict) or r.get("format") != FORMAT:
        raise Cannot(f"{path} is no result of this program")
    return r


def keep(result: dict, path: str) -> None:
    """A result that is there already stays when this one cannot be written."""
    part = Path(path + ".part")
    try:
        part.write_text(json.dumps(result, indent=1) + "\n")
        os.replace(part, path)
    finally:
        part.unlink(missing_ok=True)


def ends_now(*_):
    for s in ENDS:
        signal.signal(s, signal.SIG_IGN)
    sys.exit(1)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="do", required=True)
    w = sub.add_parser("watch")
    w.add_argument("--seconds", type=float, default=120)
    w.add_argument("--after", type=float, default=15, help="begin so many seconds later: time to go to the game")
    w.add_argument("--note", default="", help="which game, its Proton, VSync, HDR, wide color, adaptive sync, and whether a pointer was to be seen: it stands in the result")
    b = sub.add_parser("beside")
    b.add_argument("--seconds", type=float, default=120)
    b.add_argument("--rounds", type=int, default=5)
    b.add_argument("--pace", type=float, default=0.0, help="at most one picture every so many seconds; 0, the default: as fast as the desktop asks")
    b.add_argument("--hz", type=float, default=60, help="the screen's rate: `uneven` and `stops` count in its refreshes")
    b.add_argument("--units", default="*tgos*", help="ask systemd for the processor time of the services with such names, also of those that end meanwhile")
    g = sub.add_parser("again")
    g.add_argument("recording")
    for x in w, g:
        x.add_argument("--hz", type=float, required=x is w, help="the screen's highest rate, as the desktop's display settings show it")
        x.add_argument("--fps", type=float, help="the limit that is set in the game, if there is one: with it a pointer that moves over the game is noticed. 0: not known")
    for x in w, b, g:
        x.add_argument("--out")
    c = sub.add_parser("compare")
    c.add_argument("before")
    c.add_argument("after")
    a = p.parse_args(argv)
    try:
        if a.do == "compare":
            one, two = result_of(a.before), result_of(a.after)
            if one["kind"] != two["kind"]:
                raise Cannot("these are results of different kinds")
            print(f"before: {a.before}  {one.get('note', '')}\nafter:  {a.after}  {two.get('note', '')}")
            print("".join(f"BEWARE: {x}\n" for x in not_alike(one, two)) + f"{'':28}{'before':>14}{'after':>14}\n{side_by_side(one, two)}")
            return 0
        for s in signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT:              # so that the trace is switched off then too, also when the terminal is closed
            if signal.getsignal(s) != signal.SIG_IGN:                        # nohup
                signal.signal(s, ends_now)
        result = watch(a) if a.do == "watch" else beside(a) if a.do == "beside" else again(a.recording, a.hz, a.fps)
        print(side_by_side(result), flush=True)
        if a.out:
            keep(result, a.out)
        return 1 if any(r.get("lost_events") for r in result["rounds"]) else 0
    except KeyboardInterrupt:
        print("screenpace: stopped before there was a result", file=sys.stderr)
        return 1
    except (Cannot, OSError, ValueError) as why:
        print(f"screenpace: {why}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
