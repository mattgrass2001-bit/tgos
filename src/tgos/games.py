"""Which of the games on this PC have a Linux path, and which need Windows? (`tgos games`, the dashboard's Games page)

It reads the game libraries of the user who runs it and matches the installed games, by their Steam app id, their launcher's id for them
(launcher_ids) or, without either, their whole name, against TGOS's game list (data/games/games.yaml, schema tgos-games/1). It reads files
only: it runs no program, needs no root and no network, and sends nothing. Decisions D-045, D-046, D-200 and D-201.

What it may say comes from the game list's status, never from this PC's measurements (those belong to `tgos status`):

  fully_verified                     "Played on TGOS"        a whole protected match was recorded on TGOS
  platform_requirements_satisfied    "Linux path open"       the publisher turned the anti-cheat's Linux path on, and TGOS meets
                                                             what that path asks for; no whole match recorded (the usual case)
  pending_publisher_authorization    "No Linux path yet"     the anti-cheat could run on Linux, the publisher has not turned it on;
                                     or "SteamOS only"       (field steamos_only, D-150) it runs on Valve's SteamOS and refuses other Linux
  blocked_proprietary_os_dependency  "Needs Windows"         the anti-cheat exists for Windows only
  not_tested                         "Unknown"               the sources disagree; TGOS makes no claim

It never says that a game "works" or "is supported": whether a game lets a player in is decided by its publisher and its anti-cheat's
servers (the dashboard's NOT_A_GAME_DECISION). A game that is not in the list gets no judgment at all.

What a publisher or an anti-cheat's maker said about Secure Boot, a TPM or attestation (the list's optional `trust_signals`, decision
D-095) is shown next to a listed game as the list records it: who said it, when, the words and the source. It changes no advice. What
this PC proves about the same is `tgos status`'s to say; `tgos games` points there (D-096) and the dashboard shows both (TrustView).

On Linux it reads Steam (the native Steam of Bazzite, and the Flatpak and Snap ones) here, and the other launchers, also those that run in
Wine or Proton, in tgos.launchers. The Windows pre-check (tools/check-windows-pc.py) uses this file alone, for Steam, the Epic Games Launcher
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
from dataclasses import asdict, dataclass, field, replace
from itertools import islice
from pathlib import Path

GAMES_SCHEMA = "tgos-games/1"
REPORT_FORMAT = "tgos-games-on-this-pc/1"
CLI_SECONDS = 20.0                      # the most time `tgos games` gives the launchers besides Steam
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
NOT_A_PROMISE = "Whether a game lets you play is up to its publisher and its anti-cheat: they decide that on their servers."
NO_MATCH_YET = "No game on this list has a recorded match on TGOS yet."
# The two commands in an advice. The dashboard's simple view names its page and button instead (tgos.dashboard.simple).
SEE_STATUS_HERE = "`ujust tgos-status` shows whether this PC meets what it checks"
SWITCH_HERE = "`ujust tgos-mode protected`"
NOT_PROTECTED = f" This PC {{}}, so the game may refuse to start: restart into Protected Gaming Mode first ({SWITCH_HERE})."
NOT_IN_IT = "isn't in Protected Gaming Mode"
NO_CHIP = "Protected Gaming Mode can't start on this PC right now, because the security chip (TPM) isn't answering. `ujust tgos-status` says what to do."
NOT_RECORDED = "The security chip (TPM) didn't record the last start in Protected Gaming Mode, so this PC may end up in General mode again. `ujust tgos-status` says what to do."
# The game list's trust_signals (bench/gen_game_matrix.py TRUST_KINDS and TRUST_SIGNALS; a test compares the labels).
TRUST_KINDS = {
    "said_missing_on_linux": "Says Linux lacks it",
    "required_on_windows": "Requires it on Windows",
    "required_on_linux": "Requires it on Linux",
}
TRUST_SIGNALS = {"secure_boot": "Secure Boot", "tpm": "TPM 2.0", "attestation": "attestation"}
MAX_STATEMENT = 1000                    # a statement's words, as the list holds them; longer ones are cut
SEE_STATUS = "`ujust tgos-status` shows what this PC proves about Secure Boot, its TPM and its measured boot."
# The programs whose lists of games are read, as a player knows them (OtherApp.through; tgos.launchers gives the ids).
PROGRAMS = {
    "epic-linux": "Epic Games Launcher for Linux",
    "heroic": "Heroic",
    "legendary": "legendary",
    "rare": "Rare",
    "lutris": "Lutris",
    "faugus": "Faugus Launcher",
    "gog-folder": "GOG installer or Minigalaxy",
    "itch": "itch",
    "bottles": "Bottles",
    "steam-shortcut": "a shortcut you added to Steam",
    "epic-wine": "Epic Games Launcher for Windows, in Wine or Proton",
    "riot-wine": "Riot Client, in Wine or Proton",
    "battlenet-wine": "Battle.net, in Wine or Proton",
    "ubisoft-wine": "Ubisoft Connect, in Wine or Proton",
    "ea-wine": "EA app, in Wine or Proton",
    "gog-wine": "GOG installer or Galaxy, in Wine or Proton",
    "windows-program": "a Windows program in Wine or Proton",
}
WHERE_IT_LOOKS = ("Steam, the Epic Games Launcher, Heroic, legendary, Rare, Lutris, Bottles, Faugus Launcher, Minigalaxy, itch, and what the Windows launchers of "
                  "Epic, Riot, Battle.net, Ubisoft, EA and GOG installed in the Wine or Proton folders of Heroic, Lutris, Bottles, Faugus Launcher and your "
                  "own shortcuts in Steam")
UNSURE = "A game on TGOS's list has this name, but so do other programs. Check which one you installed"
NOT_WHOLE = "not fully installed, or its folder is gone"


def not_epics_way(program: str) -> str:
    """For a game that Epic opened for Linux (Fortnite) and that was not found in Epic's own launcher for Linux."""
    return (f"TGOS found it through: {PROGRAMS.get(program, program)}. Epic names its own Epic Games Launcher for Linux, which starts the game through Proton, as "
            "the way to play it on Linux. Use that one.")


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


