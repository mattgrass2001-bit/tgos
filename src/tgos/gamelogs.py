"""What the launchers and the anti-cheats wrote about a game's start and end (E-530; the facts behind `tgos why`, tgos.whygame).

It reads log files and folders' names, and nothing else (D-256). It never opens, traces, signals or loads anything into a game, a launcher or an
anti-cheat, does not read /proc, and needs no root. The one program it runs is `journalctl`, for the crashes that systemd has
already recorded.

The formats are those of a real PC (evidence/why-game-quit/README.md):

* Steam, `logs/gameprocess_log.txt`: each process of a game with its number, and "Remove <app> from running list" when the last one is gone.
  An exit code of 0 does not say that nothing crashed: Civilization VI crashed with signal 11 and Steam wrote 0. The first process has the game's
  code, all others -1. Under Proton only the lowest byte of the game's own code is left. When Steam or the PC dies, nothing is written at all, so a line
  with a launch command begins a new start whatever the last one's state.
* systemd's record of crashes has the number of the process, so it can be joined to Steam's lines. A Windows game can crash without such a record:
  Wine catches the fault and ends normally.
* the Epic Games Launcher for Linux, its own log: which of Easy Anti-Cheat's requirements it finds missing ("EAC readiness checked"), a game's
  start, and its end. Its line about a start also holds the player's sign-in token. That line is matched up to the game's name, and never copied.
* Heroic, `games/<app>_<runner>/launch.log`: a file of its own for the last start of each game (evidence/why-game-quit/heroic.md). Its first line names the game and its last one
  says that the log ends. The times have no date and no zone, so the start and the end are those of the folder and of the file. How the game ended is not in it. Its line with the
  start command holds the player's environment variables, which can hold a password. That line is never matched, kept or shown.
* Easy Anti-Cheat, `anticheatlauncher.log` in the game's Proton folder: how its launcher ended, with a number and words.
* Fortnite's own log: "Sanction state updated", Epic's servers' answer about the PC.

Everything read here can be written by a game. So every text that is kept is cut and cleaned, every file is read up to a limit, links are not
followed, and no text decides more than which sentence a player reads."""
from __future__ import annotations

import functools
import gettext
import json
import os
import re
import select
import stat
import struct
import subprocess
import time
from dataclasses import dataclass, field
from itertools import accumulate, islice
from pathlib import Path
from typing import Iterator

from .games import QUOTES, VdfError, clean, get_ci, library_folders, read_vdf, steam_roots, steamapps_dir
from .launchers import EPIC_LINUX

MAX_TAIL = 2 * 1024 * 1024          # of a log, the end is read
MAX_LINE = 8192                     # a longer line is cut before it is matched
MAX_PIDS = 4096
STAMP = r"\[(\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\] "
STEAM_ADD = re.compile(STAMP + r"AppID (\d{1,20}) adding PID (\d{1,10}) as a tracked process(?: (\".*))?")
STEAM_GONE = re.compile(STAMP + r"AppID (\d{1,20}) no longer tracking PID (\d{1,10}), exit code (-?\d{1,10})")
STEAM_OUTSIDE = re.compile(STAMP + r"AppID (\d{1,20}) PID (\d{1,10}) was launched outside Steam\b")
STEAM_END = re.compile(STAMP + r"Remove (\d{1,20}) from running list")
ISO = r"(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.\d+)?Z "
EPIC_READY = re.compile(ISO + r".{0,200}? EAC readiness checked: (\d{1,3}) failing \(\[([A-Za-z0-9_, ]{0,600})\]\)")
EPIC_START = re.compile(ISO + r".{0,200}? Spawning game process .{0,200}?\bapp_id=(?:([A-Za-z0-9_-]{1,64}):)?[^ ]{0,200}?:([A-Za-z0-9_.-]{1,80}) ")
EPIC_END = re.compile(ISO + r".{0,200}? Game session ended (.*)")
EPIC_APP = re.compile(r"\bapp_id=[^ ]{0,200}?:([A-Za-z0-9_.-]{1,80})(?: |$)")          # the fields after "Game session ended", in any order: they changed
EPIC_CODE = re.compile(r"\bexit_code=(-?\d{1,12})\b")                                    # between the launcher's versions of December 2026
EPIC_SIGNAL = re.compile(r"\b(?:exit_)?signal=(\d{1,3})\b")
EPIC_HOMES = tuple(Path(p) for p in EPIC_LINUX)
EPIC_LOG = re.compile(r"EpicGamesLauncher_[0-9_-]{8,40}\.log")
EAC_LOG = "anticheatlauncher.log"
EAC_RESULT = re.compile(r"Launcher finished with: (\d{1,6}), '(.{0,300})'\.?")
EAC_OPEN = re.compile(r"Log file open, (\d{4}-\d\d-\d\d) (\d\d:\d\d:\d\d)Z")
EAC_LOADED = 301                    # "Easy Anti-Cheat successfully loaded in-game"
SANCTION = re.compile(r"Sanction state updated: restriction (active|inactive), (\d{1,3}) requirement\(s\), blocked from play: (yes|no)")
JOURNAL_SECONDS = 20                # what journalctl may take, in time, in bytes that are read of it, in records, and how far back they are looked for
JOURNAL_BYTES = 1024 * 1024
JOURNAL_RECORDS = 200
JOURNAL_BACK = 24 * 3600


@dataclass
class Readiness:
    """What Epic's launcher found missing for Easy Anti-Cheat Linux v2, in its own names."""
    time: float
    failing: list[str]


@dataclass
class WineCrash:
    """A crash of a Windows program that Wine wrote into a game's log."""
    line: int                        # where that begins, and where the list of programs behind it ends
    ends: int
    thread: int | None = None
    words: str = ""                  # Wine's own; "" if they are cut off or have a form that TGOS doesn't know
    program: str = ""                # the program that crashed, "" if Wine didn't write which
    others: list[str] = field(default_factory=list)       # the ones that ran on beside it
    own: bool | None = None          # is it the game's? None: Wine didn't write which it was
    known: bool = False              # it isn't, and TGOS knows whose it is: Windows' own, an anti-cheat's, another launcher's, or a reporter of crashes
    last: bool = False               # was that the game's end?


@dataclass
class Heroic:
    """What Heroic's logs say about one start of a game, beside its times."""
    title: str = ""                  # the game's name there
    store: str = ""                  # where it is from, by the names of the game list: epic | gog | amazon | zoom, or heroic for one that the player added by hand
    id: str = ""                     # its id there
    folder: Path | None = None       # where it lies
    prefix: Path | None = None       # its Wine or Proton folder; None for a game's Linux version
    quiet: bool = False              # the logs of this game are switched off in Heroic: its end is not written down
    managed: bool = False            # the EA app or Ubisoft Connect installs and starts it: Heroic knows only the Windows folder that it lies in
    refused: str = ""                # why Heroic, or its tool for Epic's games, did not start the game: its words
    told: bool = False               # ... and Heroic showed them in a window
    began: float | None = None       # when the game itself was started, after Heroic had prepared its Windows folder; None where its log doesn't say
    stopped: float | None = None     # when Heroic ended it: with its Stop button, or because Heroic itself was closed
    perhaps: bool = False            # ... or it may have: Heroic's own log has words about that which TGOS doesn't know, or nothing of this start
    script: bool = False             # a script of the player's ran when it was over, and the log's own time is later than the end, unless that is known (`exact`)
    exact: bool = False
    stops: list[float] = field(default_factory=list)      # ... each time that somebody pressed Stop
    busy: bool = False               # ... and it still runs
    more: bool = False               # something was written behind the end
    by_force: bool = False           # a signal ended it, by a word of the shell's that TGOS doesn't know: a crash, or somebody ended it
    wine: WineCrash | None = None    # a crash of a Windows program that Wine wrote into the log
    by_wine: bool = False            # ... and that was the game's end: the session's signal stands for it, and not for a word of the shell's

    @property
    def much_else(self) -> bool:
        """Of a game that the player added by hand Heroic knows only the program, and takes the folder that it lies in: that can be the Downloads."""
        return self.store == "heroic" and self.folder is not None and broad(self.folder)

    def has(self, name: str, exe: str = "") -> bool:
        """Is this program one of the game's?"""
        return lies_in(self.folder, name, exe, self.much_else)

    def among(self, names: set[str]) -> set[str]:
        """Which of these programs of Windows' (whole names in small letters, as Windows doesn't tell them apart by that) are the game's: not its anti-cheat's, and no reporter of crashes."""
        names = {x for x in names if not NOT_THE_GAME.fullmatch(x)}
        return names & {x.lower() for x in programs_in(self.folder, self.much_else)} if names else set()


