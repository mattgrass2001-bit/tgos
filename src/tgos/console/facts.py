"""What the console mode's settings show and change where no part of KDE does it for a screen of ours: the picture on the TV, updates, the security checks, the
launchers that are here and the games they start, and starting straight into console mode. Everything runs as the person who is signed in, and needs no password.

`answer(what, value)` takes and gives plain dictionaries (service.py carries them as JSON). A question that can't be answered gives {"error": why}, for the log.
"""
from __future__ import annotations

import os
import re
import select
import signal
import subprocess
import threading
import time
from dataclasses import asdict
from pathlib import Path

from . import library

AUTOSTART = "org.tgos.Console.desktop"
DESKTOP_FILE = Path("/usr/share/applications") / AUTOSTART
KEEP_WITHIN = 15.0          # seconds to say that a new picture can be seen; without an answer the old one comes back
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


# --- the picture on the TV --------------------------------------------------------------------------------------------------------------------------------------

def screens(text: str) -> list[dict]:
    """The screens that are on, from `kscreen-doctor -o`. Its JSON leaves out HDR and the variable refresh rate."""
    out: list[dict] = []
    for raw in COLORS.sub("", text).splitlines():
        line = raw.strip()
        if m := re.match(r"Output: \S+ (\S+)", line):
            out.append({"name": m[1], "on": False, "modes": [], "mode": "", "hdr": None, "vrr": None})
        elif not out:
            continue
        elif line == "enabled":
            out[-1]["on"] = True
        elif line.startswith("Modes:"):
            for m in MODE.finditer(line):
                out[-1]["modes"].append({"id": m[1], "width": int(m[2]), "height": int(m[3]), "hz": float(m[4])})
                if "*" in m[5]:
                    out[-1]["mode"] = m[1]
        elif m := re.match(r"HDR: (enabled|disabled)$", line):
            out[-1]["hdr"] = m[1] == "enabled"
        elif m := re.match(r"Vrr: (\w+)$", line):
            out[-1]["vrr"] = {"never": False, "automatic": True, "always": True}.get(m[1].lower())
    return [s for s in out if s["on"]]


def tell_kscreen(*what: str) -> None:
    said = run(["kscreen-doctor", *what])
    if "not found" in said:                                     # it ends with 0 then too
        raise Failed(said.strip()[-300:])


class Picture:
    """Changes one screen. What it changes goes back by itself unless somebody says in time that it can be seen: the TV may show nothing at all. Going back is tried until the old picture
    is really there, because a TV that is switched off or to another input for a moment is no screen in that moment."""

    def __init__(self, ask=lambda: run(["kscreen-doctor", "-o"]), tell=tell_kscreen, wait: float = KEEP_WITHIN, again: float = 3.0):
        self.ask, self.tell, self.wait, self.again = ask, tell, wait, again
        self.lock = threading.RLock()
        self.back: dict | None = None                           # {"name": the screen, and what it had: "mode": (width, height, hz), "hdr", "vrr"}
        self.timer: threading.Timer | None = None
        self.turn = 0                                           # which timer counts: one that has gone off already may be waiting for the lock while the next change is made

    def screen(self, name: str = "") -> dict:
        found = screens(self.ask())
        if not found:
            raise Failed("no screen is on")
        if not name:
            return found[0]
        if not (mine := next((s for s in found if s["name"] == name), None)):
            raise Failed(f"{name} is not among the screens that are on")
        return mine

    def put(self, name: str, key: str, value) -> dict:
        """Changes one thing and looks whether it is so now."""
        now = self.screen(name)
        if key == "mode":
            value = next((m["id"] for m in now["modes"] if value in (m["id"], (m["width"], m["height"], m["hz"]))), None)
            if value is None:
                raise Failed(f"{name} has no such mode")
        elif now[key] is None:
            raise Failed(f"{name} can't do that")
        if now[key] != value:
            self.tell(f"output.{name}." + {"mode": f"mode.{value}", "hdr": f"hdrAndWcg.{'enable' if value else 'disable'}", "vrr": f"vrrpolicy.{'automatic' if value else 'never'}"}[key])
            now = self.screen(name)
            if now[key] != value:
                raise Failed(f"{name} did not take {key} {value}")
        return now

    def change(self, value: dict) -> dict:
        with self.lock:
            now = self.screen(str(value.get("name", "")))
            key = next((k for k in ("mode", "hdr", "vrr") if k in value), None)
            new = value.get(key)
            if key == "mode" and new not in [m["id"] for m in now["modes"]] or key in ("hdr", "vrr") and (not isinstance(new, bool) or now[key] is None) or key is None:
                raise Failed(f"{now['name']} can't do that")
            old = next(((m["width"], m["height"], m["hz"]) for m in now["modes"] if m["id"] == now["mode"]), None) if key == "mode" else now[key]
            if self.back and self.back["name"] != now["name"]:
                self.restore()
                if self.back:
                    raise Failed(f"the old picture of {self.back['name']} has to come back first")
            self.turn += 1
            self.back = {"name": now["name"], key: old} | (self.back or {})     # a second change before the first was kept goes back to the picture that was seen last
            try:
                now = self.put(now["name"], key, new)
            except Failed:
                self.later(0)
                raise
            self.later(self.wait)                               # from now on: a TV can need two seconds to change
            return now

    def later(self, seconds: float) -> None:
        if self.timer:
            self.timer.cancel()
        self.turn += 1
        self.timer = threading.Timer(seconds, self.restore, [self.turn])
        self.timer.daemon = True
        self.timer.start()

    def keep(self) -> dict:
        """False: it was too late, and the old picture is back."""
        with self.lock:
            had, self.back = self.back is not None, None
            if self.timer:
                self.timer.cancel()
            return {"kept": had}

    def restore(self, turn: int | None = None) -> None:
        with self.lock:
            if not self.back or turn not in (None, self.turn):
                return
            name = self.back["name"]
            try:
                here = self.screen(name)
                for key in [k for k in self.back if k != "name"]:
                    if key != "mode" or self.back[key] in [(m["width"], m["height"], m["hz"]) for m in here["modes"]]:        # else another TV hangs there now
                        self.put(name, key, self.back[key])
                self.back = None
            except Failed as e:
                print(f"the old picture is not back yet: {e}", flush=True)
                self.later(self.again)


