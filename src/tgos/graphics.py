"""The graphics card stopped responding: what the kernel's log says about it, and what a player is told (E-580, D-291).

When a card hangs, the kernel's driver notices it, restarts a part of the card or all of it, and writes that into the kernel's log. The desktop usually lives on;
the game loses its picture, and ends or stands still. Without this module TGOS called that an ordinary crash, or said that it does not know why the game ended.

Three places use it:

* `tgos why` and the check after a game's end (tgos.whygame): had the card stopped shortly before the end?
* tgos-game-watch.service, while a game runs: the notice of the desktop about a restarted card is hidden while a program fills the screen, so TGOS shows one of its
  own (`tgos why --check graphics-now-...`).
* the login (`tgos why --check graphics-login-...`): the card had stopped, and the PC was restarted or the desktop ended soon after. Whoever sat in front of a black screen reads here why. Not if the
  whole PC had crashed right after that: the notice about the crash says it (D-251).

Of the PC it reads the journal and nothing else, through `journalctl` with limits on time, bytes and lines (gamelogs.run_bounded). Only the kernel's own records count (_TRANSPORT=kernel): a
program cannot write those. What a record quotes can still come from a program, its name for example, so it is cleaned and stands in quotation marks. TGOS restarts and ends nothing:
a card that was restarted may be fine, and the program that the driver names need not be the one at fault.

The lines are those of the drivers in the image's kernel (7.3.9: amdgpu, i915, xe) and of NVIDIA's open modules 620.85.02, read in their source; older wordings of amdgpu are from
public reports, and so is NVIDIA's number 8; the number 109 stands in the strings of NVIDIA's firmware (evidence/fixes/graphics-hangs/README.md). None was seen on a PC with TGOS."""
from __future__ import annotations

import contextlib
import json
import os
import re
import select
import subprocess
import sys
import time
import uuid
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import gamelogs, problems
from .games import clean
from .problems import Problem, Section

LINES = 2000              # kernel lines that are read at once, the newest first
WOKE = "PM: suspend exit" # the kernel's line when the PC wakes up. The drivers start their cards again before it
PICK = f"amdgpu|i915|xe [0-9a-f]{{4}}:|NVRM|nvidia|Not enough memory for command submission|Killed process|oom-kill:constraint=|{WOKE}"       # ... of these only: a card that hangs can come with thousands of lines about its slot
GAP = 60                  # seconds: lines about one card that come closer than this belong to the same stop
AROUND = 180              # what is read around a stop to know how it went on
DAY = 24 * 3600
WEEK = 7 * DAY            # how far a login looks back, as the notice about a crash of the PC does (notice.CRASH_DAYS)
SOON = 10 * 60            # seconds between a stop and the end of the PC's start (or the next login) in which the two belong together
SEVERAL = 3               # lines about the screen, within GAP, that tell of a screen that stopped (signs_in). One alone comes and goes
CLOSING = 150             # seconds that a shutdown can take: systemd waits 90 for a program that doesn't end
SETTLE = 10               # seconds after a stop before the notice in the game: in public reports a restart of the whole card mostly took up to 7, and a game that ends by itself is told as that
LAST_WORD = 70            # ... and so long while the driver has not written how it ended (D-385): restarts of 14 and 58 seconds were reported too, and "restart the PC" must be right when it comes
KEEP = 100                # times in the file about stops that were told: more than a week of them
UNIT = "graphics-now-{at}-{game}", "graphics-login-{at}"
INSTANCE = re.compile(r"graphics-(?:(now)-([0-9]{1,12})-((?:steam|epic)-[A-Za-z0-9_.]{1,80}-[0-9]{1,12})|(login)-([0-9]{1,12}))")
KEYS = "hold the left Ctrl, left Alt and Delete keys down together for five seconds"
# Browsers and such, by the first word of the name that the driver writes: when only their work was stopped, a game is not touched. Not the desktop's own programs: a game's picture goes
# through those.
NOT_GAMES = ("firefox", "waterfox", "librewolf", "zen", "chrome", "chromium", "brave", "vivaldi", "opera", "msedge", "rdd", "steamwebhelper", "discord", "obs", "ffmpeg", "vlc", "mpv", "spectacle", "code")
DESKTOP = ("kwin", "xwayland", "plasmashell", "gamescope")         # ... and these are the desktop's
VIDEO = re.compile(r"\bring (?:vcn|vce|uvd|jpeg|vpe)", re.I)       # the parts of the card that only play and record video

