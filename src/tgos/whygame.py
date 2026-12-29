"""Why did my game quit? In plain words: what happened, why, and what to do (`tgos why`, the notice after a game's end, and the dashboard's page Problems; E-530, D-255
to D-257, D-385).

An anti-cheat usually does not say which of its checks failed, and many games close without a word. So an explanation names its source:

  said      the anti-cheat or the game wrote it down, and its words are quoted
  found     the launcher wrote down what the anti-cheat misses on this PC; that the game closed because of it is likely
  known     TGOS's game list says it about this game (its anti-cheat has no Linux version, for example): the most likely reason, not a proof
  likely    something that Epic publishes for this game's anti-cheat on Linux is missing on this PC, or something else went wrong just before (the memory was full, the PC
            had slept, the drive is gone)
  recorded  systemd recorded a crash of the game, the launcher an error code, or the kernel that it closed the game because the memory was full, or that the graphics card
            stopped responding (tgos.graphics)
  unknown   nothing of this

A likely reason is called that once, in the first paragraph. TGOS's own checks of the PC stand at the end of a report, passed and failed, as TGOS's checks: never as the
game's. The facts come from tgos.gamelogs (log files only); this module turns them into sentences and touches no process, no network and no game file.

How it runs on a PC: tgos-game-watch.service (`tgos why --watch`, the player's own systemd) reads what Steam and Epic's launcher add to their logs. When
a game has ended it starts tgos-game-check@LAUNCHER-APP-START.service, which works the explanation out, saves it (tgos.problems) and shows a notice where
one helps. While a game runs it also listens to the kernel's log, for a graphics card that stops responding (tgos.graphics), and always to systemd's records of
crashes: a program that no launcher knows is explained by tgos.whyprogram (`--check program-...`)."""
from __future__ import annotations

import contextlib
import datetime as dt
import fcntl
import functools
import json
import os
import pwd
import re
import resource
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass, field, replace
from itertools import accumulate
from pathlib import Path

from . import gamelogs, games, graphics, problems, whyprogram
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
# The kernel's own line when the memory of the whole PC was full. One that begins with "Memory cgroup" is about a group of programs at a limit. On TGOS that is nearly always the same thing: while a game
# runs and nothing is left, tgos-game-memory gives the app that fills the memory such a limit (D-280). The kernel's line before it names the group: only an app of the desktop's counts (systemd's names begin with app-, those that D-Bus starts with dbus-). A service or a
# container can have a limit of its own with memory to spare, and a game of Steam's never gets one from there.
FULL = re.compile(r"(?P<limit>Memory cgroup o|O)ut of memory(?: \([^)]{1,40}\))?: Killed process (?P<pid>\d{1,10}) \((?P<name>.{0,40}?)\) total-vm:\d+kB"
                  r"(?:, anon-rss:(?P<anon>\d{1,12})kB, file-rss:\d+kB, shmem-rss:(?P<shmem>\d{1,12})kB, UID:(?P<uid>\d{1,10})\b)?")
FULL_APP = re.compile(r"oom-kill:constraint=CONSTRAINT_MEMCG,.*,oom_memcg=/[^,]*/app\.slice/(?!app-steam-app)(?:app|dbus)-[^/,]+,task_memcg=.*,pid=(\d{1,10}),uid=\d+$")
FULL_ITSELF = 10          # seconds: a game of which the kernel closed a process this long before its end was closed by that (D-385). It can live on without a helper (D-282)
FULL_FIRST = 60           # ... and this long if that was the process whose exit code is the game's: the others can live on for a while
FULL_UNLISTED = 3         # ... and this long where no log lists the game's processes (Epic's launcher, a launcher in a Flatpak) and the program can have been the game
FULL_LATE = 30            # seconds: on a PC without memory the kernel's line reaches the journal late. If it names one of the game's own processes, it counts all the same
AFTER = 2                 # the launcher's log has whole seconds, the kernel's lines have not: what came later than this is not why the game closed
LAUNCHERS = re.compile(r"(?i)epic.?games.?laun|webkit|steam|bwrap")                # what is none of their games
FULL_BEFORE = 3 * 60      # ... and so long before it, a full memory can be why it closed, whichever program the kernel had taken
WOKE = "PM: suspend exit" # the kernel's line when the PC wakes up
CARD_FULL = 10            # seconds before a game's end in which the graphics card had no memory left: then the game ends at once, or not because of that
WOKE_BEFORE = 2 * 60      # seconds before a game's end
LINGERS = 10 * 60         # seconds: a game whose process crashed can stand on the screen for this long, with a window about the crash
JUST_NOW = 2 * 60         # seconds after a game's end in which a drive that is gone says something about that end; later it can have been unplugged since
RELAUNCH, BRIEF = 15, 10  # seconds: a start that is over within BRIEF without an error can be the first half of one, and Steam starts the game again after comparing its saved games
GOOD_TITLE, LONGEST_TITLE, LONGEST_BODY = 80, 95, 345       # characters of a notice that Plasma shows; measured on the image's desktop (E-760)
AROUND_A_TEXT = len("That was yesterday at 23:59.  Click to see more. ")        # ... and those that _body() can put before and after what a report says
GRAPHICS = 3 * 60         # seconds before a game's end in which a graphics card that stopped can be the reason: a game that stands still is closed by hand after a while
GRAPHICS_CLEAN = 60       # ... and within this one also where the game ended without an error and nobody knows whose picture was lost
DISK_FULL = 10_000_000     # bytes that are free: then this is why a report could not be saved
MEMORY = 512 * 1024 * 1024
CHECK_UNIT = "tgos-game-check@{}.service"
INSTANCE = re.compile(r"(steam|epic)-([A-Za-z0-9_.]{1,80})-([0-9]{1,12})")
WAITED = re.compile(r"waiting-[0-9]{1,12}")
OLD_NEWS = 24 * 3600      # seconds: an end so long ago is no news, a log that came back with an old PC's folder for example
OFF = 600                 # ... and one that seems so long ago when it has just been written comes from a log with another clock
JOURNAL_AGAIN = 30        # seconds until the journal is asked once more, if it gave no answer
LONG_LOG = 8 * gamelogs.MAX_TAIL                  # how far back a start is looked for that the last part of a log does not have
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
    "K-5": ("The BPF security module is active (BPF LSM)", "The BPF security module isn't active (BPF LSM)"),
    "IO-1": ("Devices can't read the PC's memory freely (IOMMU)", "Devices could read the PC's memory freely (the IOMMU is off or passes everything through)"),
    "K-6": ("No start option weakens the protection", "A start option weakens the protection"),
    "PM-2": ("Protected Gaming Mode is in force", "Protected Gaming Mode isn't fully in force"),
    "K-10": ("The system's start files are those of a published TGOS version", "The system's start files aren't those of a published TGOS version"),
}
WARNED = {"TPM-1": "A TPM 2.0 answers, but nothing shows that it's a real chip", "SB-1": "Secure Boot is on, but its main key is a test key that's publicly known"}
OLD_LOADER = "The PC started with an old boot program that has known security holes"         # K-1 on a signed GRUB that the list refuses by now (D-332)
# K-10 for another reason than files that somebody exchanged (D-466, D-467).
WITHDRAWN = "This version of TGOS was withdrawn"
LIST_DAMAGED = "The list of TGOS versions that the start files are compared with is damaged"
LOADER_UNKNOWN = "The boot program isn't on the list of boot programs that it was compared with"
NO_LIST = "The list of accepted boot programs is missing, so the start couldn't be judged"               # K-1 and MB-2
FILES_UNKNOWN = "The system's start files aren't on the list of TGOS versions that they were compared with"
FILES_NOT_REACHED = "The system's start files weren't compared, because the start before them wasn't accepted"
# In a few words, in the order in which a notice names them: first what a player can know and change.
SHORT = {"SB-1": "Secure Boot", "TPM-1": "the security chip (TPM)", "IO-1": "the memory protection (IOMMU)", "PM-2": "a part of Protected Gaming Mode", "K-3": "the system lockdown",
         "K-4": "the protection against swapping the system (kexec)", "K-2": "the protection against unsigned drivers", "K-5": "the BPF security module", "SB-3": "the added Secure Boot keys",
         "SB-2": "the signatures of the start", "K-1": "the signature of the system", "MB-1": "the record of the start", "MB-2": "a complete record of the start", "K-6": "the start options",
         "K-10": "the start files"}
SWITCHES = ("SB-1", "TPM-1", "IO-1")                                                         # those that the BIOS settings have a switch for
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
# The names in the log of Epic's launcher (evidence/M7/eac/launcher-check, E-068), and TGOS's check for the same thing.
EPIC_NAMES = {"SecureBoot": "SB-1", "SetupMode": "SB-1", "Tpm2": "TPM-1", "TpmPcr": "MB-1", "Lockdown": "K-3", "ModuleSignatures": "K-2", "KexecEnabled": "K-4", "IommuDisabled": "IO-1",
              "IommuPassthrough": "IO-1", "BpfLsm": "K-5"}          # not its "Btf", which no check of TGOS looks at (see unknown_names)
OURS = "These are TGOS's own security checks of this PC, not the game's."
UNLESS = " One that failed is only the reason if the text above says so."
THE_DASHBOARD = "The Overview page of TGOS Security"
CHECK_NOW = "Open TGOS Security and press \"Check now\". The Overview page then says what to do."
VIRTUAL = "This is a virtual machine. The results describe the virtual machine, not a real PC, and anti-cheats may refuse virtual machines."
SIGNS = ("TGOS sees signs of a virtual machine (the check VIRT-1 names them). In one, the results describe the virtual machine, not a real PC, and anti-cheats may refuse "
         "virtual machines.")
REFUSED_ONCE = ((", and anti-cheats may refuse virtual machines.", "."), ("This is a virtual machine. The results describe", "The results below describe"))    # where the title has said it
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
    refused: bool = False                                    # a chip that is there did not record the last try of Protected Gaming Mode, so this is General mode (D-460)

    @property
    def vm(self) -> str:
        """For a sentence of the dashboard's simple view."""
        return "TGOS sees signs of a virtual machine" if self.by_signs else "This is a virtual machine"

    @property
    def not_here(self) -> str:
        return ("To play it, use a real PC. If this is one, the dashboard's Advanced view lists the signs under VIRT-1." if self.by_signs else
                "To play it, use a real PC.")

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
    def chip_silent(self) -> bool:
        """The firmware names a security chip that gives no answer. No start in Protected Gaming Mode is possible then (KI-535, D-460), so a restart does not end General
        mode. Mostly `mode` is not known either, without the chip's record of the start. A chip that failed only after the start has left one."""
        from .policy.checks import REMEDIATION
        return "TPM-1" in self.failed and REMEDIATION["tpm_silent"] in str(self.fixes.get("TPM-1", ""))

    @property
    def mode_fix(self) -> str:
        return TRY_AGAIN if self.refused else MODE_FIX

    @property
    def own(self) -> tuple[str, ...]:
        """The checks that only TGOS asks for. K-1 is one of them when it fails for nothing but an old GRUB: Epic asks for a kernel that is signed with a
        well-known key, and no anti-cheat is known to ask for a version of the boot program (D-332)."""
        return (*OWN, "K-1") if old_loader("K-1", self.fixes.get("K-1", "")) else OWN


@dataclass
class Full:
    """The kernel closed a program because the memory of the PC was full."""
    at: float
    name: str = ""                                           # "" for another person's program: that is theirs (D-378)
    used: int = 0                                            # the memory that it had, in KiB; 0 if the line does not say
    game: bool = False                                       # it was a process of the game, which ended with that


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
    blind: str = ""                                         # ... and why not
    leaving: bool = False                                   # that crash came while the game was cleaning up, after it had finished
    around_it: str = ""                                     # it was not the game that crashed but a program that takes it with it (gamelogs.AROUND_IT)
    program: str = ""                                       # the program that crashed, by the kernel's name for it: it can be another one in the game's unit
    stopping: bool = False                                  # that crash came in the last moment: with a code for "ended from outside" it is what Steam's Stop button did
    ended: bool = False                                     # KDE or systemd ended it, because it did not respond or was slow to close
    eac_unclear: bool = False                               # Easy Anti-Cheat's launcher wrote how it ended, in words that TGOS can't read
    checks: Checks = field(default_factory=Checks)
    missing_runtime: str = ""                               # a tool of Steam's that the anti-cheat needs and that is not installed
    no_helper: bool = False                                 # Epic's launcher runs in a Flatpak, and Easy Anti-Cheat's service, which it then needs, is not on this system
    folder_of: str = ""                                     # whose the game's Windows folder is, if it is not this person's: "another account on this PC", "root" or "an account that this PC doesn't have"
    known: list[str] = field(default_factory=list)          # what the game list says that helps after this game closed (`on_crash`)
    graphics: graphics.Stop | None = None                   # the graphics card stopped responding shortly before the end, and that can have ended the game
    graphics_other: graphics.Stop | None = None             # it stopped responding, and that did not end the game as far as TGOS can see
    graphics_read: bool = False                             # TGOS could look for that
    graphics_told: bool = False                             # and a notice while the game ran has said it already
    graphics_before: float = 0.0                            # when it had stopped longer before the end, by a notice while the game ran
    crashed_before: float = 0.0                             # when one of its processes crashed before the end
    crashed_after: float = 0.0                              # when a process that was left over crashed, after the game had shut down
    desktop: str = ""                                       # the desktop's own program for the game's window (KWin, Xwayland), if that crashed right before the end
    desktop_at: float = 0.0
    eac_wrote: bool = False                                 # Easy Anti-Cheat's launcher wrote a log for this start, whatever is in it
    memory: Full | None = None                              # the kernel closed a program shortly before the end, because the PC's memory was full
    card_full: float = 0.0                                  # when the graphics card's driver refused work right before the end, because the card's own memory was full
    woke: float = 0.0                                       # when the PC woke up, if that was shortly before the end
    drive_gone: bool = False                                # Steam's list has this game on a drive that is not there anymore
    shut: float = 0.0                                       # when the game shut down in order, by its own log; its launcher can see the end much later
    tries: int = 1                                          # short starts of the same game in a row, this one included (in_a_row)

    @property
    def lasted(self) -> float:
        """Until the game closed, as the player saw it."""
        return max(0.0, self.shut - self.session.start) if self.shut else self.session.lasted

    @property
    def timed(self) -> bool:
        """Is that known? Not if the PC's clock was changed, and not for a game that Steam found running: its log has only the moment of that."""
        return not self.session.clock_moved and self.session.launched


@dataclass
class Why:
    cause: str                       # memory | desktop | drive | account | refused | runtime | not_ready | windows | steamos | pending | graphics | wake | crash | error | stopped | unknown | normal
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
    out.refused = out.mode == "general" and meta.get("last_protected_start_not_recorded") is True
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


