"""Why did my game quit? In plain words, with what is known and what is only likely kept apart (`tgos why`, the notice after a game's end, and
the dashboard's page Problems; E-530, D-255 to D-257).

An anti-cheat usually does not say which of its checks failed, and many games close without a word. So an explanation names its source:

  said      the anti-cheat, the launcher or the game wrote it down, and its words are quoted
  known     TGOS's game list says it about this game (its anti-cheat has no Linux version, for example): the most likely reason, not a proof
  likely    a check that this game's Linux path asks for fails on this PC
  recorded  systemd recorded a crash of the game: an ordinary crash as far as TGOS can see (an error code of its end alone is "likely")
  unknown   nothing of this: TGOS says that it does not know

TGOS's own checks of the PC are listed next to it, passed and failed, as TGOS's checks: never as the game's. The facts come from tgos.gamelogs (log
files only); this module turns them into sentences and touches no process, no network and no game file.

How it runs on a PC: tgos-game-watch.service (`tgos why --watch`, the player's own systemd) reads what Steam and Epic's launcher add to their logs. When
a game has ended it starts tgos-game-check@LAUNCHER-APP-START.service, which works the explanation out, saves it (tgos.problems) and shows a notice where
one helps."""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import gamelogs, games, problems
from .gamelogs import Readiness, Said, Session
from .games import clean
from .problems import Problem, Section

EARLY = 5 * 60            # seconds: a game that ends within this time may have been turned away, and a report is saved
SOON = 2 * 60             # ... within this one a notice is shown for a reason that is only likely: later the player may well have closed it
AT_ONCE = 60              # ... and within this one also when TGOS knows no reason: hardly anybody closes a game that soon
SETTLE = 6                # seconds after a game's end before it is judged: the last lines and the crash record have to be written
ON_SCREEN = 60            # seconds that the notice stays on the screen; then it is in the desktop's list of notices
STEP = 3                  # seconds between two looks at the logs
BEHIND = 256 * 1024       # what the watcher reads of a log that is there already: a game may be running
STOPPED = (130, 137, 143) # SIGINT, SIGKILL, SIGTERM: somebody or something ended it from outside, Steam's Stop button for one
CHECK_UNIT = "tgos-game-check@{}.service"
INSTANCE = re.compile(r"(steam|epic)-([A-Za-z0-9_.]{1,80})-([0-9]{1,12})")
QUIET_MARK = Path("tgos/no-game-notices")         # below the settings folder: no notices, the saved reports stay
RUNTIMES = {"battleye": ("1161040", "Proton BattlEye Runtime"), "easy-anti-cheat": ("1826330", "Proton EasyAntiCheat Runtime")}

# What each check of the verdict means to a player: its name when it holds, and when it does not.
PLAIN = {
    "TPM-1": ("The PC has a TPM 2.0 security chip", "No working TPM 2.0 security chip was found"),
    "MB-1": ("The start of the PC was recorded in the security chip", "The record of the PC's start does not match the security chip"),
    "MB-2": ("The record names every part that started the PC", "The record of the PC's start has gaps"),
    "SB-1": ("Secure Boot is on", "Secure Boot is off"),
    "SB-2": ("Only software signed with well-known keys started the PC", "Something that is not signed with a well-known key helped to start the PC"),
    "SB-3": ("No unknown keys were added to Secure Boot", "An unknown key was added to Secure Boot (a MOK)"),
    "K-1": ("The system's kernel is signed with a well-known key", "The system's kernel is not signed with a well-known key"),
    "K-2": ("Only signed drivers can be loaded", "Unsigned drivers could be loaded"),
    "K-3": ("The kernel is locked against changes (lockdown)", "The kernel is not locked against changes (lockdown)"),
    "K-4": ("The kernel cannot be swapped while the PC runs (kexec is off)", "The kernel could be swapped while the PC runs (kexec is on)"),
    "K-5": ("The guard for small kernel programs is active (BPF LSM)", "The guard for small kernel programs is missing (BPF LSM)"),
    "IO-1": ("Devices cannot read the PC's memory freely (IOMMU)", "Devices could read the PC's memory freely (the IOMMU is off or passes everything through)"),
    "K-6": ("No start option weakens the protection", "A start option weakens the protection"),
    "PM-2": ("Protected Gaming Mode is in force", "Protected Gaming Mode is not fully in force"),
    "K-10": ("The system's start files are those of a published TGOS version", "The system's start files are not those of a published TGOS version"),
}
SHORT = {"TPM-1": "the TPM security chip", "MB-1": "the record of the start", "MB-2": "the record of the start", "SB-1": "Secure Boot", "SB-2": "the signatures at the start",
         "SB-3": "the added Secure Boot keys", "K-1": "the kernel's signature", "K-2": "signed drivers", "K-3": "kernel lockdown", "K-4": "kexec", "K-5": "the BPF guard",
         "IO-1": "the IOMMU", "K-6": "the start options", "PM-2": "Protected Gaming Mode", "K-10": "the start files"}
