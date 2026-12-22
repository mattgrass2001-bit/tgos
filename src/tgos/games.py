"""Which of the games on this PC have a Linux path, and which need Windows? (`tgos games`, the dashboard's Games page)

It reads the game libraries of the user who runs it and matches the installed games, by their Steam app id or their launcher's name for
them (launcher_ids), against TGOS's game list
(data/games/games.yaml, schema tgos-games/1). It reads files only: it runs no program, needs no root and no network, and sends nothing.
Decisions D-045 and D-046.

What it may say comes from the game list's status, never from this PC's measurements (those belong to `tgos status`):

  fully_verified                     "Played on TGOS"        a whole protected match was recorded on TGOS
  platform_requirements_satisfied    "Linux path open"       the publisher turned the anti-cheat's Linux path on, and TGOS meets
                                                             what that path asks for; no whole match recorded (the usual case)
  pending_publisher_authorization    "No Linux path yet"     the anti-cheat could run on Linux, the publisher has not turned it on;
                                     or "SteamOS only"       (field steamos_only, D-150) it runs on Valve's SteamOS and refuses other Linux
  blocked_proprietary_os_dependency  "Needs Windows"         the anti-cheat exists for Windows only
  not_tested                         "Unknown"               the sources disagree; TGOS makes no claim

It never says that a game "works" or "is supported": whether a game lets a player in is decided by its publisher and its anti-cheat's
servers (the dashboard's NOT_A_GAME_DECISION). A game that is not in the list gets no judgement at all.

What a publisher or an anti-cheat's maker said about Secure Boot, a TPM or attestation (the list's optional `trust_signals`, decision
D-095) is shown next to a listed game as the list records it: who said it, when, the words and the source. It changes no advice. What
this PC proves about the same is `tgos status`'s to say; `tgos games` points there (D-096) and the dashboard shows both (TrustView).

On Linux it reads Steam (the native Steam of Bazzite, and the Flatpak and Snap ones) and the Epic games that Heroic or legendary
installed. The Epic Games Launcher run through Wine or Proton, Lutris, GOG and the other launchers are not read (KI-70); `tgos games --all`
lists the whole game list for them. The Windows pre-check (tools/check-windows-pc.py) uses the same code for Steam, the Epic Games Launcher
and the Riot Client on Windows (decision D-046).
"""
from __future__ import annotations

import datetime as dt
import json
import os
import re
import stat
import sys
import unicodedata
from dataclasses import asdict, dataclass, field
from pathlib import Path

GAMES_SCHEMA = "tgos-games/1"
REPORT_FORMAT = "tgos-games-on-this-pc/1"
FOUND_FORMAT = "tgos-games-found/1"     # --find --json
# <root>/src/tgos/games.py -> <root>/data (same layout rule as tgos.policy.wellknown.DEFAULT_DIR); on an installed system /usr/lib/tgos/data
PACKAGE_DATA = Path(__file__).resolve().parents[2] / "data"
GAMES_CANDIDATES = (
    PACKAGE_DATA / "games" / "games.yaml",
    Path("/usr/share/tgos/data/games/games.yaml"),
    Path("/usr/share/tgos/games/games.yaml"),
)

# Where Steam keeps its own folder, relative to the home directory: native (Bazzite's), the links that Steam makes itself, Flatpak (new and
# old layout), Snap. A library elsewhere (a second disk) is named in that folder's libraryfolders.vdf.
STEAM_ROOTS = (
    ".local/share/Steam",
    ".steam/steam",
    ".steam/root",
    ".var/app/com.valvesoftware.Steam/.local/share/Steam",
    ".var/app/com.valvesoftware.Steam/data/Steam",
    "snap/steam/common/.local/share/Steam",
    ".snap/data/steam/common/.local/share/Steam",         # Snap with the hidden-folder option
)
FLATPAK_ROOTS = (".var/app/com.valvesoftware.Steam/.local/share/Steam", ".var/app/com.valvesoftware.Steam/data/Steam")
NATIVE_ROOT = ".local/share/Steam"
MAX_VDF_BYTES = 4 * 1024 * 1024        # a real libraryfolders.vdf or appmanifest is a few kB
MAX_VDF_DEPTH = 32
MAX_MANIFESTS = 20000                   # per library: more is not a Steam library
MAX_LIBRARIES = 64
MAX_TEXT = 300                          # a problem or a name taken from a file is cut to this length
DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", re.ASCII)
URL = re.compile(r"https?://[!-~]+", re.ASCII)  # a statement's source: printable ASCII, no spaces or control characters   # a statement's date, when the list was read as JSON (YAML gives a date)
DIGITS = re.compile(r"[0-9]{1,10}")     # ASCII only: str.isdigit() also takes '²' and Arabic-Indic digits, which int() refuses or reads
STATE_FULLY_INSTALLED = 4               # EAppState k_EAppStateFullyInstalled in an appmanifest's StateFlags
# Steam's own tools are apps with manifests too. They are not games, and the two anti-cheat runtimes are installed by Steam itself when a
# game needs them.
TOOL_NAME = re.compile(r"^(Proton\b|Steam Linux Runtime\b|Steamworks Common Redistributables$|Steamworks Shared$|SteamVR\b)")

