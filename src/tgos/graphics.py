"""The graphics card stopped answering: what the kernel's log says about it, and what a player is told (E-580, D-291).

When a card hangs, the kernel's driver notices it, restarts a part of the card or all of it, and writes that into the kernel's log. The desktop usually lives on;
the game loses its picture, and ends or stands still. Without this module TGOS called that an ordinary crash, or said that it does not know why the game ended.

Three places use it:

* `tgos why` and the check after a game's end (tgos.whygame): had the card stopped shortly before the end?
* tgos-game-watch.service, while a game runs: the notice of the desktop about a restarted card is hidden while a program fills the screen, so TGOS shows one of its
  own (`tgos why --check graphics-now-...`).
* the login (`tgos why --check graphics-login-...`): the card had stopped, and the PC was restarted or the desktop ended soon after. Whoever sat in front of a black screen reads here why.

It reads the journal and nothing else, through `journalctl` with limits on time, bytes and lines (gamelogs.run_bounded). Only the kernel's own records count (_TRANSPORT=kernel): a
program cannot write those. What a record quotes can still come from a program, its name for example, so it is cleaned and stands in quotation marks. TGOS restarts and ends nothing:
a card that was restarted may be fine, and the program that the driver names need not be the one at fault.

The lines are those of the drivers in the image's kernel (7.3.9: amdgpu, i915, xe) and of NVIDIA's open modules 620.85.02, read in their source; older wordings of amdgpu are from
public reports (evidence/fixes/graphics-hangs/README.md). None was seen on a PC with TGOS."""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import gamelogs, problems
from .games import clean
from .problems import Problem, Section

LINES = 2000              # kernel lines that are read at once, the newest first
GAP = 60                  # seconds: lines about one card that come closer than this belong to the same stop
AROUND = 180              # what is read around a stop to know how it went on
DAY = 24 * 3600           # how far a login looks back
SOON = 10 * 60            # seconds between a stop and the end of the PC's start (or the next login) in which the two belong together
SETTLE = 10               # seconds after a stop before the notice in the game: a restart of the whole card takes 5 to 15, and a game that ends by itself is told as that
KEEP = 20                 # times in the file about stops that were told
SAME = 120                # seconds: a time in that file within this is the same stop
UNIT = "graphics-now-{at}-{game}", "graphics-login-{at}"
INSTANCE = re.compile(r"graphics-(?:(now)-([0-9]{1,12})-((?:steam|epic)-[A-Za-z0-9_.]{1,80}-[0-9]{1,12})|(login)-([0-9]{1,12}))")
KEYS = "hold the left Ctrl key, the left Alt key and the Delete key down together for five seconds"
# Browsers and such, by the first word of the name that the driver writes: when only their work was stopped, a game is not touched. Not the desktop's own programs: a game's picture goes
# through those.
NOT_GAMES = ("firefox", "waterfox", "librewolf", "zen", "chrome", "chromium", "brave", "vivaldi", "opera", "msedge", "rdd", "steamwebhelper", "discord", "obs", "ffmpeg", "vlc", "mpv", "spectacle", "code")
VIDEO = re.compile(r"\bring (?:vcn|vce|uvd|jpeg|vpe)", re.I)       # the parts of the card that only play and record video