# The names in the log of Epic's launcher (evidence/M7/eac/launcher-check, E-068): in plain words, and TGOS's check for the same thing.
EPIC_NAMES = {
    "SecureBoot": ("Secure Boot is off", "SB-1"),
    "SetupMode": ("Secure Boot has no keys (setup mode)", "SB-1"),
    "Tpm2": ("no TPM 2.0 security chip was found", "TPM-1"),
    "TpmPcr": ("the TPM security chip has no usable registers", "MB-1"),
    "Lockdown": ("the kernel lockdown is not set in the start options", "K-3"),
    "ModuleSignatures": ("unsigned drivers can be loaded", "K-2"),
    "KexecEnabled": ("kexec is not switched off in the start options", "K-4"),
    "IommuDisabled": ("the IOMMU is off", "IO-1"),
    "IommuPassthrough": ("the IOMMU passes everything through", "IO-1"),
    "BpfLsm": ("the BPF guard is missing", "K-5"),
    "Btf": ("the kernel does not show its type information", "K-6"),
}
MODE_FIX = "Restart the PC: the normal start is Protected Gaming Mode."
NOT_OURS = ("These are TGOS's own checks of this PC. The game makes its own checks and did not tell TGOS their results, so TGOS cannot say that one of these "
            "stopped the game.")
IF_YOU = " If you closed it yourself, nothing is wrong."


@dataclass
class Checks:
    """TGOS's checks of this PC, from the result that root wrote for this start."""
    passed: list[str] = field(default_factory=list)          # ids of the checks that count in the verdict
    failed: list[str] = field(default_factory=list)
    open: list[str] = field(default_factory=list)            # could not be measured
    fixes: dict[str, str] = field(default_factory=dict)      # what to do about a failed one, from the check itself
    mode: str = ""                                           # protected | general | ...
    at: float = 0.0                                          # when they were measured

    @property
    def known(self) -> bool:
        return bool(self.passed or self.failed or self.open)


@dataclass
class Facts:
    """All that was found about one start of a game."""
    session: Session
    name: str
    entries: list[dict] = field(default_factory=list)       # the game list's entries for it
    shipped: list[str] = field(default_factory=list)        # anti-cheats whose files lie in its folder
    said: list[Said] = field(default_factory=list)
    ready: Readiness | None = None                          # Epic's launcher, before this start
    signal: int | None = None                               # of a recorded crash; 0: none is recorded, None: TGOS could not look
    checks: Checks = field(default_factory=Checks)
    missing_runtime: str = ""                               # a tool of Steam's that the anti-cheat needs and that is not installed


@dataclass
class Why:
    cause: str                       # refused | not_ready | windows | steamos | pending | crash | error | stopped | unknown | normal
    source: str                      # said | known | likely | recorded | unknown
    title: str = ""
    summary: str = ""
    reason: list[str] = field(default_factory=list)
    todo: list[str] = field(default_factory=list)
    save: bool = False
    notify: bool = False


# --- reading the checks -----------------------------------------------------------------------------------------------------------------------

def read_checks(status: object, boot_id: str | None = None) -> Checks:
    """The counted checks of a `tgos status --json` result; empty if it is no such result, or of another start than `boot_id`."""
    out = Checks()
    if not isinstance(status, dict):
        return out
    meta, verdict, rows = status.get("meta"), status.get("verdict"), status.get("checks")
    if not isinstance(verdict, dict) or not isinstance(rows, list) or not isinstance(meta, dict):
        return out
    if boot_id is not None and meta.get("boot_id") != boot_id:
        return out
    counted = verdict.get("counted_checks")
    counted = [c for c in counted if isinstance(c, str)] if isinstance(counted, list) else list(PLAIN)
    by = {r["id"]: r for r in rows if isinstance(r, dict) and isinstance(r.get("id"), str)}
    for cid in counted:
        r = by.get(cid)
        if r is None or cid not in PLAIN or r.get("status") == "n/a":
            continue
        {"pass": out.passed, "warn": out.passed, "fail": out.failed}.get(r.get("status"), out.open).append(cid)     # a warning counts as met in the verdict
        fix = r.get("remediation")
        if cid not in out.passed and isinstance(fix, str) and fix.strip():
            out.fixes[cid] = clean(fix, 400)
    pm1 = by.get("PM-1", {}).get("evidence")
    mode = pm1.get("mode") if isinstance(pm1, dict) else None
    out.mode = mode if isinstance(mode, str) and mode in ("protected", "general", "unmarked") else ""
    at = meta.get("generated_at")
    out.at = float(at) if isinstance(at, (int, float)) and not isinstance(at, bool) and 0 < at < 1e11 else 0.0
    return out


def counted(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def words(items: list[str]) -> str:
    items = list(dict.fromkeys(items))
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}" if items else ""