_CONTROL = re.compile(r"[\x00-\x1f\x7f-\x9f\u061c\u200b-\u200f\u2028-\u202e\u2060-\u206f\ufeff]")


def _short(text: str, limit: int = 60) -> str:
    return text if len(text) <= limit else text[:limit] + "..."


def clean(text: str, limit: int = MAX_TEXT) -> str:
    """Text from a file, made safe to print: no control characters (a name with an escape sequence would reach the terminal), nothing that is
    not Unicode (a folder's name need not be), and short."""
    return _short(_CONTROL.sub(" ", text[:20 * limit].encode("utf-8", "replace").decode("utf-8")).strip(), limit)


_DOUBLE = "\"\u00ab\u00bb\u02ba\u02dd\u02ee\u02f5\u02f6\u05f4\u201c-\u201f\u2033\u2034\u2036\u2037\u2057\u275d\u275e\u2e42\u3003\u301d-\u301f\uff02\U0001f676-\U0001f678"
_SINGLE = "'`\u00b4\u02b9\u02bb-\u02bd\u2018-\u201b\u2032\u2035\uff07"
QUOTES = re.compile(f"[{_DOUBLE}{_SINGLE}]{{2,}}|[{_DOUBLE}]")        # what looks like a double quotation mark, also of another script; two single ones in a row look like one too


def in_quotes(names: list[str]) -> str:
    """Names from the launchers' files, which any program of the player can write, for a sentence of TGOS's: each in quotation marks that it cannot close."""
    return "; ".join('"' + QUOTES.sub("'", n) + '"' for n in names)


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
        raise VdfError(f"can't open: {exc.strerror or exc}") from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise VdfError("not a regular file")
        if st.st_size > limit:
            raise VdfError(f"too large ({st.st_size} bytes)")
        with os.fdopen(fd, "rb", closefd=False) as f:
            data = f.read(limit + 1)
    except OSError as exc:
        raise VdfError(f"can't read: {exc.strerror or exc}") from None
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
    """A game that is not from Steam's own library. `launcher` is the store that the id belongs to: "epic" (its AppName), "riot" (the Riot
    Client's product name, such as valorant.live), "gog", "battlenet", "ubisoft", "ea", "amazon", "itch", "humble", "zoom", "steam" (installed by
    another program) or, for a game that was added by hand, the program that lists it ("lutris", "faugus", "bottles", ...)."""
    launcher: str
    id: str
    name: str
    fully_installed: bool = True
    through: str = ""            # the program whose list it is from, a key of PROGRAMS; "" on Windows
    namespace: str = ""          # Epic's namespace of the product (CatalogNamespace), which several AppNames can share
    store_title: bool = False    # `name` is the store's own title, not one that a player typed or a folder's name (D-200)
    quiet: bool = False          # a program that need not be a game: it counts only when the game list knows its name


@dataclass
class Library:
    roots: list[str] = field(default_factory=list)        # Steam's own folders that were found (shown with ~ for the home directory)
    folders: list[str] = field(default_factory=list)      # library folders that were read
    apps: list[SteamApp] = field(default_factory=list)
    tools: int = 0                                         # Proton, the Steam Linux Runtime and the like: not games
    problems: list[str] = field(default_factory=list)
    others: list[OtherApp] = field(default_factory=list)  # games of other launchers
    other_sources: list[str] = field(default_factory=list)   # the files and folders of other launchers that were read
    programs: list[str] = field(default_factory=list)         # whose they are: keys of PROGRAMS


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
    """The home directory as ~, with either separator behind it (Windows paths may use both) or at the end of a path."""
    h = str(home).rstrip("/\\")
    # On Fedora's image systems /home is a link to /var/home, and a launcher may write either.
    both = [h] + [b + h[len(a):] for a, b in (("/home/", "/var/home/"), ("/var/home/", "/home/")) if h.startswith(a)] if h else []
    for one in sorted(both, key=len, reverse=True):
        text = re.sub(re.escape(one) + r"(?![\w.-])", "~", text)          # not /home/meg for /home/me
    return text


# Folders named after a person or an account: Steam's per account, a Wine prefix's or Windows's per user, a removable disk's per user.
_PERSONAL = re.compile(r"((?:^|[/\\])(?:userdata|drive_c/users|run/media|cache/prod/account)[/\\])[^/\\:]+(?=[/\\:]|$)", re.I)