def failed_name(c: Checks, i: str) -> str:
    from .policy.checks import REMEDIATION
    from .policy.measured import _R_GRUB_UNLISTED, _R_NO_LIST
    fix = str(c.fixes.get(i) or "")
    if i == "K-10":
        for advice, name in (("files_withdrawn", WITHDRAWN), ("files_unreadable", LIST_DAMAGED), ("verifier_files_unreadable", LIST_DAMAGED), ("files_part_unreadable", FILES_UNKNOWN),
                             ("verifier_files_part_unreadable", FILES_UNKNOWN), ("files_not_listed", FILES_UNKNOWN), ("files_not_reached", FILES_NOT_REACHED)):
            if REMEDIATION[advice] in fix:
                return name
    if i in ("K-1", "MB-2"):
        if _R_NO_LIST in fix:
            return NO_LIST
        if any(advice in fix for advice in (REMEDIATION["grub_not_listed"], REMEDIATION["shim_not_listed"], REMEDIATION["shim_newer"], _R_GRUB_UNLISTED)):
            return LOADER_UNKNOWN
    return OLD_LOADER if old_loader(i, fix) else PLAIN[i][1]


def checks_section(c: Checks, note: str = "", todo: dict[str, str] | None = None, title: str = "") -> Section:
    """TGOS's checks of this PC, passed and failed. `todo`: what to do about each, where it is not told in the policy engine's words. `title`: of the report that they stand in."""
    if not c.known:
        return Section("Security checks of this PC", ["The PC was restarted after that, so there are no security checks from then."] if c.restarted else [])
    unproven = c.unproven
    lines = [SIGNS if c.by_signs else VIRTUAL] if c.virtual else []
    for long, short_ in REFUSED_ONCE if "virtual machine" in title else ():
        lines = [x.replace(long, short_) for x in lines]
    do = {i: f". What to do: {x}" for i, x in (c.fixes if todo is None else todo).items() if x}
    lines += [f"\u2718 Failed: {failed_name(c, i)} ({i}){do.get(i, '.')}" for i in c.failed if i not in unproven]
    lines += [f"? Not proven, because {why}: \"{PLAIN[i][0]}\" ({i})" for i, why in unproven.items()]
    lines += [f"? Not clear: \"{PLAIN[i][0]}\" ({i}){do.get(i, '')}" for i in c.open if i not in unproven]
    lines += [f"\u2714 Passed, with a warning: {WARNED.get(i, PLAIN[i][0])} ({i}){do.get(i, '')}" if i in c.warned else f"\u2714 Passed: {PLAIN[i][0]} ({i})" for i in c.passed]
    if own := [i for i in c.own if i in c.failed and i not in unproven]:
        lines.append(f"Only TGOS asks for this: {words(own)}.")
    if c.at:
        lines.append(f"Measured on {problems.local_time(problems.utc(c.at))}.")
    return Section("Security checks of this PC", [*lines, *([note] if note else [])])


# --- the reason -------------------------------------------------------------------------------------------------------------------------------

LIKELY = "That's most likely why the game closed."                         # the one place where a likely reason is called likely
STEAM_TOO = "Then restart Steam."
NOTHING_TO_DO = ", so there's nothing you need to do"
IF_YOU = "If you closed it yourself, ignore this."
CLOSING_IT = "If you were just closing it, nothing's wrong: some games crash on the way out."
JUST_CLOSING = re.compile(r" If you were just closing it, nothing's wrong[^.]*\.(?: If not, (start))?")
USE_WINDOWS = "To play it, use Windows."
ONLY_WINDOWS = f"No setting on this PC changes that. {USE_WINDOWS}"
MODE_FIX = "Restart the PC to get back to Protected Gaming Mode. Then start the game again."
TRY_AGAIN = "Shut the PC down completely, then switch it on to try Protected Gaming Mode again. Then start the game again."       # the last try was not recorded by the chip
LOOK = "Start it again and watch for a message in the game's own window."
ONCE_MORE = re.compile(r"(?i)\b(start (it|the game)( again)?\b|start(ed)? the same|keeps? (crashing|happening)|that doesn't help|closed it yourself|just closing it|closed while you were playing)")
STEPS = "You can fix that yourself, step by step."
RESTARTS = re.compile(r"Restart the PC|\b(?:so|or) restart the PC|step by step|read the steps")          # advice that is done, or no longer right, once the PC was restarted. Not "If it keeps happening, restart the PC"
OPEN_BIOS = "To open the BIOS settings, restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual."
SILENT = "The game didn't say why it closed."
CLOSE_SOME = "Before you play again, close programs you don't need, web browsers first."


def for_how_long(seconds: float) -> str:
    n = int(round(seconds))
    return counted(n, "second") if n < 120 else counted(round(n / 60), "minute") if n < 7200 else counted(round(n / 3600), "hour")


def after(seconds: float) -> str:
    return "right away" if round(seconds) < 2 else f"after {for_how_long(seconds)}"


def length(f: Facts) -> str:
    """" after 14 seconds", to stand behind "closed" and "crashed"; "" if nobody knows it."""
    return f" {after(f.lasted)}" if f.timed else ""


def before_that(f: Facts, at: float) -> str:
    gap = (f.shut or f.session.end or at) - at
    return "Right before that" if round(gap) < 2 else f"{upper(for_how_long(gap))} before that"


def clock(at: float) -> str:
    return problems.clock(at, True)


def upper(text: str) -> str:
    return text[:1].upper() + text[1:]


def titled(f: Facts, *ends: str) -> str:
    """The game's name and the first of `ends` that leaves the title short, else the last one. A notice shows no more than 95 characters of a title: a longer name is cut."""
    end = next((x for x in ends if len(f.name) + len(x) <= GOOD_TITLE), ends[-1])
    room = LONGEST_TITLE - len(end)
    return (f.name if len(f.name) <= room else f.name[:room - 4].rstrip() + "..." + '"' * f.name.endswith('"')) + end


def closed(f: Facts, why: str, instead: str = "") -> str:
    """A title that says why: "Fortnite closed after 14 seconds: its anti-cheat needs Secure Boot". Without the length where that gets long, and with the shorter reason `instead` if there is one."""
    return titled(f, f" closed{length(f)}: {why}", f" closed: {why}", *([f" closed{length(f)}: {instead}", f" closed: {instead}"] if instead else []))


def day(text: object) -> str:
    """"2026-12-22" as "December 22, 2026"; anything else as it is."""
    try:
        d = dt.date.fromisoformat(str(text))
    except ValueError:
        return clean(str(text), 20)
    return f"{problems.MONTHS[d.month - 1]} {d.day}, {d.year}"


def one_kind(entries: list[dict]) -> str:
    """The kind (games.KIND_BY_STATUS) that all entries of this game share, "" for none or a mix: Steam's one "Call of Duty" app starts several titles."""
    kinds = {games.advice(e).kind for e in entries}
    return kinds.pop() if len(kinds) == 1 else ""


OF_VALVE = ("vac", "valve-anti-cheat")


def anti_cheats(f: Facts) -> list[str]:
    """The names of the anti-cheats: the list's, else those whose files the game brings. Valve's own is left out: it never stops a start."""
    ids = [str(a).lower() for e in f.entries if isinstance(e.get("anti_cheat"), list) for a in e["anti_cheat"]] or list(f.shipped)
    return list(dict.fromkeys(games.ANTI_CHEAT_NAMES.get(a, clean(a, 60)) for a in ids if a not in OF_VALVE))


def epic_words(names: list[str]) -> list[str]:
    """What Epic's launcher found, as names of things: "Secure Boot", "the memory protection (IOMMU)". A name that TGOS has no check for is quoted."""
    return list(dict.fromkeys(SHORT[EPIC_NAMES[n]] if n in EPIC_NAMES else f"\"{clean(n, 30)}\"" for n in names))


def unknown_names(f: Facts) -> list[str]:
    """What Epic's launcher found missing and this version of TGOS has no check for, quoted: Epic can ask for something new on any day."""
    return epic_words([n for n in f.ready.failing if n not in EPIC_NAMES]) if f.ready else []


NATIVE = "This game has a Linux version. To play that one, open the game's Properties > Compatibility in Steam and turn off \"Force the use of a specific Steam Play compatibility tool\"."


def by_hand(s: Session) -> bool:
    """Was it added to Steam by the player? Such a number has ten digits, and Steam has no page "Installed Files" for it."""
    return s.launcher == "steam" and len(s.app) > 9


def options(s: Session) -> str:
    """Where Steam has a game's launch options."""
    return f"in Steam, open the game's Properties > {'Shortcut' if by_hand(s) else 'General'}"


def files(s: Session) -> str:
    return "open it without Steam and watch for a message" if by_hand(s) and not (s.proton or s.guessed) else "install the game again" if by_hand(s) else "check the game's files in Steam" if s.launcher == "steam" else "install the game again"


MODS_TOO = "If you use mods, switch them off first: they're often the reason, and installing the game again can remove them."
MODS = "If you use mods, switch them off first: they're often the reason, and this check can remove them."


def only_native(f: Facts) -> bool:
    """A start through Proton of a game whose Linux version is the only one to play, by a note of the game list: Counter-Strike 2, because Valve's anti-cheat may ban an account for it."""
    return f.session.native and f.session.proton and any("Linux version" in x for x in f.known)


def again(f: Facts, when: str = "") -> list[str]:
    """How to do what a summary asks for after a crash or an end without a reason, and what to try after that. `when`: only then."""
    s = f.session
    has_files = s.launcher == "steam" and not by_hand(s)
    if only_native(f):
        return [NATIVE]                                       # its files are those of the Windows version
    return [*([f"{when or 'How to '}check the game's files: in Steam, open the game's Properties > Installed Files and pick Verify integrity. {MODS}"] if has_files else [f"{when}{files(s)}."] if when else []),
            *([MODS_TOO] if s.launcher != "steam" or by_hand(s) and s.proton else []),
            *([f"Still no luck? {f'Pick {s.use_proton}, the version that Valve chose for this game' if s.use_proton else 'Try another Proton version'}: {games.IN_STEAM}."]
              if s.launcher == "steam" and s.proton else [f"Still no luck? If it runs through Proton, try another version: {games.IN_STEAM}."] if s.guessed and not f.entries else []),
            *([NATIVE] if s.native and s.proton else [])]


def _list_says(f: Facts, kind: str, ac: str) -> str:
    """Why the game list expects no start on this PC: a whole sentence."""
    if kind == "windows":
        return f"Its anti-cheat, {ac}, only runs on Windows."
    if is_steamos(f, kind):
        return f"On Linux, its anti-cheat ({ac}) has only let it run on SteamOS, Valve's own system."
    return f"The publisher hasn't turned on Linux support for its anti-cheat, {ac}."


def by_its_files(f: Facts) -> bool:
    """A game that the list does not have and that brings EA's Javelin: it has no Linux version for any game. Of the others that a folder can show, each lets some games in."""
    return not f.entries and "javelin" in f.shipped


def is_steamos(f: Facts, kind: str) -> bool:
    return kind == "pending" and games.advice(f.entries[0]).headline == games.STEAMOS_ONLY


def no_linux(f: Facts, kind: str) -> str:
    """The end of a title."""
    return "on Linux it only runs on SteamOS" if is_steamos(f, kind) else "it doesn't support Linux"


def offline(f: Facts) -> str:
    """What of this game runs without its anti-cheat, by the game list ("story mode"), "" if it says nothing of that."""
    found = {e.get("offline_play") for e in f.entries}
    one = found.pop() if len(found) == 1 else None
    return clean(one, 60) if isinstance(one, str) else ""


def are_not_on(names: list[str], ids: list[str], who: str, general: bool, denied: bool = False) -> str:
    """What this PC misses, as a sentence. What has a switch in the BIOS settings can be "on"; a signature or a key cannot. `who` found it; `denied`: TGOS's own check of it passed."""
    if general:
        return "General mode switches off protections that Easy Anti-Cheat needs."
    names = names if len(names) < 4 else [*names[:2], "more"]
    isnt = f"{words(names)} {'isn' if len(names) == 1 else 'aren'}'t on."
    return (f"{who} says that {isnt}" if denied else upper(isnt)) if switches(ids) else f"{who} found a problem with {words(names)} on this PC."


def switches(ids: list[str]) -> bool:
    return bool(ids) and all(i in SWITCHES for i in ids)


def explain(f: Facts) -> Why:
    """The best explanation of one start, whether it is worth a saved report, and whether a notice (D-257, D-385)."""
    w = _explain(f)
    if only_native(f):
        if w.title:                                                                    # whatever ended it: to start it again the same way is what can cost the account (KI-578)
            blamed = "launch options" in w.summary and "Take them out" in w.summary          # they are the Linux version's too
            w.summary = its_linux_version(f, w.summary)
            w.todo = [*(x for x in f.known if x not in w.summary), NATIVE, *(x for x in w.todo if x != NATIVE), *([f"If its Linux version closes too, take out its launch options: {options(f.session)}."] if blamed else [])]
    elif w.cause in ("graphics", "crash", "error", "unknown") and not w.summary.endswith((ONLY_WINDOWS, USE_WINDOWS)) and not f.shut:
        at_start = {x for e in f.entries for x in games.when_it_closes(e, f.session.launcher, True)}
        w.todo = [*(x for x in f.known if x in at_start or w.cause == "graphics" or not f.timed or f.lasted > AT_START), *w.todo]          # what players report happens during play, as a rule
    return w


def its_linux_version(f: Facts, text: str) -> str:
    """TEXT about a start through Proton of a game whose Linux version is the only one to play: with that in place of every sentence about starting it once more. Whether
    the player closed it does not matter either."""
    before, after, instead = [], [], [x for x in f.known if "Linux version" in x]
    text = text.replace(f"{STEAM_TOO[:-1]} and start the game.", STEAM_TOO).replace(NOTHING_TO_DO, "")
    for x in re.split(r"(?<=[.!?]) (?=[A-Z\"`])", text):
        if not ONCE_MORE.search(x):
            (after if after else before).append(x)
        elif not after:
            after += instead
    if not after:                                                  # right behind the reason: a notice cuts off the end of a long text
        at = max([before.index(x) + 1 for x in (LIKELY, f"{graphics.RESTART.split('. ', 1)[0]}.", STEAM_TOO) if x in before] or [len(before)])          # no game starts before such a restart
        before, after = before[:at], [*instead, *before[at:]]
    return " ".join([*before, *after])