# What a line means. The first match counts. `begin` opens a stop, `ok` and `lost` say how it ended, `more` belongs to one that is open; `card`: the whole card; `all`: every program's picture is lost.
KERNEL = re.compile(r"(?:\[drm[^\]]{0,60}\] )?(amdgpu|i915|xe) ([0-9a-f]{4}:[0-9a-f]{2}:[0-9a-f]{2}\.[0-9a-f]): (?:amdgpu: )?(.*)", re.S)
RULES = {
    "amdgpu": tuple((re.compile(p), w) for p, w in (
        (r"\bring \S{1,40} timeout, but soft recovered", "begin ok"),
        (r"\bring \S{1,40} timeout", "begin"),
        (r"\bGPU reset begin", "begin card"),
        (r"\bdevice lost from bus", "begin lost card"),
        (r"\bRing \S{1,40} reset succeeded|Guilty job already signaled", "ok"),
        (r"\bRing \S{1,40} reset failed", "open"),
        (r"\bVRAM is lost due to GPU reset", "more card all"),
        (r"\bGPU reset\(\d+\) succeeded", "ok card"),
        (r"\bGPU reset\(\d+\) failed|\bGPU reset end with ret|\bGPU Recovery Failed", "lost card"),
    )),
    "i915": tuple((re.compile(p), w) for p, w in (
        (r"\bFailed to reset chip|Failed to initialise HW following reset|cancelling all in-flight rendering|device wedged, needs recovery", "begin lost card"),
        (r"\bResetting chip for ", "begin ok card"),
        (r"\bGPU HANG: |context reset due to GPU hang|\bResetting \S{1,20} for ", "begin ok"),
    )),
    "xe": tuple((re.compile(p), w) for p, w in (
        (r"\bdeclared device \S{1,40} as wedged|\breset failed \(|device wedged, needs recovery", "begin lost card"),
        (r"\bTimedout job: |\bEngine reset: |\bEngine memory CAT error|\bCheck job timeout: ", "begin ok"),
        (r"\bGT\d+: reset started", "begin card"),
        (r"\bGT\d+: reset done", "ok card"),
    )),
}
FLIP = re.compile(r"\bflip_done timed out")                       # the driver waited in vain for the screen to show the next picture
NAMED = (re.compile(r"^\s*Process (.{0,40}?) pid (\d{1,10}) thread "), re.compile(r"\bin (.{1,40}?) ?\[(\d{1,10})\]\s*$"), re.compile(r"\] (?=\S)(.{1,40}?)\[(\d{1,10})\] context reset due to"))
XID = re.compile(r"NVRM: Xid \((?:PCI:)?([0-9a-fA-F:.]{4,20})\): (\d{1,4}), (?:pid=(\d{1,10}|'?<unknown>'?), name=(.{0,40}?), )?(.*)", re.S)
XID_ONE = (8, 13, 31, 32, 69, 109)                                # one program's work was thrown away, and the card goes on
XID_LOST = (79, 120)                                              # the card fell off the bus, or its firmware crashed
XID_WAITS = (119,)                                                # its firmware did not answer in time: it can come back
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
    """One time that a graphics card stopped answering, from the driver's first line about it to its last."""
    at: float
    last: float                                              # its last line but those about the screen
    driver: str                                              # amdgpu | i915 | xe | nvidia
    device: str                                              # the card's place on the bus: only to keep two cards apart, never shown
    boot: str = ""
    state: str = "open"                                      # recovered | failed | open: no line says how it ended
    card: bool = False                                       # the whole card was restarted, not only a part
    all: bool = False                                        # ... and what every program had in the card's memory is lost
    video: bool = False                                      # only a part that plays and records video had stopped
    screen: bool = False                                     # afterwards the driver waited in vain for the screen
    named: list[tuple[str, int]] = field(default_factory=list)      # the programs whose work was stopped, by the driver's own lines
    words: list[str] = field(default_factory=list)           # the first line and the last one that says how it ended
    seen: float = 0.0                                        # the last line of any kind

    @property
    def fine(self) -> bool:
        """Back at work, by the driver's own lines."""
        return self.state == "recovered" and not self.screen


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
    if not isinstance(text, str) or not isinstance(at, str) or not re.fullmatch(r"[0-9]{1,17}", at):
        return None                                          # also a message that is not text: journalctl gives its bytes as numbers
    return Row(int(at) / 1e6, text[:gamelogs.MAX_LINE], boot if isinstance(boot, str) and re.fullmatch(r"[0-9a-f]{32}", boot) else "")


def kernel_rows(since: float, until: float, run=gamelogs.run_bounded, notable: bool = False, allowed=None) -> list[Row] | None:
    """The kernel's records of that time, oldest first; None if they cannot be read. `notable`: without the many that only inform."""
    if not (allowed or can_read)():
        return None
    try:
        r = run(["journalctl", "--quiet", "--no-pager", "--reverse", f"--lines={LINES}", "--output=json", "--output-fields=MESSAGE", f"--since=@{int(since)}", f"--until=@{int(until) + 1}",
                 "_TRANSPORT=kernel", *(f"PRIORITY={n}" for n in range(6) if notable)])
    except (OSError, ValueError, subprocess.SubprocessError):
        return None
    if r.returncode not in (0, None):
        return None
    return [x for x in map(row, reversed(r.stdout.splitlines()[:LINES])) if x and since - 1 <= x.at <= until + 1]


