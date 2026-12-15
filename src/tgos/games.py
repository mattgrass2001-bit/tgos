"""Which of the games on this PC have a Linux path, and which need Windows? (`tgos games`, the dashboard's Games page)

It reads the Steam libraries of the user who runs it and matches the installed games, by their Steam app id, against TGOS's game list
(data/games/games.yaml, schema tgos-games/1). It reads files only: it runs no program, needs no root and no network, and sends nothing.
Decision D-035.

What it may say comes from the game list's status, never from this PC's measurements (those belong to `tgos status`):

  fully_verified                     "Played on TGOS"        a whole protected match was recorded on TGOS
  platform_requirements_satisfied    "Linux path open"       the publisher turned the anti-cheat's Linux path on, and TGOS meets
                                                             what that path asks for; no whole match recorded (the usual case)
  pending_publisher_authorization    "No Linux path yet"     the anti-cheat could run on Linux, the publisher has not turned it on
  blocked_proprietary_os_dependency  "Needs Windows"         the anti-cheat exists for Windows only
  not_tested                         "Unknown"               the sources disagree; TGOS makes no claim

It never says that a game "works" or "is supported": whether a game lets a player in is decided by its publisher and its anti-cheat's
servers (the dashboard's NOT_A_GAME_DECISION). A game that is not in the list gets no judgement at all.

Only Steam is read so far: the native Steam of Bazzite, and the Flatpak and Snap ones. Other launchers (Epic Games Launcher, Heroic,
Lutris) are not read; `tgos games --all` lists the whole game list for them.
"""
from __future__ import annotations

import json
import os
import re
import stat
import sys
from dataclasses import asdict, dataclass, field
from pathlib import Path

GAMES_SCHEMA = "tgos-games/1"
REPORT_FORMAT = "tgos-games-on-this-pc/1"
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
)
MAX_VDF_BYTES = 4 * 1024 * 1024        # a real libraryfolders.vdf or appmanifest is a few kB
MAX_VDF_DEPTH = 32
MAX_MANIFESTS = 20000                   # per library: more is not a Steam library
MAX_LIBRARIES = 64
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
    "nexon-game-security": "Nexon Game Security", "kss": "Krafton Security Service",
    "netease-game-security": "NetEase Game Security",
}
NOT_A_PROMISE = ("This is no promise that a game lets you play: its publisher and its anti-cheat decide that on their servers. "
                 "TGOS has not recorded a whole match of any game yet.")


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
                raise VdfError(f"key {key!r} has no value")
            if len(stack) == 1:
                raise VdfError("'}' without '{'")
            stack.pop()
    if key is not None:
        raise VdfError(f"key {key!r} has no value")
    if len(stack) != 1:
        raise VdfError("missing '}'")
    return stack[0]


def get_ci(d: dict, key: str, default=None):
    """Steam's keys are not case-sensitive ("LibraryFolders" in old files, "libraryfolders" in new ones)."""
    if key in d:
        return d[key]
    low = key.lower()
    for k, v in d.items():
        if k.lower() == low:
            return v
    return default


def read_vdf(path: Path) -> dict:
    """Parse one Steam file. Refuses links (a manifest is never one) and files too large to be Steam's."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0))
    except OSError as exc:
        raise VdfError(f"cannot open: {exc.strerror or exc}") from None
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            raise VdfError("not a regular file")
        if st.st_size > MAX_VDF_BYTES:
            raise VdfError(f"too large ({st.st_size} bytes)")
        with os.fdopen(fd, "rb", closefd=False) as f:
            data = f.read(MAX_VDF_BYTES + 1)
    finally:
        os.close(fd)
    if len(data) > MAX_VDF_BYTES:
        raise VdfError("too large")
    return parse_vdf(data.decode("utf-8", errors="replace"))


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
class Library:
    roots: list[str] = field(default_factory=list)        # Steam's own folders that were found
    folders: list[str] = field(default_factory=list)      # library folders that were read
    apps: list[SteamApp] = field(default_factory=list)
    tools: int = 0                                         # Proton, the Steam Linux Runtime and the like: not games
    problems: list[str] = field(default_factory=list)


def _key(p: Path) -> str:
    try:
        return str(p.resolve())
    except (OSError, RuntimeError):
        return str(p)


def steam_roots(home: Path) -> list[Path]:
    """Steam's own folders below `home` that have a steamapps folder, each once (~/.steam/steam is usually a link to ~/.local/share/Steam)."""
    out, seen = [], set()
    for rel in STEAM_ROOTS:
        p = home / rel
        try:
            if not (p / "steamapps").is_dir():
                continue
        except OSError:
            continue
        k = _key(p)
        if k not in seen:
            seen.add(k)
            out.append(p)
    return out


