#!/usr/bin/env python3
"""Does the picture stand still when a program fills the graphics card's memory, and does a share kept for the desktop help? (KI-82, D-205)

  vramfull.py check                       what this PC has, and whether a run could start (reads only)
  vramfull.py run --out DIR [--runs 5 --seconds 25 --over-mib 512]
  vramfull.py report DIR

`run` compares two settings of the desktop's cgroup `session.slice`, in the order A B B A ...:
  A  dmem.low = 0                  as Bazzite and TGOS are: a program with the focus may push the desktop's pictures off the card
  B  dmem.low = the whole card     the desktop's pictures stay, like those of the program with the focus
In each turn it fills the card (tgosbench/vkload.py), asks the compositor when it showed each picture of a small window (tgosbench/wlframes.py), and counts the
kernel's and KWin's messages. It needs no root, installs nothing and puts the old setting back.

**The picture may freeze for some seconds, and Xwayland may end, with Steam and every X11 program (KI-82).** Save everything first. A turn is stopped when the picture
stands still for 15 seconds. It refuses to start while Wine or Proton runs or when the card is in use already.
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

STILL_LIMIT = 15.0                      # seconds without a new picture that end a turn
GAP = 0.1                               # a picture that stays longer than this counts as standing still (the monitor shows one every 4 to 17 ms)
WINE = {"wineserver", "wine64-preloader", "wine-preloader", "wineserver64"}
MESSAGES = {"pin_failed": (("-k",), "Failed to pin framebuffer"), "commands_refused": (("-k",), "Not enough memory for command submission"),
            "commit_failed": (("_COMM=kwin_wayland",), "Atomic commit failed"), "xwayland_ended": (("_COMM=kwin_wayland",), "The X11 connection broke")}


class CannotRun(RuntimeError):
    pass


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

    def set_low(self, group: Path, value: int) -> None:
        (group / "dmem.low").write_text(f"{self.region} {value if value >= 0 else 'max'}")
        got = self.low(group)
        if got != value and not (value == self.capacity and got == -1):
            raise CannotRun(f"dmem.low of {group.name} is {got} after writing {value}")

    def sample(self, scope: Path | None = None) -> dict:
        used = {n: region_value(g / "dmem.current", self.region) for n, g in (("session", self.session), ("kwin", self.kwin), ("app", self.app))}
        return {"vram": number(self.card / "mem_info_vram_used"), "gtt": number(self.card / "mem_info_gtt_used"), **used,
                "load": region_value(scope / "dmem.current", self.region) if scope else None}

    def problems(self) -> list[str]:
        """Why a run cannot start, in sentences. Empty: it can."""
        if not self.card:
            return ["No AMD graphics card with its own memory was found (mem_info_vram_total)."]
        out = []
        total, used = number(self.card / "mem_info_vram_total"), number(self.card / "mem_info_vram_used")
        if total < 2 << 30:
            out.append(f"The card has only {total >> 20} MiB of its own memory; this looks like a graphics unit inside the processor.")
        if used is None or used > total * 0.35:
            out.append(f"{'An unknown part' if used is None else f'{used / total:.0%}'} of the card's memory is in use already. Close games and large programs.")
        if self.capacity is None:
            out.append("The kernel does not offer video memory as a cgroup setting (dmem.capacity).")
        elif self.low(self.session) is None or self.low(self.app) is None:
            out.append("The desktop's cgroups have no dmem.low: is dmemcg-booster-user.service running, and is this a Plasma session?")
        elif not os.access(self.session / "dmem.low", os.W_OK):
            out.append("dmem.low of session.slice cannot be written by this account.")
        running = set()
        for comm in self.proc.glob("[0-9]*/comm"):
            try:
                running.add(comm.read_text().strip())
            except OSError:
                pass
        if running & WINE:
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
def read_shown(path: Path) -> tuple[list[float], dict]:
    shown, head = [], {}
    for line in _lines(path):
        if line.startswith("#"):
            head |= {k: float(v) for k, _, v in (w.partition("=") for w in line[1:].split())}
        elif line:
            shown.append(float(line))
    return shown, head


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


def order(runs: int) -> str:
    return "".join("AB" if i % 2 == 0 else "BA" for i in range(runs))


# ------------------------------------------------------------------------------------------------ the run
def count_messages(since: float, until: float) -> dict:
    """How many lines of each kind the journal has. The lines are not kept: a journal holds private things."""
    out = {}
    for name, (match, text) in MESSAGES.items():
        r = subprocess.run(["journalctl", "-q", "-o", "cat", f"--since=@{since:.0f}", f"--until=@{until + 1:.0f}", *match], capture_output=True, text=True, errors="replace")
        out[name] = sum(text in line for line in r.stdout.splitlines()) if r.returncode == 0 else None
    return out


def scope(name: str, *command: str) -> list[str]:
    return ["systemd-run", "--user", "--scope", "--quiet", "--collect", "--slice=app.slice", f"--unit={name}", "-p", "MemoryMax=6G", "--",
            sys.executable, "-m", *command]


def turn(pc: Pc, n: int, arm: str, folder: Path, seconds: float, mib: int) -> dict:
    pc.set_low(pc.session, pc.capacity if arm == "B" else 0)
    name, shown, load = f"tgos-vramfull-{os.getpid()}-{n}", folder / "shown.csv", folder / "load.csv"
    folder.mkdir()
    env = {**os.environ, "PYTHONPATH": str(BENCH), "PYTHONDONTWRITEBYTECODE": "1"}
    began, children, samples, stopped = time.time(), [], [], None
    try:
        with open(folder / "programs.txt", "w") as out:
            children.append(subprocess.Popen(scope(name + "-window", "tgosbench.wlframes", str(shown), "--seconds", str(seconds + 4)), env=env, stdout=out, stderr=out))
            time.sleep(2)
            start = time.monotonic()
            children.append(subprocess.Popen(scope(name, "tgosbench.vkload", "--mib", str(mib), "--seconds", str(seconds), "--log", str(load)), env=env, stdout=out, stderr=out))
            group, favoured = pc.app / f"{name}.scope", False
            while children[1].poll() is None:
                if not favoured and pc.low(group) is not None:           # what plasma-foreground-booster does for the window with the focus
                    pc.set_low(group, pc.capacity)
                    favoured = True
                now = time.monotonic()
                samples.append({"t": round(now, 3), **pc.sample(group)})
                last = read_shown(shown)[0][-1:] or [start]
                if children[0].poll() is not None:
                    stopped = "the window's program ended"
                elif now - max(last[0], start) > STILL_LIMIT:
                    stopped = f"the picture stood still for {STILL_LIMIT:.0f} s"
                elif now - start > seconds + 45:
                    stopped = "the filling program did not end"
                if stopped:
                    break
                time.sleep(0.25)
            end = time.monotonic()
    finally:
        for c in children:
            if c.poll() is None:
                c.terminate()
        for c in children:
            try:
                c.wait(10)
            except subprocess.TimeoutExpired:
                c.kill()
    with open(folder / "samples.jsonl", "w") as f:
        f.writelines(json.dumps(s) + "\n" for s in samples)
    top = max((s["vram"] or 0 for s in samples), default=0)
    kwin = [s["kwin"] for s in samples if s["kwin"] is not None]
    r = {"arm": arm, "stopped": stopped, "load_ended_well": children[1].returncode == 0, "load_was_favoured": favoured, "vram_top_share": round(top / pc.capacity, 4),
         "gtt_top_mib": max((s["gtt"] or 0 for s in samples), default=0) >> 20, "kwin_first_mib": kwin[0] >> 20 if kwin else None, "kwin_least_mib": min(kwin) >> 20 if kwin else None,
         **stillness(read_shown(shown)[0], start, end), **load_speed(load), **count_messages(began, time.time())}
    (folder / "result.json").write_text(json.dumps(r, indent=1) + "\n")
    return r


def run(pc: Pc, out: Path, runs: int, seconds: float, over_mib: int) -> int:
    if p := pc.problems():
        raise CannotRun(" ".join(p))
    out.mkdir(parents=True)
    before = pc.low(pc.session)
    mib = (pc.capacity >> 20) + over_mib
    (out / "setup.json").write_text(json.dumps({"made": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), "kernel": os.uname().release, "capacity": pc.capacity,
                                                "session_low_before": before, "load_mib": mib, "seconds": seconds, "runs": runs, "order": order(runs)}, indent=1) + "\n")
    try:
        for n, arm in enumerate(order(runs)):
            r = turn(pc, n, arm, out / f"{n:02d}-{arm}", seconds, mib)
            print(f"{n + 1}/{2 * runs} {arm}: longest still {r['longest_still_s']} s, pin failures {r['pin_failed']}, KWin's memory {r['kwin_first_mib']} -> {r['kwin_least_mib']} MiB"
                  + (f", stopped: {r['stopped']}" if r["stopped"] else ""), flush=True)
            if r["xwayland_ended"]:
                print("Xwayland ended, and every X11 program with it. The test stops here.", flush=True)
                break
            time.sleep(5)
    finally:
        pc.set_low(pc.session, before)
        print(f"dmem.low of session.slice is {before} again, as before.", flush=True)
    print(report(out))
    return 0


# ------------------------------------------------------------------------------------------------ the report
METRICS = (("longest_still_s", False), ("still_s", False), ("still_over_1s", False), ("pictures_per_s", True), ("pin_failed", False), ("commands_refused", False), ("commit_failed", False),
           ("kwin_least_mib", None), ("load_frames_per_s", True), ("vram_top_share", None))


def report(folder: Path) -> str:
    results = [json.loads(p.read_text()) for p in sorted(folder.glob("[0-9][0-9]-[AB]/result.json"))]
    a, b = ([r for r in results if r["arm"] == x] for x in "AB")
    L = [f"{len(a)} turns A (desktop not protected), {len(b)} turns B (desktop protected).", "", "| Per turn | A | B | p (permutation test, two-sided) |", "|---|---|---|---|"]
    for name, _ in METRICS:
        xa, xb = ([r[name] for r in g if r.get(name) is not None] for g in (a, b))
        p = f"{abtest.perm_p(xa, xb):.3g}" if len(xa) > 1 and len(xb) > 1 else "too few"
        L.append(f"| {name} | {', '.join(map(str, xa))} | {', '.join(map(str, xb))} | {p} |")
    odd = [f"turn {i}: {r['stopped']}" for i, r in enumerate(results, 1) if r["stopped"]]
    odd += [f"turn {i}: the filling program had no protection, so this turn says nothing about a game with the focus" for i, r in enumerate(results, 1) if not r["load_was_favoured"]]
    odd += [f"turn {i}: the card was never full ({r['vram_top_share']:.0%})" for i, r in enumerate(results, 1) if r["vram_top_share"] < 0.95]
    return "\n".join(L + (["", "Notes: " + "; ".join(odd) + "."] if odd else [])) + "\n"


def stop(signum, frame):
    raise KeyboardInterrupt


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Does the picture stand still when the card's memory is full? Compares two settings.")
    sub = ap.add_subparsers(dest="what", required=True)
    sub.add_parser("check")
    r = sub.add_parser("run")
    r.add_argument("--out", type=Path, required=True)
    r.add_argument("--runs", type=int, default=5, help="turns of each setting")
    r.add_argument("--seconds", type=float, default=25, help="of filling per turn")
    r.add_argument("--over-mib", type=int, default=512, help="how much more than the card holds the program asks for")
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
        for s in (signal.SIGTERM, signal.SIGHUP):
            signal.signal(s, stop)
        return run(pc, a.out, a.runs, a.seconds, a.over_mib)
    except (CannotRun, OSError) as e:
        print(f"vramfull: {e}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("vramfull: stopped; the old setting is back.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    sys.exit(main())