def _explain(f: Facts) -> Why:
    s, c, when = f.session, f.checks, length(f)
    early, soon, at_once = (f.timed and f.lasted <= x for x in (EARLY, SOON, AT_ONCE))
    if early and f.tries >= TRIES:
        soon = at_once = True
    acs = anti_cheats(f)
    ac = games.ANTI_CHEAT_NAMES["javelin"] if by_its_files(f) else words(acs) or "an anti-cheat"
    kind = "windows" if by_its_files(f) else one_kind(f.entries)
    shut_out = kind in ("windows", "pending")
    v2 = any(e.get("profile") == "eac-linux-v2" and games.advice(e).kind in ("open", "verified") for e in f.entries)
    ifyou = "" if at_once else f" {IF_YOU}"
    refused = next((x for x in f.said if not x.ok), None)
    let_in = [x for x in f.said if x.ok]                          # its log says that it started, or that the player may play: then nothing else blames it
    loaded = any(x.who == "Easy Anti-Cheat" for x in let_in)
    failed = not f.shut and (s.exit_code not in (None, 0) or bool(s.signal))          # after its orderly end the launcher only waits for what is left over
    stopped = f.ended and not f.signal or failed and (s.exit_code in STOPPED or s.signal in FROM_OUTSIDE) and (not f.signal or f.stopping)
    crashed = bool(f.signal) or s.signal in gamelogs.SIGNALS or bool(s.fault)
    no_start = early and failed and s.exit_code in NO_START and s.lasted <= AT_START  # its program never ran: nothing of the game can have refused anything

    # What this PC misses of the things that Epic publishes for Easy Anti-Cheat on Linux. What Epic's launcher looks at itself and finds in order is no reason.
    asked = [i for i in c.failed if i not in c.own and i not in c.unproven and not (f.ready and not f.ready.failing and i in EPIC_NAMES.values())
             and not (c.chip_silent and c.mode == "general" and i in OF_THE_MODE)] if v2 and not f.eac_unclear else []               # General mode is what the chip leaves (D-460)
    found = epic_words(f.ready.failing) if v2 and f.ready and f.ready.failing and not f.eac_unclear else []
    shut = early and shut_out and not let_in and not offline(f)       # one that ran for longer does open: Rust and Apex Legends refuse only online play
    missing = [EPIC_NAMES.get(n, "") for n in f.ready.failing] if found else asked
    general = c.mode == "general" and not c.chip_silent and not c.virtual and any(i in OF_THE_MODE for i in missing)
    lacks = are_not_on(found or short(asked), missing, "Epic's launcher" if found else "TGOS", general, bool(found) and all(i in c.passed for i in missing)) if found or asked else ""
    if c.chip_silent and "TPM-1" in missing and switches(missing):                    # its switch may well be on (KI-535)
        off = [i for i in missing if i != "TPM-1"]
        lacks = f"{upper(SHORT['TPM-1'])} isn't answering" + (f", and {words(short(off))} {'isn' if len(off) == 1 else 'aren'}'t on." if off else ".")
    no_record = ["Windows games can crash without leaving a record."] if (s.proton or s.guessed and not f.entries) and f.signal == 0 and not f.shut else []
    use = [USE_WINDOWS if is_steamos(f, kind) else ONLY_WINDOWS, *_windows_too(f)] if shut else []

    def apart() -> str:
        """What else would keep the game out, beside a crash or a program that did not start."""
        if shut:
            return f"The game doesn't {'run on this PC' if is_steamos(f, kind) else 'support Linux'} anyway. {_list_says(f, kind, ac)}"
        if let_in or not early or not lacks:
            return ""
        return f"Also: {'t' + lacks[1:] if lacks.startswith('The ') else lacks}" + ("" if general else f" Easy Anti-Cheat needs {'that' if len(found or asked) == 1 else 'them'}.")

    def told(*sentences: str) -> str:
        return " ".join(x for x in sentences if x)

    if f.memory and f.memory.game:
        return _memory(f, True, True)
    if f.desktop and not f.shut:
        return _desktop(f, apart() if shut else "", use)
    if f.drive_gone and (failed or f.signal):
        return Why("drive", "likely", closed(f, "its drive is gone"),
                   f"The drive with this game isn't there anymore. {LIKELY} Plug it in again, or restart the PC if it's a built-in drive. " + (told(apart(), use[0]) if shut else f"{STEAM_TOO[:-1]} and start the game."),
                   ["Steam's list still has this game on a drive that isn't there."],
                   ["If the drive disappears again, try another cable or USB port. A built-in drive that disappears may be failing: copy your saved games and files to another one."], True, True)
    # Wine refuses such a folder at once. A game that ran for a while, ended without an error or never got as far as Wine did not end because of it. Its Linux version needs no such folder.
    if f.folder_of and failed and f.timed and f.lasted <= AT_ONCE and not (f.said or f.eac_wrote or shut or no_start or only_native(f)) and not crashed and not f.graphics and not stopped:
        return Why("account", "known", closed(f, f"its folder belongs to {f.folder_of.removesuffix(' on this PC')}"),
                   f"Proton gives each game a Windows folder, and this game's belongs to {f.folder_of}. Windows games only start from a folder of your own. " +
                   ("`ujust check-game-drives` in a terminal says what to do." if f.folder_of != "another account on this PC" else
                    "Each account needs a Steam library of its own for this game."), [],
                   [*([f"How two accounts can still share the game's files: {TWO_ACCOUNTS}"] if f.folder_of == "another account on this PC" else []), *([NATIVE] if s.native else [])], True, True)
    if (f.missing_runtime or f.no_helper and not (found or asked)) and early and not let_in and not f.eac_unclear and not crashed and not f.graphics and not stopped and not no_start and (
            not refused or refused.code in (204, 206)):
        return Why("runtime", "likely", closed(f, "a part of its anti-cheat is missing"),
                   f"It needs {'a free tool from Steam' if f.missing_runtime else 'a helper from Epic'} that isn't installed. {LIKELY} {_runtime(f)[0]}", [_wrote(refused)] if refused else [], [], True, soon)
    if refused and (early or not f.timed or refused.who == "Fortnite"):               # a game that ran on for longer did not end because of it
        return _refused(f, refused, kind, use, lacks, c.mode_fix if general else _next(f, missing), v2)
    if f.graphics and not f.shut and not no_start:                                    # also before `stopped`: a game that stands still is ended with Steam's button
        else_ = apart()
        tool = f"The game also needs Steam's free tool \"{f.missing_runtime}\", and that isn't installed." if f.missing_runtime and early and not (let_in or shut) else ""
        return _graphics(f, told(else_, tool, *use[:1]), use or [*(_runtime(f) if tool else []), *(_fixes(f) if else_ else [])])
    if stopped and f.crashed_before and s.end - f.crashed_before <= LINGERS:             # what was still open of it, a window about the crash for example, was closed with the button
        return Why("unknown", "recorded", titled(f, f" closed{when}: a part of it had crashed"), f"What was left of it was closed after that. Start it again. If it keeps happening, {files(s)}.", [],
                   [*_runtime(f), *again(f)], True, False)
    if stopped:
        return Why("stopped", "recorded")
    if f.woke and (f.signal or failed) and not f.leaving and not no_start and not shut:                 # whoever has just woken the PC sits in front of it: a notice also after hours
        slept = (f.shut or s.end or f.woke) - f.woke
        return Why("wake", "likely", titled(f, f" {'crashed' if crashed else 'closed'} {'right' if round(slept) < 2 else for_how_long(slept)} after the PC woke up"),
                   f"Some games can't go on after the PC has slept. {LIKELY} Start it again. Next time, save and close the game before the PC sleeps. If you were just closing it, nothing's wrong.",
                   [f"The PC woke up at {clock(f.woke)}.", *_recorded(f)], [], True, True)
    if f.memory and (f.signal or failed) and not f.leaving and not no_start and not shut:
        else_ = apart()
        return _memory(f, True, soon, else_, _fixes(f) if else_ else [])

    if f.card_full and (f.signal or failed) and not f.leaving and not no_start and not shut:
        return Why("vram", "likely", titled(f, *(f" {'crashed' if crashed else 'closed'}{x}: the graphics card's memory was full" for x in (when, ""))),
                   f"{before_that(f, f.card_full)}, the graphics card had no memory left for its work. {LIKELY} Before you play again, close programs that draw a lot, web browsers first. If it happens again, turn down the texture "
                   "quality in the game's settings.", [f"The graphics driver ran out of the card's memory (VRAM) at {clock(f.card_full)}.", *_recorded(f)], [], True, soon or bool(f.signal))

    if crashed:
        else_ = apart()
        if f.leaving and not shut:
            return Why("crash", "recorded", titled(f, " crashed while it was closing"), f"The game had already finished when it hit an error{NOTHING_TO_DO}. If it closed while you were playing, start it again. "
                       f"If it keeps happening, {files(s)}.", [*([f"The PC woke up at {clock(f.woke)}."] if f.woke else []), *_recorded(f)], [*_runtime(f), *again(f)], True, False)
        if f.around_it and not shut:
            other = by_hand(s) and s.launched and not s.proton    # Lutris or Heroic, added to Steam by hand, brings a Wine of its own
            part = "" if f.around_it != "wineserver" else "part of Wine" if other else "part of Proton"
            how = (f"try it without that: {options(s)} and look at its launch options." if not part else "look for an update of the launcher that starts it." if other else
                   "try another Proton version: in Steam, open the game's Properties > Compatibility." if s.launcher == "steam" else "look for an update of Epic's launcher.")
            return Why("crash", "recorded", titled(f, f" closed{when}: \"{f.around_it}\" crashed", f" closed: a {part or 'program around it'} crashed"),
                       told(f"\"{f.around_it}\", {f'a {part}' if part else 'which runs around the game'}, crashed and took the game with it. {whyprogram.CLOSING} If not, start it again. If it keeps happening, {how}", else_),
                       _recorded(f), [*([f"If it keeps happening, try it without \"{f.around_it}\": {options(s)} and look at its launch options."] if only_native(f) and not part else []), *_runtime(f), *(_fixes(f) if else_ else [])], True, True)
        fine = "" if not acs or shut else "Easy Anti-Cheat had already let it start, so this looks like an ordinary crash." if loaded else (
            "This looks like an ordinary crash, not like a failed security check." if early and not else_ else "")
        do = (f"Start it again. If it keeps crashing, {files(s)}." if f.timed and f.lasted <= AT_START * 3 else f"Start it again. If it keeps crashing, {files(s)}. {CLOSING_IT}" if early else
              f"{CLOSING_IT} If not, start it again, and if it keeps crashing, {files(s)}.")
        return Why("crash", "recorded", titled(f, f" crashed{when}"), told(else_, use[0]) if shut else told(fine, do, else_), _recorded(f),
                   use or [*_runtime(f), *again(f), *(_fixes(f) if else_ else [])], True, soon or bool(f.signal))
    if no_start:
        else_ = apart()
        if s.wrapped and not shut:
            return Why("error", "likely", titled(f, NOT_STARTED), told(f"A program in its launch options isn't there, or a file that the game needs is missing. Take them out and start it again: {options(s)}.", else_), [],
                       [*_not_there(f, bool(acs)), *again(f, "If it still doesn't start, "), *(_fixes(f) if else_ else [])], True, True)
        why = "A file that it needs is most likely missing or damaged" + (", or Proton isn't installed." if s.proton and s.launcher == "steam" else ".")
        return Why("error", "recorded", titled(f, NOT_STARTED), told(why, else_, use[0]) if shut else told(why, f"Start it again. If that doesn't help, {files(s)}.", else_), [],
                   use or [*_not_there(f, bool(acs)), *again(f), *(_fixes(f) if else_ else [])], True, True)
    if early and not let_in and not f.eac_unclear and (found or asked or (v2 and c.virtual)):
        return _not_ready(f, found, asked, missing, lacks, general, soon, ifyou)
    if shut:
        return _not_on_linux(f, kind, ac, use, soon, ifyou)

    only = f"Its online play is blocked on Linux, but its {offline(f)} isn't." if shut_out and offline(f) and not let_in else ""
    if failed:
        # 128 and more: usually ended by a signal. Under Proton a number is only the lowest byte of the game's own, so nothing more is read into it. Below that some games end with one when they are closed.
        usual = (s.exit_code or 0) - 128 in gamelogs.SIGNALS
        if s.wrapped and f.timed and f.lasted <= AT_START and not usual and not loaded:
            return Why("error", "likely", titled(f, f" closed{when} with an error ({f'code {s.exit_code}' if s.exit_code else f'signal {s.signal}'})"), told(f"Its launch options can be why. Take them out and start it again: {options(s)}.", only), no_record,
                       [*_runtime(f), *again(f, "If it still closes, ")], True, True)
        return Why("error", "recorded", titled(f, f" closed{when} with an error ({f'code {s.exit_code}' if s.exit_code else f'signal {s.signal}'})"),
                   told("That code usually means a crash." if usual else "", "Easy Anti-Cheat had already let it start." if loaded else "", f"Start it again. If it keeps happening, {files(s)}.",
                        "" if usual else "If you closed it yourself, nothing's wrong.", only), no_record, [*_runtime(f), *again(f)], True, at_once or (bool(acs) and soon))
    if f.crashed_before and not f.shut and (early or f.timed and s.end - f.crashed_before <= LINGERS):
        return Why("unknown", "unknown", titled(f, f" closed{when}: a part of it had crashed"),
                   told(f"That can be why the game closed. Start it again. If it keeps happening, {files(s)}.", "" if at_once else IF_YOU, only), [], [*_runtime(f), *again(f)], True, bool(acs) and soon)
    if f.memory and not f.shut:
        return _memory(f, False, at_once, only)
    if at_once and by_hand(s) and s.opens and s.says_how and not f.crashed_before:
        return Why("normal", "unknown")                          # another launcher that was open already, and got the word
    if at_once:
        return Why("unknown", "unknown", titled(f, f" closed{when}" + ("" if f.shut else " without saying why")),
                   told(f"That's {f.tries} times in a row." if f.tries >= TRIES else "", "It shut down normally, by its own log." if f.shut else nothing_left(f), LOOK, IF_YOU, only), no_record, [*_runtime(f), *again(f, "If there's no message, ")], True, bool(acs))
    return Why("normal", "unknown")


def nothing_left(f: Facts) -> str:
    """What the game did not leave behind. "No error" only where its launcher says so, "no crash report" only where TGOS could look."""
    no = [*(["error"] if f.session.says_how else []), *(["crash report"] if f.signal == 0 else [])]
    return f"It left no {' and no '.join(no)}." if no else ""


def _wrote(x: Said) -> str:
    return f"{x.who} wrote: \"{x.words}\"" + (f" (number {x.code})." if x.who == "Easy Anti-Cheat" and x.code is not None else ".")


def _recorded(f: Facts) -> list[str]:
    """Who says that the game crashed."""
    if f.signal:
        whose = f'the crash of "{f.around_it or f.program}"' if f.around_it or f.program else "the crash"
        return [f"The system recorded {whose} (signal {f.signal}{': ' + gamelogs.SIGNALS[f.signal] if f.signal in gamelogs.SIGNALS else ''})."]
    n, code = f.session.signal, f.session.fault
    if code:
        return [f"The game's launcher recorded the crash (code 0x{code:08X}: {gamelogs.WINDOWS_FAULTS[code]})."]
    return [f"The game's launcher recorded the crash (signal {n}: {gamelogs.SIGNALS[n]})."] if n in gamelogs.SIGNALS else []