def shown_path(text: str, home: Path) -> str:
    """A path, or a message that begins with one, as it is shown: without the names of the home directory and of accounts, and printable."""
    return clean(_PERSONAL.sub(r"\1<name>", _tilde(text, home)))


def read_library(home: Path, roots: list[Path] | None = None, other_launchers: bool = True, seconds: float | None = None,
                 steam_read=None) -> Library:
    """Every app with a manifest in every Steam library of this user, and (other_launchers) the games of the other launchers
    (tgos.launchers), for which `seconds` is the most time they may take. A library or a file that cannot be read is listed in `problems`,
    never raised. Paths are shown with ~ for the home directory. `steam_read` is called with a Library of Steam's games alone as soon as they
    are read: another launcher's folder on a disk that sleeps can block for longer than the caller waits."""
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
            problems.append(f"{folder}: the library is named by Steam but not there (a disk that's not mounted?)")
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
            lib.apps.append(SteamApp(appid, app_name, flags is not None and bool(flags & STATE_FULLY_INSTALLED), shown_path(str(folder), home)))
    if len(folders) > MAX_LIBRARIES:
        problems.append(f"{len(folders)} library folders; only the first {MAX_LIBRARIES} were read")
    lib.roots = [shown_path(str(r), home) for r in roots]
    lib.folders = [shown_path(str(f), home) for f in read]
    if steam_read:
        steam_read(replace(lib, apps=list(lib.apps), problems=[shown_path(p, home) for p in problems], others=[], other_sources=[], programs=[]))
    if other_launchers:
        from . import launchers              # it imports this module; the Windows pre-check does without it
        launchers.read_all(home, roots, read, lib, problems, launchers.READ_SECONDS if seconds is None else seconds)
    lib.other_sources = list(dict.fromkeys(shown_path(p, home) for p in lib.other_sources))
    lib.problems = [shown_path(p, home) for p in problems]
    return lib


# Heroic and legendary keep the Epic games they installed in legendary's installed.json: {AppName: {"app_name", "title", "is_dlc", ...}}
# (legendary-gl 0.21.1, legendary/lfs/lgndry.py and models/game.py InstalledGame). Heroic sets legendary's folder to its own.
# Rare (its Flatpak) and Faugus Launcher do the same. (file, program)
LEGENDARY_FILES = (
    (".config/heroic/legendaryConfig/legendary/installed.json", "heroic"),
    (".var/app/com.heroicgameslauncher.hgl/config/heroic/legendaryConfig/legendary/installed.json", "heroic"),
    (".config/legendary/installed.json", "legendary"),
    (".var/app/io.github.dummerle.rare/config/legendary/installed.json", "rare"),
    (".config/faugus-launcher/legendary/installed.json", "faugus"),
    (".var/app/io.github.Faugus.faugus-launcher/config/faugus-launcher/legendary/installed.json", "faugus"),
)
MAX_OTHER = 5000


def _add_other(lib: Library, app: OtherApp, problems: list[str]) -> None:
    """Each (launcher, id) once: the first, unless a later one is fully installed and it is not. At most MAX_OTHER games, and one problem
    when more are found."""
    if "_other_keys" not in lib.__dict__:         # not a field: asdict() leaves it out
        lib.__dict__["_other_keys"] = {(o.launcher, o.id): i for i, o in enumerate(lib.others)}
    seen = lib.__dict__["_other_keys"]
    at = seen.get((app.launcher, app.id))
    if at is not None:
        old = lib.others[at]
        if (app.fully_installed, not app.quiet) > (old.fully_installed, not old.quiet):
            lib.others[at] = app
        return
    if len(lib.others) >= MAX_OTHER:
        if not lib.__dict__.get("_other_capped"):
            lib.__dict__["_other_capped"] = True
            problems.append(f"more than {MAX_OTHER} games of other launchers; only the first {MAX_OTHER} were read")
        return
    seen[(app.launcher, app.id)] = len(lib.others)
    lib.others.append(app)