def library_folders(root: Path, problems: list[str]) -> list[Path]:
    """The root itself, and every library that its libraryfolders.vdf names (new format: entries with "path"; before 2021: the value
    itself is the path). Steam writes the file to steamapps/ and, since 2021, also to config/; both are read."""
    out = [root]
    for f in (root / "steamapps" / "libraryfolders.vdf", root / "config" / "libraryfolders.vdf"):
        if not f.exists():
            continue
        try:
            data = read_vdf(f)
        except VdfError as exc:
            problems.append(f"{f}: {exc}")
            continue
        top = get_ci(data, "libraryfolders")
        if not isinstance(top, dict):
            problems.append(f"{f}: no 'libraryfolders' section")
            continue
        for k, v in top.items():
            if not k.isdigit():
                continue                          # TimeNextStatsReport, ContentStatsID (old format)
            path = get_ci(v, "path") if isinstance(v, dict) else v
            if isinstance(path, str) and path.startswith("/"):
                out.append(Path(path))
    return out


def read_library(home: Path, roots: list[Path] | None = None) -> Library:
    """Every app with a manifest in every Steam library of this user. A library that cannot be read is listed in `problems`."""
    lib = Library()
    roots = steam_roots(home) if roots is None else roots
    lib.roots = [str(r) for r in roots]
    seen_folders: set[str] = set()
    seen_apps: set[int] = set()
    folders: list[Path] = []
    for r in roots:
        for f in library_folders(r, lib.problems):
            k = _key(f)
            if k not in seen_folders:
                seen_folders.add(k)
                folders.append(f)
    for folder in folders[:MAX_LIBRARIES]:
        apps_dir = folder / "steamapps"
        try:
            names = sorted(e.name for e in os.scandir(apps_dir) if e.name.startswith("appmanifest_") and e.name.endswith(".acf"))
        except FileNotFoundError:
            lib.problems.append(f"{folder}: the library is named by Steam but not there (a disk that is not mounted?)")
            continue
        except OSError as exc:
            lib.problems.append(f"{apps_dir}: {exc.strerror or exc}")
            continue
        lib.folders.append(str(folder))
        if len(names) > MAX_MANIFESTS:
            lib.problems.append(f"{apps_dir}: {len(names)} manifests; only the first {MAX_MANIFESTS} were read")
            names = names[:MAX_MANIFESTS]
        for name in names:
            path = apps_dir / name
            try:
                state = get_ci(read_vdf(path), "AppState")
            except VdfError as exc:
                lib.problems.append(f"{path}: {exc}")
                continue
            if not isinstance(state, dict):
                lib.problems.append(f"{path}: no 'AppState' section")
                continue
            raw_id = get_ci(state, "appid")
            if not isinstance(raw_id, str) or not raw_id.isdigit() or len(raw_id) > 10:
                raw_id = name[len("appmanifest_"):-len(".acf")]
                if not raw_id.isdigit() or len(raw_id) > 10:
                    lib.problems.append(f"{path}: no app id")
                    continue
            appid = int(raw_id)
            if appid in seen_apps:
                continue                          # the same game in two libraries: Steam uses one of them
            seen_apps.add(appid)
            app_name = get_ci(state, "name")
            app_name = app_name.strip() if isinstance(app_name, str) and app_name.strip() else f"Steam app {appid}"
            if TOOL_NAME.match(app_name):
                lib.tools += 1
                continue
            flags = get_ci(state, "StateFlags")
            installed = isinstance(flags, str) and flags.isdigit() and bool(int(flags) & STATE_FULLY_INSTALLED)
            lib.apps.append(SteamApp(appid, app_name, installed, str(folder)))
    if len(folders) > MAX_LIBRARIES:
        lib.problems.append(f"{len(folders)} library folders; only the first {MAX_LIBRARIES} were read")
    return lib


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
            if isinstance(raw, bool) or not isinstance(raw, (int, str)) or not str(raw).isdigit():
                problems.append(f"{e['id']}: {fld} {raw!r} is not a number; left out")
                continue
            lst = by.setdefault(int(raw), [])
            if e not in lst:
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
    return [ANTI_CHEAT_NAMES.get(str(a).lower(), str(a)) for a in ac]


def advice(entry: dict, mode: str | None = None) -> Advice:
    """What a player should know about one listed game. `mode`: this start's mode ('protected', 'general', ...), or None if unknown."""
    status = entry.get("status")
    kind = KIND_BY_STATUS.get(status if isinstance(status, str) else "", "unknown")
    names = anti_cheat_names(entry)
    ac = " and ".join(names) if names else "its anti-cheat"
    profile = entry.get("profile")
    eac_v2 = profile == "eac-linux-v2"
    if kind == "verified":
        text = "A whole match in Protected Gaming Mode was recorded on TGOS."
    elif kind == "open":
        if eac_v2:
            text = (f"The publisher turned on {ac} for Linux, and it checks this PC's security. Play it in Protected Gaming Mode; "
                    "`ujust tgos-status` shows whether this PC meets what it checks.")
        elif profile == "native-linux":
            text = f"The game has a Linux version, with {ac}."
        else:
            text = f"The publisher turned on {ac} for Linux; the game runs through Proton."
    elif kind == "pending":
        text = f"{ac} could run on Linux, but the publisher has not turned it on for this game. Play it on Windows."
    elif kind == "windows":
        text = f"{ac} runs only on Windows; its maker offers no Linux version. Play it on Windows."
    else:
        text = "The sources TGOS read disagree about this game, so TGOS makes no claim."
    if eac_v2 and kind in ("verified", "open") and mode == "general":
        text += " This start is General mode: restart into Protected Gaming Mode first (`ujust tgos-mode protected`)."
    return Advice(kind, HEADLINE[kind], text)