def _memory(f: Facts, sure: bool, notify: bool, else_: str = "", fixes: list[str] = ()) -> Why:
    """The kernel had closed a program because the PC's memory was full: the game itself, or another one just before (E-560: a game ended by itself 50 seconds after that).
    `sure`: the game ended with a crash or an error, else it can also have been closed."""
    m, crashed = f.memory, bool(f.signal) or f.session.signal in gamelogs.SIGNALS
    todo = ["To see which programs use the most memory, open System Monitor from the app menu.", "If it still happens, turn down the texture quality in the game's settings. That needs less memory.", *fixes]
    used = f" It was using {m.used / 2 ** 20:.1f} GB of memory." if m.used >= 2 ** 20 / 10 else ""
    if m.game:
        return Why("memory", "recorded", closed(f, "the PC ran out of memory"), f"The PC's memory (RAM) was full, so the system closed the game to keep the rest running. {CLOSE_SOME}",
                   [f"The system closed the game at {clock(m.at)}.{used}"], todo, True, True)
    who = f"\"{m.name}\"" if m.name else "another program"
    return Why("memory", "likely", titled(f, *(f" {'crashed' if crashed else 'closed'}{x}: the PC's memory was full" for x in (length(f), ""))),
               " ".join(x for x in (f"{before_that(f, m.at)}, the system had to close {who} because the PC's memory (RAM) was full.", LIKELY if sure else "That can be why the game closed.", CLOSE_SOME,
                                    "" if sure else IF_YOU, else_) if x), [f"The system closed {who} at {clock(m.at)}.{used}", *_recorded(f)], todo, True, notify)


def _desktop(f: Facts, else_: str = "", use: list[str] = ()) -> Why:
    """The desktop's own program that draws the game's window had crashed: whatever the game wrote or crashed with after that, it had lost its window. `else_`: why the game does not run here
    anyway, and `use` what to do instead."""
    x11, g = f.desktop == "Xwayland", f.graphics
    what = "the part of the desktop that shows Steam and most games (Xwayland)" if x11 else "the program that draws all windows (KWin)"
    do = (f"The graphics card had stopped responding, and {graphics.how(g)}. {graphics.RESTART.split('. ', 1)[0]}." if g and not g.fine else
          "The desktop restarts it by itself." if else_ else "The desktop restarts it by itself, so you can start the game again. If it keeps happening, restart the PC.")
    do = f"{do} {else_} {use[0]}" if else_ else do
    return Why("desktop", "recorded", closed(f, "a part of the desktop crashed" if x11 else "the desktop crashed"),
               f"{before_that(f, f.desktop_at)}, {what} crashed, and the game lost its window. {do}",
               [f"The system recorded that crash at {clock(f.desktop_at)}.", *_recorded(f)], [*use, graphics.AFTER_AN_UPDATE], True, True)


def _next(f: Facts, ids: list[str]) -> str:
    """What to do about these checks in Protected Gaming Mode. There are steps only for what TGOS's own check found too. "" stands for what TGOS has no check for."""
    c = f.checks
    if "" in ids and (c.known or not any(ids)):
        if failed := [i for i in ids if i in c.failed]:
            return f"You can fix {words(short(failed, 2))} yourself, step by step. TGOS doesn't check the rest yet: look for an update, or ask Epic's support."
        return f"TGOS doesn't check {'all of ' if any(ids) else ''}that yet: look for an update on the Updates page, or ask Epic's support."
    return (STEPS if any(i in c.failed for i in ids) else "TGOS's own check of it passed, so restart the PC and start the game again." if ids and all(i in c.passed for i in ids) else
            "Restart the PC and start the game again." if c.known else _fixes(f)[0])


def _not_ready(f: Facts, found: list[str], asked: list[str], ids: list[str], lacks: str, general: bool, soon: bool, ifyou: str) -> Why:
    """This PC misses something that Epic publishes for Easy Anti-Cheat on Linux: as Epic's launcher found (`found`), or as TGOS's own checks did (`asked`). `ids`: its checks, `lacks`: in a sentence."""
    c, names = f.checks, found or short(asked)
    passed = [i for i in ids if i in c.passed] if found else []
    vm = c.virtual and not (found and c.by_signs)                 # signs alone can be wrong: then what Epic's launcher found counts for more
    if vm:
        title, say, do = ("its anti-cheat doesn't support virtual machines", "This looks like a virtual machine." if c.by_signs else "TGOS is running in a virtual machine.", c.not_here)
    elif general:
        title, say, do = "TGOS is in General mode", lacks, c.mode_fix
        if other := [i for i in c.failed if (i not in OF_THE_MODE and i not in c.unproven and i not in c.own) or _more_than_a_restart(c, i)]:
            do += f" A restart doesn't fix {words(short(other, 2, c.fixes))}: read the steps."
    else:
        title = f"its anti-cheat needs {words(names)}" if switches(ids) else ""
        say = "Epic's launcher found that." if title and passed and len(passed) == len(ids) else lacks
        do = ("The steps say what to do." if c.chip_silent and "TPM-1" in ids else
              f"You can turn {'it' if len(names) == 1 else 'them'} on yourself, but read the steps first: the order matters." if switches(ids) and any(i in c.failed for i in ids) else _next(f, ids))
    not_set_up = "Epic's launcher found a problem" if found and not any(ids) else "this PC isn't fully set up for its anti-cheat"
    reason = [SILENT + (f" Epic's launcher had checked this PC just before, and wrote: {', '.join(clean(n, 40) for n in f.ready.failing)}." if found else
                        " Epic publishes what Easy Anti-Cheat needs on Linux, and TGOS checks for the same things.")]
    if passed and len(passed) < len(ids):
        reason.append(f"TGOS's own check of {words(short(passed))} passed.")
    return Why("not_ready", "found" if found else "likely", closed(f, title or not_set_up, not_set_up), f"{say} {LIKELY} {do}{ifyou}", reason,
               [] if vm else _fixes(f), True, soon)


def _graphics(f: Facts, else_: str, more: list[str]) -> Why:
    """The card stopped responding shortly before the end, by the kernel's log. `else_`: what keeps the game out all the same, and `more` what to do about that."""
    s, g, whole = f.session, f.graphics, []
    its = any(pid in s.pids for _, pid in g.named) and not s.flatpak
    restart, black = graphics.RESTART.split(". ", 1)
    if else_.endswith(USE_WINDOWS):                              # the last step must not be cut off: the restart alone doesn't help there
        whole, else_ = [else_], f"{else_.split('. ')[0]}. {USE_WINDOWS}"
    if g.last < s.start - 1:
        return Why("graphics", "likely", closed(f, "the graphics card hasn't come back"),
                   " ".join(x for x in (f"The graphics card stopped responding at {graphics.clock(g.at)}, before you started the game, and the driver couldn't restart it. {LIKELY}", f"{restart}.", else_) if x),
                   [*graphics.seen(replace(g, named=[])), *whole], [black, *more, graphics.AGAIN, graphics.AFTER_AN_UPDATE], True, True)
    do = (f"{restart}." if not g.fine else "" if else_.endswith(USE_WINDOWS) else
          "Start it again: this can happen once in a while" + ("." if else_ or f.known else ", and you don't need to fix anything."))
    return Why("graphics", "recorded", closed(f, f"the graphics card {graphics.did(g)}"),
               " ".join(x for x in (f"{before_that(f, g.at)}, the card {graphics.did(g)}, and {graphics.how(g)}. {LIKELY}", do, else_) if x),
               [*graphics.seen(g, its), *whole, *([f"The system also recorded a crash of the game (signal {f.signal}). Games often crash when they lose the card."] if f.signal else [])],
               [*([] if g.fine else [black]), *more, graphics.AGAIN, graphics.AFTER_AN_UPDATE], True, not f.graphics_told)


def _runtime(f: Facts) -> list[str]:
    if f.lasted > EARLY or any(x.ok for x in f.said):              # it ran, or its anti-cheat let it start: then nothing of that is missing
        return []
    if f.no_helper:
        return ["Epic's launcher from the app store needs Epic's helper for Easy Anti-Cheat. Open a terminal and run `ujust install-eac-helper`. Then start the game again."]
    return [f"In your Steam Library, search for \"{f.missing_runtime}\" and install it. Then start the game again."] if f.missing_runtime else []


def _not_there(f: Facts, anti_cheat: bool) -> list[str]:
    """What to look at when a program could not be started at all."""
    s = f.session
    if s.launcher != "steam" or s.guessed or s.native and (not s.proton or only_native(f)):
        return []
    return [*(["In Steam, open the game's Properties > Shortcut and check that its program is still in that place."] if by_hand(s) else []),
            *(["Check that Proton is there: search for \"Proton\" in your Steam Library. If no version is installed, install one."] if s.proton else
              [] if anti_cheat or by_hand(s) else [
                  "This is the game's Linux version. Open the game's Properties > Compatibility in Steam, turn on \"Force the use of a specific Steam Play compatibility tool\" and pick the Legacy Runtime. "
                  "If that doesn't help, pick a Proton version there: it runs the game's Windows version."])]


def _more_than_a_restart(c: Checks, i: str) -> bool:
    """A check that General mode fails anyway, and that a restart alone does not repair: a switch in the firmware is off, an option was added, or a driver
    without a signature is loaded. All but the first stand in the way of Protected Gaming Mode too (review of E-630)."""
    fix = c.fixes.get(i, "")
    return i in OF_THE_MODE and i in c.failed and bool(fix) and not (fix.startswith("Restart") and not MORE_THAN_A_RESTART.search(fix))


def plainly(fix: str, no_chip: bool = False) -> str:
    """An advice of the policy engine in the words of the dashboard's simple view, BitLocker's recovery key first. What that view has no words for stays as it is.
    `no_chip`: the security chip is missing, and that's why there's no record of the start."""
    from .dashboard import simple                                    # here: it imports this module
    said = simple.advice(fix)[0]
    return said.replace(simple.NO_RECORD, simple.NO_CHIP) if no_chip else said


def _fixes(f: Facts) -> list[str]:
    """What to do about the failed checks, in the order that helps. TGOS's own demands are left out: no anti-cheat asks for them. Their advice stands beside the check."""
    c, unproven = f.checks, f.checks.unproven
    failed = [i for i in c.failed if i not in c.own]
    new = [f"The Updates page of TGOS Security says whether there's a newer TGOS. If it doesn't help, ask Epic's support about {words(x)}, and send them the words that are quoted below."
           for x in [unknown_names(f)] if x]
    ours = [n for n in (f.ready.failing if f.ready else []) if n in EPIC_NAMES]
    if not failed:
        if c.known and not c.open:
            return new or ["If restarting the PC doesn't help, ask the game's support, and send them the words that are quoted below."]
        says = f"{THE_DASHBOARD} says what to do{f' about {words(epic_words(ours))}' if ours else ''}." if c.known or c.restarted else CHECK_NOW
        return ([says] if ours or not new else []) + new
    general = c.mode == "general"
    steps: dict[str, list[str]] = {}                             # one step often helps with several of them
    for i in failed:
        if i in c.fixes and i not in unproven and (not general or i not in OF_THE_MODE or _more_than_a_restart(c, i)):
            steps.setdefault(plainly(c.fixes[i], "TPM-1" in c.failed), []).append(i)
    todo = [f"{'How to turn on' if switches(ids) and not ('TPM-1' in ids and c.chip_silent) else 'About'} {words(['the boot program' if old_loader(i, c.fixes[i]) else SHORT[i] for i in ids])}: {fix}" for fix, ids in steps.items()]
    todo = [c.mode_fix, *todo] if general and not c.chip_silent else todo or [f"{THE_DASHBOARD} says what to do about each failed check."]
    return [*new, *todo] if new and not ours and not general else [*todo, *new]


def _refused(f: Facts, said: Said, kind: str, use: list[str], lacks: str, then: str, v2: bool) -> Why:
    """The words of an anti-cheat or of the game. `use`: what to do, if the game list says that this game does not open on Linux. `lacks`: what this PC misses, as a sentence, and
    `then` what to do about it; `v2`: the game asks for Easy Anti-Cheat Linux v2."""
    s, c, wrote = f.session, f.checks, _wrote(said)
    if said.who == "Fortnite":
        n, had = said.code or 0, f.ready.failing if f.ready else []
        what = f"{counted(n, 'requirement')} {'is' if n == 1 else 'are'}" if n else "some requirements are"
        return Why("refused", "said", titled(f, ": Epic's servers are blocking online play"),
                   f"Fortnite's log says that {what} missing" + (f". {lacks} That's most likely why. {then}" if lacks else
                                                                ", but not which. Restart the PC and start the game again. If that doesn't help, ask Epic's support."),
                   [wrote, *([f"Epic's launcher had checked this PC before the start, and wrote: {', '.join(clean(n, 40) for n in had)}."] if had else [])],
                   _fixes(f) if lacks else ["When you ask Epic's support, send them the line that Fortnite wrote. It's under Details."], True, True)
    title, what, do, todo = EAC_MEANS.get(said.code, EAC_UNKNOWN)
    if s.native and s.proton and said.code in (204, 206):         # nothing is wrong with Linux support
        title, do, todo = EAC_MEANS[206][0], "Start its Linux version instead.", [NATIVE]
        what = "Easy Anti-Cheat found nothing for Linux in the game's Windows version." if said.code == 204 else what
    if said.code == 204 and kind in ("open", "verified") and not s.native:
        what, todo = what.replace(NEVER_OR_AGAIN, "has turned Linux support off again"), ["Look at the game's news: Linux support may be off for now, or for good."]
    why = ""
    if said.code not in (204, 505):                               # those two say why; the others leave it open, and these are the likely reasons
        if use:
            title, why, do, todo = no_linux(f, kind), _list_says(f, kind, words(anti_cheats(f)) or "an anti-cheat"), use[0], use[1:]
        elif c.virtual and v2:
            title, why, do, todo = "its anti-cheat doesn't support virtual machines", f"It doesn't support virtual machines, and this {'looks like one' if c.by_signs else 'is one'}.", c.not_here, []
        elif lacks:
            why, do, todo = lacks, then, [*_fixes(f), *todo]
        elif said.code == 210 or said.code == 206 and not s.native:
            todo = [*todo, *again(f)]
    if s.native and s.proton and said.code != 505 and NATIVE not in todo:
        todo = [*todo, NATIVE]
    if "Easy Anti-Cheat" not in title:                            # then "it" would be the game
        what = what.replace("It wrote", "Easy Anti-Cheat wrote")
    quote = said.words.rstrip(".") if len(said.words) <= 100 else said.words[:97].rstrip() + "..."       # then Details has them whole
    return Why("refused", "said", closed(f, title), " ".join(x for x in (what.format(words=quote), f"{why} {LIKELY}" if why else "", do) if x),
               [f"The number of that message is {said.code}." if "{words}" in what else wrote,
                *(["Epic doesn't publish what these numbers mean. The explanation above is from reports of other players."] if said.code in EAC_MEANS and "{words}" not in what else [])],
               [*_runtime(f), *todo], True, True)


NEVER_OR_AGAIN = "hasn't turned on Linux support, or has turned it off again"
# What a number of Easy Anti-Cheat's launcher means: the end of the title, what happened, what to do, and further steps for the report. Epic publishes no list of them: the meanings are from
# reports of players and developers (evidence/why-game-quit/README.md). A number that is not here gets no meaning.
EAC_MEANS = {
    204: ("its anti-cheat isn't set up for Linux", "Easy Anti-Cheat found no Linux version of itself in this game. Most likely the publisher " + NEVER_OR_AGAIN + ".",
          ONLY_WINDOWS, []),
    206: ("Easy Anti-Cheat couldn't load", "Easy Anti-Cheat's Linux part didn't load.", "Start the game again. If a small window opens, read it: it can say what's missing.", []),
    210: ("Easy Anti-Cheat had an error", "It wrote \"{words}\" and nothing more.", "Start the game again. If it keeps happening, check the game's files.", []),
    505: ("Easy Anti-Cheat couldn't reach its server", "Online play doesn't work without it. That's most likely a network problem.",
          "Check your internet connection, and turn off any VPN or ad blocker. Then start the game again.", []),
}
EAC_UNKNOWN = ("Easy Anti-Cheat reported a problem", "It wrote: \"{words}\".", "Start the game again. If it keeps happening, search for that message on the game's support pages.", [])