def read_legendary(path: Path, lib: Library, problems: list[str], program: str = "legendary", tick=lambda: None) -> None:
    """Epic games installed with legendary, or with a program that uses it (Heroic, Rare, Faugus Launcher). DLC is left out: it is no game of its own. A game whose install_path is gone (an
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
        tick()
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
        _add_other(lib, OtherApp("epic", clean(app, 120), clean(title, 120) or clean(app, 120), there, program,
                                 store_title=bool(title)), problems)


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


def read_epic_manifests(folder: Path, lib: Library, problems: list[str], program: str = "", local=None, tick=lambda: None) -> None:
    """The Epic Games Launcher's own list on Windows: one JSON file per game in <AppDataPath>/Manifests/*.item, with AppName,
    DisplayName and bIsIncompleteInstall (read the same way by the crate game-scanner 1.1.1, src/epicgames). In a Wine prefix `local`
    turns InstallLocation into a path of this system: a game whose folder is gone counts as not fully installed."""
    try:
        names = sorted(e.name for e in os.scandir(folder) if e.name.lower().endswith(".item"))
    except FileNotFoundError:
        return
    except OSError as exc:
        problems.append(f"{folder}: {exc.strerror or exc}")
        return
    lib.other_sources.append(str(folder))
    for name in names[:MAX_OTHER]:
        tick()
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
        where = local(item.get("InstallLocation")) if local else None
        try:
            there = where is None or where.is_dir()
        except (OSError, ValueError):
            there = False
        space = item.get("CatalogNamespace") if isinstance(item.get("CatalogNamespace"), str) else ""
        _add_other(lib, OtherApp("epic", clean(item["AppName"], 120), clean(title, 120) or clean(item["AppName"], 120),
                                 item.get("bIsIncompleteInstall") is not True and there, program, clean(space, 120), bool(title)), problems)


EPIC_LOG = "installations.jsonl"
MAX_LOG_BYTES = 16 * 1024 * 1024                         # it is appended to between two clean-ups
MAX_LOG_LINE = 1024 * 1024
EPIC_NOT_GAMES = ("overlay", "service", "support")      # installationIds of the launcher's own parts


MAX_TITLES_BYTES = 4 * 1024 * 1024                       # one real record is 800 bytes


def epic_titles(folder: Path, tick=lambda: None) -> dict[tuple[str, str], tuple[str, str]]:
    """(namespace, artifactId) -> (title, AppName), from the launcher's copy of the account's library, cache/prod/account/<account>/.../
    library-cache.json: records with recordType "APPLICATION", relationshipId "namespace:itemId:artifactId", title and appId.appName. Empty
    when it is not there: the titles are only nicer names, and an AppName that differs from the artifactId another way to know a game."""
    out: dict[tuple[str, str], tuple[str, str]] = {}
    base = folder / "cache/prod/account"
    files = [p for depth in ("*", "*/*", "*/*/*") for p in islice(base.glob(f"{depth}/library-cache.json"), 8)]
    for path in files[:8]:
        tick()
        try:
            todo = [json.loads(read_small(path, MAX_TITLES_BYTES))]
        except (VdfError, ValueError, RecursionError):
            continue
        while todo:
            tick()
            x = todo.pop()
            if isinstance(x, list):
                todo += x
            elif isinstance(x, dict):
                todo += [v for v in x.values() if isinstance(v, (dict, list))]
                key, title = x.get("relationshipId"), x.get("title")
                if x.get("recordType") == "APPLICATION" and isinstance(key, str) and key.count(":") == 2 and isinstance(title, str):
                    app = x["appId"].get("appName") if isinstance(x.get("appId"), dict) else None
                    space, _, artifact = key.split(":")
                    out[space, artifact] = title, app if isinstance(app, str) else ""
    return out


def read_epic_log(folder: Path, lib: Library, problems: list[str], program: str = "", local=None, tick=lambda: None) -> None:
    """The list of installed games of Epic's newer launcher: its version for Linux (December 2026), and the one for Windows, which keeps the
    same file in %LOCALAPPDATA%\\com.epicgames.eglv2. installations.jsonl gets one JSON object per change: a header line first, then for an
    installation its installationId, artifactId, namespace, itemId, dir, complete and, once a version is there, version. The last line of an
    installationId counts. On Linux the format was read from the file of one real PC and from the launcher's own strings
    (evidence/games/launchers-2026-12-22/), where `deleted` was seen only; for Windows it is as NonSteamLaunchers reads it
    (NSLGameScanner.py, "Epic Games Scanner"). `local` turns `dir` into a path of this system."""
    path = folder / EPIC_LOG
    try:
        if not path.is_file():
            return
        lines = read_small(path, MAX_LOG_BYTES).split(b"\n")
    except (OSError, VdfError) as exc:
        problems.append(f"{path}: {exc}")
        return
    lib.other_sources.append(str(path))
    state: dict[str, dict] = {}
    broken = 0
    for i, line in enumerate(lines):
        tick()
        if not line.strip():
            continue
        try:
            record = json.loads(line) if len(line) <= MAX_LOG_LINE else None
        except (ValueError, RecursionError):
            record = None
        if record is None:
            broken += i < len(lines) - 1                       # the last line may be half written
            continue
        key = record.get("installationId") if isinstance(record, dict) else None
        if not isinstance(key, str) or not key or key in EPIC_NOT_GAMES:
            continue                                           # the header, or a record of another kind
        if record.get("deleted"):
            state.pop(key, None)
        else:
            state[key] = {**state.get(key, {}), **record}
    if broken:
        problems.append(f"{path}: {broken} lines aren't JSON; the others were read")
    titles = epic_titles(folder, tick) if state else {}
    for game in state.values():
        tick()
        app, space, where = (game.get(k) if isinstance(game.get(k), str) else "" for k in ("artifactId", "namespace", "dir"))
        if not app or game.get("parentInstallationId") or game.get("isFab") is True or app.startswith("UE_"):
            continue                                           # an add-on, an asset of Epic's Fab store, or Unreal Engine
        title, app_name = titles.get((space, app), ("", ""))
        try:
            place = None if not where or "\0" in where else local(where) if local else Path(where) if where.startswith("/") else None
            there = place is not None and place.is_dir()
        except (OSError, ValueError):
            place, there = None, False
        name = title or (place.name if place else "") or app
        _add_other(lib, OtherApp("epic", clean(app_name or app, 120), clean(name, 120), there and (game.get("complete") is not False or bool(game.get("version"))),
                                 program, clean(space, 120), bool(title)), problems)


RIOT_SUFFIX = ".product_settings.yaml"


def read_riot_metadata(folder: Path, lib: Library, problems: list[str], program: str = "", local=None, tick=lambda: None) -> None:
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
        tick()
        try:
            files = [e.name for e in os.scandir(sub.path) if e.name.endswith(RIOT_SUFFIX) and e.is_file(follow_symlinks=False)]
        except OSError as exc:
            problems.append(f"{sub.path}: {exc.strerror or exc}")
            continue
        for f in sorted(files):
            product = f[:-len(RIOT_SUFFIX)]
            if product:
                _add_other(lib, OtherApp("riot", clean(product, 120), clean(product, 120), True, program), problems)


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
        return None, str(path), "PyYAML isn't installed; can't read the game list."
    try:
        # The safe loader written in C reads the 124 games in a tenth of the time: the dashboard's window stood still for 0.2 s at each new result (E-981).
        data = yaml.load(path.read_text(encoding="utf-8"), Loader=getattr(yaml, "CSafeLoader", yaml.SafeLoader))
    except FileNotFoundError:
        return None, str(path), f"Game list not found: {path}"
    except (OSError, UnicodeDecodeError, yaml.YAMLError) as exc:
        return None, str(path), f"Game list unreadable: {exc}"
    return data, str(path), ""


def list_entries(data) -> tuple[list[dict], list[str]]:
    """The usable entries of a game list, and why others were left out. Raises ValueError for a list of another schema."""
    if not isinstance(data, dict):
        raise ValueError("the game list isn't a YAML mapping")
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


LAUNCHERS = ("epic", "epic_namespace", "gog", "riot", "ubisoft")


def launcher_index(entries: list[dict]) -> tuple[dict[tuple[str, str], list[dict]], list[str]]:
    """(launcher, id) -> entries, from the optional `launcher_ids` field: {epic: [AppName, ...], riot: [product, ...], ...}."""
    by: dict[tuple[str, str], list[dict]] = {}
    problems = []
    for e in entries:
        ids = e.get("launcher_ids")
        if ids is None:
            continue
        if not isinstance(ids, dict):
            problems.append(f"{e['id']}: launcher_ids isn't a mapping; left out")
            continue
        for launcher, names in ids.items():
            if launcher not in LAUNCHERS or not isinstance(names, list) or not all(isinstance(n, str) and n for n in names):
                problems.append(clean(f"{e['id']}: launcher_ids {launcher!r} isn't a list of names of {', '.join(LAUNCHERS)}; left out"))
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
                problems.append(clean(f"{e['id']}: {fld} {raw!r} isn't a number; left out"))
                continue
            lst = by.setdefault(appid, [])
            if all(x is not e for x in lst):
                lst.append(e)
    return by, problems


def name_key(text: str) -> str:
    """A title without what stores write differently: trademark signs, accents, case, spaces and punctuation; '&' is 'and'. A '+' is kept as
    a word: "Rust+" is the phone app of Rust, not the game."""
    return "".join(_words(re.sub("[\u2122\u00ae\u00a9\u2120]", "", text).replace("&", " and ").replace("+", " plus ")))


def name_index(entries: list[dict]) -> dict[str, list[tuple[dict, bool]]]:
    """name_key -> [(entry, is the name enough by itself?)], from each title and the optional `other_names`. A title of one word (Rust, Marathon,
    Squad) is also the name of other programs, so it counts only for a store's own title; `other_names` count everywhere (D-200)."""
    by: dict[str, list[tuple[dict, bool]]] = {}
    for e in entries:
        more = e.get("other_names")
        names = [(n, True) for n in more if isinstance(n, str)] if isinstance(more, list) else []
        for n, enough in [*names, (str(e["title"]), len(_words(str(e["title"]))) > 1)]:
            lst = by.setdefault(name_key(n), [])
            if name_key(n) and all(x is not e for x, _ in lst):
                lst.append((e, enough))
    return by


