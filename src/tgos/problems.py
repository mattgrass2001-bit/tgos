"""Saved reports about something that went wrong on this PC, in plain words (format tgos-problem/1; D-255).

One report is one JSON file and, beside it, the same or more as plain text (`<id>.txt`). Two programs write them:

* `tgos why --check` (tgos.whygame), as the player: a game that quit at its start or was refused by its anti-cheat. Folder
  ~/.local/state/tgos/problems, kind "game_quit". And, in the same folder, a graphics card that stopped answering (tgos.graphics), kind "graphics", and any other
  program that crashed (tgos.whyprogram), kind "program".
* the PC's crash report, as root: a crash of the whole system. Folder /var/lib/tgos/problems, kind "system_crash". Its text file is the
  cleaned kernel log and only an administrator can read it.

The dashboard's page Problems and `tgos why` read both. A report of root is taken only from a folder and a file that nobody else can
write, as the platform status is (sources.read_root_json). Every string in a report is data: it is made printable and short before it is shown,
and nothing in it is run or opened.

Fields: format, kind, id, time (UTC, "2026-12-22T21:30:00Z"), boot_id ("" if unknown), title, summary, sections: a list of {"heading", "lines"}.
Unknown fields are ignored."""
from __future__ import annotations

import contextlib
import datetime as dt
import functools
import json
import locale
import os
import re
import stat
import tempfile
import time
import zlib
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .evidence import strict_json_loads
from .games import clean, shown_path

FORMAT = "tgos-problem/1"
KINDS_OF_USER, KINDS_OF_ROOT = ("game_quit", "graphics", "program"), ("system_crash",)
KINDS = KINDS_OF_USER + KINDS_OF_ROOT
LATER = re.compile(r"[a-z][a-z_]{0,40}")                # a kind that this version doesn't know: a later one wrote it, and somebody went back. It is shown by its title and its words
LATER_FORMAT = re.compile(r"tgos-problem/[0-9]{1,4}")
SYSTEM_DIR = Path("/var/lib/tgos/problems")
USER_DIR = Path(".local/state/tgos/problems")      # below the home directory, or below $XDG_STATE_HOME
ID = re.compile(r"[A-Za-z0-9-]{1,64}")
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z", re.ASCII)
MAX_FILE = 64 * 1024
MAX_FILES = 200              # per folder; a folder with more shows the newest by name, which holds the time
KEEP = 50                    # the player's own reports that stay
KEEP_PROGRAMS, KEEP_OF_ONE_PROGRAM = 15, 3      # ... and beside them those about other programs: some crash each day, and the reports about games stay
KEEP_OF_ONE = 10             # ... and of them those about one game: one that restarts again and again does not push the others out
OLDEST, AHEAD = 1577836800.0, 86400.0      # 2020, and a day from now: a report's time lies between them, or it is not read
MAX_TITLE, MAX_SUMMARY, MAX_LINE = 160, 800, 600
MAX_SECTIONS, MAX_LINES = 12, 60
SHOWN = 30                   # reports on the dashboard's page; the newest of root's are always among them
SHOWN_OF_ROOT = 5
CLOSED = "the folder with "      # how the line about a folder that can't be read begins; the other lines are about one report
NEW = ".new-"                 # how the name of a file begins until it is written whole
ABOUT = ("When a program crashes, TGOS reads what the system recorded about it. When a game from Steam or Epic's launcher closes, it also looks at what the launcher, the anti-cheat and the graphics driver "
         "wrote down, and at its own security checks. It only reads records and never touches a program or a game. A game from another launcher, like Heroic or Lutris, shows up here when the system recorded a crash: "
         "else look for a log in the launcher itself. Crashes of the system's own services, like Bluetooth or the network, aren't listed. TGOS says so when it's a guess, and when it doesn't know.")


@dataclass
class Section:
    heading: str
    lines: list[str] = field(default_factory=list)


@dataclass
class Problem:
    kind: str
    id: str
    time: str
    title: str
    summary: str
    sections: list[Section] = field(default_factory=list)
    boot_id: str = ""
    format: str = FORMAT
    # Set by read_folder() and save(), never written:
    text_file: str = ""              # where the text beside it lies
    text_readable: bool = True       # False: an administrator can read it (a kernel log)
    by_root: bool = False
    written: float = 0.0             # when the file was written

    def to_json(self) -> dict:
        d = asdict(self)
        for k in ("text_file", "text_readable", "by_root", "written"):
            d.pop(k)
        return d


