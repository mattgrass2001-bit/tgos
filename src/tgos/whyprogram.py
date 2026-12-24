"""Any program that crashes, not only a game: one notice in plain words, with the cause where there is evidence of one (E-810, D-405).

tgos.whygame explains the games whose launcher writes down when they start and end. This module needs no launcher and no list of programs: systemd records every crash on the PC
(systemd-coredump), with the name of the program, its signal and the unit that it ran in. The desktop gives each program that a person starts such a unit, named after its entry in the app menu.

Who is told, and of what:

* a program that a person started and that is gone: Firefox, a tool in the home folder, a game from any launcher.
* not a part of a program that goes on, such as the graphics process of a browser; not what runs in the background; not what was started in a terminal, which says it itself, or in a container.
* not a crash of a game that tgos.whygame tells: there is one message for each crash.
* not a program that was ended from outside: systemd ends one that is slow to close and KDE one that doesn't respond, both with the signal of a program that gives up. And not one that crashed while the
  session was ending, or while it cleaned up after its work: its window was gone already. The last is saved, without a notice.
* the desktop's own programs that a person sees go: the windows (KWin), the part for Steam and most games (Xwayland), the taskbar (Plasma). KWin's own message about Xwayland is switched off in the image,
  because it says no more than that name. A program that the system closed because the memory was full has KDE's message "Memory Shortage Avoided", so TGOS shows none (D-282).

A program that ends with an error code without crashing is not told: a dialog that is canceled does the same. A Windows program can crash without a record, because Wine catches the fault.

Of the PC it reads systemd's journal, the entries of the app menu, and what systemd knows about a unit. As in tgos.whygame, no program is opened, traced or signalled (D-256), every text of a program is
cleaned and stands in quotation marks, and a cause that is only likely is called that."""
from __future__ import annotations

import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import zlib
from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import gamelogs, graphics, problems
from .gamelogs import Record
from .games import clean
from .problems import Problem, Section

SETTLE = 6                # seconds after the last crash before the check begins: programs that crash together are one message
LONGEST = 30              # ... but no longer than this after the first one
EARLIER = 60              # seconds before the first one in which the desktop's own crash can have been written down: saving the memory of a large program takes longer
LOG_LATE = 20             # seconds after the end of a game's unit in which Steam's log must have it too
ASK = 300                 # seconds between two questions whether the unit of a game still runs; the first ones come sooner
AT_LOGIN, ANEW = 15, 45   # so many seconds before its own start the watcher looks for crashes: at a login, and when systemd has started it again (RestartSec=30)
MANY, MANY_SECONDS, QUIET = 6, 600, 60        # after so many checks in ten minutes the next one waits a minute: a service can crash and start again for ever
GOING = 5, 4              # seconds between two looks at a program that seems to go on, and how many: its other processes can take a while to end
AGAIN = 3600              # seconds in which a second crash of the same program is only saved: some crash whenever they are closed
A_DAY = 3                 # ... and so many of its crashes are told in a day
TOGETHER = 10             # seconds: several processes of one program that crash within them are one crash
AT_ONCE = 4               # messages about programs in ten minutes
ON_DAYS, DAYS = 3, 14     # on the third day of so many that a program is told, the notice says that it is the last: whoever can't do without the program knows it by now
OPEN = 120                # seconds in which Epic's launcher can still write down that a game has ended: it waits until everything of the game has closed
STALE = 3600              # a notice that waited behind a full screen for longer than this is not shown any more
CLOSING_TIME = 150        # seconds after systemd was asked to stop a unit in which a crash in it belongs to that
ENDED = 30                # ... and after somebody ended a program that didn't respond, in which a crash of another process of it does
WOKE = 60                 # seconds after the PC woke up
MEMORY = 60               # ... after another program was closed because the memory was full
CARD = 60                 # ... after the graphics card stopped responding
WEEK = 7 * 24 * 3600      # how far back `tgos why firefox` looks
SIGQUIT = 3               # Ctrl+\\ in a terminal: that is somebody's wish, not a crash
INSTANCE = re.compile(r"program-([0-9]{1,12})-([0-9]{1,12})")
UNIT = re.compile(r"app-flatpak-(?P<flatpak>.+)-\d+\.scope|(?:app-(?:gnome-|glib-)?|dbus-:[0-9.]+-)(?P<id>.+?)(?:@(?P<how>[0-9a-z]+)\.service|-(?:\d+|[0-9a-f]{32})\.scope|\.service)")
MAX_ENTRY = 64 * 1024
# The desktop's own programs, by the kernel's name for them: in what order they count if several crash together, and which unit starts them again.
DESKTOP = {"kwin_wayland": "plasma-kwin_wayland.service", "Xwayland": "plasma-kwin_wayland.service", "plasmashell": "plasma-plasmashell.service"}
OWN_WINDOW = ("firefox", "thunderbird", "librewolf", "zen", "floorp", "waterfox")      # these open a window about their crash themselves: while it's open, the program's unit still runs
WINDOWS, GAME, PROGRAM = "A Windows program", "A game", "A program"                  # what a program is called whose name nobody wrote down
HOLDS_OTHERS = re.compile(r"(?:python|java|node|electron|mono|dotnet|ruby|perl|bash|dash|zsh|fish|sh|wine|bwrap|AppRun|ld-linux)[0-9.]*(?:[-.].*)?")      # what runs another program: then the kernel's name says more
OF_PLAYER = re.compile(r"/(?:var/)?home/|/run/media/|/media/|/(?:var/)?mnt/")                          # where a player's own programs lie, and what a launcher installs
MOUNTED = "/tmp/.mount_"                                                                              # ... where an AppImage runs: six letters of its name follow
OF_STEAM = re.compile(r"/steam/(?!steamapps/common/)(?:.*/)?(?:ubuntu12_\d\d|steamrt[^/]*|linux(?:32|64)|legacycompat|package)/", re.I)     # ... and there, what is Steam's own
OF_WINE = ("explorer.exe", "services.exe", "winedevice.exe", "plugplay.exe", "svchost.exe", "rpcss.exe", "wineboot.exe", "winemenubuilder", "conhost.exe", "start.exe", "tabtip.exe", "wineserver",
           "winedbg.exe", "cmd.exe", "steam.exe", "iscriptevaluato", "unitycrashhandl", "crashreportclie", "crashpad_handle",      # helpers beside a Windows game (15 characters)
           "zfgamebrowser", "qtwebengine", "cefsubprocess", "cefprocess")                                                         # ... and what draws web pages inside a game

UNREAL = re.compile(r"(?i)-win(?:64|32|gdk)\b")            # the main program of a game that is made with Unreal: Game-Win64-Shipping.exe
# What a program says about its own crash, in forms that everybody uses. Nothing else of its output is read into a report.
LAST_WORDS = re.compile(r"terminate called after throwing an instance of '[^']{1,120}'|\bwhat\(\):\s+(?=\S).{1,200}|.{0,120}\bAssertion [`'\"].{1,200}['\"] failed\.?|\bFatal Python error: .{1,160}|thread '.{1,40}' .{0,16}panicked at .{1,200}"
                        r"|\bpanic: .{1,200}|\*\*\* .{1,60} \*\*\*: terminated|\b(?:double free or corruption|free\(\): invalid|malloc\(\): |corrupted (?:size|double)|munmap_chunk\(\)).{0,60}"
                        r"|.{0,60}\bThe Wayland connection (?:broke|experienced).{0,80}|.{0,40}\bno Qt platform plugin could be initialized.{0,60}|\bCannot mix incompatible Qt library.{0,120}|\bout of memory\b.{0,80}", re.I)
FRAME = re.compile(r"#\d+\s+0x[0-9a-f]+ \S+ \(([^()\n]{1,400}) \+ 0x[0-9a-f]+\)")
PLUMBING = re.compile(r"(?:libc|ld-linux[^.]*|ld|libpthread|libstdc\+\+|libgcc_s|libglib-2\.0|libgobject-2\.0|libQt\dCore|libKF\dCrash|linux-vdso)[.-]")         # where a crash is raised, not where it began
OF_THE_CARD = re.compile(r"libgallium|.*_dri\.so|libvulkan_|libnvidia|libGLX_|libEGL_|libGLESv\d+_(?:nvidia|mesa)|libdrm|amdvlk|lib(?:nvoptix|cuda)", re.I)
FOR_ANYBODY = re.compile(r"libLLVM")      # the driver uses it, and so do editors and compilers
# Processes that a program starts for one page or one task, by the kernel's names for them. If one crashes while the program goes on or is being closed, the program did not crash.
PART = re.compile(r"(?i)isolated |web ?content|file:// cont|webextensions|privileged|preallocated|(?:rdd|utility|gpu|socket) proc|forkserver|webkit(?:web|network|gpu)|steamwebhelper|qtwebengine|glycin|kioworker|kioslave|kio_|"
                  r".*crash(?:pad|handl|report)")
# What a program's last words can hold that nobody else may see.
SECRETS = (re.compile(r"(?<=://)[^/\s@'\"]{1,300}@"), re.compile(r"(?<=[?#])[^\s'\"]{3,}"), re.compile(r"\b[\w.+-]{1,64}@[\w-]{1,64}\.[\w.-]{2,64}"), re.compile(r"\beyJ[\w.-]{8,}"),
           re.compile(r"(?i)(?<=bearer )[^\s'\"]+|(?<=basic )[^\s'\"]{8,}"), re.compile(r"\b(?!_Z|_R|ZN?K?\d+[a-z]\w*\d+[a-z])(?=[\w+-]*\d)(?=[\w+-]*[A-Za-z])[\w+-]{32,}={0,2}"))