SIGNALS_HERE = (("secure_boot", "SB-1", "Secure Boot"), ("tpm", "TPM-1", "a security chip (TPM 2.0)"))       # what publishers name, and TGOS's check of the same thing
NO_START = (126, 127)
NOT_STARTED = " couldn't start"
# A box that the anti-cheat shows itself, which TGOS cannot see (evidence/why-game-quit/README.md).
OWN_BOX = {"javelin": "Did a small window say \"Wine, Proton, and Steam Deck are not supported by this application!\"? That was the game: it doesn't let Linux in."}


def _not_on_linux(f: Facts, kind: str, ac: str, use: list[str], soon: bool, ifyou: str) -> Why:
    dates = sorted(str(e.get("last_reviewed")) for e in f.entries if e.get("last_reviewed"))
    reason = [f"{SILENT} The reason is in its own files: they bring EA's anti-cheat, Javelin." if by_its_files(f) else
              f"{SILENT} The reason is from TGOS's list of games{f', last checked on {day(dates[0])}' if dates else ''}."]
    if is_steamos(f, kind):
        reason.append("TGOS and SteamOS are two different systems.")
    reason += [t for ac_id, t in OWN_BOX.items() if by_its_files(f) or any(ac_id in (e.get("anti_cheat") or []) for e in f.entries)]
    return Why("steamos" if is_steamos(f, kind) else kind, "known", closed(f, no_linux(f, kind)), f"{_list_says(f, kind, ac)} {LIKELY} {use[0]}{ifyou}", reason, use, True, soon)


def _windows_too(f: Facts) -> list[str]:
    """The publisher requires Secure Boot or a TPM of Windows PCs too, and TGOS's check of it fails here: then "use Windows" is not the whole advice.
    The check's own advice follows whole: TGOS starts with Secure Boot on only once its key is enrolled, and BitLocker can ask for its recovery key."""
    c = f.checks
    asked = {sig for e in f.entries for t in games.trust_statements(e) if t.kind == "required_on_windows" for sig in t.signals}
    return [f"On Windows, this game (or a part of it) also needs {name}. That's off or missing on this PC. {plainly(c.fixes[cid]) if c.fixes.get(cid) else f'{THE_DASHBOARD} says how to turn it on.'}"
            for sig, cid, name in SIGNALS_HERE if sig in asked and cid in c.failed]


# --- the report -------------------------------------------------------------------------------------------------------------------------------

def in_lines(text: str, most: int = problems.MAX_LINE) -> list[str]:
    """A long text as lines of at most `most` characters, cut after a sentence: nothing of it is lost, least of all a warning at its end."""
    text, out = clean(text, 4000), []
    while len(text) > most:
        cut = max(text.rfind(end, 0, most) for end in (". ", ": ", "; "))
        cut = cut + 1 if cut > 0 else text.rfind(" ", 0, most) if " " in text[1:most] else most
        out.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    return [*out, text]


BY_SYSTEM = "Steam's own log doesn't have this start, so the times are from the system's records."


def details(f: Facts, w: Why) -> list[str]:
    """The facts behind the explanation, each once: what the summary and the title say already is not repeated."""
    s, said = f.session, f"{w.title} {w.summary}"
    no_reason = w.cause in ("unknown", "error", "crash")
    out = [*w.reason, f"It started at {clock(s.start)} and did so little that the system noted no end of it." if s.unseen_end else f"It ran from {clock(s.start)} to {clock(f.shut or s.end or s.start)}{'' if for_how_long(f.lasted) in w.title else f' ({for_how_long(f.lasted)})'}." if f.timed else
           f"It started at {clock(s.start)}. The PC's clock changed while it ran, so there's no telling how long it ran or whether it crashed." if s.clock_moved else
           f"Steam found it already running at {clock(s.start)}, and it ended at {clock(s.end or s.start)}."]
    if f.shut:
        out.append(("" if "by its own log" in said else "Its own log says that it shut down normally.") + (f" A process that was left over crashed at {clock(f.crashed_after)}." if f.crashed_after else ""))
    if no_reason and f.signal is None and not s.clock_moved:
        out.append(f.blind or gamelogs.NOT_READ)
    elif no_reason and not f.graphics_read and f.timed and not s.flatpak:
        out.append("This account can't read the system's log, so a problem with the graphics card or the memory wouldn't show up here.")
    if f.crashed_before:
        out.append(f"One of its processes crashed at {clock(f.crashed_before)}. That can also have been a helper that the game doesn't need.")
    if g := f.graphics_other or (f.graphics if w.cause != "graphics" else None):       # the second: another reason came first
        other = g.named and g is f.graphics_other and graphics.touches(g, set() if s.flatpak else s.pids) is False
        whose = f" That hit {words([f'{chr(34)}{n}{chr(34)}' for n, _ in g.named])}, not the game." if other else ""
        out.append(f"At {clock(g.at)} the graphics card {graphics.did(g)}, and {graphics.how(g)}.{whose}{'' if g.fine else ' Restart the PC before you play again.'}")
    if f.graphics_before and not f.graphics:
        out.append(f"At {clock(f.graphics_before)} the graphics card had a problem while the game ran, and a notice said so then.")
    if f.memory and w.cause != "memory":
        out.append(_full(f.memory))
    if s.exit_code not in (None, 0) and f"code {s.exit_code}" not in said and not s.fault:
        out.append(f"Its launcher noted the code {s.exit_code}. A normal end is 0.")
    if not f.shut and not (w.cause == "graphics" and f.signal):
        out += [x for x in _recorded(f) if x not in out]
    out += [_wrote(x) for x in f.said if x.words.rstrip(".") not in f"{said} {' '.join(w.reason)}"]
    if no_reason and not s.says_how and not f.shut and not s.by_system:
        out.append(("Steam" if s.launcher == "steam" else "Epic's launcher") + " didn't write down how it ended.")
    if f.ready is not None and not f.ready.failing and w.cause in ("refused", "unknown", "error"):
        out.append("Before the start, Epic's launcher found nothing missing on this PC. It doesn't look at the Secure Boot keys.")
    if no_reason and not f.said and "Easy Anti-Cheat" in anti_cheats(f):
        out.append("Easy Anti-Cheat's own log for this start has no result that TGOS knows." if f.eac_wrote else "Easy Anti-Cheat left no message for this start.")
    if s.by_system:
        out.append(BY_SYSTEM)
    return [x.strip() for x in out if x]


def _full(m: Full) -> str:
    return f"At {clock(m.at)} the PC's memory was full, and the system closed {f'{chr(34)}{m.name}{chr(34)}' if m.name else 'another program'}."


def _beside(c: Checks, said: str) -> dict[str, str]:
    """What to do about each check, to stand beside it: only what is not `said` above, and each advice once."""
    out: dict[str, str] = {}
    for i in (*c.failed, *c.open, *c.warned):
        fix = plainly(c.fixes.get(i, ""), "TPM-1" in c.failed)
        if fix and i not in c.unproven and fix not in said and not (c.mode_fix in said and i in OF_THE_MODE and not _more_than_a_restart(c, i)):
            out[i] = "same step as above." if fix in out.values() else fix
    return out


def report(f: Facts, w: Why, boot_id: str = "") -> Problem:
    """The title, one paragraph (the two are the notice), what to do beyond it, and the details with TGOS's checks of this PC (D-385)."""
    s, c = f.session, f.checks
    todo = [x for x in w.todo if x not in w.summary]              # the summary has said it
    todo += [OPEN_BIOS] if any("BIOS settings" in x and "tapping" not in x for x in todo) else []
    whose = [OURS + (UNLESS if c.failed else "")] if c.known else []
    lines = [*details(f, w), *whose, *checks_section(c, todo=_beside(c, f"{w.summary} {' '.join(todo)}"), title=w.title).lines]
    from .dashboard.simple import BITLOCKER, BITLOCKER_AGAIN         # here: it imports this module
    first = next((x for x in (*todo, *lines) if BITLOCKER in x), "")
    todo, lines = ([x if x is first else x.replace(BITLOCKER, BITLOCKER_AGAIN) for x in part] for part in (todo, lines))
    sections = [Section("What you can do", todo), Section("Details", lines)]
    end = f.shut or (s.end if s.end is not None else s.start)
    return Problem("game_quit", problems.make_id(f"game/{f.name}", end), problems.utc(end), clean(w.title, problems.MAX_TITLE), clean(w.summary, problems.MAX_SUMMARY),
                   [Section(x.heading, [part for line in x.lines for part in in_lines(line)]) for x in sections if x.lines], boot_id)


# --- putting it together on a PC --------------------------------------------------------------------------------------------------------------

def epic_entries(s: Session, entries: list[dict]) -> list[dict]:
    """The game list's entries for a game of Epic's launcher: by its AppName, else by its namespace."""
    by, _ = games.launcher_index(entries)
    return by.get(("epic", s.app)) or by.get(("epic_namespace", s.space)) or []