def make_id(prefix: str, when: float) -> str:
    """An id that sorts by its time: "game-20261222T213000Z-warzone". `prefix` may hold a word for the end after a "/"."""
    head, _, tail = prefix.partition("/")
    stamp = dt.datetime.fromtimestamp(when, dt.timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    if any(c.isalnum() and not c.isascii() for c in tail):         # nothing or little of such a name is left below, so a number stands for it
        tail = f"{zlib.crc32(tail.encode('utf-8', 'replace')):08x} {tail}"
    tail = re.sub(r"[^a-z0-9]+", "-", tail.lower()).strip("-")
    return f"{head}-{stamp}{f'-{tail}' if tail else ''}"[:64].rstrip("-")


def utc(when: float) -> str:
    return dt.datetime.fromtimestamp(when, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def seconds(text: str) -> float:
    """The time of a report as seconds since 1970; 0 for one that names no real day."""
    try:
        return dt.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc).timestamp()
    except (ValueError, OverflowError):
        return 0.0


MONTHS = "January February March April May June July August September October November December".split()


@functools.cache
def half_days() -> bool:
    """Does the region that is set on this PC write 11:36 PM, as the clock of its bar does? The languages of the system say it in their own format of a time."""
    before = locale.setlocale(locale.LC_TIME)
    try:
        locale.setlocale(locale.LC_TIME, "")
        return any(sign in locale.nl_langinfo(locale.T_FMT) for sign in ("%r", "%p", "%I", "%l"))
    except locale.Error:                                            # a region that this system has no files of
        return False
    finally:
        locale.setlocale(locale.LC_TIME, before)


def clock(at: float, seconds_too: bool = False) -> str:
    """23:36, or 11:36 PM: every time that a person reads."""
    t = time.localtime(at)
    rest = f"{t.tm_min:02}" + (f":{t.tm_sec:02}" if seconds_too else "")
    return f"{t.tm_hour % 12 or 12}:{rest} {'PM' if t.tm_hour >= 12 else 'AM'}" if half_days() else f"{t.tm_hour:02}:{rest}"


def local_time(text: str) -> str:
    """The time of a report as the clock on the wall showed it: "December 28, 2026 at 11:36 PM"."""
    at = seconds(text)
    try:
        t = dt.datetime.fromtimestamp(at)
        return f"{MONTHS[t.month - 1]} {t.day}, {t.year} at {clock(at)}" if at else "at an unknown time"
    except (ValueError, OverflowError, OSError):                    # a year that this PC's time zone leads out of the calendar
        return "at an unknown time"


def user_dir(home: Path, env=os.environ) -> Path:
    state = env.get("XDG_STATE_HOME")
    return Path(state) / "tgos" / "problems" if state and Path(state).is_absolute() else home / USER_DIR


def where(p: Problem, home: Path) -> str:
    """Where the text of a report lies, for the page: a kernel log is for administrators. "" if it's gone: the page has the same words and copies them."""
    if not p.text_file:
        return ""
    path = shown_path(p.text_file, home)
    return f"As text: {path}" if p.text_readable else f"The technical log is in {path}. An administrator can read it."


def written_by(p: Problem) -> str:
    """Who saved a report. A program that runs as the player can write into the player's folder, so the page says which one it is from."""
    return "Saved by the system." if p.by_root else "Saved in your own folder."


def to_show(found: list[Problem], limit: int = SHOWN) -> list[Problem]:
    """The newest `limit` reports, the newest few of root's always among them."""
    first = [p for p in found if p.by_root][:SHOWN_OF_ROOT]
    rest = [p for p in found if not any(p is x for x in first)][:limit - len(first)]
    return [p for p in found if any(p is x for x in (*first, *rest))]


def as_text(p: Problem) -> str:
    """A report as a player reads it in a terminal or a text file."""
    out = [p.title, "=" * min(len(p.title), 100), local_time(p.time), "", p.summary]
    for s in p.sections:
        out += ["", s.heading, "-" * min(len(s.heading), 100), *[f"  {line}" for line in s.lines]]
    return "\n".join(out) + "\n"


# --- reading -----------------------------------------------------------------------------------------------------------------------------

def parse(data: object, file_id: str) -> Problem:
    """One report from its JSON object, every text cleaned and cut. ValueError if it is not a report of this format, or not of this file."""
    if not isinstance(data, dict) or not isinstance(data.get("format"), str) or not LATER_FORMAT.fullmatch(data["format"]):
        raise ValueError(f"not a report of the format {FORMAT}")
    if data.get("id") != file_id or not isinstance(file_id, str) or not ID.fullmatch(file_id):
        raise ValueError("its id is not the file's name")
    kind, when = data.get("kind"), data.get("time")
    if not isinstance(kind, str) or not LATER.fullmatch(kind):
        raise ValueError("of an unknown kind")
    if not isinstance(when, str) or not TIME.fullmatch(when):
        raise ValueError("it has no time")
    # Root wrote its report on this PC: a time ahead of now means only that the clock was wrong, then or now (E-760).
    if seconds(when) < OLDEST or kind not in KINDS_OF_ROOT and seconds(when) > time.time() + AHEAD:
        raise ValueError("its time is not a possible one")
    title, summary = data.get("title"), data.get("summary")
    if not isinstance(title, str) or not isinstance(summary, str) or not clean(title, MAX_TITLE):
        raise ValueError("it has no title or summary")
    sections = []
    raw = data.get("sections")
    for s in (raw if isinstance(raw, list) else [])[:MAX_SECTIONS]:
        if not isinstance(s, dict) or not isinstance(s.get("heading"), str) or not isinstance(s.get("lines"), list):
            continue
        lines = [clean(x, MAX_LINE) for x in s["lines"][:MAX_LINES] if isinstance(x, str)]
        sections.append(Section(clean(s["heading"], MAX_TITLE), lines))
    boot = data.get("boot_id")
    return Problem(kind, file_id, when, clean(title, MAX_TITLE), clean(summary, MAX_SUMMARY), sections,
                   boot if isinstance(boot, str) and re.fullmatch(r"[0-9a-f-]{36}", boot) else "")


def _open_folder(folder: Path, owner: int) -> int | None:
    """The folder, None if it is not there. OSError or ValueError unless it is a real one that belongs to `owner` and that nobody else can write."""
    try:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except FileNotFoundError:
        return None
    st = os.fstat(fd)
    if st.st_uid == owner and not st.st_mode & 0o022:
        return fd
    os.close(fd)
    raise ValueError("it belongs to another user" if st.st_uid != owner else "others can change what's in it")


def read_folder(folder: Path, owner: int, by_root: bool = False) -> tuple[list[Problem], list[str]]:
    """The reports in one folder, and what could not be read. Links are not followed; a file of another owner, or one that others can write,
    is not a report. A folder like that is not read either."""
    try:
        fd = _open_folder(folder, owner)
    except (OSError, ValueError) as exc:
        whose = "the system's" if by_root else "your"
        return [], [f"{CLOSED}{whose} reports: {clean(getattr(exc, 'strerror', None) or str(exc), 120)}"]
    if fd is None:
        return [], []
    found, bad = [], []
    try:
        names = set(os.listdir(fd))
        for name in sorted((n for n in names if n.endswith(".json") and ID.fullmatch(n[:-5])), key=_age, reverse=True)[:MAX_FILES]:
            try:
                one = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC, dir_fd=fd)
                with os.fdopen(one, "rb") as f:
                    st = os.fstat(f.fileno())
                    if not stat.S_ISREG(st.st_mode) or st.st_uid != owner or st.st_mode & 0o022:
                        raise ValueError("not a file that only its writer can change")
                    raw = f.read(MAX_FILE + 1)
                if len(raw) > MAX_FILE:
                    raise ValueError("too large")
                p = parse(strict_json_loads(raw.decode("utf-8")), name[:-5])
                if p.kind in (KINDS_OF_USER if by_root else KINDS_OF_ROOT):         # each folder has one writer, and that one writes only its own kinds
                    raise ValueError("a report of this kind does not belong in this folder")
            except (OSError, ValueError) as exc:
                bad.append(f"{clean(name)}: {clean(getattr(exc, 'strerror', None) or str(exc), 120)}")
                continue
            p.by_root, p.written = by_root, st.st_mtime
            if f"{p.id}.txt" in names:
                p.text_file = str(folder / f"{p.id}.txt")
                p.text_readable = os.access(f"{p.id}.txt", os.R_OK, dir_fd=fd)
            found.append(p)
    except OSError as exc:
        bad.append(clean(exc.strerror or str(exc)))
    finally:
        os.close(fd)
    return found, bad