def checks_in_short(c: Checks) -> str:
    """One sentence about TGOS's checks, for the notice."""
    total = len(c.passed) + len(c.failed) + len(c.open)
    if not c.known:
        return "TGOS has no result of its own security checks for this start."
    if not c.failed and not c.open:
        return f"This PC passed all {total} of TGOS's own security checks."
    said = []
    if c.failed:
        said.append(f"{len(c.failed)} failed ({words([SHORT[i] for i in c.failed[:4]])}{' and more' if len(c.failed) > 4 else ''})")
    if c.open:
        said.append(f"{len(c.open)} could not be measured")
    return f"Of TGOS's own {total} security checks of this PC, {len(c.passed)} passed, {' and '.join(said)}."


def checks_section(c: Checks, said: bool) -> Section:
    if not c.known:
        return Section("Security checks of this PC", ["TGOS has no result of its checks for this start. Open the TGOS Security Dashboard, or run: ujust tgos-status"])
    lines = [f"\u2718 Failed: {PLAIN[i][1]} ({i})." + (f" What to do: {c.fixes[i]}" if i in c.fixes else "") for i in c.failed]
    lines += [f"? Not measured: {PLAIN[i][0]} ({i})" for i in c.open]
    lines += [f"\u2714 Passed: {PLAIN[i][0]} ({i})" for i in c.passed]
    if c.at:
        lines.append(f"Measured at {dt.datetime.fromtimestamp(c.at).strftime('%H:%M on %Y-%m-%d')}.")
    if not said:
        lines.append(NOT_OURS)
    return Section("Security checks of this PC", lines)


# --- the reason -------------------------------------------------------------------------------------------------------------------------------

def after(seconds: float) -> str:
    n = int(round(seconds))
    if n < 2:
        return "right away"
    if n < 120:
        return f"after {n} seconds"
    return f"after {round(n / 60)} minutes"


def one_kind(entries: list[dict]) -> str:
    """The kind (games.KIND_BY_STATUS) that all entries of this game share, "" for none or a mix: Steam's one "Call of Duty" app starts several titles."""
    kinds = {games.advice(e).kind for e in entries}
    return kinds.pop() if len(kinds) == 1 else ""


def anti_cheats(f: Facts) -> list[str]:
    """The names of the anti-cheats: the list's, else those whose files the game brings. Valve's own is left out: it never stops a start."""
    ids = [str(a).lower() for e in f.entries if isinstance(e.get("anti_cheat"), list) for a in e["anti_cheat"]] or list(f.shipped)
    return list(dict.fromkeys(games.ANTI_CHEAT_NAMES.get(a, clean(a, 60)) for a in ids if a not in ("vac", "valve-anti-cheat")))


def epic_words(ready: Readiness) -> list[str]:
    return list(dict.fromkeys(EPIC_NAMES[n][0] if n in EPIC_NAMES else f"\"{clean(n, 40)}\"" for n in ready.failing))


AGAIN = ["Start the game again. If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.",
         "Another Proton version can help: the game's Properties, Compatibility."]


def ended_with(s: Session) -> str:
    """The code that the launcher wrote, in words. 128 and more than that: ended by a signal; Proton turns a signal n into 256 - n."""
    n = s.exit_code or 0
    if n in (126, 127):
        return f"Its program could not be started (code {n}): a file is missing, or Proton is not installed."
    sig = next((x for x in (n - 128, 256 - n) if x in gamelogs.SIGNALS), None)
    return f"It ended with the code {n}, which stands for {gamelogs.SIGNALS[sig]}." if sig else f"It ended with the error code {n}."


