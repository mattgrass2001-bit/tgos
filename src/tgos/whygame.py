"""Why did my game quit? In plain words, with what is known and what is only likely kept apart (`tgos why`, the notice after a game's end, and
the dashboard's page Problems; E-530, D-255 to D-257).

An anti-cheat usually does not say which of its checks failed, and many games close without a word. So an explanation names its source:

  said      the anti-cheat or the game wrote it down, and its words are quoted
  found     the launcher wrote down what the anti-cheat misses on this PC; that the game closed because of it is likely
  known     TGOS's game list says it about this game (its anti-cheat has no Linux version, for example): the most likely reason, not a proof
  likely    something that Epic publishes for this game's anti-cheat on Linux is missing on this PC
  recorded  systemd recorded a crash of the game, the launcher an error code, or the kernel that the graphics card stopped responding (tgos.graphics): no failed
            check as far as TGOS can see
  unknown   nothing of this: TGOS says that it does not know

TGOS's own checks of the PC are listed next to it, passed and failed, as TGOS's checks: never as the game's. The facts come from tgos.gamelogs (log
files only); this module turns them into sentences and touches no process, no network and no game file.

How it runs on a PC: tgos-game-watch.service (`tgos why --watch`, the player's own systemd) reads what Steam and Epic's launcher add to their logs. When
a game has ended it starts tgos-game-check@LAUNCHER-APP-START.service, which works the explanation out, saves it (tgos.problems) and shows a notice where
one helps. While a game runs it also listens to the kernel's log, for a graphics card that stops responding (tgos.graphics)."""
from __future__ import annotations

import contextlib
import datetime as dt
import functools
import json
import os
import re
import resource
import subprocess
import sys
import time
from dataclasses import dataclass, field
from itertools import accumulate
from pathlib import Path

from . import gamelogs, games, graphics, problems
from .gamelogs import Readiness, Said, Session
from .games import clean
from .problems import Problem, Section

EARLY = 5 * 60            # seconds: a game that ends within this time may have been turned away, and a report is saved
SOON = 2 * 60             # ... within this one a notice is shown for a reason that is only likely: later the player may well have closed it
AT_ONCE = 60              # ... and within this one also when TGOS knows no reason: hardly anybody closes a game that soon
TRIES = 3                 # ... or one that ends early this many times in a row: nobody does that on purpose
SETTLE = 6                # seconds after a game's end before it is judged: the last lines and the crash record have to be written
ON_SCREEN = 60            # seconds that the notice stays on the screen; then it is in the desktop's list of notices
STEP = 3                  # seconds between two looks at the logs
BEHIND = 256 * 1024       # what the watcher reads of a log that is there already: a game may be running
AT_START = 10             # ... and a program that could not be started at all is gone within this one
STOPPED = (130, 137, 143) # SIGINT, SIGKILL, SIGTERM: somebody or something ended it from outside, Steam's Stop button for one
FROM_OUTSIDE = (2, 9, 15) # ... the same three as Epic's launcher names them
MANY, MANY_SECONDS, MANY_OF_ONE = 6, 600, 3        # short starts in ten minutes, and of them those of one game: after so many the next one is told only when ...
QUIET = 60                # ... its game has stayed closed for this long: a restart loop never does, and somebody who gives up is still told
EPIC_LOGS = 3             # the newest logs of Epic's launcher that are read: each start of the launcher has its own
KILLED = re.compile(r"[Oo]ut of memory: Killed process (\d{1,10}) ")
GRAPHICS = 3 * 60         # seconds before a game's end in which a graphics card that stopped can be the reason: a game that stands still is closed by hand after a while
GRAPHICS_CLEAN = 60       # ... and within this one also where the game ended without an error and nobody knows whose picture was lost
MEMORY = 512 * 1024 * 1024
CHECK_UNIT = "tgos-game-check@{}.service"
INSTANCE = re.compile(r"(steam|epic)-([A-Za-z0-9_.]{1,80})-([0-9]{1,12})")
QUIET_MARK = Path("tgos/no-game-notices")         # below the settings folder: no notices, the saved reports stay
RUNTIMES = {"battleye": ("1161040", "Proton BattlEye Runtime"), "easy-anti-cheat": ("1826330", "Proton EasyAntiCheat Runtime")}

# What each check of the verdict means to a player: its name when it holds, and when it does not. The second says no more than the check does.
PLAIN = {
    "TPM-1": ("The PC has a TPM 2.0 security chip", "No working TPM 2.0 security chip was found"),
    "MB-1": ("The start of the PC was recorded in the security chip", "The record of the PC's start is missing, or doesn't match the security chip"),
    "MB-2": ("The record names every part that started the PC", "The record of the PC's start has gaps"),
    "SB-1": ("Secure Boot is on", "Secure Boot is off or not set up"),
    "SB-2": ("Only software signed with well-known keys started the PC", "A part of the PC's start wasn't checked with a well-known key"),
    "SB-3": ("No unknown keys were added to Secure Boot", "A key was added to Secure Boot (a MOK) that TGOS doesn't know, or the added keys couldn't be read"),
    "K-1": ("The system's kernel is signed with a well-known key", "The system's kernel wasn't checked with a well-known key"),
    "K-2": ("Only signed drivers can be loaded", "Unsigned drivers can be loaded, or one is loaded"),
    "K-3": ("The kernel is locked against changes from the start (lockdown)", "The start options don't lock the kernel against changes (lockdown)"),
    "K-4": ("The kernel can't be swapped while the PC runs (kexec is off from the start)", "The start options don't forbid swapping the kernel while the PC runs (kexec)"),
    "K-5": ("The guard for small kernel programs is active (BPF LSM)", "The guard for small kernel programs isn't active (BPF LSM)"),
    "IO-1": ("Devices can't read the PC's memory freely (IOMMU)", "Devices could read the PC's memory freely (the IOMMU is off or passes everything through)"),
    "K-6": ("No start option weakens the protection", "A start option weakens the protection"),
    "PM-2": ("Protected Gaming Mode is in force", "Protected Gaming Mode isn't fully in force"),
    "K-10": ("The system's start files are those of a published TGOS version", "The system's start files aren't those of a published TGOS version"),
}
WARNED = {"TPM-1": "A TPM 2.0 answers, but nothing shows that it's a real chip", "SB-1": "Secure Boot is on, but its main key is a test key that's publicly known"}
OLD_LOADER = "The PC started with an old boot program that has known security holes"         # K-1 on a signed GRUB that the list refuses by now (D-332)
# In a few words, in the order in which a notice names them: first what a player can know and change.
SHORT = {"SB-1": "Secure Boot", "TPM-1": "the TPM security chip", "IO-1": "the memory protection IOMMU", "PM-2": "Protected Gaming Mode", "K-3": "the kernel lock", "K-4": "the lock against swapping the kernel",
         "K-2": "the lock against unsigned drivers", "K-5": "the guard for kernel programs", "SB-3": "the added Secure Boot keys", "SB-2": "the signatures of the start", "K-1": "the signature of the kernel",
         "MB-1": "the record of the start", "MB-2": "a complete record of the start", "K-6": "the start options", "K-10": "the start files"}
OLD_LOADER_SHORT = "the version of the boot program"
OWN = ("K-6", "PM-2", "K-10")       # TGOS's own demands: they count in its verdict, and no vendor states them (docs/requirements-matrix.md, part B). See also Checks.own
# One switch that is off leaves others without a proof: then those are not findings of their own (Checks.unproven).
NEEDS = (("TPM-1", "without the security chip (TPM) nothing can prove it", tuple(i for i in PLAIN if i not in ("TPM-1", "PM-2"))),
         ("MB-1", "without the record of the start nothing can prove it", tuple(i for i in PLAIN if i not in ("TPM-1", "MB-1", "PM-2"))),
         ("SB-1", "with Secure Boot off nothing can prove it", ("SB-2", "SB-3", "K-1", "K-10")))
# The engine takes a result back when what it was read from is not proven, and names the check that says why (checks.evaluate, "UNVERIFIED: ... (see MB-2)").
RESTS_ON = re.compile(r"UNVERIFIED: [^()]*\(see (MB-[12])\)")
NOT_PROVEN = {"MB-1": NEEDS[1][1], "MB-2": "the record of the start has gaps, so it proves nothing"}
OF_THE_MODE = ("K-2", "K-3", "K-4", "K-5", "IO-1", "K-6", "PM-2", "K-10")      # General mode switches these off itself; a restart does not change the others
# The names in the log of Epic's launcher (evidence/M7/eac/launcher-check, E-068): in plain words, and TGOS's check for the same thing.
EPIC_NAMES = {
    "SecureBoot": ("Secure Boot is off", "SB-1"),
    "SetupMode": ("Secure Boot has no keys (setup mode)", "SB-1"),
    "Tpm2": ("no TPM 2.0 security chip was found", "TPM-1"),
    "TpmPcr": ("the TPM security chip has no usable registers", "MB-1"),
    "Lockdown": ("the kernel lockdown isn't set in the start options", "K-3"),
    "ModuleSignatures": ("unsigned drivers can be loaded", "K-2"),
    "KexecEnabled": ("kexec isn't switched off in the start options", "K-4"),
    "IommuDisabled": ("the memory protection IOMMU is off", "IO-1"),
    "IommuPassthrough": ("the memory protection IOMMU lets everything through", "IO-1"),
    "BpfLsm": ("the BPF guard is missing", "K-5"),
    "Btf": ("the kernel doesn't show its type information", ""),
}
MODE_FIX = "Restart the PC: the normal start is Protected Gaming Mode. Then start the game again."
NOT_OURS = ("These are TGOS's own checks of this PC. The game makes its own checks and didn't tell TGOS their results, so TGOS can't say that one of these "
            "stopped the game.")
OURS = "These are TGOS's own checks of this PC, not the game's. The game didn't tell TGOS the results of its own."
VIRTUAL = "This is a virtual machine. The results describe the virtual machine, not a real PC, and anti-cheats may refuse virtual machines."
SIGNS = ("TGOS sees signs of a virtual machine (the check VIRT-1 names them). In one, the results describe the virtual machine, not a real PC, and anti-cheats may refuse "
         "virtual machines.")
