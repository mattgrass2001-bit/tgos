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
"""
from __future__ import annotations

import argparse
import datetime as dt
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
SCHEMA = "tgos-games/1"
STATUSES = OrderedDict([
    ("fully_verified", ("Fully verified",
                        "TGOS ran the title end-to-end - install, launch, anti-cheat initialised, a whole match "
                        "played in an anti-cheat-protected online session - in Protected Gaming Mode, with saved "
                        "evidence. An executable that merely launches never qualifies, and neither does a room "
                        "that was joined for seconds.")),
    ("platform_requirements_satisfied", ("Platform requirements satisfied",
                                         "The publisher has enabled a Linux path for the title's anti-cheat (native client or "
                                         "Proton runtime, confirmed by a primary source such as Valve's SteamOS rating) and TGOS "
                                         "meets every platform requirement that path publishes. Not run end-to-end by TGOS.")),
    ("pending_publisher_authorization", ("Pending publisher authorization",
                                         "The anti-cheat has a Linux path TGOS can satisfy (EAC legacy or Linux v2, BattlEye's "
                                         "Proton runtime) but the publisher has not enabled it for this title, or withdrew it.")),
    ("blocked_proprietary_os_dependency", ("Blocked: proprietary OS dependency",
                                           "The anti-cheat requires a Windows kernel driver and/or Windows-specific attestation "
                                           "(e.g. Microsoft Azure Attestation of a Windows boot) and its vendor offers no Linux "
                                           "path. OS engineering cannot remove this; only the vendor can.")),
    ("not_tested", ("Not tested / unresolved",
                    "Evidence is missing or contradictory. TGOS makes no claim.")),
])
AC_NAMES = {
    "easy-anti-cheat": "Easy Anti-Cheat", "battleye": "BattlEye", "ricochet": "RICOCHET", "vanguard": "Riot Vanguard",
    "faceit": "FACEIT AC", "javelin": "EA Javelin", "vac": "Valve Anti-Cheat", "gameguard": "nProtect GameGuard",
    "xigncode": "XIGNCODE3", "denuvo-anti-cheat": "Denuvo Anti-Cheat", "hyperion": "Hyperion (Byfron)",
    "ace": "Anti-Cheat Expert (ACE)", "kss": "Krafton Security Services", "nexon-game-security": "Nexon Game Security",
    "netease-game-security": "NetEase Game Security", "blizzard-warden": "Warden (Blizzard)",
}
# What a publisher or an anti-cheat's maker says about the proof of a PC's state that TGOS is built to give (field `trust_signals`).
TRUST_SIGNALS = OrderedDict([("secure_boot", "Secure Boot"), ("tpm", "TPM 2.0"), ("attestation", "attestation")])
TRUST_KINDS = OrderedDict([
    ("said_missing_on_linux", ("Says Linux lacks it",
                               "The publisher or its anti-cheat's maker said that Linux cannot prove this about a PC. TGOS's Protected "
                               "Gaming Mode is built to give a verifier this kind of proof (Secure Boot, a TPM 2.0 and a measured boot it "
                               "can check; what TGOS does not cover is in the requirement row named), but no verifier of this publisher "
                               "checks a TGOS PC, so only the publisher can close the gap.")),
    ("required_on_windows", ("Requires it on Windows",
                             "The publisher requires it of Windows PCs, and the title has no Linux path that asks for it or accepts a "
                             "proof of it from Linux. TGOS's verdict for its Protected Gaming Mode needs the same firmware features "
                             "(Secure Boot and a TPM 2.0), but that does not open the title on Linux.")),
    ("required_on_linux", ("Requires it on Linux",
                           "The anti-cheat's Linux path asks for it. TGOS's own verifier finds the published requirements met on one "
                           "physical PC (DEVELOPMENT.md E-064); the anti-cheat maker's own verdict on a TGOS PC has not been seen in a record.")),
])
REQUIREMENT_ROWS = REPO / "docs/requirements-matrix.md"
REQUIRED = ("id", "title", "publisher", "anti_cheat", "profile", "status", "blocker", "sources", "last_reviewed")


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


def validate(doc: dict) -> list[str]:
    errs = []
    rows = requirement_rows()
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


def render(doc: dict, envs: dict | None, games_rel: str) -> str:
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
        "**platform security deficiency** and **publisher authorization** - and it never treats an executable that "
        "launches as a supported game.",
        "",
        banner + "So far "
        f"{ran_ac} titles have been run with their anti-cheat on one "
        "physical PC ([below](#run-on-tgos)); the lab's VMs have no graphics card and cannot do that. "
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
            "| Title | Publisher | Anti-cheat | Linux path profile | Valve rating (on the title's review date) | Status |",
            "|---|---|---|---|---|---|"]
    order = {s: i for i, s in enumerate(STATUSES)}
    for g in sorted(games, key=lambda g: (order[g["status"]], g["title"].lower())):
        out.append(f"| {md_escape(g['title'])} | {md_escape(g['publisher'])} | {ac_label(g['anti_cheat'])} | "
                   f"{('`' + g['profile'] + '`') if g.get('profile') else 'none'} | {md_escape(valve_cell(g))} | "
                   f"**{STATUSES[g['status']][0]}** |")
    out += render_trust(games)
    out += ["", "## Blockers and sources", "",
            "Per title: the precise blocker and the sources it rests on (primary first). Valve compatibility reports "
            "were fetched with `bench/valve_compat.py`; raw responses are in `evidence/M7/sources/valve/`.", ""]
    for st, (label, _) in STATUSES.items():
        sel = [g for g in games if g["status"] == st]
        if not sel:
            continue
        out += [f"### {label}", ""]
        for g in sorted(sel, key=lambda g: g["title"].lower()):
            out.append(f"**{g['title']}** ({ac_label(g['anti_cheat'])}) - {md_escape(g['blocker'])}")
            out.append("")
            out.append("Sources: " + "; ".join(f"<{s}>" for s in g.get("sources") or []) +
                       (f". Valve raw report: `evidence/M7/sources/valve/valve-{g['steam_appid']}.json`"
                        if g.get("steam_appid") and (REPO / f"evidence/M7/sources/valve/valve-{g['steam_appid']}.json").exists()
                        else "") + f". Reviewed {g['last_reviewed']}.")
            out.append("")
    out += ["## What would move a title up", "",
            "- **pending_publisher_authorization -> platform_requirements_satisfied**: the publisher enables the "
            "anti-cheat's Linux path for the title (EAC: activate the Linux client module or adopt EAC Linux v2; "
            "BattlEye: request the per-title Proton configuration). Nothing on the OS side can or may substitute for "
            "that step - doing so would be circumvention.",
            "- **platform_requirements_satisfied -> fully_verified**: a TGOS maintainer with a legitimately owned copy "
            "and account runs the title end-to-end on physical TGOS hardware in Protected Gaming Mode (install, "
            "launch, anti-cheat initialised, a whole match in a protected online session), records the evidence listed in "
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


def render_trust(games: list[dict]) -> list[str]:
    """The section of `trust_signals` statements, by kind, then title. Empty when no title has one."""
    rows = [(t, g) for g in games for t in g.get("trust_signals") or []]
    if not rows:
        return []
    kinds = list(TRUST_KINDS)
    rows.sort(key=lambda x: (kinds.index(x[0]["kind"]), x[1]["title"].lower(), str(x[0]["date"])))
    out = ["", "## Where a publisher names Secure Boot, TPM or attestation", "",
           "What a publisher or an anti-cheat's maker said about the proof of a PC's state that TGOS is built to give. Words in "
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