KIND_BY_STATUS = {
    "fully_verified": "verified",
    "platform_requirements_satisfied": "open",
    "pending_publisher_authorization": "pending",
    "blocked_proprietary_os_dependency": "windows",
    "not_tested": "unknown",
}
HEADLINE = {
    "verified": "Played on TGOS",
    "open": "Linux path open",
    "pending": "No Linux path yet",
    "windows": "Needs Windows",
    "unknown": "Unknown",
}
ORDER = ("verified", "open", "pending", "windows", "unknown")
ANTI_CHEAT_NAMES = {   # the same names as the dashboard (tgos.dashboard.model.ANTI_CHEAT_NAMES, which imports this table)
    "easy-anti-cheat": "Easy Anti-Cheat", "eac": "Easy Anti-Cheat", "battleye": "BattlEye",
    "ricochet": "RICOCHET", "vanguard": "Riot Vanguard", "faceit": "FACEIT", "javelin": "Javelin",
    "vac": "Valve Anti-Cheat", "valve-anti-cheat": "Valve Anti-Cheat", "gameguard": "nProtect GameGuard",
    "xigncode": "XIGNCODE3", "denuvo-anti-cheat": "Denuvo Anti-Cheat", "punkbuster": "PunkBuster",
    "mhyprot": "mhyprot", "hyperion": "Hyperion (Byfron)", "ace": "Anti-Cheat Expert",
    "nexon-game-security": "Nexon Game Security", "kss": "Krafton Security Services",
    "netease-game-security": "NetEase Game Security", "blizzard-warden": "Warden (Blizzard)",
    "elytra": "Elytra", "hoyokprotect": "HoYoKProtect", "ironshield": "IronShield", "exens": "EXENS",
}
STEAMOS_ONLY = "SteamOS only"            # the headline of a pending title with the list's field `steamos_only` (D-150)
NOT_A_PROMISE = "This is no promise that a game lets you play: its publisher and its anti-cheat decide that on their servers."
NO_MATCH_YET = "TGOS has not recorded a whole match of any game yet."
# The game list's trust_signals (bench/gen_game_matrix.py TRUST_KINDS and TRUST_SIGNALS; a test compares the labels).
TRUST_KINDS = {
    "said_missing_on_linux": "Says Linux lacks it",
    "required_on_windows": "Requires it on Windows",
    "required_on_linux": "Requires it on Linux",
}
TRUST_SIGNALS = {"secure_boot": "Secure Boot", "tpm": "TPM 2.0", "attestation": "attestation"}
MAX_STATEMENT = 1000                    # a statement's words, as the list holds them; longer ones are cut
SEE_STATUS = ("`tgos games` reads no measurements: what this PC proves about Secure Boot, its TPM and its measured boot is shown by "
              "`ujust tgos-status`.")
THROUGH_HEROIC = ("You installed it with Heroic or legendary. Epic names its own Epic Games Launcher, run through Proton, as the way to play "
                  "it on Linux; TGOS has not recorded a start of it through Heroic or legendary.")


class VdfError(ValueError):
    pass


# --------------------------------------------------------------------------------------------------------------
# Valve's KeyValues text format (libraryfolders.vdf, appmanifest_<id>.acf)
# --------------------------------------------------------------------------------------------------------------
_ESCAPES = {"n": "\n", "t": "\t", "\\": "\\", '"': '"'}


def _tokens(text: str):
    """Yield ('str', value) | ('{', None) | ('}', None). Comments (//) and conditions ([$WIN32]) are skipped."""
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c in " \t\r\n﻿":
            i += 1
        elif c == "/" and text.startswith("//", i):
            j = text.find("\n", i)
            i = n if j == -1 else j + 1
        elif c in "{}":
            yield c, None
            i += 1
        elif c == "[":                           # a platform condition after a value, such as [$WIN32]
            j = text.find("]", i)
            if j == -1:
                raise VdfError("unterminated condition '['")
            i = j + 1
        elif c == '"':
            out, i = [], i + 1
            while True:
                if i >= n:
                    raise VdfError("unterminated string")
                c = text[i]
                if c == '"':
                    i += 1
                    break
                if c == "\\" and i + 1 < n:
                    nxt = text[i + 1]
                    if nxt in _ESCAPES:
                        out.append(_ESCAPES[nxt])
                        i += 2
                        continue
                out.append(c)
                i += 1
            yield "str", "".join(out)
        else:
            j = i
            while j < n and text[j] not in ' \t\r\n{}"':
                j += 1
            yield "str", text[i:j]
            i = j


def parse_vdf(text: str) -> dict:
    """KeyValues text -> nested dicts of str. A key that appears twice keeps its last value. Keys keep their case: use get_ci()."""
    stack: list[dict] = [{}]
    key: str | None = None
    for kind, value in _tokens(text):
        if kind == "str":
            if key is None:
                key = value
            else:
                stack[-1][key] = value
                key = None
        elif kind == "{":
            if key is None:
                raise VdfError("'{' without a key")
            if len(stack) > MAX_VDF_DEPTH:
                raise VdfError(f"nested deeper than {MAX_VDF_DEPTH} levels")
            child: dict = {}
            stack[-1][key] = child
            stack.append(child)
            key = None
        else:
            if key is not None:
                raise VdfError(f"key {_short(key)!r} has no value")
            if len(stack) == 1:
                raise VdfError("'}' without '{'")
            stack.pop()
    if key is not None:
        raise VdfError(f"key {_short(key)!r} has no value")
    if len(stack) != 1:
        raise VdfError("missing '}'")
    return stack[0]


_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u202a-\u202e\u2066-\u2069]")


def _short(text: str, limit: int = 60) -> str:
    return text if len(text) <= limit else text[:limit] + "..."


def clean(text: str, limit: int = MAX_TEXT) -> str:
    """Text from a file, made safe to print: no control characters (a name with an escape sequence would reach the terminal), and short."""
    return _short(_CONTROL.sub(" ", text).strip(), limit)


def number(raw) -> int | None:
    """A Steam app id or flag word written in ASCII digits, else None."""
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw if 0 <= raw < 10 ** 10 else None
    return int(raw) if isinstance(raw, str) and DIGITS.fullmatch(raw) else None


def get_ci(d: dict, key: str, default=None):
    """Steam's keys are not case-sensitive ("LibraryFolders" in old files, "libraryfolders" in new ones)."""
    if key in d:
        return d[key]
    low = key.lower()
    for k, v in d.items():
        if k.lower() == low:
            return v
    return default