IF_YOU = " If you closed the game yourself, that's the reason."
MORE_THAN_A_RESTART = re.compile(r"(?i)firmware|\bremove\b")      # in the advice for a check that General mode fails anyway


@dataclass
class Checks:
    """TGOS's checks of this PC, from the result that root wrote for this start."""
    passed: list[str] = field(default_factory=list)          # ids of the checks that count in the verdict
    failed: list[str] = field(default_factory=list)
    open: list[str] = field(default_factory=list)            # could not be measured, or missing in the result: the verdict takes both as not met
    fixes: dict[str, str] = field(default_factory=dict)      # what to do about a failed one, from the check itself
    mode: str = ""                                           # protected | general | ...
    at: float = 0.0                                          # when they were measured
    warned: list[str] = field(default_factory=list)          # those of `passed` that hold with a warning
    virtual: bool = False                                    # a virtual machine, or a virtual TPM: nothing here describes a real PC
    by_signs: bool = False                                   # systemd names no virtual machine, TGOS sees signs of one (D-355)
    blind: list[str] = field(default_factory=list)           # those of `failed` that failed only because the measured start options are missing
    restarted: bool = False                                  # there is no result because the game ran before this start of the PC
    rests: dict[str, str] = field(default_factory=dict)      # those of `open` that the engine took back because another check failed, each with that one

    @property
    def vm(self) -> str:
        return "TGOS sees signs of a virtual machine" if self.by_signs else "This is a virtual machine"

    @property
    def not_here(self) -> str:
        return ("In a virtual machine, play it on a real PC. If this is a real PC, look at the signs that the dashboard's Advanced view lists under VIRT-1." if self.by_signs else
                "Play it on a real PC. TGOS never pretends to be one.")

    @property
    def known(self) -> bool:
        return bool(self.passed or self.failed or self.open)

    @property
    def unproven(self) -> dict[str, str]:
        """The checks that did not pass only because another one failed, each with the reason in words. A check that failed on evidence of its own is not
        among them: after a reset of the firmware the TPM, Secure Boot and the IOMMU are off, and each has to be turned on (review of E-530)."""
        out: dict[str, str] = {}
        for root, why, those in NEEDS:
            if root in self.failed and root not in out:
                out |= {i: why for i in self.failed + self.open if i in those and i not in out and (i == "MB-1" or (root == "SB-1" and i in ("SB-2", "K-1")) or i in self.open + self.blind)}
        return out | {i: out.get(root, NOT_PROVEN[root]) for i, root in self.rests.items() if i in self.open and i not in out and (root in self.failed or root in out)}

    @property
    def own(self) -> tuple[str, ...]:
        """The checks that only TGOS asks for. K-1 is one of them when it fails for nothing but an old GRUB: Epic asks for a kernel that is signed with a
        well-known key, and no anti-cheat is known to ask for a version of the boot program (D-332)."""
        return (*OWN, "K-1") if old_loader("K-1", self.fixes.get("K-1", "")) else OWN


@dataclass
class Facts:
    """All that was found about one start of a game."""
    session: Session
    name: str
    entries: list[dict] = field(default_factory=list)       # the game list's entries for it
    shipped: list[str] = field(default_factory=list)        # anti-cheats whose files lie in its folder
    said: list[Said] = field(default_factory=list)
    ready: Readiness | None = None                          # Epic's launcher, before this start
    signal: int | None = None                               # of a crash that systemd recorded at its end; 0: none is recorded, None: TGOS could not look
    checks: Checks = field(default_factory=Checks)
    missing_runtime: str = ""                               # a tool of Steam's that the anti-cheat needs and that is not installed
    graphics: graphics.Stop | None = None                   # the graphics card stopped responding shortly before the end, and that can have ended the game
    graphics_other: graphics.Stop | None = None             # it stopped responding, and that did not end the game as far as TGOS can see
    graphics_read: bool = False                             # TGOS could look for that
    graphics_told: bool = False                             # and a notice while the game ran has said it already
    graphics_before: float = 0.0                            # when it had stopped longer before the end, by a notice while the game ran
    crashed_before: float = 0.0                             # when one of its processes crashed before the end
    crashed_after: float = 0.0                              # when a process that was left over crashed, after the game had shut down
    shut: float = 0.0                                       # when the game shut down in order, by its own log; its launcher can see the end much later
    tries: int = 1                                          # short starts of the same game in a row, this one included (in_a_row)

    @property
    def lasted(self) -> float:
        """Until the game closed, as the player saw it."""
        return max(0.0, self.shut - self.session.start) if self.shut else self.session.lasted


@dataclass
class Why:
    cause: str                       # refused | runtime | not_ready | windows | steamos | pending | graphics | crash | error | stopped | unknown | normal
    source: str                      # said | found | known | likely | recorded | unknown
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
    if not by:
        return out
    from .policy.checks import REMEDIATION
    for cid in counted:
        r = by.get(cid, {})
        if cid not in PLAIN or r.get("status") == "n/a":
            continue
        {"pass": out.passed, "warn": out.passed, "fail": out.failed}.get(r.get("status"), out.open).append(cid)     # a warning counts as met in the verdict
        if r.get("status") == "warn":
            out.warned.append(cid)
        if cid in out.open and isinstance(r.get("detail"), str) and (m := RESTS_ON.match(r["detail"])):
            out.rests[cid] = m[1]
        fix = r.get("remediation")
        if (cid not in out.passed or cid in out.warned) and isinstance(fix, str) and fix.strip():
            out.fixes[cid] = clean(fix, 2000)                    # whole: a warning about BitLocker stands at its end
            if cid in out.failed and r.get("basis") != "runtime" and REMEDIATION["no_cmdline"] in fix and REMEDIATION["unsigned_module"] not in fix:
                out.blind.append(cid)
    out.virtual = by.get("VIRT-1", {}).get("status") in ("warn", "fail") or verdict.get("state") == "met_on_virtual_tpm"
    seen = by.get("VIRT-1", {}).get("evidence")
    out.by_signs = out.virtual and isinstance(seen, dict) and bool(seen.get("signs")) and seen.get("attester_virtualization") in (None, "", "none", "unknown")
    pm1 = by.get("PM-1", {}).get("evidence")
    mode = pm1.get("mode") if isinstance(pm1, dict) else None
    out.mode = mode if isinstance(mode, str) and mode in ("protected", "general", "unmarked") else ""
    at = meta.get("generated_at")
    out.at = float(at) if isinstance(at, (int, float)) and not isinstance(at, bool) and 0 < at < 1e11 else 0.0
    return out


def counted(n: int, word: str) -> str:
    return f"{n} {word}{'' if n == 1 else 's'}"


def old_loader(i: str, fix: object) -> bool:
    """Whether K-1 fails for nothing but a signed GRUB with known flaws, which the list refuses by now (D-332). Its advice says so."""
    from .policy.checks import REMEDIATION
    return i == "K-1" and isinstance(fix, str) and REMEDIATION["old_grub"] in fix


def short(ids: list[str], most: int = 4, fixes: dict[str, str] | None = None) -> list[str]:
    """The checks in a few words each, for a sentence; "more" in place of those after the first `most`. `fixes`: what to do about each, if K-1 can be among them."""
    names = [OLD_LOADER_SHORT if old_loader(i, (fixes or {}).get(i)) else name for i, name in SHORT.items() if i in ids]
    return names[:most] + (["more"] if len(names) > most else [])


def words(items: list[str]) -> str:
    items = list(dict.fromkeys(items))
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}" if items else ""


# By Checks.restarted. "For this start" would read as if the start of the game was meant (seen with a real PC's logs).
NO_RESULT = {False: "TGOS has no result of its own security checks since the PC was started.",
             True: "The PC was restarted since then, so TGOS has no result of its own security checks from that time."}


def checks_in_short(c: Checks, vm_said: bool = False) -> str:
    """One sentence about TGOS's checks, for the notice. `vm_said`: the notice names the virtual machine already."""
    total = len(c.passed) + len(c.failed) + len(c.open)
    if not c.known:
        return NO_RESULT[c.restarted]
    vm = f"{c.vm}, and anti-cheats may refuse those. " if c.virtual and not vm_said else ""
    if not c.failed and not c.open:
        warned = f", {len(c.warned)} of them with a warning" if c.warned and not c.virtual else ""
        return f"{vm}This {'virtual machine' if c.virtual and not c.by_signs else 'PC'} passed all {total} of TGOS's own security checks{warned}."
    said = []
    unproven = c.unproven
    own, unclear = [i for i in c.failed if i not in unproven], [i for i in c.open if i not in unproven]
    if own:
        said.append(f"{len(own)} failed ({words(short(own, fixes=c.fixes))})")
    if unproven:
        said.append(f"{len(unproven)} couldn't be proven because of {'that' if len(own) == 1 else 'those'}")
    if unclear:
        said.append(f"{len(unclear)} had no clear result")
    return f"{vm}This {'virtual machine' if c.virtual and not c.by_signs else 'PC'} passed {len(c.passed)} of TGOS's own {total} security checks; {words(said)}."


def failed_name(c: Checks, i: str) -> str:
    return OLD_LOADER if old_loader(i, c.fixes.get(i)) else PLAIN[i][1]


def checks_section(c: Checks, note: str) -> Section:
    if not c.known:
        return Section("Security checks of this PC", [f"{NO_RESULT[c.restarted]} For the checks of now, open the TGOS Security Dashboard, or run: ujust tgos-status"])
    unproven = c.unproven
    lines = [SIGNS if c.by_signs else VIRTUAL] if c.virtual else []
    todo = {i: f". What to do: {fix}" for i, fix in c.fixes.items()}
    lines += [f"\u2718 Failed: {failed_name(c, i)} ({i}){todo.get(i, '.')}" for i in c.failed if i not in unproven]
    lines += [f"? Not proven, because {why}: \"{PLAIN[i][0]}\" ({i})" for i, why in unproven.items()]
    lines += [f"? Not clear: \"{PLAIN[i][0]}\" ({i}){todo.get(i, '')}" for i in c.open if i not in unproven]
    lines += [f"\u2714 Passed, with a warning: {WARNED.get(i, PLAIN[i][0])} ({i}){todo.get(i, '')}" if i in c.warned else f"\u2714 Passed: {PLAIN[i][0]} ({i})" for i in c.passed]
    if any(i in c.own and i not in unproven for i in c.failed):
        lines.append(f"{words([i for i in c.own if i in c.failed])}: TGOS's own demand. No anti-cheat is known to ask for it.")
    if c.at:
        lines.append(f"Measured at {dt.datetime.fromtimestamp(c.at).strftime('%H:%M on %Y-%m-%d')}.")
    return Section("Security checks of this PC", lines + [note])