def meaning(text: str) -> tuple[str, str, set[str]] | None:
    """(driver, card, what the line means) for a line about a card that stopped, else None."""
    if m := KERNEL.match(text):
        for pattern, what in RULES[m[1]]:
            if pattern.search(m[3]):
                return m[1], m[2], set(what.split())
        return (m[1], m[2], {"screen"}) if FLIP.search(m[3]) else (m[1], m[2], {"named"}) if any(p.search(m[3]) for p in NAMED) else None
    if m := XID.match(text):
        n = int(m[2])
        what = ("begin ok" if n in XID_ONE else "begin lost card all" if n in XID_LOST else "begin card" if n in XID_WAITS else
                ("begin lost card all" if re.search(r"\bto 0x0*[1-9a-fA-F]", m[5]) else "") if n == XID_NEEDS else "")
        return ("nvidia", m[1].lower(), set(what.split())) if what else None
    return ("nvidia", "", {"screen"}) if NVIDIA_FLIP.search(text) else None


def begins(text: str) -> bool:
    """Does this line say that a card has stopped answering?"""
    what = meaning(text)
    return what is not None and "begin" in what[2]


def _names(text: str) -> tuple[str, int] | None:
    if m := XID.match(text):
        return (gamelogs.quoted(m[4], 40), int(m[3])) if m[3] and m[3].isdigit() and m[4] else None
    m = next((x for p in NAMED if (x := p.search((k := KERNEL.match(text)) and k[3] or ""))), None)
    return (gamelogs.quoted(m[1], 40), int(m[2])) if m and m[1].strip() else None


def _words(text: str) -> str:
    """The driver's line without the card's address."""
    m = KERNEL.match(text)
    return gamelogs.quoted(m[3] if m else text)


def stops_in(rows: list[Row]) -> list[Stop]:
    """The stops of a card in these records, oldest first. A line that belongs to a stop but has none before it (its beginning was cut off) opens none."""
    out: list[Stop] = []
    for x in rows:
        found = meaning(x.text)
        if found is None:
            continue
        driver, device, what = found
        mine = next((s for s in reversed(out) if (s.driver, s.boot) == (driver, x.boot) and (s.device == device or not device) and x.at - s.seen <= GAP), None)
        if mine is None:
            if "begin" not in what and not {"lost", "card"} <= what:
                continue
            mine = Stop(x.at, x.at, driver, device, x.boot, video=True, words=[_words(x.text)], seen=x.at)
            out.append(mine)
        mine.seen = x.at
        if "screen" in what:
            mine.screen = True
            continue
        mine.last = x.at
        if (who := _names(x.text)) and who not in mine.named and len(mine.named) < 5:
            mine.named.append(who)
        if what & {"begin", "ok", "lost", "open"}:
            mine.state = "failed" if "lost" in what else "recovered" if "ok" in what else "open"
            if "begin" in what and mine.state != "failed":
                mine.screen = False                          # it was tried again
            if x.at > mine.at or "begin" not in what:
                mine.words = [mine.words[0], *([w] if (w := _words(x.text)) != mine.words[0] else [])]
        mine.video &= "card" not in what and ("begin" not in what or bool(VIDEO.search(x.text)))
        mine.card |= "card" in what
        mine.all |= "all" in what
    return out


def stops(since: float, until: float, run=gamelogs.run_bounded, allowed=None) -> list[Stop] | None:
    found = kernel_rows(since, until, run, allowed=allowed)
    return None if found is None else stops_in(found)


def touches(s: Stop, pids: set[int]) -> bool | None:
    """Did this stop take the picture of the game with these processes? None: it may have."""
    if s.all or not s.fine or any(pid in pids for _, pid in s.named):
        return True
    return False if s.video or (s.named and all(re.split(r"[-_. ]", name.lower())[0] in NOT_GAMES for name, _ in s.named)) else None