# What a line means. The first match counts. `begin` opens a stop, `ok` and `lost` say how it ended, `more` belongs to one that is open; `card`: the whole card; `all`: every program's picture is lost;
# `gone`: only a restart helps; `wake`: the card had been asleep, with the PC or alone, and could not be started again; `back`: ... and now it could; `start`: it can't be started, in the words that
# the driver has for a card that never could (_after_a_sleep; KI-563, D-477).
KERNEL = re.compile(r"(?:\[drm[^\]]{0,60}\] )?(amdgpu|i915|xe) ([0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-9a-f]): (?:amdgpu: )?(.*)", re.S)
RULES = {
    "amdgpu": tuple((re.compile(p), w) for p, w in (
        (r"\bring \S{1,40} timeout, but soft recovered", "begin ok"),
        (r"\bring \S{1,40} timeout", "begin"),
        (r"\bGPU reset begin", "begin card"),
        (r"\bdevice lost from bus", "begin lost card gone"),   # nothing answers at the card's place any more, as with NVIDIA's number 79
        (r"\bresume of IP block <[^>]{1,40}> failed|\bamdgpu_device_ip_resume failed", "begin lost card wake"),       # the first also inside a reset, and that can still succeed
        (r"\bring \S{1,40} uses VM inv eng ", "back"),       # at the PC's start too, and after every reset
        (r"\bRing \S{1,40} reset succeeded|\bSuccessful \S{1,40} IP block soft reset", "ok"),
        (r"Guilty job already signaled", "ok itself"),
        (r"\bRing \S{1,40} reset failed|\bFailed \S{1,40} IP block soft reset", "open"),     # the soft reset: cards up to the Radeon RX 500
        (r"\bVRAM is lost due to GPU reset", "more card all"),
        (r"\bGPU reset\(\d+\) succeeded", "ok card"),
        (r"\bGPU reset\(\d+\) failed|\bGPU reset end with ret|\bGPU Recovery Failed", "lost card"),
    )),
    "i915": tuple((re.compile(p), w) for p, w in (
        (r"\bFailed to reset chip|Failed to initialise HW following reset|cancelling all in-flight rendering|device wedged, needs recovery", "begin lost card"),
        (r"\bResetting chip for ", "begin ok card"),
        (r"\bFailed to re-initialize GPU", "begin lost card wake"),
        (r"\bFailed to initialize GPU, declaring it wedged", "start"),
        (r"\bGPU HANG: |context reset due to GPU hang|\bResetting \S{1,20} for ", "begin ok"),
    )),
    "xe": tuple((re.compile(p), w) for p, w in (
        (r"\bdeclared device \S{1,40} as wedged", "begin lost card gone"),
        (r"^(?:\[drm\] )?(?:\*ERROR\* )?(?:Tile\d+: )?GT\d+: reset failed \(|device wedged, needs recovery", "begin lost card"),
        (r"^(?:\[drm\] )?(?:\*ERROR\* )?(?:Tile\d+: )?GT\d+: (?:runtime )?resume failed \(", "begin lost card wake"),
        (r"\bTimedout job: |\bEngine reset: |\bEngine memory CAT error|\bCheck job timeout: ", "begin ok"),
        (r"\bGT\d+: reset started", "begin card"),
        (r"\bGT\d+: reset done", "ok card"),
    )),
}
NVIDIA_FULL = re.compile(r"NVRM: intermapRegisterDmaMapping: Failed to insert new mapping node\b")       # its driver went wrong with the card's memory. That this memory was nearly full is what players report (KI-337)
FULL = re.compile(rf"\bNot enough memory for command submission!|\bFailed to pin framebuffer: (?:-ENOMEM|-12\b)|{NVIDIA_FULL.pattern}")     # amdgpu refuses work: the card's own memory is full. Nothing has stopped (KI-82)
FLIP = re.compile(r"\bflip_done timed out")                       # the driver waited in vain for the screen to show the next picture
DMCUB = re.compile(r"\bDMCUB error")                             # the small processor in an AMD card that runs its screens didn't answer
FAULT = re.compile(r"\bpage fault \(")                           # after it amdgpu names a program in the same words as after a stop, and nothing need have stopped
NAMED = (re.compile(r"^\s*Process (.{0,40}?) pid (\d{1,10}) thread "), re.compile(r"\bin (.{1,40}?) ?\[(\d{1,10})\]\s*$"), re.compile(r"\] (?=\S)(.{1,40}?)\[(\d{1,10})\] context reset due to"))
XID = re.compile(r"NVRM: Xid \((?:PCI:)?([0-9a-fA-F:.]{4,20})\): (\d{1,4}), (?:pid=(\d{1,10}|'?<unknown>'?), name=(.{0,40}?), )?(.*)", re.S)
XID_ONE = (8, 109)                                                # one program's work took too long and was thrown away, and the card goes on
XID_ERROR = (13, 31, 32, 69)                                      # the same after an error in it: the card had not stopped
XID_LOST = (79, 120)                                              # the card fell off the bus, or its firmware crashed
XID_WAITS = (119,)                                                # its firmware did not answer in time: it can come back
NVIDIA_START = re.compile(r"NVRM: GPU ([0-9a-fA-F]{4,8}:[0-9a-fA-F]{2}:[0-9a-fA-F]{2})\.[0-9a-fA-F]: RmInitAdapter failed")
STARTS = "RmInitAdapter failed|Failed to initialize GPU, declaring it wedged"          # the lines `start`
LATER = f"uses VM inv eng |{WOKE}"                                 # what can come hours after a card didn't wake up, and says how it is now
XID_NEEDS = 154                                                   # "GPU recovery action changed from 0x0 (None) to 0x1 (...)"
NVIDIA_FLIP = re.compile(r"\[nvidia-drm\].{0,60}Flip event timeout|nvidia-modeset: ERROR: GPU:\d+: (?:Error while waiting for GPU progress|Idling display engine timed out)")


@dataclass
class Row:
    """One record of the kernel."""
    at: float
    text: str
    boot: str = ""


@dataclass
class Stop:
    """One time that a graphics card stopped responding, from the driver's first line about it to its last."""
    at: float
    last: float                                              # its last line but those about the screen
    driver: str                                              # amdgpu | i915 | xe | nvidia
    device: str                                              # the card's place on the bus: only to keep two cards apart, never shown
    boot: str = ""
    state: str = "open"                                      # recovered | failed | open: no line says how it ended | screen, memory: no stop of the card (signs_in)
    card: bool = False                                       # the whole card was restarted, not only a part
    all: bool = False                                        # ... and what every program had in the card's memory is lost
    video: bool = False                                      # only a part that plays and records video had stopped
    error: bool = False                                      # nothing had stopped: the card reported an error in a program's work, and the driver ended that
    itself: bool = False                                     # the work ended after all, before the driver had restarted the card
    gone: bool = False                                       # the driver said that only a restart helps: no later line of it takes that back
    screen: str = ""                                         # afterwards the driver waited in vain for the screen: its line about that
    named: list[tuple[str, int]] = field(default_factory=list)      # the programs whose work was stopped, by the driver's own lines
    words: list[str] = field(default_factory=list)           # the first line and the last one that says how it ended
    seen: float = 0.0                                        # the last line of any kind
    waking: bool = False                                     # it had been asleep, and the driver couldn't start it again: no program's work had stopped it
    slept: bool = False                                      # ... and the whole PC had slept with it
    lines: list[float] = field(default_factory=list)         # for `screen`: when its lines came, those of one second as one
    begun: float = 0.0                                       # when it stopped for the last time, if it was back in between

    @property
    def fine(self) -> bool:
        """Back at work, by the driver's own lines."""
        return self.state == "recovered" and not self.screen

    @property
    def several(self) -> bool:
        return any(b - a <= GAP for a, b in zip(self.lines, self.lines[SEVERAL - 1:]))

    @property
    def only_error(self) -> bool:
        """The card had not stopped: it reported an error in the work of one program."""
        return self.error and self.fine