# --- the reason -------------------------------------------------------------------------------------------------------------------------------

def after(seconds: float) -> str:
    n = int(round(seconds))
    if n < 2:
        return "right away"
    if n < 120:
        return f"after {n} seconds"
    return f"after {round(n / 60)} minutes" if n < 7200 else f"after {round(n / 3600)} hours"


def length(f: Facts) -> str:
    """" after 14 seconds", to stand behind "closed" and "crashed"; "" if the PC's clock was changed, because then nobody knows it."""
    return "" if f.session.clock_moved else f" {after(f.lasted)}"


def one_kind(entries: list[dict]) -> str:
    """The kind (games.KIND_BY_STATUS) that all entries of this game share, "" for none or a mix: Steam's one "Call of Duty" app starts several titles."""
    kinds = {games.advice(e).kind for e in entries}
    return kinds.pop() if len(kinds) == 1 else ""


OF_VALVE = ("vac", "valve-anti-cheat")


def anti_cheats(f: Facts) -> list[str]:
    """The names of the anti-cheats: the list's, else those whose files the game brings. Valve's own is left out: it never stops a start."""
    ids = [str(a).lower() for e in f.entries if isinstance(e.get("anti_cheat"), list) for a in e["anti_cheat"]] or list(f.shipped)
    return list(dict.fromkeys(games.ANTI_CHEAT_NAMES.get(a, clean(a, 60)) for a in ids if a not in OF_VALVE))


def only_valves(f: Facts) -> bool:
    return not anti_cheats(f) and any(str(a).lower() in OF_VALVE for e in f.entries if isinstance(e.get("anti_cheat"), list) for a in e["anti_cheat"])


def no_anti_cheat(f: Facts) -> str:
    """What TGOS knows of a game for which anti_cheats() has no name."""
    return ("Its anti-cheat is Valve's own (VAC), which runs on Linux. TGOS knows of no case where it keeps a game from starting" if only_valves(f) else
            "TGOS doesn't know of an anti-cheat in this game")


def epic_words(ready: Readiness) -> list[str]:
    return list(dict.fromkeys(EPIC_NAMES[n][0] if n in EPIC_NAMES else f"\"{clean(n, 40)}\"" for n in ready.failing))


def again(s: Session, first: str = "Start the game again.") -> list[str]:
    """What helps with a crash or an end without a reason."""
    if s.launcher == "steam":
        return [f"{first} If it happens every time, let Steam check its files: the game's Properties, Installed Files, Verify integrity.",
                *(["Another Proton version can help: the game's Properties, Compatibility."] if s.proton else [])]
    return [f"{first} If it happens every time, let the launcher check the game's files, if it offers that, or install the game again."]


def ended_with(s: Session) -> str:
    """How it ended, in words: the launcher's signal or code. 128 and more than that: usually ended by a signal. Under Proton a number is only the lowest
    byte of the game's own, so nothing more is read into it."""
    if s.signal:
        return f"Its launcher wrote that signal {s.signal} ended it ({gamelogs.SIGNALS.get(s.signal, 'no known meaning')})."
    n = s.exit_code or 0
    if n in NO_START and s.lasted <= AT_START and not s.clock_moved:
        return f"Its program couldn't be started (code {n}): a file is missing, or Proton isn't installed."
    if n - 128 in gamelogs.SIGNALS:
        return f"It ended with the code {n}, which usually stands for {gamelogs.SIGNALS[n - 128]}."
    return f"It ended with the error code {n}."


def _list_says(f: Facts, kind: str, ac: str) -> str:
    """Why the game list expects no start on this PC."""
    if kind == "windows":
        return f"its anti-cheat, {ac}, runs on Windows only, so the game doesn't let Linux PCs in"
    if games.advice(f.entries[0]).headline == games.STEAMOS_ONLY:
        return f"on Linux, {ac} was seen to let it run only on Valve's SteamOS"
    return f"its publisher hasn't turned on {ac} for Linux"


def offline(f: Facts) -> str:
    """What of this game runs without its anti-cheat, by the game list ("story mode"), "" if it says nothing of that."""
    found = {e.get("offline_play") for e in f.entries}
    one = found.pop() if len(found) == 1 else None
    return clean(one, 60) if isinstance(one, str) else ""


def explain(f: Facts) -> Why:
    """The best explanation of one start, whether it is worth a saved report, and whether a notice."""
    s, c, when = f.session, f.checks, length(f)
    early, soon, at_once = (not s.clock_moved and f.lasted <= x for x in (EARLY, SOON, AT_ONCE))
    if early and f.tries >= TRIES:
        soon = at_once = True
    acs = anti_cheats(f)
    ac = words(acs) or "its anti-cheat"
    kind = one_kind(f.entries)
    closed = kind in ("windows", "pending")
    v2 = any(e.get("profile") == "eac-linux-v2" and games.advice(e).kind in ("open", "verified") for e in f.entries)
    ifyou = "" if f.lasted <= AT_ONCE else IF_YOU
    refused = next((x for x in f.said if not x.ok), None)
    let_in = [x for x in f.said if x.ok]                          # its log says that it started, or that the player may play: then nothing else blames it
    loaded = any(x.who == "Easy Anti-Cheat" for x in let_in)
    failed = not f.shut and (s.exit_code not in (None, 0) or bool(s.signal))          # after its orderly end the launcher only waits for what is left over
    stopped = not f.signal and failed and (s.exit_code in STOPPED or s.signal in FROM_OUTSIDE)
    no_start = early and failed and s.exit_code in NO_START and s.lasted <= AT_START  # its program never ran: nothing of the game can have refused anything

    # What this PC misses of the things that Epic publishes for Easy Anti-Cheat on Linux. What Epic's launcher looks at itself and finds in order is no reason.
    asked = [i for i in c.failed if i not in c.own and i not in c.unproven and not (f.ready and not f.ready.failing and i in {cid for _, cid in EPIC_NAMES.values()})] if v2 else []
    found = epic_words(f.ready) if v2 and f.ready and f.ready.failing else []
    shut = early and closed and not let_in and not offline(f)          # one that ran for longer does open: Rust and Apex Legends refuse only online play

    def apart(what: str) -> str:
        """What else would keep the game out, beside a crash or a program that did not start."""
        return (f"Whatever caused it, the game doesn't open on Linux: {_list_says(f, kind, ac)}." if shut else "" if let_in or not early else
                f"Apart from {what}: Epic's launcher found a problem for Easy Anti-Cheat on this PC: {words(found)}." if found else
                f"Apart from {what}: this PC doesn't meet all that Easy Anti-Cheat asks for. What fails here: {words(short(asked))}." if asked else "")

    if f.missing_runtime and early and not let_in and not f.signal and not f.graphics and not stopped and not no_start and (not refused or refused.code in (204, 206)):
        return Why("runtime", "likely", f"{f.name} closed{when}: a part of its anti-cheat is missing",
                   f"This game needs Steam's free tool \"{f.missing_runtime}\", and TGOS doesn't find it in your Steam library. That's the most likely reason. {_runtime(f)[0]} {checks_in_short(c)}",
                   [f"{next(games.ANTI_CHEAT_NAMES[a] for a, (_, tool) in RUNTIMES.items() if tool == f.missing_runtime)} runs on Linux through Steam's tool \"{f.missing_runtime}\". TGOS doesn't find it in your Steam library.",
                    *([f"Easy Anti-Cheat wrote: \"{refused.words}\" (number {refused.code})."] if refused else [])], [*_runtime(f), *again(s, "If that doesn't help, start it once more.")[:1]], True, soon)
    if refused and (early or s.clock_moved or refused.who == "Fortnite"):             # a game that ran on for longer did not end because of it
        return _refused(f, refused, kind, shut, found, asked, v2)
    if f.graphics and not f.shut and not no_start:                                    # also before `stopped`: a game that stands still is ended with Steam's button
        else_ = apart("that")
        tool = f"The game also needs Steam's free tool \"{f.missing_runtime}\" for its anti-cheat, and TGOS doesn't find it in your Steam library." if f.missing_runtime and early and not (let_in or shut) else ""
        return _graphics(f, when, f"{else_} {tool}".strip(), [ONLY_WINDOWS, *_windows_too(f)] if shut else [*(_runtime(f) if tool else ["Start the game again."]), *(_fixes(f) if else_ else [])] if else_ or tool else [])
    if stopped:
        return Why("stopped", "recorded")

    if f.signal:
        how = gamelogs.SIGNALS.get(f.signal, f"signal {f.signal}")
        else_ = apart("the crash")
        fine = " Easy Anti-Cheat itself had started without a problem." if loaded else ""
        late = "" if early else " Some games crash while they close: then nothing is wrong."
        looks = "" if shut else " That looks like an ordinary crash, not like a failed security check."
        return Why("crash", "recorded", f"{f.name} crashed{when if early or not when else f' at its end,{when}'}",
                   f"The system recorded a crash of the game ({how}).{fine}{looks}{late} {else_ + ' ' if else_ else ''}{checks_in_short(c)}",
                   [f"The system's list of crashes has an entry for this game: {how} (signal {f.signal}).",
                    *(["Easy Anti-Cheat's log says that it was loaded into the game, so it had let the game start."] if loaded else
                      ["An anti-cheat that turns a PC away usually closes the game without a crash. " + (f"{refused.who} wrote: \"{refused.words}\". Whether that has to do with the crash isn't known." if refused else f"TGOS found no message from {ac}, so it can't rule it out.")] if acs else []),
                    *([else_] if else_ else [])],
                   [ONLY_WINDOWS, *_windows_too(f)] if shut else _runtime(f) + again(s) + (_fixes(f) if else_ else []), bool(acs) or early, bool(acs) and soon)
    if no_start:
        else_ = apart("that")
        return Why("error", "recorded", f"{f.name} closed{when} with an error", f"{ended_with(s)} {else_ + ' ' if else_ else ''}{checks_in_short(c)}",
                   [f"{ended_with(s)} So this wasn't a security check: the game itself didn't run yet.", *([else_] if else_ else [])],
                   [ONLY_WINDOWS, *_windows_too(f)] if shut else [*_proton(s), *again(s), *(_fixes(f) if else_ else [])], True, bool(acs))
    if early and not let_in and (found or asked or (v2 and c.virtual)):
        return _not_ready(f, found, asked, when, soon, ifyou)
    if early and closed and not let_in and not offline(f):
        return _not_on_linux(f, kind, ac, when, soon, ifyou)

    only = f"Only its online play is closed on Linux: {_list_says(f, kind, ac)}. Its {offline(f)} isn't affected." if closed and offline(f) and not let_in else ""
    said = ("Easy Anti-Cheat wrote that it had loaded into the game" if loaded else f"{refused.who} wrote: \"{refused.words}\"" if refused else f"TGOS found no message from its anti-cheat ({ac})" if acs else
            no_anti_cheat(f))
    if failed:
        doubt = ("That looks more like a crash than like a failed security check." if loaded else
                 f"That looks like a crash, but TGOS can't rule out its anti-cheat ({ac})." if acs else f"{no_anti_cheat(f)}.")
        return Why("error", "recorded", f"{f.name} closed{when} with an error", f"{ended_with(s)} {doubt} {only or checks_in_short(c)}",
                   [f"{ended_with(s)} A game that closes normally ends with code 0.", f"{said}.", *([only] if only else [])],
                   _runtime(f) + again(s), early, bool(acs) and soon)
    if early and f.crashed_before:
        return Why("unknown", "unknown", f"{f.name} closed{when}, after one of its processes had crashed",
                   f"The system recorded the crash {after(f.crashed_before - s.start)}. TGOS can't tell whether it ended the game. {said}. {only or checks_in_short(c)}",
                   [f"One of the game's processes crashed {after(f.crashed_before - s.start)}, and the game was gone {after(f.lasted)}. A window that reports a crash can keep a crashed game open for a while. But it can also have been a "
                    "helper that the game doesn't need.", *([only] if only else [])], [*_runtime(f), *again(s)], True, bool(acs) and soon)
    if at_once:
        nocrash = "found no recorded crash" if f.signal == 0 else "couldn't look into the system's list of crashes"
        row = f"That was {f.tries} short starts in a row. " if f.tries >= TRIES else ""
        return Why("unknown", "unknown", f"{f.name} closed{when}, and didn't say why",
                   f"{said}, and {'TGOS ' if loaded or refused or not (acs or only_valves(f)) else ''}{nocrash}. {row}{only or checks_in_short(c)}{IF_YOU}",
                   ["TGOS found no reason. Its own log says that it shut down normally, so it didn't crash. It may have shown its message in a window of its own, or been closed by you." if f.shut else
                    "TGOS found no reason. The game may have crashed without a record, shown its message in a window of its own, or been closed by you.", *([only] if only else [])],
                   [*_runtime(f), *again(s, "Start it once more and look for a message in the game's own window.")], True, bool(acs))
    return Why("normal", "unknown")


