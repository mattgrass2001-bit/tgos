"""What the console mode's settings show and change where no part of KDE does it for a screen of ours: the picture on the TV, updates, the security checks, the
launchers that are here and the games they start, and the switches for the ways into console mode. Everything runs as the person who is signed in, and needs no password.

`answer(what, value)` takes and gives plain dictionaries (service.py carries them as JSON). A question that can't be answered gives {"error": why}, for the log.
"""
from __future__ import annotations

import contextlib
import json
import math
import os
import re
import select
import signal
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import library, shell, tray

AUTOSTART = "org.tgos.Console.desktop"
DESKTOP_FILE = Path("/usr/share/applications") / AUTOSTART
KEEP_WITHIN = 15.0          # seconds to say that a new picture can be seen; without an answer the old one comes back
LONG_AGO = 30 * 86400.0     # a TV that was not there for so long is not waited for anymore
SELDOM = 60.0               # and one that has been away for some time is looked for once in so many seconds
MODE = re.compile(r"(\S+):(\d+)x(\d+)@([\d.]+)([*!]*)")
COLORS = re.compile(r"\x1b\[[0-9;]*m")


class Failed(Exception):
    pass


def run(argv: list[str], seconds: float = 10) -> str:
    try:
        p = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=seconds, stdin=subprocess.DEVNULL, env=os.environ | {"LC_ALL": "C.UTF-8"})
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Failed(f"{argv[0]}: {e}") from e
    if p.returncode:
        raise Failed(f"{argv[0]} ended with {p.returncode}: {(p.stderr or p.stdout).strip()[-300:]}")
    return p.stdout


WRITES = threading.Lock()