# --- reading ------------------------------------------------------------------------------------------------------------------------------------

def can_read(journal: tuple[Path, ...] = (Path("/var/log/journal"), Path("/run/log/journal")), machine: Path = Path("/etc/machine-id")) -> bool:
    """May this account read the system's journal? On TGOS, as on Fedora, administrators may. journalctl itself says nothing about it: it shows less."""
    try:
        name = machine.read_text("ascii").strip()
    except (OSError, ValueError):
        return False
    return any(os.access(j / name / "system.journal", os.R_OK) for j in journal)


def row(line: str | bytes) -> Row | None:
    """A line of `journalctl --output=json`."""
    try:
        data = json.loads(line)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    text, at, boot = data.get("MESSAGE"), data.get("__REALTIME_TIMESTAMP"), data.get("_BOOT_ID")
    if isinstance(text, list) and all(type(n) is int and 0 <= n < 256 for n in text):        # not UTF-8, a name that the kernel cut in the middle of a letter: journalctl gives the bytes as numbers
        text = bytes(text[:gamelogs.MAX_LINE]).decode("utf-8", "replace")
    if not isinstance(text, str) or not isinstance(at, str) or not re.fullmatch(r"[0-9]{1,17}", at):
        return None
    return Row(int(at) / 1e6, text[:gamelogs.MAX_LINE], boot if isinstance(boot, str) and re.fullmatch(r"[0-9a-f]{32}", boot) else "")


def kernel_rows(since: float, until: float, run=gamelogs.run_bounded, notable: bool = False, allowed=None, onwards: bool = False, words: str = PICK, boots: set[str] = frozenset()) -> list[Row] | None:
    """The kernel's records of that time, oldest first; None if they cannot be read. `notable`: without the many that only inform. `onwards`: of more than LINES the first ones, not the last. `words`: which lines. `boots`: only from these starts of the PC."""
    if not (allowed or can_read)():
        return None
    ask = lambda *how: run(["journalctl", "--quiet", "--no-pager", *how, "--output=json", "--output-fields=MESSAGE", f"--since=@{int(since)}", f"--until=@{int(until) + 1}",  # noqa: E731
                            "_TRANSPORT=kernel", *(f"PRIORITY={n}" for n in range(6) if notable), *(f"_BOOT_ID={b}" for b in sorted(boots))])
    try:
        r = ask(*([f"--lines=+{LINES}"] if onwards else ["--reverse", f"--lines={LINES}"]), f"--grep={words}")
        if r.returncode == 1 and not r.stdout:                # with --grep it says 1 if no line matches, and also if it cannot read: without it, only the second
            r = ask("--lines=1")
            return None if r.returncode not in (0, None) else []
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if r.returncode not in (0, None):
        return None
    lines = r.stdout.splitlines()[:LINES]
    found = [x for x in map(row, lines if onwards else reversed(lines)) if x and since - 1 <= x.at <= until + 1]
    if (len(lines) == LINES or r.returncode is None) and not onwards and found:            # None: that was too much to read. A card that is gone can write thousands of lines after the one that says so
        with contextlib.suppress(OSError, ValueError, subprocess.SubprocessError):
            r = ask(f"--lines=+{LINES}", f"--grep={OPENS}")
            found = [x for x in map(row, r.stdout.splitlines()[:LINES]) if x and since - 1 <= x.at < found[0].at] + found
    return found


def meaning(text: str) -> tuple[str, str, set[str]] | None:
    """(driver, card, what the line means) for a line about a card that stopped, else None."""
    if m := KERNEL.match(text):
        if NAMED[0].search(m[3]):                            # first: a program can call itself "reset failed ("
            return m[1], m[2], {"named"}
        for pattern, what in RULES[m[1]]:
            if pattern.search(m[3]):
                return m[1], m[2], set(what.split())
        return (m[1], m[2], {"screen"}) if FLIP.search(m[3]) else (m[1], m[2], {"named"}) if any(p.search(m[3]) for p in NAMED) else None
    if m := XID.match(text):
        n = int(m[2])
        what = ("begin ok" if n in XID_ONE else "begin ok error" if n in XID_ERROR else "begin lost card all gone" if n in XID_LOST else "begin card" if n in XID_WAITS else
                ("begin lost card all gone" if re.search(r"\bto 0x0*[1-9a-fA-F]", m[5]) else "") if n == XID_NEEDS else "")
        return ("nvidia", m[1].lower(), set(what.split())) if what else None
    if m := NVIDIA_START.match(text):
        return "nvidia", m[1].lower(), {"start"}
    return ("nvidia", "", {"screen"}) if NVIDIA_FLIP.search(text) else None


# The words of all lines that say that a card stopped, was lost, or came back, for journalctl.
OPENS = "|".join([*(p.pattern.lstrip("^") for rules in RULES.values() for p, _ in rules), rf"NVRM: Xid \([^)]*\): (?:{'|'.join(map(str, (*XID_ONE, *XID_ERROR, *XID_LOST, *XID_WAITS, XID_NEEDS)))}),", STARTS])


def begins(text: str) -> bool:
    """Does this line say that a card has stopped responding?"""
    what = meaning(text)
    return what is not None and "begin" in what[2]


def _names(text: str) -> tuple[str, int] | None:
    if m := XID.match(text):
        return (gamelogs.quoted(m[4], 40), int(m[3])) if m[3] and m[3].isdigit() and m[4] else None
    m = next((x for p in NAMED if (x := p.search((k := KERNEL.match(text)) and k[3] or ""))), None)
    return (gamelogs.quoted(m[1], 40), int(m[2])) if m and m[1].strip() else None