def _not_ready(f: Facts, found: list[str], asked: list[str], when: str, soon: bool, ifyou: str) -> Why:
    """This PC misses something that Epic publishes for Easy Anti-Cheat on Linux: as Epic's launcher found (`found`), or as TGOS's own checks did (`asked`)."""
    c = f.checks
    general = c.mode == "general" and not c.virtual and any(i in OF_THE_MODE for i in [*asked, *(EPIC_NAMES[n][1] for n in (f.ready.failing if found else []) if n in EPIC_NAMES)])
    vm = c.virtual and not found
    title = (c.vm.replace("This", "this") if vm else "TGOS is in General mode" if general else "this PC doesn't meet Easy Anti-Cheat's requirements" if found else
             "this PC doesn't meet all of Easy Anti-Cheat's requirements")
    start = ("Easy Anti-Cheat doesn't support virtual machines." if vm else "Its anti-cheat needs protections that are off in General mode." if general else
             f"Epic's launcher checked this PC for Easy Anti-Cheat and found: {words(found)}." if found else
             f"Easy Anti-Cheat for Linux asks for more than this PC has. What fails here: {words(short(asked))}.")
    other = [i for i in c.failed if (i not in OF_THE_MODE and i not in c.unproven) or _more_than_a_restart(c, i)] if general else []
    also = f" A restart alone doesn't repair {words(short(other, fixes=c.fixes))}: the report says what does." if other else ""
    reason = [f"{c.vm}. Easy Anti-Cheat doesn't support virtual machines."] if c.virtual else []
    if found:
        reason.append(f"Before this start, Epic's launcher wrote what doesn't fit Easy Anti-Cheat for Linux on this PC: {words(found)} (in its log: {', '.join(clean(n, 40) for n in f.ready.failing)}).")
        apart = [i for n in f.ready.failing if n in EPIC_NAMES for i in [EPIC_NAMES[n][1]] if i in c.passed]
        if apart:
            reason.append(f"TGOS's own check of {words(short(apart))} passed, so Epic's launcher and TGOS disagree.")
    elif asked:
        reason.append(f"Epic publishes what Easy Anti-Cheat for Linux asks for, and TGOS checks the same things. These checks fail on this PC: {words(short(asked, 99))}.")
    if general:
        reason.append("This start of the PC is General mode, which switches some of these protections off.")
    return Why("not_ready", "found" if found else "likely", f"{f.name} closed{when}: {title}",
               f"{start} That's the most likely reason. {f'{MODE_FIX}{also} ' if general else ''}{checks_in_short(c, vm)}{ifyou}", reason + ["So the game may have been turned away."],
               [c.not_here] if c.virtual else _fixes(f), True, soon)


def _graphics(f: Facts, when: str, else_: str, first: list[str]) -> Why:
    """The card stopped responding shortly before the end, by the kernel's log. `else_`: what keeps the game out all the same, and `first` what to do about that."""
    s, g = f.session, f.graphics
    gap = after(max(0.0, (s.end or g.at) - g.at)).removeprefix("after ")
    how, before = f"the graphics card {graphics.did(g)}, and {graphics.how(g)}. {graphics.effect(g)}", "Right" if gap == "right away" else gap[0].upper() + gap[1:]
    its = any(pid in s.pids for _, pid in g.named) and not s.flatpak
    crash = [f"The system also recorded a crash of the game (signal {f.signal}). Programs often crash when they lose the card."] if f.signal else []
    return Why("graphics", "recorded", f"{f.name} closed{when}: the graphics card {graphics.did(g, had=True)}",
               f"{before} before the end {how} That's the most likely reason, and no sign of a failed security check. {else_ or checks_in_short(f.checks)}",
               [f"{before} before the end of the game {how}", *graphics.seen(g, its), *crash,
                "That the game closed because of it is likely, not proven: the game itself didn't say why.", *([else_] if else_ else [])],
               [*([] if g.fine else [graphics.RESTART]), *(first or [f"Start the game again. {graphics.AFTER_THAT}" if g.fine else "Start the game again after that."]), graphics.AGAIN, *again(s)[1:], graphics.AFTER_AN_UPDATE],
               True, not f.graphics_told)


def _runtime(f: Facts) -> list[str]:
    return [f"In Steam, open your Library, search for \"{f.missing_runtime}\" and install it. Then start the game again."] if f.missing_runtime else []


def _proton(s: Session) -> list[str]:
    return ["See if Proton is there: in Steam, open your Library and search for \"Proton\". If no version is installed, install one."] if s.launcher == "steam" and s.proton else []


def _more_than_a_restart(c: Checks, i: str) -> bool:
    """A check that General mode fails anyway, and that a restart alone does not repair: a switch in the firmware is off, an option was added, or a driver
    without a signature is loaded. All but the first stand in the way of Protected Gaming Mode too (review of E-630)."""
    fix = c.fixes.get(i, "")
    return i in OF_THE_MODE and i in c.failed and bool(fix) and not (fix.startswith("Restart") and not MORE_THAN_A_RESTART.search(fix))


def _fixes(f: Facts) -> list[str]:
    """What to do about the failed checks, in the order that helps. TGOS's own demands are left out: no anti-cheat asks for them, and what helps with one of
    them can cost the player something (K-10: the disk's unlocking through the TPM). Their advice stands beside the checks."""
    c, unproven = f.checks, f.checks.unproven
    failed = [i for i in c.failed if i not in c.own]
    if not failed:
        if c.known and not c.open:
            return [f"TGOS's own checks found nothing to repair{' that an anti-cheat is known to ask for' if c.failed else ''}. Restart the PC and start the game once more. If it stays like this, ask the game's support, and quote the words above."]
        names = f.ready.failing if f.ready else []
        ours = [n for n in names if n in EPIC_NAMES and EPIC_NAMES[n][1]]
        rest = [n for n in names if n not in ours]
        return ([f"Open the TGOS Security Dashboard, or run: ujust tgos-status. It says what to do{f' about this: {words(epic_words(Readiness(0.0, ours)))}' if ours else ''}."] if ours or not rest else []) + (
            [f"TGOS has no check of its own for this: {words(epic_words(Readiness(0.0, rest)))}. Quote it to the game's support."] if rest else [])
    # General mode switches some protections off itself; of those only the IOMMU can also need a change in the firmware. (A normal start that has lost its options
    # is another case, mode "unmarked": there a restart changes nothing, and the check says what does.)
    general = c.mode == "general"
    todo = [f"{failed_name(c, i)}: {c.fixes[i]}" for i in failed if i in c.fixes and i not in unproven and (not general or i not in OF_THE_MODE or _more_than_a_restart(c, i))]
    return [MODE_FIX, *todo] if general else todo or ["Open the TGOS Security Dashboard: it says what to do about each failed check."]