def identify(s: Session, home: Path, entries: list[dict]) -> tuple[str, list[dict], gamelogs.Installed]:
    """(the game's name, its entries in the game list, where it lies if it is one of Steam's)."""
    if s.launcher != "steam":
        own = epic_entries(s, entries)
        return (clean(str(own[0]["title"]), 120) if own else "A game from Epic's launcher" if re.fullmatch(rf"[0-9a-f]{{16,}}|{gamelogs.NAMELESS}", s.app) else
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


NOBODY = 65534                                                   # stands for an account that cannot be shown, on a server for example
TWO_ACCOUNTS = "https://docs.bazzite.gg/Gaming/Common_gaming_issues/"          # there under "Multi-user WINE quirks"

# Easy Anti-Cheat's service, as Epic's installer puts it on TGOS (E-031): the launcher's AppImage and `ujust install-eac-helper` bring it, the launcher in a Flatpak cannot
EAC_SERVICE = [Path(d, "easyanticheat_eos.service") for d in ("/usr/lib/systemd/system", "/etc/systemd/system", "/run/systemd/system")]


def whose(prefix: Path) -> str:
    """Whose a game's Windows folder is, "" if it is this person's or nobody can tell. Wine starts nothing from another account's ("wineserver: ... is not owned by you")."""
    try:
        uid = prefix.stat().st_uid
    except PermissionError:                                       # its folder is closed to this person
        try:
            uid = prefix.parent.stat().st_uid
        except OSError:
            return ""
    except OSError:
        return ""
    if uid == os.getuid():
        return ""
    if not uid:
        return "root"
    try:
        if uid == NOBODY:
            raise KeyError
        pwd.getpwuid(uid)
    except KeyError:                                              # the drive was used in another PC
        return "an account that this PC doesn't have"
    return "another account on this PC"


def gather(s: Session, home: Path, entries: list[dict], checks: Checks, run=gamelogs.run_bounded) -> Facts:
    """Everything the logs and the game list say about one start."""
    name, own, there = identify(s, home, entries)
    shipped, whole = gamelogs.look_for_anti_cheats(there.folder)
    f = Facts(s, name, own, shipped, ready=s.ready)
    f.known = list(dict.fromkeys(x for e in own for x in games.when_it_closes(e, s.launcher)))
    if s.launcher == "steam":
        prefix, wrote = there.prefix, gamelogs.eac_wrote(there.prefix, s)
        s.native = bool(own) and all(e.get("profile") == "native-linux" for e in own)
        s.guessed = not s.proton and not s.root and prefix is not None                   # no line with a command. A game with a Linux version can have a folder of an earlier try
        s.proton = s.proton or s.guessed and (bool(own) and not s.native or wrote)           # Easy Anti-Cheat writes into that folder only when it runs there
        s.guessed = s.guessed and not s.proton
        f.folder_of = whose(prefix) if s.proton and prefix and there.in_place and not s.own_folder else ""
        if s.proton:
            s.use_proton = games.proton_choice(own[0]) if len(own) == 1 else ""
            if games.same_proton(s.use_proton, s.ran_proton):
                s.use_proton = ""
            # The list can be older than the game: only an anti-cheat whose files the game brings, or that wrote a log for this start, can miss its tool (KI-577). Where a game has
            # more files than are looked at, the list's word counts.
            here = {*f.shipped, *(["easy-anti-cheat"] if wrote else [])}
            opened = [e for e in own if e.get("profile") == "proton-runtime" and games.advice(e).kind in ("open", "verified")]
            for ac in set(RUNTIMES) & ((here if opened else set()) | (set() if whole else {str(a) for e in opened for a in (e.get("anti_cheat") or [])})):
                app, tool = RUNTIMES[ac]
                if not gamelogs.installed(home, app).name:
                    f.missing_runtime = tool
    else:
        prefix = next((p for p in (home / base / "compat/compatdata" / s.app / "pfx" for base in gamelogs.EPIC_HOMES) if p.is_dir()), None)
        f.no_helper = s.flatpak and any(e.get("profile") == "eac-linux-v2" and games.advice(e).kind in ("open", "verified") for e in own) and not any(d.exists() for d in EAC_SERVICE)
    own_log = gamelogs.fortnite_says(home, s) if s.app == "Fortnite" else gamelogs.OwnLog()
    f.said = [x for x in (own_log.said, gamelogs.eac_said(prefix, s)) if x]
    f.eac_wrote, f.eac_unclear = gamelogs.eac_wrote(prefix, s), gamelogs.eac_unclear(prefix, s)
    crash = gamelogs.crash_of(s, run)
    if crash.record and whyprogram._by_kde(crash.record, home):              # it had caught the signal of KDE's "Terminate" and sent it to itself again
        crash = gamelogs.Crash(desktop=crash.desktop, desktop_at=crash.desktop_at, ended=True)
    if s.unseen_end and crash.record and crash.at > s.end:
        s.end, s.unseen_end = crash.at, False
    f.checks, f.signal, f.crashed_before, f.shut = checks, crash.signal, crash.earlier, own_log.closed
    f.desktop, f.desktop_at, f.blind, f.ended = crash.desktop, crash.desktop_at, crash.blind, crash.ended or crash.signal == 0 and by_end_task(s, run)
    if crash.record:
        f.stopping = s.end is not None and crash.at >= min(s.end, s.code_at or s.end) - AFTER       # saving the memory of what crashed then can hold the end up for a while
        f.program = "" if gamelogs.THREADS.fullmatch(crash.record.comm) else gamelogs.quoted(crash.record.comm, 40)
        f.around_it = f.program if gamelogs.AROUND_IT.match(crash.record.comm) else ""
        if f.around_it == "wineserver" and s.guessed:                 # only Proton brings that
            s.proton, s.guessed = True, False
        f.leaving = (s.lasted > AT_START or not f.timed) and gamelogs.was_leaving(gamelogs.stack(crash.record, run))
    f.graphics, f.graphics_other, f.graphics_read = stopped_card(s, f.shut or s.end, bool(f.signal), run)
    f.memory, f.woke, f.card_full = just_before(s, f.shut or s.end, run, f.shut or crash.at or s.code_at)
    if f.memory and f.shut:
        f.memory.game = False                                # whatever was closed: the game itself came to its orderly end
    f.drive_gone = there.gone and s.end is not None and 0 <= time.time() - s.end <= JUST_NOW
    f.graphics_told = f.graphics is not None and graphics.was_told(home, f.graphics)
    f.graphics_before = max((at for at, _last, where in graphics.told(home) if where == "game" and s.start <= at <= (f.shut or s.end or 0.0) - GRAPHICS), default=0.0)
    if f.shut and crash.at > f.shut:                         # seen on a real PC: Fortnite had closed, and a process that was left over crashed 50 minutes later
        f.signal, f.crashed_after = 0, crash.at
    if s.native and not s.proton:                            # its notes are about the Windows version
        f.known = [f"If it ran through Proton, {x[:1].lower()}{x[1:]}" for x in f.known if s.guessed and "Linux version" in x]
    return f


def by_end_task(s: Session, run=gamelogs.run_bounded) -> bool:
    """Was it ended with "End Task" on the taskbar? That program (packaging/look/files/usr/libexec/tgos/end-task) writes the units and the processes into the journal; the launcher's log can lack the code then,
    because the process that counts the game's others was ended too."""
    if s.clock_moved or s.end is None:
        return False
    try:
        told = run(["journalctl", "--quiet", "--no-pager", "--lines=50", "--output=json", "--output-fields=MESSAGE", f"--since=@{int(s.end) - 30}", f"--until=@{int(s.end) + 5}", f"_UID={os.getuid()}", "SYSLOG_IDENTIFIER=tgos-end-task"]).stdout
        lines = [gamelogs.whole(json.loads(x)["MESSAGE"]) for x in told.splitlines()[:50]]
    except (OSError, ValueError, KeyError, TypeError, RecursionError, subprocess.SubprocessError):
        return False
    for line in lines:
        if m := re.fullmatch(r"ended \d+ processes of ([^:]*(?::[^ ][^:]*)*): ([\d ]+)", line[:4096]):
            if s.launcher == "steam" and any((u := gamelogs.STEAM_UNIT.fullmatch(x)) and u[1] == s.app for x in m[1].split()) or not s.flatpak and s.pids & set(map(int, m[2].split())):
                return True
    return False


def its_own(s: Session, pid: int, name: str, at: float, end: float) -> bool:
    """Whether the program that the kernel closed at AT was the game. NAME: "" for another account's. Where no log lists the game's processes, it is a program that is named like the game, or one that was closed in
    the same moment and is none that a player has open beside a game: Epic's launcher writes neither a name nor, mostly, a code."""
    if s.pids and not s.flatpak:
        killed = s.exit_code == 137 and s.code_at - FULL_ITSELF <= at <= s.code_at + AFTER      # one of its processes was killed, and the first one ended with that code right after it
        return pid in s.pids and at >= end - (FULL_FIRST if pid == s.first or killed else FULL_ITSELF)
    if not name or LAUNCHERS.search(name):
        return False
    if gamelogs.named_like(s, name) or gamelogs.THREADS.fullmatch(name) and (s.launcher == "epic" or s.flatpak):       # the kernel says what the game calls its first thread
        return at >= end - FULL_ITSELF
    return at >= end - FULL_UNLISTED and not graphics.beside_a_game(name) and not (s.launcher == "epic" and s.exit_code == 0)


def just_before(s: Session, end: float | None, run=gamelogs.run_bounded, gone: float = 0.0) -> tuple[Full | None, float, float]:
    """GONE: when the game itself was gone, if its start ended later: a window about the crash can stay open, and saving its memory takes a while. (the program that the kernel closed because the PC's memory was full, when the PC woke up, when the graphics card's own memory was full), each if that was shortly before this end of a game. By the kernel's own lines."""
    if s.clock_moved or end is None:
        return None, 0.0, 0.0
    full, woke, card, limited = None, 0.0, 0.0, set()
    for x in graphics.kernel_rows(max(s.start, end - FULL_BEFORE), end + FULL_LATE, run) or []:
        if x.at > end + AFTER and not ((m := FULL.match(x.text)) and s.pids and not s.flatpak and int(m["pid"]) in s.pids or FULL_APP.match(x.text)):
            continue
        if x.text.startswith(WOKE) and end - WOKE_BEFORE <= x.at <= end + 1:
            woke = x.at
        if graphics.FULL.search(x.text) and (gone or end) - CARD_FULL <= x.at <= (gone or end) + 1:
            card = x.at
        if m := FULL_APP.match(x.text):
            limited.add(m[1])
        if (m := FULL.match(x.text)) and (m["limit"] == "O" or m["pid"] in limited) and not (full and full.game):
            own = m["uid"] == str(os.getuid())
            mine = its_own(s, int(m["pid"]), m["name"] if own else "", x.at, end)
            full = Full(x.at, gamelogs.quoted(m["name"], 40) if (own or int(m["pid"]) in s.pids and not s.flatpak) and not gamelogs.THREADS.fullmatch(m["name"]) else "", int(m["anon"] or 0) + int(m["shmem"] or 0), mine)
    return full, woke, card


def stopped_card(s: Session, end: float | None, crashed: bool, run=gamelogs.run_bounded) -> tuple[graphics.Stop | None, graphics.Stop | None, bool]:
    """(the stop of the graphics card that can have ended this start of a game, else the last one that did not, could TGOS look?). A start that ended without an error counts only if the driver named the game,
    if every program lost its picture, or if the end came soon after: whoever plays on for longer still had a picture."""
    if s.clock_moved or end is None:
        return None, None, False
    since = max(s.start, end - GRAPHICS)
    rows = graphics.kernel_rows(since - graphics.GAP, end + graphics.AROUND, run)      # beyond the end: a game can be gone before the driver has restarted the card. And before: no stop is cut in two
    clean_end = not crashed and s.exit_code in (None, 0) and not s.signal and s.lasted > EARLY
    mine = [g for g in graphics.stops_in(rows or []) if g.at < end + 1 and g.last >= since]      # the launcher's log has whole seconds
    if s.pids and not s.flatpak and any(m and its_own(s, int(m[1]), "", x.at, end) for x in rows or [] for m in [KILLED.search(x.text)]):
        return None, mine[-1] if mine else None, True            # the kernel ended the game because the memory was full
    for g in reversed(mine):
        hit = graphics.touches(g, set() if s.flatpak else s.pids)
        if hit or (hit is None and (not clean_end or end - g.last <= GRAPHICS_CLEAN)):
            return g, None, True
    if (crashed or s.signal or s.exit_code) and s.lasted <= EARLY and (g := not_back(s, run)):
        return g, None, True
    return None, mine[-1] if mine else None, rows is not None


def not_back(s: Session, run=gamelogs.run_bounded) -> graphics.Stop | None:
    """The graphics card had stopped before this start, and the driver couldn't bring it back: then nothing that draws can start until the PC is restarted."""
    if not gamelogs.since_the_pc_started(s.start):
        return None
    stops = graphics.stops(gamelogs.pc_started() or s.start, s.start, run) or []
    last = {g.device: g for g in stops}                          # of each card
    return next((g for g in reversed(stops) if g is last[g.device] and g.state == "failed"), None)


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
    """When it was written last. 0 for one with a date that is still to come: the PC's clock was ahead then, and what is written now is newer."""
    try:
        at = os.lstat(log).st_mtime
    except OSError:
        return 0.0
    return at if at <= time.time() + graphics.DAY else 0.0


def in_flatpak(log: Path, home: Path) -> bool:
    try:
        return log.relative_to(home).parts[:2] == (".var", "app")
    except ValueError:
        return False


def read_logs(home: Path, limit: int = gamelogs.MAX_TAIL) -> tuple[list[Session], list[Session]]:
    """(the starts of games that have ended, the one that ended last at the end, as far back as the logs go; those without an end). `limit`: how many bytes of each log are read at first."""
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
        take(log, [s for q in (p.with_name("gameprocess_log.previous.txt"), p) for s in map(log.feed, gamelogs.tail(q, limit)) if s], p)
    count = 0
    for p in sorted(sorted(epic_logs(home), key=_written, reverse=True)[:EPIC_LOGS], key=lambda p: p.name):      # those written last: a game can end in an older one
        def read(most: int, p=p, count=count):
            log = gamelogs.EpicLog(count)
            return log, [s for s in map(log.feed, gamelogs.tail(p, most)) if s]
        log, ended = read(limit)
        with contextlib.suppress(OSError):
            if (log.lost or log.count == count) and p.stat().st_size > limit:      # a game ends in this part without a start, or none starts: its launcher wrote a lot since then
                log, ended = read(LONG_LOG)
        take(log, ended, p)
        count = log.count
    now = time.time() + graphics.DAY                             # what ended later than that was written while the clock was ahead, so before all others
    return [s for _, s in sorted(out, key=lambda x: (x[0] <= now, x[0]))], running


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
    written, and whoever pressed Play again at once has the next start running, which is told instead. RELAUNCH seconds after one that was over at once without an error: some
    games start themselves again. It keeps no result and works nothing out."""

    def __init__(self, home: Path, ended):
        self.home, self.ended = home, ended
        self.steam: dict[Path, tuple[gamelogs.Follow, gamelogs.SteamLog]] = {}
        self.epic: dict[Path, tuple[gamelogs.Follow, gamelogs.EpicLog, bool]] = {}
        self.waiting: dict[tuple[str, str], tuple[float, Session, object]] = {}      # by game: (when seen, its last end, the log it is in)
        self.recent: list[tuple[float, str]] = []                # (when, game) of the last short starts that were handed over
        self.born = time.time()
        self.missed = float("inf")                               # this program was started again: the games that ended from then on count as well. One that was told already isn't told twice (check)
        self.wrote: dict[str, float] = {}                        # by Steam's number of a game: when its log said last that the game has ended
        self.turns: dict[int, tuple[float, Session]] = {}          # by id(): the starts that run, each with its number among those that this watcher saw; 0 for one from before the login
        self.there: dict[str, tuple[float, bool]] = {}             # by Steam's number of a game: when systemd was asked whether its unit runs, and the answer
        self.count = self.over = 0                               # the last number that was given, and the highest one of a start that has ended

    def look(self) -> None:
        for p in gamelogs.steam_logs(self.home):
            if p not in self.steam:
                self.steam[p] = gamelogs.Follow(p, BEHIND), gamelogs.SteamLog()
        newest = sorted(sorted(epic_logs(self.home), key=_written, reverse=True)[:EPIC_LOGS], key=lambda p: p.name, reverse=True)      # by the last writing: a name can hold a time that is still to come
        known = list(self.epic)
        for p in [p for p in self.epic if p not in newest and (not self.epic[p][1].running or len(self.epic) > 4 * EPIC_LOGS)]:      # not while a game runs in it
            self._read(*self.epic[p])
            self.epic.pop(p)[0].close()
        for p in reversed(newest):
            if p not in self.epic:                               # a log that was made after the first look is news from its first line, an older one is not
                new = bool(known) and all(p.name > q.name for q in known)
                self.epic[p] = gamelogs.Follow(p, gamelogs.MAX_TAIL), gamelogs.EpicLog(), new      # as far back as whoever explains a crash looks (read_logs)
        for follow, log in self.steam.values():
            self._read(follow, log, False)
        for follow, log, new in self.epic.values():
            self._read(follow, log, new)
        self._hand_over()

    def _read(self, follow, log, new: bool) -> None:
        """What a log holds at the watcher's first look is old news, everything after it is new. The clock is not asked: it can be corrected after the login."""
        for line in follow.lines():
            m = gamelogs.STEAM_END.match(line)
            app = gamelogs.steams_number(m[2]) if m else ""
            if app in log.running and (app in self.wrote or len(self.wrote) < gamelogs.MAX_PIDS):      # an end alone doesn't count: then Steam writes the start in a new form
                self.wrote[app] = time.monotonic()
            s = log.feed(line)
            for x in log.running.values():
                if id(x) not in self.turns:
                    fresh = new or not follow.old
                    self.count += fresh
                    # Those of the first look come in the order of the files, so they are put in the order of their times, before all later ones: a launcher's very first log, or a watcher that was started again.
                    self.turns[id(x)] = (self.count if fresh else x.start / 1e11 if x.start >= self.born - 5 else 0), x
            if s:
                self.over = max(self.over, self.turns.pop(id(s), (0, s))[0])
            if s and (new or not follow.old or s.end >= self.missed):
                self.waiting[s.launcher, s.app] = time.monotonic(), s, log

    def forget(self, app: str) -> None:
        """A game of Steam's has ended by the system's records, and its log doesn't have that: it no longer runs."""
        for _, log in self.steam.values():
            if s := log.running.pop(app, None):
                self.over = max(self.over, self.turns.pop(id(s), (0, s))[0])

    def runs(self) -> Session | None:
        """The game that runs now, as far as the logs say: the last one that was started, since this login. Where a launcher died, its log has no end for its game; so a game that was
        started before one that has ended does not count. By the order in which the starts came, because the PC's clock can be corrected after the login."""
        logs = [log for _, log in self.steam.values()] + [log for _, log, _ in self.epic.values()]
        known = sorted((s for log in logs for s in log.running.values() if s.launched and not s.setup), key=lambda s: self.turns[id(s)][0], reverse=True)
        return next((s for s in known if self.turns[id(s)][0] > self.over or self.turns[id(s)][0] and s.launcher == "steam" and not s.flatpak and self._there(s.app)), None)

    def _there(self, app: str) -> bool:
        """A second program of Steam's was started and closed while this one ran on: systemd knows."""
        at, runs = self.there.get(app, (float("-inf"), False))
        if time.monotonic() - at >= whyprogram.LOG_LATE:
            runs = gamelogs.unit_runs(f"app-steam-app{app}-*.scope")
            self.there[app] = time.monotonic(), runs
        return runs

    def steams(self) -> list[str]:
        """The numbers of the games that Steam started since this watcher began, and that run by its log. Not those of Steam in a Flatpak, which makes no units, and
        none whose launch options leave out Steam's own program, which makes the unit."""
        return [s.app for p, (_, log) in self.steam.items() if not in_flatpak(p, self.home) for s in log.running.values()
                if s.by_steam and not s.setup and self.turns.get(id(s), (0, s))[0] >= 1]

    def _hand_over(self) -> None:
        now = time.monotonic()
        for game, (at, s, log) in list(self.waiting.items()):
            following = log.running.get(s.app)
            if following is not None and following.launched:     # started again: nothing is told about the start before, and it does not count as told
                del self.waiting[game]
            elif now - at >= (QUIET if self._too_many(s, now) else RELAUNCH if s.lasted < BRIEF and not s.exit_code and not s.signal else SETTLE):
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


def watch(home: Path, ended=start_check, sleep=time.sleep, turns: int | None = None, log: graphics.NewLines | None = None, crashes: graphics.NewLines | None = None) -> int:
    w, card = Watcher(home, ended), Card(ended, log)
    from .dashboard import notice, sources
    # Once per login, not when this program is started again. The folder of the mark outlives a login by some seconds, and who sees the desktop end logs in again at once: so the login's number is in its name.
    login = "".join(c for c in os.environ.get("XDG_SESSION_ID", "")[:20] if c.isalnum())
    mark = notice.mark_path(sources.local_boot_id(), kind=f"graphics-login-{login}")
    first = notice.first_time(mark)
    programs = whyprogram.Programs(ended, crashes, whyprogram.AT_LOGIN if first else whyprogram.ANEW)
    if first:
        ended(graphics.UNIT[1].format(at=int(time.time())))      # and that looks for a notice that nobody saw (check_card)
    elif mark is not None:
        w.missed = w.born - whyprogram.ANEW
        w.born = min(w.born, _written(mark) or w.born)          # this program was started again: a game that began since the login still runs
    names = None
    while turns is None or turns > 0:
        w.look()
        card.look(w.runs())
        for app in programs.look(w.wrote):
            w.forget(app)
        if (known := programs.names_known(w.steams())) is not None and known != names:
            if there := [app for app in w.steams() if not known and gamelogs.unit_runs(f"app-steam-app{app}-*.scope")]:         # the journal is silent, and Steam didn't change
                programs.named.update(there)
                known = True
            names = known
            names_are_known(home, known)
        turns = None if turns is None else turns - 1
        sleep(STEP)
    return 0


def check(name: str, home: Path, entries: list[dict] | None = None, tell=None, run=gamelogs.run_bounded, sleep=time.sleep) -> int:
    """`tgos why --check steam-1938090-1797397424`: explain this start, save the explanation, and show it if that helps. `tell(problem)` shows a notice; for a stop of
    the graphics card and for a program that is no game it gets a second argument, which it calls when the desktop has taken the notice."""
    m = graphics.INSTANCE.fullmatch(name)
    if m:
        return check_card(m, home, entries, tell, run)
    if WAITED.fullmatch(name):
        return kept(home)
    m = whyprogram.INSTANCE.fullmatch(name)
    if m:
        return whyprogram.check(m, home, tell, run, sleep=sleep)
    m = INSTANCE.fullmatch(name)
    if not m:
        print(f"tgos why: not a start of a game: {clean(name, 80)}", file=sys.stderr)
        return 2
    def of_this_game() -> tuple[list[Session], ...]:
        return tuple([s for s in x if s.launcher == m[1] and s.app == m[2]] for x in read_logs(home))

    def started_again(*logs: list[Session]) -> bool:
        return any(same_game(x, s) and later(x, s) and x.launched for log in logs or of_this_game() for x in log)

    late = []

    def asked(argv: list[str], *a, **k):
        try:
            return run(argv, *a, **k)
        except subprocess.TimeoutExpired:
            late.append(argv)
            raise

    mine, running = of_this_game()
    s = the_start(mine, int(m[3]))
    for n in range(2):
        if s is None and m[1] == "steam" and len(late) == n:     # once more only if the journal gave no answer: a PC that has just run out of something is slow
            if n:
                sleep(JOURNAL_AGAIN)
            mine = [x for x in gamelogs.unwritten(home, int(m[3]) - graphics.DAY, time.time() + 1, asked) if x.app == m[2]]
            s = next((x for x in mine if int(m[3]) in (int(x.start), int(x.end))), None)
            name = instance(s) if s else name
    if s is None:
        print("tgos why: neither the launcher's log nor the system's records have such a start of a game", file=sys.stderr)
        return 1
    if started_again(mine, running):
        print(STARTED_AGAIN)
        return 0
    if not s.launched or int(s.start) != int(m[3]) or abs(time.time() - s.end) > OFF:         # it has just ended, and by Steam's log hours ago or in some hours. Or it began at another time than the watcher had read
        by_its_unit(s, run)
    if _long_ago(s):
        print("That was long ago: nothing to tell.")
        return 0
    entries = game_entries() if entries is None else entries
    late.clear()
    f, w, p = look_into(s, home, entries, asked, mine)
    if f.blind == gamelogs.NOT_READ or late and w.cause not in ("memory", "desktop", "graphics", "refused"):      # what came too late can hold the reason: the kernel's lines say that the memory was full
        sleep(JOURNAL_AGAIN)
        f, w, p = look_into(s, home, entries, run, mine)
    while w.cause in ("graphics", "desktop") and f.graphics and f.graphics.state == "open" and 0 <= time.time() - f.graphics.at < graphics.LAST_WORD:
        sleep(graphics.SETTLE)                                   # the driver may still be restarting the card, and "restart the PC" must be right when it is said
        if started_again():
            print(STARTED_AGAIN)
            return 0
        f, w, p = look_into(s, home, entries, run, mine)
    if not w.save:
        print(f"{f.name} ended{length(f)}: nothing to explain.")
        return 0
    lately = problems.user_dir(home).parent / "game-told"
    before = _lately(lately)
    # once a day: a small tool that always ends with an error, a game that crashes on the way out. Another error is news. One that keeps the game from starting is told each time, and the third short start in a row once.
    often = f"{s.launcher}-{s.app}-{w.cause}-{s.exit_code}-{f.signal or s.signal}" if w.cause in ("error", "crash", "vram") and s.lasted > AT_START and f.tries != TRIES and not (anti_cheats(f) and s.lasted <= SOON) else ""
    crashes = f"{s.launcher}-{s.app}-crash-" if often and w.cause == "crash" else ""          # ... and as for a program, the third day's notice about its crashes is the last one for a while
    was = [(at, what) for at, what in told_lately(lately, whyprogram.DAYS) if crashes and what.startswith(crashes)]
    over = any(what == f"{crashes}last" for _, what in was)
    if crashes and w.notify and not over and len({time.localtime(at)[:3] for at, _ in [*was, (time.time(), "")]}) >= whyprogram.ON_DAYS:
        p.summary = says_it_is_the_last(p.summary)
    print(problems.as_text(p), flush=True)                       # the user's journal keeps it too; at once, because the notice waits for a click
    try:
        problems.save(p, problems.user_dir(home), sync=True)     # whatever ended the game can take the whole PC with it a moment later
        if w.cause == "graphics" and f.graphics.last >= s.start - 1:                                # what was saved about the same stop while the game ran: this report says it too, and how it ended
            problems.remove(problems.user_dir(home), lambda x: x.kind == "graphics" and f.graphics.at - 1 <= problems.seconds(x.time) <= f.graphics.last + 1)
    except (OSError, ValueError) as exc:
        print(f"tgos why: the report couldn't be saved: {exc}", file=sys.stderr)
    for i in {x.partition(" ")[2] for x in before if x.startswith(f"report-{name} ")}:           # the crash was told before the launcher had written the end down
        problems.remove(problems.user_dir(home), lambda x: x.id == i)
    # What ended before this PC was started is no news here: Steam's folder can have come from another PC.
    if w.notify and notices_on(home) and not _started_before(s) and not over and not (often and often in before) and f"start-{name}" not in before:
        if w.cause == "graphics" and tell:
            tell(p, lambda: graphics.note(home, f.graphics, "game"))     # so that the next login does not tell it again
        else:
            seen = [x for x in (f"start-{name}", often, f"{crashes}last" if whyprogram.LAST_TIME in p.summary else "") if x]
            if tell:
                tell(p)
                for x in seen:
                    _note(lately, x)
            else:
                tell_or_keep(home, p, lambda: not started_again() and f"start-{name}" not in _lately(lately), note=seen,      # a second check, about a crash that was written down late, can have told it meanwhile
                             card=(f.graphics.at, f.graphics.last, "game" if w.cause == "graphics" else "desktop") if f.graphics and w.cause in ("graphics", "desktop") else None, name=name)
    return 0


def tell_or_keep(home: Path, p: Problem, still=lambda: True, earlier: bool = False, note: list[str] = (), card: tuple[float, float, str] | None = None, name: str = "") -> None:
    """The notice about a report. It can wait for hours behind a program that fills the screen. If the session ends meanwhile, the file about it is left, and the next login tells it (kept). NOTE: what counts as told
    once it is on the screen (told_lately). CARD: ... and which stop of the graphics card (graphics.note). NAME: the check of the game's start. The file holds all of that, and which look wrote it."""
    mark = _kept_in(home) / p.id
    text = "".join(f"{x}\n" for x in [*([f"check {name}"] if name else []), *([f"card {card[0]} {card[1]} {card[2]}"] if card else []), *note, f"look {time.time_ns()}"])
    with contextlib.suppress(OSError):
        mark.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        mark.touch(mode=0o600)
        file = mark.open("w", encoding="utf-8")                  # open and locked for as long as this program runs: that's how a login knows a notice of its own session (kept)
        file.write(text)
        file.flush()
        os.fdatasync(file.fileno())                              # the folder's sync saves the name alone: after a reset the file would be there, and empty
        problems.sync_folder(mark.parent)
        fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)

    def done() -> None:
        with contextlib.suppress(OSError):
            mark.unlink(missing_ok=True)
            problems.sync_folder(mark.parent)

    def news() -> bool:
        with contextlib.suppress(OSError):
            if mark.read_text("utf-8") not in ("", text):
                return False                                     # this end of the game was looked at once more, because its crash was written down late: that has a notice of its own
        return notices_on(home) and still() or done() or False

    def sent() -> None:
        for x in note:
            _note(problems.user_dir(home).parent / "game-told", x)
        if card:
            graphics.note(home, card[:2], card[2])
    _tell_card(p, sent, urgent=False, still=news, on_seen=done, **({"earlier": True} if earlier else {}))