def _words(text: str) -> str:
    """The driver's line without the card's address and without a program's name: whether that may be told, seen() and at_the_login() decide."""
    m = KERNEL.match(text)
    if m is None:                                            # NVIDIA's. The kernel gives a program's name 15 characters, and one of them can be a comma
        return gamelogs.quoted(re.sub(r"\bname=(?!<unknown>)(.{1,15}(?=, )|[^,]+)", "name=...", text, count=1))
    a, b = next((x.span(1) for p in NAMED if (x := p.search(m[3]))), (0, 0))
    return gamelogs.quoted(f"{m[3][:a]}...{m[3][b:]}" if b else m[3])


def _after_a_sleep(rows: list[Row], run, allowed) -> set[tuple[str, float]]:
    """(start of the PC, when) of the lines `start` in these records that tell of a card that was lost while the PC slept. A driver has the same words for a card that never worked: so it's one only if the first such line
    of that whole start came with a wake-up. And one try of NVIDIA's driver can fail and the next one work: there the second one counts, and what comes after it."""
    boots = {x.boot for x in rows if re.search(STARTS, x.text)}
    if boots and run:
        rows = kernel_rows(0, rows[-1].at, run, allowed=allowed, onwards=True, words=f"{STARTS}|{WOKE}", boots=boots) or []
    woke, first, before, out = [x for x in rows if x.text.startswith(WOKE)], {}, {}, set()
    for x in rows if boots else ():
        if (what := meaning(x.text)) and "start" in what[2]:
            card = x.boot, what[1]
            began = first.setdefault(card, x.at)
            if any(w.boot == x.boot and w.at - GAP <= began <= w.at + AROUND for w in woke) and (what[0] != "nvidia" or x.at - before.get(card, 0) <= AROUND):
                out.add((x.boot, x.at))
            before[card] = x.at
    return out


def stops_in(rows: list[Row], run=None, allowed=None) -> list[Stop]:
    """The stops of a card in these records, oldest first. A line that belongs to a stop but has none before it (its beginning was cut off) opens none. RUN: to look up what these records don't show (_after_a_sleep)."""
    out, asleep, woke = [], _after_a_sleep(rows, run, allowed), [x for x in rows if x.text.startswith(WOKE)]
    fault = {}                                               # by card: was its last line one about a page fault?
    for x in rows:
        for s in out if x.text.startswith(WOKE) else ():     # the PC has slept once more: whether the card came back this time only amdgpu writes (`back`), and another failure has lines of its own
            if s.waking and s.state == "failed" and not s.gone and s.boot == x.boot and x.at - s.seen > GAP:
                s.state = "open"
        found = meaning(x.text)
        if m := KERNEL.match(x.text):
            after_a_fault, fault[m[2]] = fault.get(m[2]), bool(FAULT.search(m[3]))
            if after_a_fault and found and found[2] == {"named"}:
                continue
        if found is None:
            continue
        driver, device, what = found
        mine = next((s for s in reversed(out) if (s.driver, s.boot) == (driver, x.boot) and (s.device == device or not device) and x.at - s.seen <= GAP), None)
        if "wake" in what and mine and mine.state == "open" and not mine.waking:
            what = {"more", "card"}                          # a restart of the card that has not ended: the driver can try once more, and says how it ended
        if "start" in what:
            if (x.boot, x.at) not in asleep and (mine is None or mine.state == "recovered"):
                continue
            what = {"begin", "lost", "card", "wake"} if (x.boot, x.at) in asleep else {"lost", "card"}         # the second: it had stopped, and now it can't be started
        if "back" in what:                                   # after the next sleep too, hours later
            mine = next((s for s in reversed(out) if (s.driver, s.device, s.boot) == (driver, device, x.boot)), None)
            if mine is None or mine.gone or mine.state == "recovered" or not mine.waking and x.at - mine.seen <= GAP:      # the last: inside a restart of the card, which can still fail
                continue
            what = {"ok", "card"}
        if mine is None:
            if "begin" not in what and not {"lost", "card"} <= what:
                continue
            mine = Stop(x.at, x.at, driver, device, x.boot, video=True, error=True, words=[_words(x.text)], seen=x.at, waking="wake" in what,
                        slept="wake" in what and ((x.boot, x.at) in asleep or any(w.boot == x.boot and abs(w.at - x.at) <= GAP for w in woke)))
            out.append(mine)
        mine.seen = x.at
        if "screen" in what:
            mine.screen = _words(x.text)
            continue
        mine.last = x.at
        if (who := _names(x.text)) and who not in mine.named and len(mine.named) < 5:
            mine.named.append(who)
        if what & {"begin", "ok", "lost", "open"}:
            if "begin" in what and (not mine.begun or mine.state == "recovered"):
                mine.begun = x.at                            # the first, or one after the card was back: the driver begins with a part of the card, then with all of it, and that is one stop
            mine.gone |= "gone" in what
            mine.state = "failed" if "lost" in what or mine.gone else "recovered" if "ok" in what else "open"
            if mine.state != "failed" and ("begin" in what or {"ok", "card"} <= what):
                mine.screen = ""                             # it was tried again, or the wait was over before the card was back
            mine.itself = "itself" in what or (mine.itself and "begin" not in what)
            mine.error &= "error" in what
            if x.at > mine.at or "begin" not in what:
                mine.words = [mine.words[0], *([w] if (w := _words(x.text)) != mine.words[0] else [])]
        mine.video &= "card" not in what and ("begin" not in what or bool(VIDEO.search(x.text)))
        mine.card |= "card" in what
        mine.all |= "all" in what
    return out