@dataclass
class Match:
    id: str
    title: str
    appid: int
    steam_name: str
    fully_installed: bool
    status: str
    anti_cheat: list[str]
    profile: str | None
    advice: Advice


@dataclass
class Report:
    format: str = REPORT_FORMAT
    game_list: str = ""
    mode: str | None = None
    steam_found: bool = False
    steam_roots: list[str] = field(default_factory=list)
    libraries: list[str] = field(default_factory=list)
    listed: list[Match] = field(default_factory=list)       # installed games that TGOS's list knows
    not_listed: list[str] = field(default_factory=list)     # names of installed games it does not know
    tools: int = 0
    problems: list[str] = field(default_factory=list)
    note: str = NOT_A_PROMISE

    def to_dict(self) -> dict:
        return asdict(self)


def match(lib: Library, entries: list[dict], mode: str | None = None) -> Report:
    by, problems = steam_index(entries)
    rep = Report(mode=mode, steam_found=bool(lib.roots), steam_roots=list(lib.roots), libraries=list(lib.folders), tools=lib.tools,
                 problems=list(lib.problems) + problems)
    for app in lib.apps:
        found = by.get(app.appid)
        if not found:
            rep.not_listed.append(app.name)
            continue
        for e in found:
            status = e.get("status") if isinstance(e.get("status"), str) else "not_tested"
            profile = e.get("profile") if isinstance(e.get("profile"), str) else None
            ac = [str(a) for a in e["anti_cheat"]] if isinstance(e.get("anti_cheat"), list) else []
            rep.listed.append(Match(str(e["id"]), str(e["title"]), app.appid, app.name, app.fully_installed, status, ac, profile,
                                    advice(e, mode)))
    rep.listed.sort(key=lambda m: (ORDER.index(m.advice.kind), m.title.lower()))
    rep.not_listed.sort(key=str.lower)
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
    p.add_argument("--details", action="store_true", help="also print each listed game's blocker text from the game list")
    p.add_argument("--games", help="game list (default: the installed data/games/games.yaml)")
    p.add_argument("--home", help="read the Steam libraries below this home directory (default: $HOME)")


def _print_report(rep: Report, entries: list[dict], show_all: bool, details: bool, out=None) -> None:
    out = out or sys.stdout
    w = lambda s="": print(s, file=out)  # noqa: E731
    blockers = {str(e["id"]): str(e.get("blocker") or "") for e in entries}
    w("Your games and TGOS (from the Steam libraries on this PC; nothing was sent anywhere)")
    if rep.mode == "protected":
        w("This start: Protected Gaming Mode.")
    elif rep.mode == "general":
        w("This start: General mode. Games with Easy Anti-Cheat Linux v2 need Protected Gaming Mode.")
    w()
    if not rep.steam_found:
        w("No Steam library was found for this user. Other launchers (Epic Games Launcher, Heroic, Lutris) are not read yet:")
        w("see the whole list with: tgos games --all")
    else:
        if not rep.listed:
            w("None of your installed Steam games is on TGOS's list of games with an anti-cheat.")
        for kind in ORDER:
            group = [m for m in rep.listed if m.advice.kind == kind]
            if not group:
                continue
            w(f"{HEADLINE[kind]}:")
            for m in group:
                ac = ", ".join(ANTI_CHEAT_NAMES.get(a.lower(), a) for a in m.anti_cheat) or "not named"
                w(f"  {m.title}, anti-cheat: {ac}{'' if m.fully_installed else '  [not fully installed]'}")
                w(f"      {m.advice.text}")
                if details and blockers.get(m.id):
                    w(f"      Why: {blockers[m.id]}")
            w()
        if rep.not_listed:
            w(f"Not on TGOS's list ({len(rep.not_listed)}): TGOS has no information about these.")
            w("  " + "; ".join(rep.not_listed))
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


def cli_main(args) -> int:
    """Exit codes: 0 a Steam library was read; 1 no Steam library was found; 2 the game list could not be read, or run as root."""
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
    rep = match(read_library(home), entries, current_mode())
    rep.game_list = path
    rep.problems.extend(list_problems)
    if args.json:
        d = rep.to_dict()
        if args.all:
            d["all"] = [{"id": str(e["id"]), "title": str(e["title"]), "steam_appid": e.get("steam_appid"),
                         "anti_cheat": anti_cheat_names(e), "advice": asdict(advice(e, rep.mode))} for e in entries]
        print(json.dumps(d, indent=2, ensure_ascii=False))
    else:
        _print_report(rep, entries, args.all, args.details)
    return 0 if rep.steam_found else 1