def _kept_in(home: Path) -> Path:
    return problems.user_dir(home).parent / "waiting"


def _left(file: Path) -> tuple[list[str], str, tuple[float, float, str] | None]:
    """What tell_or_keep wrote there: NOTE, NAME and CARD."""
    lines = [x for x in gamelogs.tail(file) if x]
    card = next((m for m in map(re.compile(r"card ([0-9.]{1,20}) ([0-9.]{1,20}) (game|program|desktop)").fullmatch, lines) if m), None)
    name = next((m[1] for m in map(re.compile(rf"check ({INSTANCE.pattern})").fullmatch, lines) if m), "")
    return [x for x in lines if not x.startswith(("look ", "card ", "check "))], name, (float(card[1]), float(card[2]), card[3]) if card else None


def _waits_now(file: Path) -> bool:
    """Is that a notice of this session, whose program still runs?"""
    try:
        with file.open("rb") as f:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
    except BlockingIOError:
        return True
    except OSError:
        pass
    return False


def kept(home: Path, tell=tell_or_keep) -> int:
    """`tgos why --check waiting-TIME`, once per login: the newest notice that nobody saw because the session ended first, if it is news. The page Problems has the others."""
    from .dashboard import notice, sources
    try:
        files = {x.name: x for x in list(_kept_in(home).iterdir())[:1000] if not _waits_now(x)}
    except OSError:
        files = {}
    here = sources.local_boot_id() or ""

    def news(p: Problem, name: str) -> bool:
        if not -60 <= time.time() - (problems.seconds(p.time) or 0) - notice.away[0] < (whyprogram.STALE if p.kind == "program" else OLD_NEWS):
            return False
        if p.boot_id and here and p.boot_id != here and RESTARTS.search(p.summary):
            return False                                         # it says to restart the PC, or to set something up that needs a restart: that has been done
        if any(x in p.summary for x in (whyprogram.STAYS_AWAY, whyprogram.KEEP_RUNNING)):
            return False                                         # about the taskbar: this session has a new one, and the programs of the last one are closed
        m = INSTANCE.fullmatch(name)
        return not m or not any((x.launcher, x.app) == (m[1], m[2]) and x.launched and x.start >= int(m[3]) + 1 for log in read_logs(home) for x in log)          # the game was started again since
    found = sorted((p for p in problems.read_folder(problems.user_dir(home), os.getuid())[0] if p.id in files), key=lambda p: p.time, reverse=True) if files and notices_on(home) else []
    newest, note, name, card = next(((p, *what) for p in found for what in [_left(files[p.id])] if news(p, what[1])), (None, [], "", None))
    for i, file in files.items():
        if newest is None or i != newest.id:
            with contextlib.suppress(OSError):
                file.unlink()
    if newest is None:
        print("No notice was left over from the last session.")
    else:
        tell(home, newest, lambda: news(newest, name), earlier=True, note=note, card=card, name=name)
    return 0


def says_it_is_the_last(summary: str) -> str:
    """The text of a notice with the sentence that no more like it comes for a while. Where there isn't room for that, it takes the place of the one about closing the game: whoever reads this for the third day knows it."""
    fits = lambda text: len(text) + len(whyprogram.LAST_TIME) + AROUND_A_TEXT <= LONGEST_BODY  # noqa: E731
    short = JUST_CLOSING.sub(lambda m: " Start" if m[1] else "", summary)
    return next((f"{x} {whyprogram.LAST_TIME}" for x in (summary, short) if fits(x)), summary)


def _long_ago(s: Session) -> bool:
    return abs(time.time() - s.end) > OLD_NEWS and not s.clock_moved


def the_start(mine: list[Session], at: int) -> Session | None:
    """The start of a game that began in this second. Steam's log has the PC's own clock without its zone: if the zone has changed since the watcher read it, whole quarters of an hour lie between the two."""
    return max((s for s in mine if int(s.start) == at), key=lambda s: s.nth, default=None) or max(
        (s for s in mine if s.launcher == "steam" and (int(s.start) - at) % 900 == 0 and abs(s.start - at) < 27 * 3600), key=lambda s: s.nth, default=None)


def by_its_unit(s: Session, run=gamelogs.run_bounded) -> None:
    """Puts right what Steam's log doesn't say, by the system's record of the game's unit: the log can have the clock of another time zone, and a start without its command is a real one if the unit began with it."""
    if s.launcher != "steam" or s.by_system or s.clock_moved or s.flatpak or s.end is None:
        return
    units = [x for x in reversed(gamelogs.seen_by_systemd(min(s.start, time.time()) - graphics.DAY, time.time() + 1, run)) if x.app == s.app]
    x = next((x for x in units if min(abs(x.start - s.start), abs(x.end - s.end)) <= gamelogs.WRITTEN), None) or next((x for x in units if gamelogs.same_start(s.start, s.end, x)), None)
    if x is None:
        return
    by = gamelogs.ZONE * round((x.start - s.start) / gamelogs.ZONE)
    if min(abs(x.start - s.start), abs(x.end - s.end)) > gamelogs.WRITTEN:
        s.start, s.end, s.wrote_end, s.code_at = s.start + by, s.end + by, s.wrote_end + by, s.code_at + by if s.code_at else 0.0
    elif s.launched and abs(x.start - s.start - by) <= gamelogs.BEFORE + 1:      # the clocks went back while it ran, or the time zone changed: then only the start is off
        s.start += by
    s.launched = s.launched or abs(x.start - s.start) <= gamelogs.BEFORE + 1