def explain(f: Facts) -> Why:
    """The best explanation of one start, and whether it is worth a notice."""
    s, c = f.session, f.checks
    early, soon, at_once, when = s.lasted <= EARLY, s.lasted <= SOON, s.lasted <= AT_ONCE, after(s.lasted)
    acs = anti_cheats(f)
    ac = words(acs) or "its anti-cheat"
    kind = one_kind(f.entries)
    v2 = any(e.get("profile") == "eac-linux-v2" for e in f.entries)
    ifyou = "" if at_once else IF_YOU
    refused = [x for x in f.said if not x.ok]
    loaded = any(x.ok and x.who == "Easy Anti-Cheat" for x in f.said)

    if refused:
        return _refused(f, refused[0], kind)
    if f.ready and f.ready.failing and v2 and early:
        found = epic_words(f.ready)
        return Why("not_ready", "said", f"{f.name} closed {when}: this PC does not meet Easy Anti-Cheat's requirements",
                   f"Epic's launcher checked this PC for Easy Anti-Cheat and found: {words(found)}. {checks_in_short(c)} {_fix_short(c)}",
                   [f"Epic's launcher wrote before this start what Easy Anti-Cheat for Linux misses on this PC: {words(found)}.",
                    "That it closed for this reason is very likely; the game itself did not say so."], _fixes(c), True, True)
    if s.exit_code in STOPPED and not f.signal:
        return Why("stopped", "recorded")
    if early and v2 and c.failed:
        n = len(c.failed)
        return Why("not_ready", "likely", f"{f.name} closed {when}: {counted(n, 'security check')} of this PC {'fails' if n == 1 else 'fail'}",
                   f"Easy Anti-Cheat for Linux asks for what TGOS checks. {checks_in_short(c)} That is the most likely reason. {_fix_short(c)}{ifyou}",
                   ["The game's anti-cheat for Linux publishes what it asks of a PC, and TGOS checks the same things. This PC does not meet all of them, "
                    "so the game may have been turned away. The game itself did not say why it closed."], _fixes(c), True, soon)
    if early and kind in ("windows", "pending") and not loaded:
        return _not_on_linux(f, kind, ac, when, ifyou)
    if f.signal and (acs or early):
        how = gamelogs.SIGNALS.get(f.signal, f"signal {f.signal}")
        fine = " Easy Anti-Cheat itself had started without a problem." if loaded else ""
        return Why("crash", "recorded", f"{f.name} crashed {when}",
                   f"The system recorded a crash of the game ({how}).{fine} That looks like an ordinary crash, not like a failed security check. {checks_in_short(c)}",
                   [f"The system's list of crashes has an entry for this game: {how} (signal {f.signal}).",
                    "An anti-cheat that turns a PC away normally closes the game and does not crash it. TGOS found no message of one." if not loaded else
                    "Easy Anti-Cheat's log says that it was loaded into the game, so it had let the game start."],
                   AGAIN + _runtime(f), True, bool(acs) and soon)
    if early and s.exit_code not in (None, 0, *STOPPED):
        fine = " Easy Anti-Cheat itself had started without a problem." if loaded else ""
        doubt = "looks more like a crash than like a failed security check" if loaded or not acs else f"looks like a crash, but TGOS cannot rule out its anti-cheat ({ac})"
        return Why("error", "likely", f"{f.name} closed {when} with an error", f"{ended_with(s)}{fine} That {doubt}. {checks_in_short(c)}",
                   [f"{ended_with(s)} A game that is closed as usual ends with 0.", "The number does not say what went wrong."] + ([] if loaded or not acs else
                    ["TGOS found no message of its anti-cheat."]), AGAIN + _runtime(f), True, bool(acs) and soon)
    if at_once and acs:
        fine = " Easy Anti-Cheat itself had started without a problem." if loaded else ""
        nocrash = "no recorded crash" if f.signal == 0 else "could not read the system's list of crashes"
        return Why("unknown", "unknown", f"{f.name} closed {when}, and did not say why",
                   f"TGOS found no message of its anti-cheat ({ac}) and {nocrash}.{fine} {checks_in_short(c)} If you closed it yourself, nothing is wrong.",
                   ["TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you."],
                   ["Start it once more and look for a message in the game's own window.",
                    "Let Steam check the game's files: the game's Properties, Installed Files, Verify integrity."] + _runtime(f), True, True)
    return Why("normal", "unknown")


def _runtime(f: Facts) -> list[str]:
    return [f"Steam's tool \"{f.missing_runtime}\" is not installed, and this game's anti-cheat needs it. Find it in Steam's library under Tools and install it."] if f.missing_runtime else []


def _fixes(c: Checks) -> list[str]:
    if c.mode in ("general", "unmarked"):
        return [MODE_FIX]
    return [f"{PLAIN[i][1]}: {c.fixes[i]}" for i in c.failed if i in c.fixes] or ["Open the TGOS Security Dashboard: it says what to do about each failed check."]


def _fix_short(c: Checks) -> str:
    if c.mode == "general":
        return f"This start is General mode. {MODE_FIX}"
    return "A click shows what to do."


def _refused(f: Facts, said: Said, kind: str) -> Why:
    s, c = f.session, f.checks
    when = after(s.lasted)
    if said.who == "Fortnite":
        n = said.code or 0
        return Why("refused", "said", f"{f.name}: Epic does not let this PC play online right now",
                   f"Epic's servers answered that {counted(n, 'requirement')} for this PC {'is' if n == 1 else 'are'} not met. {checks_in_short(c)} {_fix_short(c)}",
                   [f"Fortnite wrote: \"{said.words}\".", "It gives the number, not the names, of the requirements."]
                   + ([f"Epic's launcher found: {words(epic_words(f.ready))}."] if f.ready and f.ready.failing else []), _fixes(c), True, True)
    meaning, todo = eac_meaning(said)
    if said.code == 204 and kind in ("open", "verified"):
        todo = ["TGOS's list says that this game's publisher had turned Linux on. That may have changed: see the game's news."] + todo
    return Why("refused", "said", f"{f.name} closed {when}: Easy Anti-Cheat did not start",
               f"Easy Anti-Cheat wrote: \"{said.words}\" (number {said.code}). {meaning} {checks_in_short(c)}",
               [f"Easy Anti-Cheat's own log says how its start ended: \"{said.words}\" (number {said.code}).", meaning,
                *(["Epic publishes no list of these numbers. The meaning is from reports of other players and developers."] if said.code in EAC_MEANS else [])],
               todo + _runtime(f), True, True)