def _age(name: str) -> str:
    """What sorts the files of one folder by time: the stamp in the id, wherever it stands."""
    m = re.search(r"[0-9]{8}T[0-9]{6}Z", name)
    return m.group(0) if m else ""


def read_all(home: Path, env=os.environ, system: Path = SYSTEM_DIR, root: int = 0) -> tuple[list[Problem], list[str]]:
    """The player's own reports and root's, newest first."""
    mine, bad = read_folder(user_dir(home, env), os.geteuid())
    theirs, more = read_folder(system, root, by_root=True)
    now = utc(time.time() + AHEAD)
    behind = sum(p.time > now >= utc(p.written) for p in theirs) > 1        # the clock is wrong now, as with an empty battery, and not the reports

    def order(p: Problem) -> tuple[str, ...]:
        """By its time. One from a day when the clock was years ahead would be the newest for years: it stands where its file was written, or last if that was no better."""
        if behind:
            return p.time, p.id
        return next((at for at in (p.time, utc(p.written)) if at <= now), ""), p.time, p.id
    return sorted(mine + theirs, key=order, reverse=True), bad + more


def files(home: Path, env=os.environ) -> list[tuple[str, int]]:
    """The reports in both folders by name and time of writing, unread. An open page compares two looks: a new report belongs on it."""
    out = []
    for folder in (user_dir(home, env), SYSTEM_DIR):
        with contextlib.suppress(OSError):
            out += sorted((x.path, x.stat(follow_symlinks=False).st_mtime_ns) for x in os.scandir(folder) if x.name.endswith(".json"))
    return out


