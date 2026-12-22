#!/usr/bin/env python3
"""Compare TGOS's game list (data/games/games.yaml) with AreWeAntiCheatYet's games.json.

usage: python3 -I awacy-compare.py GAMES_YAML AWACY_GAMES_JSON

AreWeAntiCheatYet (https://areweanticheatyet.com) is a community list. Its status says whether a title runs on Linux
(Supported, Running, Planned, Broken, Denied); it says nothing about platform security. TGOS's status says whether the
anti-cheat's Linux path is enabled and what it requires. So the two are compared only for contradictions: a title
TGOS lists as having a Linux path that AreWeAntiCheatYet lists as Broken or Denied, or the other way round.
Matching: the title first (case, punctuation, (R) and (TM) ignored; a short table for titles whose names differ), then
the Steam app id (storeIds.steam; AreWeAntiCheatYet gives app 730 to both Counter-Strike: Global Offensive and Counter-Strike 2). Reads files only; prints a table and a summary.
"""
from __future__ import annotations

import hashlib
import json
import re
import sys

import yaml

OPEN = {"Supported", "Running"}
CLOSED = {"Broken", "Denied", "Planned"}
EXPECT = {  # TGOS status -> AreWeAntiCheatYet statuses that agree with it
    "fully_verified": OPEN,
    "platform_requirements_satisfied": OPEN,
    "pending_publisher_authorization": CLOSED,
    "blocked_proprietary_os_dependency": CLOSED,
    "not_tested": OPEN | CLOSED,
}
BY_NAME = {  # TGOS id -> AreWeAntiCheatYet name, where neither the app id nor the title matches
    "valorant": "Valorant",
    "counter-strike-2-faceit": "Counter-Strike 2 (FACEIT)",
    "delta-force": "Delta Force: Hawk Ops",
    "counter-strike-2": "Counter-Strike 2",
    "gta-online": "Grand Theft Auto V",
}


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", s.lower().replace("®", "").replace("™", ""))


def main(games_path: str, awacy_path: str) -> int:
    raw = open(awacy_path, "rb").read()
    awacy = json.loads(raw)
    games = yaml.safe_load(open(games_path, encoding="utf-8"))["games"]
    by_appid, by_norm = {}, {}
    for e in awacy:
        steam = str((e.get("storeIds") or {}).get("steam") or "")
        if steam:
            by_appid.setdefault(steam, e)
        by_norm.setdefault(norm(e.get("name", "")), e)
    print(f"AreWeAntiCheatYet games.json: {len(awacy)} entries, sha256 {hashlib.sha256(raw).hexdigest()}")
    print(f"TGOS game list: {len(games)} titles\n")
    print("| TGOS id | TGOS status | AreWeAntiCheatYet name | status | changed | agrees |")
    print("|---|---|---|---|---|---|")
    counts = {"agrees": 0, "CONTRADICTS": 0, "not listed": 0}
    for g in games:
        e = by_norm.get(norm(BY_NAME.get(g["id"], g["title"])))
        if e is None and g.get("steam_appid"):
            e = by_appid.get(str(g["steam_appid"]))
        if e is None:
            counts["not listed"] += 1
            print(f"| {g['id']} | {g['status']} | - | - | - | not listed |")
            continue
        ok = e.get("status") in EXPECT[g["status"]]
        counts["agrees" if ok else "CONTRADICTS"] += 1
        print(f"| {g['id']} | {g['status']} | {e.get('name')} | {e.get('status')} | {str(e.get('dateChanged', ''))[:10]} | "
              f"{'agrees' if ok else 'CONTRADICTS'} |")
    print("\n" + ", ".join(f"{k}: {v}" for k, v in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