def _refused(f: Facts, said: Said, kind: str, shut: bool = False, found: list[str] = (), asked: list[str] = (), v2: bool = False) -> Why:
    """The words of an anti-cheat or of the game. `shut`: the game list says that this game does not open on Linux. `found`, `asked`: as in _not_ready();
    `v2`: the game asks for Easy Anti-Cheat Linux v2."""
    s, c = f.session, f.checks
    when = length(f)
    if said.who == "Fortnite":
        return Why("refused", "said", f"{f.name}: Epic's servers don't let you play online right now",
                   f"Fortnite wrote: \"{said.words}\". {checks_in_short(c)}",
                   [f"Fortnite wrote: \"{said.words}\".", "Going by its wording, that's an answer from Epic's servers about requirements that aren't met. It doesn't name them, and TGOS hasn't "
                    "seen this line on a real PC before."]
                   + ([f"Epic's launcher found: {words(epic_words(f.ready))}."] if f.ready and f.ready.failing else []), _fixes(f), True, True)
    meaning, more, todo = EAC_MEANS.get(said.code, EAC_UNKNOWN)
    if said.code == 204 and kind in ("open", "verified"):
        todo = ["TGOS's list says that this game's publisher had turned Linux on. That may have changed: see the game's news.", *todo]
    likely = ""
    if said.code not in (204, 505):                               # those two say why; the others leave it open, and these are the likely reasons
        if shut:
            likely, more, todo = f"Most likely reason: {_list_says(f, kind, words(anti_cheats(f)) or 'its anti-cheat')}.", "", [ONLY_WINDOWS, *_windows_too(f)]
        elif c.virtual and v2:
            likely, more, todo = f"Most likely reason: {c.vm.replace('This', 'this')}, and Easy Anti-Cheat doesn't support those.", "", [c.not_here]
        elif found or asked:
            likely = (f"Most likely reason: before this start, Epic's launcher found this problem for Easy Anti-Cheat on this PC: {words(found)}." if found else
                      f"Most likely reason: Easy Anti-Cheat for Linux asks for more than this PC has. What fails here: {words(short(asked))}.")
            more, todo = "", [*_fixes(f), *todo]
    title = {505: "Easy Anti-Cheat didn't reach its server"}.get(said.code, "Easy Anti-Cheat didn't start" if said.code in EAC_MEANS else "Easy Anti-Cheat wrote an unknown message")
    return Why("refused", "said", f"{f.name} closed{when}: {title}",
               f"Easy Anti-Cheat wrote: \"{said.words}\" (number {said.code}). {meaning} {likely + ' ' if likely else ''}{'' if said.code == 505 else checks_in_short(c, 'virtual machine' in likely)}",
               [f"Easy Anti-Cheat's own log says how its start ended: \"{said.words}\" (number {said.code}).", meaning, *(x for x in (more, likely) if x),
                *(["Epic publishes no list of these numbers. The meaning is from reports of other players and developers."] if said.code in EAC_MEANS else [])],
               _runtime(f) + todo + (again(s)[1:] if said.code in (206, 210) and not likely else []), True, True)


ONLY_WINDOWS = "Play it on Windows. Only the publisher can open the game to Linux players."
NO_LINUX = "It found no Linux version of itself for this game. Most likely the game's publisher hasn't turned Linux on, or has turned it off."
# What a number of Easy Anti-Cheat's launcher means: for the notice, what the report adds, and what to do. Epic publishes no list of them: the meanings are from
# reports of players and developers (evidence/why-game-quit/README.md). A number that is not here gets no meaning.
EAC_MEANS = {
    204: (NO_LINUX, "", [ONLY_WINDOWS]),
    206: ("Its Linux part couldn't be loaded. The number doesn't say why.", "It can be a requirement of the game that this PC doesn't meet, or a problem with Proton.",
          ["Start the game once more and read the message in the small window that opens: for games with the new Easy Anti-Cheat for Linux it names the requirement."]),
    210: ("That's its general error: it doesn't say which step failed, or that a security check did.", "",
          ["Start the game once more. If it happens every time, let the launcher check the game's files."]),
    505: ("It started the game without protection, which online servers don't accept. Most likely that's a network problem, not a failed security check of this PC.", "",
          ["Check the internet connection, and try turning off any VPN, ad blocker or DNS filter. Then start the game again."]),
}
EAC_UNKNOWN = ("TGOS doesn't know what this number means.", "", ["Start the game once more. If it happens every time, look the message up on the game's support pages."])


SIGNALS_HERE = (("secure_boot", "SB-1", "Secure Boot"), ("tpm", "TPM-1", "a TPM 2.0"))       # what publishers name, and TGOS's check of the same thing
NO_START = (126, 127)
WITHOUT_FIX = "open the TGOS Security Dashboard: it says what to do."
# A box that the anti-cheat shows itself, which TGOS cannot see (evidence/why-game-quit/README.md).
OWN_BOX = {"javelin": "If a small window said \"Wine, Proton, and Steam Deck are not supported by this application!\", that was the game's own answer: it doesn't let Linux in."}


def _not_on_linux(f: Facts, kind: str, ac: str, when: str, soon: bool, ifyou: str) -> Why:
    c = f.checks
    one = games.advice(f.entries[0])
    steamos = kind == "pending" and one.headline == games.STEAMOS_ONLY
    pc = checks_in_short(c) + ("" if steamos else " No setting on this PC will get the game to let you in.")
    reason = [f"TGOS's list of games says: {one.text}"]
    dates = sorted(str(e.get("last_reviewed")) for e in f.entries if e.get("last_reviewed"))
    if dates:
        reason.append(f"That entry was last checked on {clean(dates[0], 20)}. If the publisher has opened the game for Linux since then, TGOS doesn't know it yet.")
    reason += [t for ac_id, t in OWN_BOX.items() if any(ac_id in (e.get("anti_cheat") or []) for e in f.entries)]
    return Why("steamos" if steamos else kind, "known", f"{f.name} closed{when}",
               f"Most likely reason: {_list_says(f, kind, ac)}. {pc}{ifyou}", reason,
               [ONLY_WINDOWS, *_windows_too(f)], True, soon)


def _windows_too(f: Facts) -> list[str]:
    """The publisher requires Secure Boot or a TPM of Windows PCs too, and TGOS's check of it fails here: then "play it on Windows" is not the whole advice.
    The check's own advice follows whole: TGOS starts with Secure Boot on only once its key is enrolled, and BitLocker can ask for its recovery key."""
    c = f.checks
    asked = {sig for e in f.entries for t in games.trust_statements(e) if t.kind == "required_on_windows" for sig in t.signals}
    return [f"On Windows its publisher asks for {name}, for the whole game or for a part of it (see below), and TGOS's own check of it fails on this PC. If what you play there needs it: {c.fixes.get(cid) or WITHOUT_FIX}"
            for sig, cid, name in SIGNALS_HERE if sig in asked and cid in c.failed]


# --- the report -------------------------------------------------------------------------------------------------------------------------------

SOURCES = {
    "said": "How sure this is: the message is quoted from the log. What it means is TGOS's own reading of it.",
    "found": "How sure this is: what the launcher found is written down. That the game closed because of it is likely, not proven: the game itself didn't say why.",
    "known": "How sure this is: likely, not proven. The game itself didn't say why.",
    "likely": "How sure this is: likely, not proven. The game itself didn't say why.",
    "recorded": "How sure this is: the {} is recorded. What caused it isn't known.",
    "unknown": "How sure this is: TGOS doesn't know the reason.",
}


def asks_for(f: Facts) -> Section | None:
    """What the publisher says it asks for (Secure Boot, a TPM, attestation), and what this PC has."""
    lines, c = [], f.checks
    for t in [t for e in f.entries for t in games.trust_statements(e)]:
        have = [f"{c.vm}{'' if c.by_signs else ', not a real PC'}."] if c.virtual else []
        for sig, cid, name in SIGNALS_HERE:
            if sig in t.signals and cid in c.passed + c.failed:
                have.append(f"{WARNED[cid]}." if cid in c.warned and cid in WARNED else f"This PC has {name}: {'yes' if cid in c.passed else 'no'}.")
        lines += [f"{t.by}, {t.date}: {t.said}", " ".join(have + [t.meaning])]
    return Section("What its publisher asks for", list(dict.fromkeys(lines))[:12]) if lines else None


def in_lines(text: str, most: int = problems.MAX_LINE) -> list[str]:
    """A long text as lines of at most `most` characters, cut after a sentence: nothing of it is lost, least of all a warning at its end."""
    text, out = clean(text, 4000), []
    while len(text) > most:
        cut = max(text.rfind(end, 0, most) for end in (". ", ": ", "; "))
        cut = cut + 1 if cut > 0 else text.rfind(" ", 0, most) if " " in text[1:most] else most
        out.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    return [*out, text]