@dataclass
class Session:
    """One start of a game, from its launcher's log."""
    launcher: str                    # steam | epic | heroic
    app: str                         # Steam's app id, Epic's AppName, Heroic's <app>_<runner>
    start: float                     # seconds since 1970
    end: float | None = None
    exit_code: int | None = None     # the launcher's; 0 is no proof of a clean end
    pids: set[int] = field(default_factory=set)
    proton: bool = False
    signal: int | None = None        # Epic's launcher: the signal that ended the game, if it names one
    ready: Readiness | None = None   # Epic's launcher: its last check of this PC before this start
    space: str = ""                  # Epic's launcher: the namespace, by which the game list knows most of its games
    setup: bool = False              # Steam's own step before a first start (it installs what the game needs), not the game
    clock_moved: bool = False        # the end is before the start: the PC's clock was changed, so nobody knows how long it ran
    wrote_end: float = 0.0           # ... and this is the time that the log gives for the end
    log: str = ""                    # the file it is in
    nth: int = 0                     # its place among the starts in its launcher's logs: that order holds whatever the clock does
    guest: bool = False              # Steam's log: a program that Steam found while another game ran and did not start itself (the EA app beside a game of EA's)
    is_heroic: bool = False          # Steam's log: this is Heroic, which a player or Heroic itself added to Steam. How its games end is in its own logs
    launched: bool = True            # Steam's log: the line with the launch command was there, so this is a start for certain
    flatpak: bool = False            # its launcher runs in a Flatpak: the process numbers in its log are the sandbox's own
    first: int = 0                   # Steam's log: the process whose exit code is the game's
    code_at: float = 0.0             # ... and when it ended: the others can live on for a while
    heroic: Heroic | None = None     # what Heroic's logs say beside this

    @property
    def lasted(self) -> float:
        return max(0.0, (self.end if self.end is not None else self.start) - self.opened)

    @property
    def opened(self) -> float:
        """When the game itself was started: later than `start` if its launcher had something to prepare first and says so."""
        return self.heroic and self.heroic.began or self.start


def _sane(at: float) -> float | None:
    """None for a time before 2000 or after 2099: nobody played then, and Python cannot write every year in every time zone."""
    return at if 946684800 < at < 4070908800 else None


def local_seconds(text: str) -> float | None:
    """Steam's time stamp: the PC's own clock, without a zone. In the hour that comes twice when daylight-saving time ends, the later of the two moments is
    taken if it has been already: that is right for a game that has just ended."""
    try:
        t = time.strptime(text, "%Y-%m-%d %H:%M:%S")
        two = {time.mktime((*t[:8], dst)) for dst in (0, 1)}
        real = sorted(x for x in two if time.localtime(x)[:6] == t[:6])
        return _sane(max((x for x in real if x <= time.time() + 60), default=real[0]) if len(real) == 2 else time.mktime(t))
    except (ValueError, OverflowError):
        return None


def utc_seconds(text: str) -> float | None:
    import calendar
    try:
        return _sane(float(calendar.timegm(time.strptime(text, "%Y-%m-%dT%H:%M:%S"))))
    except (ValueError, OverflowError):
        return None


LEFT_OVER = 60                      # seconds after a game's end in which a process of it that Steam did not launch is a rest of that start, not a new one
ONE_LAUNCH = 5                      # seconds within which a second command belongs to the same start
HEROIC_ITSELF = re.compile(r"com\.heroicgameslauncher\.hgl(?=[\"'\s]|$)|\bheroic://|/(?:heroic|(?i:heroic[^/\"']*\.appimage))(?=[\"']|\s+-|\s*$)")      # the program, not a folder of that name
SETUP = "iscriptevaluator.exe"      # Steam's install step, started as a Proton program under the game's app (reports of others, not seen here)


class SteamLog:
    """Reads gameprocess_log.txt line by line. `feed` returns the session that a line ends, else None. A second start of a game whose end Steam did
    not write (Steam or the PC died) replaces the first."""

    def __init__(self) -> None:
        self.running: dict[str, Session] = {}
        self.outside: set[str] = set()       # apps with such a line whose first process has not come yet: the order of the two lines is not known
        self.gone: dict[str, float] = {}     # when a game that Steam launched ended last
        self.count = 0

    def feed(self, line: str) -> Session | None:
        line = line[:MAX_LINE].rstrip("\r\n")
        m = STEAM_ADD.match(line)
        if m:
            at, app, pid, command = local_seconds(m[1]), m[2], int(m[3]), m[4]
            if at is None:
                return None
            s = self.running.get(app)
            if s is None or (command and (not s.launched or s.setup or s.end is not None or not 0 <= at - s.start <= ONE_LAUNCH)):
                self.count += 1
                guest = app in self.outside and any(x != app for x in self.running)
                self.outside.discard(app)
                s = self.running[app] = Session("steam", app, at, setup=SETUP in command.lower() if command else False, nth=self.count, launched=bool(command), guest=guest)
            if command and len(app) > 9 and HEROIC_ITSELF.search(command):
                s.is_heroic = True
            if command and "/proton" in command:
                s.proton = True
            if len(s.pids) < MAX_PIDS:
                s.pids.add(pid)
            return None
        m = STEAM_OUTSIDE.match(line)
        if m:
            s = self.running.get(m[2])
            if s is not None:
                s.guest = s.guest or len(self.running) > 1
            elif len(self.outside) < MAX_PIDS:
                self.outside.add(m[2])
            return None
        m = STEAM_GONE.match(line)
        if m:
            s = self.running.get(m[2])
            if s is not None and (int(m[3]) in s.pids or len(s.pids) >= MAX_PIDS):      # not a late line about the start before this one
                s.end = local_seconds(m[1])
                if int(m[4]) != -1:                        # every process but the first ends with -1
                    s.exit_code, s.first, s.code_at = int(m[4]), int(m[3]), s.end or 0.0
            return None
        m = STEAM_END.match(line)
        if m:
            s = self.running.pop(m[2], None)
            at = local_seconds(m[1])
            if s is None or at is None:
                return None
            s.end, s.clock_moved, s.wrote_end = max(at, s.start), at < s.start, at
            if s.launched:
                self.gone[s.app] = at
            elif 0 <= s.start - self.gone.get(s.app, 0.0) <= LEFT_OVER:
                return None
            return None if s.setup or s.guest else s
        return None


class EpicLog:
    """Reads the log of the Epic Games Launcher for Linux. Remembers the last readiness check. `count`: how many starts the logs before this one hold."""

    def __init__(self, count: int = 0) -> None:
        self.running: dict[str, Session] = {}
        self.count = count
        self.ready: Readiness | None = None

    def feed(self, line: str) -> Session | None:
        line = line[:MAX_LINE]
        m = EPIC_READY.match(line)
        if m:
            at = utc_seconds(m[1])
            names = [n.strip() for n in m[3].split(",") if n.strip()]
            if at is not None and len(names) == int(m[2]):
                self.ready = Readiness(at, names)
            return None
        m = EPIC_START.match(line)
        if m:
            at = utc_seconds(m[1])
            if at is not None:
                self.count += 1
                self.running[m[3]] = Session("epic", m[3], at, proton=True, ready=self.ready, space=m[2] or "", nth=self.count)
            return None
        m = EPIC_END.match(line)
        if m:
            app, code, signal = (p.search(m[2]) for p in (EPIC_APP, EPIC_CODE, EPIC_SIGNAL))
            name = app[1] if app else next(iter(self.running)) if len(self.running) == 1 else ""
            s, at = self.running.pop(name, None), utc_seconds(m[1])
            if s is None or at is None:
                return None
            s.end, s.clock_moved, s.wrote_end = max(at, s.start), at < s.start, at
            s.exit_code = int(code[1]) if code else None
            s.signal = int(signal[1]) if signal else None
            return s
        return None


# --- files ---------------------------------------------------------------------------------------------------------------------------------

