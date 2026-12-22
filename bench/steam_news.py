#!/usr/bin/env python3
"""Search what publishers wrote in their Steam announcements, and check that quotes in the evidence are still theirs word for word.

A change of anti-cheat, or a statement about Linux, is usually announced on the game's own Steam page. This tool reads those announcements
from Valve's public news interface (ISteamNews/GetNewsForApp, no key needed), so that a refresh of data/games/games.yaml starts from the
publishers' own words. A hit is something to read, never a finding by itself.

usage: steam_news.py scan [--since 2026-12-01] [--match REGEX] (--games data/games/games.yaml | APPID [APPID ...])
         prints the date, title, address and some context of each announcement that matches (default: anti-cheat, Linux, Secure Boot, TPM)
       steam_news.py check QUOTES.json
         fetches each announcement named there and checks that every quote stands in it; exit code 1 if one does not, or cannot be read
QUOTES.json is a list of {appid, gid, title, date, url, quotes: [text, ...]}; gid is the announcement's number, the end of its address.
"""
from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import re
import sys
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

NEWS_URL = ("https://api.steampowered.com/ISteamNews/GetNewsForApp/v2/?appid={appid}&count={count}&maxlength=0"
            "&feeds=steam_community_announcements{end}")
UA = "Mozilla/5.0 (compatible; tgos-compat-matrix/1)"
COUNT = 200             # the newest announcements of an app; enough for more than a year of every title on the list
MIN_QUOTE = 8           # letters: a shorter quote stands in any text
WORKERS = 4             # requests at a time: polite to the public interface
MATCH = r"anti-?\s?cheat|\blinux\b|steam ?os|steam deck|\bproton\b|secure ?boot|\btpm\b|attestation"


def plain(text: str) -> str:
    """An announcement without Steam's markup ([b], [url=...], [*]) and HTML, with single spaces. Quotes are compared in this form."""
    text = html.unescape(text)
    # Steam writes its tags in lower case, so [Warzone] stays; an image's address stands inside its tag, so tags go first
    text = re.sub(r"\[/?(?:[a-z][a-z0-9]*|[BIUS]|H[1-6]|\*)(?:[= ][^\[\]]{0,500})?\]", " ", text)
    text = re.sub(r"</?[a-z][^<>]{0,500}>", " ", text, flags=re.I)
    text = re.sub(r"\{STEAM_CLAN_(?:LOC_)?IMAGE\}\S*", " ", text)
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"').replace("\u00a0", " ")
    text = re.sub(r"\s+", " ", text)
    return re.sub(r" ([.,;:!?)])", r"\1", text).strip()