def find_other(o: OtherApp, by_launcher: dict, by_steam: dict, by_name: dict) -> tuple[list[dict], bool]:
    """(the listed games that one game of another launcher is, found by its name only?). Its store's id decides when the list has it."""
    found = by_launcher.get((o.launcher, o.id))
    if not found and o.launcher == "riot" and "." in o.id:
        found = by_launcher.get((o.launcher, o.id.rsplit(".", 1)[0] + ".live"))   # a test version (.pbe) of the same game
    if not found and o.launcher == "epic" and o.namespace:
        found = by_launcher.get(("epic_namespace", o.namespace))
    if not found and o.launcher == "steam":
        found = [e for e in by_steam.get(number(o.id), []) if number(e.get("steam_appid")) == number(o.id)]
    if found:
        return found, False
    if o.launcher == "itch":                      # anyone can publish there under any title, and no listed game is sold there
        return [], False
    return [e for e, enough in by_name.get(name_key(o.name), []) if enough or o.store_title], True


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
            text += (" Easy Anti-Cheat Linux v2 checks this PC's security: play it in Protected Gaming Mode; "
                     f"{SEE_STATUS_HERE}.")
    elif kind == "open":
        if eac_v2:
            text = ("The publisher turned on Easy Anti-Cheat Linux v2 for this game, and it checks this PC's security. Play it in Protected "
                    f"Gaming Mode; {SEE_STATUS_HERE}.")
        elif profile == "native-linux":
            text = "The game has a Linux version, and its anti-cheat runs there."
        else:
            text = "The publisher opened a Linux path for this game's anti-cheat; the game runs through Proton."
    elif kind == "pending" and isinstance(entry.get("steamos_only"), dict):
        # Launch options and Proton builds that name the system "SteamOS" exist. They tell the anti-cheat something false, so TGOS does not
        # ship or recommend them, and this text does not mention them (CONTRIBUTING.md, rule 1; D-150).
        return Advice(kind, STEAMOS_ONLY, f"On Linux, {ac} was seen to let this game run only on Valve's SteamOS (Steam Deck, Steam Machine). Only "
                                          "the publisher can open the game for other Linux systems, such as TGOS. "
                                          "Play it on Windows.")
    elif kind == "pending":
        text = f"{ac} could run on Linux, but the publisher hasn't turned it on for this game. Play it on Windows."
    elif kind == "windows":
        text = f"{ac} has no Linux version. Play it on Windows."
    else:
        text = "The sources about this game on Linux are missing or disagree."
    if eac_v2 and kind in ("verified", "open") and mode in ("general", "unmarked"):
        text += NOT_PROTECTED.format("is in General mode" if mode == "general" else NOT_IN_IT)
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
        return (f"TGOS's Protected Gaming Mode gives a verifier proof of the boot (Secure Boot, the TPM, the measured boot; not "
                f"which kernel modules were loaded). No verifier of {who} checks a TGOS PC, so only the publisher can open the game on Linux.")
    if kind == "required_on_windows":
        return "The publisher asks this of Windows PCs and names no such requirement for Linux."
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
    launcher: str = "steam"   # OtherApp.launcher
    launcher_id: str = ""  # Steam's app id as text, or the id of OtherApp.launcher
    through: str = ""      # the program that lists it, as PROGRAMS names it; "" for Steam's own library
    by_name: bool = False  # recognized by its name only, because the list has no id of this launcher for it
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
    other_launchers: list[str] = field(default_factory=list)   # stores and programs besides Steam whose games were found (epic, gog, lutris)
    programs: list[str] = field(default_factory=list)          # the programs besides Steam whose lists were read, as PROGRAMS names them
    other_sources: list[str] = field(default_factory=list)     # their files and folders that were read
    not_listed: list[str] = field(default_factory=list)     # names of installed games it does not know
    unsure: list[str] = field(default_factory=list)         # names that a listed game has too, but that do not say enough (name_index)
    tools: int = 0
    problems: list[str] = field(default_factory=list)
    note: str = NOT_A_PROMISE

    @property
    def found(self) -> bool:
        """Some launcher's list of games was read, or a listed game was found without one."""
        return self.steam_found or bool(self.other_sources) or bool(self.listed)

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
    rep.other_sources = list(lib.other_sources)
    rep.programs = [PROGRAMS.get(p, p) for p in lib.programs]
    names = name_index(entries)
    from_steam = {str(a.appid) for a in lib.apps}
    others = [o for o in lib.others if not (o.launcher == "steam" and o.id in from_steam)]
    for o in others:
        found, by_name = find_other(o, by_launcher, by, names)
        unsure = not found and bool(names.get(name_key(o.name)))
        if o.quiet and not found and not unsure:
            continue
        rep.other_launchers.append(o.launcher)
        if not found:
            (rep.unsure if unsure else rep.not_listed).append(o.name)
            continue
        if o.through and PROGRAMS.get(o.through, o.through) not in rep.programs:
            rep.programs.append(PROGRAMS.get(o.through, o.through))
        counted.update(str(e["id"]) for e in found)
        for e in found:
            status = e.get("status") if isinstance(e.get("status"), str) else "not_tested"
            profile = e.get("profile") if isinstance(e.get("profile"), str) else None
            ac = [str(a) for a in e["anti_cheat"]] if isinstance(e.get("anti_cheat"), list) else []
            a = advice(e, mode)
            if o.through not in ("", "epic-linux") and profile == "eac-linux-v2" and a.kind in ("verified", "open"):
                a = Advice(a.kind, a.headline, f"{a.text} {not_epics_way(o.through)}")
            rep.listed.append(Match(str(e["id"]), str(e["title"]), None, o.name, o.fully_installed, status, ac, profile, a,
                                    launcher=o.launcher, launcher_id=o.id, through=PROGRAMS.get(o.through, o.through), by_name=by_name,
                                    trust=trust_statements(e)))
    rep.other_launchers = sorted(set(rep.other_launchers))
    seen: set[str] = set()                        # one line per listed game, also if two launchers have it: the surest and most complete one
    rep.listed = [m for m in sorted(rep.listed, key=lambda m: (ORDER.index(m.advice.kind), m.title.lower(), m.via, not m.fully_installed, m.by_name))
                  if not (m.id in seen or seen.add(m.id))]
    rep.not_listed = sorted(set(rep.not_listed), key=str.lower)
    rep.unsure = sorted(set(rep.unsure), key=str.lower)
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