def open_log(path: Path) -> int | None:
    """A log as a file descriptor, or None. No links, regular files only: a pipe would hold the reader up."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except OSError:
        return None
    if stat.S_ISREG(os.fstat(fd).st_mode):
        return fd
    os.close(fd)
    return None


def tail(path: Path, limit: int = MAX_TAIL) -> list[str]:
    """The last lines of a log, at most `limit` bytes of it; [] if it cannot be read."""
    fd = open_log(path)
    if fd is None:
        return []
    try:
        with os.fdopen(fd, "rb") as f:
            size = os.fstat(f.fileno()).st_size
            f.seek(max(0, size - limit))
            data = f.read(limit)
    except OSError:
        return []
    lines = data.decode("utf-8", "replace").split("\n")
    return lines[1:] if size > limit else lines


class Follow:
    """New whole lines of a log that another program writes, also after it was replaced (`.previous`) or cut. The file that is there at the
    first look is read from `behind` bytes before its end: a game may be running already. `old` is true while `lines` gives what was there then. A log that
    was gone for a while (its drive was) goes on where it was left."""

    def __init__(self, path: Path, behind: int = 0):
        self.path, self.fd, self.rest, self.first, self.behind, self.old = path, None, b"", True, behind, False
        self.head, self.at = b"", 0                  # how the file begins, by which it is known again, and how far it was read

    def close(self) -> None:
        if self.fd is not None:
            os.close(self.fd)
        self.fd = None

    def _open(self) -> None:
        self.fd = open_log(self.path)
        if self.fd is None:
            return
        size, same = os.fstat(self.fd).st_size, bool(self.head) and os.pread(self.fd, len(self.head), 0) == self.head
        if same and size >= self.at:
            os.lseek(self.fd, self.at, os.SEEK_SET)
            return
        self.old = self.first = self.first or same     # the same log, but shorter: an older copy of it holds no news
        self.at = max(0, size - self.behind) if self.first else 0
        self.rest = b"\0" if self.at else b""           # the line that is cut in two matches nothing
        os.lseek(self.fd, self.at, os.SEEK_SET)
        self.first, self.head = False, b""

    def _read(self) -> list[str]:
        out, read = [], 0
        begins = os.pread(self.fd, 256, 0) if len(self.head) < 256 else b""
        self.head = begins if begins.startswith(self.head) else self.head
        while True:
            data = os.read(self.fd, 1 << 16)
            if not data:
                return out
            *whole, self.rest = (self.rest + data).split(b"\n")
            self.rest = self.rest[-MAX_LINE:]
            out += [w[:MAX_LINE].decode("utf-8", "replace") for w in whole]
            read, self.at = read + len(data), self.at + len(data)
            if read >= MAX_TAIL:                   # what is left comes at the next look: the watcher has little memory
                return out

    def lines(self) -> list[str]:
        out = []
        self.old = False
        try:
            if self.fd is not None:
                out = self._read()
                mine, there = os.fstat(self.fd), None
                try:
                    there = os.stat(self.path, follow_symlinks=False)
                except FileNotFoundError:
                    return out
                if (there.st_dev, there.st_ino) == (mine.st_dev, mine.st_ino) and mine.st_size >= os.lseek(self.fd, 0, os.SEEK_CUR):
                    return out
                self.close()
            self._open()
            if self.fd is not None:
                out += self._read()
        except OSError:
            self.close()
        return out


# --- Heroic ----------------------------------------------------------------------------------------------------------------------------------

HEROIC_HOMES = (Path(".var/app/com.heroicgameslauncher.hgl/.local/state/Heroic/logs"), Path(".local/state/Heroic/logs"))
HEROIC_STORES = {"legendary": "epic", "gog": "gog", "nile": "amazon", "zoom": "zoom", "sideload": "heroic", "humble-bundle": "humble", "itchio": "itch"}      # by the name that Heroic gives each: the last two after 2.22.4
HEROIC_GAME = re.compile(r"([A-Za-z0-9_.-]{1,80})_([a-z][a-z-]{0,19})")          # the folder of a game's logs. A store that TGOS doesn't know yet is one all the same
HEROIC_END = "============= End of log ============="
HEROIC_HEAD = 64 * 1024             # what is read of such a log: its beginning, which Heroic writes, and its end. Between the two stands what the game printed
HEROIC_GAMES = 2000
MAX_PROGRAMS = 20000                 # names of a game's folder that are looked at for one program
AT = r"\((\d\d):(\d\d):(\d\d)\) \[[A-Z]{4,8}\]: +"
HEROIC_AT = re.compile(AT)
HEROIC_FIRST = re.compile(AT + r'Launching "(.{1,300}?)" \([a-z-]{1,20}\)\s*')          # before it: the words of a script of the player's, or of Heroic about a Wine version that is gone
HEROIC_FIRST_STEPS = re.compile(rf"Running script before |{AT}Wine version ")          # ... which may be all that comes, if the player says no there
HEROIC_QUIET = re.compile(AT + r"IMPORTANT: Logs are disabled")
HEROIC_NATIVE = re.compile(AT + r"Native\? true\s*")
HEROIC_FOLDER = re.compile(AT + r"Installed in: (/[^\x00-\x1f]{0,1000}?)\s*")
HEROIC_MANAGED = re.compile(AT + r"Managed by a third-party app:.*")
HEROIC_PREFIX = re.compile(r'\s*"winePrefix": "(/[^"\\\x00-\x1f]{0,1000})",?\s*')
HEROIC_SETTINGS = " Stored at: "    # the last line of the settings. Behind it come the line with the start command and what the game printed, and nothing about the game is read there
HEROIC_STARTS = re.compile(AT + r"Game Output:\s*")                    # for the games of a store: from here on their tool runs
HEROIC_ABORTED = re.compile(AT + r"Launch aborted: (.{1,400})")        # Heroic's own words, and then it gives up
HEROIC_BROKE = re.compile(AT + r"(An exception occurred when launching the game):\s*")
HEROIC_AFTER = "Running script after "                                 # a script of the player's, once the game is over
LEGENDARY_STARTS = "[cli] INFO: Launching "                            # legendary is the tool for Epic's games. It has no doubts any more when it writes this
LEGENDARY_REFUSED = re.compile(r"\[cli\] (?:ERROR|CRITICAL): (.{1,400})")
PYTHON_BROKE = re.compile(r"([A-Za-z_][A-Za-z0-9_.]{0,80}): (.{1,400})")
HEROIC_LOG_OF = re.compile(AT + r"(?:\[Backend\]: +)?Logging to file\(s\) .{0,1000}/games/([^/]{1,100})/launch\.log\s*")
HEROIC_STOP = re.compile(AT + r"(?:\[[A-Za-z]{1,20}\]: +)?(?:Aborting not possible\. Could not find a matching abort controller for|Trying to kill|(Abort command) \".* launch) (.*)")
HEROIC_ENDS = re.compile(AT + r"(?:\[[A-Za-z]{1,20}\]: +)?(?:[A-Za-z]+ ){0,2}?(?i:abort|cancel|clos|end|kill|quit|stop|terminat)[a-z]* (.{1,200})")      # ... in other words, as a new version may write it
HEROIC_TOOLS = ("legendary", "gogdl", "nile")          # what Heroic ends when it is closed while a game runs
HEROIC_TOOLS_OF = ("legendary", "gog", "nile")         # ... and the stores whose games they start. Before that Heroic writes HEROIC_STARTS, so an error of its own without it came before the game
HEROIC_ALSO = {"1423049311": "1597316373"}             # Cyberpunk 2077 with mods is started under the second number
STOPPING = 60                       # seconds: a Stop button that was pressed longer than that before a game's end did not end it
PREPARING = 60                      # ... and an error of Heroic's own that came later can be about something behind the game
LAST_WORDS = 10                     # ... what a program writes as its very last act comes this soon behind the end
RECENT = 10 * 60                    # ... and a log that turns up with an older end, or an older start without one, is no news: somebody has put a copy back


# What the shell says when the program that a script started was ended by a signal: `./gamemoderun: line 46:   179 Segmentation fault         (core dumped) ...`. The words are in the PC's language, the shape is the
# same in all; the letter in front of the second colon tells it from a time of day. Heroic starts most games through that script, and some games have one of their own: such a one may end its helpers itself, so there only a crash counts.
SHELL_SAYS = re.compile(r"(\S[^:\uff1a]{0,300}?) ?[:,] ?(?=[^:\uff1a]{0,30}[^\W\d_])[^\d:\uff1a]{0,20}\d{1,5}[^\d:\uff1a]{0,6}[:\uff1a] *\d{1,10} (\S.*)")
SHELLS = {"Illegal instruction": 4, "Trace/breakpoint trap": 5, "Aborted": 6, "Bus error": 7, "Floating point exception": 8, "Killed": 9, "Segmentation fault": 11, "Terminated": 15}


@functools.cache
def in_this_language(program: str, words: tuple[str, ...]) -> dict[str, str]:
    """These words of a program's, in this PC's language and in English, each with the English one."""
    try:
        here = gettext.translation(program, "/usr/share/locale", fallback=True).gettext
        return {**{here(x): x for x in words}, **{x: x for x in words}}
    except (OSError, ValueError, struct.error):                 # a file that is damaged
        return {x: x for x in words}


@functools.cache
def shell_words() -> list[tuple[str, int]]:
    """The names of the signals in English and in this PC's language, the longest first. The shell takes them from the C library."""
    return sorted(((here, SHELLS[x]) for here, x in in_this_language("libc", tuple(SHELLS)).items()), key=lambda x: -len(x[0]))