NO_LINUX = "It found no Linux version of itself for this game: the game's publisher has not turned Linux on, or has turned it off."
# What a number of Easy Anti-Cheat's launcher means. Epic publishes no list of them: the meanings are from reports of players and developers
# (evidence/why-game-quit/README.md). A number that is not here gets no meaning.
EAC_MEANS = {
    204: (NO_LINUX, ["Play it on Windows. Only the publisher can open the game for Linux."]),
    206: ("Its Linux part was there, but could not be loaded. The number does not say why: a requirement of the game that this PC does not meet, or a problem "
          "with Proton.",
          ["Start the game once more and read the message in the small window that opens: for games with the new Easy Anti-Cheat for Linux it names the requirement.",
           "Another Proton version can help: the game's Properties, Compatibility."]),
    210: ("That is its general error: it does not say which step failed, or that a security check did.",
          ["Start the game once more. If it happens every time, let Steam check the game's files: the game's Properties, Installed Files, Verify integrity.",
           "Another Proton version can help: the game's Properties, Compatibility."]),
    505: ("It could not reach its own server and started the game without protection, which online servers do not accept. That is a network problem, not a failed "
          "security check of this PC.",
          ["Check the internet connection, and turn off a VPN, an ad blocker or a DNS filter for a try. Then start the game again."]),
}


def eac_meaning(said: Said) -> tuple[str, list[str]]:
    """What a message of Easy Anti-Cheat's launcher means, and what a player can do."""
    return EAC_MEANS.get(said.code, ("TGOS does not know what this number means.",
                                     ["Start the game once more. If it happens every time, look the message up on the game's support pages."]))


# A box that the anti-cheat shows itself, which TGOS cannot see (evidence/why-game-quit/README.md).
OWN_BOX = {"javelin": "If a small window said \"Wine, Proton, and Steam Deck are not supported by this application!\", that was the game's own answer: it does not let Linux in."}


def _not_on_linux(f: Facts, kind: str, ac: str, when: str, ifyou: str) -> Why:
    c = f.checks
    entry = f.entries[0]
    one = games.advice(entry)
    steamos = kind == "pending" and one.headline == games.STEAMOS_ONLY
    if kind == "windows":
        why = f"its anti-cheat, {ac}, runs on Windows only, so the game does not let Linux PCs in"
    elif steamos:
        why = f"on Linux, {ac} lets it run only on Valve's SteamOS"
    else:
        why = f"its publisher has not turned on {ac} for Linux"
    fine = c.known and not c.failed and not c.open
    pc = (f"This PC passed all {len(c.passed)} of TGOS's own security checks, and no setting on it opens the game." if fine else
          f"{checks_in_short(c)} No setting on this PC opens the game.")
    reason = ["The game did not say why it closed. This is the most likely reason, from TGOS's list of games:", one.text]
    dates = sorted(str(e.get("last_reviewed")) for e in f.entries if e.get("last_reviewed"))
    if dates:
        reason.append(f"That entry was last checked on {clean(dates[0], 20)}. If the publisher has opened the game for Linux since then, TGOS does not know it yet.")
    reason += [t for ac_id, t in OWN_BOX.items() if any(ac_id in (e.get("anti_cheat") or []) for e in f.entries)]
    if f.signal:
        reason.append(f"The system also recorded a crash of the game (signal {f.signal}).")
    return Why("steamos" if steamos else kind, "known", f"{f.name} closed {when}",
               f"Most likely reason: {why}. {pc}{ifyou}", reason,
               ["Play it on Windows. Only the publisher can open the game for Linux."], True, f.session.lasted <= SOON)


# --- the report -------------------------------------------------------------------------------------------------------------------------------

SOURCES = {
    "said": "How sure this is: it was written down when it happened, and is quoted here.",
    "known": "How sure this is: likely, not proven. The game itself did not say why.",
    "likely": "How sure this is: likely, not proven. The game itself did not say why.",
    "recorded": "How sure this is: the crash is recorded; what caused it is not known.",
    "unknown": "How sure this is: TGOS does not know the reason.",
}


def asks_for(f: Facts) -> Section | None:
    """What the publisher says it asks for (Secure Boot, a TPM, attestation), and what this PC has."""
    lines = []
    for t in [t for e in f.entries for t in games.trust_statements(e)]:
        have = []
        for sig, cid, name in (("secure_boot", "SB-1", "Secure Boot"), ("tpm", "TPM-1", "a TPM 2.0")):
            if sig in t.signals and cid in f.checks.passed + f.checks.failed:
                have.append(f"This PC has {name}: {'yes' if cid in f.checks.passed else 'no'}.")
        lines += [f"{t.by}, {t.date}: {t.said}", " ".join(have + [t.meaning])]
    return Section("What its publisher asks for", list(dict.fromkeys(lines))[:12]) if lines else None