def write(file: Path, text: str) -> None:
    """The whole text or none of it, and on the disk by the end: the PC's power can go next."""
    file.parent.mkdir(parents=True, exist_ok=True)
    new = file.with_name(f".{file.name}.new")
    with WRITES, open(new, "w") as f:           # one after the other: several questions are answered at the same time
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
        os.replace(new, file)
    folder = os.open(file.parent, os.O_RDONLY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


# --- the picture on the TV --------------------------------------------------------------------------------------------------------------------------------------

def screens(text: str) -> list[dict]:
    """The screens that are on, from `kscreen-doctor -o`. Its JSON leaves out HDR and the variable refresh rate. `same`: the names of the others that show the same picture."""
    out: list[dict] = []
    for raw in COLORS.sub("", text).splitlines():
        line = raw.strip()
        if m := re.match(r"Output: (\S+) (\S+) ?(\S*)", line):
            out.append({"name": m[2], "uuid": m[3] or m[2], "on": False, "modes": [], "mode": "", "hdr": None, "vrr": None, "id": m[1], "of": "0", "place": None, "scale": 1.0, "turned": False})
        elif not out:
            continue
        elif line == "enabled":
            out[-1]["on"] = True
        elif line.startswith("Modes:"):
            for m in MODE.finditer(line):
                out[-1]["modes"].append({"id": m[1], "width": int(m[2]), "height": int(m[3]), "hz": float(m[4])})
                if "*" in m[5]:
                    out[-1]["mode"] = m[1]
        elif m := re.match(r"replication source: ?(\d+)$", line):
            out[-1]["of"] = m[1]
        elif m := re.match(r"Geometry: (-?\d+),(-?\d+) ", line):
            out[-1]["place"] = [int(m[1]), int(m[2])]
        elif m := re.match(r"Scale: ([\d.]+)$", line):
            out[-1]["scale"] = float(m[1]) or 1.0
        elif m := re.match(r"Rotation: (\d+)$", line):
            out[-1]["turned"] = int(m[1]) in (2, 8, 32, 128)       # a quarter, to either side, also mirrored
        elif m := re.match(r"HDR: (enabled|disabled)$", line):
            out[-1]["hdr"] = m[1] == "enabled"
        elif m := re.match(r"Vrr: (\w+)$", line):
            out[-1]["vrr"] = {"never": False, "automatic": True, "always": True}.get(m[1].lower())
    out = [s for s in out if s["on"]]
    whose = {s["id"]: s["of"] if any(o["id"] == s["of"] for o in out) else s["id"] for s in out}
    for s in out:
        s["same"] = [o["name"] for o in out if o is not s and whose[o["id"]] == whose[s["id"]]]
    return out


def the(name: str, found: list[dict]) -> dict:
    """The screen of that name or uuid; without one the first."""
    if not found:
        raise Failed("no screen is on")
    if not name:
        return found[0]
    if not (mine := next((s for s in found if name in (s["name"], s["uuid"])), None)):
        raise Failed(f"{name} is not among the screens that are on")
    return mine


def shape(mode: dict) -> list:
    """What stays the same about a mode: its number changes when the TV was off."""
    return [mode["width"], mode["height"], mode["hz"]]


def shown(screen: dict, key: str):
    return next((shape(m) for m in screen["modes"] if m["id"] == screen["mode"]), None) if key == "mode" else screen[key]


def beside(found: list[dict], tv: dict, mode: list) -> dict[str, list[int]]:
    """Where the other screens go when the TV gets this mode: what stands to its right or below it moves along, as in KDE's own settings. KWin leaves it where it is, and then the mouse can't
    get over the gap, or two screens show the same part of the desktop."""
    was = shown(tv, "mode")
    if not was or not tv["place"] or tv["of"] != "0":           # a screen that copies another one takes no room
        return {}

    def size(mode):                                             # rounded as KWin does it: a gap of one point stops a slow mouse
        return [math.floor(n / tv["scale"] + 0.5) for n in (mode[1::-1] if tv["turned"] else mode[:2])]
    (wide, high), (wider, higher), (x, y) = size(was), size(mode), tv["place"]
    out = {}
    for s in found:
        if s is not tv and s["place"] and s["of"] == "0":
            left, top = s["place"]
            to = [left + (wider - wide if left >= x + wide / 2 else 0), top + (higher - high if top >= y + high / 2 else 0)]
            if to != [left, top]:
                out[s["uuid"]] = to
    return out


def tell_kscreen(*what: str) -> None:
    said = run(["kscreen-doctor", *what])
    if "not found" in said:                                     # it ends with 0 then too
        raise Failed(said.strip()[-300:])


def trial(env=os.environ) -> Path:
    """The note of what to go back to, for as long as nobody has said that the new picture can be seen."""
    state = env.get("XDG_STATE_HOME", "")
    return Path(state if state.startswith("/") else Path.home() / ".local/state") / "tgos/console-picture.json"


@dataclass
class Trial:
    """What one screen was given without an answer yet, by the names "mode", "hdr", "vrr" and "places"."""
    back: dict = field(default_factory=lambda: {"places": {}})  # what it had. "mode": its shape. "places": where the other screens were
    tried: dict = field(default_factory=lambda: {"places": {}})  # everything it got since
    at: float = field(default_factory=time.time)
    found: bool = False                                         # it comes from the note: somebody may have chosen another picture since
    due: float = 0.0                                            # when it goes back
    first: float = 0.0                                          # since when that is tried in vain, and why
    why: str = ""


class Picture:
    """Changes one screen. What it changes goes back by itself unless somebody says in time that it can be seen: the TV may show nothing at all. Going back is tried until the old picture
    is really there, because a TV that is switched off or to another input for a moment is no screen in that moment. The longer it is away, the less often.

    KWin keeps a new picture at once, also over a restart. So what to go back to stands in a file, NOTE, until there is an answer: somebody who sees nothing turns the PC off. The next start of the
    service goes back then, and an entry in the person's autostart list, SIGN_IN, brings that start at the next sign-in. It is there only as long as the note.

    KWin keeps the picture with the TV and not with its socket, and names both by the same uuid. So does the note: the old picture comes back on whichever socket the TV is by then, and a TV that is
    gone keeps nobody from changing another screen."""

    def __init__(self, ask=lambda: run(["kscreen-doctor", "-o"]), tell=tell_kscreen, wait: float = KEEP_WITHIN, again: float = 3.0, note: Path | None = None, sign_in: Path | None = None):
        self.ask, self.tell, self.wait, self.again, self.note, self.sign_in = ask, tell, wait, again, note, sign_in
        self.lock = threading.RLock()
        self.trials: dict[str, Trial] = {}                      # by the uuid of the screen
        self.asked = ""                                         # the one that somebody is asked about
        self.timer: threading.Timer | None = None
        self.turn = 0                                           # which timer counts: one that has gone off already may be waiting for the lock while the next change is made

    @property
    def back(self) -> dict | None:
        """What still has to go back, of the first screen that has something."""
        return next((t.back for t in list(self.trials.values())), None)

    def screen(self, name: str = "") -> dict:
        return the(name, screens(self.ask()))

    def put(self, name: str, key: str, value, places: dict[str, list[int]] | None = None) -> dict:
        """Changes one thing, with the places of the other screens, and looks whether it is so now."""
        found = screens(self.ask())
        now = the(name, found)
        name = now["name"]
        if key == "mode":
            value = next((m["id"] for m in now["modes"] if value in (m["id"], shape(m))), None)
            if value is None:
                raise Failed(f"{name} has no such mode")
        elif now[key] is None:
            raise Failed(f"{name} can't do that")
        what = [f"output.{s['name']}.position.{x},{y}" for s, (x, y) in ((the(n, found), to) for n, to in (places or {}).items()) if s["place"] != [x, y]]
        if now[key] != value:
            what.insert(0, f"output.{name}." + {"mode": f"mode.{value}", "hdr": f"hdrAndWcg.{'enable' if value else 'disable'}", "vrr": f"vrrpolicy.{'automatic' if value else 'never'}"}[key])
        if what:
            self.tell(*what)                                    # in one call: no moment with a gap between two screens
            now = self.screen(name)
            if now[key] != value:
                raise Failed(f"{name} did not take {key} {value}")
        return now

    def change(self, value: dict) -> dict:
        with self.lock:
            found = screens(self.ask())
            now = the(str(value.get("name", "")), found)
            key = next((k for k in ("mode", "hdr", "vrr") if k in value), None)
            new = value.get(key)
            if key == "mode" and new not in [m["id"] for m in now["modes"]] or key in ("hdr", "vrr") and (not isinstance(new, bool) or now[key] is None) or key is None:
                raise Failed(f"{now['name']} can't do that")
            means = next(shape(m) for m in now["modes"] if m["id"] == new) if key == "mode" else new
            places = beside(found, now, means) if key == "mode" else {}
            self.asked = now["uuid"]
            old = self.trials.get(self.asked) or Trial()        # a second change before the first was kept goes back to the picture that was seen last
            tried = {key: [*old.tried.get(key, []), means], "places": old.tried["places"] | {n: [*old.tried["places"].get(n, []), to] for n, to in places.items()}}
            trial = self.trials[self.asked] = Trial({key: shown(now, key)} | old.back | {"places": {n: the(n, found)["place"] for n in places} | old.back["places"]}, old.tried | tried)
            self.remember()
            try:
                now = self.put(self.asked, key, new, places)
                trial.due = time.monotonic() + self.wait        # from now on: a TV can need two seconds to change
                return now
            finally:
                self.later()                                    # a change that failed is due at once

    def later(self) -> None:
        """Sets the timer for what is due next."""
        if self.timer:
            self.timer.cancel()
        self.turn += 1
        if self.trials:
            self.timer = threading.Timer(max(0.0, min(t.due for t in self.trials.values()) - time.monotonic()), self.restore, [self.turn])
            self.timer.daemon = True
            self.timer.start()

    def keep(self) -> dict:
        """False: it was too late, and the old picture is back, or the screen in question is gone, and somebody has said yes to the question on another one."""
        with self.lock:
            had = self.trials.pop(self.asked, None) if self.seen() else None
            if had:
                self.remember()
                self.later()
            return {"kept": had is not None}

    def seen(self) -> bool:
        try:
            return self.asked in [s["uuid"] for s in screens(self.ask())]
        except Failed:                                          # it can't be read just now: then somebody's word counts
            return True

    def restore(self, turn: int | None = None) -> None:
        """What is due goes back. Without the number of a timer everything does."""
        with self.lock:
            if not self.trials or turn not in (None, self.turn):
                return
            for uuid, trial in list(self.trials.items()):
                now = time.monotonic()
                if turn is not None and trial.due > now:
                    continue
                try:
                    self.go_back(uuid, trial)
                    del self.trials[uuid]
                    self.remember()
                except Failed as e:
                    trial.first = trial.first or now
                    trial.due = now + max(self.again, min(SELDOM, (now - trial.first) / 10))        # a TV that was off for ten minutes waits for one at most
                    if trial.why != str(e):
                        trial.why = str(e)
                        print(f"the old picture is not back yet: {e}", flush=True)
            self.later()

    def go_back(self, uuid: str, trial: Trial) -> None:
        found = screens(self.ask())
        here = the(uuid, found)
        for key in [k for k in ("mode", "hdr", "vrr") if k in trial.back]:
            if trial.found and shown(here, key) not in trial.tried[key]:        # somebody has chosen another one since
                continue
            if key == "mode" and trial.back[key] not in [shape(m) for m in here["modes"]]:          # it doesn't offer that one anymore, for example on another socket
                continue
            places = {s["uuid"]: trial.back["places"][s["uuid"]] for s in found if s["uuid"] in trial.back["places"] and s["place"] and (not trial.found or s["place"] in trial.tried["places"][s["uuid"]])}
            self.put(uuid, key, trial.back[key], places if key == "mode" else None)

    # --- the note
    def remember(self) -> None:
        if not self.note:
            return
        try:
            if self.trials:
                write(self.note, json.dumps({uuid: {"back": t.back, "tried": t.tried, "at": t.at} for uuid, t in self.trials.items()}))
                write(self.sign_in, "[Desktop Entry]\nType=Application\nName=Console mode: the old picture\nExec=systemctl --user start tgos-console.service\nTryExec=tgos-console\nIcon=org.tgos.Console\nOnlyShowIn=KDE;\n")
            else:
                for file in (self.sign_in, self.note):
                    file.unlink(missing_ok=True)
        except OSError as e:                                    # a disk that is full: KWin can't keep the new picture there either
            print(f"the old picture is not written down, or its note is still there: {e}", flush=True)

    def recover(self) -> None:
        """At the start of the service: a new picture that had no answer when the last one ended goes back."""
        with self.lock:
            if self.trials or not self.note:
                return
            found = {}
            try:
                for uuid, said in json.loads(self.note.read_text()).items():
                    found[uuid] = t = Trial(said["back"], said["tried"], said["at"], found=True)
                    [t.tried[key] for key in t.back], [t.tried["places"][name] for name in t.back["places"]]      # KeyError: another version wrote it
                self.trials = {uuid: t for uuid, t in found.items() if time.time() - t.at < LONG_AGO}
            except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
                if not isinstance(e, FileNotFoundError):
                    print(f"no old picture to go back to: {type(e).__name__}: {e}", flush=True)
            if not found or self.trials != found:
                self.remember()
            self.later()


# --- updates and security: the dashboard's own reading ------------------------------------------------------------------------------------------------------------

# The words of tgos-failed-updates for a PC that gets new versions by itself, daily() and follows(). Anything else, such as "on until the next restart, then off" or an address that isn't TGOS's, is for the dashboard to say
AS_USUAL, ARRIVE = re.compile(r"on[,;]|switched off"), ("the tested versions of the ", "the developer builds of the ")


def updates() -> dict:
    from ..dashboard import updates as U
    from ..dashboard.actions import CommandResult
    try:
        p = subprocess.run(U.STATUS_COMMAND, capture_output=True, text=True, errors="replace", timeout=30, stdin=subprocess.DEVNULL)
        v = U.view(CommandResult(U.STATUS_COMMAND, p.returncode, p.stdout, p.stderr))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Failed(str(e)) from e
    if v.state != "ok":
        raise Failed(v.message)
    said, daily = json.loads(p.stdout), v.daily.removeprefix("Daily update: ")        # what the view has only in words
    follows, new = str(said.get("follows") or ""), bool(v.ready) and said["loaded"].get("same") is not True
    # `look`: more than a line can say went wrong, and the dashboard says it
    # `ready`: a new version is loaded. `other`: the next start runs something else, for example the older version that somebody chose, or this one with another kernel parameter
    # `held`, `off`: nothing comes by itself, because this PC stays on one version, or because the daily update is switched off
    return {"running": v.running, "busy": v.updating, "ready": bool(v.restart and new), "other": bool(v.restart and not new), "after": v.restart,
            "held": follows.startswith(U.ON_HOLD), "off": daily.startswith("switched off"),
            "look": bool(v.check or v.not_written or v.lost or v.trouble or daily and not AS_USUAL.match(daily) or follows and not follows.startswith((U.ON_HOLD, *ARRIVE)))}


BY_THE_PERSONS_SYSTEMD = ["systemd-run", "--user", "--quiet", "--collect"]      # this service can't get other rights (NoNewPrivileges), and it is never a launcher's parent (INV-22)


def security() -> dict:
    """What the dashboard says in its first line. It measures again by itself when the last measurement is old, and so does this."""
    from ..dashboard import actions, simple
    from ..dashboard.model import build_model
    from ..dashboard.sources import gather
    m = build_model(gather(read_library=False))
    if (m.source.kind == "none" or m.source.stale) and actions.unit_startable(actions.STATUS_UNIT):
        try:
            run([*BY_THE_PERSONS_SYSTEMD, "--wait", "--", actions.PKEXEC, actions.TRIGGER, "status"], 90)
        except Failed as e:
            print(f"no new measurement: {e}", flush=True)
        m = build_model(gather(read_library=False))
    v = simple.build(m)
    return {"look": v.look, "title": v.title, "text": v.text.replace(": see below.", "."), "mode": v.mode, "attention": [x.title for x in v.attention]}


# --- the launchers, and the games they start --------------------------------------------------------------------------------------------------------------------------

BIG_PICTURE = "steam://open/bigpicture"
# name, picture, its start menu entries (installed with the system or from a package of the maker's, and from Flathub), the address that opens it, what to know before
LAUNCHERS = (("Steam", "steam", ("steam.desktop", "com.valvesoftware.Steam.desktop"), BIG_PICTURE, ""),
             ("Heroic", "heroic", ("heroic.desktop", "com.heroicgameslauncher.hgl.desktop"), "", ""),
             ("Lutris", "lutris", ("net.lutris.Lutris.desktop", "net.lutris.Lutris.desktop"), "", "You’ll need a mouse"),
             ("Epic Games", "epic", ("", "com.epicgames.launcher.desktop"), "", "You’ll need a mouse"))


def data_folders(env=os.environ) -> list[Path]:
    home = env.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    return [Path(d) for d in (home, *(env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")) if d.startswith("/")]


def entry(files, folders: list[Path] | None = None) -> str:
    """The first of these start menu entries that is here, else ""."""
    return next((f for f in files if f for d in (folders if folders is not None else data_folders()) if (d / "applications" / f).is_file()), "")


def icon(file: str, folders: list[Path] | None = None) -> str:
    """What this start menu entry has as its icon: a name, or a file."""
    for d in folders if folders is not None else data_folders():
        try:
            return re.search(r"^Icon *= *(.*?) *$", (d / "applications" / file).read_text(errors="replace"), re.M)[1]
        except (OSError, TypeError):
            continue
    return ""


def launchers(folders: list[Path] | None = None) -> list[dict]:
    """The programs to get games with that are on this PC."""
    return [{"id": picture, "name": name, "about": about, "icon": icon(file, folders)} for name, picture, files, _address, about in LAUNCHERS if (file := entry(files, folders))]


def opens(file: str, address: str = "") -> None:
    """Opens a program by its start menu entry, as the start menu does: KDE starts it in a unit of its own, so its rules for launchers hold (D-282), and a game that it starts is no child of
    ours (INV-22). Opening the bare address instead would go through the desktop portal, which asks with a window for a mouse when two programs could open it, and becomes the program's parent.
    ExitType=cgroup: without KDE's own unit for the program, this one lives as long as the program."""
    run([*BY_THE_PERSONS_SYSTEMD, "--property=ExitType=cgroup", "--slice=app.slice", "--", "kstart", "--application", file.removesuffix(".desktop"), *(["--url", address] if address else [])])


BIG: list[str] = []             # Steam's entry in the start menu, when we have opened its screens for the couch


def show(file: str, address: str) -> None:
    opens(file, address)
    if address == BIG_PICTURE:
        BIG[:] = [file]


def desktop(value: dict) -> dict:
    """Back to the desktop. Steam goes with it: it stays in Big Picture otherwise, and lays its large overlay and Big Picture itself over a game that is played there. `steam`: a window of Steam's
    is open. Without one this would start it."""
    said = shell.leave()
    if said["desktop"] and BIG and value.get("steam") is True:
        try:
            opens(BIG.pop(), "steam://close/bigpicture")
        except Failed as e:                                     # the desktop is there all the same
            print(f"Steam stays in Big Picture: {e}", file=sys.stderr, flush=True)
    return said


def launch(value: dict) -> dict:
    here = next(((files, address) for _name, picture, files, address, _about in LAUNCHERS if picture == value.get("id")), None)
    if not here or not (file := entry(here[0])):
        raise Failed("no such launcher here")
    show(file, here[1])
    return {}


def wake(value: dict) -> dict:
    """Shows the window of a program that sits in the tray. Whoever asks names it, and which program that is this service reads itself."""
    here = next((i for i in tray.items(unit) if i["id"] == value.get("id")), None)
    if not here:
        raise Failed("no such program here")
    address = next((address for _name, _picture, files, address, _about in LAUNCHERS if here["file"] and here["file"] in files), None)
    if address is not None or not tray.wakes(here["id"]):       # a store's window for the couch, and a program whose icon only has a menu
        if not here["file"]:
            raise Failed("it has no entry in the start menu")
        show(here["file"], address or "")
    return {}


def handler(address: str) -> str:
    """The program that has registered this kind of address with the system, for a launcher that came as a single file."""
    from gi.repository import Gio
    found = Gio.AppInfo.get_default_for_uri_scheme(address.partition(":")[0])
    return found.get_id() or "" if found else ""


def play(value: dict) -> dict:
    """Asks the launcher that a game belongs to to start it. The address comes from the list of games that this service has read itself, never from whoever asks."""
    name = str(value.get("id", ""))
    if name not in LISTED:
        games()
    if not (game := LISTED.get(name)):
        raise Failed("no such game here")
    files = next(files for _name, picture, files, _address, _about in LAUNCHERS if picture == name.partition(":")[0])
    if not (file := entry((files[game.flatpak],)) or handler(game.open)):
        raise Failed(f"nothing here opens the games of {game.store}")
    opens(file, game.open)
    return {}


# --- whose window it is, and a game that hangs ---------------------------------------------------------------------------------------------------------------------------

def unit(pid) -> str:
    """The unit of systemd that a program belongs to, for example "app-steam-app400-1234.scope"; "" when it is in none of its own. Every program may read that, and it says nothing of what is in a game."""
    if not isinstance(pid, int) or pid < 2:
        return ""
    try:
        path = Path(f"/proc/{pid}/cgroup").read_text().strip().rpartition("\n")[2].partition("::")[2]
    except OSError:
        return ""
    name = next((part for part in reversed(path.split("/")) if part.endswith((".service", ".scope"))), "")
    return "" if re.match(r"user@|session-|init\.scope", name) else name


def stop(value: dict, patience: float = 3.0) -> dict:
    """Ends the programs whose windows a person has asked to close in vain: first politely, then for good. For a game that Steam has started, that is everything in the game's own unit."""
    ended = []
    for pid in [p for p in value.get("pids", []) if isinstance(p, int) and p > 1][:20]:
        its = unit(pid)
        try:
            if os.stat(f"/proc/{pid}").st_uid != os.getuid() or re.match(r"plasma-|tgos-|app-org\.tgos\.|dbus", its):
                continue
            ended.append((os.pidfd_open(pid), its))
        except OSError:
            continue
    for fd, _its in ended:
        kill(fd, signal.SIGTERM)
    end = time.monotonic() + patience
    for fd, its in ended:
        if not select.select([fd], [], [], max(0.0, end - time.monotonic()))[0]:
            kill(fd, signal.SIGKILL)
        os.close(fd)
        if re.fullmatch(r"app-steam-app\d+-\d+\.scope", its):
            try:
                run(["systemctl", "--user", "kill", "--signal=KILL", its])
            except Failed:
                pass                                            # nothing was left in it
    return {"ended": len(ended)}


def alive(value: dict, units: Path | None = None) -> dict:
    """Whether a game still runs that has no window at the moment: its own launcher may close a while before the game opens. Steam gives each game a unit. In that of
    another launcher, Wine's server is there as long as a Windows game is."""
    name, units = str(value.get("unit", "")), units or Path(f"/sys/fs/cgroup/user.slice/user-{os.getuid()}.slice/user@{os.getuid()}.service")

    def text(file: Path) -> str:
        try:
            return file.read_text(errors="replace")
        except OSError:                                         # it has ended meanwhile
            return ""
    if not re.fullmatch(r"app-[\w@.:\\-]+\.(scope|service)", name):
        return {"alive": False}
    folders = list(units.rglob(name))
    if re.match(r"app-steam-app\d", name):
        return {"alive": any("populated 1" in text(folder / "cgroup.events") for folder in folders)}
    return {"alive": any(text(Path(f"/proc/{pid}/comm")).strip() == "wineserver" for folder in folders for file in folder.rglob("cgroup.procs") for pid in text(file).split())}


def kill(fd: int, how: signal.Signals) -> None:
    try:
        signal.pidfd_send_signal(fd, how)
    except OSError:
        pass


# --- opening after signing in ----------------------------------------------------------------------------------------------------------------------------------------

ENTRY = "[Desktop Entry]\nType=Application\nName=Console mode\nExec=tgos-console\nTryExec=tgos-console\nIcon=org.tgos.Console\nOnlyShowIn=KDE;\nX-systemd-skip=true\n"


def autostart(env=os.environ) -> Path:
    return Path(env.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / AUTOSTART


def start(value: dict, file: Path | None = None) -> dict:
    """Whether the PC starts in console mode after signing in: an entry in the person's own autostart list, where KDE's settings show it too. It is read before the desktop starts
    (packaging/console/sign-in.sh), and systemd leaves it out when it starts the others of that list."""
    file = file or autostart()
    if value.get("on") is True:
        write(file, ENTRY)
    elif value.get("on") is False:
        file.unlink(missing_ok=True)
    try:                                                        # KDE's settings switch an entry off by marking it, and leave the file
        text = file.read_text(errors="replace")
        if not (off := bool(re.search(r"^Hidden\s*=\s*true\s*$", text, re.M | re.I))) and "X-systemd-skip" not in text:
            write(file, ENTRY)                                  # from a version whose console mode opened on top of the desktop
        return {"on": not off}
    except FileNotFoundError:
        return {"on": False}


BUTTON = "tgos-console-button.service"


def button(value: dict) -> dict:
    """Whether holding the center button opens console mode from the desktop (button.py). Off is systemd's own word for it, a masked unit: nothing of it runs then, and no controller is open."""
    if value.get("on") is True:
        shell.systemctl("reset-failed", BUTTON)                 # one that crashed too often starts again too
        steps = [("unmask", BUTTON), ("start", BUTTON)]
    else:
        steps = [("mask", "--now", BUTTON)] if value.get("on") is False else []
    for step in steps:
        code, said = shell.systemctl(*step)
        if code:
            raise Failed(f"systemctl {' '.join(step)}: {said}")
    code, said = shell.systemctl("show", "-P", "LoadState", BUTTON)
    if code:
        raise Failed(f"systemctl show: {said}")
    return {"on": said == "loaded"}


OVERLAY = ("off", "rate", "all")


def overlay(value: dict, env=os.environ) -> dict:
    """How much the performance overlay shows over a game (Meter.qml): a word in a file of its own."""
    file = Path(env.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "tgos/console-overlay"
    if value.get("show") in OVERLAY:
        write(file, value["show"] + "\n")
    try:
        said = file.read_text(errors="replace").strip()
    except FileNotFoundError:
        said = ""
    return {"show": said if said in OVERLAY else "off"}


# --- asking for the password ------------------------------------------------------------------------------------------------------------------------------------------------

LOCK, LOCKS = ["--file", "kscreenlockerrc", "--group", "Daemon", "--key"], ("Autolock", "LockOnResume")          # after minutes without a press, and after sleep


def fixed(env=os.environ) -> bool:
    """Whether whoever looks after this PC has locked one of the two against changes: [$i] behind the key, behind the group, or at the top of the file."""
    for folder in [env.get("XDG_CONFIG_HOME") or Path.home() / ".config", *(p for p in (env.get("XDG_CONFIG_DIRS") or "/etc/xdg").split(":") if p)]:
        try:
            text = (Path(folder) / LOCK[1]).read_text(errors="replace")
        except OSError:
            continue
        group, flag = "", r"\[\$\w*i\w*\]"
        for line in map(str.strip, text.splitlines()):
            if line.startswith("["):
                if re.fullmatch(flag, line) and not group or re.fullmatch(r"\[Daemon\]" + flag, line):
                    return True
                group = line
            elif group.startswith("[Daemon]") and re.match(rf"({'|'.join(LOCKS)})(\[\w+\])*{flag}", line):
                return True
    return False


def password(value: dict) -> dict:
    """Whether the PC asks for the password after sleep and after a while without a press. These are KDE's two settings, changed as its page "Screen Locking" does it: they are written, and
    KWin, which has the lock, is told to read them again. Locking by hand and signing in stay as they are."""
    def reads(key):
        return run(["kreadconfig6", *LOCK, key, "--default", "true"]).strip().lower() not in ("false", "no", "off", "0")         # as KDE reads it

    def writes(wanted):
        for key, on in wanted.items():
            run(["kwriteconfig6", *LOCK, key, "--type", "bool", str(on).lower()])
        run(["busctl", "--user", "--auto-start=no", "--timeout=5", "call", "org.freedesktop.ScreenSaver", "/ScreenSaver", "org.kde.screensaver", "configure"])

    is_ = {key: reads(key) for key in LOCKS}
    if value.get("on") in (True, False):
        try:
            writes(dict.fromkeys(LOCKS, value["on"]))
        except Failed:
            with contextlib.suppress(Failed):           # the switch shows what KWin does
                writes(is_)
            raise
        is_ = {key: reads(key) for key in LOCKS}
    return {"on": any(is_.values()), "fixed": fixed()}


LISTED: dict[str, library.Game] = {}


def games() -> dict:
    missing: list[str] = []
    found = library.games(Path.home(), left_out=missing)
    LISTED.update({g.id: g for g in found})
    return {"games": [asdict(g) for g in found], "left_out": missing}


PICTURE = Picture(note=trial(), sign_in=autostart().with_name("org.tgos.Console.picture.desktop"))
ANSWERS = {
    "games": lambda v: games(), "play": play, "launchers": lambda v: {"launchers": launchers()}, "launch": launch, "unit": lambda v: {"unit": unit(v.get("pid"))}, "stop": stop, "alive": alive,
    "tray": lambda v: {"tray": tray.items(unit)}, "wake": wake, "alone": lambda v: shell.take(), "desktop": desktop, "stands": shell.stands, "start": start, "button": button, "password": password, "overlay": overlay, "updates": lambda v: updates(), "security": lambda v: security(),
    "screen": lambda v: PICTURE.change(v) if len(v) > 1 else PICTURE.screen(str(v.get("name", ""))), "keep": lambda v: PICTURE.keep(), "back": lambda v: PICTURE.restore() or {},
}


def answer(what: str, value: dict) -> dict:
    if what not in ANSWERS:
        return {"error": f"nothing answers {what!r}"}
    try:
        return ANSWERS[what](value)
    except Exception as e:  # noqa: BLE001 - one question that fails must not end the service, which also has the controller
        return {"error": f"{type(e).__name__}: {e}"}


def main(argv: list[str] | None = None) -> int:
    """tgos-console-settings [start|button on|off]: the switches of console mode for its page in Settings (packaging/console/settings), which has them from here and changes them here.
    It prints both as they are then, also when a change failed; null: nobody can say."""
    words = sys.argv[1:] if argv is None else argv
    switches = ("start", "button")
    if words and (len(words) != 2 or words[0] not in switches or words[1] not in ("on", "off")):
        print("usage: tgos-console-settings [start|button on|off]", file=sys.stderr)
        return 2
    said = answer(words[0], {"on": words[1] == "on"}) if words else {}
    now = {what: answer(what, {}) for what in switches}
    for each in (said, *now.values()):
        if "error" in each:
            print(each["error"], file=sys.stderr)
    print(json.dumps({what: now[what].get("on") for what in switches}))
    return int(None in (each.get("on") for each in now.values()) or bool(words) and now[words[0]].get("on") != (words[1] == "on"))


if __name__ == "__main__":
    sys.exit(main())
