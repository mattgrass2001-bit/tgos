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
* Easy Anti-Cheat, `anticheatlauncher.log` in the game's Proton folder: how its launcher ended, with a number and words.
* Fortnite's own log: "Sanction state updated", Epic's servers' answer about the PC.

Everything read here can be written by a game. So every text that is kept is cut and cleaned, every file is read up to a limit, links are not
followed, and no text decides more than which sentence a player reads."""
from __future__ import annotations

import json
import os
import re
import select
import stat
import subprocess
import time
from dataclasses import dataclass, field
from itertools import islice
from pathlib import Path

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
class Session:
    """One start of a game, from its launcher's log."""
    launcher: str                    # steam | epic
    app: str                         # Steam's app id, Epic's AppName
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
    launched: bool = True            # Steam's log: the line with the launch command was there, so this is a start for certain
    flatpak: bool = False            # its launcher runs in a Flatpak: the process numbers in its log are the sandbox's own
    first: int = 0                   # Steam's log: the process whose exit code is the game's
    code_at: float = 0.0             # ... and when it ended: the others can live on for a while
    ran_proton: str = ""             # the folder of the Proton version that ran it, as Steam wrote it: "Proton - Experimental"
    use_proton: str = ""             # the Proton version that Valve chose for the game, by the game list (tgos.whygame.gather fills it in)
    native: bool = False             # the game has a Linux version, and that is the one to play, by the game list (the same)

    @property
    def lasted(self) -> float:
        return max(0.0, (self.end if self.end is not None else self.start) - self.start)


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
PROTON_FOLDER = re.compile(r"/([^/\"']{1,80})[\"']?/proton[\"']? ")
ONE_LAUNCH = 5                      # seconds within which a second command belongs to the same start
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
            if command and "/proton" in command:
                s.proton = True
                if v := PROTON_FOLDER.search(command):
                    s.ran_proton = v[1]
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


# --- Steam's folders ------------------------------------------------------------------------------------------------------------------------

@dataclass
class Installed:
    """Where a Steam game lies: its name, its folder, and its Proton folder (compatdata/<app>/pfx), each None when not there."""
    name: str = ""
    folder: Path | None = None
    prefix: Path | None = None       # it can also be one that this person may not look into
    in_place: bool = False           # the Proton folder is in the library that has the game, so this game uses it, and not one that another library kept
    gone: bool = False               # none of it is there, and Steam's list of its folders has the game in one that is gone: a drive that was unplugged or failed


def steam_logs(home: Path) -> list[Path]:
    return [r / "logs" / "gameprocess_log.txt" for r in steam_roots(home)]


def _prefix(apps: Path, app: str) -> Path | None:
    p = apps / "compatdata" / app / "pfx"
    try:
        return p if stat.S_ISDIR(p.stat().st_mode) else None
    except PermissionError:                                       # another account's, and closed: whygame.whose says so
        return p
    except OSError:
        return None


def installed(home: Path, app: str) -> Installed:
    out, problems = Installed(), []
    if not re.fullmatch(r"\d{1,20}", app):
        return out
    for root in steam_roots(home):
        for lib in library_folders(root, problems, home):
            apps = steamapps_dir(lib)
            if apps is None:
                continue
            prefix = _prefix(apps, app)
            if out.prefix is None:
                out.prefix = prefix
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
            out.prefix, out.in_place = prefix or out.prefix, prefix is not None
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
    return look_for_anti_cheats(folder, depth)[0]


def look_for_anti_cheats(folder: Path | None, depth: int = 5) -> tuple[list[str], bool]:
    """(the same, whether all of these folders were looked at: a game can have more names than MAX_NAMES)"""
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
    return found, folder is not None and seen < MAX_NAMES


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
CRASH_FIELDS = "COREDUMP_PID,COREDUMP_SIGNAL,COREDUMP_USER_UNIT,COREDUMP_COMM,COREDUMP_TIMESTAMP"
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
    if s.flatpak or s.clock_moved:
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
        pid, sig, unit, comm, at, written = (row.get(k) for k in (*CRASH_FIELDS.split(","), "__REALTIME_TIMESTAMP"))
        pid, sig, at, written = (int(x) if isinstance(x, str) and re.fullmatch(r"[0-9]{1,17}", x) else None for x in (pid, sig, at, written))
        at = at or written                                # when it crashed. The record comes later: the memory of a large game is saved first
        if at is not None and at / 1e6 < s.start - BEFORE:
            continue                                      # of the start before this one
        unit, comm = (x if isinstance(x, str) else "" for x in (unit, comm))
        named = named_like(s, comm) and not unit.startswith("app-steam-app")
        if not sig or not (pid in s.pids or named or (units.fullmatch(unit) and not EPIC_ITSELF.match(comm))):
            continue
        if at is None or s.end is None or at / 1e6 >= s.end - min(AT_THE_END, max(30.0, s.lasted / 2)):      # of a short start, only its second half
            return Crash(sig, 0.0, at / 1e6 if at else 0.0)
        earlier = earlier or at / 1e6
    if r.returncode is None or len(lines) >= JOURNAL_RECORDS:
        return Crash(None)                                # there were more than were read: TGOS cannot say that there was none
    return Crash(0, earlier)