def report(f: Facts, w: Why, boot_id: str = "") -> Problem:
    s = f.session
    clock = lambda at: dt.datetime.fromtimestamp(at).strftime("%H:%M:%S")  # noqa: E731
    seen = [f"It started at {clock(s.start)} and ended at {clock(s.end if s.end is not None else s.start)}, {after(s.lasted)}."]
    seen.append(f"The system recorded a crash of the game (signal {f.signal})." if f.signal else "TGOS could not read the system's list of crashes." if f.signal is None else
                "The system recorded no crash of the game." + (" A Windows game can crash without such a record." if s.proton else ""))
    if s.exit_code not in (None, 0):
        seen.append(f"The launcher wrote the code {s.exit_code} for its end. A game that is closed as usual ends with 0.")
    for x in f.said:
        seen.append(f"{x.who} wrote: \"{x.words}\"" + (f" (number {x.code})" if x.who == "Easy Anti-Cheat" else "") + ".")
    if f.ready is not None:
        seen.append("Epic's launcher found nothing missing for Easy Anti-Cheat on this PC (it does not look at the Secure Boot keys)." if not f.ready.failing else
                    f"Epic's launcher found missing for Easy Anti-Cheat: {words(epic_words(f.ready))}.")
    acs = anti_cheats(f)
    if acs and not f.said:
        seen.append(f"Its anti-cheat: {words(acs)}. TGOS found no message of it that it can read. Anti-cheats often do not say which check failed.")
    sections = [Section("Why it closed", w.reason + [SOURCES[w.source]]), Section("What you can do", w.todo), checks_section(f.checks, w.source == "said"),
                Section("What TGOS saw", seen), asks_for(f)]
    sections = [x for x in sections if x and x.lines]
    end = s.end if s.end is not None else s.start
    return Problem("game_quit", problems.make_id(f"game/{f.name}", end), problems.utc(end), clean(w.title, problems.MAX_TITLE), clean(w.summary, problems.MAX_SUMMARY),
                   [Section(clean(x.heading, problems.MAX_TITLE), [clean(line, problems.MAX_LINE) for line in x.lines]) for x in sections], boot_id)


# --- putting it together on a PC --------------------------------------------------------------------------------------------------------------

def gather(s: Session, home: Path, entries: list[dict], checks: Checks, run=subprocess.run) -> Facts:
    """Everything the logs and the game list say about one start."""
    if s.launcher == "steam":
        there = gamelogs.installed(home, s.app)
        by, _ = games.steam_index(entries)
        mine = by.get(games.number(s.app), []) if games.number(s.app) is not None else []
        # Another way of playing the same app (FACEIT for Counter-Strike 2) says nothing about the app itself, unless the app has no entry of its own.
        own = [e for e in mine if games.number(e.get("steam_appid")) == games.number(s.app)] or mine
        name = there.name or (clean(str(own[0]["title"]), 120) if own else "A game that you added to Steam" if len(s.app) > 9 else f"Steam's game {s.app}")
        f = Facts(s, name, own, gamelogs.shipped_anti_cheats(there.folder))
        prefix = there.prefix
        if s.proton:
            for ac in {str(a) for e in own if e.get("profile") == "proton-runtime" for a in (e.get("anti_cheat") or [])} & set(RUNTIMES):
                app, tool = RUNTIMES[ac]
                if not gamelogs.installed(home, app).name:
                    f.missing_runtime = tool
    else:
        by, _ = games.launcher_index(entries)
        own = by.get(("epic", s.app), [])
        f = Facts(s, clean(str(own[0]["title"]), 120) if own else clean(s.app, 80), own, ready=s.ready)
        prefix = next((p for p in (home / base / "compat/compatdata" / s.app / "pfx" for base in gamelogs.EPIC_HOMES) if p.is_dir()), None)
    f.said = [x for x in (gamelogs.fortnite_said(home, s) if s.app == "Fortnite" else None, gamelogs.eac_said(prefix, s)) if x]
    f.checks, f.signal = checks, gamelogs.crash_signal(s, run)
    f.signal = f.signal or s.signal or f.signal
    return f


def epic_logs(home: Path) -> list[Path]:
    """The logs of Epic's launcher for Linux (the AppImage's and the Flatpak's), newest first: the name holds the time."""
    out = []
    for base in gamelogs.EPIC_HOMES:
        try:
            out += [home / base / "logs" / n for n in os.listdir(home / base / "logs") if gamelogs.EPIC_LOG.fullmatch(n)]
        except OSError:
            continue
    return sorted(out, key=lambda p: p.name, reverse=True)


def sessions(home: Path) -> list[Session]:
    """The starts of games that have ended, oldest first, as far back as the logs go."""
    out: list[Session] = []
    for p in gamelogs.steam_logs(home):
        log = gamelogs.SteamLog()
        for q in (p.with_name("gameprocess_log.previous.txt"), p):
            out += [s for s in map(log.feed, gamelogs.tail(q)) if s]
    for p in epic_logs(home)[:3]:
        log = gamelogs.EpicLog()
        out += [s for s in map(log.feed, gamelogs.tail(p)) if s]
    return sorted(out, key=lambda s: s.end or 0)


