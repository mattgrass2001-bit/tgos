#!/usr/bin/env python3
"""Snapshot Valve's public Steam Deck / SteamOS / Steam Machine compatibility reports for a list of Steam apps.

Used to ground data/games/games.yaml in a primary, machine-readable source: Valve's rating tokens say *why* a
title is unsupported (e.g. ``UnsupportedAntiCheatConfiguration`` = the publisher has not enabled the anti-cheat's
Proton runtime; ``UnsupportedAntiCheat_Other`` = anti-cheat without a Linux path). A Valve rating is about Valve
hardware running SteamOS; it is evidence about the anti-cheat's Linux path, never proof that a title works on TGOS.

usage: valve_compat.py --out DIR (--games data/games/games.yaml | APPID [APPID ...])
Writes DIR/valve-<appid>.json (raw responses + fetch metadata) and prints a one-line summary per app. With --games it fetches every Steam title
of the list. Save a refresh under evidence/<name>/valve/: `bench/gen_game_matrix.py --check` then names each title whose rating changed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

COMPAT_URL = "https://store.steampowered.com/saleaction/ajaxgetdeckappcompatibilityreport?nAppID={appid}&l=english"
DETAILS_URL = "https://store.steampowered.com/api/appdetails?appids={appid}&filters=basic"
STORE_URL = "https://store.steampowered.com/app/{appid}/?l=english&cc=us"
# The store page shows the developer's anti-cheat disclosure (Steam requires it since 2024). Mature-rated titles sit
# behind an age-confirmation page; the tool does NOT answer it (no birth date is asserted on anyone's behalf) and
# records "age_gate" instead - the disclosure must then be read manually or taken from another source.
CATEGORY = {0: "unknown", 1: "unsupported", 2: "playable", 3: "verified"}
UA = "Mozilla/5.0 (compatible; tgos-compat-matrix/1)"


def fetch(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310 - fixed https URLs
        return json.loads(r.read().decode("utf-8"))


def anticheat_disclosure(appid: int) -> list[dict] | str:
    """Return [{'kind': 'Uses Kernel Level Anti-Cheat', 'names': ['...']}] from the store page (may be empty), or
    the string 'age_gate' when Steam shows its age-confirmation page instead of the store page."""
    req = urllib.request.Request(STORE_URL.format(appid=appid), headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:  # noqa: S310
        final_url = r.geturl()
        page = r.read().decode("utf-8", "replace")
    if "/agecheck/" in final_url or 'id="app_agegate"' in page:
        return "age_gate"
    out = []
    for block in re.findall(r'<div class="anticheat_section[^"]*"[^>]*>(.*?)</div>\s*</div>', page, re.S):
        kind = re.search(r"<div>\s*([^<]+?)\s*</div>", block)
        names = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", n)).strip()
                 for n in re.findall(r'<div class="anticheat_name">(.*?)(?:</div>|\Z)', block, re.S)]
        out.append({"kind": html.unescape(kind.group(1)) if kind else "?",
                    "names": [html.unescape(n) for n in names if n]})
    return out


def tokens(items: list | None) -> list[str]:
    out = []
    for it in items or []:
        tok = it.get("loc_token", "")
        out.append(tok.split("_TestResult_", 1)[-1] if "_TestResult_" in tok else tok)
    return out


def summarize(appid: int, compat: dict, details: dict) -> dict:
    res = compat.get("results") or {}
    d = (details.get(str(appid)) or {}).get("data") or {}
    s = {"appid": appid, "name": d.get("name", "?")}
    for key, label in (("resolved", "deck"), ("steamos_resolved", "steamos"), ("machine_resolved", "machine"),
                       ("frame_resolved", "frame")):
        cat = res.get(f"{key}_category")
        s[label] = {"category": CATEGORY.get(cat, str(cat)), "tokens": tokens(res.get(f"{key}_items"))}
    return s


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--games", type=Path, help="take the Steam app ids from this game list")
    ap.add_argument("appids", nargs="*", type=int)
    a = ap.parse_args()
    if a.games:
        import yaml
        a.appids += [g["steam_appid"] for g in yaml.safe_load(a.games.read_text(encoding="utf-8"))["games"] if g.get("steam_appid")]
    if not a.appids:
        ap.error("name app ids or --games")
    a.out.mkdir(parents=True, exist_ok=True)
    rc = 0
    for appid in dict.fromkeys(a.appids):
        when = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
        try:
            compat = fetch(COMPAT_URL.format(appid=appid))
            details = fetch(DETAILS_URL.format(appid=appid))
            disclosure = anticheat_disclosure(appid)
        except Exception as e:  # network errors are reported, not hidden
            print(f"{appid}: FETCH FAILED: {e}", file=sys.stderr)
            rc = 1
            continue
        summary = summarize(appid, compat, details)
        summary["store_anticheat_disclosure"] = disclosure
        (a.out / f"valve-{appid}.json").write_text(json.dumps(
            {"fetched_utc": when, "compat_url": COMPAT_URL.format(appid=appid),
             "details_url": DETAILS_URL.format(appid=appid), "store_url": STORE_URL.format(appid=appid),
             "summary": summary,
             "compat_raw": compat}, indent=2) + "\n")
        def fmt(k: str) -> str:
            v = summary[k]
            return f"{k}={v['category']}" + (f"[{','.join(t for t in v['tokens'] if 'AntiCheat' in t or 'DoesNotSupport' in t)}]"
                                              if any('AntiCheat' in t or 'DoesNotSupport' in t for t in v['tokens']) else "")
        if disclosure == "age_gate":
            ac = "store page behind age gate (disclosure not read)"
        else:
            ac = "; ".join(f"{d['kind']}: {', '.join(d['names'])}" for d in disclosure) or "no anti-cheat disclosure"
        print(f"{appid}\t{summary['name']}\t{fmt('deck')} {fmt('steamos')} {fmt('machine')} {fmt('frame')}\t[{ac}]")
        time.sleep(1.0)  # be polite to the public endpoint
    return rc


if __name__ == "__main__":
    sys.exit(main())
