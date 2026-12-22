#!/usr/bin/env python3
"""Compare TGOS's game list (data/games/games.yaml) with two public trackers, and check what its texts say of them.

usage: python3 -I tracker-compare.py GAMES_YAML AWACY_GAMES_JSON GOL_PAGE_HTML

AreWeAntiCheatYet (https://areweanticheatyet.com, community list) and GamingOnLinux (https://www.gamingonlinux.com/anticheat/,
a news site's list) say whether a title runs on Linux. They say nothing about platform security. So a status is compared only for
contradictions: a title with an open Linux path that a tracker calls broken, or the other way round.

A title is matched by its name (case, punctuation, trademark signs and accents ignored; a short table where the names differ); AreWeAntiCheatYet
by the Steam app id first, and by the name where the title has no app of its own there. A title without an app id is never matched by the id.
Then every text that says "GamingOnLinux's list (read ...) says 'X'" or "AreWeAntiCheatYet (entry of DATE) 'Y'" is checked against the
matched entries. Reads files only. Prints a table and a summary; exit code 1 when a text says something else than the tracker.
"""
from __future__ import annotations

import hashlib
import html
import json
import re
import sys
import unicodedata

import yaml

AWACY_OPEN, GOL_OPEN = {"Supported", "Running"}, {"Works"}
OPEN = ("fully_verified", "platform_requirements_satisfied")
CLOSED = ("pending_publisher_authorization", "blocked_proprietary_os_dependency")
AWACY_NAME = {  # TGOS id -> AreWeAntiCheatYet name, where the names differ and the app id does not decide
    "counter-strike-2": "Counter-Strike 2", "counter-strike-2-faceit": "Counter-Strike 2 (FACEIT)", "delta-force": "Delta Force: Hawk Ops",
    "gta-online": "Grand Theft Auto V", "overwatch": "Overwatch 2", "neverness-to-everness": "Neverness to Everness",
    "sand-raiders-of-sophie": "SAND", "efootball": "EFootball 2025",
}
GOL_NAME = {  # TGOS id -> GamingOnLinux name, where the names differ
    "counter-strike-2": "Counter-Strike 2", "delta-force": "Delta Force (2024)", "gta-online": "Grand Theft Auto V Enhanced",
    "crossout-remastered": "Crossout",
}


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKD", re.sub("[®™]", "", s)).encode("ascii", "ignore").decode().lower())


def gol_rows(page: str) -> dict[str, tuple[str, str]]:
    """{normalised name: (name, status)} of the page's table rows; the first row of a name counts (the page repeats its newest changes)."""
    rows: dict[str, tuple[str, str]] = {}
    for row in re.findall(r"<tr[^>]*schema\.org/Game.*?</tr>", page, re.S):
        name = re.search(r'itemprop="name">(.*?)</span>', row, re.S)
        status = re.search(r'class="status-text[^"]*"[^>]*>(.*?)<', row, re.S)
        if name and status:
            n = html.unescape(name[1]).strip()
            rows.setdefault(norm(n), (n, html.unescape(status[1]).strip()))
    return rows


def main(games_path: str, awacy_path: str, gol_path: str) -> int:
    raw_a, raw_g = open(awacy_path, "rb").read(), open(gol_path, "rb").read()
    awacy, gol = json.loads(raw_a), gol_rows(raw_g.decode("utf-8", "replace"))
    games = yaml.safe_load(open(games_path, encoding="utf-8"))["games"]
    print(f"AreWeAntiCheatYet games.json: {len(awacy)} entries, sha256 {hashlib.sha256(raw_a).hexdigest()}")
    print(f"GamingOnLinux page: {len(gol)} titles, sha256 {hashlib.sha256(raw_g).hexdigest()}")
    print(f"TGOS game list: {len(games)} titles\n")
    print("| TGOS id | TGOS status | AreWeAntiCheatYet (name, status, changed) | GamingOnLinux (name, status) | result |")
    print("|---|---|---|---|---|")
    counts = {"agree": 0, "CONTRADICTION": 0, "not compared (not_tested)": 0, "in neither": 0}
    wrong = []
    for g in games:
        appid = str(g.get("steam_appid") or "")
        named = [e for e in awacy if norm(e.get("name", "")) == norm(AWACY_NAME.get(g["id"], g["title"])) and norm(e.get("name", ""))]
        by_id = [e for e in awacy if appid and str((e.get("storeIds") or {}).get("steam") or "") == appid]
        a = (named if g["id"] in AWACY_NAME else [e for e in by_id if e in named] or by_id or named or [None])[0:1]
        a = a[0] if a else None
        o = gol.get(norm(GOL_NAME.get(g["id"], g["title"])))
        says = [x for x in (a and a.get("status") in AWACY_OPEN, o and (o[1] in GOL_OPEN)) if x is not None]
        if not says:
            result = "in neither"
        elif g["status"] in OPEN + CLOSED:
            result = "agree" if all(x == (g["status"] in OPEN) for x in says) else "CONTRADICTION"
        else:
            result = "not compared (not_tested)"
        counts[result] += 1
        changed = str(a.get("dateChanged", ""))[:10] if a else ""
        print(f"| {g['id']} | {g['status']} | {a['name'] + ', ' + a['status'] + ', ' + changed if a else '-'} | {', '.join(o) if o else '-'} | {result} |")
        text = g["blocker"]
        for said in re.findall(r"GamingOnLinux's list \(read [\d-]+\) says '([^']+)'", text):
            if not o or said != o[1]:
                wrong.append(f"{g['id']}: the text says GamingOnLinux {said!r}, the page {o and o[1]!r}")
        for date, said in re.findall(r"AreWeAntiCheatYet \(entry of ([\d-]+)\) (?:says )?'([^']+)'", text):
            if not a or (date, said) != (changed, a["status"]):
                wrong.append(f"{g['id']}: the text says AreWeAntiCheatYet {said!r} of {date}, the list {a and (a['status'], changed)!r}")
    print("\n" + ", ".join(f"{k}: {v}" for k, v in counts.items()))
    print("GamingOnLinux's 'Steam Deck / SteamOS only' and 'Single Player Only' count as no path for TGOS.")
    print("\n".join(["Texts that say something else than the tracker:"] + wrong) if wrong else "Every text says of the trackers what they say.")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:4]))