NAMED_SECRET = re.compile(r"(?i)((?:token|key|passw(?:or)?d|passphrase|pwd|\bpass|secret|auth|authorization|session(?:_?id)?|cookie|credentials?|signature)[\"']?(?:\s?[:=](?!=)\s?|\s(?=[\"']|\S*\d|\S{12})))"
                          r"(?:\"[^\"]*(?:\"|$)|'[^']*(?:'|$)|(?!bearer |basic )[^\s'\",;&]+)")


# --- which program it was -------------------------------------------------------------------------------------------------------------------------

@dataclass
class App:
    """A program as the app menu knows it."""
    id: str
    name: str = ""
    file: str = ""
    command: str = ""
    kinds: tuple[str, ...] = ()      # its categories
    hidden: bool = False             # it is not in the menu

    @property
    def installed(self) -> bool:
        """Its entry came with the program. Else a person or a launcher made it, for one game for example."""
        return self.file.startswith(("/usr/", "/var/lib/flatpak/")) or "/flatpak/exports/" in self.file

    @property
    def of_the_image(self) -> bool:
        """It came with the system: nobody can update it or install it again on its own."""
        return self.file.startswith("/usr/") and not self.file.startswith("/usr/local/")

    @property
    def called(self) -> str:
        """Its name for a sentence. In quotation marks if any program of the player can have written it."""
        return clean(self.name, 60) if self.file.startswith(("/usr/", "/var/lib/flatpak/")) else f'"{gamelogs.quoted(self.name, 60)}"'


def entry(file: Path, app: str) -> App | None:
    """An entry of the app menu (.desktop)."""
    fd = gamelogs.open_log(file) if not file.is_symlink() else gamelogs.open_log(Path(os.path.realpath(file)))       # Flatpak's are links into the app
    if fd is None:
        return None
    try:
        with os.fdopen(fd, "rb") as f:
            text = f.read(MAX_ENTRY).decode("utf-8", "replace")
    except OSError:
        return None
    has: dict[str, str] = {}
    mine = False
    for line in text.splitlines():
        if line.startswith("["):
            if mine:
                break
            mine = line.strip() == "[Desktop Entry]"
        elif mine and "=" in line:
            key, _, value = line.partition("=")
            has.setdefault(key.strip(), value.strip())
    if not has.get("Name"):
        return None
    return App(app, has["Name"], str(file), has.get("Exec", ""), tuple(x for x in has.get("Categories", "").split(";") if x), "true" in (has.get("NoDisplay", "").lower(), has.get("Hidden", "").lower()))


def menus(home: Path, env=os.environ) -> list[Path]:
    data = env.get("XDG_DATA_HOME")
    own = Path(data) if data and Path(data).is_absolute() else home / ".local/share"
    rest = [Path(x) for x in (env.get("XDG_DATA_DIRS") or "").split(":")[:20] if x.startswith("/")]
    usual = [home / ".local/share/flatpak/exports/share", Path("/var/lib/flatpak/exports/share"), Path("/usr/local/share"), Path("/usr/share")]
    return [x / "applications" for x in dict.fromkeys([own, *rest, *usual])]


def app_of(unit: str, home: Path, source: str = "", env=os.environ) -> App | None:
    """The program that a unit was made for; None for a unit that is none of a program's, a service for example. SOURCE: its entry in the app menu, if systemd still knows it."""
    m = UNIT.fullmatch(unit)
    if m is None:
        return None
    app = gamelogs.unescaped(m["flatpak"] or m["id"])
    if not app.isprintable():
        return None
    if source.endswith(".desktop") and source.startswith("/") and "/autostart/" not in source and (found := entry(Path(source), app)):
        return found
    if "/" not in app and len(app) <= 200:
        for name in (app, f"org.kde.{app}"):                             # the second: a window of Dolphin that a browser's "Show in folder" opened is in app-dolphin@....service
            for folder in (*menus(home, env), home / "Desktop"):
                if found := entry(folder / f"{name}.desktop", name):
                    return found
    by_hand = bool(re.fullmatch(r"[0-9a-f]{32}", m["how"] or ""))         # started from the desktop without an entry: an AppImage in the file manager
    return App(app, os.path.basename(app), hidden=not (by_hand or m["flatpak"]))


def name_of(r: Record) -> str:
    """The program's own name: its file's, or the kernel's where the file only runs it. "" if that is only what it calls a thread."""
    base = os.path.basename(r.exe.removesuffix(" (deleted)"))
    name = r.comm if not base or (HOLDS_OTHERS.fullmatch(base) and r.comm) else base
    return "" if gamelogs.THREADS.fullmatch(name) else name


def own_name(r: Record, otherwise: str = PROGRAM) -> str:
    """... for a sentence."""
    name = name_of(r)
    return f'"{gamelogs.quoted(name, 60)}"' if name else WINDOWS if is_wine(r) else otherwise


def is_wine(r: Record) -> bool:
    return os.path.basename(r.exe).startswith("wine")


def is_java(r: Record) -> bool:
    return os.path.basename(r.exe) == "java"


def started(app: App) -> list[str]:
    """What the entry's command starts, and what it gives that: the words without options, what looks like an option's value ("--appname itch"), NAME=value, the places for files and Flatpak's own."""
    try:
        words = shlex.split(app.command)
    except ValueError:
        words = app.command.split()
    return [x for before, x in zip(["", *words], words) if not re.match(r"[-%]|@@|\w+=|(?:(?:.*/)?(?:env|flatpak)|run|start)$", x) and not (re.fullmatch(r"--[^=]+", before) and not re.search("[:/]", x))]


def is_an_icon(app: App) -> bool:
    """Did a person or a launcher make this entry for one game, with a launcher that is told what to start?"""
    return not app.installed and "Game" in app.kinds and len(started(app)) > 1


def is_itself(r: Record, app: App) -> bool:
    """Is that the program of the menu's entry, and not one that it started? Whole words count: "com.heroicgameslauncher.hgl" doesn't make a game's file "game" a part of Heroic. Of a game's icon it is the launcher."""
    name, words = name_of(r).lower(), started(app)
    if not is_wine(r) and not is_java(r) and any(r.exe.startswith(MOUNTED + os.path.basename(x)[:6]) for x in words if x.lower().endswith(".appimage")):
        return True
    known = words[:1] if is_an_icon(app) else [*words, *re.findall(r"--command=(\S+)", app.command), app.id, app.id.rpartition(".")[2]]
    known = [os.path.basename(x).lower() for x in known]
    return len(name) > 1 and any(x == name or x.startswith(name) and (x[len(name)] in "-_. " or len(name) >= 15) or len(x) > 1 and name.startswith(x) and name[len(x)] in "-_. " for x in known)


def was_started_by(r: Record, app: App) -> bool:
    """A program that a launcher had started, as one of the launcher's own unit: a game. Any launcher that the menu lists under Games counts, and none is named here."""
    if "Game" not in app.kinds or is_itself(r, app) or r.comm.lower().startswith(OF_WINE) or gamelogs.EPIC_ITSELF.match(r.comm):
        return False
    return (by_a_player(r) or r.exe.startswith(MOUNTED) or r.comm.startswith("gamescope")) and not OF_STEAM.search(r.exe)


def is_a_launcher(r: Record, app: App, runs: bool) -> bool:
    """Is this entry, which no package brought, a launcher's own, and not that of one game? It names nothing to start, and it's an AppImage, or it goes on and the game doesn't lie beside its file."""
    words = started(app)
    if len(words) != 1 or words[0].lower().endswith(".appimage"):
        return len(words) == 1
    beside = os.path.dirname(words[0]).removeprefix("/var")
    return runs and not (beside and r.exe.removeprefix("/var").startswith(beside + "/"))


def the_launcher(r: Record, app: App, home: Path) -> App:
    """The entry of the launcher itself, if it was opened with a game's icon and crashed: the unit has the game's name then."""
    if app.installed or "Game" not in app.kinds:
        return app
    if gamelogs.EPIC_ITSELF.match(r.comm) and not gamelogs.EPIC_ITSELF.search(f"{app.id} {app.name}"):
        return App("com.epicgames.launcher", "Epic Games Launcher", kinds=app.kinds)
    if is_an_icon(app) and is_itself(r, app):
        for folder in menus(home):
            try:
                own = [x[:-8] for x in sorted(os.listdir(folder)) if x.lower().endswith(".desktop") and x[:-8].rpartition(".")[2].lower() == name_of(r).lower()]
            except OSError:
                continue
            for x in own:
                if (found := entry(folder / f"{x}.desktop", x)) and not is_an_icon(found):
                    return found
    return app


def by_a_player(r: Record) -> bool:
    """Is it a program that came with a launcher or from a player, and not one of the system's?"""
    return is_wine(r) or is_java(r) or bool(OF_PLAYER.match(r.exe))