def instance(s: Session) -> str | None:
    """A session as the instance name of a unit, "steam-1938090-1797397424"; None if its app has a name that such a name cannot hold."""
    text = f"{s.launcher}-{s.app}-{int(s.start)}"
    return text if INSTANCE.fullmatch(text) else None


def settings_dir(home: Path, env=os.environ) -> Path:
    x = env.get("XDG_CONFIG_HOME")
    return Path(x) if x and Path(x).is_absolute() else home / ".config"


def notices_on(home: Path, env=os.environ) -> bool:
    return not os.path.lexists(settings_dir(home, env) / QUIET_MARK)


def set_notices(home: Path, on: bool, env=os.environ) -> None:
    mark = settings_dir(home, env) / QUIET_MARK
    if on:
        mark.unlink(missing_ok=True)
    else:
        mark.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        mark.touch(mode=0o600)


def this_pcs_checks() -> tuple[Checks, str]:
    """TGOS's checks as root wrote them for this start (never a file that somebody else can write), and this start's id."""
    from .dashboard import sources
    boot = sources.local_boot_id()
    status, _err, _refused = sources.read_root_json(sources.STATUS_SNAPSHOT)
    return (read_checks(status, boot) if boot else Checks()), boot or ""


def game_entries(explicit: str | None = None) -> list[dict]:
    data, _path, _err = games.load_game_list(explicit)
    try:
        return games.list_entries(data)[0] if data is not None else []
    except ValueError:
        return []


def look_into(s: Session, home: Path, entries: list[dict], run=subprocess.run) -> tuple[Facts, Why, Problem]:
    checks, boot = this_pcs_checks()
    if checks.known and _started_before(s):
        checks, boot = Checks(), ""                              # a start of the PC before this one: today's result does not speak for it
    f = gather(s, home, entries, checks, run)
    w = explain(f)
    return f, w, report(f, w, boot) if w.title else Problem("game_quit", "", problems.utc(s.end or s.start), "", "")


def _started_before(s: Session, uptime: Path = Path("/proc/uptime")) -> bool:
    """Was the game started before this start of the PC?"""
    try:
        return s.start < time.time() - float(uptime.read_text().split()[0]) - 60
    except (OSError, ValueError, IndexError):
        return False


# --- the watcher ------------------------------------------------------------------------------------------------------------------------------

class Watcher:
    """Follows the launchers' logs and hands every game that has ended to `ended`. It keeps no result and works nothing out."""

    def __init__(self, home: Path, ended):
        self.home, self.ended = home, ended
        self.steam: dict[Path, tuple[gamelogs.Follow, gamelogs.SteamLog]] = {}
        self.epic: tuple[gamelogs.Follow, gamelogs.EpicLog] | None = None
        self.since = time.time()

    def look(self) -> None:
        for p in gamelogs.steam_logs(self.home):
            if p not in self.steam:
                self.steam[p] = gamelogs.Follow(p, BEHIND), gamelogs.SteamLog()
        newest = (epic_logs(self.home) or [None])[0]
        if newest is not None and (self.epic is None or self.epic[0].path != newest):
            if self.epic is not None:                            # what the last log still holds, before the new one
                self._read(*self.epic)
                self.epic[0].close()
            self.epic = gamelogs.Follow(newest, BEHIND), gamelogs.EpicLog()
        for follow, log in [*self.steam.values(), *([self.epic] if self.epic else [])]:
            self._read(follow, log)

    def _read(self, follow, log) -> None:
        for line in follow.lines():
            s = log.feed(line)
            if s and (s.end or 0) >= self.since - 1:             # what ended before the watcher started is old news
                self.ended(s)


def start_check(s: Session, run=subprocess.run) -> None:
    name = instance(s)
    if name is None:
        return
    try:
        run(["systemctl", "--user", "start", "--no-block", CHECK_UNIT.format(name)], timeout=30, stdin=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"tgos why: could not start the check: {exc}", file=sys.stderr)


def watch(home: Path, ended=start_check, sleep=time.sleep, turns: int | None = None) -> int:
    w = Watcher(home, ended)
    while turns is None or turns > 0:
        w.look()
        turns = None if turns is None else turns - 1
        sleep(STEP)
    return 0


def check(name: str, home: Path, entries: list[dict] | None = None, sleep=time.sleep, tell=None, run=subprocess.run) -> int:
    """`tgos why --check steam-1938090-1797397424`: explain this start, save the explanation, and show it if that helps. `tell(problem)` shows a notice."""
    m = INSTANCE.fullmatch(name)
    if not m:
        print(f"tgos why: not a start of a game: {clean(name, 80)}", file=sys.stderr)
        return 2
    sleep(SETTLE)
    mine = [s for s in sessions(home) if s.launcher == m[1] and s.app == m[2]]
    s = next((s for s in reversed(mine) if int(s.start) == int(m[3])), None)
    if s is None:
        print("tgos why: the launcher's log has no such start of a game", file=sys.stderr)
        return 1
    f, w, p = look_into(s, home, game_entries() if entries is None else entries, run)
    if not w.save:
        print(f"{f.name} ended {after(s.lasted)}: nothing to explain.")
        return 0
    print(problems.as_text(p))                                   # the user's journal keeps it too
    try:
        problems.save(p, problems.user_dir(home))
    except (OSError, ValueError) as exc:
        print(f"tgos why: the report could not be saved: {exc}", file=sys.stderr)
    if w.notify and notices_on(home):
        (tell or _tell)(p)
    return 0