def chip_trouble() -> str:
    """Why a restart may not lead to Protected Gaming Mode: the security chip gives no answer, or it did not record the last try (KI-535, D-460). "" if neither."""
    from .mode import chip_silent
    from .whygame import this_pcs_checks
    return NO_CHIP if chip_silent() else NOT_RECORDED if this_pcs_checks()[0].refused else ""


# --------------------------------------------------------------------------------------------------------------
# tgos games
# --------------------------------------------------------------------------------------------------------------
def add_arguments(p) -> None:
    p.add_argument("--json", action="store_true", help="print the report as JSON (format tgos-games-on-this-pc/1)")
    p.add_argument("--all", action="store_true", help="also list every game on TGOS's list, installed or not (for games from other launchers)")
    p.add_argument("--find", metavar="TEXT", help="look TEXT up in the titles, publishers and anti-cheats of TGOS's list, and print what the "
                                                  "list says about each game found and whether it's installed on this PC")
    p.add_argument("--details", action="store_true",
                   help="also print each listed game's blocker text, and the words and source of what its publisher said, from the game list")
    p.add_argument("--games", help="game list (default: the installed data/games/games.yaml)")
    p.add_argument("--home", help="read the game libraries (Steam and the other launchers) below this home directory (default: $HOME)")


def installed_as(m: Match) -> str:
    """How an installed game was found, for the player: "" for one of Steam's own library."""
    how = [m.through] if m.through else []
    if m.by_name:
        how.append(f"recognized by its name, {in_quotes([m.steam_name])}" if name_key(m.steam_name) != name_key(m.title) else "recognized by its name")
    return "; ".join(how)