def signs_in(rows: list[Row], real: list[Stop]) -> list[Stop]:
    """What a driver wrote without a stop of the card, by its `state`, oldest first. `screen`: it waited in vain for the next picture to be shown (DMCUB doesn't say that, so it only adds to it). `memory`: NVIDIA_FULL. REAL: the
    stops of a card in these records (stops_in), which explain such lines. No line says that all is well again, and one alone is nothing: what they count for depends on what came after them (after_a_login, whygame.stopped_card)."""
    out: list[Stop] = []
    for x in rows:
        k = KERNEL.match(x.text)
        found = (k[1], k[2], {"screen"}) if k and DMCUB.search(k[3]) else ("nvidia", "", {"memory"}) if NVIDIA_FULL.search(x.text) else meaning(x.text)
        if not found or not found[2] <= {"screen", "memory"} or any((s.driver, s.boot) == (found[0], x.boot) and s.at - GAP <= x.at and (s.state == "failed" or x.at <= s.seen + SOON) for s in real):
            continue
        (kind,) = found[2]
        s = next((s for s in reversed(out) if (s.driver, s.device, s.boot, s.state) == (*found[:2], x.boot, kind) and x.at - s.seen <= GAP), None)
        counts = not (k and DMCUB.search(k[3]))
        if s is None:
            if not counts:
                continue
            s = Stop(x.at, x.at, *found[:2], x.boot, kind, words=[_words(x.text)])
            out.append(s)
        if counts and (not s.lines or x.at - s.lines[-1] >= 1):
            s.lines.append(x.at)
        s.last = s.seen = x.at
        s.words = [s.words[0], *([w] if (w := _words(x.text)) != s.words[0] else [])]
    return out


def stops(since: float, until: float, run=gamelogs.run_bounded, allowed=None, onwards: bool = False) -> list[Stop] | None:
    found = kernel_rows(since, until, run, allowed=allowed, onwards=onwards)
    return None if found is None else stops_in(found, run, allowed)


def is_back(at: float, run=gamelogs.run_bounded, allowed=None) -> bool:
    """Has the card that stopped at that time come back since, by its driver's own lines?"""
    rows = [*(kernel_rows(at - GAP, at + AROUND, run, allowed=allowed, onwards=True) or []), *(kernel_rows(at + AROUND, time.time(), run, allowed=allowed, onwards=True, words=LATER) or [])]
    mine = [s for s in stops_in(rows, run, allowed) if abs(s.at - at) <= 1]
    return bool(mine) and all(s.state == "recovered" for s in mine)


def beside_a_game(comm: str) -> bool:
    """Is that a program that people have open beside a game, by the name that the kernel gives: a browser, one of Firefox's tabs, a chat, the desktop itself?"""
    return re.split(r"[-_. ]", comm.lower())[0] in (*NOT_GAMES, *DESKTOP, "isolated", "web", "webextensions", "privileged")


def touches(s: Stop, pids: set[int]) -> bool | None:
    """Did this stop take the picture of the game with these processes? None: it may have. Steam lists every process of a game: where that list is known, a program that is neither in it nor
    the desktop's is another one, a 3D program for example. (i915 names a thread, and its number is in no list.)"""
    if s.all or not s.fine or any(pid in pids for _, pid in s.named):
        return True
    if s.video:
        return False
    listed = 0 < len(pids) < gamelogs.MAX_PIDS and s.driver != "i915"
    first = [re.split(r"[-_. ]", name.lower())[0] for name, _ in s.named]
    others = first and all(x in NOT_GAMES or (listed and x not in DESKTOP) for x in first)
    return False if others and not s.card else None          # with the whole card, every program can lose its picture, whoever is named