def _tell(p: Problem) -> None:
    from .dashboard import notice
    notice.show(notice.LoginNotice(p.title, p.summary, page="problems", on_screen=ON_SCREEN), on_open=open_page)


def open_page(run=subprocess.run) -> None:
    """The dashboard on the page Problems, as a unit of its own: in the check's unit it would have that unit's limits, and end with it."""
    run(["systemd-run", "--user", "--collect", "--quiet", "--", "/usr/bin/tgos-dashboard", "--page", "problems"], timeout=30, stdin=subprocess.DEVNULL, check=False)


# --- tgos why ---------------------------------------------------------------------------------------------------------------------------------

def add_arguments(p) -> None:
    p.add_argument("game", nargs="*", help="a word of the game's name (default: the game that ended last)")
    p.add_argument("--list", action="store_true", help="list the saved reports about games that quit and crashes of the PC, newest first")
    p.add_argument("--notices", choices=("on", "off"), help="show a notice when a game quits for a reason that TGOS can explain (default: on). The reports are saved either way")
    p.add_argument("--json", action="store_true", help=f"print as JSON (reports in the format {problems.FORMAT})")
    p.add_argument("--games", help="game list (default: the installed data/games/games.yaml)")
    p.add_argument("--home", help="read the logs below this home directory (default: $HOME)")
    p.add_argument("--watch", action="store_true", help="follow the launchers' logs and look into every game that ends (tgos-game-watch.service)")
    p.add_argument("--check", metavar="START", help="look into one start of a game, save the report and show a notice (tgos-game-check@.service)")


def _list(home: Path, as_json: bool) -> int:
    found, bad = problems.read_all(home)
    if as_json:
        print(json.dumps({"format": "tgos-problems/1", "problems": [p.to_json() for p in found], "unreadable": bad}, indent=2, ensure_ascii=False))
        return 0
    for p in found:
        print(f"{problems.local_time(p.time)}  {p.title}\n    {p.summary}" + (f"\n    More: {games.shown_path(p.text_file, home)}" if p.text_file and p.text_readable else ""))
    for b in bad:
        print(f"Could not read: {b}")
    if not found:
        print("No saved report: no game was turned away or crashed at its start since TGOS keeps an eye on it.")
    return 0


def cli_main(args) -> int:
    """Exit codes: 0 done, 1 no such game, 2 wrong use or run as root."""
    if os.geteuid() == 0:
        print("Run this as your own user, without sudo or pkexec: it reads your launchers' logs, and needs no rights.", file=sys.stderr)
        return 2
    home = Path(args.home) if args.home else Path.home()
    if args.notices:
        set_notices(home, args.notices == "on")
        print("TGOS shows a notice when a game quits for a reason that it can explain." if args.notices == "on" else
              "No more notices about games that quit. The reports are still saved: ujust tgos-why list")
        return 0
    if args.watch:
        return watch(home)
    if args.check is not None:
        return check(args.check, home, game_entries(args.games) if args.games else None)
    if args.list:
        return _list(home, args.json)
    entries, want = game_entries(args.games), " ".join(args.game).strip()
    for s in reversed(sessions(home)):
        if want:
            f = Facts(s, "", [])
            there = gamelogs.installed(home, s.app) if s.launcher == "steam" else None
            by = games.steam_index(entries)[0].get(games.number(s.app), []) if s.launcher == "steam" else games.launcher_index(entries)[0].get(("epic", s.app), [])
            known = [there.name if there else s.app, *(str(e["title"]) for e in by), *(str(a) for e in by for a in (e.get("aliases") or []))]
            if not any(games._matches("".join(games._words(want)), k) for k in known):
                continue
        f, w, p = look_into(s, home, entries)
        if args.json:
            print(json.dumps({"name": f.name, "started": problems.utc(s.start), "ended": problems.utc(s.end or s.start), "cause": w.cause, "source": w.source,
                              "report": p.to_json() if w.title else None}, indent=2, ensure_ascii=False))
        elif w.title:
            print(problems.as_text(p), end="")
        else:
            print(f"{f.name} ended {after(s.lasted)}, at {problems.local_time(problems.utc(s.end or s.start))}. "
                  + ("Something ended it from outside, Steam's Stop button for example." if w.cause == "stopped" else
                     f"TGOS found no message of an anti-cheat and {'no recorded crash: it looks like a normal end' if f.signal == 0 else 'could not read the list of crashes'}."))
            print(checks_in_short(f.checks))
        return 0
    print(f"No start of a game named {clean(want, 80)!r} is in the logs of Steam or of Epic's launcher." if want else
          "The logs of Steam and of Epic's launcher name no game that was started and has ended.")
    return 1
