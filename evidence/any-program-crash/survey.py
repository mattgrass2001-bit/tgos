#!/usr/bin/env python3
"""What a real PC's records say about crashes and about the starts of Steam's games, in numbers and forms only (E-811).

    PYTHONPATH=src python3 evidence/any-program-crash/survey.py [DAYS]

It reads systemd's journal of this account, and the logs of Steam and of the Epic Games Launcher. It writes nothing, asks no program, and prints no name of a program, game, file or
person: programs are P1, P2, ..., and a line of a log is printed as its form, without its numbers, quoted parts and paths."""
from __future__ import annotations

import collections
import json
import re
import subprocess
import sys
import time
from pathlib import Path

from tgos import gamelogs, whygame, whyprogram

DAYS = float(sys.argv[1]) if len(sys.argv) > 1 else 30
STARTED, RESOURCES = "39f53479d3a045ac8e11786248231fbf", "ae8f7b866b0347b9af31fe1c80b127c0"
SINCE = time.time() - DAYS * 86400


def journal(*argv, fields="MESSAGE"):
    """The records one after the other, never all at once."""
    p = subprocess.Popen(["journalctl", "--quiet", "--no-pager", "--all", "--output=json", f"--output-fields={fields}", f"--since=@{int(SINCE)}", *argv], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    for line in p.stdout:
        if len(line) < 1 << 20:
            try:
                yield json.loads(line)
            except ValueError:
                pass
    p.wait()


def form(text):
    text = re.sub(r'"[^"]*"|\'[^\']*\'', "Q", text[:4000])
    text = re.sub(r"[^\s=]*/[^\s]*", "PATH", text)
    text = re.sub(r"[A-Za-z0-9_+-]{20,}", "LONG", text)
    return re.sub(r"\d+", "N", text)[:140]


def spread(values):
    v = sorted(values)
    return f"n={len(v)} least={v[0]:.1f} middle={v[len(v) // 2]:.1f} most={v[-1]:.1f}" if v else "none"


home = Path.home()
uid = str(__import__("os").getuid())
print(f"== {DAYS:g} days, {time.strftime('%Y-%m-%d')}")

# --- Steam's units for its games
units = {}
for x in journal(f"MESSAGE_ID={STARTED}", f"MESSAGE_ID={RESOURCES}", f"_UID={uid}", "--grep=app-steam-app", fields="MESSAGE,MESSAGE_ID,USER_UNIT,USER_INVOCATION_ID,PRIORITY"):
    m = re.fullmatch(r"app-steam-app(\d+)-(\d+)\.scope", x.get("USER_UNIT") or "")
    if m:
        u = units.setdefault((x["USER_UNIT"], x.get("USER_INVOCATION_ID")), {"app": m[1], "pid": int(m[2])})
        u["start" if x["MESSAGE_ID"] == STARTED else "end"] = int(x["__REALTIME_TIMESTAMP"]) / 1e6
        u.setdefault("forms", set()).add(re.sub(r"[\d.]+", "N", x["MESSAGE"].replace(x["USER_UNIT"], "UNIT"))[:120])
print("units of Steam's games:", len(units), "with a start:", sum("start" in u for u in units.values()), "with an end:", sum("end" in u for u in units.values()), "with both:", sum("start" in u and "end" in u for u in units.values()))
print("lines:", collections.Counter(f for u in units.values() for f in u.get("forms", ())).most_common(8))

ended, running = whygame.read_logs(home)
steam = [s for s in ended if s.launcher == "steam" and s.start > SINCE]
starts, ends, alone, many = [], [], 0, 0
used = set()
for s in steam:
    near = [k for k, u in units.items() if u["app"] == s.app and "start" in u and s.start - 60 <= u["start"] <= (s.end or s.start) + 60]
    used.update(near)
    if not near:
        alone += 1
        continue
    many += len(near) > 1
    starts.append(min(units[k]["start"] for k in near) - s.start)
    last = [units[k]["end"] for k in near if "end" in units[k]]
    if last:
        ends.append(max(last) - s.end)
print("starts in Steam's log:", len(steam), "without a unit:", alone, "with more than one unit:", many, "guests or found running:", sum(not s.launched or s.guest for s in steam))
print("unit's start minus the log's (s):", spread(starts), "| unit's end minus the log's (s):", spread(ends))
rest = [u for k, u in units.items() if k not in used]
print("units that no start in the log has:", len(rest), "| how long they ran (s):", spread([u["end"] - u["start"] for u in rest if "start" in u and "end" in u]))

# --- forms of lines that TGOS doesn't know
KNOWN = (gamelogs.STEAM_ADD, gamelogs.STEAM_GONE, gamelogs.STEAM_OUTSIDE, gamelogs.STEAM_END)
for p in gamelogs.steam_logs(home):
    for q in (p.with_name("gameprocess_log.previous.txt"), p):
        lines = [x for x in gamelogs.tail(q) if x.strip()]
        strange = collections.Counter(form(x) for x in lines if not any(k.match(x[:gamelogs.MAX_LINE]) for k in KNOWN))
        print("Steam's log:", len(lines), "lines, unknown:", sum(strange.values()), strange.most_common(12))
n = collections.Counter()
strange = collections.Counter()
for p in whygame.epic_logs(home)[:20]:
    for x in gamelogs.tail(p):
        if not x.strip():
            continue
        n["lines"] += 1
        n["with a time"] += bool(re.match(gamelogs.ISO, x))
        for mark, pattern in (("EAC readiness", gamelogs.EPIC_READY), ("Spawning game process", gamelogs.EPIC_START), ("Game session ended", gamelogs.EPIC_END)):
            if mark in x[:4000]:
                n[mark] += 1
                n[mark + ", read"] += bool(pattern.match(x[:gamelogs.MAX_LINE]))
        if not re.match(gamelogs.ISO, x):
            strange[form(x)[:40]] += 1
print("Epic's logs:", dict(n), "without a time:", strange.most_common(6))

# --- the crashes, and what TGOS would do with each
crashes = []
for x in journal(*gamelogs.of_mine(), fields=gamelogs.CRASH_FIELDS):
    r = gamelogs.record(json.dumps(x))
    if r:
        crashes.append(r)
print("crashes of this account:", len(crashes), "| written down after (s):", spread([r.written - r.at for r in crashes if r.at]))
names, kinds, days, waited = {}, collections.Counter(), collections.Counter(), []
for r in crashes:
    unit = ("Steam's game" if r.unit.startswith("app-steam-app") else "Flatpak" if r.unit.startswith("app-flatpak-") else "autostart" if "@autostart" in r.unit else "desktop entry" if re.match(r"app-.*@", r.unit) else
            "app scope" if re.match(r"app-.*\.scope", r.unit) else "D-Bus" if r.unit.startswith("dbus-") else "Plasma" if r.unit.startswith("plasma-") else "service" if r.unit.endswith(".service") else "scope" if r.unit else "no unit")
    game = whyprogram.of_a_game(r, ended + running)
    c, why = (None, "a game's own report") if game else whyprogram.crashed(r, home, lambda *a, **k: subprocess.CompletedProcess(a, 0, "ActiveState=active\nExecMainPID=0\n", ""))
    who = names.setdefault(whyprogram.name_of(r), f"P{len(names) + 1}")
    kinds[unit, who, r.signal, "told" if c else why, "desktop" if c and c.desktop else "launcher's child" if c and c.by else "in the menu" if c and c.app and c.app.file else ""] += 1
    if c:
        days[time.strftime("%Y-%m-%d", time.localtime(r.at))] += 1
for k, v in sorted(kinds.items(), key=lambda x: -x[1])[:60]:
    print(f"{v:4d}  " + "  ".join(map(str, k)))
print("days with something to tell:", len(days), "| crashes of such programs on one day:", spread(list(days.values())))
for r in crashes[-5:]:
    lib = whyprogram.where_in(r)
    print("  the crash was in:", lib if whyprogram.OF_THE_CARD.match(lib) else "a library" if lib else "not known", "| last words:", len(whyprogram.last_words(r)))