def shell_said(line: str) -> int | None:
    """The signal that ended the program, by this line of the shell's, 0 if its words are in a language that TGOS doesn't know. None: no such line, or one about a helper."""
    if not (m := SHELL_SAYS.fullmatch(line)):
        return None
    n = next((n for word, n in shell_words() if re.match(re.escape(word) + r"(?!\w)", m[2])), 0)
    return n if n in SIGNALS or m[1].endswith("gamemoderun") else None


# What Wine itself writes when a Windows program crashes and doesn't handle that itself: `wine: Unhandled page fault on write access to 0000000000000000 at address 0000000140001534 (thread 0160), starting
# debugger...`. Its debugger then lists all programs in the game's Windows folder, and marks the one that crashed: `0000015c (D) S:\Games\Quail\Quail.exe`. systemd has no record of such a crash.
WINE_SAYS = re.compile(r"wine: (\S.{3,400}?) \(thread ([0-9a-f]{1,8})\), starting debugger\.\.\.")
WINE_WORDS = re.compile(r"Un[a-z]+ [\w .,:-]+")          # anything else in that place can be somebody else's, and isn't quoted
WINE_LISTS = "Threads:"
WINE_RUNS = re.compile(r"[0-9a-f]{8} (\(D\) )?(\S.*)")
WINE_THREAD = re.compile(r"\t([0-9a-f]{8})\s+-?\d+ <==")
WINE_ENDS = "    Host version: "       # the last line of what the debugger writes
STILL_RUNS = 30                     # lines behind it: when a game ends with this crash about ten come from other tools, and one that goes on, or only begins, gets more
NOT_THE_GAME = re.compile(r"easyanticheat.*|start_protected_game.*|.*_eac(_eos)?\.exe|.*eac_?launcher\.exe|be(service|client|launcher).*|.*battleye.*|.*_be\.exe|eaanticheat.*|anticheatexpert.*|ace-.*|"
                          r"gameguard.*|gamemon.*|xigncode.*|.*crash.?(report|handler|pad|send|dump).*|"
                          r"ea(desktop|launcher|cefsubprocess|backgroundservice|localhostsvc).*|link2ea.*|upc\.exe|uplay.*|ubisoft.*|socialclub.*|rockstar.*|epic(webhelper|gameslauncher).*|eos(overlay|bootstrap).*")


def wine_crashes(lines: list[str]) -> list[WineCrash]:
    """The crashes of Windows programs that Wine wrote into this log, in their order."""
    out = [WineCrash(n, n, int(m[2], 16), quoted(m[1], 240) if WINE_WORDS.fullmatch(m[1]) else "") for n, x in enumerate(lines) if x.startswith("wine: ") and (m := WINE_SAYS.fullmatch(x.rstrip()))]
    lists = [n for n, x in enumerate(lines) if x.rstrip() == WINE_LISTS]
    for at, until in zip(lists, [*lists[1:], len(lines)]):
        ends = next((n for n in range(at, until) if lines[n].startswith(WINE_ENDS)), None)
        runs = [(n, m) for n in range(at, until if ends is None else ends) if (m := WINE_RUNS.fullmatch(lines[n].rstrip()))]
        crashed = next(((n, m[2]) for n, m in runs if m[1]), None)
        if crashed is None:
            continue
        thread = next((int(m[1], 16) for x in lines[crashed[0]:until] if (m := WINE_THREAD.match(x))), None)      # two can crash at the same moment
        c = next((c for c in reversed(out) if c.line < at and c.thread == thread and not c.program), None)
        if c is None:                                            # its first line is cut off, or has another form
            out.append(c := WineCrash(at, at))
        c.program, c.others, c.ends = crashed[1], [m[2] for _, m in runs if not m[1]], crashed[0] if ends is None else ends
    return sorted(out, key=lambda c: c.line)


def wine_said(lines: list[str], h: Heroic) -> WineCrash | None:
    """The crash that matters most to the game: the last one of a program of the game's, else one of a program that Wine didn't name, else another program's."""
    crashes = wine_crashes(lines)
    if not crashes:
        return None

    def name(path: str) -> str:
        return "" if re.match(r"(?i)[a-z]:\\windows\\", path) else re.split(r"[\\/]", path)[-1].lower()
    games = h.among({name(x) for c in crashes for x in (c.program, *c.others)} - {""})
    for c in crashes:
        c.own = name(c.program) in games if c.program else None
        c.known = c.own is False and (not name(c.program) or bool(NOT_THE_GAME.fullmatch(name(c.program))))
    c = max(crashes, key=lambda c: (c.own is True, c.own is None, c.line))
    # If another program of the game's ran on, it was a helper's crash, or the game's launcher ran on. Of an Unreal game the names tell: its starter Quail.exe runs beside Quail-Win64-Shipping.exe
    main = "-shipping.exe" if name(c.program).endswith("-shipping.exe") else ""
    alive = any(name(x) in games and name(x).endswith(main) for x in c.others)
    others = [0] * (len(lines) + 1)                              # the lines about other crashes don't mean that the game went on
    for x in crashes:
        others[x.line] += 1
        others[x.ends + 1] -= 1
    behind = sum(1 for n, much in enumerate(accumulate(others[:-1])) if n > c.ends and not much and lines[n].strip())
    c.last = c.own is True and not alive and behind <= STILL_RUNS
    c.program = quoted(re.split(r"[\\/]", c.program)[-1], 80)
    return c


def both_ends(path: Path, most: int = HEROIC_HEAD) -> tuple[list[str], list[str], os.stat_result] | None:
    """(the first lines of a log, its last lines, its state), at most `most` bytes of each. The same lines if the log is short. If a script of the player's wrote a lot behind the game, the lines around that script's
    start stand before the last ones."""
    fd = open_log(path)
    if fd is None:
        return None
    try:
        with os.fdopen(fd, "rb") as f:
            state = os.fstat(f.fileno())
            first = f.read(most)
            f.seek(max(0, state.st_size - MAX_TAIL))
            last, cut = f.read(MAX_TAIL), state.st_size > most
    except OSError:
        return None
    script = last.rfind(b"\n" + HEROIC_AFTER.encode())
    near = len(last) - most
    if script >= 0 and HEROIC_END.encode() not in last[script:max(script, near)]:      # behind an end of Heroic's stands another start's output, not the script's
        last = last[max(0, script - most):last.find(b"\n", script + 1) + 1] + last[near:] if script < near else last[max(0, script - most):]
    else:
        last = last[-most:]
    first, last = ([line[:MAX_LINE] for line in x.decode("utf-8", "replace").split("\n")] for x in (first, last))
    return first, last[1:] if cut else last, state


def of_day(m: re.Match) -> int:
    """The second of the day in a line of Heroic's."""
    return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])


def on_the_way(since: int, to: int) -> int:
    """Seconds from one time of day to the next that is `to`, or back to it if it was less than a minute before."""
    return (to - since + 60) % 86400 - 60