def _print_report(rep: Report, entries: list[dict], show_all: bool, details: bool, out=None) -> None:
    out = out or sys.stdout
    w = lambda s="": print(s, file=out)  # noqa: E731
    blockers = {str(e["id"]): str(e.get("blocker") or "") for e in entries}
    w("Your games and TGOS (from the launchers' own lists on this PC; nothing was sent anywhere)")
    if rep.found:
        w("Read: " + "; ".join((["Steam"] if rep.steam_found else []) + rep.programs) + ".")
    if rep.mode == "protected":
        w("This start: Protected Gaming Mode.")
    elif rep.mode == "general":
        w("This start: General mode. Games with Easy Anti-Cheat Linux v2 may refuse to start here.")
    elif rep.mode == "unmarked":
        w("This PC isn't in Protected Gaming Mode. Games with Easy Anti-Cheat Linux v2 may refuse to start here.")
    w()
    if not rep.found:
        w("No game library was found for this user. `tgos games` looks for:")
        w(f"  {WHERE_IT_LOOKS}.")
        w("See the whole list with: tgos games --all, or look a game up with: tgos games --find TITLE")
    else:
        if not rep.listed and not rep.unsure:
            w("None of your installed games is on TGOS's list of games with an anti-cheat.")
            w()
        for kind in ORDER:
            group = [m for m in rep.listed if m.advice.kind == kind]
            if not group:
                continue
            w(f"{HEADLINE[kind]}:" + (" no whole match of these has been recorded on a TGOS PC." if kind == "open" and details else ""))
            for m in group:
                ac = ", ".join(ANTI_CHEAT_NAMES.get(a.lower(), a) for a in m.anti_cheat) or "not named"
                via = f"  [played through {in_quotes([m.steam_name])}]" if m.via else ""
                only = f"  [{m.advice.headline}]" if m.advice.headline != HEADLINE[kind] else ""      # "SteamOS only" among the pending ones
                how = f"  [{installed_as(m)}]" if installed_as(m) else ""
                w(f"  {m.title}, anti-cheat: {ac}{'' if m.fully_installed else f'  [{NOT_WHOLE}]'}{via}{how}{only}")
                w(f"      {m.advice.text}")
                if details and blockers.get(m.id):
                    w(f"      Why: {blockers[m.id]}")
                for t in m.trust:
                    w(f"      Publisher on {', '.join(t.signal_names)}: {t.label[0].lower() + t.label[1:]} ({t.by}, {t.date})")
                    if details:
                        w(f"        {t.said} {t.meaning} Source: {t.source}")
            w()
        if any(m.trust for m in rep.listed):
            w("Where a publisher names Secure Boot, a TPM or attestation, it's shown under the game as TGOS's list records it; which of")
            w("the three a statement is about is the list's reading" + ("." if details else " (tgos games --details gives their words and the source).")
              + " " + SEE_STATUS)
            w()
        if rep.unsure:
            w(f"{UNSURE}:")
            w("  " + in_quotes(rep.unsure))
            w("  If one of these is that game, see what the list says about it with: tgos games --find TITLE")
            w()
        if rep.not_listed:
            w(f"Not on TGOS's list ({len(rep.not_listed)}):")
            w("  " + in_quotes(rep.not_listed))
            w()
    if rep.found:
        w("Not shown here: games from other launchers, games in Lutris's emulators and games that stream from the web.")
        w("See the whole list with: tgos games --all, or look a game up with: tgos games --find TITLE")
        w()
    if show_all:
        w("Every game on TGOS's list:")
        for e in sorted(entries, key=lambda e: (ORDER.index(advice(e).kind), str(e["title"]).lower())):
            a = advice(e, rep.mode)
            w(f"  [{a.headline}] {e['title']}, anti-cheat: {', '.join(anti_cheat_names(e)) or 'not named'}")
        w()
    for p in rep.problems:
        w(f"Couldn't read: {p}")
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


