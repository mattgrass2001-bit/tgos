#!/usr/bin/env python3
"""Validate data/games/games.yaml (schema tgos-games/1) and render docs/game-compatibility-matrix.md.

usage: python3 bench/gen_game_matrix.py [--games data/games/games.yaml] [--envs data/games/anticheat-test-environments.yaml]
                                        [--out docs/game-compatibility-matrix.md] [--check]
  --check   validate and verify that the Markdown file is up to date (exit 1 if not); writes nothing

Validation rules (errors abort): required fields present; status is one of the five categories; profile is null or a
defined profile; fully_verified only with an `evidence` list of existing repo paths; every non-fully_verified entry
has a non-empty blocker; at least one http(s) source; ids unique; last_reviewed is a date; every entry of `runs` (what TGOS itself has run)
names date, where (PHYSICAL or VIRTUAL), result and an existing evidence file. An entry of `reports` (what somebody told the
project about a title on TGOS, without a record of the run) names date, by, result and an existing evidence file; it never changes a status.
An entry of `trust_signals` (a publisher or anti-cheat maker naming Secure Boot, a TPM or attestation for the title) names kind,
signals, said, by, date and an http(s) source; its optional `rows` must be rows of docs/requirements-matrix.md, and the kind
required_on_linux needs the profile of a Linux path. Like a report, it never changes a status.
`steamos_only` (the anti-cheat lets the title run on Valve's SteamOS and refuses other Linux systems, D-150) names seen, by, date and an
http(s) source, and stands only on a pending title with a profile.
`launcher_ids` and `other_names` are checked by the rules of their reader, src/tgos/games.py: one id or name belongs to one title.
What an entry says of Valve's rating (`valve`) must be what the newest report saved with bench/valve_compat.py says (RAW_REPORTS), and a title
on Steam is platform_requirements_satisfied only if that report rates it Playable or Verified on SteamOS (D-151). So after a new set of
reports was saved, this program names every title whose rating changed.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "src"))
from tgos.games import LAUNCHERS, name_key  # noqa: E402  - the reader of launcher_ids and other_names
SCHEMA = "tgos-games/1"
STATUSES = OrderedDict([
    ("fully_verified", ("Fully verified",
                        "TGOS ran the title end-to-end - install, launch, anti-cheat initialized, a whole match "
                        "played in an anti-cheat-protected online session - in Protected Gaming Mode, with saved "
                        "evidence. An executable that merely launches never qualifies, and neither does a room "
                        "that was joined for seconds.")),
    ("platform_requirements_satisfied", ("Platform requirements satisfied",
                                         "The publisher has enabled a Linux path for the title's anti-cheat (native client or "
                                         "Proton runtime, confirmed by a primary source such as Valve's SteamOS rating) and TGOS "
                                         "meets every platform requirement that path publishes. Not run end-to-end by TGOS.")),
    ("pending_publisher_authorization", ("Pending publisher authorization",
                                         "The anti-cheat has a Linux path TGOS can satisfy (EAC legacy or Linux v2, BattlEye's "
                                         "Proton runtime, or its maker's own under Proton, as other titles show) but the publisher has not "
                                         "enabled it for this title, withdrew it, or lets it run only on Valve's SteamOS. TGOS is not SteamOS and "
                                         "never says it is (D-150), so there too only the publisher can open the title.")),
    ("blocked_proprietary_os_dependency", ("Blocked: proprietary OS dependency",
                                           "The anti-cheat requires a Windows kernel driver and/or Windows-specific attestation "
                                           "(e.g. Microsoft Azure Attestation of a Windows boot) and its vendor offers no Linux "
                                           "path. OS engineering cannot remove this; only the vendor can.")),
    ("not_tested", ("Not tested / unresolved",
                    "Evidence is missing or contradictory.")),
])
AC_NAMES = {
    "easy-anti-cheat": "Easy Anti-Cheat", "battleye": "BattlEye", "ricochet": "RICOCHET", "vanguard": "Riot Vanguard",
    "faceit": "FACEIT AC", "javelin": "EA Javelin", "vac": "Valve Anti-Cheat", "gameguard": "nProtect GameGuard",
    "xigncode": "XIGNCODE3", "denuvo-anti-cheat": "Denuvo Anti-Cheat", "hyperion": "Hyperion (Byfron)",
    "ace": "Anti-Cheat Expert (ACE)", "kss": "Krafton Security Services", "nexon-game-security": "Nexon Game Security",
    "netease-game-security": "NetEase Game Security", "blizzard-warden": "Warden (Blizzard)",
    "elytra": "Elytra", "hoyokprotect": "HoYoKProtect", "ironshield": "IronShield", "exens": "EXENS", "anybrain": "Anybrain",
}
# Valve's reports as bench/valve_compat.py saved them; for each app the one fetched last counts.
RAW_REPORTS = ("evidence/*/valve/valve-*.json", "evidence/*/sources/valve/valve-*.json")
# What a publisher or an anti-cheat's maker says about the proof of a PC's state that TGOS is built to give (field `trust_signals`).
TRUST_SIGNALS = OrderedDict([("secure_boot", "Secure Boot"), ("tpm", "TPM 2.0"), ("attestation", "attestation")])
TRUST_KINDS = OrderedDict([
    ("said_missing_on_linux", ("Says Linux lacks it",
                               "The publisher or its anti-cheat's maker said that Linux cannot prove this about a PC. TGOS's Protected "
                               "Gaming Mode gives a verifier this kind of proof (Secure Boot, a TPM 2.0 and a measured boot it "
                               "can check; what TGOS does not cover is in the requirement row named), but no verifier of this publisher "
                               "checks a TGOS PC, so only the publisher can close the gap.")),
    ("required_on_windows", ("Requires it on Windows",
                             "The publisher requires it of Windows PCs, and the title has no Linux path that asks for it or accepts a "
                             "proof of it from Linux. TGOS's verdict for its Protected Gaming Mode needs the same firmware features "
                             "(Secure Boot and a TPM 2.0), but that does not open the title on Linux.")),
    ("required_on_linux", ("Requires it on Linux",
                           "The anti-cheat's Linux path asks for it. TGOS's own verifier finds the published requirements met on one "
                           "physical PC (DEVELOPMENT.md E-064).")),
])
REQUIREMENT_ROWS = REPO / "docs/requirements-matrix.md"
REQUIRED = ("id", "title", "publisher", "anti_cheat", "profile", "status", "blocker", "sources", "last_reviewed")
OPTIONAL = ("steam_appid", "valve", "linux_path", "trust_signals", "steamos_only", "aliases", "other_names", "launcher_ids", "played_via_steam_appid", "runs",
            "reports", "evidence", "offline_play", "notes", "proton")
WEB = re.compile(r"https?://[^\s|<>\"/]+\.[^\s|<>\"]+")       # an address that a table of the matrix can hold
VALVES_PROTON = re.compile(r"Proton (Experimental|Hotfix|\d+\.\d+(-\d+)?)")          # D-150: no other maker's
# Another maker's Proton, by its name or by a name that follows or stands before "Proton" ("Proton GE", "Proton-Sarek", "GE-Proton"), and what claims to be Valve's system
OTHER_PROTON = re.compile(r"\bProton[ -]?(?!Experimental|Hotfix|EasyAntiCheat|BattlEye)[A-Z]|"
                          r"(?i:\w-proton|\w+proton\b|\bge ?proton|\bproton-|\bproton[ \d.-]*ge\b|glorious|eggroll|cachyos|sarek|steamdeck ?=|steamos ?=|steamos mode|set steam(deck|os))")
STEAM_APP = re.compile(r"^https://store\.steampowered\.com/(?:app/(\d+)|saleaction/ajaxgetdeckappcompatibilityreport\?nAppID=(\d+))")


def load(path: Path) -> dict:
    with path.open(encoding="utf-8") as f:
        return yaml.safe_load(f)


def requirement_rows(path: Path = REQUIREMENT_ROWS) -> set[str]:
    """The row ids of docs/requirements-matrix.md (lines that start with `| **ID** |`)."""
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return set()
    return set(re.findall(r"^\| \*\*([A-Za-z0-9-]+)\*\* \|", text, re.M))


def validate_trust(g: dict, where: str, rows: set[str]) -> list[str]:
    """Check the optional `trust_signals` list of one title."""
    trust = g.get("trust_signals")
    if trust is None:
        return []
    if not isinstance(trust, list) or not trust:
        return [f"{where}: trust_signals must be a non-empty list"]
    errs = []
    for t in trust:
        t = t if isinstance(t, dict) else {}
        sig = t.get("signals")
        if not isinstance(t.get("kind"), str) or t["kind"] not in TRUST_KINDS or not isinstance(sig, list) or not sig \
                or not all(isinstance(x, str) and x in TRUST_SIGNALS for x in sig) \
                or len(set(sig)) != len(sig) or not str(t.get("said") or "").strip() or not str(t.get("by") or "").strip() \
                or not isinstance(t.get("date"), dt.date) or not str(t.get("source") or "").startswith(("https://", "http://")):
            errs.append(f"{where}: a trust_signals entry needs kind ({', '.join(TRUST_KINDS)}), signals ({', '.join(TRUST_SIGNALS)}), "
                        "said, by, date and an http(s) source")
            continue
        named = t.get("rows", [])
        if not isinstance(named, list) or any(not isinstance(r, str) or r not in rows for r in named):
            errs.append(f"{where}: trust_signals rows must be rows of docs/requirements-matrix.md, got {named!r}")
        if t["kind"] == "required_on_linux" and g.get("profile") is None:
            errs.append(f"{where}: trust_signals kind required_on_linux needs the profile of the title's Linux path")
    return errs


def raw_reports(root: Path = REPO) -> dict[int, dict]:
    """Steam app id -> {path (from the repository's root), fetched (UTC), summary} of the newest saved Valve report."""
    out: dict[int, dict] = {}
    for p in sorted(p for pattern in RAW_REPORTS for p in root.glob(pattern)):
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            new = {"path": p.relative_to(root).as_posix(), "fetched": dt.datetime.fromisoformat(d["fetched_utc"]), "summary": d["summary"]}
            appid = int(d["summary"]["appid"])
        except (OSError, ValueError, KeyError, TypeError) as e:
            raise SystemExit(f"{p}: not a report of bench/valve_compat.py: {e}") from e
        if appid not in out or new["fetched"] > out[appid]["fetched"]:
            out[appid] = new
    return out


def refusal_token(summary: dict) -> str | None:
    """Valve's reason for "unsupported" on SteamOS, if it names the anti-cheat or SteamOS itself."""
    return next((t for t in summary["steamos"]["tokens"] if "AntiCheat" in t or "DoesNotSupport" in t), None)


def validate_valve(g: dict, where: str, raw: dict[int, dict]) -> list[str]:
    """Compare the entry's `valve` with the newest saved report of its Steam app."""
    appid, v = g.get("steam_appid"), g.get("valve") or {}
    if appid is not None and (not isinstance(appid, int) or isinstance(appid, bool) or appid <= 0) or not isinstance(v, dict):
        return [f"{where}: steam_appid must be a Steam app's number and valve a mapping"]
    sources = g.get("sources") if isinstance(g.get("sources"), list) else []
    named = {int(m[1] or m[2]) for m in map(STEAM_APP.match, map(str, sources)) if m} - {g.get("played_via_steam_appid")}
    if named and appid not in named:           # without its number, or with another title's, a title on Steam would escape the comparison
        return [f"{where}: the sources name Steam app {', '.join(map(str, sorted(named)))}, steam_appid is {appid}"]
    r = raw.get(appid)
    if r is None:
        return [f"{where}: no saved Valve report for app {appid} ({RAW_REPORTS[0]})"] if appid else []
    s = r["summary"]
    errs = [f"{where}: valve.{k} is {v.get(k)!r}, {r['path']} says {want!r}"
            for k, want in (("steamos", s["steamos"]["category"]), ("deck", s["deck"]["category"]), ("token", refusal_token(s))) if v.get(k) != want]
    if g.get("status") == "platform_requirements_satisfied" and s["steamos"]["category"] not in ("playable", "verified"):
        errs.append(f"{where}: platform_requirements_satisfied, but {r['path']} rates it {s['steamos']['category']} on SteamOS (D-151)")
    return errs


def validate_steamos_only(g: dict, where: str) -> list[str]:
    s = g.get("steamos_only")
    if s is None:
        return []
    if not isinstance(s, dict) or not str(s.get("seen") or "").strip() or not str(s.get("by") or "").strip() \
            or not isinstance(s.get("date"), dt.date) or not WEB.fullmatch(str(s.get("source") or "")):
        return [f"{where}: steamos_only needs seen, by, date and an http(s) source"]
    if g.get("status") != "pending_publisher_authorization" or g.get("profile") is None:
        return [f"{where}: steamos_only belongs to a pending_publisher_authorization title with a profile"]
    return []


def validate_notes(g: dict, where: str) -> list[str]:
    """`notes`, `proton` and `offline_play`: what a player is told word for word, each with who says it."""
    errs, notes, proton, part = [], g.get("notes"), g.get("proton"), g.get("offline_play")

    def plain(x) -> bool:
        """Text that a player's screen and the matrix show as it is: no control characters, no other maker's Proton, whatever store it is about, and no setting that claims
        SteamOS (D-150). After "Proton" stands one of Valve's own versions or an ordinary word."""
        return isinstance(x, str) and bool(x.strip()) and x.isprintable() and not OTHER_PROTON.search(x)

    def sourced(x) -> bool:
        return (isinstance(x, dict) and plain(x.get("by")) and type(x.get("date")) is dt.date and dt.date(2020, 1, 1) <= x["date"] <= dt.date.today()
                and bool(WEB.fullmatch(str(x.get("source") or ""))) and ")" not in x["source"])
    if notes is not None and (not isinstance(notes, list) or not notes or not all(
            sourced(n) and plain(n.get("say")) and re.fullmatch(r"[A-Z][^\n`]{10,160}\.", n["say"]) and n.get("store", "steam") in ("steam", "epic", "gog", "riot", "ubisoft")
            and (n.get("on_crash", True) is True or n["on_crash"] == "at-start") and not n.keys() - {"say", "store", "on_crash", "by", "date", "source"} for n in notes)):
        errs.append(f"{where}: each of its notes needs say (one or two sentences), by, date and an http(s) source, and may name a store or say on_crash: true or at-start")
    if proton is not None and (not sourced(proton) or not VALVES_PROTON.fullmatch(str(proton.get("use") or "")) or proton.keys() - {"use", "by", "date", "source"}
                               or not g.get("steam_appid") or g.get("status") not in ("fully_verified", "platform_requirements_satisfied") or g.get("profile") == "native-linux"):
        errs.append(f"{where}: proton needs use (one of Valve's own versions), by, date and an http(s) source, and an open title on Steam that runs through Proton")
    if part is not None and (not plain(part) or g.get("steamos_only") or g.get("status") not in ("pending_publisher_authorization", "blocked_proprietary_os_dependency")):
        errs.append(f"{where}: offline_play names a part of a title whose online play is closed on Linux")
    return errs


def validate_aliases(games: list[dict]) -> list[str]:
    """`aliases`: other names a player may type into `tgos games --find`. One name means one title."""
    errs, seen = [], {}
    for g in games:
        names = g.get("aliases")
        if names is not None and (not isinstance(names, list) or not names or not all(isinstance(n, str) and n.strip() for n in names)):
            errs.append(f"{g.get('id')}: aliases must be a non-empty list of names (quote a number)")
            continue
        for n in names or []:
            if seen.setdefault(n.casefold(), g.get("id")) != g.get("id"):
                errs.append(f"{g.get('id')}: the alias {n!r} is also {seen[n.casefold()]}'s")
    return errs


def validate_launchers(games: list[dict]) -> list[str]:
    """`launcher_ids` and `other_names`, as `tgos games` reads them (tgos.games): the ids are quoted texts under a launcher that it knows, and
    one id, or one full name (compared as tgos.games.name_key does), means one title."""
    errs, seen = [], {}
    for g in games:
        gid, ids, names = g.get("id"), g.get("launcher_ids"), g.get("other_names")
        for launcher, values in (ids.items() if isinstance(ids, dict) else [("", None)] if ids is not None else []):
            if launcher not in LAUNCHERS or not isinstance(values, list) or not values or not all(isinstance(v, str) and v == v.strip() != "" for v in values):
                errs.append(f"{gid}: launcher_ids must map {', '.join(LAUNCHERS)} to non-empty lists of quoted ids")
                continue
            for v in values:
                if seen.setdefault((launcher, v), gid) != gid:
                    errs.append(f"{gid}: the {launcher} id {v!r} is also {seen[launcher, v]}'s")
        if names is not None and (not isinstance(names, list) or not names or not all(isinstance(n, str) and name_key(n) for n in names)):
            errs.append(f"{gid}: other_names must be a non-empty list of names (quote a number)")
            names = []
        for n in [str(g.get("title") or ""), *(names or [])]:
            if seen.setdefault(("name", name_key(n)), gid) != gid:
                errs.append(f"{gid}: the name {n!r} is also {seen['name', name_key(n)]}'s")
    return errs


def validate(doc: dict, raw: dict[int, dict] | None = None) -> list[str]:
    """`raw`: the saved Valve reports, or None to read them from the repository."""
    errs = []
    rows = requirement_rows()
    raw = raw_reports() if raw is None else raw
    if doc.get("schema") != SCHEMA:
        errs.append(f"schema must be {SCHEMA}")
    profiles = doc.get("profiles") or {}
    for pid, p in profiles.items():
        if not isinstance(p, dict) or not isinstance(p.get("checks"), list) or not p.get("title"):
            errs.append(f"profile {pid}: needs title and a checks list")
    ids = Counter()
    for i, g in enumerate(doc.get("games") or []):
        where = f"game #{i + 1} ({g.get('id', '?')})"
        for k in REQUIRED:
            if k not in g:
                errs.append(f"{where}: missing {k}")
        errs += [f"{where}: unknown field {k!r}" for k in g if k not in REQUIRED + OPTIONAL]
        ids[g.get("id")] += 1
        if g.get("status") not in STATUSES:
            errs.append(f"{where}: status {g.get('status')!r} not one of {list(STATUSES)}")
        if g.get("profile") is not None and g.get("profile") not in profiles:
            errs.append(f"{where}: unknown profile {g.get('profile')!r}")
        if g.get("status") == "fully_verified":
            ev = g.get("evidence") or []
            if not ev or not all((REPO / e).exists() for e in ev):
                errs.append(f"{where}: fully_verified needs an evidence list of existing repo paths")
        elif not str(g.get("blocker") or "").strip():
            errs.append(f"{where}: blocker text required unless fully_verified")
        for r in g.get("runs") or []:
            ev = str((r if isinstance(r, dict) else {}).get("evidence") or "")
            if not isinstance(r, dict) or not isinstance(r.get("date"), dt.date) or not str(r.get("where") or "").startswith(("PHYSICAL", "VIRTUAL")) \
                    or not str(r.get("result") or "").strip() or not ev or not (REPO / ev).is_file():
                errs.append(f"{where}: a run needs date, where (PHYSICAL or VIRTUAL ...), result and an existing evidence file")
        reports = g.get("reports") or []
        if not isinstance(reports, list):
            errs.append(f"{where}: reports must be a list")
            reports = []
        for r in reports:
            r = r if isinstance(r, dict) else {}
            ev = (REPO / str(r.get("evidence") or "-")).resolve()
            if not isinstance(r.get("date"), dt.date) or not str(r.get("by") or "").strip() or not str(r.get("result") or "").strip() \
                    or not ev.is_file() or (REPO / "evidence").resolve() not in ev.parents:
                errs.append(f"{where}: a report needs date, by, result and an existing evidence file under evidence/")
        errs += validate_trust(g, where, rows)
        errs += validate_steamos_only(g, where)
        errs += validate_notes(g, where)
        errs += validate_valve(g, where, raw)
        if not any(str(s).startswith(("https://", "http://")) for s in g.get("sources") or []):
            errs.append(f"{where}: at least one http(s) source required")
        if not isinstance(g.get("last_reviewed"), dt.date):
            errs.append(f"{where}: last_reviewed must be a YYYY-MM-DD date")
        if not isinstance(g.get("anti_cheat"), list) or not g.get("anti_cheat"):
            errs.append(f"{where}: anti_cheat must be a non-empty list")
        if g.get("status") == "platform_requirements_satisfied" and g.get("profile") is None:
            errs.append(f"{where}: platform_requirements_satisfied needs the profile of the Linux path")
        if g.get("status") == "blocked_proprietary_os_dependency" and g.get("profile") is not None:
            errs.append(f"{where}: blocked titles have no Linux path, profile must be null")
    errs += validate_aliases(doc.get("games") or [])
    errs += validate_launchers(doc.get("games") or [])
    for k, n in ids.items():
        if n > 1:
            errs.append(f"duplicate id {k}")
    return errs


def md_escape(s) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def ac_label(ids: list[str]) -> str:
    return ", ".join(AC_NAMES.get(a, a) for a in ids)


def valve_cell(g: dict) -> str:
    v = g.get("valve") or {}
    if not v:
        return "not on Steam"
    if "steamos" not in v and "deck" not in v:
        return v.get("note", "n/a")
    s = f"SteamOS {v.get('steamos', '?')} / Deck {v.get('deck', '?')}"
    if v.get("token"):
        s += f" (`{v['token']}`)"
    if v.get("note"):
        s += f"; {v['note']}"
    return s


def valve_report(g: dict, raw: dict[int, dict]) -> str:
    r = raw.get(g.get("steam_appid"))
    return f". Valve's report, saved {r['fetched'].date()}: [{Path(r['path']).name}](../{r['path']})" if r else ""


def render(doc: dict, envs: dict | None, games_rel: str, raw: dict[int, dict] | None = None) -> str:
    raw = raw_reports() if raw is None else raw
    games = doc.get("games") or []
    profiles = doc.get("profiles") or {}
    by_status = Counter(g["status"] for g in games)
    verified = sorted((g for g in games if g["status"] == "fully_verified"), key=lambda g: g["title"].lower())
    # titles run with their anti-cheat: a fully verified one, or one whose path has no platform checks (the earlier eac-linux-v2 run was the launcher only)
    ran_ac = sum(1 for g in games if g.get("runs") and (g["status"] == "fully_verified" or g.get("profile") != "eac-linux-v2"))
    banner = ((f"> **{len(verified)} title{'s' if len(verified) != 1 else ''} fully verified: "
               + ", ".join(md_escape(g["title"]) for g in verified) + ".** A whole match in an anti-cheat-protected online session "
               "was recorded in Protected Gaming Mode on one physical PC ([below](#run-on-tgos)); no other title has one. ")
              if verified else "> **Nothing here is fully verified.** No title has a recorded whole match on TGOS. ")
    out = [
        "# TGOS game compatibility matrix",
        "",
        f"<!-- GENERATED by bench/gen_game_matrix.py from {games_rel} - edit the YAML, not this file. -->",
        "",
        f"{len(games)} notable multiplayer titles, reviewed {max(str(g['last_reviewed']) for g in games)}. "
        "This matrix separates three different reasons a game does not run on Linux - **technical incompatibility**, "
        "**platform security deficiency** and **publisher authorization**.",
        "",
        banner + f"{ran_ac} titles have been run with their anti-cheat on one "
        "physical PC ([below](#run-on-tgos)). "
        + ("What people reported without a record of the run ([below](#reported-not-recorded)) counts for nothing here. "
           if any(g.get("reports") for g in games) else "")
        + trust_sentence(games)
        + "TGOS's Protected Gaming "
        "Mode meets the EAC Linux v2 platform checks on that PC (`met`, DEVELOPMENT.md E-064) and on the lab's VIRTUAL TPMs "
        "(`met_on_virtual_tpm`), as TGOS's own verifier judges them; Epic's server verdict on a TGOS PC has not been seen in a record. "
        "A Valve SteamOS/Steam Deck rating is evidence about a title's Linux "
        "anti-cheat path on Valve's hardware, not proof that it works on TGOS.",
        "",
        "## Summary",
        "",
        "| Status | Titles |",
        "|---|---|",
    ]
    for st, (label, _) in STATUSES.items():
        out.append(f"| {label} (`{st}`) | {by_status.get(st, 0)} |")
    out += ["", "## Status categories", ""]
    for st, (label, text) in STATUSES.items():
        out.append(f"- **{label}** (`{st}`): {text}")
    out += ["",
            "What \"TGOS meets the platform requirements\" rests on: for `eac-linux-v2`, every check that counts in TGOS's EAC v2 "
            "verdict (TGOS's 12 checks for Epic's published requirements, K-6 and PM-2), met in Protected Gaming Mode on one physical PC "
            "(DEVELOPMENT.md E-064, TGOS 0.1.7) and in the lab on a VIRTUAL TPM (latest release test); since 0.1.9 the verdict "
            "also counts K-10 (the kernel and initrd of a published release, D-106), which has passed once on a physical PC, with "
            "`dev`'s agent and verifier judging an installed 0.1.8 (E-282). "
            "For `proton-runtime` and "
            "`native-linux` no vendor publishes platform requirements, so TGOS checks the preconditions the Proton path "
            "itself needs, in Protected Gaming Mode: unprivileged user namespaces (pressure-vessel), `/dev/ntsync`, Wine's "
            "cross-process memory access under Yama `ptrace_scope=1`, and Direct3D 9-12 with pixel read-back through the real "
            "Proton stack (Steam Linux Runtime, Proton's Wine, DXVK, VKD3D-Proton: DEVELOPMENT.md, latest release test) - see "
            "docs/performance.md (lab VM, VIRTUAL; software rendering)."]
    ran = sorted(((r, g) for g in games for r in g.get("runs") or []), key=lambda x: (str(x[0]["date"]), x[1]["title"].lower()))
    if ran:
        out += ["", "## Run on TGOS", "",
                "What TGOS itself has run. A run does not change a title's status; only a whole match in a protected session does.", "",
                "| Date | Title | Where | What happened | Evidence |", "|---|---|---|---|---|"]
        out += [f"| {r['date']} | {md_escape(g['title'])} ({ac_label(g['anti_cheat'])}) | {md_escape(r['where'])} | {md_escape(r['result'])} | "
                f"[record](../{r['evidence']}) |" for r, g in ran]
    told = sorted(((r, g) for g in games for r in g.get("reports") or []), key=lambda x: (str(x[0]["date"]), x[1]["title"].lower()))
    if told:
        out += ["", "## Reported, not recorded", "",
                "What somebody told the project about a title on TGOS, without a record of the run (no log, no version, no named machine). "
                "A report is not a run and never changes a title's status.", "",
                "| Date | Title | Reported by | What was reported | Record |", "|---|---|---|---|---|"]
        out += [f"| {r['date']} | {md_escape(g['title'])} ({ac_label(g['anti_cheat'])}) | {md_escape(r['by'])} | {md_escape(r['result'])} | "
                f"[record](../{r['evidence']}) |" for r, g in told]
    out += ["", "## Requirement profiles", "",
            "A profile lists the TGOS checks (see `tgos status`) that the title's Linux anti-cheat path requires. "
            "`null` = no Linux path exists.", "",
            "| Profile | Meaning | TGOS checks |", "|---|---|---|"]
    for pid, p in profiles.items():
        out.append(f"| `{pid}` | {md_escape(p['title'])} | {', '.join(p['checks']) or 'none published'} |")
    out += ["", "## Matrix", "",
            "| Title | Publisher | Anti-cheat | Linux path profile | Valve rating (newest saved report) | Status |",
            "|---|---|---|---|---|---|"]
    order = {s: i for i, s in enumerate(STATUSES)}
    for g in sorted(games, key=lambda g: (order[g["status"]], g["title"].lower())):
        out.append(f"| {md_escape(g['title'])} | {md_escape(g['publisher'])} | {ac_label(g['anti_cheat'])} | "
                   f"{('`' + g['profile'] + '`') if g.get('profile') else 'none'} | {md_escape(valve_cell(g))} | "
                   f"**{STATUSES[g['status']][0]}**{' (SteamOS only)' if g.get('steamos_only') else ''} |")
    out += render_steamos_only(games)
    out += render_notes(games)
    out += render_trust(games)
    out += ["", "## Blockers and sources", "",
            "Per title: the precise blocker and the sources it rests on (primary first). Valve compatibility reports "
            "were fetched with `bench/valve_compat.py`; the newest saved one of a title is linked, and the table above repeats it.", ""]
    for st, (label, _) in STATUSES.items():
        sel = [g for g in games if g["status"] == st]
        if not sel:
            continue
        out += [f"### {label}", ""]
        for g in sorted(sel, key=lambda g: g["title"].lower()):
            out.append(f"**{g['title']}** ({ac_label(g['anti_cheat'])}) - {md_escape(g['blocker'])}")
            out.append("")
            out.append("Sources: " + "; ".join(f"<{s}>" for s in g.get("sources") or []) +
                       valve_report(g, raw) + f". Reviewed {g['last_reviewed']}.")
            out.append("")
    out += ["## What would move a title up", "",
            "- **pending_publisher_authorization -> platform_requirements_satisfied**: the publisher enables the "
            "anti-cheat's Linux path for the title (EAC: activate the Linux client module or adopt EAC Linux v2; "
            "BattlEye: request the per-title Proton configuration). Nothing on the OS side can or may substitute for "
            "that step - doing so would be circumvention.",
            "- **platform_requirements_satisfied -> fully_verified**: a TGOS maintainer with a legitimately owned copy "
            "and account runs the title end-to-end on physical TGOS hardware in Protected Gaming Mode (install, "
            "launch, anti-cheat initialized, a whole match in a protected online session), records the evidence listed in "
            "docs/performance.md (physical protocol), and adds an `evidence:` list to the YAML entry.",
            "- **blocked_proprietary_os_dependency**: only the vendor can change this (a Linux-native component and a "
            "Linux-aware attestation verifier, as Epic did with EAC Linux v2).",
            "- **not_tested**: an end-to-end test, or a publisher/vendor statement that resolves the contradiction.", ""]
    if envs:
        out += render_envs(envs)
    return "\n".join(out).rstrip() + "\n"


def trust_sentence(games: list[dict]) -> str:
    """One sentence of the header: how many titles have a publisher statement about Secure Boot, a TPM or attestation."""
    named = [g for g in games if g.get("trust_signals")]
    if not named:
        return ""
    missing = sum(1 for g in named if any(t["kind"] == "said_missing_on_linux" for t in g["trust_signals"]))
    return (f"For {len(named)} titles a publisher or an anti-cheat's maker names Secure Boot, a TPM or attestation, or, as we read it, the "
            f"proof they give; for {missing} of them it said that Linux cannot give that proof "
            "([below](#where-a-publisher-names-secure-boot-tpm-or-attestation)). ")


def render_steamos_only(games: list[dict]) -> list[str]:
    """The section of the titles that run on Valve's SteamOS and refuse other Linux systems. Empty when there is none."""
    sel = sorted((g for g in games if g.get("steamos_only")), key=lambda g: g["title"].lower())
    if not sel:
        return []
    return ["", "## Only on Valve's SteamOS", "",
            "The anti-cheat of these titles was seen to let them run on Valve's SteamOS and to refuse other Linux systems. Some players get past "
            "that by telling the game that their system is SteamOS or a Steam Deck (a launch option, or a Proton build that does it). TGOS does not "
            "ship, set or recommend that: it tells an anti-cheat something false about the PC (D-150). Only the publisher can open these titles.", "",
            "| Title | Anti-cheat | What was seen | By, date |", "|---|---|---|---|",
            *(f"| {md_escape(g['title'])} | {ac_label(g['anti_cheat'])} | {md_escape(g['steamos_only']['seen'])} | "
              f"[{md_escape(g['steamos_only']['by'])}, {g['steamos_only']['date']}]({g['steamos_only']['source']}) |" for g in sel)]


def render_notes(games: list[dict]) -> list[str]:
    """The section of `offline_play`, `notes` and `proton`: what a player is told about one title besides its status. Empty when no title has one."""
    rows = []
    for g in sorted(games, key=lambda g: g["title"].lower()):
        if g.get("offline_play"):
            rows.append((g, f"Its {g['offline_play']} runs without the anti-cheat", "see [Blockers and sources](#blockers-and-sources)"))
        rows += [(g, n["say"] + (f" (the copy from the store `{n['store']}`)" if n.get("store") else ""), f"[{md_escape(n['by'])}, {n['date']}]({n['source']})") for n in g.get("notes") or []]
        if p := g.get("proton"):
            rows.append((g, f"Valve chose {p['use']} for it", f"[{md_escape(p['by'])}, {p['date']}]({p['source']})"))
    if not rows:
        return []
    return ["", "## What else a player is told", "",
            "`tgos games` and the dashboard's page Games say this about a title besides its status. None of it was tried on TGOS unless the table [Run on TGOS](#run-on-tgos) names it.", "",
            "| Title | What TGOS says | By, date |", "|---|---|---|", *(f"| {md_escape(g['title'])} | {md_escape(say)} | {by} |" for g, say, by in rows)]


def render_trust(games: list[dict]) -> list[str]:
    """The section of `trust_signals` statements, by kind, then title. Empty when no title has one."""
    rows = [(t, g) for g in games for t in g.get("trust_signals") or []]
    if not rows:
        return []
    kinds = list(TRUST_KINDS)
    rows.sort(key=lambda x: (kinds.index(x[0]["kind"]), x[1]["title"].lower(), str(x[0]["date"])))
    out = ["", "## Where a publisher names Secure Boot, TPM or attestation", "",
           "What a publisher or an anti-cheat's maker said about the proof of a PC's state that TGOS gives. Words in "
           "quotation marks are theirs, as the source gives them; the rest of a cell is our summary. Which of Secure Boot, TPM and "
           "attestation a statement is about is our reading of it. A statement changes no status.", ""]
    for k, (label, text) in TRUST_KINDS.items():
        out.append(f"- **{label}** (`{k}`): {text}")
    out += ["", "| Title | Status | What they ask | Of | What was said | By, date | Requirement rows |", "|---|---|---|---|---|---|---|"]
    for t, g in rows:
        named = ", ".join(f"`{r}`" for r in t.get("rows") or []) or "-"
        out.append(f"| {md_escape(g['title'])} | {STATUSES[g['status']][0]} | {TRUST_KINDS[t['kind']][0]} | "
                   f"{', '.join(TRUST_SIGNALS[x] for x in t['signals'])} | {md_escape(t['said'])} | "
                   f"[{md_escape(t['by'])}, {t['date']}]({t['source']}) | {named} |")
    return out


def render_envs(envs: dict) -> list[str]:
    out = ["## Officially available anti-cheat test environments", "",
           md_escape(envs.get("intro", "")), "",
           "| Environment | Vendor | What it offers | Access | TGOS status |", "|---|---|---|---|---|"]
    for e in envs.get("environments") or []:
        out.append(f"| {md_escape(e['name'])} | {md_escape(e['vendor'])} | {md_escape(e['offers'])} | "
                   f"{md_escape(e['access'])} | **{md_escape(e['tgos_status'])}** |")
    out.append("")
    for e in envs.get("environments") or []:
        out.append(f"- **{e['name']}**: {md_escape(e.get('notes', ''))} Sources: " +
                   "; ".join(f"<{s}>" for s in e.get("sources") or []))
    out.append("")
    if envs.get("conclusion"):
        out += [md_escape(envs["conclusion"]), ""]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--games", default=str(REPO / "data/games/games.yaml"))
    ap.add_argument("--envs", default=str(REPO / "data/games/anticheat-test-environments.yaml"))
    ap.add_argument("--out", default=str(REPO / "docs/game-compatibility-matrix.md"))
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    doc = load(Path(a.games))
    errs = validate(doc)
    if errs:
        print("games.yaml validation failed:\n  " + "\n  ".join(errs), file=sys.stderr)
        return 2
    envs = load(Path(a.envs)) if Path(a.envs).exists() else None
    try:
        rel = str(Path(a.games).resolve().relative_to(REPO)).replace("\\", "/")
    except ValueError:
        rel = a.games
    md = render(doc, envs, rel)
    if a.check:
        cur = Path(a.out).read_text(encoding="utf-8") if Path(a.out).exists() else ""
        if cur != md:
            print(f"{a.out} is out of date (run bench/gen_game_matrix.py)", file=sys.stderr)
            return 1
        print(f"OK: {len(doc['games'])} games valid, {a.out} up to date")
        return 0
    Path(a.out).write_text(md, encoding="utf-8", newline="\n")
    print(f"wrote {a.out}: {len(doc['games'])} games; " +
          ", ".join(f"{k}={v}" for k, v in Counter(g['status'] for g in doc['games']).items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