def report(f: Facts, w: Why, boot_id: str = "") -> Problem:
    s = f.session
    clock = lambda at: dt.datetime.fromtimestamp(at).strftime("%H:%M:%S")  # noqa: E731
    seen = [f"It started at {clock(s.start)} and ended at {clock(f.shut or s.end or s.start)}, {after(f.lasted)}." if not s.clock_moved else
            f"It started at {clock(s.start)}. The PC's clock was changed while it ran, so TGOS doesn't know how long that was."]
    if f.shut:
        seen.append("Its own log says that it shut down normally." + (f" A process that was left over crashed at {clock(f.crashed_after)}." if f.crashed_after else ""))
    if f.signal:
        seen.append(f"The system recorded a crash of the game (signal {f.signal}).")
    elif f.signal is None:
        seen.append("TGOS can't match the system's list of crashes to a game whose launcher runs in a Flatpak." if s.flatpak else
                    "So TGOS didn't look for a crash in the system's list either." if s.clock_moved else "TGOS couldn't read the system's list of crashes.")
    elif f.crashed_before:
        seen.append(f"One of its processes crashed at {clock(f.crashed_before)}, before the end. The system recorded no crash at the end.")
    elif not f.crashed_after:
        seen.append("The system recorded no crash of the game." + (" A Windows game can crash without such a record." if s.proton and not f.shut else ""))
    if g := f.graphics_other or (f.graphics if w.cause != "graphics" else None):       # the second: another reason came first
        whose = f" It had stopped the work of {words([f'{chr(34)}{n}{chr(34)}' for n, _ in g.named])}." if g.named else ""
        seen.append(f"At {clock(g.at)} the graphics card {graphics.did(g, had=True)}, and {graphics.how(g)}.{whose}{' TGOS sees no sign that this ended the game.' if g is f.graphics_other else ''}")
    elif not f.graphics and not s.clock_moved:
        if f.graphics_before:
            seen.append(f"At {clock(f.graphics_before)}, while the game was running, the graphics driver had reported a stop or an error. TGOS showed a notice about it then.")
        seen.append(f"TGOS found no line of the graphics driver that says that the card stopped responding {'in the last three minutes ' if f.lasted > GRAPHICS else ''}before the end." if f.graphics_read else
                    "TGOS couldn't read the kernel's log, so it doesn't know whether the graphics card had stopped responding.")
    if s.exit_code not in (None, 0):
        seen.append(f"The launcher noted that the game ended with code {s.exit_code}. A game that closes normally ends with code 0.")
    if s.signal:
        seen.append(f"The launcher wrote that signal {s.signal} ended it.")
    for x in f.said:
        seen.append(f"{x.who} wrote: \"{x.words}\"" + (f" (number {x.code})" if x.who == "Easy Anti-Cheat" else "") + ".")
    if f.ready is not None:
        seen.append("Epic's launcher found nothing missing for Easy Anti-Cheat on this PC (it doesn't look at the Secure Boot keys)." if not f.ready.failing else
                    f"Epic's launcher found a problem for Easy Anti-Cheat on this PC: {words(epic_words(f.ready))}.")
    acs = anti_cheats(f)
    if acs and not f.said:
        seen.append(f"Its anti-cheat{'' if len(acs) == 1 else 's'}: {words(acs)}. TGOS found no message from {'it' if len(acs) == 1 else 'them'} that it can read. Anti-cheats often don't say which check failed.")
    elif only_valves(f):
        seen.append(f"{no_anti_cheat(f)}.")
    elif not acs:
        seen.append("TGOS doesn't know whether this game has an anti-cheat: its list of games doesn't name one, and TGOS found no files of one that it knows.")
    sections = [Section("Why it closed", w.reason + [SOURCES[w.source].format({"crash": "crash", "graphics": f.graphics and graphics.recorded(f.graphics)}.get(w.cause) or ("signal" if s.signal else "code"))]), Section("What you can do", w.todo),
                checks_section(f.checks, OURS if w.source == "said" or w.cause == "not_ready" else NOT_OURS), Section("What TGOS saw", seen), asks_for(f)]
    sections = [x for x in sections if x and x.lines]
    end = f.shut or (s.end if s.end is not None else s.start)
    return Problem("game_quit", problems.make_id(f"game/{f.name}", end), problems.utc(end), clean(w.title, problems.MAX_TITLE), clean(w.summary, problems.MAX_SUMMARY),
                   [Section(clean(x.heading, problems.MAX_TITLE), [part for line in x.lines for part in in_lines(line)]) for x in sections], boot_id)


# --- putting it together on a PC --------------------------------------------------------------------------------------------------------------

def epic_entries(s: Session, entries: list[dict]) -> list[dict]:
    """The game list's entries for a game of Epic's launcher: by its AppName, else by its namespace."""
    by, _ = games.launcher_index(entries)
    return by.get(("epic", s.app)) or by.get(("epic_namespace", s.space)) or []


def identify(s: Session, home: Path, entries: list[dict]) -> tuple[str, list[dict], gamelogs.Installed]:
    """(the game's name, its entries in the game list, where it lies if it is one of Steam's)."""
    if s.launcher != "steam":
        own = epic_entries(s, entries)
        return (clean(str(own[0]["title"]), 120) if own else "A game from Epic's launcher that TGOS doesn't know" if re.fullmatch(r"[0-9a-f]{16,}", s.app) else
                f'"{s.app}"'), own, gamelogs.Installed()
    there, number = gamelogs.installed(home, s.app), games.number(s.app)
    mine = games.steam_index(entries)[0].get(number, []) if number is not None else []
    # Another way of playing the same app (FACEIT for Counter-Strike 2) says nothing about the app itself, unless the app has no entry of its own.
    own = [e for e in mine if games.number(e.get("steam_appid")) == number] or mine
    if there.name:                                               # from a file that any program of the player can write: in quotation marks, unless this app's title in TGOS's list begins so
        plain = re.sub("[\u2122\u00ae]", "", there.name).strip()      # Steam's "Call of Duty" is "Call of Duty: Warzone" in the list
        listed = plain and any(str(e["title"]).casefold().startswith(plain.casefold()) for e in own)
        there.name = plain if listed else f'"{gamelogs.quoted(there.name, 80)}"'
    return (there.name or (clean(str(own[0]["title"]), 120) if own else "A game that you added to Steam" if len(s.app) > 9 else f"Steam's game {s.app}")), own, there


def called(s: Session, want: str, home: Path, entries: list[dict]) -> bool:
    """Is `want` a word of this game's name?"""
    _, own, there = identify(s, home, entries)
    known = [there.name, s.app, *(str(e["title"]) for e in own), *(str(a) for e in own for a in (e.get("aliases") or []))]
    return any(games._matches("".join(games._words(want)), k) for k in known)


def in_a_row(s: Session, mine: list[Session]) -> int:
    """How many starts of this game in a row, this one included, ended early, each begun soon after the one before. `mine`: the log's starts, in their order."""
    n, last = 1, s
    for x in sorted((x for x in mine if same_game(x, s) and x.nth < s.nth), key=lambda x: x.nth, reverse=True):
        if x.clock_moved or x.lasted > EARLY or x.exit_code in STOPPED or x.signal in FROM_OUTSIDE or not 0 <= last.start - (x.end or 0) <= EARLY:
            break
        n, last = n + 1, x
    return n


def same_game(x: Session, s: Session) -> bool:
    """Of the same game and in the same launcher's logs, so that `nth` can be compared."""
    return (x.launcher, x.app, x.flatpak) == (s.launcher, s.app, s.flatpak)


def later(x: Session, s: Session) -> bool:
    """Was `x` started after `s`? In one log its order says so, whatever the PC's clock did. Between two logs only the clock can, and a time that is still to
    come was written while the clock was wrong, so before now."""
    return x.nth > s.nth if x.log == s.log else (s.end or s.start) <= x.start <= time.time() + 60


def gather(s: Session, home: Path, entries: list[dict], checks: Checks, run=gamelogs.run_bounded) -> Facts:
    """Everything the logs and the game list say about one start."""
    name, own, there = identify(s, home, entries)
    f = Facts(s, name, own, gamelogs.shipped_anti_cheats(there.folder), ready=s.ready)
    if s.launcher == "steam":
        prefix = there.prefix
        if s.proton:
            for ac in {str(a) for e in own if e.get("profile") == "proton-runtime" and games.advice(e).kind in ("open", "verified") for a in (e.get("anti_cheat") or [])} & set(RUNTIMES):
                app, tool = RUNTIMES[ac]
                if not gamelogs.installed(home, app).name:
                    f.missing_runtime = tool
    else:
        prefix = next((p for p in (home / base / "compat/compatdata" / s.app / "pfx" for base in gamelogs.EPIC_HOMES) if p.is_dir()), None)
    own_log = gamelogs.fortnite_says(home, s) if s.app == "Fortnite" else gamelogs.OwnLog()
    f.said = [x for x in (own_log.said, gamelogs.eac_said(prefix, s)) if x]
    crash = gamelogs.crash_of(s, run)
    f.checks, f.signal, f.crashed_before, f.shut = checks, crash.signal, crash.earlier, own_log.closed
    f.graphics, f.graphics_other, f.graphics_read = stopped_card(s, f.shut or s.end, bool(f.signal), run)
    f.graphics_told = f.graphics is not None and graphics.was_told(home, f.graphics)
    f.graphics_before = max((at for at, _last, where in graphics.told(home) if where == "game" and s.start <= at <= (f.shut or s.end or 0.0) - GRAPHICS), default=0.0)
    if f.shut and crash.at > f.shut:                         # seen on a real PC: Fortnite had closed, and a process that was left over crashed 50 minutes later
        f.signal, f.crashed_after = 0, crash.at
    return f


def stopped_card(s: Session, end: float | None, crashed: bool, run=gamelogs.run_bounded) -> tuple[graphics.Stop | None, graphics.Stop | None, bool]:
    """(the stop of the graphics card that can have ended this start of a game, else the last one that did not, could TGOS look?). A start that ended without an error counts only if the driver named the game,
    if every program lost its picture, or if the end came soon after: whoever plays on for longer still had a picture."""
    if s.clock_moved or end is None:
        return None, None, False
    since = max(s.start, end - GRAPHICS)
    rows = graphics.kernel_rows(since - graphics.GAP, end + graphics.AROUND, run)      # beyond the end: a game can be gone before the driver has restarted the card. And before: no stop is cut in two
    clean_end = not crashed and s.exit_code in (None, 0) and not s.signal and s.lasted > EARLY
    mine = [g for g in graphics.stops_in(rows or []) if g.at < end + 1 and g.last >= since]      # the launcher's log has whole seconds
    if any(m and int(m[1]) in s.pids for m in (KILLED.search(x.text) for x in rows or [])) and not s.flatpak:
        return None, mine[-1] if mine else None, True            # the kernel ended the game because the memory was full
    for g in reversed(mine):
        hit = graphics.touches(g, set() if s.flatpak else s.pids)
        if hit or (hit is None and (not clean_end or end - g.last <= GRAPHICS_CLEAN)):
            return g, None, True
    return None, mine[-1] if mine else None, rows is not None


def epic_logs(home: Path) -> list[Path]:
    """The logs of Epic's launcher for Linux (the AppImage's and the Flatpak's), newest first: the name holds the time."""
    out = []
    for base in gamelogs.EPIC_HOMES:
        try:
            out += [home / base / "logs" / n for n in os.listdir(home / base / "logs") if gamelogs.EPIC_LOG.fullmatch(n)]
        except OSError:
            continue
    return sorted(out, key=lambda p: p.name, reverse=True)


def _written(log: Path) -> float:
    try:
        return os.lstat(log).st_mtime
    except OSError:
        return 0.0


def in_flatpak(log: Path, home: Path) -> bool:
    try:
        return log.relative_to(home).parts[:2] == (".var", "app")
    except ValueError:
        return False


