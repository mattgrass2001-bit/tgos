"""What the console mode's settings show and change where no part of KDE does it for a screen of ours: the picture on the TV, updates, the security checks, the
launchers that are here, and starting straight into console mode. Everything runs as the person who is signed in, and needs no password.

`answer(what, value)` takes and gives plain dictionaries (service.py carries them as JSON). A question that can't be answered gives {"error": why}, for the log.
"""
from __future__ import annotations

import os
import re
import subprocess
import threading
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


class Picture:
    """Changes one screen. A new resolution goes back by itself unless somebody says in time that it can be seen: the TV may show nothing at all."""

    def __init__(self, ask=lambda: run(["kscreen-doctor", "-o"]), tell=lambda *what: run(["kscreen-doctor", *what]), wait: float = KEEP_WITHIN):
        self.ask, self.tell, self.wait = ask, tell, wait
        self.lock = threading.RLock()
        self.back: tuple[threading.Timer, str] | None = None

    def screen(self, name: str) -> dict:
        found = screens(self.ask())
        if not found:
            raise Failed("no screen is on")
        return next((s for s in found if s["name"] == name), found[0])

    def change(self, value: dict) -> dict:
        with self.lock:
            now = self.screen(str(value.get("name", "")))
            where = f"output.{now['name']}."
            if "mode" in value:
                if value["mode"] not in [m["id"] for m in now["modes"]]:
                    raise Failed(f"{now['name']} has no mode {value['mode']}")
                before = f"{where}mode.{now['mode']}"
                if self.back:                                   # a second change before the first was kept goes back to the picture that was seen last
                    before = self.back[1]
                    self.keep()
                if now["mode"]:
                    timer = threading.Timer(self.wait, self.restore)
                    timer.daemon = True
                    self.back = (timer, before)
                    timer.start()
                self.tell(f"{where}mode.{value['mode']}")
            elif isinstance(value.get("hdr"), bool) and now["hdr"] is not None:
                self.tell(f"{where}hdrAndWcg.{'enable' if value['hdr'] else 'disable'}")
            elif isinstance(value.get("vrr"), bool) and now["vrr"] is not None:
                self.tell(f"{where}vrrpolicy.{'automatic' if value['vrr'] else 'never'}")
            else:
                raise Failed(f"{now['name']} can't do that")
            return self.screen(now["name"])

    def keep(self) -> None:
        with self.lock:
            if self.back:
                self.back[0].cancel()
                self.back = None

    def restore(self) -> None:
        with self.lock:
            if self.back:
                before = self.back[1]
                self.keep()
                self.tell(before)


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
    return {"running": v.running, "busy": v.updating, "ready": bool(v.restart), "after": v.restart, "look": bool(v.check or v.not_written or v.lost or v.trouble)}


def security() -> dict:
    from ..dashboard import simple
    from ..dashboard.model import build_model
    from ..dashboard.sources import gather
    v = simple.build(build_model(gather(read_library=False)))
    return {"look": v.look, "title": v.title, "text": v.text, "mode": v.mode}


# --- the launchers, and starting straight into console mode ---------------------------------------------------------------------------------------------------------

# name, picture, its start menu entries, the address that opens it, and the names its windows have
LAUNCHERS = (("Steam", "steam", ("steam.desktop", "com.valvesoftware.Steam.desktop"), "steam://open/bigpicture", ("steam", "steamwebhelper")),
             ("Heroic", "heroic", ("com.heroicgameslauncher.hgl.desktop", "heroic.desktop"), "", ("heroic", "com.heroicgameslauncher.hgl")),
             ("Lutris", "lutris", ("net.lutris.Lutris.desktop",), "", ("lutris", "net.lutris.lutris")))


def data_folders(env=os.environ) -> list[Path]:
    home = env.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    return [Path(d) for d in (home, *(env.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(":")) if d.startswith("/")]


def launchers(folders: list[Path] | None = None) -> list[dict]:
    """The programs to get games with that are on this PC. Steam has an address that opens its own full-screen interface; the others open by their start menu entry (`launch`)."""
    out = []
    for name, picture, files, address, windows in LAUNCHERS:
        if found := next((f for f in files for d in (folders if folders is not None else data_folders()) if (d / "applications" / f).is_file()), None):
            out.append({"id": picture, "name": name, "open": address, "entry": found, "windows": list(windows)})
    return out


def launch(value: dict) -> dict:
    """Opens a launcher by its start menu entry, as the start menu does. (`kde-open` would show the entry in a text editor.) The person's systemd starts it, never this service or the
    console, so that a game that it starts is no child of ours (INV-22). ExitType=cgroup: without KDE's own unit for the program, the unit lives as long as the program."""
    entry = next((x["entry"] for x in launchers() if x["id"] == value.get("id")), None)
    if not entry:
        raise Failed("no such launcher here")
    run(["systemd-run", "--user", "--quiet", "--collect", "--property=ExitType=cgroup", "--slice=app.slice", "--", "kstart", "--application", entry.removesuffix(".desktop")])
    return {}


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
    return {"on": file.is_file()}


def games() -> dict:
    missing: list[str] = []
    return {"games": [asdict(g) for g in library.games(Path.home(), left_out=missing)], "left_out": missing}


PICTURE = Picture()
ANSWERS = {
    "games": lambda v: games(), "launchers": lambda v: {"launchers": launchers()}, "launch": launch, "start": start, "updates": lambda v: updates(), "security": lambda v: security(),
    "screen": lambda v: PICTURE.change(v) if len(v) > 1 else PICTURE.screen(str(v.get("name", ""))), "keep": lambda v: PICTURE.keep() or {}, "back": lambda v: PICTURE.restore() or {},
}


def answer(what: str, value: dict) -> dict:
    if what not in ANSWERS:
        return {"error": f"nothing answers {what!r}"}
    try:
        return ANSWERS[what](value)
    except Exception as e:  # noqa: BLE001 - one question that fails must not end the service, which also has the controller
        return {"error": f"{type(e).__name__}: {e}"}