def fetch(appid: int, count: int = COUNT, until: dt.date | None = None) -> list[dict]:
    """An app's newest announcements; with `until`, the newest of that day and before, so that an old one is still found years later."""
    end = "" if until is None else f"&enddate={int(dt.datetime.combine(until + dt.timedelta(1), dt.time(), dt.timezone.utc).timestamp())}"
    req = urllib.request.Request(NEWS_URL.format(appid=appid, count=count, end=end), headers={"User-Agent": UA, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:  # noqa: S310 - a fixed https URL
        items = json.loads(r.read().decode("utf-8")).get("appnews", {}).get("newsitems", [])
    return [i for i in items if isinstance(i, dict)]


def day(item: dict) -> dt.date:
    return dt.datetime.fromtimestamp(int(item["date"]), dt.timezone.utc).date()


def scan(items: list[dict], pattern: str = MATCH, since: dt.date | None = None, around: int = 90) -> list[dict]:
    """The announcements that match, newest first: date, gid, title, url and the text around each of the first three matches."""
    rx = re.compile(pattern, re.I)
    out = []
    for it in sorted(items, key=lambda i: int(i["date"]), reverse=True):
        if since is not None and day(it) < since:
            break
        text = plain(f"{it.get('title', '')}. {it.get('contents', '')}")
        hits, end = [], -1
        for m in rx.finditer(text):
            if m.start() < end:
                continue                       # inside the context already printed
            end = m.end() + around
            hits.append(text[max(0, m.start() - around):end])
        if hits:
            out.append({"date": day(it).isoformat(), "gid": str(it.get("gid")), "title": str(it.get("title", "")),
                        "url": str(it.get("url", "")), "matches": len(hits), "context": hits[:3]})
    return out


def record_problems(quotes) -> list[str]:
    """What is wrong with the form of a QUOTES.json, one line each: a record that says nothing must not pass as checked."""
    if not isinstance(quotes, list) or not quotes:
        return ["the record must be a non-empty list of announcements"]
    bad = []
    for n, q in enumerate(quotes, 1):
        q = q if isinstance(q, dict) else {}
        texts = q.get("quotes")
        try:
            dt.date.fromisoformat(q.get("date"))
        except (TypeError, ValueError):
            bad.append(f"announcement {n}: date must be YYYY-MM-DD")
        if not isinstance(q.get("appid"), int) or not re.fullmatch(r"\d+", str(q.get("gid"))) or not str(q.get("url")).endswith(f"/{q.get('gid')}"):
            bad.append(f"announcement {n}: needs appid, gid, and a url that ends with the gid")
        if not isinstance(texts, list) or not texts or not all(isinstance(t, str) and len(plain(t)) >= MIN_QUOTE for t in texts):
            bad.append(f"announcement {n}: quotes must be a non-empty list of texts of {MIN_QUOTE} or more characters")
    return bad


def check_quotes(quotes: list[dict], news: dict[int, list[dict]]) -> list[str]:
    """What is wrong with the quotes, one line each; empty when every quote stands in its announcement and date and title agree."""
    bad = []
    for q in quotes:
        where = f"{q.get('appid')} {q.get('gid')}"
        item = next((i for i in news.get(q.get("appid"), []) if str(i.get("gid")) == str(q.get("gid"))), None)
        if item is None:
            bad.append(f"{where}: no such announcement among the app's newest {COUNT} up to that day")
            continue
        if day(item).isoformat() != q.get("date"):
            bad.append(f"{where}: dated {day(item)}, the record says {q.get('date')}")
        if plain(str(item.get("title", ""))) != plain(str(q.get("title", ""))):
            bad.append(f"{where}: titled {plain(str(item.get('title', '')))!r}")
        if not q.get("quotes"):
            bad.append(f"{where}: the record quotes nothing")
        text = plain(str(item.get("contents", "")))
        bad += [f"{where}: not in the announcement: {s!r}" for s in q.get("quotes") or [] if plain(s) not in text or not plain(s)]
    return bad


def printable(text: str) -> str:
    """Announcements are other people's text: no control characters, so nothing in them can steer the terminal."""
    return re.sub(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]", " ", text)


def read_all(appids: list[int], until: dict[int, dt.date] | None = None) -> tuple[dict[int, list[dict]], list[str]]:
    """`until`: per app the day of the newest announcement that is needed."""
    def one(appid: int):
        try:
            return appid, fetch(appid, until=(until or {}).get(appid)), ""
        except (OSError, ValueError) as e:     # a network error is reported, not hidden
            return appid, [], f"{appid}: FETCH FAILED: {e}"
    with ThreadPoolExecutor(WORKERS) as ex:
        got = list(ex.map(one, appids))
    return {a: items for a, items, _ in got}, [e for *_, e in got if e]


def listed_appids(path: Path) -> list[int]:
    import yaml
    return [g["steam_appid"] for g in yaml.safe_load(path.read_text(encoding="utf-8"))["games"] if g.get("steam_appid")]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan")
    s.add_argument("--since", type=dt.date.fromisoformat, help="only announcements from this day on (YYYY-MM-DD)")
    s.add_argument("--match", default=MATCH, help="regular expression, upper and lower case alike")
    s.add_argument("--games", type=Path, help="take the Steam app ids from this game list")
    s.add_argument("appids", nargs="*", type=int)
    c = sub.add_parser("check")
    c.add_argument("quotes", type=Path)
    a = ap.parse_args(argv)
    if a.cmd == "scan":
        appids = list(dict.fromkeys(a.appids + (listed_appids(a.games) if a.games else [])))
        if not appids:
            ap.error("scan needs app ids or --games")
        try:
            re.compile(a.match)
        except re.error as e:
            ap.error(f"--match: {e}")
        news, errors = read_all(appids)
        for appid in appids:
            for h in scan(news[appid], a.match, a.since):
                print(printable(f"{appid}\t{h['date']}\t{h['title']}\t{h['url']}\t({h['matches']} matches)"))
                for t in h["context"]:
                    print(printable(f"    ... {t} ..."))
    else:
        try:
            quotes = json.loads(a.quotes.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            ap.error(f"{a.quotes}: {e}")
        errors = record_problems(quotes)
        if not errors:
            until: dict[int, dt.date] = {}
            for q in quotes:
                until[q["appid"]] = max(until.get(q["appid"], dt.date.min), dt.date.fromisoformat(q["date"]))
            news, errors = read_all(list(until), until)
            errors += check_quotes(quotes, news)
        if not errors:
            print(f"OK: {sum(len(q['quotes']) for q in quotes)} quotes stand in {len(quotes)} announcements")
    for e in errors:
        print(printable(e), file=sys.stderr)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