# --- writing the player's own ------------------------------------------------------------------------------------------------------------

def _write(folder: Path, name: str, data: bytes, sync: bool = False) -> None:
    fd, tmp = tempfile.mkstemp(prefix=NEW, dir=folder)     # mode 0600
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            if sync:
                f.flush()
                os.fsync(f.fileno())
        os.replace(tmp, folder / name)
    except OSError:
        os.unlink(tmp)
        raise


def sync_folder(folder: Path) -> None:
    """Wait until the disk has the names of the files in this folder too: a file that is synced is still lost with its name."""
    with contextlib.suppress(OSError):
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)


def save(p: Problem, folder: Path, keep: int = KEEP, sync: bool = False) -> Path:
    """Write a report and its text (`sync`: and wait for the disk, because the PC may be switched off next), and remove the player's oldest ones beyond `keep`, and beyond KEEP_OF_ONE of the same game. Those about other programs are
    counted by themselves. The new one always
    stays, and one with a time in the future goes first. Returns the JSON file."""
    if not ID.fullmatch(p.id) or p.kind not in KINDS:
        raise ValueError(f"not an id, or not a kind: {p.id!r}, {p.kind!r}")
    data = json.dumps(p.to_json(), indent=1, ensure_ascii=False).encode("utf-8", "replace")
    parse(strict_json_loads(data.decode("utf-8")), p.id)            # what the reader would refuse is not written
    if len(data) > MAX_FILE:
        raise ValueError("too large")
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    _write(folder, f"{p.id}.txt", as_text(p).encode("utf-8", "replace"), sync)   # first, so that a report never names a text that is not there
    _write(folder, f"{p.id}.json", data, sync)
    if sync:
        sync_folder(folder)
    p.text_file = str(folder / f"{p.id}.txt")
    names = os.listdir(folder)
    for n in names:
        with contextlib.suppress(OSError):                           # what a check that was killed left half written; not what another one writes right now
            if n.startswith(NEW) and time.time() - os.lstat(folder / n).st_mtime > 3600:
                os.unlink(folder / n)
    ids = {n.rsplit(".", 1)[0] for n in names if n.endswith((".json", ".txt")) and ID.fullmatch(n.rsplit(".", 1)[0]) and _age(n)} - {p.id}
    limit = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(time.time() + AHEAD))
    newest = sorted(ids, key=lambda n: ("" if _age(n) > limit else _age(n), n), reverse=True)
    of = lambda n: n.partition(_age(n))[::2]  # noqa: E731 - what stands before the time and after it: the kind, and the game where its name has Latin letters
    program = lambda n: n.startswith("program-")  # noqa: E731
    if program(p.id):
        keep = min(keep, KEEP_PROGRAMS)
    newest = [n for n in newest if program(n) == program(p.id)]
    same = [n for n in newest if of(n) == of(p.id)]
    for old in {*newest[max(0, keep - 1):], *same[(KEEP_OF_ONE_PROGRAM if program(p.id) else KEEP_OF_ONE) - 1:]}:
        for end in (".json", ".txt"):
            (folder / f"{old}{end}").unlink(missing_ok=True)
    return folder / f"{p.id}.json"


def remove(folder: Path, told) -> None:
    """Take away the player's own reports of which `told(report)` is true: a newer one says the same and more."""
    for p in read_folder(folder, os.geteuid())[0]:
        if told(p):
            for end in (".json", ".txt"):
                (folder / f"{p.id}{end}").unlink(missing_ok=True)