class NewLines:
    """The kernel's records as they come, while a game runs. journalctl waits for them, so nothing is read again and again."""

    ARGV = ("journalctl", "--quiet", "--no-pager", "--follow", "--lines=0", "--output=json", "--output-fields=MESSAGE", "_TRANSPORT=kernel")
    MOST = 256 * 1024                                        # bytes at one look; more are read at the next

    def __init__(self, popen=subprocess.Popen, allowed=None):
        self.popen, self.allowed, self.p, self.rest, self.left = popen, allowed, None, b"", 3

    def close(self) -> None:
        if self.p is not None:
            self.p.kill()
            self.p.wait()
            self.p.stdout.close()
        self.p, self.rest = None, b""

    def rows(self) -> list[Row]:
        if self.p is None:
            if self.left <= 0 or not (self.allowed or can_read)():
                return []
            try:
                self.p = self.popen(list(self.ARGV), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL)
            except OSError:
                self.left = 0
                return []
            os.set_blocking(self.p.stdout.fileno(), False)
        got = b""
        while len(got) < self.MOST:
            try:
                data = os.read(self.p.stdout.fileno(), 1 << 16)
            except BlockingIOError:
                break
            if not data:                                     # it ended by itself: it is started again a few times, not for ever
                self.left -= 1
                self.close()
                break
            got += data
        *whole, self.rest = (self.rest + got).split(b"\n")
        self.rest = self.rest[-4 * gamelogs.MAX_LINE:]
        return [x for x in map(row, whole) if x]


# --- what a player is told -----------------------------------------------------------------------------------------------------------------------

def how(s: Stop) -> str:
    """What the driver did about it: goes on after "stopped answering, and "."""
    if s.state == "failed":
        return "the driver could not restart it"
    if s.state == "open":
        return "TGOS found no line that says that it came back"
    done = f"the driver restarted {'it' if s.card else 'the part of it that had stopped'}"
    return f"{done}, but then waited in vain for the screen" if s.screen else done


def effect(s: Stop) -> str:
    return ("Every open program loses its picture then, and most games end or stand still." if s.all or not s.fine else
            "The program whose work was stopped loses its picture then, and most games end or stand still.")


def seen(s: Stop, of_game: bool = False) -> list[str]:
    """The driver's own words, and whom it names."""
    t = time.strftime("%H:%M:%S", time.localtime(s.at))
    out = [f"At {t} the graphics driver ({s.driver}) wrote: \"{s.words[0]}\"."]
    if len(s.words) > 1:
        out.append(f"Its last line about it: \"{s.words[1]}\".")
    if s.named:
        names = list(dict.fromkeys(n for n, _ in s.named))
        out.append(f"It named the program whose work it stopped: {', '.join(chr(34) + n + chr(34) for n in names)}.{' That was the game.' if of_game else ''} "
                   "That is no proof of a fault in it: the game, the driver or the card itself can be the cause.")
    return out


AFTER_THAT = "Once in a while this happens on any system, and nothing needs repair."
AGAIN = ("If it happens again and again: undo any overclock or undervolt of the graphics card and any memory profile (XMP or EXPO), and look at the card's temperature. In the game, try it without ray tracing "
         "and without frame generation.")
AFTER_AN_UPDATE = "If it began with an update of TGOS, the page Updates of the TGOS Security Dashboard says whether this PC can go back."
RESTART = f"Restart the PC before you play again. If the screen stays black, {KEYS}: the PC then closes everything and restarts."


def advice(s: Stop) -> list[str]:
    return [*([] if s.fine else [RESTART]), AGAIN, AFTER_AN_UPDATE]


def clock(at: float) -> str:
    return time.strftime("%H:%M", time.localtime(at))


def _report(s: Stop, title: str, summary: str, what: list[str], todo: list[str], boot: str = "") -> Problem:
    sections = [Section("What happened", what), Section("What you can do", todo), Section("What TGOS saw", seen(s))]
    return Problem("graphics", problems.make_id("graphics", s.at), problems.utc(s.at), clean(title, problems.MAX_TITLE), clean(summary, problems.MAX_SUMMARY),
                   [Section(x.heading, [clean(line, problems.MAX_LINE) for line in x.lines]) for x in sections], boot)


NOT_CERTAIN = "How sure this is: the stop is recorded. What caused it is not known."


def in_the_game(s: Stop, name: str) -> Problem:
    """The card stopped while a game ran, and the game has not ended."""
    todo = ([f"If the picture of {name} stands still, close the game (Alt and F4) and start it again. The same holds for Steam and for any other program that stands "
             "still or has closed.", AFTER_THAT] if s.fine else ["Save what you can in other programs."])
    return _report(s, "The graphics card stopped answering", f"That was at {clock(s.at)}, while {name} was running, and {how(s)}. " + (
        "If the game's picture stands still, close it with Alt and F4 and start it again." if s.fine else "Save what you can, and restart the PC."),
        [f"The graphics card stopped answering while {name} was running, and {how(s)}. {effect(s)}", NOT_CERTAIN], [*todo, *advice(s)])