def read_logs(home: Path) -> tuple[list[Session], list[Session]]:
    """(the starts of games that have ended, the one that ended last at the end, as far back as the logs go; those without an end)."""
    out: list[tuple[float, Session]] = []                        # (when it ended at the latest, the start)
    running: list[Session] = []

    def take(log, ended: list[Session], path: Path) -> None:
        for s in (*ended, *log.running.values()):
            s.flatpak, s.log = in_flatpak(path, home), str(path)
        # A log's order is right also where the PC's clock was changed: no start ended later than the one after it.
        ends = list(accumulate((s.wrote_end for s in reversed(ended)), min))
        out.extend(zip(reversed(ends), ended))
        running.extend(log.running.values())

    for p in gamelogs.steam_logs(home):
        log = gamelogs.SteamLog()
        take(log, [s for q in (p.with_name("gameprocess_log.previous.txt"), p) for s in map(log.feed, gamelogs.tail(q)) if s], p)
    count = 0
    for p in sorted(sorted(epic_logs(home), key=_written, reverse=True)[:EPIC_LOGS], key=lambda p: p.name):      # those written last: a game can end in an older one
        log = gamelogs.EpicLog(count)
        take(log, [s for s in map(log.feed, gamelogs.tail(p)) if s], p)
        count = log.count
    return [s for _, s in sorted(out, key=lambda x: x[0])], running


def sessions(home: Path) -> list[Session]:
    return read_logs(home)[0]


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


def look_into(s: Session, home: Path, entries: list[dict], run=gamelogs.run_bounded, ended: list[Session] = ()) -> tuple[Facts, Why, Problem]:
    """`ended`: all starts in the logs, for those just before this one."""
    checks, boot = this_pcs_checks()
    if _started_before(s):
        checks, boot = Checks(restarted=True), ""                # a start of the PC before this one: today's result does not speak for it
    f = gather(s, home, entries, checks, run)
    f.tries = in_a_row(s, ended)
    w = explain(f)
    return f, w, report(f, w, boot) if w.title else Problem("game_quit", "", problems.utc(s.end or s.start), "", "")


def _started_before(s: Session, uptime: Path = Path("/proc/uptime")) -> bool:
    """Was the game started before this start of the PC?"""
    try:
        return (s.end or s.start) < time.time() - float(uptime.read_text().split()[0])       # by its end: the clock can have been corrected since the start
    except (OSError, ValueError, IndexError):
        return False


# --- the watcher ------------------------------------------------------------------------------------------------------------------------------

class Watcher:
    """Follows the launchers' logs and hands every game that has ended to `ended`, SETTLE seconds after its end: then the last lines and the crash record are
    written, and whoever pressed Play again at once has the next start running, which is told instead. It keeps no result and works nothing out."""

    def __init__(self, home: Path, ended):
        self.home, self.ended = home, ended
        self.steam: dict[Path, tuple[gamelogs.Follow, gamelogs.SteamLog]] = {}
        self.epic: dict[Path, tuple[gamelogs.Follow, gamelogs.EpicLog, bool]] = {}
        self.waiting: dict[tuple[str, str], tuple[float, Session, object]] = {}      # by game: (when seen, its last end, the log it is in)
        self.recent: list[tuple[float, str]] = []                # (when, game) of the last short starts that were handed over
        self.born = time.time()
        self.turns: dict[int, tuple[float, Session]] = {}          # by id(): the starts that run, each with its number among those that this watcher saw; 0 for one from before the login
        self.count = self.over = 0                               # the last number that was given, and the highest one of a start that has ended

    def look(self) -> None:
        for p in gamelogs.steam_logs(self.home):
            if p not in self.steam:
                self.steam[p] = gamelogs.Follow(p, BEHIND), gamelogs.SteamLog()
        newest = epic_logs(self.home)[:EPIC_LOGS]
        for p in [p for p in self.epic if p not in newest and (not self.epic[p][1].running or len(self.epic) > 4 * EPIC_LOGS)]:      # not while a game runs in it
            self._read(*self.epic[p])
            self.epic.pop(p)[0].close()
        for p in reversed(newest):
            if p not in self.epic:                               # a log that was made after the first look is news from its first line, an older one is not
                new = bool(self.epic) and all(p.name > q.name for q in self.epic)
                self.epic[p] = gamelogs.Follow(p, BEHIND), gamelogs.EpicLog(), new
        for follow, log in self.steam.values():
            self._read(follow, log, False)
        for follow, log, new in self.epic.values():
            self._read(follow, log, new)
        self._hand_over()

    def _read(self, follow, log, new: bool) -> None:
        """What a log holds at the watcher's first look is old news, everything after it is new. The clock is not asked: it can be corrected after the login."""
        for line in follow.lines():
            s = log.feed(line)
            for x in log.running.values():
                if id(x) not in self.turns:
                    fresh = new or not follow.old
                    self.count += fresh
                    # Those of the first look come in the order of the files, so they are put in the order of their times, before all later ones: a launcher's very first log, or a watcher that was started again.
                    self.turns[id(x)] = (self.count if fresh else x.start / 1e11 if x.start >= self.born - 5 else 0), x
            if s:
                self.over = max(self.over, self.turns.pop(id(s), (0, s))[0])
            if s and (new or not follow.old):
                self.waiting[s.launcher, s.app] = time.monotonic(), s, log

    def runs(self) -> Session | None:
        """The game that runs now, as far as the logs say: the last one that was started, since this login. Where a launcher died, its log has no end for its game; so a game that was
        started before one that has ended does not count. By the order in which the starts came, because the PC's clock can be corrected after the login."""
        logs = [log for _, log in self.steam.values()] + [log for _, log, _ in self.epic.values()]
        s = max((s for log in logs for s in log.running.values() if s.launched and not s.setup), key=lambda s: self.turns[id(s)][0], default=None)
        return s if s and self.turns[id(s)][0] > self.over else None

    def _hand_over(self) -> None:
        now = time.monotonic()
        for game, (at, s, log) in list(self.waiting.items()):
            following = log.running.get(s.app)
            if following is not None and following.launched:     # started again: nothing is told about the start before, and it does not count as told
                del self.waiting[game]
            elif now - at >= (max(SETTLE, QUIET) if self._too_many(s, now) else SETTLE):
                del self.waiting[game]
                if s.lasted <= EARLY and s.exit_code not in STOPPED and s.signal not in FROM_OUTSIDE:        # the others are hardly ever told
                    self.recent.append((now, s.app))
                self.ended(s)

    def _too_many(self, s: Session, now: float) -> bool:
        self.recent = [(at, app) for at, app in self.recent if now - at < MANY_SECONDS]
        return len(self.recent) >= MANY or sum(app == s.app for _, app in self.recent) >= MANY_OF_ONE


class Card:
    """Listens to the kernel's log while a game runs, and hands over a graphics card that stopped responding: SETTLE seconds later, or as soon after that as the driver has said how it ended
    (LAST_WORD), if the game's log has no end by then: a game that has ended is told as that. Once for each start of a game, and once more if the card came back at first and a later stop of it
    does not end well: then the PC needs a restart (D-385). A stop that did not concern the game, a browser's for example, does not count."""

    def __init__(self, stopped, log: graphics.NewLines | None = None):
        self.stopped, self.log = stopped, log or graphics.NewLines()
        self.told = None, False                                  # the start that was told, and whether the card was back then
        self.seen = None                                         # (when seen, the time of the driver's line, the start) of a stop that waits
        self.rows: list[graphics.Row] = []                       # ... and the kernel's lines about a card since then

    def look(self, s: Session | None) -> None:
        key = instance(s) if s else None
        if key is None:
            self.log.close()
            self.seen = None
            return
        if self.seen and self.seen[2] != key:
            self.seen = None
        for x in self.log.rows():
            if self.seen is None and self.told != (key, False) and graphics.begins(x.text):
                self.seen, self.rows = (time.monotonic(), x.at, key), []
            if self.seen and len(self.rows) < graphics.LINES and re.search(graphics.PICK, x.text):
                self.rows.append(x)
        waited = time.monotonic() - self.seen[0] if self.seen else 0.0
        if waited < graphics.SETTLE:
            return
        mine = [g for g in graphics.stops_in(self.rows) if graphics.touches(g, set() if s.flatpak else s.pids) is not False]
        if waited < graphics.LAST_WORD and any(g.state == "open" for g in mine):
            return                                               # the driver is still at it
        at, self.seen, fine = self.seen[1], None, all(g.fine for g in mine)
        if mine and not (fine and self.told[0] == key):
            self.told = key, fine
            self.stopped(graphics.UNIT[0].format(at=int(at), game=key))


STARTED_AGAIN = "The same game has been started again: nothing to tell about the start before."