def tells_the_card(card: graphics.Stop, ended: list[Session], running: list[Session], gone=gamelogs.unit_gone, told=()) -> bool:
    """Does a game run that this stop of the card can have hit? Then the watcher tells it (Card), but of those that ended well only the first of each start (TOLD: graphics.told). The log of a launcher that died, or that
    writes the end in a new form, has a start without an end forever."""
    for s in running:
        if card.fine and any(where == "game" and s.start <= at < card.at - 1 for at, _, where in told):
            continue
        if s.launched and not s.setup and gamelogs.since_the_pc_started(s.start) and not any(same_game(x, s) and later(x, s) for x in ended) \
                and graphics.touches(card, set() if s.flatpak else s.pids) is not False:
            if s.launcher != "steam" or s.flatpak or not gone(f"app-steam-app{s.app}-*.scope"):
                return True
    return False


def told_lately(path: Path, days: int = 1) -> list[tuple[float, str]]:
    """(when, what) was told in the last day, or in so many: about games that may end so whenever they are closed, a small tool that always ends with an error, a game that crashes on the way out (E-760), and about programs
    (tgos.whyprogram)."""
    for file in filter(None, (_spare(path), path)):
        try:
            rows = [x.split(" ", 1) for x in file.read_text("utf-8").splitlines()]
            return [(float(x[0]), x[1]) for x in rows if 0 <= time.time() - float(x[0]) < days * graphics.DAY]
        except (OSError, ValueError, IndexError):
            continue
    return []


def _spare(path: Path) -> Path | None:
    """Where such a list is kept while the disk is full, in memory until the logout: many programs crash then, and each would be told again and again. While it is there, it holds the other one's lines too."""
    run = os.environ.get("XDG_RUNTIME_DIR", "")
    return Path(run) / "tgos" / path.name if run.startswith("/") else None


def _lately(path: Path) -> list[str]:
    return [what for _, what in told_lately(path)]


def _note(path: Path, what: str) -> None:
    text = "".join(f"{int(at)} {x}\n" for at, x in [*told_lately(path, whyprogram.DAYS), (time.time(), what)][-300:])
    spare, exc = _spare(path), None
    for file in filter(None, (path, spare)):
        new = file.with_name(f".{file.name}.{os.getpid()}")           # two checks can write at the same time
        try:
            file.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            new.write_text(text, "utf-8")
            os.replace(new, file)
            if file == path and spare:
                spare.unlink(missing_ok=True)
            return
        except OSError as e:
            exc = e
            with contextlib.suppress(OSError):
                new.unlink(missing_ok=True)
    print(f"tgos why: not noted, so the next time it is told again: {exc}", file=sys.stderr)


def check_card(m: re.Match, home: Path, entries: list[dict] | None, tell=None, run=gamelogs.run_bounded) -> int:
    """The other two forms of `--check` (tgos.graphics): a graphics card that stopped while a game runs, and one that stopped before this login."""
    show = (tell or _tell_card) if notices_on(home) else lambda *_: None
    if m[4]:
        from .dashboard import sources
        waits = _kept_in(home)

        def then() -> None:
            nonlocal waits
            with contextlib.suppress(OSError):
                if waits and any(waits.iterdir()):
                    start_check(f"waiting-{m[5]}")
            waits = None

        def first(p: Problem, on_sent=None) -> None:
            """This notice stands for each that was left over about the same stop, also for one about a game that lost its window, because the desktop went with the card."""
            at = problems.seconds(p.time)
            for file in list(waits.iterdir())[:1000] if waits.is_dir() else []:
                if (card := _left(file)[2]) and card[0] - 1 <= at <= card[1] + 1:
                    file.unlink(missing_ok=True)
            then()
            show(p, on_sent)
        try:
            return graphics.after_a_login(home, sources.local_boot_id() or "", first, float(m[5]), run)
        finally:
            then()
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


def _body(p: Problem, before: str = "") -> str:
    """What a notice says below its title, after the sentence `before`. What is longer than Plasma shows is cut after a sentence: the report has the whole text."""
    clock_is_right = problems.OLDEST <= problems.seconds(p.time) <= time.time() + problems.AHEAD
    why = ": the clock of this PC is wrong" if not clock_is_right else ": the disk is full" if shutil.disk_usage(Path.home()).free < DISK_FULL else ""
    end = " Click to see more." if p.text_file else f" The report couldn't be saved{why}."
    text, room = before + p.summary, LONGEST_BODY - len(end)
    while len(text) > room:
        text = text[:max(text.rfind(x, 0, len(text) - 1) for x in (". ", "? ", "! ")) + 1] or text[:room - 3] + "..."
    return text + end


def _tell_card(p: Problem, on_sent=None, urgent: bool = True, still=lambda: True, earlier: bool = False, on_seen=None) -> None:
    """The notice about the card. The desktop may just be drawing itself anew, or not be ready after a login, so it is tried for a while, as long as it is `still` news. EARLIER: it was in the session before, so it says when."""
    from .dashboard import notice
    at, since = problems.seconds(p.time), notice.boot_clock()

    def late() -> str:
        now = time.time()                                        # when it is shown: the PC can have slept since
        day = "" if time.localtime(at)[:3] == time.localtime(now)[:3] else "yesterday " if 0 <= now - at < OLD_NEWS else f"on {notice.on_the_clock(at, day_only=True)} "
        own, when = f"That was at {graphics.clock(at)}", f"That was {day}at {graphics.clock(at)}"
        if p.summary.startswith(("That was on ", own)):          # it says so itself
            return _body(replace(p, summary=p.summary.replace(own, when, 1)))
        if not day and f" at {graphics.clock(at)}" in p.summary:                 # "It hit an error at 23:07": today that is enough
            return _body(p)
        return _body(p, f"{when}. ")
    what = notice.LoginNotice(p.title, late() if earlier and at else _body(p), page="problems", on_screen=ON_SCREEN, urgent=urgent, late=late if at else None)
    for attempt in range(notice.TRIES):
        if (attempt and not still()) or notice.show(what, on_open=open_page, on_sent=on_sent, still=still, since=since, on_seen=on_seen):
            return
        if attempt + 1 < notice.TRIES:
            time.sleep(notice.STEP * 2)


def open_page(run=subprocess.run) -> None:
    """The dashboard on the page Problems, as a unit of its own: in the check's unit it would have that unit's limits, and end with it."""
    run(["systemd-run", "--user", "--collect", "--quiet", "--", "/usr/bin/tgos-dashboard", "--page", "problems"], timeout=30, stdin=subprocess.DEVNULL, check=False)


# --- tgos why ---------------------------------------------------------------------------------------------------------------------------------

def add_arguments(p) -> None:
    p.add_argument("game", nargs="*", help="a word of the name of a game, or of a program that crashed (default: what ended last)")
    p.add_argument("--list", action="store_true", help="list the saved reports about games that quit, programs that crashed and crashes of the PC, newest first")
    p.add_argument("--notices", choices=("on", "off"), help="show a notice when a program or a game crashes, and when a game can't start or is closed by a problem of the PC (default: on). The reports are saved either way")
    p.add_argument("--json", action="store_true", help=f"print as JSON (reports in the format {problems.FORMAT})")
    p.add_argument("--games", help="game list (default: the installed data/games/games.yaml)")
    p.add_argument("--home", help="read the logs below this home directory (default: $HOME)")
    p.add_argument("--watch", action="store_true", help="follow the launchers' logs and the system's list of crashes, and look into every game that ends and every program that crashes (tgos-game-watch.service)")
    p.add_argument("--check", metavar="START", help="look into one start of a game, a crash of a program (program-...) or the graphics card (graphics-...), save the report and show a notice (tgos-game-check@.service)")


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


def _program(found, as_json: bool) -> int:
    """`tgos why` about a program that is no game of a launcher that is read."""
    if isinstance(found, str):
        print(json.dumps({"name": None, "started": None, "ended": None, "cause": "part", "source": "recorded", "report": None}, indent=2) if as_json else found)
        return 0
    p, cause = whyprogram.report(found[0], found[1], leaving=found[2])
    if as_json:
        print(json.dumps({"name": found[0][0].name.strip('"'), "started": None, "ended": p.time, "cause": cause, "source": "recorded", "report": p.to_json()}, indent=2, ensure_ascii=False))
    else:
        print(problems.as_text(p), end="")
    return 0


def in_a_line(f: Facts, w: Why) -> str:
    """What `tgos why` says about an end that explain() has no reason for."""
    line = _in_a_line(f, w)
    return its_linux_version(f, line) if only_native(f) else line


def _in_a_line(f: Facts, w: Why) -> str:
    s = f.session
    said = "".join(f" {_wrote(x)}" for x in f.said)
    if g := f.graphics or f.graphics_other:                      # the first: and yet its own log says that it shut down in order
        said += f" At {clock(g.at)} the graphics card {graphics.did(g)}, and {graphics.how(g)}."
    if f.memory:
        said += f" {_full(f.memory)}"
    if w.cause == "stopped":
        memory = (s.exit_code == 137 or s.signal == 9) and not f.memory             # systemd-oomd ends programs too, and the kernel's log doesn't say so (KI-426)
        return f"It was stopped from outside, for example with {'Steam' if s.launcher == 'steam' else 'its launcher'}'s Stop button" + (", or by the system because the memory was full." if memory else ".") + (
            f" One of its processes had crashed on {problems.local_time(problems.utc(f.crashed_before))}." if f.crashed_before else "") + said
    if f.shut:
        left = f" A process that was left over crashed on {problems.local_time(problems.utc(f.crashed_after))}, after the game had closed." if f.crashed_after else ""
        return f"Its own log says that it shut down normally.{left}{said}"
    if f.crashed_before:
        return f"One of its processes had crashed on {problems.local_time(problems.utc(f.crashed_before))}. That can have been a helper that the game doesn't need.{said}"
    if s.clock_moved:
        return "The PC's clock changed while it ran, so there's no telling whether it crashed." + said
    if f.signal is None:
        return " ".join(x for x in (nothing_left(f), f.blind or gamelogs.NOT_READ) if x) + said
    why = "it may have crashed without leaving a record: " if s.proton else ""               # Wine can catch the fault and end in order
    if s.by_system:
        said += f" {BY_SYSTEM}"
    return f"{nothing_left(f)[:-1]}, so it looks like a normal end." + (f" If you didn't close it, {why}{LOOK[0].lower()}{LOOK[1:]}" if why or f.timed and f.lasted <= EARLY else "") + said


# When the newest log of Epic's launcher is in another form than the known ones (gamelogs.unread): also on the page Problems.
UNREAD = ("Epic's launcher writes its log in a new form, and this version of TGOS can't read it. Until an update of TGOS does, a game from Epic's launcher shows up here only if the system recorded a crash.")


# When Steam gives its games' units another name than app-steam-app570-4711.scope: also on the page Problems.
NEW_NAMES = "Steam now names its running games in a way that this version of TGOS doesn't know. Until an update of TGOS does, a game isn't protected when the PC's memory gets full."


def names_mark(home: Path) -> Path:
    return problems.user_dir(home).parent / "steam-names"


def names_are_known(home: Path, known: bool) -> None:
    """Notes it for the page Problems and `tgos why`, and says it in the journal. The note goes when a game comes with the known name again."""
    mark = names_mark(home)
    try:
        if known:
            mark.unlink(missing_ok=True)
        else:
            print("Steam started a game, and no unit named app-steam-app<number>-<number>.scope came with it: tgos-game-memory won't protect its memory.", flush=True)
            mark.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            mark.touch(mode=0o600)
    except OSError as exc:
        print(f"tgos why: that couldn't be noted: {exc}", file=sys.stderr)


def no_end(s: Session, name: str) -> str:
    """A start without an end in the launcher's log."""
    start, launcher = problems.local_time(problems.utc(s.start)), "Steam" if s.launcher == "steam" else "Epic's launcher"
    if _started_before(s):                                       # it cannot be running
        return f"{name} started on {start} and was still open when the PC or {launcher} went off. If the PC crashed, `ujust tgos-why list` shows the report."
    return f"{name} started on {start} and is still running. If it isn't, {launcher} closed before the game did."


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
        print("TGOS now shows a notice when a program or a game crashes, when a game can't start, and when the PC's memory or the graphics card is why it closed." if args.notices == "on" else
              "No more notices about games and other programs. The reports are still saved: ujust tgos-why list")
        return 0
    if args.watch:
        return watch(home)
    if args.check is not None:
        return check(args.check, home, game_entries(args.games) if args.games else None)
    if args.list:
        return _list(home, args.json)
    rc = _what_ended_last(args, home)
    if not args.json and gamelogs.unread(epic_logs(home)):
        print(f"\n{UNREAD}")
    if not args.json and os.path.lexists(names_mark(home)):
        print(f"\n{NEW_NAMES}")
    return rc


def _what_ended_last(args, home: Path) -> int:
    entries, want = game_entries(args.games), " ".join(args.game).strip()
    now = time.time()
    ended, running, lost = ([s for s in x if not want or called(s, want, home, entries)] for x in (*read_logs(home), gamelogs.unwritten(home, now - graphics.DAY, now + 1)))
    s = ended[-1] if ended else None
    if s:
        by_its_unit(s)
    if lost and (s is None or lost[-1].end > (s.end or 0.0)):    # a game that ended, and Steam's log doesn't have it
        s, ended = lost[-1], lost
    still = max((x for x in running if x.launched and (s is None or later(x, s))), key=lambda x: x.start, default=None)
    program = whyprogram.last(home, want, max(s.end or 0.0, s.start) if s else still.start if still else 0.0)      # a crash after that is what is meant
    if program is not None and (not isinstance(program, str) or s is None and still is None):
        return _program(program, args.json)
    if s is None and still is None:
        blind = whyprogram.unseen()
        print((f"There's no closed game and no crashed program called \"{clean(want, 80)}\" here." if want else "TGOS found no closed game, and no program that crashed in the last week.") + (f" {blind}" if blind else "") +
              " A game from another launcher than Steam and Epic's shows up here only if the system recorded a crash: else look for a log in the launcher itself." +
              (" If Steam itself doesn't open, restart the PC. If that doesn't help, reset Steam: run ujust fix-reset-steam. Your games and saves stay, and you sign in again." if clean(want, 80).lower() in ("", "steam") else "") +
              (" For older reports, run: ujust tgos-why list" if problems.read_all(home)[0] else ""))
        return 1
    began = problems.utc(still.start) if still else None
    if s is None:
        if args.json:
            print(json.dumps({"name": identify(still, home, entries)[0].strip('"'), "started": began, "ended": None, "cause": "open", "source": "unknown", "report": None}, indent=2, ensure_ascii=False))
            return 0
        print(no_end(still, identify(still, home, entries)[0]))
        return 0
    f, w, p = look_into(s, home, entries, ended=ended)
    if args.json:
        print(json.dumps({"name": f.name.strip('"'), "started": problems.utc(s.start), "ended": problems.utc(f.shut or s.end or s.start), "cause": w.cause, "source": w.source,
                          "report": p.to_json() if w.title else None, "later_start_without_an_end": began}, indent=2, ensure_ascii=False))
        return 0
    if still:
        print(no_end(still, identify(still, home, entries)[0]) + " The start before that:\n")
    if w.title:
        print(problems.as_text(p), end="")
    else:
        print(f"{f.name} closed{length(f)}, on {problems.local_time(problems.utc(f.shut or s.end or s.start))}. {in_a_line(f, w)}")
    return 0