def at_the_login(s: Stop, same_start: bool) -> Problem:
    """The card stopped, and soon after that the desktop (`same_start`) or the PC's whole start had ended."""
    t = time.localtime(s.at)
    from .dashboard.notice import MONTHS
    at = f"At {clock(s.at)}" if same_start else f"On {t.tm_mday} {MONTHS[t.tm_mon - 1]} at {clock(s.at)}"
    if same_start:
        return _report(s, "The graphics card stopped answering before this login", f"{at} it stopped answering, and {how(s)}. The desktop and every open program can end because of that.",
                       [f"{at} the graphics card stopped answering, and {how(s)}. {effect(s)}",
                        "The desktop needs the card too. If it cannot go on after that, it ends, and the login screen comes back.", NOT_CERTAIN],
                       [*([AFTER_THAT] if s.fine else []), *advice(s)])
    return _report(s, "The graphics card stopped answering before the PC was restarted",
                   f"{at} it stopped answering, and {how(s)}. Soon after that the PC was restarted or switched off. If the screen stays black another time, {KEYS}: the PC then restarts.",
                   [f"{at} the graphics card stopped answering, and {how(s)}. Soon after that the PC was restarted or switched off.",
                    "After such a stop the screen can stay black although the rest of the PC still works. The start after it begins afresh, so nothing of it is left.", NOT_CERTAIN],
                   [f"If the screen stays black another time, {KEYS}. The PC then closes everything and restarts. Wait two minutes. If nothing happens, do it once more: then the PC restarts "
                    "at once.", AGAIN, AFTER_AN_UPDATE])


# --- which stops were told ----------------------------------------------------------------------------------------------------------------------------

def told_path(home: Path) -> Path:
    return problems.user_dir(home).parent / "graphics-told"


def told(home: Path) -> list[tuple[float, str]]:
    """(when, where: "game" or "login") of the stops that a notice was about."""
    try:
        rows = [x.split() for x in told_path(home).read_text("ascii", "replace")[-4096:].splitlines()]
    except OSError:
        return []
    return [(float(r[0]), r[1]) for r in rows if len(r) == 2 and re.fullmatch(r"[0-9]{1,12}", r[0]) and r[1] in ("game", "login")]


def was_told(home: Path, s: Stop, where: tuple[str, ...] = ("game", "login")) -> bool:
    return any(w in where and s.at - SAME <= at <= s.last + SAME for at, w in told(home))


def note(home: Path, s: Stop, where: str) -> None:
    path = told_path(home)
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        new = path.with_name(".graphics-told.new")
        new.write_text("".join(f"{int(at)} {w}\n" for at, w in [*told(home), (s.at, where)][-KEEP:]), "ascii")
        os.replace(new, path)
    except OSError as exc:
        print(f"tgos why: not noted, so it can be told twice ({exc})", file=sys.stderr)


def save(p: Problem, home: Path) -> None:
    print(problems.as_text(p))                               # the user's journal keeps it too
    try:
        problems.save(p, problems.user_dir(home), sync=True)     # the PC may be switched off any moment now
    except (OSError, ValueError) as exc:
        print(f"tgos why: the report could not be saved: {exc}", file=sys.stderr)


def after_a_login(home: Path, boot: str, tell, now: float | None = None, run=gamelogs.run_bounded, allowed=None) -> int:
    """`tgos why --check graphics-login-...`, once per login: had the card stopped, and had the desktop or the PC's start ended soon after? The newest one is told."""
    now = time.time() if now is None else now
    rows = kernel_rows(now - DAY, now, run, notable=True, allowed=allowed)
    for rough in reversed(stops_in(rows or [])):
        s = next((x for x in stops(rough.at - 5, min(now, rough.seen + AROUND), run, allowed) or [] if x.boot == rough.boot and abs(x.at - rough.at) <= GAP), rough)
        same = s.boot == boot.replace("-", "")
        if was_told(home, s, ("login",)) or (was_told(home, s) and (s.fine or same)):
            continue
        end = now if same else _end_of(s.boot, run)
        if end is None or end - s.seen > SOON:
            continue
        p = at_the_login(s, same)
        save(p, home)
        tell(p, lambda: note(home, s, "login"))
        return 0
    print("No stop of the graphics card that was not told.")
    return 0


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