class NewLines:
    """The kernel's records as they come, while a game runs. journalctl waits for them, so nothing is read again and again. ARGV and PARSE: for other records (whyprogram.Programs)."""

    ARGV = ("journalctl", "--quiet", "--no-pager", "--follow", "--lines=0", "--output=json", "--output-fields=MESSAGE", "_TRANSPORT=kernel")
    MOST = 256 * 1024                                        # bytes at one look; more are read at the next
    LONG = 600                                               # seconds: a journalctl that ran for so long is started again as often as the first one

    def __init__(self, popen=subprocess.Popen, allowed=None, argv: tuple[str, ...] = (), parse=row):
        self.popen, self.allowed, self.p, self.rest, self.left = popen, allowed, None, b"", 3
        self.argv, self.parse, self.began = argv or self.ARGV, parse, 0.0

    def close(self) -> None:
        if self.p is not None:
            self.p.kill()
            self.p.wait()
            self.p.stdout.close()
        self.p, self.rest = None, b""

    def rows(self) -> list[Row]:
        if self.p is None:
            if self.left <= 0 and time.monotonic() - self.began > self.LONG:       # after that it's tried once in a while: the disk may have been full, and nobody else listens
                self.left = 1
            if self.left <= 0 or not (self.allowed or can_read)():
                return []
            self.began = time.monotonic()
            try:
                self.p = self.popen(list(self.argv), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            except OSError:
                self.left = 0
                return []
            os.set_blocking(self.p.stdout.fileno(), False)
        got = b""
        while len(got) < self.MOST and select.select([self.p.stdout], [], [], 0.05)[0]:      # the pipe holds less than there may be, and journalctl fills it again
            try:
                data = os.read(self.p.stdout.fileno(), 1 << 16)
            except BlockingIOError:
                break
            if not data:                                     # it ended by itself: it is started again a few times, and then only every LONG seconds
                self.left = 2 if time.monotonic() - self.began > self.LONG else self.left - 1
                self.close()
                break
            got += data
        *whole, self.rest = (self.rest + got).split(b"\n")
        self.rest = self.rest[-4 * gamelogs.MAX_LINE:]
        return [x for x in map(self.parse, whole) if x]


# --- what a player is told -----------------------------------------------------------------------------------------------------------------------

def did(s: Stop, had: bool = False) -> str:
    """What happened to the card. `had`: before something else."""
    if s.state == "screen":
        return f"{'had ' if had else ''}stopped updating the screen"
    if s.waking and not s.fine:
        return "hadn't woken up" if had else "didn't wake up with the PC" if s.slept else "didn't wake up"
    return f"{'had ' if had else ''}{'reported an error' if s.only_error else 'stopped responding'}"


def how(s: Stop) -> str:
    """What the driver did about it: goes on after "stopped responding, and "."""
    if s.state == "screen":
        return "the driver waited for it in vain"
    if s.gone:
        return "only a restart of the PC brings it back"
    if s.state == "failed":
        return "the driver couldn't restart it"
    if s.itself and s.fine:
        return "it went on by itself before the driver had restarted it"
    if s.state == "open":
        return "there's no sign that it came back"
    done = ("the driver ended the work of the program that had failed" if s.driver == "nvidia" else      # its lines about one program say no more than that
            f"the driver restarted {'it' if s.card else 'the part of it that had stopped'}")
    return f"{done}, but the screen didn't respond after that" if s.screen else done


def effect(s: Stop) -> str:
    if s.state == "screen":
        return "The picture can stand still or stay black then, even though the programs go on."
    if s.itself and s.fine:
        return "A program can have lost its picture before that, and most games close or freeze then."
    who = ("Every open program loses its picture then" if s.all else "Every open program can lose its picture then" if not s.fine else
           f"The program whose work was stopped loses its picture then{', other programs can too' if s.card else ''}")
    return f"{who}, and most games close or freeze."


def seen(s: Stop, of_game: bool = False) -> list[str]:
    """The driver's own words, and whom it names."""
    t = time.strftime("%H:%M:%S", time.localtime(s.at))
    out = [f"At {t} the graphics driver ({s.driver}) wrote: \"{s.words[0]}\"."]
    if len(s.words) > 1:
        out.append(f"Its last line about it: \"{s.words[1]}\".")
    if s.screen:
        out.append(f"After that, about the screen: \"{s.screen}\".")
    if s.named:
        names = list(dict.fromkeys(n for n, _ in s.named))
        out.append(f"It named the program whose work it stopped: {', '.join(chr(34) + n + chr(34) for n in names)}.{' That was the game.' if of_game else ''} "
                   "That's no proof of a fault in it: the game, the driver or the card itself can be the cause.")
    return out


AFTER_THAT = "This can happen once in a while on any system, and you don't need to fix anything."
AGAIN = ("If it keeps happening: turn off ray tracing and frame generation in the game, undo any overclock or undervolt, and check that the card doesn't run hot. A memory profile (XMP or EXPO) can be the "
         "cause too. You can turn it off in the BIOS settings. If this PC also has Windows, get its BitLocker recovery key first (usually at https://aka.ms/myrecoverykey): Windows may ask for it "
         "afterwards. If TGOS's disk is encrypted, have its passphrase ready too. Then restart the PC and keep tapping Del or F2 as soon as it starts. Some PCs use a different key: check the manual.")
SCREEN = ("If it keeps happening, open System Settings and go to Display & Monitor: choose a lower refresh rate, and turn HDR off if it's on. If that doesn't help, try another cable and another port of the "
          "graphics card.")
NEARLY_FULL = "Before you play again, close programs that draw a lot, web browsers first. If it happens again, turn down the texture quality in the game's settings."
AFTER_AN_UPDATE = "If it began with an update of TGOS, the Updates page of the TGOS Security Dashboard says whether this PC can go back."
ONCE = f"{KEYS}, once, and wait two minutes: the PC should close everything and restart."      # not twice: the second press restarts at once (D-290)
OR_ELSE = "Pressed again, the keys restart it at once, and what's not saved is lost. If they do nothing, hold the power button."
RESTART = f"Restart the PC before you play again. If the screen stays black, {ONCE} {OR_ELSE}"
STUCK = "If it doesn't close, press Stop in Steam, or say yes if the system asks whether to end it. The same goes for any other program that froze or closed."


def again(s: Stop) -> str:
    return SCREEN if s.state == "screen" else "If it keeps happening, shut the PC down instead of letting it sleep." if s.waking and s.slept else AGAIN


def advice(s: Stop) -> list[str]:
    return [*([] if s.fine else [RESTART]), again(s), AFTER_AN_UPDATE]


def clock(at: float) -> str:
    return time.strftime("%H:%M", time.localtime(at))


def _report(s: Stop, title: str, summary: str, what: list[str], todo: list[str], boot: str = "", more: list[str] = ()) -> Problem:
    """`boot`: the start of the PC in which the advice still helps. In a later one the page Problems says that it's over (D-385)."""
    sections = [Section("What happened", what), Section("What you can do", todo), Section("Details", [*seen(s), *more])]
    return Problem("graphics", problems.make_id("graphics", s.at), problems.utc(s.at), clean(title, problems.MAX_TITLE), clean(summary, problems.MAX_SUMMARY),
                   [Section(x.heading, [clean(line, problems.MAX_LINE) for line in x.lines]) for x in sections], str(uuid.UUID(boot)) if boot else "")


def in_the_game(s: Stop, name: str) -> Problem:
    """The card stopped while a game ran, and the game has not ended. `name`: empty where nothing says that it was this game's picture."""
    when, game = f"at {clock(s.at)}" + (f", while {name} was running" if name else ""), name or "the game"
    if not s.fine:
        say, todo = f"That was {when}, and {how(s)}. Save what you can, and restart the PC.", ["Save what you can in other programs."]
    elif s.all:                                              # what was in the card's memory is lost: Steam and the game have usually ended then (KI-335)
        say, todo = (f"That was {when}. The driver restarted the card, but open programs lost their picture. If the game or Steam is gone, just start it again. If it's frozen, close it with Alt+F4 first.",
                     [f"If {game} or Steam is gone, start it again. If it's frozen, close it with Alt+F4 first. {STUCK}", AFTER_THAT])
    else:
        say, todo = (f"That was {when}, and {how(s)}. If the game is frozen, close it with Alt+F4 and start it again. Otherwise just keep playing.",
                     [f"If {game} is frozen, close it with Alt+F4 and start it again. {STUCK}", AFTER_THAT])
    return _report(s, f"The graphics card {did(s)}", say, [f"The graphics card {did(s)} {when}, and {how(s)}. {effect(s)}"], [*todo, *advice(s)], s.boot)


def at_the_login(s: Stop, same_start: bool, after: float = 0.0) -> Problem:
    """The card stopped, and soon after that the desktop (`same_start`) or the PC's whole start had ended: so many seconds AFTER its last line about the card. The program that the driver named is left out (D-378)."""
    from .dashboard.notice import on_the_clock
    if s.state == "memory":
        return _report(s, "The graphics driver had an error before the PC stopped",
                       f"That was on {on_the_clock(s.at)}. Players report it when the card's memory is nearly full, and the picture can freeze then. Turn down the texture quality in the game's settings, so that some of that memory stays free.",
                       [f"On {on_the_clock(s.at)} the graphics driver had an error with the card's memory. Soon after that the PC stopped without being shut down."],
                       [NEARLY_FULL, f"If the picture freezes, {ONCE} {OR_ELSE}", AFTER_AN_UPDATE])
    more = ["The driver named the program whose work it stopped. Its name isn't shown here, because the program can have been another person's."] if s.named else []
    s = replace(s, named=[])
    if same_start:
        return _report(s, f"The graphics card {did(s)}{'' if s.waking else ' before this login'}", f"That was {'at ' + clock(s.at) if after <= SOON else 'on ' + on_the_clock(s.at)}, and {how(s)}. " + (
            "That can be why the desktop closed. It's working again, so just open your programs again." if s.fine else "Restart the PC before you play."),
                       [f"{'At ' + clock(s.at) if after <= SOON else 'On ' + on_the_clock(s.at)} the graphics card {did(s)}, and {how(s)}. {effect(s)}",
                        "The desktop needs the card too. If it can't go on after that, it ends, and the login screen comes back."], [*([AFTER_THAT] if s.fine else []), *advice(s)], s.boot, more)
    return _report(s, f"The graphics card {did(s)}{'' if s.waking else ' before the PC was restarted'}",
                   f"That was on {on_the_clock(s.at)}. The restart gave the card a fresh start, so just play on. If the screen ever stays black, {KEYS}, once. The PC should restart within two minutes.",
                   [f"On {on_the_clock(s.at)} the graphics card {did(s)}, and {how(s)}. "
                    f"{'Soon' if after <= SOON else f'{after / 60:.0f} minutes' if after < 2 * 3600 else f'About {after / 3600:.0f} hours'} after that the PC was restarted or switched off.",
                    "After a stop like that, the screen can stay black even though the rest of the PC still works. The next start begins from scratch, for the card too."],
                   [f"If the screen ever stays black, {ONCE} {OR_ELSE}", again(s), AFTER_AN_UPDATE], more=more)


# --- which stops were told ----------------------------------------------------------------------------------------------------------------------------

def told_path(home: Path) -> Path:
    return problems.user_dir(home).parent / "graphics-told"


def told(home: Path) -> list[tuple[float, float, str]]:
    """(when, its last line then, where: "game", "login" or "program") of the stops that a notice was about. One about a program that crashed with the card doesn't stand for the game that went too."""
    try:
        rows = [x.split() for x in told_path(home).read_text("ascii", "replace")[-4096:].splitlines()]
    except OSError:
        return []
    return [(float(r[0]), float(r[1]), r[2]) for r in rows if len(r) == 3 and all(re.fullmatch(r"[0-9]{1,12}", x) for x in r[:2]) and r[2] in ("game", "login", "program")]


def was_told(home: Path, s: Stop, where: tuple[str, ...] = ("game", "login")) -> bool:
    """Not if the card stopped once more after that, also when the two are so close that they count as one."""
    return any(w in where and s.at - 1 <= at <= s.last + 1 and s.begun < last + 1 for at, last, w in told(home))


def note(home: Path, s: Stop | tuple[float, float], where: str) -> None:
    at, last = s if isinstance(s, tuple) else (s.at, s.last)
    path = told_path(home)
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        new = path.with_name(".graphics-told.new")
        new.write_text("".join(f"{int(at)} {int(last)} {w}\n" for at, last, w in [*told(home), (at, last, where)][-KEEP:]), "ascii")
        os.replace(new, path)
    except OSError as exc:
        print(f"tgos why: not noted, so it can be told twice ({exc})", file=sys.stderr)


def save(p: Problem, home: Path) -> None:
    print(problems.as_text(p), flush=True)                   # the user's journal keeps it too; at once, because the notice waits for a click and a restart ends this program
    try:
        problems.save(p, problems.user_dir(home), sync=True)     # the PC may be switched off any moment now
    except (OSError, ValueError) as exc:
        print(f"tgos why: the report couldn't be saved: {exc}", file=sys.stderr)


def after_a_login(home: Path, boot: str, tell, now: float | None = None, run=gamelogs.run_bounded, allowed=None) -> int:
    """`tgos why --check graphics-login-...`, once per login: had the card stopped, and had the desktop or the PC's start ended soon after? The newest one of the last week is told.
    TELL gets the report, what to call once the notice is on the screen, and when the driver's last line about it came."""
    now, here = time.time() if now is None else now, boot.replace("-", "")
    ask = lambda back: kernel_rows(now - back, now, run, notable=True, allowed=allowed)  # noqa: E731
    rows = ask(WEEK)
    rows = (ask(DAY) if rows is None else rows) or []        # where a week takes longer to read than run_bounded() waits, the last day
    found = stops_in(rows, run, allowed)
    ends = {here: now}                                       # when each start of the PC ended
    last = {(s.boot, s.device): s.at for s in found}         # ... and when each card had stopped for the last time in it

    def stayed_away(s: Stop) -> bool:
        """Then the PC can have been left alone with it for hours (KI-563): the driver said that only a restart helps, or that it couldn't restart the card, and after its last line about the card nobody logged in, started
        a program or restarted from the menu. The second can come from a card that works on (evidence/fixes/graphics-hangs/README.md)."""
        return s.gone or s.state == "failed" and s.boot != here and s.at + GAP >= last[s.boot, s.device] and not _in_use(s.boot, s.last + 1, ends[s.boot], run)

    def whole(rough: Stop) -> Stop:
        """With the lines that only inform. Of a card that didn't wake up also those hours later: it can have come back after the next sleep."""
        rows = kernel_rows(rough.at - GAP, min(now, rough.seen + AROUND), run, allowed=allowed, onwards=True) or []           # GAP: had the PC just woken up?
        if rough.waking and rows:
            rows += kernel_rows(rough.seen + AROUND, ends[rough.boot], run, allowed=allowed, onwards=True, words=LATER, boots={rough.boot}) or []
        return next((x for x in stops_in(rows, run, allowed)
                     if (x.boot, x.driver, x.device) == (rough.boot, rough.driver, rough.device) and abs(x.at - rough.at) <= GAP), rough)

    def froze(s: Stop) -> bool:
        """Only the screen had stopped, by several lines, or by one right before that start ended without a shutdown (KI-563). Not if the desktop was closing already, which can write such a line too, or if somebody still used
        it. One line alone before a shutdown says nothing: the three keys (KEYS) start /sbin/reboot, and that asks logind just as TGOS's own button does, so the journal can't tell a blind restart from an ordinary one."""
        if s.state == "memory":                              # by itself it's no proof that anything froze: only right before a start ended without a shutdown
            return ends[s.boot] - s.seen <= AROUND and _without_a_shutdown(ends[s.boot])
        near = ends[s.boot] - s.at <= SOON if s.several else ends[s.boot] - s.at <= AROUND and _without_a_shutdown(ends[s.boot])
        return near and s.boot != here and not _closing(s.boot, s.at, run) and not _in_use(s.boot, s.at + 1, ends[s.boot], run)

    for rough in sorted([*found, *signs_in(rows, found)], key=lambda s: s.at + AROUND * (s.state == "memory"), reverse=True):      # an error with the memory explains a screen that stopped after it
        if was_told(home, rough, ("login",)):
            break                                            # what is older belongs to a login that had its message. Asked first: later the journal, or the list of reports, can give another answer about this one
        if rough.boot not in ends:
            ends[rough.boot] = _end_of(rough.boot, run)
        end = ends[rough.boot]
        sign = rough.state in ("screen", "memory")
        if end is None or not (froze(rough) if sign else end - rough.seen <= SOON + AROUND or stayed_away(rough)):       # the PC was used for longer after that: no need to read on, a week can hold many
            continue
        s = rough if sign else whole(rough)
        if s.fine:                                           # with two cards: the one that did not come back
            s = next((x for o in found if o is not rough and o.boot == rough.boot and abs(o.at - rough.at) <= GAP and not (x := whole(o)).fine), s)
        if s.fine and (s.error or s.waking or touches(s, set()) is False):       # a video, one program's work, a card that the next try woke up: no screen stayed black because of that. Not every stop that was repaired: the log can say so, and the screen stays black
            continue
        if was_told(home, s, ("login",)):
            break
        same = s.boot == here                                # of a card or a screen that had stopped for good, nobody may have seen the notice in the game: then the next start of the PC tells it once more
        if (was_told(home, s, ("game", "login", "program")) and (s.fine or same)) or end - s.seen > SOON and not stayed_away(s):
            continue
        p = at_the_login(s, same, end - s.last)
        save(p, home)
        from .dashboard import notice
        if any(c["notice"] and (c["panic"] or c["reason"] in (*notice.FAULTS, *notice.RESTARTED)) and s.at - 1 <= c["when"] <= s.seen + SOON for c in notice.crashes()):
            note(home, s, "login")                           # then the whole PC crashed, or its hardware gave up: that has its own notice, and "just play on" is wrong there
        else:
            tell(p, lambda: note(home, s, "login"), s.last)
        return 0
    print("No stop of the graphics card that wasn't told.")
    return 0


def _in_use(boot: str, since: float, until: float, run) -> bool:
    """Did somebody log in, start a program or restart the PC from the menu in that time? Then there was a picture. Not what the desktop starts by itself. Yes too if the journal gives no answer: then nothing is told."""
    try:
        r = run(["journalctl", "--quiet", "--no-pager", "--reverse", "--lines=1", "--output=json", "--output-fields=MESSAGE", f"--since=@{int(since)}", f"--until=@{int(until) + 1}", f"_BOOT_ID={boot}",
                 gamelogs.UNIT_STARTED, r"--grep=^Started app-(?!.*@autostart)|^Started dbus-.*org\.kde\.Shutdown|^Reached target graphical-session\.target"])
    except (OSError, ValueError, subprocess.SubprocessError):
        return True
    return bool(r.stdout.strip()) or r.returncode not in (0, 1)


def _without_a_shutdown(end: float) -> bool:
    """Did the start of the PC that ended at that time stop without a shutdown, by tgos-crash-report's word? After a crash that has a notice of its own it writes another report."""
    return any(p.id.startswith("unclean-end-") and abs(problems.seconds(p.time) - end) <= GAP for p in problems.read_folder(problems.SYSTEM_DIR, 0, by_root=True)[0])


def _closing(boot: str, at: float, run) -> bool:
    """Was the desktop, the login screen or the whole PC being shut down at that moment, or had somebody just asked for that in the menu? The last word of the CLOSING seconds before it counts: the login screen ends when a
    desktop begins. Yes too without an answer."""
    try:
        r = run(["journalctl", "--quiet", "--no-pager", "--reverse", "--lines=1", "--output=json", "--output-fields=MESSAGE", f"--since=@{int(at - CLOSING)}", f"--until=@{int(at) + 1}", f"_BOOT_ID={boot}",
                 gamelogs.UNIT_STARTED, gamelogs.UNIT_STOPPING, gamelogs.UNIT_STOPPED,
                 r"--grep=^(?:Stopping|Stopped|Stopped target|Reached target) (?:graphical(?:-session)?\.target|plasma-(?:login-)?kwin_wayland\.service)|^Started dbus-.*org\.kde\.Shutdown"])
        said = [x.text for x in map(row, r.stdout.splitlines()[:1]) if x]
    except (OSError, ValueError, subprocess.SubprocessError):
        return True
    return r.returncode not in (0, 1) or any(x.startswith(("Stop", "Started")) for x in said)


def _end_of(boot: str, run) -> float | None:
    """When the last record of that start of the PC was written."""
    if not boot:
        return None
    try:
        r = run(["journalctl", "--quiet", "--no-pager", f"--boot={boot}", "--lines=1", "--output=json", "--output-fields=MESSAGE"])
        data = json.loads(r.stdout.splitlines()[0])
        return int(data["__REALTIME_TIMESTAMP"]) / 1e6
    except (OSError, ValueError, KeyError, IndexError, TypeError, RecursionError, subprocess.SubprocessError):
        return None