def started_at(clock: int, made: float, until: float, stamped: bool, others: bool) -> float:
    """When a start was whose log has the time of day `clock` in its first line that has one, without a date and in a zone that nobody names. MADE: when the log's folder was changed last, which is that moment,
    unless Heroic wrote another log beside it since (`others`). Zones differ by quarters of an hour, so both must agree within one; not if words of another program stand before that line (not `stamped`), for
    then nobody knows how long it ran. Else the last such time of day before UNTIL, the start's end, counts."""
    apart = (made - clock) % 900
    if (min(apart, 900 - apart) <= 5 or not stamped) and (made <= until + BEFORE or not others):
        return made
    day = time.localtime(until)
    at = [time.mktime((day[0], day[1], day[2] - back, clock // 3600, clock // 60 % 60, clock % 60, 0, 0, -1)) for back in (0, 1)]
    return at[0] if at[0] <= until + BEFORE else at[1]


def others_beside(log: Path, since: float) -> bool:
    """Has Heroic written another log beside this one, of an update for example, at SINCE or later?"""
    try:
        with os.scandir(log.parent) as names:
            return any(e.name not in ("launch.log", "launch.log.old") and e.stat(follow_symlinks=False).st_mtime >= since - 1 for e in islice(names, MAX_NAMES))
    except OSError:
        return False


# A folder that is no game's own, but holds much else: a home, a drive, the system's own ...
BROAD = re.compile(r"/[^/]*|/(?:var/)?home/[^/]+|/(?:run/)?media/[^/]+(?:/[^/]+)?|/(?:var/)?mnt/[^/]+|/(?:usr|bin|sbin|lib|lib64|etc|opt)(?:/.*)?")
IN_A_HOME = re.compile(r"/(?:var/)?home/[^/]+/([^/]+)")
# ... and in a home the folders that the desktop makes there, in English or in this PC's language, and others that players keep programs in.
DESKTOPS = ("Desktop", "Download", "Downloads", "Documents", "Music", "Pictures", "Public", "Templates", "Videos")
PLAYERS = ("Games", "Applications", "Apps", "AppImages", "Programs", "bin")


def broad(folder: Path) -> bool:
    """Is this a folder that holds much else than one game?"""
    m = IN_A_HOME.fullmatch(str(folder))
    return m[1].startswith(".") or m[1].lower() in {x.lower() for x in (*PLAYERS, *in_this_language("xdg-user-dirs", DESKTOPS))} if m else BROAD.fullmatch(str(folder)) is not None


def why_not_started(lines: list[str], runner: str, managed: bool, lasted: float) -> tuple[str, bool]:
    """(the words with which Heroic or its tool for Epic's games said that it does not start the game, did it show them in a window?), or ("", False). LINES: those behind the settings. The order decides, not the time:
    a game can print the same words, but not before it was started."""
    lines = [x for x in lines if x.strip()]
    for line in lines:                                            # Heroic writes some of its lines at the same time, so its reason can stand behind the end
        if m := HEROIC_ABORTED.fullmatch(line):
            return quoted(m[4], 240), True
        if (m := HEROIC_BROKE.fullmatch(line)) and (runner in HEROIC_TOOLS_OF or lasted <= PREPARING):
            return m[4], False                                    # what went wrong is not quoted: such a line can hold a whole command
        if HEROIC_STARTS.fullmatch(line) or not (HEROIC_AT.match(line) or line.strip() == HEROIC_END or line.startswith(HEROIC_AFTER)):
            break
    if runner != "legendary" or managed and lasted > PREPARING:      # for a game of the EA app's or Ubisoft's legendary does not write that it starts it
        return "", False
    trace = False
    for line in lines:
        if line.startswith((LEGENDARY_STARTS, HEROIC_AFTER)) or managed and not (trace or line.startswith(("[", "Traceback ")) or HEROIC_AT.match(line)):
            break                                                 # ... so there the first words of another program end the search
        if m := LEGENDARY_REFUSED.fullmatch(line):
            return quoted(m[1], 240), False
        if trace and (m := PYTHON_BROKE.fullmatch(line)):         # Heroic shows these in a window
            return quoted(m[2] if not re.search(r"[=?]|://", m[2]) else m[1], 240), True
        trace = trace or line.startswith("Traceback (most recent call last)")
    return "", False


def heroic_start(log: Path) -> Session | None:
    """The start that this log is about. One odd log must not keep the others from being read."""
    try:
        return _heroic_start(log)
    except (ValueError, OverflowError, OSError):                 # a time of day or a folder that is none
        return None


def _heroic_start(log: Path) -> Session | None:
    """The start of a game that a `games/<app>_<runner>/launch.log` of Heroic's is about. It is a new file for each start, and it gets its last line when the game has ended: the file's own time is the end.
    What the game itself printed can hold anything, so each thing is read only where Heroic writes it."""
    m, read = HEROIC_GAME.fullmatch(log.parent.name), both_ends(log)
    if m is None or read is None:
        return None
    first, last, state = read
    h, quiet = Heroic(store=HEROIC_STORES.get(m[2], m[2]), id=m[1]), HEROIC_QUIET.match(first[0])
    at = next((n for n, x in enumerate(first) if HEROIC_FIRST.fullmatch(x)), None)
    if at is None and not quiet:
        return None
    begins = HEROIC_AT.match(first[0])
    clock = of_day(begins or HEROIC_FIRST.fullmatch(first[at]))
    behind, after = [], None
    if quiet:
        h.quiet = True
    else:
        h.title = clean(HEROIC_FIRST.fullmatch(first[at])[4], 120)
        after = next((n for n in range(len(last) - 1, -1, -1) if last[n].startswith(f"{HEROIC_AFTER}{HEROIC_FIRST.fullmatch(first[at])[4]} (")), None)
        head = first[at:]
        settings = next((n for n, x in enumerate(head) if x.startswith(HEROIC_SETTINGS)), len(head))
        head, behind = head[:settings], head[settings + 1:]
        folders, prefixes = (list(filter(None, map(x.fullmatch, head))) for x in (HEROIC_FOLDER, HEROIC_PREFIX))
        h.folder = Path(folders[0][4]) if folders else None
        h.managed = any(map(HEROIC_MANAGED.fullmatch, head))
        h.prefix = Path(prefixes[0][1]) if prefixes and not any(map(HEROIC_NATIVE.fullmatch, head)) else None
    try:
        made = _sane(os.lstat(log.parent).st_mtime)
    except OSError:
        return None
    if made is None or _sane(state.st_mtime) is None:
        return None
    start = started_at(clock, made, state.st_mtime, begins is not None, made > state.st_mtime + BEFORE and others_beside(log, made))
    s = Session("heroic", log.parent.name, start, proton=h.prefix is not None, log=str(log), nth=int(start), flatpak=".var" in log.parts, heroic=h)
    ends = max((n for n in (next((n for n in range(len(last) - 1, -1, -1) if last[n].strip() == HEROIC_END), None), after) if n is not None), default=None)
    # The player's script runs only once the game is over. While it runs, and if it can't be started, there is no end of Heroic's
    if ends is not None:                                         # mostly the last line; but what a program wrote as its very last act can come behind it, a whole piece at once
        s.end, s.clock_moved, s.wrote_end = max(state.st_mtime, start), state.st_mtime < start - BEFORE, state.st_mtime
        h.script, h.busy = after is not None, ends == after
        behind_it = [x for x in last[ends + 1:] if x.strip()] if ends != after else []
        said = [n for x in ([x for x in last[:after if h.script else ends] if x.strip()][-3:], behind_it[-3:]) for n in map(shell_said, x) if n is not None]
        s.signal, h.by_force = (said[-1] or None, not said[-1]) if said else (None, False)
        h.more = bool(behind_it)
        if h.prefix:
            until = after if h.script else ends
            begun = max((n + 1 for n in range(until) if last[n].startswith(HEROIC_SETTINGS) or last[n].strip() == HEROIC_END), default=0)      # before it: a script of the player's, or another start
            h.wine = wine_said(last[begun:until] + ([] if h.script else behind_it), h)
            if h.wine and h.wine.last and s.signal is None:
                s.signal, h.by_wine = 11, True                   # any of SIGNALS: what it was is told in Wine's words
        runs = next(filter(None, map(HEROIC_STARTS.fullmatch, behind)), None) or (None if begins or quiet else HEROIC_FIRST.fullmatch(first[at]))      # a script of the player's ran before Heroic's first line
        day = time.localtime(start)
        since = clock if begins else day.tm_hour * 3600 + day.tm_min * 60 + day.tm_sec      # a script's words have no time
        if runs and not s.clock_moved and 0 <= (wait := on_the_way(since, of_day(runs))) <= s.end - s.start:
            h.began = start + wait
        h.refused, h.told = why_not_started(behind, m[2], h.managed, 0.0 if h.script else s.lasted)      # nobody knows how much of that was the script's
    return s


def of_its_own(folder: Path | None) -> bool:
    return folder is not None and len(folder.parts) >= 2 and folder.parts[1] not in ("usr", "bin", "sbin", "lib", "lib64", "etc")


def lies_in(folder: Path | None, name: str, exe: str = "", much_else: bool = False, depth: int = 6) -> bool:
    """Is this program one of a game's folder? NAME is the kernel's, which holds no more than 15 bytes of it. EXE: the program's file, where it is known; a Windows game's is Wine. Only names are read, and links are
    not followed. MUCH_ELSE: the folder is not the game's own, so only what lies directly in it counts."""
    if not of_its_own(folder):
        return False
    if exe.startswith("/"):
        if any(Path(exe).parent == x if much_else else Path(exe).is_relative_to(x) for x in (folder, Path(os.path.realpath(folder)))):
            return True
        if Path(exe).name not in WINES:
            return False
    return bool(name) and any(os.fsencode(x)[:15] == os.fsencode(name)[:15] for x in programs_in(folder, much_else, depth))


def programs_in(folder: Path | None, much_else: bool = False, depth: int = 6) -> Iterator[str]:
    """The names of the files in a game's folder, without those of Wine's own programs."""
    if not of_its_own(folder):
        return
    todo, seen = [(folder, 0)], 0
    while todo:
        here, level = todo.pop(0)
        try:
            with os.scandir(here) as names:
                for e in names:
                    seen += 1
                    if seen >= MAX_PROGRAMS:
                        return
                    if e.is_file(follow_symlinks=False):
                        yield e.name
                    elif level + 1 < depth and not much_else and not (e.name == "windows" and here.name == "drive_c") and e.is_dir(follow_symlinks=False):
                        todo.append((Path(e.path), level + 1))
        except OSError:
            continue


WINES = ("wine", "wine64", "wine-preloader", "wine64-preloader")


def heroics_crash(s: Session, unit: str, comm: str, exe: str, at: float | None) -> bool:
    """Is a crash that systemd recorded AT this time one of this game's? Heroic's log names no process, so the program's place decides, and never one that crashed after the end. In a folder that holds much else a
    program that Steam started is another game; elsewhere it is Heroic's, if Heroic itself was opened from Steam."""
    return not (s.heroic.much_else and unit.startswith("app-steam-app")) and (at is None or s.end is None or at <= s.end + AFTER) and s.heroic.has(comm, exe)


def heroic_logs(home: Path) -> list[Path]:
    """The logs of the last starts of all games of Heroic's, the Flatpak's and the package's."""
    out: list[Path] = []
    for base in HEROIC_HOMES:
        try:
            with os.scandir(home / base / "games") as names:
                out += [Path(e.path) / "launch.log" for e in islice(names, HEROIC_GAMES) if HEROIC_GAME.fullmatch(e.name) and e.is_dir(follow_symlinks=False)]
        except OSError:
            continue
    return out


def heroic_stopped(s: Session) -> tuple[float | None, bool]:
    """(when Heroic ended this game itself, if it did; may it have done that all the same?). Its own log has each launch, by the file that the game's output goes to, and each time that somebody pressed Stop, with the
    game's id: alone, or in the command that Heroic gave up then. The same words come when Heroic is closed. The log has no dates, and it begins anew with Heroic, so the order of the lines counts, and how long after
    the start they were written: a stop long before the end did not end the game, and one after it was about something else. The second: the log has other words about an end of this game, or nothing of its start."""
    base, begun, stopped, perhaps, s.heroic.stops = Path(s.log).parents[2], None, None, False, []
    ids = {s.heroic.id, HEROIC_ALSO.get(s.heroic.id, s.heroic.id)}
    for line in (*tail(base / "heroic.log.old"), *tail(base / "heroic.log")):
        line = line[:MAX_LINE]
        if m := HEROIC_LOG_OF.fullmatch(line):
            if m[4] == s.app:
                begun, stopped, perhaps, s.heroic.stops = of_day(m), None, False, []
        elif begun is not None and s.end is not None and (m := HEROIC_STOP.fullmatch(line) or HEROIC_ENDS.fullmatch(line)):
            known = m.re is HEROIC_STOP
            named = set(m[m.lastindex].replace('"', " ").split())
            if not (ids & named if known and m[4] or not known else m[5].strip() in (*ids, *HEROIC_TOOLS)):
                continue
            early = ((s.end - s.start) - (of_day(m) - begun) + 43200) % 86400 - 43200      # seconds before the end
            if s.clock_moved or -5 <= early and (early <= STOPPING or s.heroic.script and (s.signal not in SIGNALS or s.heroic.by_wine)):      # nobody knows how long the player's script ran
                if known:
                    s.heroic.stops.append(s.end if s.clock_moved else min(s.end, s.end - early))
                    stopped = s.heroic.stops[0]                  # the first of them: whoever presses once more wants to get rid of what is left
                perhaps = perhaps or not known
    return stopped, stopped is None and (perhaps or begun is None)


class HeroicLogs:
    """Follows the logs of all games of Heroic's. `running` has the starts without an end, by the game, and `unknown` the logs that begin in a form that TGOS doesn't know."""

    def __init__(self) -> None:
        self.running: dict[str, Session] = {}
        self.unknown: set[Path] = set()
        self.known: dict[Path, tuple[int, int, int]] = {}
        self.over: dict[str, Session] = {}
        self.closed: dict[str, tuple[float, float, float, bool]] = {}      # of each game the start that has ended, when that was written, the end, and whether a script of the player's still ran then
        self.of: dict[str, tuple[str, int]] = {}                 # which log Heroic itself was writing when a start was seen first
        self.looked = False

    def look(self, home: Path) -> list[Session]:
        """The starts whose end was written since the last look; at the first look, all those with an end."""
        ended, known = [], {}
        for log in heroic_logs(home):
            try:
                st = os.lstat(log)
            except OSError:
                continue
            known[log] = st.st_ino, st.st_mtime_ns, st.st_size
            if self.known.get(log) == known[log]:
                continue
            s = heroic_start(log)
            (self.unknown.add if s is None and heroic_unknown(log) else self.unknown.discard)(log)
            if s is None:
                continue
            old = next((x for x in (self.running.get(s.app), self.over.get(s.app)) if x is not None and x.log == s.log and abs(x.start - s.start) < 1), None)
            if old is not None:                                  # the same start, with more in its log: it stays the same object
                vars(old).update(vars(s))
                s = old
            start, written, end, busy = self.closed.get(s.app, (0.0, 0.0, 0.0, False))
            again = (s.end is not None or busy) and abs(start - s.start) < 1      # its end was told already: a program's last words can come a moment later
            if again and busy:                                   # ... and what the player's script writes, as long as it runs
                self.closed[s.app] = start, s.wrote_end or written, end, s.end is None or s.heroic.busy
                s.end, s.wrote_end, s.heroic.script = end, written, True
            elif again and s.wrote_end > written + LAST_WORDS:   # ... but this late it is a game that was started twice, and both write into one log
                s.end, again = None if s.heroic.more else s.end, False
            if s.end is not None:
                self.running.pop(s.app, None)
                self.over[s.app] = s
                if not again:
                    self.closed[s.app] = s.start, s.wrote_end, s.end, s.heroic.busy
                    ended.append(s)
            elif not s.heroic.quiet and (not self.looked or old is not None or time.time() - s.start < RECENT):
                self.over.pop(s.app, None)
                self.running[s.app] = s
        self.known, self.looked = known, True
        self.unknown &= set(known)
        self._closed()
        return ended

    def _closed(self) -> None:
        """A start gets no end any more if Heroic was closed before the game and opened again: it writes a new log for itself then."""
        for app, s in list(self.running.items()):
            own = Path(s.log).parents[2] / "heroic.log"
            try:
                now = s.log, os.lstat(own).st_ino
            except OSError:
                continue
            seen, start = self.of.setdefault(app, (now, s.start))
            if start != s.start:
                self.of[app] = now, s.start
            elif seen != now:
                del self.running[app]
                del self.of[app]


def heroic_unknown(log: Path) -> bool:
    """Does this log have a form that TGOS doesn't know, as after a change in Heroic? An empty one, or half a line, is one that Heroic has just begun."""
    read = both_ends(log)
    return read is not None and len(read[0]) > 1 and not any(HEROIC_FIRST.fullmatch(x) or HEROIC_QUIET.match(x) or HEROIC_FIRST_STEPS.match(x) for x in read[0])


# --- Steam's folders ------------------------------------------------------------------------------------------------------------------------

@dataclass
class Installed:
    """Where a Steam game lies: its name, its folder, and its Proton folder (compatdata/<app>/pfx), each None when not there."""
    name: str = ""
    folder: Path | None = None
    prefix: Path | None = None
    gone: bool = False               # none of it is there, and Steam's list of its folders has the game in one that is gone: a drive that was unplugged or failed


def steam_logs(home: Path) -> list[Path]:
    return [r / "logs" / "gameprocess_log.txt" for r in steam_roots(home)]


def installed(home: Path, app: str) -> Installed:
    out, problems = Installed(), []
    if not re.fullmatch(r"\d{1,20}", app):
        return out
    for root in steam_roots(home):
        for lib in library_folders(root, problems, home):
            apps = steamapps_dir(lib)
            if apps is None:
                continue
            if out.prefix is None and (apps / "compatdata" / app / "pfx").is_dir():
                out.prefix = apps / "compatdata" / app / "pfx"
            if out.folder is not None:
                continue
            try:
                state = get_ci(read_vdf(apps / f"appmanifest_{app}.acf"), "AppState")
            except VdfError:
                continue
            if not isinstance(state, dict):
                continue
            name, folder = get_ci(state, "name"), get_ci(state, "installdir")
            out.name = clean(name, 120) if isinstance(name, str) else ""
            if isinstance(folder, str) and folder and "/" not in folder and folder not in (".", "..") and (apps / "common" / folder).is_dir():
                out.folder = apps / "common" / folder
    out.gone = not out.name and any(_on_a_lost_drive(root, app) for root in steam_roots(home))
    return out


def _on_a_lost_drive(root: Path, app: str) -> bool:
    for f in (root / "steamapps/libraryfolders.vdf", root / "config/libraryfolders.vdf"):
        try:
            top = get_ci(read_vdf(f), "libraryfolders")
        except (OSError, VdfError):
            continue
        for lib in top.values() if isinstance(top, dict) else ():
            path, apps = (get_ci(lib, "path"), get_ci(lib, "apps")) if isinstance(lib, dict) else (None, None)
            if isinstance(path, str) and path.startswith("/") and "\0" not in path and isinstance(apps, dict) and app in apps and steamapps_dir(Path(path)) is None:
                return True
    return False


# --- which anti-cheat a game brings ---------------------------------------------------------------------------------------------------------

# Names of files and folders that belong to one anti-cheat, in small letters. Only the names are looked at.
SHIPPED = (
    (re.compile(r"easyanticheat(_eos)?|easyanticheat_(eos_)?setup\.exe|start_protected_game\.exe"), "easy-anti-cheat"),
    (re.compile(r"battleye|beservice(_x64)?\.exe|belauncher\.ini"), "battleye"),
    (re.compile(r"eaanticheat\..*|__installer/eaanticheat"), "javelin"),
    (re.compile(r"anticheatexpert|ace-(base|setup|guard).*"), "ace"),
    (re.compile(r"gameguard|gamemon(64)?\.des"), "gameguard"),
    (re.compile(r"xigncode"), "xigncode"),
)
MAX_NAMES = 4000


def shipped_anti_cheats(folder: Path | None, depth: int = 5) -> list[str]:
    """The anti-cheats whose files lie in a game's folder, by name, a few folders deep. Files are not opened and links are not followed."""
    found: list[str] = []
    todo, seen = [(folder, 0)] if folder else [], 0
    while todo and seen < MAX_NAMES:
        here, level = todo.pop(0)
        try:
            with os.scandir(here) as names:
                for e in names:
                    seen += 1
                    if seen >= MAX_NAMES:
                        break
                    for pattern, ac in SHIPPED:
                        if ac not in found and pattern.fullmatch(e.name.lower()):
                            found.append(ac)
                    if level + 1 < depth and e.is_dir(follow_symlinks=False):
                        todo.append((Path(e.path), level + 1))
        except OSError:
            continue
    return found


# --- what the anti-cheat said ----------------------------------------------------------------------------------------------------------------

@dataclass
class Said:
    """One message of an anti-cheat or a launcher about this start, in its own words."""
    who: str                         # "Easy Anti-Cheat", "Epic's servers"
    ok: bool                         # it says that it started or let the player in
    words: str = ""                  # its words, cleaned; shown in quotation marks
    code: int | None = None


HOME_IN_PATH = re.compile(r"(?i)(?:[a-z]:)?[\\/]+(?:var[\\/]+home|home|users|run[\\/]+media|run[\\/]+user)[\\/]+[^\\/\s'\"]+")


def quoted(text: str, limit: int = 160) -> str:
    """Words from a log, ready to stand between quotation marks: they cannot close them and go on in TGOS's voice, and hold no name of a home directory."""
    return clean(HOME_IN_PATH.sub("~", QUOTES.sub("'", text[:4 * limit])), limit)


def eac_logs(prefix: Path | None) -> list[Path]:
    """Easy Anti-Cheat's launcher logs in a Proton folder, newest first. Only this account's own: the folder can lie on a drive that several people play from."""
    if prefix is None:
        return []
    base = prefix / "drive_c/users/steamuser/AppData/Roaming/EasyAntiCheat"
    out = []
    try:
        for product in list(os.scandir(base))[:50]:
            if not product.is_dir(follow_symlinks=False):
                continue
            for deployment in [product, *list(os.scandir(product.path))[:50]]:
                if deployment.is_dir(follow_symlinks=False):
                    p = Path(deployment.path) / EAC_LOG
                    try:
                        st = os.lstat(p)
                    except OSError:
                        continue
                    if stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid():
                        out.append((st.st_mtime, p))
    except OSError:
        pass
    return [p for _, p in sorted(out, key=lambda x: x[0], reverse=True)]


BEFORE, AFTER = 2, 2                 # seconds around a start within which a log's time still belongs to it: the launchers write whole seconds


def in_session(at: float, s: Session) -> bool:
    if s.clock_moved:                # written by the old clock soon after the start, or by the new one soon before the end
        return s.start - BEFORE <= at <= s.start + 300 or s.wrote_end - 300 <= at <= s.wrote_end + AFTER
    return s.start - BEFORE <= at <= (s.end if s.end is not None else time.time()) + AFTER


def eac_said(prefix: Path | None, s: Session) -> Said | None:
    """How Easy Anti-Cheat's launcher ended in this session, from its newest log. The log has to be of this session: opened in it, by the date in its first
    line (the other lines have only a time). Some games' logs lack that line (seen on a real PC); then the file must have been written last in this session."""
    for p in eac_logs(prefix)[:1]:
        try:
            changed = os.lstat(p).st_mtime
        except OSError:
            return None
        if changed < s.start - BEFORE and not s.clock_moved:
            return None                                    # of an earlier start
        lines, opened = tail(p, 512 * 1024), None
        for i in range(len(lines) - 1, -1, -1):            # a log that several starts share: only the newest start's lines
            m = EAC_OPEN.search(lines[i][:MAX_LINE])
            if m:
                opened, lines = utc_seconds(f"{m[1]}T{m[2]}"), lines[i:]
                break
        if not in_session(changed if opened is None else opened, s):
            return None                                    # of a later start
        for line in reversed(lines):
            m = EAC_RESULT.search(line[:MAX_LINE])
            if m:
                return Said("Easy Anti-Cheat", int(m[1]) == EAC_LOADED, quoted(m[2]), int(m[1]))
    return None


FORTNITE_LOGS = "compat/compatdata/Fortnite/pfx/drive_c/users/steamuser/AppData/Local/FortniteGame/Saved/Logs"
FORTNITE_LOGS_READ = 4
FORTNITE_LOG = re.compile(r"FortniteGame(-backup-[0-9.-]{8,30})?\.log")          # the last start's, and those before it
UNREAL_TIME = re.compile(r"\[(\d{4})\.(\d\d)\.(\d\d)-(\d\d)\.(\d\d)\.(\d\d):\d{3}\]")   # UTC, at the start of a line
UNREAL_CLOSED = re.compile(r"\]LogExit: (?:Display: )?Game engine shut down")


@dataclass
class OwnLog:
    """What the game's own log says about one session."""
    said: Said | None = None
    closed: float = 0.0              # when the game shut itself down in order, else 0: after that nothing of it can be a crash of the game


def fortnite_says(home: Path, s: Session) -> OwnLog:
    """Fortnite's own log of this session: what Epic's servers answered about this PC (the last word counts), and whether the game shut down in order."""
    logs = []
    for base in EPIC_HOMES:
        try:
            with os.scandir(home / base / FORTNITE_LOGS) as names:
                logs += [(e.stat(follow_symlinks=False).st_mtime, Path(e.path)) for e in islice(names, MAX_NAMES) if FORTNITE_LOG.fullmatch(e.name)]
        except OSError:
            continue
    out = OwnLog()
    # Written after this start, the oldest first. Each start has a log of its own, and the next start puts it aside: whether that keeps its time is not known.
    for _, p in sorted(x for x in logs if x[0] >= s.start - BEFORE)[:FORTNITE_LOGS_READ]:
        mine = False
        for line in reversed(tail(p)):
            t = UNREAL_TIME.match(line)
            at = utc_seconds("{}-{}-{}T{}:{}:{}".format(*t.groups())) if t else None
            if at is None or not in_session(at, s):
                continue
            mine = True
            if UNREAL_CLOSED.search(line[:200]):
                out.closed = out.closed or at
            m = SANCTION.search(line[:MAX_LINE])
            if m:
                out.said = Said("Fortnite", m[3] == "no", quoted(m[0]), int(m[2]))
                break
        if mine:
            break
    return out


# --- crashes that systemd recorded ------------------------------------------------------------------------------------------------------------

# In the words of somebody who does not write programs: each goes on after "signal 11: ".
SIGNALS = {4: "the program used an instruction that this processor doesn't know", 5: "the program stopped itself at an error", 6: "the program gave up by itself",
           7: "the program couldn't read its own data", 8: "the program tried an impossible calculation", 11: "the program used a wrong memory address"}
COREDUMP = "MESSAGE_ID=fc2e22bc6ee647b6b90729ab34a250b1"          # systemd: SD_MESSAGE_COREDUMP
CRASH_FIELDS = "COREDUMP_PID,COREDUMP_SIGNAL,COREDUMP_USER_UNIT,COREDUMP_COMM,COREDUMP_EXE,COREDUMP_TIMESTAMP"
EPIC_ITSELF = re.compile(r"(?i)epic.?games.?laun|webkit")     # the launcher's own processes: the AppImage, its program, and the parts that draw its window
AT_THE_END = 2 * 60                 # seconds: a crash that was recorded within this time before a game's end may be its end


def named_like(s: Session, comm: str) -> bool:
    """Epic's log has no process numbers, but some games are called there as their program is: Fortnite's is FortniteClient-Win64-Shipping.exe."""
    return s.launcher == "epic" and len(s.app) >= 4 and comm.lower().startswith(s.app.lower()[:15])


@dataclass
class Crash:
    """What systemd's list of crashes says about one session."""
    signal: int | None = 0           # of a crash at the session's end; 0: none is recorded, None: TGOS could not look
    earlier: float = 0.0             # when one of its processes crashed before that, else 0
    at: float = 0.0                  # when the crash at the end was recorded, 0 if that is not known


@dataclass
class Output:
    returncode: int | None           # None: it was stopped at the limit of `most` bytes, and `stdout` is the beginning
    stdout: str


def run_bounded(argv: list[str], seconds: float = JOURNAL_SECONDS, most: int = JOURNAL_BYTES) -> Output:
    """Runs a program and reads at most `most` bytes of what it prints, then ends it. A journal can hold gigabytes: whatever journalctl prints, this program
    never holds more than that (a script that loaded days of a journal at once used up a PC's memory in the middle of a game, 2026-12-22)."""
    got, size, until = [], 0, time.monotonic() + seconds
    with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL) as p:
        try:
            while size < most:
                left = until - time.monotonic()
                if left <= 0 or not select.select([p.stdout], [], [], left)[0]:
                    raise subprocess.TimeoutExpired(argv, seconds)
                data = os.read(p.stdout.fileno(), min(1 << 16, most - size))
                if not data:
                    return Output(p.wait(timeout=max(0.1, until - time.monotonic())), b"".join(got).decode("utf-8", "replace"))
                got.append(data)
                size += len(data)
            return Output(None, b"".join(got).decode("utf-8", "replace"))
        finally:
            if p.poll() is None:
                p.kill()


def crash_of(s: Session, run=run_bounded) -> Crash:
    """The crash that ended this session, from the journal's records of systemd-coredump. A record of a Steam game belongs to the session if its process is one
    that Steam listed, or if it ran in the unit that Steam makes for the game. Epic's launcher makes none: the game runs in the launcher's own unit, which has
    the launcher's name, or the game's if the player opened the launcher with the game's desktop icon (seen on a real PC). So there both units count unless it was the launcher
    itself that crashed, and anywhere the name of the process, which for Fortnite begins with the game's. In a Flatpak the numbers are the sandbox's own.
    journalctl itself picks the records: this message only, of this account only (an administrator's journalctl shows everybody's, and another person can play the same game),
    of the session's time only, the newest first and not more than JOURNAL_RECORDS."""
    if s.clock_moved or (s.flatpak and not s.heroic):
        return Crash(None)
    units = re.compile(rf"app-steam-app{re.escape(s.app)}-\d+\.scope" if s.launcher == "steam" else rf"app-(?:{re.escape(s.app)}|(?i:[^@]*epic[^@]*))@[0-9a-f]+\.service")
    end = s.end if s.end is not None else time.time()
    try:
        r = run(["journalctl", "--quiet", "--no-pager", "--reverse", f"--lines={JOURNAL_RECORDS}", "--output=json", f"--output-fields={CRASH_FIELDS}",
                 f"--since=@{int(max(s.start, end - JOURNAL_BACK))}", f"--until=@{int(end) + 60}", COREDUMP, f"COREDUMP_UID={os.getuid()}"])
    except (OSError, ValueError, subprocess.SubprocessError):
        return Crash(None)
    if r.returncode not in (0, None):                     # also 1: journalctl ends with 0 when nothing matches
        return Crash(None)
    lines, earlier = r.stdout.splitlines(), 0.0
    for line in lines[:JOURNAL_RECORDS]:
        try:
            row = json.loads(line)
        except (ValueError, RecursionError):
            continue
        if not isinstance(row, dict):
            continue
        pid, sig, unit, comm, exe, at, written = (row.get(k) for k in (*CRASH_FIELDS.split(","), "__REALTIME_TIMESTAMP"))
        pid, sig, at, written = (int(x) if isinstance(x, str) and re.fullmatch(r"[0-9]{1,17}", x) else None for x in (pid, sig, at, written))
        at = at or written                                # when it crashed. The record comes later: the memory of a large game is saved first
        if at is not None and at / 1e6 < s.start - BEFORE:
            continue                                      # of the start before this one
        unit, comm, exe = (x if isinstance(x, str) else "" for x in (unit, comm, exe))
        named = heroics_crash(s, unit, comm, exe, at / 1e6 if at is not None else None) if s.heroic else named_like(s, comm) and not unit.startswith("app-steam-app")
        if not sig or not (pid in s.pids or named or (not s.heroic and units.fullmatch(unit) and not EPIC_ITSELF.match(comm))):
            continue
        if at is None or s.end is None or at / 1e6 >= s.end - (JOURNAL_BACK if s.heroic and s.heroic.script and s.signal == sig and not s.heroic.by_wine else min(AT_THE_END, max(30.0, s.lasted / 2))):
            # of a short start, only its second half. If the shell wrote that the game crashed with this signal and a script of the player's ran after it, this is that crash, however long the script took
            return Crash(sig, 0.0, at / 1e6 if at else 0.0)
        earlier = earlier or at / 1e6
    if r.returncode is None or len(lines) >= JOURNAL_RECORDS:
        return Crash(None)                                # there were more than were read: TGOS cannot say that there was none
    return Crash(0, earlier)