@dataclass
class Crashed:
    """A program that is gone, or a part of the desktop that a person saw go."""
    record: Record
    name: str                        # for a sentence
    app: App | None = None
    by: str = ""                     # the launcher that had started it
    desktop: str = ""                # the kernel's name of the desktop's own program
    back: bool = False               # ... and systemd has it running again
    times: int = 1                   # its crashes in the last day, this one included

    @property
    def mark(self) -> str:
        """What stands for this program in the lists of what crashed and what was told: its name, behind a number where Latin letters say too little. Of a game without a name only its launcher and its folder are known."""
        more = f"{self.app and self.app.id} {self.record.folder}" if self.name in (WINDOWS, GAME, PROGRAM) else "" if self.name.isascii() else self.name
        return (f"{zlib.crc32(more.encode('utf-8', 'replace')):08x}-" if more else "") + re.sub(r"[^A-Za-z0-9._-]+", "-", self.name.strip('"'))[:60]

    @property
    def key(self) -> str:
        return f"program-{self.mark}-{self.record.signal}"


def pages_apart(app: str, home: Path) -> bool:
    """Does this program from Flathub have a unit for each page or task? Those on Chrome's base do, with the help of Zypak. Others have one for each time that they were opened."""
    return any((base / app / "current/active/files/bin/zypak-wrapper").exists() for base in (FLATPAKS, home / ".local/share/flatpak/app"))


FLATPAKS = Path("/var/lib/flatpak/app")


def state(unit: str, run=subprocess.run, home: Path | None = None, at: float = 0.0) -> tuple[bool, int, str]:
    """(does it run, its first process, its entry in the app menu), as systemd knows the unit. With HOME: a program from Flathub that has a unit for each page runs as long as one of its units does. One that began
    after AT, the time of the crash, doesn't count: somebody has started the program again. The unit of a program that the login starts has the same name at every login."""
    m = UNIT.fullmatch(unit)
    others = [f"app-flatpak-{m['flatpak']}-*.scope"] if m and m["flatpak"] and home and pages_apart(gamelogs.unescaped(m["flatpak"]), home) else []      # systemd takes a backslash in a pattern as it is
    try:
        r = run(["systemctl", "--user", "show", "--property=ActiveState,ExecMainPID,SourcePath,ActiveEnterTimestampMonotonic,InactiveExitTimestamp", "--timestamp=unix", "--", unit, *others], capture_output=True,
                text=True, timeout=20, stdin=subprocess.DEVNULL, check=False)
        each = [dict(x.split("=", 1) for x in one.splitlines() if "=" in x) for one in (r.stdout or "")[:32768].split("\n\n")]
    except (OSError, ValueError, subprocess.SubprocessError):
        return False, 0, ""
    pid = each[0].get("ExecMainPID", "")
    since = time.monotonic() - (time.time() - at) if at else float("inf")                      # the crash, by the clock that systemd counts these times with
    began = lambda x, key: int(t) if (t := x.get(key, "").removeprefix("@")).isdigit() else 0  # noqa: E731
    # By both clocks: one stands still while the PC sleeps, and the other can be set.
    later = lambda x: began(x, "ActiveEnterTimestampMonotonic") / 1e6 > since and began(x, "InactiveExitTimestamp") > at  # noqa: E731
    return any(x.get("ActiveState") in ("active", "activating", "reloading", "refreshing") and not later(x) for x in each), int(pid) if pid.isdigit() else 0, each[0].get("SourcePath", "")


HEROIC = App("com.heroicgameslauncher.hgl", "Heroic", "/usr/share/applications/com.heroicgameslauncher.hgl.desktop", "heroic", ("Game",))
GOES_ON, A_PART, ITS_OWN = "goes on", "it was only a part of the program, which had ended by then", "it has a window of its own about that"


def crashed(r: Record, home: Path, ask=subprocess.run) -> tuple[Crashed | None, str]:
    """(what a person is told about, why nothing). The second is GOES_ON where a part of a program crashed and the rest runs: that can change in the next seconds. Both with ITS_OWN: only who asks is told."""
    if r.signal == SIGQUIT:
        return None, "it was ended with Ctrl+\\"
    if r.comm in DESKTOP and r.unit == DESKTOP[r.comm]:
        return Crashed(r, r.comm, desktop=r.comm, back=state(r.unit, ask)[0]), ""
    if not UNIT.fullmatch(r.unit):
        return None, "it ran in the background, in a terminal or in a container"
    runs, first, source = state(r.unit, ask, home, r.at)
    app = app_of(r.unit, home, source)
    own = own_name(r)
    if r.in_heroic:                                                      # Steam's unit for it has Steam's name for it
        app = HEROIC
    elif steam := gamelogs.STEAM_UNIT.fullmatch(r.unit):                 # neither Steam's log nor systemd's records say more about it (steams)
        called = gamelogs.installed(home, steam[1]).name
        return Crashed(r, f'"{gamelogs.quoted(called, 60)}"' if called else own, app), ""
    if app is None or app.hidden:
        return None, "it ran in the background"
    if "TerminalEmulator" in app.kinds and not is_itself(r, app):
        return None, "it was started in a terminal"
    if "steam://" in app.command and OF_STEAM.search(r.exe):             # Steam, started with a game's icon: the unit has the game's name
        app = App("steam", "Steam", "/usr/share/applications/steam.desktop", "steam", app.kinds)
    app = the_launcher(r, app, home)
    if r.comm.lower().startswith(OF_WINE):
        return None, GOES_ON if runs else A_PART
    if was_started_by(r, app):
        if is_java(r) and (r.pid == first or not runs and not OF_PLAYER.match(r.exe)):       # a game in Java that the menu starts itself. A launcher goes on, or it was set to close and had fetched the game's Java
            return Crashed(r, app.called, app), ""
        launcher = app.installed or r.unit.startswith("app-flatpak-") or gamelogs.EPIC_ITSELF.search(f"{app.id} {app.name}") or is_a_launcher(r, app, runs)
        return Crashed(r, (GAME if is_java(r) else own) if launcher else app.called, app, app.called if launcher else ""), ""
    if PART.match(r.comm) or PART.match(name_of(r)):
        return None, GOES_ON if runs else A_PART
    if runs and name_of(r).lower().startswith(OWN_WINDOW):               # SETTLE seconds after the crash only that window still keeps the unit
        return Crashed(r, app.called, app), ITS_OWN
    if runs and r.pid != first:
        return None, GOES_ON
    return Crashed(r, app.called, app), ""


# --- what the system and the program wrote ----------------------------------------------------------------------------------------------------------

def where_in(calls: str) -> str:
    """The library that a crash was in, by systemd's record of the calls that led to it; "" if that is not known."""
    found = [x for m in FRAME.finditer(calls.partition("Stack trace of thread")[0]) if not PLUMBING.match(x := os.path.basename(m[1]))]      # of a program in a sandbox systemd writes the whole path
    if found and FOR_ANYBODY.match(found[0]):                             # whose work it did there, if that was the driver's
        return next((x for x in found if OF_THE_CARD.match(x)), found[0])
    return found[0] if found else ""


def without_secrets(text: str) -> str:
    """A program's words without what can be a password, a sign-in or an address: a report is made to be sent to somebody."""
    text = gamelogs.HOME_IN_PATH.sub("~", text)
    for x in SECRETS:
        text = x.sub("...", text)
    return NAMED_SECRET.sub(r"\1...", text)


