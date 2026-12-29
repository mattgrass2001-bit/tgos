#!/usr/bin/env python3
"""How smooth console mode is, and how fast it answers. Exits with 1 when a step is over its limit.

  consoleperf.py [--starts 5] [--software] [--list games.json] [--json FILE]

It starts the console's own screens (packaging/console/qml) in the desktop session it is called from, goes through the
home screen, the library with its tabs, a game's page, the menu, what is open, the power screen, the settings, a list, the keyboard and a notice, and reads from Qt's own log when
each frame was finished. Every start is a fresh one, so a hitch that comes only the first time counts. For each step:

  first   from the press to the first new frame
  gap     the longest time between two frames while the step is moving
  late    frames that came later than two refreshes

A step fails when the median of the starts is over the limit. The limits: first 50 ms, gap two refreshes. With
--software (no graphics card: a virtual PC, a container) 100 ms each, which only shows that a step got much worse and
says nothing about a real PC. While nobody presses anything, nothing may be drawn.

It does not see the way from the controller to the program, nor what the compositor and the television add.
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import statistics
import struct
import subprocess
import sys
import tempfile
import time
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
LINE = re.compile(r"^@\s*([\d.]+) (.*)$")
FRAME = re.compile(r"[Ff]rame rendered (?:with|in)\b")
PATTERN = "@%{time process} %{message}"
SHOW = "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); from tgos.console import app; app.show(Path(sys.argv[2]), sys.argv[3:])"       # the console's own program, without its lock
STORES = ("Steam", "GOG", "Epic Games")


def picture(path: Path, width: int, height: int, seed: int) -> None:
    """A picture that costs about as much to read as a real cover: soft colors with grain."""
    rnd = random.Random(seed)
    a, b = ([rnd.randrange(30, 220) for _ in range(3)] for _ in range(2))
    grain = [bytes(rnd.randrange(0, 24) for _ in range(width * 3)) for _ in range(16)]
    rows = bytearray()
    for y in range(height):
        base = bytes(a[c] + (b[c] - a[c]) * y // height for c in range(3)) * width
        rows += b"\0" + (int.from_bytes(base, "big") + int.from_bytes(grain[rnd.randrange(16)], "big")).to_bytes(width * 3 + 1, "big")[-width * 3:]

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(bytes(rows), 1)) + chunk(b"IEND", b""))


def made_up(folder: Path, count: int = 300) -> Path:
    """A library of made-up games. Every game has a file of its own, so no picture is ready before it is needed."""
    for i in range(8):
        picture(folder / f"tall{i}.png", 600, 900, i)
        picture(folder / f"hero{i}.png", 1920, 1080, 50 + i)
    games, now = [], int(time.time())
    for i in range(count):
        for kind in ("tall", "hero"):
            os.link(folder / f"{kind}{i % 8}.png", folder / f"{i}-{kind}.png")
        games.append({"id": f"g{i}", "name": f"Game number {i}", "store": STORES[i % 3], "open": "", "last": now - 90000 * i if i < 40 else 0, "minutes": 7 * i, "size": 10 ** 9 * (i % 60 + 1),
                      "tall": f"file://{folder}/{i}-tall.png", "wide": "", "hero": f"file://{folder}/{i}-hero.png", "logo": ""})
    (folder / "games.json").write_text(json.dumps({"left_out": [], "games": games}))
    return folder / "games.json"


def read(log: str, refresh: float) -> dict:
    """The log of one start -> {"steps": {name: {first, gap, late, frames}}, "opened": ms, "still": frames, "done": bool}"""
    out: dict = {"steps": {}, "opened": None, "still": 0, "done": False, "errors": []}
    name, pressed, frames, resting = None, 0.0, [], None         # resting: since when; the frames on their way at that moment still come out
    for raw in log.splitlines():
        m = LINE.match(raw)
        if not m:
            continue
        at, text = float(m[1]) * 1000, m[2]
        if FRAME.search(text):
            if out["opened"] is None:
                out["opened"] = at
            if name:
                frames.append(at)
            elif resting is not None and at > resting + 200:
                out["still"] += 1
        elif text.startswith("PERF step "):
            name, pressed, frames = text[10:], at, []
        elif text == "PERF end":
            gaps = [b - a for a, b in zip(frames, frames[1:])]
            out["steps"][name] = {"first": frames[0] - pressed if frames else None, "gap": max(gaps, default=0.0), "late": sum(g > 2 * refresh + 1 for g in gaps), "frames": len(frames)}
            name = None
        elif text == "PERF still":
            resting = at
        elif text == "PERF done":
            out["done"], resting = True, None
        elif re.search(r"\.qml:\d+", text) and re.search(r"error|cannot|unable|not a|undefined", text, re.I):
            out["errors"].append(text)
    return out


def judge(starts: list[dict], first_ms: float, gap_ms: float, still: int = 3) -> tuple[list[dict], list[str]]:
    """-> one row for each step, and what is wrong"""
    wrong, rows = [], []
    for i, s in enumerate(starts, 1):
        if not s["done"]:
            wrong.append(f"start {i} did not get to the end")
        wrong += [f"start {i}: {e}" for e in s["errors"][:3]]
    names = list(dict.fromkeys(n for s in starts for n in s["steps"]))
    if not names:
        wrong.append("no step was seen")
    for n in names:
        seen = [s["steps"][n] for s in starts if n in s["steps"]]
        silent = sum(x["first"] is None for x in seen)
        first = [x["first"] for x in seen if x["first"] is not None]
        row = {"step": n, "first_ms": statistics.median(first) if first else None, "first_worst_ms": max(first, default=None), "gap_ms": statistics.median(x["gap"] for x in seen),
               "worst_ms": max(x["gap"] for x in seen), "late": sum(x["late"] for x in seen), "frames": sum(x["frames"] for x in seen), "ok": True}
        said = [f"nothing happened on the screen in {silent} of {len(seen)} starts"] if silent else []
        if first and row["first_ms"] > first_ms:
            said.append(f"the answer to the press took {row['first_ms']:.0f} ms, limit {first_ms:.0f}")
        if row["gap_ms"] > gap_ms:
            said.append(f"the picture stood still for {row['gap_ms']:.0f} ms, limit {gap_ms:.0f}")
        if said:
            row["ok"] = False
            wrong.append(f"{n}: " + ", ".join(said))
        rows.append(row)
    drawn = statistics.median(s["still"] for s in starts) if starts else 0
    if drawn > still:
        wrong.append(f"{drawn:.0f} frames were drawn in 5 seconds while nobody pressed anything, limit {still}")
    return rows, wrong


def one(argv: list[str], limit: int = 180) -> tuple[str, int]:
    """One start -> its log, and the most memory it had in MB"""
    env = os.environ | {"QML_XHR_ALLOW_FILE_READ": "1", "QT_FORCE_STDERR_LOGGING": "1", "QT_MESSAGE_PATTERN": PATTERN, "QT_LOGGING_RULES": "qt.scenegraph.time.renderloop.debug=true;qml.debug=true"}
    with tempfile.TemporaryFile("w+") as log:
        p, peak, end = subprocess.Popen(argv, stdout=log, stderr=log, stdin=subprocess.DEVNULL, env=env), 0, time.monotonic() + limit
        try:
            while p.poll() is None and time.monotonic() < end:
                try:
                    peak = max(peak, int(re.search(r"VmHWM:\s+(\d+)", Path(f"/proc/{p.pid}/status").read_text())[1]))
                except (OSError, TypeError):
                    pass
                time.sleep(0.5)
        finally:
            if p.poll() is None:
                p.kill()
            p.wait()
        log.seek(0)
        return log.read(), peak // 1024


def main(argv: list[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n")[0], epilog="Details are at the top of the file.")
    a.add_argument("--starts", type=int, default=5)
    a.add_argument("--software", action="store_true", help="no graphics card: wider limits")
    a.add_argument("--refresh", type=float, default=60, help="refreshes of the screen in a second")
    a.add_argument("--first-ms", type=float)
    a.add_argument("--gap-ms", type=float)
    a.add_argument("--list", help="a list of games from tgos.console.library; without it a made-up library of 300")
    a.add_argument("--json", help="write the numbers to this file, one step on a line")
    a.add_argument("--keep", help="write the logs into this folder")
    o = a.parse_args(argv)
    refresh = 1000 / o.refresh
    first, gap = o.first_ms or (100 if o.software else 50), o.gap_ms or (100 if o.software else 2 * refresh + 1)
    starts, peaks = [], []
    with tempfile.TemporaryDirectory(prefix="consoleperf-") as tmp:
        games = Path(o.list).resolve() if o.list else made_up(Path(tmp))
        for i in range(o.starts):
            log, peak = one([sys.executable, "-I", "-c", SHOW, str(HERE.parent / "src"), str(HERE / "console" / "Perf.qml"), f"list=file://{games}"])
            if o.keep:
                Path(o.keep).mkdir(parents=True, exist_ok=True)
                (Path(o.keep) / f"start-{i + 1}.log").write_text(log)
            starts.append(read(log, refresh))
            peaks.append(peak)
    rows, wrong = judge(starts, first, gap)
    print(f"{'':5}{'step':28}{'first':>8}{'worst':>8}{'gap':>8}{'worst':>8}{'late':>6}{'frames':>8}")
    for r in rows:
        f, w = (f"{x:.0f}" if x is not None else "-" for x in (r["first_ms"], r["first_worst_ms"]))
        print(f"{'ok' if r['ok'] else 'SLOW':5}{r['step']:28}{f:>8}{w:>8}{r['gap_ms']:>8.0f}{r['worst_ms']:>8.0f}{r['late']:>6}{r['frames']:>8}")
    opened = [s["opened"] for s in starts if s["opened"] is not None]
    if opened:
        print(f"First picture {statistics.median(opened):.0f} ms after the start, {max(peaks)} MB at most, {statistics.median(s['still'] for s in starts):.0f} frames in 5 seconds without a press.")
    print(f"{o.starts} starts, limits: first {first:.0f} ms, gap {gap:.0f} ms, {'no graphics card' if o.software else f'{o.refresh:g} refreshes a second'}.")
    for w in wrong:
        print("NOT OK:", w)
    if o.json:
        Path(o.json).write_text("".join(json.dumps(r) + "\n" for r in rows))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