def start_check(s: Session | str, run=subprocess.run) -> None:
    name = s if isinstance(s, str) else instance(s)
    if name is None:
        return
    try:
        run(["systemctl", "--user", "start", "--no-block", CHECK_UNIT.format(name)], timeout=30, stdin=subprocess.DEVNULL, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        print(f"tgos why: couldn't start the check: {exc}", file=sys.stderr)


def watch(home: Path, ended=start_check, sleep=time.sleep, turns: int | None = None, log: graphics.NewLines | None = None) -> int:
    w, card = Watcher(home, ended), Card(ended, log)
    from .dashboard import notice, sources
    # Once per login, not when this program is started again. The folder of the mark outlives a login by some seconds, and who sees the desktop end logs in again at once: so the login's number is in its name.
    login = "".join(c for c in os.environ.get("XDG_SESSION_ID", "")[:20] if c.isalnum())
    mark = notice.mark_path(sources.local_boot_id(), kind=f"graphics-login-{login}")
    if notice.first_time(mark):
        ended(graphics.UNIT[1].format(at=int(time.time())))
    elif mark is not None:
        w.born = min(w.born, _written(mark) or w.born)          # this program was started again: a game that began since the login still runs
    while turns is None or turns > 0:
        w.look()
        card.look(w.runs())
        turns = None if turns is None else turns - 1
        sleep(STEP)
    return 0


def check(name: str, home: Path, entries: list[dict] | None = None, tell=None, run=gamelogs.run_bounded, sleep=time.sleep) -> int:
    """`tgos why --check steam-1938090-1797397424`: explain this start, save the explanation, and show it if that helps. `tell(problem)` shows a notice; for a stop of
    the graphics card it gets a second argument, which it calls when the desktop has taken the notice."""
    m = graphics.INSTANCE.fullmatch(name)
    if m:
        return check_card(m, home, entries, tell, run)
    m = INSTANCE.fullmatch(name)
    if not m:
        print(f"tgos why: not a start of a game: {clean(name, 80)}", file=sys.stderr)
        return 2
    def of_this_game() -> tuple[list[Session], ...]:
        return tuple([s for s in x if s.launcher == m[1] and s.app == m[2]] for x in read_logs(home))

    def started_again(*logs: list[Session]) -> bool:
        return any(same_game(x, s) and later(x, s) and x.launched for log in logs or of_this_game() for x in log)

    mine, running = of_this_game()
    s = max((s for s in mine if int(s.start) == int(m[3])), key=lambda s: s.nth, default=None)
    if s is None:
        print("tgos why: the launcher's log has no such start of a game", file=sys.stderr)
        return 1
    if started_again(mine, running):
        print(STARTED_AGAIN)
        return 0
    entries = game_entries() if entries is None else entries
    f, w, p = look_into(s, home, entries, run, mine)
    if w.cause == "graphics" and f.graphics.state == "open" and 0 <= time.time() - f.graphics.last < graphics.SETTLE:
        sleep(graphics.SETTLE)                                   # the driver may still be restarting the card
        if started_again():
            print(STARTED_AGAIN)
            return 0
        f, w, p = look_into(s, home, entries, run, mine)
    if not w.save:
        print(f"{f.name} ended{length(f)}: nothing to explain.")
        return 0
    print(problems.as_text(p), flush=True)                       # the user's journal keeps it too; at once, because the notice waits for a click
    try:
        problems.save(p, problems.user_dir(home))
    except (OSError, ValueError) as exc:
        print(f"tgos why: the report couldn't be saved: {exc}", file=sys.stderr)
    if w.notify and notices_on(home):
        if w.cause == "graphics":
            (tell or functools.partial(_tell_card, urgent=False, still=lambda: not started_again()))(p, lambda: graphics.note(home, f.graphics, "game"))     # so that the next login does not tell it again
        else:
            (tell or _tell)(p)
    return 0


def check_card(m: re.Match, home: Path, entries: list[dict] | None, tell=None, run=gamelogs.run_bounded) -> int:
    """The other two forms of `--check` (tgos.graphics): a graphics card that stopped while a game runs, and one that stopped before this login."""
    show = (tell or _tell_card) if notices_on(home) else lambda *_: None
    if m[4]:
        from .dashboard import sources
        return graphics.after_a_login(home, sources.local_boot_id() or "", show, float(m[5]), run)
    at, (launcher, app, start) = float(m[2]), INSTANCE.fullmatch(m[3]).groups()
    ended, running = read_logs(home)
    same = lambda s: (s.launcher, s.app, int(s.start)) == (launcher, app, int(start))  # noqa: E731
    s = next((s for s in running if same(s)), None)
    pids = s.pids if s and not s.flatpak else set()
    found = graphics.stops(at - 5, time.time(), run, onwards=True) if s else None
    mine = [g for g in found or [] if g.last >= at - 5 and graphics.touches(g, pids) is not False]
    g = next((g for g in reversed(mine) if not g.fine), mine[-1] if mine else None)          # with two cards: the one that did not come back
    if g is None:
        print("The game has ended, and that's told in its own report." if any(map(same, ended)) else "Nothing to tell about the graphics card.")
        return 0
    if g.state == "open" and 0 <= time.time() - at < graphics.LAST_WORD:         # it has stopped once more since the watcher looked, and the driver's last word is still to come
        time.sleep(graphics.SETTLE)
        return check_card(m, home, entries, tell, run)
    p = graphics.in_the_game(g, identify(s, home, game_entries() if entries is None else entries)[0] if graphics.touches(g, pids) else "")
    graphics.save(p, home)
    if show is _tell_card:                                       # it can wait a minute for the desktop: not if the game has ended by then, or its end has told it
        show = functools.partial(_tell_card, still=lambda: any(map(same, read_logs(home)[1])) and not graphics.was_told(home, g))
    show(p, lambda: graphics.note(home, g, "game"))
    return 0


def _body(p: Problem) -> str:
    return f"{p.summary} " + ("Click to see more." if p.text_file else "The report couldn't be saved: the disk may be full.")


def _tell_card(p: Problem, on_sent, urgent: bool = True, still=lambda: True) -> None:
    """The notice about the card. The desktop may just be drawing itself anew, or not be ready after a login, so it is tried for a while, as long as it is `still` news."""
    from .dashboard import notice
    what = notice.LoginNotice(p.title, _body(p), page="problems", on_screen=ON_SCREEN, urgent=urgent)
    for attempt in range(notice.TRIES):
        if (attempt and not still()) or notice.show(what, on_open=open_page, on_sent=on_sent):
            return
        if attempt + 1 < notice.TRIES:
            time.sleep(notice.STEP * 2)


def _tell(p: Problem) -> None:
    from .dashboard import notice
    notice.show(notice.LoginNotice(p.title, _body(p), page="problems", on_screen=ON_SCREEN), on_open=open_page)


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
    p.add_argument("--check", metavar="START", help="look into one start of a game, or into the graphics card (graphics-...), save the report and show a notice (tgos-game-check@.service)")


def _list(home: Path, as_json: bool) -> int:
    found, bad = problems.read_all(home)
    if as_json:
        print(json.dumps({"format": "tgos-problems/1", "problems": [p.to_json() for p in found], "unreadable": bad}, indent=2, ensure_ascii=False))
        return 0
    for p in found:
        print(f"{problems.local_time(p.time)}  {p.title}\n    {p.summary}" + (f"\n    More: {games.shown_path(p.text_file, home)}" if p.text_file and p.text_readable else ""))
    for b in bad:
        print(f"Couldn't read: {b}")
    if not found and not bad:
        print("No saved report.")
    return 0


def in_a_line(f: Facts, w: Why) -> str:
    """What `tgos why` says about an end that explain() has no reason for."""
    s = f.session
    if w.cause == "stopped":
        killed = f.session.exit_code == 137 or f.session.signal == 9
        return "Something ended it from outside: the launcher's Stop button, for example" + (", or the system because the memory was full. TGOS can't tell which." if killed else ".")
    said = "".join(f" {x.who} wrote: \"{x.words}\"." for x in f.said)
    if g := f.graphics or f.graphics_other:                      # the first: and yet its own log says that it shut down in order
        said += f" At {graphics.clock(g.at)} the graphics card {graphics.did(g, had=True)}, and {graphics.how(g)}."
    if f.shut:
        left = f" A process that was left over crashed at {problems.local_time(problems.utc(f.crashed_after))}: that was after the game had closed." if f.crashed_after else ""
        return f"Its own log says that it shut down normally.{left}{said}"
    if f.crashed_before:
        return f"The system recorded a crash of one of its processes at {problems.local_time(problems.utc(f.crashed_before))}. TGOS can't tell whether that ended the game.{said}"
    if s.clock_moved or f.lasted <= EARLY or f.signal is None:
        return "TGOS doesn't know why. It may have been closed as usual, or have crashed without leaving a trace." + said
    return "TGOS found no recorded crash and no error: it looks like a normal end." + said


NO_END = ("{} was started at {}, and its launcher's log has no end of that: the game is still running, or the launcher or the whole PC ended before it. "
          "TGOS can't tell which.")


@contextlib.contextmanager
def little_memory(most: int = MEMORY):
    """No more than this for the program itself, whatever a log or a journal holds: it runs beside a game. The units have limits of their own; this one also
    holds for `tgos why` in a terminal, and for the programs that it runs."""
    soft, hard = resource.getrlimit(resource.RLIMIT_DATA)
    resource.setrlimit(resource.RLIMIT_DATA, (most if soft == resource.RLIM_INFINITY else min(soft, most), hard))
    try:
        yield
    finally:
        resource.setrlimit(resource.RLIMIT_DATA, (soft, hard))


def cli_main(args) -> int:
    """Exit codes: 0 done, 1 no such game, 2 wrong use, run as root, or out of memory."""
    try:
        with little_memory():
            return _cli_main(args)
    except MemoryError:
        print(f"tgos why: stopped, because it would have needed more than {MEMORY >> 20} MiB of memory.", file=sys.stderr)
        return 2


def _cli_main(args) -> int:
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
    ended, running = ([s for s in x if not want or called(s, want, home, entries)] for x in read_logs(home))
    s = ended[-1] if ended else None
    still = max((x for x in running if x.launched and (s is None or later(x, s))), key=lambda x: x.start, default=None)
    if s is None and still is None:
        print(f"No start of a game named {clean(want, 80)!r} is in the logs of Steam or of Epic's launcher." if want else
              "The logs of Steam and of Epic's launcher name no game that was started and has ended.")
        return 1
    began = problems.utc(still.start) if still else None
    if s is None:
        if args.json:
            print(json.dumps({"name": identify(still, home, entries)[0].strip('"'), "started": began, "ended": None, "cause": "open", "source": "unknown", "report": None}, indent=2, ensure_ascii=False))
            return 0
        print(NO_END.format(identify(still, home, entries)[0], problems.local_time(began)))
        return 0
    f, w, p = look_into(s, home, entries, ended=ended)
    if args.json:
        print(json.dumps({"name": f.name.strip('"'), "started": problems.utc(s.start), "ended": problems.utc(f.shut or s.end or s.start), "cause": w.cause, "source": w.source,
                          "report": p.to_json() if w.title else None, "later_start_without_an_end": began}, indent=2, ensure_ascii=False))
        return 0
    if still:
        print(NO_END.format(identify(still, home, entries)[0], problems.local_time(began)) + " This is about the last start that has an end:\n")
    if w.title:
        print(problems.as_text(p), end="")
    else:
        print(f"{f.name} ended{length(f)}, at {problems.local_time(problems.utc(f.shut or s.end or s.start))}. {in_a_line(f, w)}")
        print(checks_in_short(f.checks))
    return 0