def ended_from_outside(rows: list[Record], home: Path, run=gamelogs.run_bounded) -> dict[int, str]:
    """By id(): those of these crashes that are none, because the program was being closed, each with the reason."""
    outside = "it was ended from outside: it did not respond, or was slow to close"
    out = {id(r): outside for r in rows if r.was_ended or _by_kde(r, home)}
    units = sorted({KWIN, *(r.unit for r in rows if r.unit and r.unit.isprintable())})       # only the lines about these: a logout writes one about each unit
    try:
        got = run(["journalctl", "--quiet", "--no-pager", "--reverse", f"--lines={gamelogs.JOURNAL_RECORDS}", "--output=json", f"--output-fields={gamelogs.UNIT_FIELDS},MESSAGE,_COMM",
                   f"--since=@{int(min(r.at for r in rows)) - CLOSING_TIME}", f"--until=@{int(max(r.at for r in rows)) + 1}", f"_UID={os.getuid()}", *(f"USER_UNIT={x}" for x in units),
                   gamelogs.UNIT_STOPPING, gamelogs.UNIT_STOPPED, gamelogs.UNIT_STARTED, "+", f"_UID={os.getuid()}", "_COMM=kwin_killer_hel"]) if rows else None
        asked = [x for x in map(json.loads, got.stdout.splitlines()) if isinstance(x, dict)] if got else []
    except (OSError, ValueError, RecursionError, subprocess.SubprocessError):
        asked = []
    asked = [x for x in asked if x.get("_UID") == str(os.getuid()) and isinstance(x.get("__REALTIME_TIMESTAMP"), str) and x["__REALTIME_TIMESTAMP"].isdigit()]
    for r in rows:                                           # the newest line about a unit decides. The kernel gives the time of a crash in whole seconds, so a stop in the same second can have come first
        if r.signal == 6 and any(x.get("_COMM") == "kwin_killer_hel" and x.get("MESSAGE") == f"Failed to resolve exe of pid {r.pid}" and -2 <= r.at - int(x["__REALTIME_TIMESTAMP"]) / 1e6 <= 30 for x in asked):
            out.setdefault(id(r), outside)
        before = [(x.get("USER_UNIT"), f"MESSAGE_ID={x.get('MESSAGE_ID')}", int(x["__REALTIME_TIMESTAMP"]) / 1e6) for x in asked if 0 <= r.at - int(x["__REALTIME_TIMESTAMP"]) // 10**6 <= CLOSING_TIME]
        if r.unit and next((what for unit, what, at in before if unit == r.unit and (what == gamelogs.UNIT_STOPPING or at < r.at)), "") == gamelogs.UNIT_STOPPING:       # else it had stopped, and runs anew
            out.setdefault(id(r), "the system was closing it")
        elif r.unit and any(id(x) in out and x.unit == r.unit and 0 <= r.at - x.at <= ENDED for x in rows):       # another process of it, right after somebody ended the program
            out.setdefault(id(r), "the program was being closed")
        elif r.unit != KWIN and next((what for unit, what, _ in before if unit == KWIN and what != gamelogs.UNIT_STOPPED), "") == gamelogs.UNIT_STOPPING:
            out.setdefault(id(r), "the session was ending")               # a program that loses its screen at a logout often aborts, and its own unit is stopped only after that
    return out


KWIN = "plasma-kwin_wayland.service"


def _by_kde(r: Record, home: Path) -> bool:
    """Did somebody press "Terminate" when KDE asked about a program that doesn't respond? Its helper writes a file about each, named PROGRAM.BOOT.PID.TIME.json. A program that catches the signal
    sends it to itself once more, and then its record doesn't show who sent it first. A crash is never older than the file about it, but for the second that the kernel cuts off: a window can also stand still because
    its program has crashed, while the system saves its memory. About a program from Flathub it writes no file, only a line into the journal that it couldn't find the program's file (KWin 6.8.4)."""
    cache = os.environ.get("XDG_CACHE_HOME", "")
    folder = (Path(cache) if cache.startswith("/") else home / ".cache") / "drkonqi/application-not-responding"
    try:
        return any(re.search(rf"\.{r.pid}\.[^.]*\.json$", x.name) and -2 <= r.at - x.stat(follow_symlinks=False).st_mtime <= 30 for x in list(os.scandir(folder))[:1000])
    except OSError:
        return False


def last_words(r: Record, run=gamelogs.run_bounded) -> list[str]:
    """What the program wrote about its own crash, in the forms of LAST_WORDS: what it prints goes into the journal, under the unit's name."""
    if not r.unit:
        return []
    try:
        got = run(["journalctl", "--quiet", "--no-pager", "--reverse", "--lines=60", "--output=json", "--output-fields=MESSAGE", f"--since=@{int(r.at) - 5}", f"--until=@{int(r.written) + 2}",
                   f"_UID={os.getuid()}", f"_SYSTEMD_USER_UNIT={r.unit}"])
    except (OSError, ValueError, subprocess.SubprocessError):
        return []
    out = []
    for line in got.stdout.splitlines()[:60]:
        x = graphics.row(line)
        if x and (m := LAST_WORDS.search(without_secrets(x.text[:4096]))):
            out.append(gamelogs.quoted(m[0].strip()))
    return list(dict.fromkeys(reversed(out)))[-3:]


@dataclass
class Around:
    """What else happened on the PC just before."""
    card: graphics.Stop | None = None
    card_told: bool = False          # ... and a notice has said it already
    memory: float = 0.0              # when the system closed another program because the memory was full
    memory_of: str = ""
    woke: float = 0.0
    disk_full: bool = False
    closed_for_memory: bool = False  # the kernel closed another process of this very program: KDE tells that
    library: str = ""                # where the crash was
    words: list[str] = field(default_factory=list)


def unit_began(r: Record, run=gamelogs.run_bounded) -> float:
    """When the unit of this program was started, 0 if that was more than some minutes before the crash or is not known."""
    try:
        got = run(["journalctl", "--quiet", "--no-pager", "--reverse", "--lines=1", "--output=json", f"--output-fields={gamelogs.UNIT_FIELDS}", f"--since=@{int(r.at) - 2 * max(WOKE, MEMORY)}", f"--until=@{int(r.at) + 1}",
                   f"_UID={os.getuid()}", f"USER_UNIT={r.unit}", gamelogs.UNIT_STARTED]) if r.unit else None
        return int(json.loads(got.stdout.splitlines()[0])["__REALTIME_TIMESTAMP"]) / 1e6 if got else 0.0
    except (OSError, ValueError, KeyError, IndexError, TypeError, RecursionError, subprocess.SubprocessError):
        return 0.0


def around(all_: list[Crashed], home: Path, run=gamelogs.run_bounded, calls: str | None = None) -> Around:
    """`all_`: the programs that crashed together, the first one leads. `calls`: its stack, if it was read already."""
    from . import whygame                                    # here: it imports this module
    r, out = all_[0].record, Around()
    first = min(x.record.at for x in all_)
    rows = graphics.kernel_rows(first - max(CARD, MEMORY, WOKE) - graphics.GAP, max(x.record.at for x in all_) + graphics.AROUND, run) or []
    limited: set[str] = set()
    for x in rows:
        if x.at > r.at + 1:
            break
        if x.text.startswith(whygame.WOKE) and r.at - WOKE <= x.at:
            out.woke = x.at
        if m := whygame.FULL_APP.match(x.text):
            limited.add(m[1])
        if r.unit and r.at - MEMORY <= x.at and x.text.startswith("oom-kill:") and f"/{r.unit}" in x.text.partition("task_memcg=")[2].partition(",task=")[0]:
            out.closed_for_memory = True
        if (m := whygame.FULL.match(x.text)) and (m["limit"] == "O" or m["pid"] in limited) and r.at - MEMORY <= x.at and int(m["pid"]) != r.pid:
            out.memory, out.memory_of = x.at, gamelogs.quoted(m["name"], 40) if m["uid"] == str(os.getuid()) and not gamelogs.THREADS.fullmatch(m["name"]) else ""
    for g in graphics.stops_in(rows):
        if g.at <= first + 1 and g.last >= first - CARD and (g.card or g.all or not g.fine or any(pid == x.record.pid or name == x.record.comm for name, pid in g.named for x in all_)):
            out.card = g
    out.card_told = out.card is not None and graphics.was_told(home, out.card, ("game", "login", "program"))
    if (out.woke or out.memory) and (began := unit_began(r, run)):       # what happened before it was started did nothing to it
        out.woke, out.memory = (x if x > began else 0.0 for x in (out.woke, out.memory))
    try:
        out.disk_full = time.time() - r.at < 3600 and shutil.disk_usage(home).free < whygame.DISK_FULL
    except OSError:
        pass
    out.library, out.words = where_in(calls if calls is not None else gamelogs.stack(r, run)), last_words(r, run)
    return out


# --- the words --------------------------------------------------------------------------------------------------------------------------------------

CLOSED = " crashed while closing"
LIKELY = "That's most likely why it crashed."
CLOSING = "If you were just closing it, nothing's wrong."
WITH_A_STEP = "graphics", "disk", "memory"      # causes that ask for something else than the last notice about a program did: they are told after it too
LAST_TIME = "For the next two weeks, crashes like this only show up under Problems."          # DAYS
TIMES = {2: "second", 3: "third", 4: "fourth", 5: "fifth"}


def inside(name: str) -> str:
    """A name in the middle of a sentence."""
    return name[0].lower() + name[1:] if name in (WINDOWS, GAME, PROGRAM) else name


def names(all_: list[Crashed], most: int = 2) -> str:
    """"Firefox", "Firefox and Discord", "Firefox and 2 other programs"."""
    each = [x if n == 0 else inside(x) for n, x in enumerate(dict.fromkeys(x.name for x in all_))]
    return each[0] if len(each) == 1 else " and ".join(each) if len(each) <= most else f"{each[0]} and {len(each) - 1} other programs"


def cut(name: str, end: str) -> str:
    """A title no longer than a notice shows."""
    from .whygame import LONGEST_TITLE
    room = LONGEST_TITLE - len(end)
    return (name if len(name) <= room else name[:room - 4].rstrip() + "..." + '"' * name.endswith('"')) + end


def explain(all_: list[Crashed], a: Around, leaving: bool = False, last_time: bool = False) -> tuple[str, str, str, list[str]]:
    """(the cause, the title, one paragraph, what to do beyond that) about programs that crashed together: the title and the paragraph are the notice. `leaving`: it had finished its work. `last_time`: the next
    crashes of it get no notice, if this one can say so: one with a cause has other things to say."""
    from .whygame import CLOSE_SOME
    lead, others = all_[0], [x for x in all_[1:] if not x.desktop]
    all_ = [lead, *others]
    at, who, one = graphics.clock(lead.record.at), names(all_), len({x.name for x in all_}) == 1
    it, them = ("it", "it") if one else ("they", "them")
    likely = LIKELY if one else "That's most likely why they crashed."
    if lead.desktop:
        return _desktop(lead, others, a, at)
    started = f"{lead.by} had started it. " if lead.by and one else ""
    again = f"That's the {TIMES[lead.times]} time in a day. " if one and lead.times in TIMES else f"That's {lead.times} times in a day. " if one and lead.times > max(TIMES) else ""
    own = one and not (lead.app and lead.app.of_the_image and not lead.by)
    update = "look for an update of it, or install it again" if own else "restart the PC"
    todo = _report_it(lead)
    if leaving:
        return ("leaving", cut(who, CLOSED), f"{started}It had already finished when it hit an error at {at}, so there's nothing you need to do. If it closed while you were using it, start it again. "
                f"If it keeps happening, {'look for an update of it' if own else 'restart the PC'}.", todo)
    if a.card:
        g = a.card
        do = f"Start {them} again: this can happen once in a while, and you don't need to fix anything." if g.fine else "Restart the PC before you go on."
        return ("graphics", cut(who, f" crashed: the graphics card {graphics.did(g)}"), f"{started}Just before that, the card {graphics.did(g)}, and {graphics.how(g)}. {likely} {do}",
                [*([] if g.fine else [graphics.RESTART.split(". ", 1)[1]]), graphics.AGAIN, graphics.AFTER_AN_UPDATE])
    if a.disk_full:
        return ("disk", cut(who, " crashed: the disk is full"), f"{started}There's no room left on the disk. {likely} Make some room, for example by uninstalling a game you don't play. Then start {them} again.", [])
    if a.memory:
        whom = f'"{a.memory_of}"' if a.memory_of else "another program"
        return ("memory", cut(who, " crashed: the PC's memory was full"), f"{started}Just before that, the system had to close {whom} because the PC's memory (RAM) was full. {likely} {CLOSE_SOME.replace('play', f'start {them}')}",
                ["To see which programs use the most memory, open System Monitor from the app menu."])
    if a.woke:
        return ("wake", cut(who, " crashed right after the PC woke up"), f"{started}Some programs can't go on after the PC has slept. {likely} Just start {them} again.", todo)
    if not one:
        return ("together", cut(who, " crashed"), f"{upper_words([x.name for x in all_])} crashed within seconds of each other, at {at}. That can have one common cause, such as the desktop or the graphics driver. "
                "Start them again. If it keeps happening, restart the PC.", [graphics.AFTER_AN_UPDATE])
    inside = " inside the graphics driver" if OF_THE_CARD.match(a.library) else ""
    if lead.by and lead.record.comm.startswith("gamescope"):
        return ("crash", cut(who, " crashed again" if lead.times > 1 else " crashed"), f"{started}It runs around a game, which closed with it. {again}Start the game again. If it keeps happening, "
                f"turn it off in the launcher's settings for that game. {LAST_TIME if last_time else CLOSING}", todo)
    return ("crash", cut(who, " crashed again" if lead.times > 1 else " crashed"), f"{started}It hit an error{inside} at {at} and had to stop. {again}Start it again. If it keeps crashing, {update}. {LAST_TIME if last_time else CLOSING}",
            [*([RESET_STEAM] if OF_STEAM.search(lead.record.exe) and "/.var/app/" not in lead.record.exe and not lead.by else []), *todo])


def upper_words(items: list[str], most: int = 4) -> str:
    from .whygame import words
    items = [x if n == 0 else inside(x) for n, x in enumerate(dict.fromkeys(items))]
    return words(items if len(items) <= most + 1 else [*items[:most], f"{len(items) - most} more"])


KEEP_RUNNING = "Your open programs keep running, so there's nothing you need to do."
STAYS_AWAY = "If it's still gone, save your work, then log out and in again."


def _desktop(lead: Crashed, others: list[Crashed], a: Around, at: str) -> tuple[str, str, str, list[str]]:
    """The desktop's own programs. What crashed with them is named: that went because of it."""
    with_it = f"{upper_words([x.name for x in others], 3)} went with it. " if others else ""
    g = a.card
    why = f"Just before that, the graphics card {graphics.did(g)}, and {graphics.how(g)}. " if g else ""
    todo = ["If it keeps happening, restart the PC.", *([graphics.AGAIN] if g else []), graphics.AFTER_AN_UPDATE]
    back = " and came back" if lead.back else ""
    again = ", and the system started it again" if lead.back and not g else ""
    restart = "Restart the PC before you go on." if g and not g.fine else ""
    if lead.desktop == "plasmashell":
        return ("desktop", f"The taskbar crashed{back}", f"The program behind the taskbar and the wallpaper crashed at {at}{again}. {why}{with_it}"
                f"{restart or (KEEP_RUNNING if lead.back else STAYS_AWAY)}", todo)
    if lead.desktop == "Xwayland":
        return ("desktop", "A part of the desktop crashed: Steam and games may have closed", f"The part that shows Steam, most games and some other programs (Xwayland) crashed at {at}. {why}"
                f"{with_it or 'Programs that use it close with it. '}{restart or 'Just start them again.'}", todo)
    return ("desktop", f"The desktop crashed{back}", f"The program that draws all windows (KWin) crashed at {at}{again}. {why}{with_it or 'Programs that were open may have closed with it. '}"
            f"{restart or 'Start them again, and check that your last changes were saved.'}", todo)


RESET_STEAM = ("If Steam crashes each time you open it, reset it: open Konsole and type `ujust fix-reset-steam`. Your games and saves stay. Steam downloads its own files again, and you sign in once more.")


def _report_it(x: Crashed) -> list[str]:
    return [*([graphics.AFTER_AN_UPDATE] if x.app and x.app.of_the_image and not x.by else []), "To report it to the people who make the program, send them what's under Details."]


def details(all_: list[Crashed], a: Around, cause: str) -> list[str]:
    out = []
    for n, x in enumerate(all_[:8]):
        r = x.record
        said = gamelogs.SIGNALS.get(r.signal)
        whose = "its crash" if len(all_) == 1 else f"the crash of {x.desktop or inside(x.name)}"
        out.append(f"{time.strftime('%H:%M:%S', time.localtime(r.at))}: the system recorded {whose} (signal {r.signal}{': ' + said if said else ''}).")
        if r.exe and n == 0:
            out.append(f"The file that crashed: \"{gamelogs.quoted(r.exe.removesuffix(' (deleted)'), 200)}\".")
    r = all_[0].record
    if a.library:
        out.append(f"The crash was in \"{gamelogs.quoted(a.library, 80)}\"{', a part of the graphics driver' if OF_THE_CARD.match(a.library) else ''}.")
    if a.words:
        out.append("Before it crashed, it wrote: " + ", ".join(f'"{x}"' for x in a.words) + ".")
    if a.card:
        out += graphics.seen(a.card)
    if a.memory and cause != "memory":
        out.append(f"At {graphics.clock(a.memory)} the PC's memory was full, and the system closed another program.")
    if a.woke and cause != "wake":
        out.append(f"The PC had woken up at {graphics.clock(a.woke)}.")
    out.append(f"The technical record: run coredumpctl info {r.pid} in Konsole. It also has your account's name and what the program was started with, so read it before you send it to anyone.")
    return out


def report(all_: list[Crashed], a: Around, boot_id: str = "", leaving: bool = False, last_time: bool = False) -> tuple[Problem, str]:
    cause, title, summary, todo = explain(all_, a, leaving, last_time)
    bar = next((x for x in all_[1:] if x.desktop), None) if not all_[0].desktop else None          # the taskbar, beside programs that didn't go because of it (together)
    if bar:
        summary += f" The taskbar crashed too{' and came back by itself' if bar.back else ''}."
    sections = [Section("What you can do", [clean(x, problems.MAX_LINE) for x in todo]), Section("Details", [clean(x, problems.MAX_LINE) for x in details(all_, a, cause)])]
    lead = all_[0]
    return Problem("program", problems.make_id(f"program/{'desktop' if lead.desktop else lead.mark}", lead.record.at), problems.utc(lead.record.at), clean(title, problems.MAX_TITLE),
                   clean(summary, problems.MAX_SUMMARY), [x for x in sections if x.lines], boot_id), cause


# --- on a PC --------------------------------------------------------------------------------------------------------------------------------------------

def of_a_game(r: Record, sessions: list[gamelogs.Session]) -> gamelogs.Session | None:
    """The start of a game that this crash belongs to: the game's own report tells it. A process that a game left behind can crash hours after its end.
    The process numbers of a start without an end from before the PC started belong to other programs now."""
    from . import whygame
    began = gamelogs.pc_started() or 0.0

    def its(s: gamelogs.Session) -> bool:
        if r.at < s.start - gamelogs.BEFORE or s.end is not None and r.at > s.end + LEFT_BEHIND or not gamelogs.belongs(s, r):
            return False
        named = gamelogs.named_like(s, r.comm) or r.unit.startswith("app-steam-app") or s.heroic is not None and s.heroic.runs_in(r.unit)
        if s.heroic and s.lasted <= whygame.BRIEF:           # what Heroic had started was over at once, and the game may run on without it
            named = False
        if s.end is None:
            return not ((s.heroic or s.pids and not s.flatpak) and s.start < began <= r.at)
        return r.at <= s.end + (LEFT_BEHIND if named else 60)
    return max((s for s in sessions if its(s)), key=lambda s: s.start, default=None)


LEFT_BEHIND = 6 * 3600


def of_steam(r: Record) -> bool:
    """Did it run in the unit that Steam made for a game? Not if that is Heroic, which a player added to Steam: then the unit is one of a launcher's, as any other."""
    return not r.in_heroic and gamelogs.STEAM_UNIT.fullmatch(r.unit) is not None


def beside(r: Record, s: gamelogs.Session) -> bool:
    """Does this program lie in the folder of a game of Heroic's, and something else than Heroic started it, as far as its unit says? A tool for the game's mods, for example, or in the Downloads any program."""
    return s.heroic is not None and not s.heroic.runs_in(r.unit)


def steams(r: Record, home: Path, run=gamelogs.run_bounded, ask=subprocess.run, sleep=time.sleep) -> tuple[gamelogs.Session | None, bool]:
    """(the start of the game that this crash in a unit of Steam's belongs to, once it has ended; is the unit gone?), where Steam's log has no end of it. The end can still be on its way into the log. If it never
    comes, because the log has changed, the watcher finds that out from the unit's end and has the game looked into (Programs)."""
    for turn in range(GOING[1]):
        if not state(r.unit, ask)[0]:
            break
        if turn + 1 == GOING[1]:
            return None, False
        sleep(GOING[0])
    ended = logs(home, [r], run)[0] + gamelogs.unwritten(home, r.at - graphics.DAY, time.time() + 1, run)
    return of_a_game(r, [s for s in ended if s.end is not None and s.end >= r.at - gamelogs.AT_THE_END]), True


def logs(home: Path, rows: list[Record], run=gamelogs.run_bounded) -> tuple[list[gamelogs.Session], list[gamelogs.Session]]:
    """whygame.read_logs() for these crashes. The last start of each game of Steam's that is in them has the right times, also after a journey. Heroic itself, which a player added to Steam, is no game; and a start
    from Heroic whose logs are switched off, or that got no end before Heroic was opened anew, tells nothing of a crash. But the start before the last one counts, if a crash is older than that: whoever starts a
    game again at once knows about it."""
    from . import whygame
    ended, running = whygame.read_logs(home)
    heroics = gamelogs.heroics_in_steam(home) if any(map(of_steam, rows)) else ()
    for r in rows:
        r.in_heroic = r.in_heroic or bool(m := gamelogs.STEAM_UNIT.fullmatch(r.unit)) and m[1] in heroics
    before = [b for s in ended + running if s.heroic and any(0 < r.at < s.start - gamelogs.BEFORE for r in rows) and (b := gamelogs.heroic_before(s))]
    ended = before + [s for s in ended if not s.is_heroic]
    running = [s for s in running if not (s.is_heroic or s.heroic and (s.heroic.quiet or gamelogs.heroic_left(s)))]
    for app in {m[1] for r in rows if (m := gamelogs.STEAM_UNIT.fullmatch(r.unit))}:
        for s in [s for s in ended if (s.launcher, s.app) == ("steam", app)][-1:]:
            whygame.by_its_unit(s, run)
    return ended, running


def open_start(r: Record, s: gamelogs.Session, home: Path, ask=subprocess.run, sleep=None) -> tuple[gamelogs.Session | None, Crashed | None]:
    """A program crashed in a start whose end its launcher's log doesn't have. (the start, once the log has its end: its own report tells the crash; what is told if the end doesn't come). Where the launcher is gone too,
    or writes its log in a form that is known to be new, nobody has to wait for long. Neither for a program beside a game of Heroic's: if the end doesn't come at once, that isn't the game's. Else the end comes when everything of the game has closed, so that is awaited for OPEN seconds. If it doesn't come, a tool of the
    launcher's or of the system's isn't told: the game goes on without it. SLEEP: None for one look."""
    from . import whygame
    if gamelogs.BESIDE.match(r.comm) or r.comm.lower().startswith(OF_WINE) or PART.match(r.comm) or OF_STEAM.search(r.exe) or "launch" in r.comm.lower():
        return None, None
    if s.app == "Fortnite" and 0 < gamelogs.fortnite_says(home, s).closed <= r.at:           # what was left of it crashed after it had shut down
        return None, None
    itself = s.heroic or gamelogs.named_like(s, r.comm) or gamelogs.THREADS.fullmatch(r.comm) or UNREAL.search(r.comm)
    for turn in range(OPEN // GOING[0] if sleep else 1):
        if sleep and turn:
            sleep(GOING[0])
            now = of_a_game(r, sum(logs(home, [r]), []))
            if now is None or now.end is not None:
                return now, None
        if (not sleep or turn + 1 >= GOING[1]) and (beside(r, s) or not state(r.unit, ask)[0] or s.launcher == "epic" and gamelogs.unread([Path(s.log)])):
            break
    else:
        if s.heroic or sleep and not itself and not by_a_player(r):          # Heroic's log has the end as soon as the game has ended: until then the game goes on
            return None, None
    if beside(r, s):
        return None, None
    if s.heroic and any(gamelogs.heroic_stopped(replace(s, end=max(s.start, r.at)))):             # Heroic was closed and ended the game, and some crash on that
        return None, None
    return s, Crashed(r, whygame.identify(s, home, whygame.game_entries())[0] if itself else own_name(r, GAME), by=whygame.LAUNCHER_NAMES[s.launcher])


def together(rows: list[Record], home: Path, ask=subprocess.run, sleep=time.sleep, say=print, run=gamelogs.run_bounded, known: dict[int, Crashed] = {}) -> list[Crashed]:  # noqa: B006
    """The programs that are gone, each once, the one that leads first: the desktop's own, because it takes others with it, else the first that crashed. A program that seems to go on is looked at for some seconds.
    KNOWN: by id(), what is known already about one of these records."""
    out: list[Crashed] = []
    closed = ended_from_outside(rows, home, run)
    for turn in range(GOING[1]):
        going = []
        for r in rows:
            c, why = (None, closed[id(r)]) if id(r) in closed else (known[id(r)], "") if id(r) in known else crashed(r, home, ask)
            if c and not why:
                out.append(c)
            elif why == GOES_ON and turn + 1 < GOING[1]:
                going.append(r)
            else:
                say(f'"{gamelogs.quoted(name_of(r) or r.comm, 60)}" crashed (signal {r.signal}), and nobody is told: {"the rest of its program goes on" if why == GOES_ON else why}.')
        rows = going
        if not rows:
            break
        sleep(GOING[0])
    for x in [x for x in out if x.by and x.record.comm.startswith("gamescope")]:           # of it and the game in it, the one that went first took the other with it
        for y in [y for y in out if y is not x and y.by and y.record.unit == x.record.unit and abs(y.record.at - x.record.at) <= gamelogs.TOOK_IT]:
            if x in out and y in out:
                out.remove(y if x.record.at <= y.record.at else x)
    order = list(DESKTOP)
    out.sort(key=lambda x: (order.index(x.desktop) if x.desktop else len(order), x.record.at))
    if out and out[0].desktop == "plasmashell" and any(not x.desktop for x in out):      # it takes no other program with it
        out.append(out.pop(0))
    return list({x.name: x for x in reversed(out)}.values())[::-1]


def crash_times(home: Path) -> Path:
    """When each program crashed. The system's list doesn't say it: that also has each page of a browser that crashed while the browser went on. And of one program only a few reports are kept."""
    return problems.user_dir(home).parent / "program-crashes"


def count(x: Crashed, home: Path) -> int:
    """How often this program crashed in the day up to now. Several of its processes within TOGETHER seconds are one crash."""
    at = x.record.at
    times = sorted({*(t for t, _ in crashes_of(x, home) if int(at) - graphics.DAY < t < int(at) - TOGETHER), at})
    return sum(b - a > TOGETHER for a, b in zip([0.0, *times], times))


def crashes_of(x: Crashed, home: Path) -> list[tuple[float, int]]:
    """(when, which process) of this program crashed in the last two days."""
    from . import whygame
    each = [what.split(" ") for _, what in whygame.told_lately(crash_times(home), 2)]
    return [(float(e[0]), int(e[1])) for e in each if len(e) == 3 and e[2] == x.mark and e[0].isdigit() and e[1].isdigit()]


def leaves(all_: list[Crashed], run=gamelogs.run_bounded) -> tuple[list[Crashed], bool, str | None]:
    """(the programs without those that had finished their work and crashed while they cleaned up, or all of them if there is no other; is that so?; the first one's stack). The desktop's own are not asked."""
    calls = {id(x): gamelogs.stack(x.record, run) for x in all_[:AT_ONCE] if not x.desktop}
    rest = [x for x in all_ if not gamelogs.was_leaving(calls.get(id(x), ""))]
    return rest or all_, not rest, calls.get(id((rest or all_)[0]))


def check(m: re.Match, home: Path, tell=None, run=gamelogs.run_bounded, ask=subprocess.run, sleep=time.sleep) -> int:
    """`tgos why --check program-FIRST-LAST`: the crashes that were recorded between these two seconds, which the watcher saw. Explain them, save the report, and show one notice."""
    from . import whygame
    from .dashboard import notice, sources
    first, last = int(m[1]), int(m[2])
    found = gamelogs.crashes(first - EARLIER, last + 2, run)
    if found is None:                                        # a PC that has just run out of something is slow to answer
        sleep(whygame.JOURNAL_AGAIN)
        found = gamelogs.crashes(first - EARLIER, last + 2, run)
    if found is None:
        print(f"tgos why: {gamelogs.NOT_READ}", file=sys.stderr)
        return 1
    rows = sorted((r for r in found[0] if first <= int(r.written) <= last), key=lambda r: r.at)
    ended, running = logs(home, rows, run)
    mine, known, starts = [], {}, []
    for r in rows:
        s = of_a_game(r, ended + running)
        if s and s.end is None and not of_steam(r):
            own = beside(r, s)
            s, c = open_start(r, s, home, ask, sleep)
            if c:
                known[id(r)] = c
                mine.append(r)
                starts.append(whygame.instance(s))
                continue
            if s is None and not own:
                print(f'"{gamelogs.quoted(name_of(r) or r.comm, 60)}" crashed beside a game or after it, and nobody is told.')
                continue
        if (s is None or s.end is None) and of_steam(r):
            s, gone = steams(r, home, run, ask, sleep)
            if s is None and gone:
                mine.append(r)
                continue
        if s is None and not of_steam(r):
            mine.append(r)
        elif s is None or s.by_system:
            print(f'"{gamelogs.quoted(name_of(r) or r.comm, 60)}" crashed as a part of a game of Steam\'s: {"the game goes on" if s is None else "the game has a report of its own"}.')
        elif s.end is not None and r.written > s.end + whygame.SETTLE - whygame.STEP and r.at <= s.end + 1 and (name := whygame.instance(s)):
            print("The crash of a game was written down only after the game had been looked at, so that's done again.")
            whygame.check(name, home, tell=tell and (lambda p, *_: tell(p, lambda: None)), run=run, sleep=sleep)       # saving a large game's memory took that long
        else:
            print(f'"{gamelogs.quoted(name_of(r) or r.comm, 60)}" crashed as a part of a game: the game\'s own report says it.')
    # The desktop's own program that took all of these with it, if its record was written before theirs: that was told then, and now the report also names them.
    desk = next((d for d in found[0] if mine and int(d.written) < first and d.comm in gamelogs.DRAWS and d.unit == DESKTOP[d.comm] and all(-2 <= r.at - d.at <= 5 for r in mine)), None)
    before = [r for r in found[0] if desk and int(r.written) < first and -2 <= r.at - desk.at <= 5 and (r is desk or of_a_game(r, ended + running) is None)]          # ... beside those that it named
    all_ = together([*mine, *before], home, ask, sleep, run=run, known=known)
    told = lambda x: any(x.record is r for r in before)  # noqa: E731
    all_ = all_ if all_ and all_[0].desktop else [x for x in all_ if not told(x)]                # the desktop's own had been ended from outside, so it took nothing with it
    if not all_:
        print("Nothing to tell.")
        return 0
    lead = all_[0]
    if lead.desktop in gamelogs.DRAWS:                       # a game that went with it is told as that. Its end can be written down late, or only by systemd, if Steam went too
        until = lead.record.at + gamelogs.WITH_THE_DESKTOP + 2 * whygame.STEP
        for turn in range(OPEN // GOING[0]):
            went = [s for s in ended + gamelogs.unwritten(home, lead.record.at - graphics.DAY, time.time() + 1, run)
                    if s.end is not None and not s.is_heroic and lead.record.at - gamelogs.BEFORE <= s.end <= lead.record.at + gamelogs.WITH_THE_DESKTOP]
            if went:
                print("A part of the desktop crashed, and a game ended with it: the game's own report says it.")
                for s in went:
                    if not s.by_system and lead.record.written > s.end + whygame.SETTLE - whygame.STEP and (name := whygame.instance(s)):       # it was looked at before this record was there
                        whygame.check(name, home, tell=tell and (lambda p, *_: tell(p, lambda: None)), run=run, sleep=sleep)
                return 0
            if not running or turn + 1 >= GOING[1] and time.time() >= until:
                break
            sleep(GOING[0])
            ended, running = logs(home, [], run)
    all_, leaving, calls = leaves(all_, run)
    lead = all_[0]
    lead.times = count(lead, home)
    twice = {x.mark for x in all_ for at, pid in crashes_of(x, home) if pid != x.record.pid and abs(at - x.record.at) <= TOGETHER}          # another process of it crashed with it, and that was looked at already
    if not leaving:
        for x in all_:
            whygame._note(crash_times(home), f"{int(x.record.at)} {x.record.pid} {x.mark}")
    a = around(all_, home, run, calls)
    for _ in range(graphics.LAST_WORD // graphics.SETTLE):
        if a.card is None or a.card.state != "open" or not 0 <= time.time() - a.card.at < graphics.LAST_WORD:
            break
        sleep(graphics.SETTLE)                               # the driver may still be restarting the card, and "restart the PC" must be right when it is said
        a = around(all_, home, run, calls)
    path, now = problems.user_dir(home).parent / "game-told", time.time()
    was = whygame.told_lately(path, DAYS)
    days = {time.localtime(at)[:3] for at, what in was if what.rpartition("-")[0] == f"program-{lead.mark}"} | {time.localtime(now)[:3]}          # with any signal
    over = {what for _, what in was if what.startswith("last-")}
    p, cause = report(all_, a, sources.local_boot_id() or "", leaving, len(all_) == 1 and len(days) >= ON_DAYS and f"last-{lead.mark}" not in over)
    print(problems.as_text(p), flush=True)
    try:
        problems.save(p, problems.user_dir(home), sync=True)
        for name in filter(None, starts):                    # if the game's end is written down after all, its report takes the place of this one
            whygame._note(path, f"report-{name} {p.id}")
    except (OSError, ValueError) as exc:
        print(f"tgos why: the report couldn't be saved: {exc}", file=sys.stderr)
    if leaving or a.closed_for_memory or not whygame.notices_on(home) or cause == "graphics" and (a.card_told or whygame.tells_the_card(a.card, ended, running, lambda u: gamelogs.unit_gone(u, ask), graphics.told(home))):
        return 0
    if told(lead) or cause == "graphics" and any(s.end >= a.card.at - 1 and whygame.look_into(s, home, whygame.game_entries(), run, ended)[1].cause == "graphics" for s in ended[-3:]):
        print(f"No notice: {'the crash of the desktop was looked at before' if told(lead) else 'a game ended with the graphics card too, and its own report says it'}.")
        return 0
    today = [(at, what) for at, what in was if now - at < graphics.DAY]
    per = Counter(what for _, what in today)
    fresh = [x.key for x in all_ if x.mark not in twice and (cause in WITH_A_STEP or f"last-{x.mark}" not in over) and per[x.key] < A_DAY and not any(what == x.key and now - at < AGAIN for at, what in today)]
    if not fresh or sum(what == "program" and now - at < MANY_SECONDS for at, what in today) >= AT_ONCE:
        print("Such a crash was told not long ago, so there's no notice this time.")
        return 0
    for what in ("program", *(f"start-{x}" for x in starts if x)):           # noted first: the next crash can come while this notice waits for a game to end
        whygame._note(path, what)
    seen = [*(x.key for x in all_), *([f"last-{lead.mark}"] if LAST_TIME in p.summary else [])]         # ... and these when it is on the screen: a notice that nobody saw makes no program fall silent
    mine_ = [at for at, what in whygame.told_lately(path, DAYS) if what == "program"][-1:]

    def still() -> bool:
        """Of several notices that wait behind a full screen the last one is shown, and none after an hour, but for the time in which nobody sat there: the page Problems has them all."""
        return time.time() - now - notice.away[0] < STALE and [at for at, what in whygame.told_lately(path, DAYS) if what == "program"][-1:] == mine_
    card = lambda: a.card and graphics.note(home, a.card, "program")  # noqa: E731
    if tell:
        tell(p, card)
        for what in seen:
            whygame._note(path, what)
    else:
        whygame.tell_or_keep(home, p, still, note=seen, card=a.card and (a.card.at, a.card.last, "program"))
    return 0


class Programs:
    """Listens to systemd's records of this account's crashes, and hands over those that come together: SETTLE seconds after the last one, LONGEST after the first. It works nothing out.
    It also hears of the start and the end of each unit that Steam makes for a game. A game whose unit has ended and whose end Steam's log does not have LOG_LATE seconds later is handed over too:
    the log is then in a new form or in another place, and nobody else would notice that the game closed (D-406). BACK: the crashes of so many seconds before now count too, because nobody listened then: at the
    login the watcher starts together with the desktop."""

    def __init__(self, ended, log: graphics.NewLines | None = None, back: float | None = None, run=gamelogs.run_bounded, gone=gamelogs.unit_gone):
        argv = ("journalctl", "--quiet", "--no-pager", "--follow", "--lines=0", "--output=json", f"--output-fields={gamelogs.CRASH_FIELDS},{gamelogs.UNIT_FIELDS}", *gamelogs.of_mine(),
                "+", f"_UID={os.getuid()}", gamelogs.UNIT_STARTED, gamelogs.UNIT_USED)
        self.ended, self.log = ended, log or graphics.NewLines(allowed=lambda: True, argv=argv, parse=lambda line: gamelogs.unit_line(line) or gamelogs.record(line))
        self.seen: tuple[float, float, float, float] | None = None              # (when the first was seen, when the last, and what their records say)
        self.handed: list[float] = []
        self.back, self.born, self.run, self.gone, self.known = back, time.monotonic(), run, gone, set()
        self.lost: list[float] = []                              # when games were handed over whose end Steam's log didn't have
        self.began: dict[str, tuple[float, float, float]] = {}   # by unit: when its start was seen, when that was by its record, and when systemd is asked next whether it still runs
        self.named: set[str] = set()                             # Steam's numbers of the games that had a unit with the known name
        self.without: dict[str, float] = {}                      # ... and of those that run without one: when that was seen first
        self.over: dict[str, tuple[float, float, float]] = {}    # by Steam's number of a game: when the end of its unit was seen, when its start (0: before this watcher), and when it ended

    def _unit(self, x: gamelogs.UnitLine, now: float) -> None:
        if not x.ended:
            self.over.pop(x.app, None)                           # that was its install step, or it was started again at once
            if len(self.began) < gamelogs.MAX_PIDS:
                self.began[x.unit] = now, x.at, now + LOG_LATE
                self.named.add(x.app)
            return
        seen = self.began.pop(x.unit)[0] if x.unit in self.began else self.over[x.app][1] if x.app in self.over else 0.0
        others = [u for u in self.began if u.startswith(f"app-steam-app{x.app}-")]
        if others and self.gone(f"app-steam-app{x.app}-*.scope"):            # tries before it that failed at once: systemd wrote no line about their end
            for u in others:
                del self.began[u]
            others = []
        if not others:
            self.over[x.app] = now, seen, x.at

    def names_known(self, running: list[str]) -> bool | None:
        """Does Steam still name its units in the way that TGOS knows? RUNNING: the games of its log that it started since this watcher began. The name is also how a running game keeps its memory (tgos-game-memory).
        True once a unit with that name came, False if a game has run for LOG_LATE seconds without one, None while nobody can tell."""
        now = time.monotonic()
        self.without = {app: self.without.get(app, now) for app in running if app not in self.named}
        return True if self.named else False if self.log.p is not None and any(now - at >= LOG_LATE for at in self.without.values()) else None

    def look(self, wrote: dict[str, float] = {}) -> list[str]:  # noqa: B006
        """WROTE: when Steam's log said last that a game has ended (whygame.Watcher). Returns the games that have ended and whose end that log doesn't have."""
        now, lost = time.monotonic(), []
        rows = self.log.rows()
        if self.back is not None and self.known:                 # the second look: by now journalctl listens
            missed = gamelogs.crashes(time.time() - self.back - (now - self.born), time.time() + 1, self.run)      # by the time that has passed: the clock may have been put right since
            self.back = None
            rows += [r for r in reversed((missed or ([], True))[0]) if (r.pid, r.at) not in self.known | {(x.pid, x.at) for x in rows if isinstance(x, Record)}]
        if self.back is not None:
            self.known |= {(0, 0.0), *((x.pid, x.at) for x in rows if isinstance(x, Record))}
        for unit, (seen, at, ask) in list(self.began.items()):
            if now >= ask:                                       # systemd writes no line about the end of a unit that did next to nothing (gamelogs.seen_by_systemd)
                self.began[unit] = seen, at, now + min(ASK, now - seen + LOG_LATE)
                if self.gone(unit):
                    rows.append(gamelogs.UnitLine(unit, gamelogs.STEAM_UNIT.fullmatch(unit)[1], at, True))
        for r in rows:
            if isinstance(r, gamelogs.UnitLine):
                self._unit(r, now)
            elif r.signal != SIGQUIT:
                if self.seen and not self.seen[2] - LONGEST - QUIET <= r.written <= self.seen[3] + LONGEST + QUIET:      # the clock was set in between: one check of all that time finds old crashes too
                    self._hand_over(now)
                begun, _, first, last = self.seen or (now, now, r.written, r.written)
                self.seen = begun, now, min(first, r.written), max(last, r.written)
        for app, (over, seen, at) in list(self.over.items()):
            self.lost = [x for x in self.lost if now - x < MANY_SECONDS]
            if now - over < LOG_LATE:
                continue
            if app in wrote and wrote[app] >= seen - gamelogs.BEFORE:
                del self.over[app]
            elif now - over > MANY_SECONDS or len(self.lost) < MANY or now - self.lost[-1] >= QUIET:      # else it waits for its turn: another game can be the one that crashed
                del self.over[app]
                lost.append(app)
                if now - over <= MANY_SECONDS:
                    self.lost.append(now)
                    self.ended(f"steam-{app}-{int(at)}")
        if self.seen is None:
            return lost
        begun, latest, *_ = self.seen
        self.handed = [x for x in self.handed if now - x < MANY_SECONDS]
        if (now - latest >= SETTLE or now - begun >= LONGEST) and (len(self.handed) < MANY or now - self.handed[-1] >= QUIET):
            self._hand_over(now)
        return lost

    def _hand_over(self, now: float) -> None:
        _, _, first, last = self.seen
        self.seen = None
        self.handed.append(now)
        self.ended(f"program-{int(first)}-{int(last)}")


def unseen(run=gamelogs.run_bounded) -> str:
    """Why there can have been a crash in the last week that last() doesn't know, as a sentence."""
    found = gamelogs.crashes(time.time() - WEEK, time.time() + 1, run)
    return gamelogs.NOT_READ if found is None else gamelogs.TOO_MANY if not found[1] else "" if found[0] else gamelogs.blind_spot(time.time(), run)


PAGES = 4 * gamelogs.JOURNAL_RECORDS       # lines about the units of a program that has one for each page: enough to find one that was there before the crash


def went_on(x: Crashed, home: Path, run=gamelogs.run_bounded) -> bool:
    """Did the rest of this program go on after the crash, until it was closed later? Asked when its unit has ended: systemd wrote down when that was. Not if a report says that the program crashed: what it leaves
    behind can keep its unit for long."""
    r = x.record
    m = UNIT.fullmatch(r.unit)
    pages = f"app-flatpak-{m['flatpak']}-" if m and m["flatpak"] and pages_apart(gamelogs.unescaped(m["flatpak"]), home) else ""          # it has a unit for each page, and the crashed one's ended with it
    try:
        got = run(["journalctl", "--quiet", "--no-pager", f"--lines=+{PAGES if pages else 1}", "--output=json", f"--output-fields={gamelogs.UNIT_FIELDS}", f"--since=@{int(r.at)}", f"--until=@{int(time.time()) + 1}",
                   *([f"--grep={re.escape(pages)}"] if pages else []), f"_UID={os.getuid()}", *([] if pages else [f"USER_UNIT={r.unit}"]), gamelogs.UNIT_STARTED, gamelogs.UNIT_USED])
        firsts = {}                                          # of each unit the first line decides: one that ends there had begun before the crash. A program that the login starts has the same unit at the next one
        for line in map(json.loads, got.stdout.splitlines()):
            if line["USER_UNIT"] == r.unit or pages and line["USER_UNIT"].startswith(pages):
                firsts.setdefault(line["USER_UNIT"], line)
        if not any(f"MESSAGE_ID={x['MESSAGE_ID']}" == gamelogs.UNIT_USED and int(x["__REALTIME_TIMESTAMP"]) / 1e6 > r.written + SETTLE + GOING[0] * GOING[1] for x in firsts.values()):
            return False
    except (OSError, ValueError, KeyError, IndexError, TypeError, RecursionError, subprocess.SubprocessError):
        return False
    return not any(p.kind == "program" and abs(problems.seconds(p.time) - r.at) <= LONGEST and x.name in p.title + p.summary for p in problems.read_all(home)[0])


def last(home: Path, want: str = "", since: float = 0.0, run=gamelogs.run_bounded, ask=subprocess.run) -> tuple[list[Crashed], Around, bool] | str | None:
    """For `tgos why`: the programs that crashed last, after `since`, or the last crash of a program with the word `want` in its name. A sentence if only a part of that one crashed."""
    from . import whygame
    from .games import _matches, _words
    found = gamelogs.crashes(max(since, time.time() - WEEK), time.time() + 1, run)
    found = [r for r in (found or ([], True))[0] if r.at > since]
    starts, rows, known = sum(logs(home, found, run), []), [], {}
    for r in found:
        s = of_a_game(r, starts)
        going = s is not None and s.end is None and not of_steam(r)
        c = open_start(r, s, home, ask)[1] if going else None
        if s is None or c or going and beside(r, s):
            rows.append(r)
            known.update({id(r): c} if c else {})
    part, closed = None, ended_from_outside(rows, home, run)
    for r in rows:
        if id(r) in closed:
            continue
        c, why = (known[id(r)], "") if id(r) in known else crashed(r, home, ask)
        words = [name_of(r), *([c.name, c.app.id if c.app else ""] if c else [x.name for x in [app_of(r.unit, home)] if x])]
        if want and not any(_matches("".join(_words(want)), k) for k in words if k):
            continue
        if c and not (c.desktop or c.by or of_steam(r) or name_of(r).lower().startswith(OWN_WINDOW)) and went_on(c, home, run):          # their own window kept the unit, and PART knows their pages
            c, why = None, GOES_ON
        if c:
            near = [x for x in rows if abs(x.written - r.written) <= SETTLE]
            all_ = together(sorted(near, key=lambda x: x.at), home, ask, lambda _: None, lambda _: None, run, known | {id(r): c})
            if not all_:                                     # this look at one crash alone found that its program was being closed
                continue
            all_ = sorted(all_, key=lambda x: x.name != c.name) if want and not all_[0].desktop and not c.desktop else all_
            all_, leaving, calls = leaves(all_, run) if len(all_) == 1 else (all_, False, None)
            all_[0].times = count(all_[0], home)
            return all_, around(all_, home, run, calls), leaving
        part = part or (want and why in (GOES_ON, A_PART) and (r, why))
    if part:
        part, why = part
        app = app_of(part.unit, home)
        return f"A part of {app.called} (\"{gamelogs.quoted(name_of(part) or part.comm, 60)}\") crashed at {problems.local_time(problems.utc(part.at))}.{' The rest of the program went on.' if why == GOES_ON else ''}"
    return None