def _matches(want: str, s: str) -> bool:
    words = _words(s)
    return bool(want) and any("".join(words[i:]).startswith(want) for i in range(len(words)))


def find_entries(entries: list[dict], text: str) -> list[dict]:
    """The listed games with TEXT in their title, `aliases` ("GTA V", "CS2"), `other_names`, publisher, id or an anti-cheat's name, sorted by title. A match starts
    where a word starts and spaces do not count: 'pubg battle' finds 'PUBG: BATTLEGROUNDS', and 'nte' does not find 'Interactive'. Empty for a text without letters."""
    want = "".join(_words(text))

    def texts(e: dict) -> list[str]:
        more = [str(a) for k in ("aliases", "other_names", "anti_cheat") if isinstance(e.get(k), list) for a in e[k]]
        return [str(e["title"]), str(e["id"]), str(e.get("publisher") or ""), *anti_cheat_names(e), *more]

    return sorted((e for e in entries if any(_matches(want, t) for t in texts(e))), key=lambda e: str(e["title"]).lower())


def find_not_listed(rep: Report, text: str) -> list[str]:
    """The installed games with TEXT in their name that TGOS's list does not know."""
    want = "".join(_words(text))
    return [n for n in rep.not_listed if _matches(want, n)]


def may_be(entry: dict, rep: Report) -> bool:
    """Is something with this game's name installed that may be another program (Report.unsure)?"""
    return name_key(str(entry["title"])) in {name_key(n) for n in rep.unsure}


def _print_found(found: list[dict], text: str, mode: str | None, details: bool, rep: Report, out=None) -> None:
    out = out or sys.stdout
    w = lambda s="": print(s, file=out)  # noqa: E731
    installed, unknown = {m.id: m for m in rep.listed}, find_not_listed(rep, text)
    if not found:
        w(f"No game on TGOS's list matches {clean(text)!r}. Try the full title, or see the whole list with: tgos games --all")
        w("The list covers well-known games with an anti-cheat. For any other game, look at https://www.protondb.com: players report there how games run on Linux.")
    for e in found:
        a, m = advice(e, mode), installed.get(str(e["id"]))
        w(f"[{a.headline}] {clean(str(e['title']))}, anti-cheat: {clean(', '.join(anti_cheat_names(e))) or 'not named'}")
        if m:
            how = f"played through {in_quotes([m.steam_name])}" if m.via else (installed_as(m) or "Steam")
            state = ("On this PC" if m.via or m.through == PROGRAMS["steam-shortcut"] else        # a shortcut does not say that the game is there
                     "Installed on this PC" if m.fully_installed else f"On this PC, {NOT_WHOLE}")
            w(f"    {state}: {how}.")
        elif may_be(e, rep):
            w("    You installed something with this name. Other programs have it too, so check whether it's this game.")
        w(f"    {clean(a.text, 1000)}")
        for t in trust_statements(e):
            w(f"    Publisher on {', '.join(t.signal_names)}: {t.label[0].lower() + t.label[1:]} ({t.by}, {t.date})")
            if details:
                w(f"      {t.said} {t.meaning} Source: {t.source}")
        if details and e.get("blocker"):
            w(f"    Why: {clean(str(e['blocker']), 4000)}")
        w(f"    Reviewed {clean(str(e.get('last_reviewed') or 'on an unknown date'))}.")
    if unknown:
        w(f"Installed on this PC, and not on TGOS's list: {in_quotes(unknown)}")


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
    home = Path(args.home) if args.home else Path.home()
    mode, stuck = current_mode(), chip_trouble()
    told = None if stuck else mode                               # no advice sends the player into a restart then: it would come back here
    rep = match(read_library(home, seconds=CLI_SECONDS), entries, told)
    rep.mode, rep.game_list = mode, path
    rep.problems.extend(list_problems)
    if args.find is not None:
        found = find_entries(entries, args.find)
        if args.json:
            here = {m.id: {"fully_installed": m.fully_installed, "launcher": m.launcher, "through": m.through, "name": m.steam_name, "by_name": m.by_name,
                           "via": m.via} for m in rep.listed}
            print(json.dumps({"format": FOUND_FORMAT, "game_list": path, "find": args.find, "mode": mode, "found": [
                _entry_dict(e, told) | {"installed": here.get(str(e["id"])), "installed_unsure": may_be(e, rep)} for e in found],
                "installed_not_listed": find_not_listed(rep, args.find),
                "problems": rep.problems, "note": promise_note(entries)}, indent=2, ensure_ascii=False))
        else:
            _print_found(found, args.find, told, args.details, rep)
            if stuck:
                print(stuck)
            for p in rep.problems:
                print(f"Couldn't read: {p}")
            print(f"{promise_note(entries)}\nGame list: {path}")
        return 0 if found else 1
    if args.json:
        d = rep.to_dict()
        if args.all:
            d["all"] = [_entry_dict(e, told) for e in entries]
        print(json.dumps(d, indent=2, ensure_ascii=False))
    else:
        if stuck:
            print(stuck)
        _print_report(rep, entries, args.all, args.details)
    return 0 if rep.found else 1