def read_small(path: Path, limit: int = MAX_VDF_BYTES) -> bytes:
    """A launcher's own small file. Refuses links (a manifest is never one), anything but a regular file, and files too large to be a
    launcher's. Every error is a VdfError."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError as exc:
        raise VdfError(f"cannot open: {exc.strerror or exc}") from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise VdfError("not a regular file")
        if st.st_size > limit:
            raise VdfError(f"too large ({st.st_size} bytes)")
        with os.fdopen(fd, "rb", closefd=False) as f:
            data = f.read(limit + 1)
    except OSError as exc:
        raise VdfError(f"cannot read: {exc.strerror or exc}") from None
    finally:
        os.close(fd)
    if len(data) > limit:
        raise VdfError("too large")
    return data


def read_vdf(path: Path) -> dict:
    """Parse one Steam file (read_small's limits)."""
    return parse_vdf(read_small(path).decode("utf-8", errors="replace"))


def read_json(path: Path) -> object:
    try:
        return json.loads(read_small(path).decode("utf-8-sig", errors="replace"))
    except (ValueError, RecursionError) as exc:    # json.JSONDecodeError; "[" * 100000 is below the size limit but nests too deep
        raise VdfError(f"not JSON: {_short(str(exc)) or 'nested too deep'}") from None


# --------------------------------------------------------------------------------------------------------------
# Steam libraries
# --------------------------------------------------------------------------------------------------------------
@dataclass
class SteamApp:
    appid: int
    name: str
    fully_installed: bool
    library: str


@dataclass
class OtherApp:
    """A game of another launcher: `launcher` "epic" (its AppName, from Heroic or legendary on Linux, from the Epic Games Launcher's
    manifests on Windows) or "riot" (the Riot Client's product name, such as valorant.live, on Windows)."""
    launcher: str
    id: str
    name: str
    fully_installed: bool = True
    through: str = ""     # the program that installed it, if not the launcher itself: "heroic-or-legendary"


@dataclass
class Library:
    roots: list[str] = field(default_factory=list)        # Steam's own folders that were found (shown with ~ for the home directory)
    folders: list[str] = field(default_factory=list)      # library folders that were read
    apps: list[SteamApp] = field(default_factory=list)
    tools: int = 0                                         # Proton, the Steam Linux Runtime and the like: not games
    problems: list[str] = field(default_factory=list)
    others: list[OtherApp] = field(default_factory=list)  # games of other launchers
    other_sources: list[str] = field(default_factory=list)   # the files and folders of other launchers that were read


def _key(p: Path) -> str:
    try:
        return str(p.resolve())
    except (OSError, RuntimeError):
        return str(p)


def steamapps_dir(folder: Path) -> Path | None:
    """The folder's steamapps folder. Steam matches the name without regard to case, and old libraries have 'SteamApps'."""
    try:
        if (folder / "steamapps").is_dir():
            return folder / "steamapps"
        for e in os.scandir(folder):
            if e.name.lower() == "steamapps" and e.is_dir():
                return folder / e.name
    except OSError:
        pass
    return None


def steam_roots(home: Path) -> list[Path]:
    """Steam's own folders below `home` that have a steamapps folder, each once (~/.steam/steam is usually a link to ~/.local/share/Steam)."""
    out, seen = [], set()
    for rel in STEAM_ROOTS:
        p = home / rel
        if steamapps_dir(p) is None:
            continue
        k = _key(p)
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


def library_folders(root: Path, problems: list[str], home: Path | None = None) -> list[Path]:
    """The root itself, and every library that its libraryfolders.vdf names (new format: entries with "path"; before 2021: the value
    itself is the path). Steam writes the file to steamapps/ and, since 2021, also to config/; both are read. The Flatpak Steam writes its
    own folder as ~/.local/share/Steam, the path inside its sandbox: that is its root (as protontricks reads it too)."""
    out = [root]
    flatpak = home is not None and any(root == home / rel for rel in FLATPAK_ROOTS)
    apps = steamapps_dir(root)
    for f in ((apps or root / "steamapps") / "libraryfolders.vdf", root / "config" / "libraryfolders.vdf"):
        try:
            if not f.is_file():
                continue
            data = read_vdf(f)
        except (OSError, VdfError) as exc:
            problems.append(f"{f}: {exc}")
            continue
        top = get_ci(data, "libraryfolders")
        if not isinstance(top, dict):
            problems.append(f"{f}: no 'libraryfolders' section")
            continue
        for k, v in top.items():
            if number(k) is None:
                continue                          # TimeNextStatsReport, ContentStatsID (old format)
            path = get_ci(v, "path") if isinstance(v, dict) else v
            if not isinstance(path, str) or "\0" in path or not Path(path).is_absolute():
                continue                          # an absolute path of this system only: C:\... on Windows, /... elsewhere
            p = Path(path)
            if flatpak and (p == home / NATIVE_ROOT or home / NATIVE_ROOT in p.parents):
                p = root / p.relative_to(home / NATIVE_ROOT)
            out.append(p)
    return out


def _tilde(text: str, home: Path) -> str:
    """The home directory as ~, with either separator (Windows paths may use both)."""
    h = str(home).rstrip("/\\")
    return text.replace(h + "/", "~/").replace(h + "\\", "~\\") if h else text


def read_library(home: Path, roots: list[Path] | None = None, other_launchers: bool = True) -> Library:
    """Every app with a manifest in every Steam library of this user, and (other_launchers) the Epic games of Heroic and legendary. A
    library or a file that cannot be read is listed in `problems`, never raised. Paths are shown with ~ for the home directory."""
    lib = Library()
    roots = steam_roots(home) if roots is None else roots
    problems: list[str] = []
    seen_folders: set[str] = set()
    seen_apps: set[int] = set()
    folders: list[Path] = []
    for r in roots:
        for f in library_folders(r, problems, home):
            k = _key(f)
            if k not in seen_folders:
                seen_folders.add(k)
                folders.append(f)
    read: list[Path] = []
    for folder in folders[:MAX_LIBRARIES]:
        apps_dir = steamapps_dir(folder)
        if apps_dir is None:
            problems.append(f"{folder}: the library is named by Steam but not there (a disk that is not mounted?)")
            continue
        try:
            names = sorted(e.name for e in os.scandir(apps_dir) if e.name.startswith("appmanifest_") and e.name.endswith(".acf"))
        except OSError as exc:
            problems.append(f"{apps_dir}: {exc.strerror or exc}")
            continue
        read.append(folder)
        if len(names) > MAX_MANIFESTS:
            problems.append(f"{apps_dir}: {len(names)} manifests; only the first {MAX_MANIFESTS} were read")
            names = names[:MAX_MANIFESTS]
        for name in names:
            path = apps_dir / name
            try:
                state = get_ci(read_vdf(path), "AppState")
            except (OSError, VdfError) as exc:
                problems.append(f"{path}: {exc}")
                continue
            if not isinstance(state, dict):
                problems.append(f"{path}: no 'AppState' section")
                continue
            appid = number(get_ci(state, "appid"))
            if appid is None:
                appid = number(name[len("appmanifest_"):-len(".acf")])
                if appid is None:
                    problems.append(f"{path}: no app id")
                    continue
            if appid in seen_apps:
                continue                          # the same game in two libraries: Steam uses one of them
            seen_apps.add(appid)
            raw_name = get_ci(state, "name")
            app_name = clean(raw_name, 120) if isinstance(raw_name, str) else ""
            app_name = app_name or f"Steam app {appid}"
            if TOOL_NAME.match(app_name):
                lib.tools += 1
                continue
            flags = number(get_ci(state, "StateFlags"))
            lib.apps.append(SteamApp(appid, app_name, flags is not None and bool(flags & STATE_FULLY_INSTALLED), _tilde(str(folder), home)))
    if len(folders) > MAX_LIBRARIES:
        problems.append(f"{len(folders)} library folders; only the first {MAX_LIBRARIES} were read")
    if other_launchers:
        for rel in LEGENDARY_FILES:
            read_legendary(home / rel, lib, problems)
    lib.roots = [_tilde(str(r), home) for r in roots]
    lib.folders = [_tilde(str(f), home) for f in read]
    lib.other_sources = [_tilde(p, home) for p in lib.other_sources]
    lib.problems = [clean(_tilde(p, home)) for p in problems]
    return lib


# Heroic and legendary keep the Epic games they installed in legendary's installed.json: {AppName: {"app_name", "title", "is_dlc", ...}}
# (legendary-gl 0.21.1, legendary/lfs/lgndry.py and models/game.py InstalledGame). Heroic sets legendary's folder to its own.
LEGENDARY_FILES = (
    ".config/heroic/legendaryConfig/legendary/installed.json",
    ".var/app/com.heroicgameslauncher.hgl/config/heroic/legendaryConfig/legendary/installed.json",
    ".config/legendary/installed.json",
)
MAX_OTHER = 5000


def _add_other(lib: Library, app: OtherApp, problems: list[str]) -> None:
    """Each (launcher, id) once; at most MAX_OTHER games, and one problem when more are found."""
    seen = lib.__dict__.setdefault("_other_keys", {(o.launcher, o.id) for o in lib.others})   # not a field: asdict() leaves it out
    if (app.launcher, app.id) in seen:
        return
    if len(lib.others) >= MAX_OTHER:
        if not lib.__dict__.get("_other_capped"):
            lib.__dict__["_other_capped"] = True
            problems.append(f"more than {MAX_OTHER} games of other launchers; only the first {MAX_OTHER} were read")
        return
    seen.add((app.launcher, app.id))
    lib.others.append(app)


def read_legendary(path: Path, lib: Library, problems: list[str]) -> None:
    """Epic games installed with Heroic or legendary. DLC is left out: it is no game of its own. A game whose install_path is gone (an
    old copy of the file, after Heroic moved legendary's folder to its own) counts as not fully installed."""
    try:
        if not path.is_file():
            return
        data = read_json(path)
    except (OSError, VdfError) as exc:
        problems.append(f"{path}: {exc}")
        return
    if not isinstance(data, dict):
        problems.append(f"{path}: not legendary's list of installed games")
        return
    lib.other_sources.append(str(path))
    for key, game in data.items():
        if not isinstance(game, dict) or game.get("is_dlc") is True:
            continue
        app = game.get("app_name") if isinstance(game.get("app_name"), str) else key
        if not isinstance(app, str) or not app:
            continue
        title = game.get("title") if isinstance(game.get("title"), str) else ""
        where = game.get("install_path")
        try:
            there = not (isinstance(where, str) and where and "\0" not in where and Path(where).is_absolute()) or Path(where).is_dir()
        except OSError:
            there = False
        _add_other(lib, OtherApp("epic", clean(app, 120), clean(title, 120) or clean(app, 120), there, "heroic-or-legendary"), problems)


def epic_item_is_game(item: dict) -> bool:
    """False for what the Epic Games Launcher installs besides games: Unreal Engine and its tools (bIsApplication false), a game's
    add-ons (MainGameAppName names another app; AppCategories "addons" without "addons/launchable"), Unreal Engine plugins (AppCategories
    "plugins", or CompatibleApps naming UE_ versions)."""
    if item.get("bIsApplication") is False:
        return False
    main = item.get("MainGameAppName")
    if isinstance(main, str) and main and main != item.get("AppName"):
        return False
    cats = [c.lower() for c in item.get("AppCategories", []) if isinstance(c, str)] if isinstance(item.get("AppCategories"), list) else []
    if "plugins" in cats or ("addons" in cats and "addons/launchable" not in cats):
        return False
    compat = item.get("CompatibleApps")
    if isinstance(compat, list) and any(isinstance(c, str) and c.startswith("UE_") for c in compat):
        return False
    return True


def read_epic_manifests(folder: Path, lib: Library, problems: list[str]) -> None:
    """The Epic Games Launcher's own list on Windows: one JSON file per game in <AppDataPath>/Manifests/*.item, with AppName,
    DisplayName and bIsIncompleteInstall (read the same way by the crate game-scanner 1.1.1, src/epicgames)."""
    try:
        names = sorted(e.name for e in os.scandir(folder) if e.name.lower().endswith(".item"))
    except FileNotFoundError:
        return
    except OSError as exc:
        problems.append(f"{folder}: {exc.strerror or exc}")
        return
    lib.other_sources.append(str(folder))
    for name in names[:MAX_OTHER]:
        try:
            item = read_json(folder / name)
        except VdfError as exc:
            problems.append(f"{folder / name}: {exc}")
            continue
        if not isinstance(item, dict) or not isinstance(item.get("AppName"), str) or not item["AppName"]:
            problems.append(f"{folder / name}: no AppName")
            continue
        if not epic_item_is_game(item):
            continue
        title = item.get("DisplayName") if isinstance(item.get("DisplayName"), str) else ""
        _add_other(lib, OtherApp("epic", clean(item["AppName"], 120), clean(title, 120) or clean(item["AppName"], 120),
                                 item.get("bIsIncompleteInstall") is not True), problems)


RIOT_SUFFIX = ".product_settings.yaml"


def read_riot_metadata(folder: Path, lib: Library, problems: list[str]) -> None:
    """The Riot Client's products on Windows: C:\\ProgramData\\Riot Games\\Metadata\\<product>\\<product>.product_settings.yaml, where
    <product> is valorant.live, league_of_legends.live or bacon.live (Legends of Runeterra); a test version has another ending (.pbe).
    Only the file names are read; the crate game-scanner 1.1.1 (src/riotgames) finds the same files and also reads RiotClientInstalls.json,
    which TGOS does not need."""
    try:
        subs = [e for e in os.scandir(folder) if e.is_dir(follow_symlinks=False)]
    except FileNotFoundError:
        return
    except OSError as exc:
        problems.append(f"{folder}: {exc.strerror or exc}")
        return
    lib.other_sources.append(str(folder))
    for sub in sorted(subs, key=lambda e: e.name)[:MAX_OTHER]:
        try:
            files = [e.name for e in os.scandir(sub.path) if e.name.endswith(RIOT_SUFFIX) and e.is_file(follow_symlinks=False)]
        except OSError as exc:
            problems.append(f"{sub.path}: {exc.strerror or exc}")
            continue
        for f in sorted(files):
            product = f[:-len(RIOT_SUFFIX)]
            if product:
                _add_other(lib, OtherApp("riot", clean(product, 120), clean(product, 120), True), problems)


# --------------------------------------------------------------------------------------------------------------
# the game list
# --------------------------------------------------------------------------------------------------------------
def find_game_list(explicit: str | None = None) -> Path | None:
    if explicit:
        return Path(explicit)
    env = os.environ.get("TGOS_GAMES_FILE")
    if env:
        return Path(env)
    for p in GAMES_CANDIDATES:
        if p.exists():
            return p
    return None


def load_game_list(explicit: str | None = None) -> tuple[dict | None, str, str]:
    """(data, path, error). The dashboard reads the list the same way (tgos.dashboard.sources.load_games)."""
    path = find_game_list(explicit)
    if path is None:
        where = ", ".join(str(p) for p in GAMES_CANDIDATES)
        return None, "", f"Game list not installed (looked for {where})."
    try:
        import yaml
    except ImportError:
        return None, str(path), "PyYAML is not installed; cannot read the game list."
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None, str(path), f"Game list not found: {path}"
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        return None, str(path), f"Game list unreadable: {exc}"
    return data, str(path), ""


def list_entries(data) -> tuple[list[dict], list[str]]:
    """The usable entries of a game list, and why others were left out. Raises ValueError for a list of another schema."""
    if not isinstance(data, dict):
        raise ValueError("the game list is not a YAML mapping")
    if data.get("schema") != GAMES_SCHEMA:
        raise ValueError(f"unsupported game list schema {data.get('schema')!r} (expected {GAMES_SCHEMA})")
    games = data.get("games")
    if not isinstance(games, list):
        raise ValueError("the game list has no list of games")
    out, problems = [], []
    for i, e in enumerate(games):
        if not isinstance(e, dict) or not e.get("id") or not e.get("title"):
            problems.append(f"game entry #{i + 1} has no id or title; left out")
            continue
        out.append(e)
    return out, problems


LAUNCHERS = ("epic", "riot")


def launcher_index(entries: list[dict]) -> tuple[dict[tuple[str, str], list[dict]], list[str]]:
    """(launcher, id) -> entries, from the optional `launcher_ids` field: {epic: [AppName, ...], riot: [product, ...]}."""
    by: dict[tuple[str, str], list[dict]] = {}
    problems = []
    for e in entries:
        ids = e.get("launcher_ids")
        if ids is None:
            continue
        if not isinstance(ids, dict):
            problems.append(f"{e['id']}: launcher_ids is not a mapping; left out")
            continue
        for launcher, names in ids.items():
            if launcher not in LAUNCHERS or not isinstance(names, list) or not all(isinstance(n, str) and n for n in names):
                problems.append(clean(f"{e['id']}: launcher_ids {launcher!r} is not a list of names of {', '.join(LAUNCHERS)}; left out"))
                continue
            for n in names:
                lst = by.setdefault((launcher, n), [])
                if all(x is not e for x in lst):
                    lst.append(e)
    return by, problems


def steam_index(entries: list[dict]) -> tuple[dict[int, list[dict]], list[str]]:
    """Steam app id -> the entries played through it: the title's own `steam_appid`, and `played_via_steam_appid` for a way of playing that
    has no Steam app of its own (Counter-Strike 2 on FACEIT is played through Counter-Strike 2's app, 730, but has FACEIT's anti-cheat)."""
    by: dict[int, list[dict]] = {}
    problems = []
    for e in entries:
        for fld in ("steam_appid", "played_via_steam_appid"):
            raw = e.get(fld)
            if raw is None:
                continue
            appid = number(raw)
            if appid is None:
                problems.append(clean(f"{e['id']}: {fld} {raw!r} is not a number; left out"))
                continue
            lst = by.setdefault(appid, [])
            if all(x is not e for x in lst):
                lst.append(e)
    return by, problems


# --------------------------------------------------------------------------------------------------------------
# what to tell the player
# --------------------------------------------------------------------------------------------------------------
@dataclass
class Advice:
    kind: str           # verified | open | pending | windows | unknown
    headline: str
    text: str


def anti_cheat_names(entry: dict) -> list[str]:
    ac = entry.get("anti_cheat")
    if not isinstance(ac, list):
        return []
    return [ANTI_CHEAT_NAMES.get(str(a).lower(), clean(str(a))) for a in ac]


def advice(entry: dict, mode: str | None = None) -> Advice:
    """What a player should know about one listed game. `mode`: this start's mode ('protected', 'general', ...), or None if unknown."""
    status = entry.get("status")
    kind = KIND_BY_STATUS.get(status if isinstance(status, str) else "", "unknown")
    names = anti_cheat_names(entry)
    ac = " and ".join(names) if names else "its anti-cheat"
    profile = entry.get("profile")
    eac_v2 = profile == "eac-linux-v2"
    # The anti-cheats are named as the list names them, but only the list's status is said about them: an entry with two anti-cheats
    # (Fortnite: Easy Anti-Cheat and BattlEye; THE FINALS: Denuvo Anti-Cheat and Easy Anti-Cheat) does not say that each has a Linux path.
    if kind == "verified":
        text = "A whole match in Protected Gaming Mode was recorded on one TGOS PC."
        if eac_v2:
            text += (" Easy Anti-Cheat Linux v2 checks this PC's security: play it in Protected Gaming Mode; `ujust tgos-status` shows "
                     "whether this PC meets what it checks.")
    elif kind == "open":
        if eac_v2:
            text = ("The publisher turned on Easy Anti-Cheat Linux v2 for this game, and it checks this PC's security. Play it in Protected "
                    "Gaming Mode; `ujust tgos-status` shows whether this PC meets what it checks.")
        elif profile == "native-linux":
            text = "The game has a Linux version, and its anti-cheat runs there."
        else:
            text = "The publisher opened a Linux path for this game's anti-cheat; the game runs through Proton."
    elif kind == "pending" and isinstance(entry.get("steamos_only"), dict):
        # Launch options and Proton builds that name the system "SteamOS" exist. They tell the anti-cheat something false, so TGOS does not
        # ship or recommend them, and this text does not mention them (CLAUDE.md, rule 1; D-150).
        return Advice(kind, STEAMOS_ONLY, f"On Linux, {ac} was seen to let this game run only on Valve's SteamOS (Steam Deck, Steam Machine). TGOS is not "
                                          "SteamOS and does not say it is; only the publisher can open the game for other Linux systems. "
                                          "Play it on Windows.")
    elif kind == "pending":
        text = f"{ac} could run on Linux, but the publisher has not turned it on for this game. Play it on Windows."
    elif kind == "windows":
        text = f"{ac} is offered for Windows only: no Linux version of it is known. Play it on Windows."
    else:
        text = "TGOS's sources about this game are missing or disagree, so TGOS makes no claim."
    if eac_v2 and kind in ("verified", "open") and mode in ("general", "unmarked"):
        text += (" This start is " + ("General mode" if mode == "general" else "not Protected Gaming Mode") + ", where the game may refuse "
                 "to start: restart into Protected Gaming Mode first (`ujust tgos-mode protected`).")
    return Advice(kind, HEADLINE[kind], text)


@dataclass
class TrustStatement:
    """One `trust_signals` entry of the game list, as shown to a player."""
    kind: str               # said_missing_on_linux | required_on_windows | required_on_linux
    label: str              # TRUST_KINDS[kind]
    signals: list[str]      # the signals' ids (secure_boot, tpm, attestation)
    signal_names: list[str]
    said: str               # their words in quotation marks, the list's summary outside them
    by: str
    date: str
    source: str
    meaning: str            # what it means for this game on TGOS, from the kind alone


def trust_meaning(kind: str, publisher: str, dashboard: bool = False) -> str:
    """What a statement of this kind means for the game on TGOS. The dashboard shows this PC's checks next to it, `tgos games` points there."""
    who = publisher or "the publisher"
    if kind == "said_missing_on_linux":
        return (f"TGOS's Protected Gaming Mode is built to give a verifier proof of the boot (Secure Boot, the TPM, the measured boot; not "
                f"which kernel modules were loaded), but no verifier of {who} is known to check a TGOS PC, so this changes nothing for the "
                "game on Linux.")
    if kind == "required_on_windows":
        return ("A requirement for Windows PCs. Even where a TGOS PC has the same, that does not open the game on Linux: TGOS's game list "
                "records no Linux path of the game that asks for them.")
    if dashboard:
        return "The game's Linux path asks for this; the platform readiness above counts everything that TGOS checks for it."
    return "The game's Linux path asks for this; whether this PC meets it is shown by `ujust tgos-status`."


def trust_statements(entry: dict) -> list[TrustStatement]:
    """The entry's well-formed `trust_signals` (a known kind and signals, words, who, a date and an http(s) source); others are left out."""
    raw = entry.get("trust_signals")
    if not isinstance(raw, list):
        return []
    publisher = clean(entry["publisher"]) if isinstance(entry.get("publisher"), str) else ""
    out = []
    for t in raw:
        if not isinstance(t, dict):
            continue
        kind, sig, said, by, source = t.get("kind"), t.get("signals"), t.get("said"), t.get("by"), t.get("source")
        date = t.get("date")
        if not isinstance(kind, str) or kind not in TRUST_KINDS or not isinstance(sig, list) or not sig \
                or not all(isinstance(x, str) and x in TRUST_SIGNALS for x in sig):
            continue
        if not all(isinstance(x, str) and x.strip() for x in (said, by, source)) or not URL.fullmatch(source) or len(source) > MAX_TEXT \
                or not (isinstance(date, dt.date) or (isinstance(date, str) and DATE.fullmatch(date))):
            continue
        sig = list(dict.fromkeys(sig))
        day = (date.date() if isinstance(date, dt.datetime) else date).isoformat() if isinstance(date, dt.date) else date
        # the list may come from --games: its words reach a terminal, so no control characters (clean)
        out.append(TrustStatement(kind, TRUST_KINDS[kind], sig, [TRUST_SIGNALS[x] for x in sig], clean(said, MAX_STATEMENT), clean(by),
                                  day, source, trust_meaning(kind, publisher)))
    return out


@dataclass
class Match:
    id: str
    title: str
    appid: int | None     # Steam's app id; None for a game of another launcher
    steam_name: str       # the name the launcher gives it
    fully_installed: bool
    status: str
    anti_cheat: list[str]
    profile: str | None
    advice: Advice
    via: bool = False      # a way of playing the installed Steam game (played_via_steam_appid), not a game of the library itself
    launcher: str = "steam"
    launcher_id: str = ""  # Steam's app id as text, Epic's AppName, or the Riot Client's product name
    trust: list[TrustStatement] = field(default_factory=list)   # what the publisher said about Secure Boot, a TPM or attestation


def promise_note(entries: list[dict]) -> str:
    """NOT_A_PROMISE, and while no entry is fully_verified, that no whole match was recorded."""
    return NOT_A_PROMISE if any(e.get("status") == "fully_verified" for e in entries) else f"{NOT_A_PROMISE} {NO_MATCH_YET}"


@dataclass
class Report:
    format: str = REPORT_FORMAT
    game_list: str = ""
    mode: str | None = None
    steam_found: bool = False
    steam_roots: list[str] = field(default_factory=list)
    libraries: list[str] = field(default_factory=list)
    listed: list[Match] = field(default_factory=list)       # installed games that TGOS's list knows, and the ways of playing them it lists
    games_listed: int = 0                                   # how many installed games those are (a game in two launchers once)
    other_launchers: list[str] = field(default_factory=list)   # launchers besides Steam whose games were found (epic, riot)
    other_sources: list[str] = field(default_factory=list)     # their files and folders that were read
    not_listed: list[str] = field(default_factory=list)     # names of installed games it does not know
    tools: int = 0
    problems: list[str] = field(default_factory=list)
    note: str = NOT_A_PROMISE

    @property
    def found(self) -> bool:
        """Some launcher's list of games was read."""
        return self.steam_found or bool(self.other_sources)

    def to_dict(self) -> dict:
        return asdict(self)


def match(lib: Library, entries: list[dict], mode: str | None = None) -> Report:
    by, problems = steam_index(entries)
    counted: set[str] = set()                     # the listed games that are installed, by the list's id: a game in two launchers once
    rep = Report(mode=mode, steam_found=bool(lib.folders), steam_roots=list(lib.roots), libraries=list(lib.folders), tools=lib.tools,
                 problems=list(lib.problems) + problems, note=promise_note(entries))
    for app in lib.apps:
        found = by.get(app.appid)
        if not found:
            rep.not_listed.append(app.name)
            continue
        own = [e for e in found if number(e.get("steam_appid")) == app.appid]
        if own:
            counted.update(str(e["id"]) for e in own)
        else:
            rep.not_listed.append(app.name)       # only another way of playing it is listed (FACEIT for Counter-Strike 2)
        for e in found:
            status = e.get("status") if isinstance(e.get("status"), str) else "not_tested"
            profile = e.get("profile") if isinstance(e.get("profile"), str) else None
            ac = [str(a) for a in e["anti_cheat"]] if isinstance(e.get("anti_cheat"), list) else []
            rep.listed.append(Match(str(e["id"]), str(e["title"]), app.appid, app.name, app.fully_installed, status, ac, profile,
                                    advice(e, mode), via=not any(x is e for x in own), launcher_id=str(app.appid),
                                    trust=trust_statements(e)))
    by_launcher, more = launcher_index(entries)
    rep.problems += more
    rep.other_launchers = sorted({o.launcher for o in lib.others})
    rep.other_sources = list(lib.other_sources)
    for o in lib.others:
        found = by_launcher.get((o.launcher, o.id))
        if not found and o.launcher == "riot" and "." in o.id:
            found = by_launcher.get((o.launcher, o.id.rsplit(".", 1)[0] + ".live"))   # a test version (.pbe) of the same game
        if not found:
            rep.not_listed.append(o.name)
            continue
        counted.update(str(e["id"]) for e in found)
        for e in found:
            status = e.get("status") if isinstance(e.get("status"), str) else "not_tested"
            profile = e.get("profile") if isinstance(e.get("profile"), str) else None
            ac = [str(a) for a in e["anti_cheat"]] if isinstance(e.get("anti_cheat"), list) else []
            a = advice(e, mode)
            if o.through == "heroic-or-legendary" and profile == "eac-linux-v2" and a.kind in ("verified", "open"):
                a = Advice(a.kind, a.headline, f"{a.text} {THROUGH_HEROIC}")
            rep.listed.append(Match(str(e["id"]), str(e["title"]), None, o.name, o.fully_installed, status, ac, profile, a,
                                    launcher=o.launcher, launcher_id=o.id, trust=trust_statements(e)))
    seen: set[str] = set()                        # one line per listed game, also if two launchers have it
    rep.listed = [m for m in sorted(rep.listed, key=lambda m: (ORDER.index(m.advice.kind), m.title.lower(), m.via))
                  if not (m.id in seen or seen.add(m.id))]
    rep.not_listed = sorted(set(rep.not_listed), key=str.lower)
    rep.games_listed = len(counted)
    return rep


def current_mode(cmdline_path: Path = Path("/proc/cmdline")) -> str | None:
    """'protected' | 'general' | 'unmarked' from the running kernel's command line, None when it cannot be read. Only for advice: the
    measured mode is check PM-1 of `tgos status`."""
    from .mode import mode_from_cmdline
    try:
        return mode_from_cmdline(cmdline_path.read_text())
    except OSError:
        return None


# --------------------------------------------------------------------------------------------------------------
# tgos games
# --------------------------------------------------------------------------------------------------------------
def add_arguments(p) -> None:
    p.add_argument("--json", action="store_true", help="print the report as JSON (format tgos-games-on-this-pc/1)")
    p.add_argument("--all", action="store_true", help="also list every game on TGOS's list, installed or not (for games from other launchers)")
    p.add_argument("--find", metavar="TEXT", help="only look TEXT up in the titles, publishers and anti-cheats of TGOS's list (no game "
                                                  "library is read), and print what the list says about each game found")
    p.add_argument("--details", action="store_true",
                   help="also print each listed game's blocker text, and the words and source of what its publisher said, from the game list")
    p.add_argument("--games", help="game list (default: the installed data/games/games.yaml)")
    p.add_argument("--home", help="read the game libraries (Steam, Heroic, legendary) below this home directory (default: $HOME)")


def _print_report(rep: Report, entries: list[dict], show_all: bool, details: bool, out=None) -> None:
    out = out or sys.stdout
    w = lambda s="": print(s, file=out)  # noqa: E731
    blockers = {str(e["id"]): str(e.get("blocker") or "") for e in entries}
    w("Your games and TGOS (from Steam, and from Heroic or legendary for Epic games, on this PC; nothing was sent anywhere)")
    if rep.mode == "protected":
        w("This start: Protected Gaming Mode.")
    elif rep.mode == "general":
        w("This start: General mode. Games with Easy Anti-Cheat Linux v2 may refuse to start here.")
    elif rep.mode == "unmarked":
        w("This start is not Protected Gaming Mode. Games with Easy Anti-Cheat Linux v2 may refuse to start here.")
    w()
    if not rep.found:
        w("No game library was found for this user: neither Steam's nor that of Heroic or legendary. Other launchers (the Epic Games")
        w("Launcher run through Wine or Proton, Lutris) are not read yet: see the whole list with: tgos games --all, or look a game")
        w("up with: tgos games --find TITLE")
    else:
        if not rep.listed:
            w("None of your installed games is on TGOS's list of games with an anti-cheat.")
            w()
        for kind in ORDER:
            group = [m for m in rep.listed if m.advice.kind == kind]
            if not group:
                continue
            w(f"{HEADLINE[kind]}:")
            for m in group:
                ac = ", ".join(ANTI_CHEAT_NAMES.get(a.lower(), a) for a in m.anti_cheat) or "not named"
                via = f"  [played through {m.steam_name}]" if m.via else ""
                only = f"  [{m.advice.headline}]" if m.advice.headline != HEADLINE[kind] else ""      # "SteamOS only" among the pending ones
                w(f"  {m.title}, anti-cheat: {ac}{'' if m.fully_installed else '  [not fully installed]'}{via}{only}")
                w(f"      {m.advice.text}")
                if details and blockers.get(m.id):
                    w(f"      Why: {blockers[m.id]}")
                for t in m.trust:
                    w(f"      Publisher on {', '.join(t.signal_names)}: {t.label[0].lower() + t.label[1:]} ({t.by}, {t.date})")
                    if details:
                        w(f"        {t.said} {t.meaning} Source: {t.source}")
            w()
        if any(m.trust for m in rep.listed):
            w("Where a publisher names Secure Boot, a TPM or attestation, it is shown under the game as TGOS's list records it; which of")
            w("the three a statement is about is the list's reading" + ("." if details else " (tgos games --details gives their words and the source).")
              + " " + SEE_STATUS)
            w()
        if rep.not_listed:
            w(f"Not on TGOS's list ({len(rep.not_listed)}): TGOS has no information about these games.")
            w("  " + "; ".join(rep.not_listed))
            w()
    if rep.found:
        w("Games of the Epic Games Launcher run through Wine or Proton, of Lutris and of other launchers are not read yet:")
        w("see the whole list with: tgos games --all, or look a game up with: tgos games --find TITLE")
        w()
    if show_all:
        w("Every game on TGOS's list:")
        for e in sorted(entries, key=lambda e: (ORDER.index(advice(e).kind), str(e["title"]).lower())):
            a = advice(e, rep.mode)
            w(f"  [{a.headline}] {e['title']}, anti-cheat: {', '.join(anti_cheat_names(e)) or 'not named'}")
        w()
    for p in rep.problems:
        w(f"Could not read: {p}")
    if rep.problems:
        w()
    w(rep.note)
    w(f"Game list: {rep.game_list}")


def _entry_dict(e: dict, mode: str | None) -> dict:
    """One listed game in the JSON of --all and --find. Only text and numbers of the list: a YAML date or set in it cannot stop the output."""
    return {"id": str(e["id"]), "title": clean(str(e["title"])), "steam_appid": number(e.get("steam_appid")), "anti_cheat": anti_cheat_names(e),
            "advice": asdict(advice(e, mode)), "trust": [asdict(t) for t in trust_statements(e)]}


def _words(text: str) -> list[str]:
    """For --find: the words of a text, without accents, case and punctuation, so that 'tokon' finds 'MARVEL Tōkon'."""
    plain = "".join(c if c.isalnum() else " " for c in unicodedata.normalize("NFKD", text).casefold() if not unicodedata.combining(c))
    return plain.split()


def find_entries(entries: list[dict], text: str) -> list[dict]:
    """The listed games with TEXT in their title, `aliases` ("GTA V", "CS2"), publisher, id or an anti-cheat's name, sorted by title. A match starts where a word starts
    and spaces do not count: 'pubg battle' finds 'PUBG: BATTLEGROUNDS', and 'nte' does not find 'Interactive'. Empty for a text without letters."""
    want = "".join(_words(text))

    def matches(s: str) -> bool:
        words = _words(s)
        return any("".join(words[i:]).startswith(want) for i in range(len(words)))

    if not want:
        return []

    def texts(e: dict) -> list[str]:
        more = [str(a) for k in ("aliases", "anti_cheat") if isinstance(e.get(k), list) for a in e[k]]
        return [str(e["title"]), str(e["id"]), str(e.get("publisher") or ""), *anti_cheat_names(e), *more]

    return sorted((e for e in entries if any(map(matches, texts(e)))), key=lambda e: str(e["title"]).lower())


def _print_found(found: list[dict], text: str, mode: str | None, details: bool, out=None) -> None:
    out = out or sys.stdout
    w = lambda s="": print(s, file=out)  # noqa: E731
    if not found:
        w(f"No game on TGOS's list matches {clean(text)!r}. Try the full title, or see the whole list with: tgos games --all")
        w("A game that is not on the list may run or not: TGOS has no information about it.")
    for e in found:
        a = advice(e, mode)
        w(f"[{a.headline}] {clean(str(e['title']))}, anti-cheat: {clean(', '.join(anti_cheat_names(e))) or 'not named'}")
        w(f"    {clean(a.text)}")
        for t in trust_statements(e):
            w(f"    Publisher on {', '.join(t.signal_names)}: {t.label[0].lower() + t.label[1:]} ({t.by}, {t.date})")
            if details:
                w(f"      {t.said} {t.meaning} Source: {t.source}")
        if details and e.get("blocker"):
            w(f"    Why: {clean(str(e['blocker']), 4000)}")
        w(f"    Reviewed {clean(str(e.get('last_reviewed') or 'on an unknown date'))}.")


def cli_main(args) -> int:
    """Exit codes: 0 a game library was read, or --find found a game; 1 neither; 2 the game list could not be read, or run as root."""
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        print("Run this as your own user, without sudo or pkexec: it reads your game libraries, and needs no rights.", file=sys.stderr)
        return 2
    data, path, err = load_game_list(args.games)
    if data is None:
        print(err, file=sys.stderr)
        return 2
    try:
        entries, list_problems = list_entries(data)
    except ValueError as exc:
        print(f"{path}: {exc}", file=sys.stderr)
        return 2
    if args.find is not None:
        mode, found = current_mode(), find_entries(entries, args.find)
        if args.json:
            print(json.dumps({"format": FOUND_FORMAT, "game_list": path, "find": args.find, "mode": mode, "found": [
                _entry_dict(e, mode) for e in found], "problems": list_problems, "note": promise_note(entries)}, indent=2, ensure_ascii=False))
        else:
            _print_found(found, args.find, mode, args.details)
            for p in list_problems:
                print(f"Could not read: {p}")
            print(f"{promise_note(entries)}\nGame list: {path}")
        return 0 if found else 1
    home = Path(args.home) if args.home else Path.home()
    rep = match(read_library(home), entries, current_mode())
    rep.game_list = path
    rep.problems.extend(list_problems)
    if args.json:
        d = rep.to_dict()
        if args.all:
            d["all"] = [_entry_dict(e, rep.mode) for e in entries]
        print(json.dumps(d, indent=2, ensure_ascii=False))
    else:
        _print_report(rep, entries, args.all, args.details)
    return 0 if rep.found else 1