# --- updates and security: the dashboard's own reading ------------------------------------------------------------------------------------------------------------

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
    # `look`: more than a line can say went wrong, and the dashboard says it
    # `ready`: a new version is loaded. `other`: the next start runs something else, for example the older version that somebody chose
    return {"running": v.running, "busy": v.updating, "ready": bool(v.restart and v.ready), "other": bool(v.restart and not v.ready), "after": v.restart,
            "look": bool(v.check or v.not_written or v.lost or v.trouble)}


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
    return {"look": v.look, "title": v.title, "text": v.text, "mode": v.mode}


# --- the launchers, and the games they start --------------------------------------------------------------------------------------------------------------------------

# name, picture, its start menu entries (installed with the system or from a package of the maker's, and from Flathub), the address that opens it, what to know before
LAUNCHERS = (("Steam", "steam", ("steam.desktop", "com.valvesoftware.Steam.desktop"), "steam://open/bigpicture", ""),
             ("Heroic", "heroic", ("heroic.desktop", "com.heroicgameslauncher.hgl.desktop"), "", ""),
             ("Lutris", "lutris", ("net.lutris.Lutris.desktop", "net.lutris.Lutris.desktop"), "", "You’ll need a mouse"),
             ("Epic Games", "epic", ("", "com.epicgames.launcher.desktop"), "", "You’ll need a mouse"))


def data_folders(env=os.environ) -> list[Path]:
    home = env.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    return [Path(d) for d in (home, *(env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")) if d.startswith("/")]


def entry(files, folders: list[Path] | None = None) -> str:
    """The first of these start menu entries that is here, else ""."""
    return next((f for f in files if f for d in (folders if folders is not None else data_folders()) if (d / "applications" / f).is_file()), "")


def launchers(folders: list[Path] | None = None) -> list[dict]:
    """The programs to get games with that are on this PC."""
    return [{"id": picture, "name": name, "about": about} for name, picture, files, _address, about in LAUNCHERS if entry(files, folders)]


def opens(file: str, address: str = "") -> None:
    """Opens a program by its start menu entry, as the start menu does: KDE starts it in a unit of its own, so its rules for launchers hold (D-282), and a game that it starts is no child of
    ours (INV-22). Opening the bare address instead would go through the desktop portal, which asks with a window for a mouse when two programs could open it, and becomes the program's parent.
    ExitType=cgroup: without KDE's own unit for the program, this one lives as long as the program."""
    run([*BY_THE_PERSONS_SYSTEMD, "--property=ExitType=cgroup", "--slice=app.slice", "--", "kstart", "--application", file.removesuffix(".desktop"), *(["--url", address] if address else [])])


def launch(value: dict) -> dict:
    here = next(((files, address) for _name, picture, files, address, _about in LAUNCHERS if picture == value.get("id")), None)
    if not here or not (file := entry(here[0])):
        raise Failed("no such launcher here")
    opens(file, here[1])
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

def autostart(env=os.environ) -> Path:
    return Path(env.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "autostart" / AUTOSTART


def start(value: dict, file: Path | None = None) -> dict:
    """Whether console mode opens after signing in: a program in the person's own autostart list, where KDE's settings show it too."""
    file = file or autostart()
    if value.get("on") is True:
        file.parent.mkdir(parents=True, exist_ok=True)
        new = file.with_name(f".{file.name}.new")
        new.write_text("[Desktop Entry]\nType=Application\nName=Console mode\nExec=tgos-console\nTryExec=tgos-console\nIcon=org.tgos.Console\nOnlyShowIn=KDE;\n")
        os.replace(new, file)
    elif value.get("on") is False:
        file.unlink(missing_ok=True)
    try:                                                        # KDE's settings switch an entry off by marking it, and leave the file
        return {"on": not re.search(r"^Hidden\s*=\s*true\s*$", file.read_text(errors="replace"), re.M | re.I)}
    except FileNotFoundError:
        return {"on": False}


LISTED: dict[str, library.Game] = {}


def games() -> dict:
    missing: list[str] = []
    found = library.games(Path.home(), left_out=missing)
    LISTED.update({g.id: g for g in found})
    return {"games": [asdict(g) for g in found], "left_out": missing}


PICTURE = Picture()
ANSWERS = {
    "games": lambda v: games(), "play": play, "launchers": lambda v: {"launchers": launchers()}, "launch": launch, "unit": lambda v: {"unit": unit(v.get("pid"))}, "stop": stop, "alive": alive,
    "start": start, "updates": lambda v: updates(), "security": lambda v: security(),
    "screen": lambda v: PICTURE.change(v) if len(v) > 1 else PICTURE.screen(str(v.get("name", ""))), "keep": lambda v: PICTURE.keep(), "back": lambda v: PICTURE.restore() or {},
}


def answer(what: str, value: dict) -> dict:
    if what not in ANSWERS:
        return {"error": f"nothing answers {what!r}"}
    try:
        return ANSWERS[what](value)
    except Exception as e:  # noqa: BLE001 - one question that fails must not end the service, which also has the controller
        return {"error": f"{type(e).__name__}: {e}"}
