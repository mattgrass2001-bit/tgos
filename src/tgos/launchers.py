"""The installed games of the launchers besides Steam, for `tgos games` and the dashboard (KI-70; decisions D-200 and D-201).

tgos.games calls read_all() after it has read Steam's libraries. Everything here reads files of the user who runs it and nothing else: no
program is started, no launcher is asked, nothing is written next to the launchers' files, and nothing is sent. Each reader names the
launcher's source that writes the file. A file that is missing is no problem (the launcher is not installed); a file that is there and cannot
be read is one line in `problems`, never an exception.

  the Epic Games Launcher for Linux   its log of installed games (installations.jsonl)
  Heroic                              its lists for Epic (legendary), GOG, Amazon, ZOOM Platform, Humble, Steam and games added by hand; itch
  legendary, Rare, Faugus Launcher    legendary's installed.json; Faugus's own list of games
  Lutris                              its database pga.db: the games it runs natively or through Wine (not the ones it runs in emulators)
  Bottles                             each bottle, and the programs the player added to it
  GOG                                 what Minigalaxy, GOG's own installers and GOG Galaxy leave in the game's folder
  the itch app                        its database butler.db
  Steam                               shortcuts to programs that are not from Steam ("Add a Non-Steam Game")
  Wine and Proton prefixes            what the Windows launchers in them installed: the Epic Games Launcher, the Riot Client, Battle.net,
                                      Ubisoft Connect, the EA app, GOG, and other programs that entered themselves in Windows's list

A prefix is read when Lutris, Bottles or Faugus Launcher names it, when Heroic names it for a game added by hand or for one that Epic sold and
another launcher installs, when it is Steam's folder for a shortcut, or when it lies in a default place of wine, umu or Faugus. TGOS does not
search the disk for prefixes (D-046's objection to them, answered in D-200). The prefix of a Steam game is not read.
"""
from __future__ import annotations

import contextlib
import json
import os
import re
import struct
import tempfile
import time
from dataclasses import replace
from pathlib import Path

from . import games as G
from .games import Library, OtherApp, VdfError, clean

READ_SECONDS = 1.5                      # for everything in read_all(): the dashboard gives all libraries 3 s (tgos.dashboard.sources)
MAX_DB_BYTES = 64 * 1024 * 1024
MAX_DB_VALUE = 1024 * 1024              # one text or row of a database
MAX_ROWS_TEXT = 16 * 1024 * 1024        # characters in all rows taken from one
MAX_REG_BYTES = 32 * 1024 * 1024        # a real system.reg is 3 to 6 MB
MAX_YAML_BYTES = 256 * 1024
MAX_PREFIXES = 500
MAX_YAML_DEPTH = 64
MAX_NAME = 1000
FIRST_SHORTCUT_ID = 2 ** 31             # Steam gives a shortcut to a program that is not from Steam an id with the highest of 32 bits set

HEROIC = (".config/heroic", ".var/app/com.heroicgameslauncher.hgl/config/heroic")
EPIC_WINDOWS = "AppData/Local/com.epicgames.eglv2"        # below drive_c/users/<user>
EPIC_LINUX = (".local/share/com.epicgames.eglv2", ".var/app/com.epicgames.launcher/data/com.epicgames.eglv2")
LUTRIS_DATA = (".local/share/lutris", ".var/app/net.lutris.Lutris/data/lutris")
LUTRIS_CONFIG = (".config/lutris", ".var/app/net.lutris.Lutris/config/lutris")
BOTTLES = (".var/app/com.usebottles.bottles/data/bottles", ".local/share/bottles")
MINIGALAXY = (".config/minigalaxy", ".var/app/io.github.sharkwouter.Minigalaxy/config/minigalaxy")
GOG_GAMES = "GOG Games"                 # the default folder of Minigalaxy, of GOG's Linux installers, and of GOG's Windows installers on C:
ITCH = (".config/itch", ".var/app/io.itch.itch/config/itch")
FAUGUS = (".config/faugus-launcher", ".local/share/faugus-launcher", ".var/app/io.github.Faugus.faugus-launcher/config/faugus-launcher",
          ".var/app/io.github.Faugus.faugus-launcher/data/faugus-launcher")
PREFIX_FOLDERS = ("Games/umu", "Faugus")   # umu's and Faugus's default folders: one prefix in each folder below them

# Launchers that players install as if they were games (by hand in Lutris, Faugus or Bottles, or from Lutris's scripts): not games.
LAUNCHER_NAMES = frozenset((
    "epicgames", "epicgamesstore", "epicgameslauncher", "battlenet", "blizzardbattlenet", "ea", "eaapp", "eadesktop", "origin", "uplay", "ubisoftconnect",
    "ubisoftgamelauncher", "goggalaxy", "rockstargameslauncher", "rockstarlauncher", "amazongames", "hoyoplay", "riotclient", "itch", "itchio",
    "steam", "steamwindows", "steamwine", "nonsteamlaunchers", "heroic", "heroicgameslauncher", "lutris", "bottles", "faugus", "fauguslauncher",
))


class OutOfTime(Exception):
    pass


class Reader:
    """What the readers share: the home directory, the library they add to, the problems, the prefixes found on the way and the clock."""

    def __init__(self, home: Path, lib: Library, problems: list[str], seconds: float = READ_SECONDS):
        self.home, self.lib, self.problems = home, lib, problems
        self.end = time.monotonic() + seconds
        self.prefixes: dict[str, Path] = {}          # resolved path -> the prefix (the folder that holds drive_c)
        self.claims: list[tuple[OtherApp, str]] = []   # a game that Lutris imported from a Windows launcher, and the key of its prefix
        self.found_in: dict[str, list[OtherApp]] = {}  # the key of a prefix that was read -> the games of the launchers in it
        self.partly: set[str] = set()                # the keys of prefixes with a list that could not be read

    def tick(self) -> None:
        if time.monotonic() > self.end:
            raise OutOfTime

    def problem(self, path, why) -> None:
        self.problems.append(f"{path}: {why}")

    def source(self, path: Path, program: str) -> None:
        if str(path) not in self.lib.other_sources:
            self.lib.other_sources.append(str(path))
        if program not in self.lib.programs:
            self.lib.programs.append(program)

    def add(self, store: str, app_id: str, name: str, through: str, installed: bool = True, **kw) -> None:
        self.tick()
        app_id, name = clean(app_id, 120), clean(name, 120)
        if app_id:
            G._add_other(self.lib, OtherApp(store, app_id, name or app_id, installed, through, **kw), self.problems)

    def add_prefix(self, path) -> str | None:
        """Remember a prefix to read later; its key, or None when there is none at this path."""
        self.tick()
        root = wine_root(path)
        if root is None:
            return None
        key = G._key(root)
        if key in self.prefixes or len(self.prefixes) < MAX_PREFIXES:
            self.prefixes.setdefault(key, root)
        return key

    def claim(self, app: OtherApp, key: str | None) -> None:
        """A game that a program imported from a Windows launcher. The program is not told when that launcher removes the game, so the
        launcher's own list in the prefix decides (settle)."""
        if key is None:
            G._add_other(self.lib, app, self.problems)
        else:
            self.claims.append((app, key))

    def settle(self) -> None:
        """A claimed game that its launcher lists under the same id or name is there already. One that it does not list is gone, unless the
        launcher's list does not say that much: then the program's word counts. That is so when the prefix was not or not wholly read, and
        when the launcher lists a game that no claim names. That one may be the claimed game: Lutris takes its ids for Ubisoft and EA games
        from the stores, which are not the ones in the prefix, and Epic's log has no titles."""
        same = lambda o, app: o.launcher == app.launcher and (o.id == app.id or G.name_key(o.name) == G.name_key(app.name))  # noqa: E731
        for key in dict.fromkeys(key for _, key in self.claims):
            claims, games = [app for app, k in self.claims if k == key], self.found_in.get(key)
            named = {(app.launcher, x) for app in claims for x in (app.id, G.name_key(app.name))}
            unnamed = {o.launcher for o in games or () if not {(o.launcher, o.id), (o.launcher, G.name_key(o.name))} & named
                       and not (o.launcher == "epic" and o.store_title)}
            for app in claims:
                if games is None or not any(same(o, app) for o in games):
                    sure = games is not None and key not in self.partly and app.launcher not in unnamed
                    G._add_other(self.lib, replace(app, fully_installed=False) if sure else app, self.problems)

    def json(self, path: Path):
        """The file's JSON, or None when it is not there (or, with a problem, when it cannot be read)."""
        self.tick()
        try:
            if path.is_file():
                return G.read_json(path)
        except (OSError, VdfError) as exc:
            self.problem(path, exc)
        return None

    def yaml(self, path: Path):
        self.tick()
        try:
            if path.is_file():
                return read_yaml(path)
        except (OSError, VdfError) as exc:
            self.problem(path, exc)
        return None

    def folders(self, path: Path) -> list[Path]:
        """The folders directly below a folder, sorted; empty when it is not there."""
        self.tick()
        try:
            return [path / n for n in sorted(e.name for e in os.scandir(path) if e.is_dir())][:G.MAX_OTHER]
        except (FileNotFoundError, NotADirectoryError, ValueError):       # ValueError: a name that no file can have
            return []
        except OSError as exc:
            self.problem(path, exc.strerror or exc)
            return []


# --------------------------------------------------------------------------------------------------------------
# small helpers
# --------------------------------------------------------------------------------------------------------------
def text(value) -> str:
    """A string (no longer than any name or id), or a whole number as text (ids are written both ways); else ''."""
    if isinstance(value, str):
        return value[:MAX_NAME].strip()
    return str(value) if isinstance(value, int) and not isinstance(value, bool) and abs(value) < 10 ** 18 else ""


def local_path(value) -> Path | None:
    """An absolute path of this system from a launcher's file, else None."""
    return Path(value) if isinstance(value, str) and "\0" not in value and value.startswith("/") else None


def is_dir(path: Path | None) -> bool:
    try:
        return path is not None and path.is_dir()
    except (OSError, ValueError):
        return False


def there(value) -> bool:
    """Is the game's folder still there? A launcher's list that names no absolute path says nothing about it: then True, as the list says."""
    path = local_path(value)
    return path is None or is_dir(path)


def exists(value) -> bool:
    """Is the program there? As there(), for a file."""
    path = value if isinstance(value, Path) else local_path(value)
    try:
        return path is None or path.exists()
    except (OSError, ValueError):
        return False


def dicts(value) -> list[dict]:
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def wine_root(value) -> Path | None:
    """The folder that holds drive_c: the named folder itself, Proton's `pfx` below it, or `prefix` (Lutris's own scripts)."""
    path = value if isinstance(value, Path) else local_path(value)
    if path is None:
        return None
    return next((p for p in (path, path / "pfx", path / "prefix") if is_dir(p / "drive_c")), None)


def prefix_of(exe) -> Path | None:
    """The prefix that a Windows program's Linux path lies in: everything before /drive_c/."""
    head, found, _ = exe.partition("/drive_c/") if isinstance(exe, str) else ("", "", "")
    return wine_root(head) if found else None


def windows_path(root: Path, value) -> Path | None:
    r"""A Windows path inside a prefix as a path of this system: C: is drive_c, another letter is the link dosdevices/<letter>: (as Heroic
    reads them, storeManagers/sideload/scan.ts registryPathToLocal). Windows and Wine do not mind the case of a name; Linux does."""
    m = re.fullmatch(r"([A-Za-z]):[\\/]*(.*)", value.strip().strip('"'), re.S) if isinstance(value, str) else None
    parts = [p for p in re.split(r"[\\/]+", m[2]) if p] if m else []
    if m is None or "\0" in value or ".." in parts:
        return None
    path = root / "drive_c" if m[1].lower() == "c" else root / "dosdevices" / f"{m[1].lower()}:"
    for i, part in enumerate(parts):
        try:
            exact = path / part
            if not exact.exists():
                exact = next((path / e.name for e in os.scandir(path) if e.name.lower() == part.lower()), None)
        except OSError:
            exact = None
        if exact is None:
            return path.joinpath(*parts[i:])                    # not there; nor is anything below it
        path = exact
    return path


def read_yaml(path: Path):
    """A launcher's small YAML file, with every value as text, except true, false and null. PyYAML's usual loaders also make dates and numbers,
    which can fail in many ways and take seconds for a number such as 1:1:1:..., and copy what a merge key ("<<") names, so that a few
    hundred bytes can fill the memory. All of them build nested values with recursion, and the fast C loader ends the whole program when they
    are nested tens of thousands deep, so the depth is counted first, on the parser's events."""
    try:
        import yaml
    except ImportError:
        raise VdfError("PyYAML isn't installed") from None
    raw = G.read_small(path, MAX_YAML_BYTES)
    base = getattr(yaml, "CBaseLoader", yaml.BaseLoader)

    class Loader(base):
        def construct_scalar(self, node):
            value = super().construct_scalar(node)
            return value if node.style else YAML_WORDS.get(value, value)        # a quoted "true" is text

    depth = 0
    try:
        for event in yaml.parse(raw, Loader=base):
            if isinstance(event, (yaml.MappingStartEvent, yaml.SequenceStartEvent)):
                depth += 1
                if depth > MAX_YAML_DEPTH:
                    raise VdfError(f"nested deeper than {MAX_YAML_DEPTH} levels")
            elif isinstance(event, (yaml.MappingEndEvent, yaml.SequenceEndEvent)):
                depth -= 1
        return yaml.load(raw, Loader=Loader)
    except (yaml.YAMLError, ValueError, TypeError, RecursionError, MemoryError) as exc:      # TypeError: a list as a key
        if isinstance(exc, VdfError):
            raise
        raise VdfError(f"not YAML: {G._short(' '.join(str(exc).split()))}") from None


YAML_WORDS = {"": None, "~": None, "null": None, "true": True, "false": False}


def _stamp(path: Path) -> tuple:
    try:
        st = os.lstat(path)
        return st.st_size, st.st_mtime_ns, st.st_ino
    except OSError:
        return ()


@contextlib.contextmanager
def database(path: Path, seconds: float):
    """A copy of a launcher's SQLite database, opened for reading. The launcher may be running, and opening its own file would make SQLite
    write next to it (the -shm file of a database in WAL mode, which itch's is) or take a lock that the launcher waits for. The copy holds
    the -wal or -journal file too, so that changes which the launcher has not yet moved into the database are seen."""
    try:
        import sqlite3
    except ImportError:
        raise VdfError("Python's sqlite3 module isn't installed") from None
    session = os.environ.get("XDG_RUNTIME_DIR", "")               # a copy that is left because this program was killed goes with the login's end
    with tempfile.TemporaryDirectory(prefix="tgos-games-", dir=session if os.access(session, os.W_OK) else None) as tmp:
        copy = Path(tmp) / "copy.db"
        parts = [(path, copy)] + [(path.with_name(path.name + end), Path(tmp) / f"copy.db{end}") for end in ("-journal", "-wal")]
        for attempt in range(5):                               # again when the launcher wrote while it was copied
            before = [_stamp(src) for src, _ in parts]
            try:
                for src, dst in parts:
                    dst.unlink(missing_ok=True)
                    if src == path or _stamp(src):
                        dst.write_bytes(G.read_small(src, MAX_DB_BYTES))
            except VdfError:                                   # a -journal that was there a moment ago is gone when its change is complete
                if attempt == 4 or before == [_stamp(src) for src, _ in parts]:
                    raise
                continue
            if before == [_stamp(src) for src, _ in parts]:
                break
        try:
            con = sqlite3.connect(copy)
            try:
                con.text_factory = lambda b: b.decode("utf-8", "replace")
                con.row_factory = sqlite3.Row
                con.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, MAX_DB_VALUE)
                con.execute("PRAGMA trusted_schema=OFF")
                stop = time.monotonic() + seconds              # a view in a made-up file could count forever
                con.set_progress_handler(lambda: time.monotonic() > stop, 10000)
                yield con
            finally:
                con.close()
        except sqlite3.Error as exc:
            raise VdfError(f"not a readable database: {G._short(str(exc))}") from None


def real_table(con, name: str) -> bool:
    """Is it a table, as the launchers make it? A view with that name can hold a query that never ends and fills the disk with its own
    temporary files."""
    row = con.execute("SELECT substr(sql, 1, 100) AS sql FROM sqlite_master WHERE name = ?", (name,)).fetchone()
    return row is not None and re.match(r"\s*CREATE\s+TABLE\b", text(row["sql"]), re.I) is not None


def table(r: Reader, con, query: str) -> list[dict]:
    """The rows of a query, at most MAX_OTHER, with a look at the clock at each."""
    rows, size = [], 0
    for row in con.execute(query):
        r.tick()
        rows.append(dict(row))
        size += sum(len(v) for v in rows[-1].values() if isinstance(v, (str, bytes)))
        if size > MAX_ROWS_TEXT:
            raise VdfError("too much text for a list of games")
        if len(rows) >= G.MAX_OTHER:
            break
    return rows


# --------------------------------------------------------------------------------------------------------------
# the Epic Games Launcher for Linux
# --------------------------------------------------------------------------------------------------------------
def read_epic_linux(r: Reader) -> None:
    """Epic's own launcher for Linux (tgos.games.read_epic_log; the Windows one in a prefix is read by read_prefix)."""
    for rel in EPIC_LINUX:
        r.tick()
        if is_dir(r.home / rel):
            read_epic_log(r, r.home / rel, "epic-linux")


def read_epic_log(r: Reader, folder: Path, program: str, local=None) -> None:
    before = len(r.lib.other_sources)
    G.read_epic_log(folder, r.lib, r.problems, program, local, r.tick)
    if len(r.lib.other_sources) > before:
        r.source(folder / G.EPIC_LOG, program)


# --------------------------------------------------------------------------------------------------------------
# legendary's list (Epic games of Heroic, legendary, Rare and Faugus) and Heroic's other stores
# --------------------------------------------------------------------------------------------------------------
def read_legendary_lists(r: Reader) -> None:
    for rel, program in G.LEGENDARY_FILES:
        r.tick()
        before = len(r.lib.other_sources)
        G.read_legendary(r.home / rel, r.lib, r.problems, program, r.tick)
        if len(r.lib.other_sources) > before and program not in r.lib.programs:
            r.lib.programs.append(program)


# Heroic's stores that keep {"installed": [{"appName", "install_path", "is_dlc", ...}]} (src/backend/storeManagers/<store>/electronStores.ts) and
# their titles in store_cache/<cache>_library.json, {"games": [{"app_name", "title", ...}]}.
HEROIC_STORES = (("gog", "gog_store/installed.json", "gog"), ("zoom", "zoom_store/installed.json", "zoom"),
                 ("humble", "humble_bundle_installed/config.json", "humble_bundle"), ("steam", "steam_store/installed.json", "steam"))


def read_heroic(r: Reader) -> None:
    for rel in HEROIC:
        base = r.home / rel
        if not is_dir(base):
            continue
        for store, installed, cache in HEROIC_STORES:
            data = r.json(base / installed)
            if data is None:
                continue
            r.source(base / installed, "heroic")
            games = [g for g in dicts(data.get("installed") if isinstance(data, dict) else None) if g.get("is_dlc") is not True]
            library = r.json(base / f"store_cache/{cache}_library.json") if games else None
            titles = {text(g.get("app_name")): text(g.get("title")) for g in dicts(library.get("games") if isinstance(library, dict) else None)}
            for g in games:
                app, where = text(g.get("appName")), g.get("install_path")
                folder = local_path(where)
                r.add(store, app, titles.get(app) or (folder.name if folder else ""), "heroic", there(where))
        data = r.json(base / "nile_config/nile/installed.json")          # Amazon Games: [{"id", "version", "path", "size"}]
        if data is not None:
            r.source(base / "nile_config/nile/installed.json", "heroic")
            library = r.json(base / "nile_config/nile/library.json")
            titles = {text(p.get("id")): text(p.get("title")) for p in (g.get("product") for g in dicts(library)) if isinstance(p, dict)}
            for g in dicts(data):
                folder = local_path(g.get("path"))
                r.add("amazon", text(g.get("id")), titles.get(text(g.get("id"))) or (folder.name if folder else ""), "heroic", there(g.get("path")),
                      store_title=bool(titles.get(text(g.get("id")))))
        data = r.json(base / "sideload_apps/library.json")               # games added by hand, and the Windows launchers of Heroic's presets
        if data is not None:
            r.source(base / "sideload_apps/library.json", "heroic")
            for g in dicts(data.get("games") if isinstance(data, dict) else None):
                app, name, install = text(g.get("app_name")), text(g.get("title")), g.get("install") if isinstance(g.get("install"), dict) else {}
                if not app or install.get("platform") == "Browser" or g.get("is_installed") is False:
                    continue
                exe, folder = install.get("executable"), g.get("folder_name")
                key = heroic_prefix(r, base, app) or r.add_prefix(prefix_of(exe))        # a preset's prefix holds the games of its launcher
                store = HEROIC_PRESETS.get(text(g.get("sourcePresetId")))
                if not name or is_launcher(name):
                    continue
                if store and text(g.get("storeGameId")):                 # Heroic found it in the prefix of that launcher, and does not look again by itself
                    r.claim(OtherApp(store, clean(text(g["storeGameId"]), 120), clean(name, 120), exists(exe) and there(folder), "heroic"), key)
                else:
                    r.add("heroic", app, name, "heroic", exists(exe or None) and there(folder or None))
        data = r.json(base / "legendaryConfig/legendary/third-party-installed.json")      # Epic games that the EA app or Ubisoft Connect installs
        if isinstance(data, list):
            r.source(base / "legendaryConfig/legendary/third-party-installed.json", "heroic")
            for pair in data[:G.MAX_OTHER]:
                app = text(pair[0]) if isinstance(pair, list) and pair else ""
                if app:
                    meta = r.json(base / "legendaryConfig/legendary/metadata" / f"{app}.json") if PLAIN_NAME.fullmatch(app) else None
                    meta = meta if isinstance(meta, dict) else {}
                    space = meta["metadata"].get("namespace") if isinstance(meta.get("metadata"), dict) else None
                    heroic_prefix(r, base, app)
                    r.add("epic", app, text(meta.get("app_title")), "heroic", namespace=clean(text(space), 120), store_title=bool(text(meta.get("app_title"))))
        read_itch_database(r, base / "itchio_config/butler.db", "heroic")


HEROIC_PRESETS = {"ubisoft-connect": "ubisoft", "ea-app": "ea", "battlenet": "battlenet"}      # Heroic's sourcePresetId -> the store
PLAIN_NAME = re.compile(r"[A-Za-z0-9._-]{1,100}")


def heroic_prefix(r: Reader, base: Path, app: str) -> str | None:
    """The key of the prefix that Heroic's settings of one game name (GamesConfig/<app>.json: {"<app>": {"winePrefix": ...}})."""
    config = r.json(base / "GamesConfig" / f"{app}.json") if PLAIN_NAME.fullmatch(app) else None
    config = config.get(app) if isinstance(config, dict) else None
    return r.add_prefix(config.get("winePrefix") if isinstance(config, dict) else None)


def is_launcher(name: str) -> bool:
    return G.name_key(name) in LAUNCHER_NAMES


# --------------------------------------------------------------------------------------------------------------
# Lutris
# --------------------------------------------------------------------------------------------------------------
# lutris/services/*.py `id`: the store that a game was imported from. Only the stores whose ids another reader here also gives.
LUTRIS_STORES = {"egs": "epic", "gog": "gog", "battlenet": "battlenet", "ea_app": "ea", "ubisoft": "ubisoft", "amazon": "amazon", "itchio": "itch",
                 "humblebundle": "humble", "zoomplatform": "zoom", "steamwindows": "steam"}
# For these Lutris starts the store's Windows launcher in the prefix where that is installed, and `directory` is the launcher's folder.
LUTRIS_IN_LAUNCHER = ("epic", "battlenet", "ea", "ubisoft")


def read_lutris(r: Reader) -> None:
    """Lutris keeps every game, installed or not, in the table `games` of pga.db (lutris/database/schema.py), and a game's settings in
    games/<configpath>.yml below its config folder (or, when that does not exist, its data folder). Games of the runner "steam" are Steam's own, which
    are read from Steam; games of emulators have no anti-cheat and are left out."""
    for data, config in zip(LUTRIS_DATA, LUTRIS_CONFIG):
        path = r.home / data / "pga.db"
        r.tick()
        try:
            if not path.is_file():
                continue
            with database(path, max(0.1, r.end - time.monotonic())) as con:
                cols = {row["name"] for row in con.execute("PRAGMA table_info(games)")} if real_table(con, "games") else set()
                if not {"name", "installed"} <= cols:
                    raise VdfError("no table of games")
                want = [c for c in ("id", "name", "slug", "installer_slug", "runner", "directory", "executable", "configpath", "service", "service_id") if c in cols]
                rows = table(r, con, "SELECT " + ", ".join(f"substr({c}, 1, {MAX_NAME * 4}) AS {c}" for c in want) + " FROM games WHERE installed = 1")
        except (OSError, VdfError) as exc:
            r.problem(path, exc)
            continue
        r.source(path, "lutris")
        for row in rows:
            runner, service = text(row.get("runner")), text(row.get("service"))
            if runner not in ("wine", "linux", "flatpak") or service == "steam":
                continue
            name, where, game, conf = text(row.get("name")), row.get("directory") or None, {}, text(row.get("configpath"))
            if conf and "/" not in conf and "\0" not in conf:
                for folder in (r.home / config / "games", r.home / data / "games"):
                    y = r.yaml(folder / f"{conf}.yml")
                    if isinstance(y, dict):
                        game = y["game"] if isinstance(y.get("game"), dict) else {}
                        break
            exe = game.get("exe") or row.get("executable") or None
            keys = [k for k in map(r.add_prefix, (game.get("prefix"), prefix_of(exe), where)) if k] if runner == "wine" else []
            if not name or is_launcher(name) or is_launcher(text(row.get("slug"))):
                continue
            store, sid = LUTRIS_STORES.get(service, ""), text(row.get("service_id"))
            if store in LUTRIS_IN_LAUNCHER and sid:
                r.claim(OtherApp(store, clean(sid, 120), clean(name, 120), there(where), "lutris", store_title=True), keys[0] if keys else None)
            elif store and sid:
                r.add(store, sid, name, "lutris", there(where) and exists(exe), store_title=store == "amazon")
            else:
                r.add("lutris", text(row.get("slug")) or f"game {text(row.get('id'))}", name, "lutris", there(where) and exists(exe))


# --------------------------------------------------------------------------------------------------------------
# Bottles
# --------------------------------------------------------------------------------------------------------------
def read_bottles(r: Reader) -> None:
    """bottles/<name>/bottle.yml describes a bottle, whose folder is the Wine prefix; `External_Programs` holds the programs the player added
    (bottles/backend/managers/manager.py). A bottle in another folder leaves a placeholder.yml with its `Path`, and data.yml can name another
    folder for all of them. umu/games/<id>/game.yml is a game of its own prefix (backend/umu/models.py)."""
    for rel in BOTTLES:
        base = r.home / rel
        if not is_dir(base):
            continue
        r.source(base, "bottles")
        data = r.yaml(base / "data.yml")
        custom = local_path(data.get("custom_bottles_path")) if isinstance(data, dict) else None
        for folder in [f for b in (base / "bottles", custom) if b is not None for f in r.folders(b)]:
            other = r.yaml(folder / "placeholder.yml")
            if isinstance(other, dict) and local_path(other.get("Path")):
                folder = local_path(other["Path"])
            bottle = r.yaml(folder / "bottle.yml")
            if isinstance(bottle, dict) and bottle.get("Custom_Path") is True and is_dir(local_path(bottle.get("Path"))) and local_path(bottle["Path"]) != folder:
                folder = local_path(bottle["Path"])                     # a bottle that was moved
                bottle = r.yaml(folder / "bottle.yml") or bottle
            r.add_prefix(folder)
            programs = bottle.get("External_Programs") if isinstance(bottle, dict) else None
            for p in programs.values() if isinstance(programs, dict) else ():
                if isinstance(p, dict) and not p.get("removed"):
                    added_program(r, "bottles", p.get("path"), text(p.get("name")), wine_root(folder))
        for folder in r.folders(base / "umu/games"):
            game = r.yaml(folder / "game.yml")
            if isinstance(game, dict):
                where = game["prefix"].get("path") if isinstance(game.get("prefix"), dict) else None
                if isinstance(where, str) and "\0" not in where:
                    r.add_prefix(base / "umu" / where)                  # prefixes/<id>, or an absolute path, which wins here
                added_program(r, "bottles", game.get("executable"), text(game.get("name")), None)


def added_program(r: Reader, program: str, exe, name: str, root: Path | None) -> None:
    """A program the player added by hand. It may be a game or a text editor: it counts only when its name is a listed game's (quiet), and
    only while the program is there."""
    if name and exists(local_path(exe) or (windows_path(root, exe) if root else None)):
        r.add(program, name, name, program, quiet=True)


# --------------------------------------------------------------------------------------------------------------
# GOG: Minigalaxy, GOG's installers, GOG Galaxy
# --------------------------------------------------------------------------------------------------------------
GOG_INFO = re.compile(r"goggame-(\d{1,12})\.info", re.I | re.ASCII)


def gog_game(folder: Path, tick) -> tuple[str, str] | None:
    """(GOG's id, name) of the game in a folder. GOG puts goggame-<id>.info (JSON: gameId, rootGameId, name, playTasks) next to a Windows
    game, one more for each DLC, and its Linux installers write `gameinfo` (lines: name, version, version, language, id), which Minigalaxy
    writes too (minigalaxy/game.py, launcher.py; Heroic's storeManagers/gog/library.ts reads the .info file)."""
    try:
        names = sorted(e.name for e in os.scandir(folder) if GOG_INFO.fullmatch(e.name) or e.name == "gameinfo")
    except (OSError, ValueError):
        return None
    for name in names[:200]:
        tick()
        try:
            if name == "gameinfo":
                lines = [x.strip() for x in G.read_small(folder / name).decode("utf-8", "replace").splitlines()]
                return (lines[4] if len(lines) > 4 and lines[4].isdigit() else "", lines[0]) if lines and lines[0] else None
            info = G.read_json(folder / name)
        except VdfError:
            continue
        if isinstance(info, dict) and info.get("playTasks") and text(info.get("rootGameId")) in ("", text(info.get("gameId"))):
            return text(info.get("gameId")) or GOG_INFO.fullmatch(name)[1], text(info.get("name"))
    return None


def add_gog(r: Reader, folder: Path, through: str) -> bool:
    found = gog_game(folder, r.tick)
    if found is None:
        return False
    game_id, name = found
    if game_id:
        r.add("gog", game_id, name or folder.name, through)
    else:
        r.add(through, name, name, through)
    return True


def read_gog_folders(r: Reader) -> None:
    folders = [r.home / GOG_GAMES]
    for rel in MINIGALAXY:
        config = r.json(r.home / rel / "config.json")
        if isinstance(config, dict):
            r.source(r.home / rel / "config.json", "gog-folder")
            if local_path(config.get("install_dir")):
                folders.append(local_path(config["install_dir"]))
    for folder in dict.fromkeys(folders):
        for game in r.folders(folder):
            if add_gog(r, game, "gog-folder"):
                r.source(folder, "gog-folder")


# --------------------------------------------------------------------------------------------------------------
# the itch app
# --------------------------------------------------------------------------------------------------------------
def read_itch_database(r: Reader, path: Path, program: str) -> None:
    """butler, itch's own downloader, keeps one row per installed game in `caves`, and what itch.io says about the game in `games`
    (butler/database/models/cave.go and install_location.go, go-itchio's Game; the library hades writes the names with underscores)."""
    r.tick()
    try:
        if not path.is_file():
            return
        with database(path, max(0.1, r.end - time.monotonic())) as con:
            if not all(real_table(con, t) for t in ("caves", "games", "install_locations")):
                raise VdfError("no tables of games")
            cols = {"game_id": "c.game_id", "title": "g.title", "classification": "g.classification", "custom": "c.custom_install_folder",
                    "folder": "c.install_folder_name", "location": "l.path"}
            rows = table(r, con, "SELECT " + ", ".join(f"substr({c}, 1, {MAX_NAME * 4}) AS {n}" for n, c in cols.items()) + " FROM caves c LEFT JOIN games g "
                         "ON g.id = c.game_id LEFT JOIN install_locations l ON l.id = c.install_location_id")
    except (OSError, VdfError) as exc:
        r.problem(path, exc)
        return
    r.source(path, program)
    for row in rows:
        if text(row["classification"]) not in ("", "game"):
            continue                                            # a tool, assets, a soundtrack, a book ...
        where = row["custom"] or (f"{row['location']}/{row['folder']}" if row["location"] and row["folder"] else None)
        r.add("itch", text(row["game_id"]), text(row["title"]), program, there(where))


def read_itch(r: Reader) -> None:
    for rel in ITCH:
        read_itch_database(r, r.home / rel / "db/butler.db", "itch")


# --------------------------------------------------------------------------------------------------------------
# Faugus Launcher
# --------------------------------------------------------------------------------------------------------------
def read_faugus(r: Reader) -> None:
    """games.json is a list of {gameid, title, path, prefix, runner, epic_app, gog_app, bnet_app, steam_app, ...} (faugus/utils.py). The data
    folder is where it is now, the config folder where it was."""
    for rel in FAUGUS:
        path = r.home / rel / "games.json"
        data = r.json(path)
        if data is None:
            continue
        r.source(path, "faugus")
        for g in dicts(data):
            r.add_prefix(g.get("prefix"))
            name, exe = text(g.get("title")), g.get("path")
            if not name or is_launcher(name):
                continue
            store, app = next(((s, text(g.get(k))) for s, k in (("epic", "epic_app"), ("gog", "gog_app"), ("steam", "steam_app"), ("battlenet", "bnet_app"))
                               if text(g.get(k))), ("faugus", text(g.get("gameid")) or name))
            r.add(store, app, name, "faugus", exists(exe))


# --------------------------------------------------------------------------------------------------------------
# Steam's shortcuts to programs that are not from Steam
# --------------------------------------------------------------------------------------------------------------
def parse_binary_vdf(data: bytes) -> dict:
    """Valve's binary KeyValues, as Steam writes shortcuts.vdf: a type byte, a name that ends with a zero byte, and the value."""
    top: dict = {}
    stack, i, n = [top], 0, len(data)

    def zero_ended(i: int) -> tuple[str, int]:
        j = data.find(b"\0", i)
        if j == -1:
            raise VdfError("unterminated string")
        return data[i:j].decode("utf-8", "replace"), j + 1

    while i < n:
        kind, i = data[i], i + 1
        if kind == 8:                                           # the end of a map; the last one ends the file
            stack.pop()
            if not stack:
                return top
            continue
        name, i = zero_ended(i)
        if kind == 0:
            child: dict = {}
            stack[-1][name] = child
            stack.append(child)
            if len(stack) > G.MAX_VDF_DEPTH:
                raise VdfError(f"nested deeper than {G.MAX_VDF_DEPTH} levels")
        elif kind == 1:
            stack[-1][name], i = zero_ended(i)
        elif kind in (2, 3, 4, 6, 7, 10):                       # numbers of 4 or 8 bytes; only whole ones are used
            size = 8 if kind in (7, 10) else 4
            if i + size > n:
                raise VdfError("ends inside a number")
            stack[-1][name] = struct.unpack("<Q" if size == 8 else "<I", data[i:i + size])[0]
            i += size
        else:
            raise VdfError(f"unknown value type {kind}")
    raise VdfError("ends inside a map")


# A shortcut that streams the game from another PC or from the web: the game is not installed here.
STREAMED = re.compile(r"https?://|geforcenow|geforce now|moonlight|greenlight|chiaki|steamlink|xbox\.com|boosteroid", re.I)


def read_steam_shortcuts(r: Reader, roots: list[Path]) -> None:
    for root in roots:
        for user in r.folders(root / "userdata"):
            path = user / "config/shortcuts.vdf"
            try:
                if not path.is_file():
                    continue
                shortcuts = G.get_ci(parse_binary_vdf(G.read_small(path)), "shortcuts")
            except (OSError, VdfError) as exc:
                r.problem(path, exc)
                continue
            r.source(path, "steam-shortcut")
            for s in shortcuts.values() if isinstance(shortcuts, dict) else ():
                name, exe, options = (text(G.get_ci(s, k)) if isinstance(s, dict) else "" for k in ("AppName", "Exe", "LaunchOptions"))
                if name and not is_launcher(name) and not STREAMED.search(f"{exe} {options}"):
                    added_program(r, "steam-shortcut", exe.strip('"'), name, None)


def add_steam_prefixes(r: Reader, folders: list[Path]) -> None:
    """compatdata/<id> is the prefix of a Steam game (known already) or, with an id from 2^31 on, of a shortcut; NonSteamLaunchers gives its
    launchers folders with names. A prefix of a Steam game is not read."""
    for folder in folders:
        apps = G.steamapps_dir(folder)
        for p in r.folders(apps / "compatdata") if apps else ():
            appid = G.number(p.name)
            if appid is None or appid >= FIRST_SHORTCUT_ID:
                r.add_prefix(p)


# --------------------------------------------------------------------------------------------------------------
# inside a Wine or Proton prefix
# --------------------------------------------------------------------------------------------------------------
REG_KEYS = (rb"\\ubisoft\\launcher\\installs\\", rb"\\microsoft\\windows\\currentversion\\uninstall\\")
REG_SECTION = re.compile(rb"\[Software\\\\(?:Wow6432Node\\\\)?(Ubisoft\\\\Launcher\\\\Installs|Microsoft\\\\Windows\\\\CurrentVersion\\\\Uninstall)"
                         rb"\\\\((?:[^\n\\\]]|\\[^\n\\]){1,300})\][^\n]*\n", re.I)
REG_VALUE = re.compile(r'^"((?:\\.|[^"\\])+)"=(?:str\(\d\):)?"((?:\\.|[^"\\])*)"\s*$', re.M)
REG_ESCAPE = re.compile(r"\\(?:x([0-9a-fA-F]{1,4})|(.))", re.S)
MAX_SECTIONS = 5000
MAX_SECTION_BYTES = 64 * 1024
EA_NOT_GAMES = re.compile(r"\bea app\b|\borigin\b|visual c|directx|redistributable|touchup|cleanup|error reporter", re.I)


def reg_text(value: str) -> str:
    r"""Wine writes a backslash and a quote with a backslash before them, and other characters than ASCII as \x and up to four hex digits, a
    character beyond U+FFFF (an emoji) as two of them."""
    value = REG_ESCAPE.sub(lambda m: chr(int(m[1], 16)) if m[1] else {"n": "\n", "r": "\r", "t": "\t", "0": ""}.get(m[2], m[2]), value)
    return value.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")


def reg_sections(data: bytes):
    """The heads of the sections that registry() reads (and None between them, for a look at the clock), as matches of REG_SECTION. Looking for the words first is four times as fast as the
    pattern on the whole file, and a player can have a hundred prefixes."""
    low = data.lower()
    for key in REG_KEYS:
        at = low.find(key)
        while at != -1:
            start = low.rfind(b"\n", max(0, at - 64), at) + 1            # the words stand at most 21 bytes behind the start of the line
            m = REG_SECTION.match(data, start) if start or at <= 64 else None
            yield m
            at = low.find(key, max(at + 1, m.end() if m else 0))


def registry(root: Path, r: Reader) -> list[tuple[str, str, dict[str, str]]]:
    """[("installs" | "uninstall", key name, {value name in lower case: text})]: the games of Ubisoft Connect, and Windows's list of installed
    programs, from the prefix's system.reg and user.reg. The files are 3 to 6 MB, so only these sections are taken apart."""
    out = []
    for name in ("system.reg", "user.reg"):
        path = root / name
        r.tick()
        try:
            if not path.is_file():
                continue
            data = G.read_small(path, MAX_REG_BYTES)
        except (OSError, VdfError) as exc:
            r.problem(path, exc)
            continue
        for m in reg_sections(data):
            r.tick()
            if m is None:
                continue
            last = m.end() + MAX_SECTION_BYTES
            end = data.find(b"\n[", m.end() - 1, last)
            body = data[m.end():end if end != -1 else last].decode("utf-8", "replace").replace("\r", "")
            out.append(("installs" if m[1].lower().startswith(b"ubisoft") else "uninstall", reg_text(m[2].decode("utf-8", "replace")),
                        {reg_text(k).lower(): reg_text(v) for k, v in REG_VALUE.findall(body)}))
            if len(out) >= MAX_SECTIONS:
                return out
    return out


def read_prefix(r: Reader, root: Path) -> None:
    """What the Windows launchers in one prefix installed. Epic's and Riot's own files are the ones that tgos.games reads on Windows; the others are
    found as Heroic finds them (src/backend/storeManagers/sideload/scan.ts): Ubisoft Connect enters each game's folder under
    Launcher\\Installs\\<id>, and Battle.net, the EA app and GOG enter their games in Windows's list of installed programs."""
    all_games, r.lib, before = r.lib, Library(), len(r.problems)
    try:
        read_prefix_lists(r, root)
    finally:
        if len(r.problems) > before:
            r.partly.add(G._key(root))
        here, r.lib = r.lib, all_games
        r.lib.other_sources += [p for p in here.other_sources if p not in r.lib.other_sources]
        r.lib.programs += [p for p in here.programs if p not in r.lib.programs]
        for app in here.others:
            G._add_other(r.lib, app, r.problems)
            if not app.quiet and app.through not in here.programs:         # known from the registry or a game's folder
                r.source(root, app.through)
    r.found_in[G._key(root)] = here.others


def read_prefix_lists(r: Reader, root: Path) -> None:
    program_data = root / "drive_c/ProgramData"
    for folder, program, read in ((program_data / "Epic/EpicGamesLauncher/Data/Manifests", "epic-wine", G.read_epic_manifests),
                                  (program_data / "Riot Games/Metadata", "riot-wine", G.read_riot_metadata)):
        r.tick()
        if is_dir(folder):
            r.source(folder, program)
            read(folder, r.lib, r.problems, program, lambda value: windows_path(root, value), r.tick)
    for person in r.folders(root / "drive_c/users"):            # where the Epic Games Launcher keeps its list now
        if is_dir(person / EPIC_WINDOWS):
            read_epic_log(r, person / EPIC_WINDOWS, "epic-wine", lambda value: windows_path(root, value))
    entries = registry(root, r)
    ubisoft = {}
    for kind, key, values in entries:
        r.tick()
        folder = windows_path(root, values.get("installdir" if kind == "installs" else "installlocation"))
        if kind == "installs":
            if is_dir(folder):
                ubisoft[key] = folder.name
            continue
        name = " ".join(values.get("displayname", "").split())
        if not name or (folder is not None and not is_dir(folder)):
            continue                                            # Windows's list keeps no game whose folder is gone
        uninstall = values.get("uninstallstring", "")
        if key.lower().startswith("uplay install "):
            ubisoft[key[len("uplay install "):]] = name
        elif "blizzard uninstaller.exe" in uninstall.lower():
            uid = re.search(r"--uid=([^\s\"]+)", uninstall)
            if uid and uid[1].lower() != "battle.net":
                r.add("battlenet", uid[1], name, "battlenet-wine", store_title=True)
        elif folder is not None and add_gog(r, folder, "gog-wine"):
            pass
        elif "electronic arts" in values.get("publisher", "").lower():
            if folder is not None and not EA_NOT_GAMES.search(name) and "ea desktop" not in str(folder).lower():
                r.add("ea", name, name, "ea-wine", store_title=True)
        elif not is_launcher(name):
            r.add("windows", name, name, "windows-program", quiet=True)
    for key, name in ubisoft.items():
        r.add("ubisoft", key, name, "ubisoft-wine")
    for folder in r.folders(root / "drive_c" / GOG_GAMES) + r.folders(root / "drive_c/Program Files (x86)/GOG Galaxy/Games"):
        add_gog(r, folder, "gog-wine")


# --------------------------------------------------------------------------------------------------------------
def read_all(home: Path, steam_roots: list[Path], steam_folders: list[Path], lib: Library, problems: list[str], seconds: float = READ_SECONDS) -> None:
    """Every launcher besides Steam, the quick lists first and the prefixes last. `seconds` is for all of them: what was not reached by then
    is named as a problem, and what was read before counts."""
    r = Reader(home, lib, problems, seconds)

    def guarded(name: str, step, *args) -> None:
        """One launcher's files never cost the player the games of the others."""
        try:
            step(*args)
        except OutOfTime:
            raise
        except Exception as exc:              # noqa: BLE001 - whatever a file can hold that no reader above expects
            problems.append(f"{name}: not fully read: {exc.__class__.__name__}: {G.shown_path(str(exc), home)}")

    steps = [("the Epic Games Launcher", read_epic_linux), ("Heroic, legendary and Rare", read_legendary_lists), ("Heroic", read_heroic),
             ("Lutris", read_lutris), ("Faugus Launcher", read_faugus), ("GOG", read_gog_folders), ("itch", read_itch), ("Bottles", read_bottles),
             ("Steam's shortcuts", lambda r: read_steam_shortcuts(r, steam_roots))]
    for i, (name, step) in enumerate(steps):
        try:
            guarded(name, step, r)
        except OutOfTime:
            left = ", ".join([n for n, _ in steps[i:]] + ["Wine prefixes"])
            problems.append(f"Reading the launchers' lists took longer than {seconds:g} s; not fully read: {left}")
            lib.others_late = True
            r.settle()
            return
    done = 0
    try:
        guarded("Steam's folders of shortcuts", add_steam_prefixes, r, steam_folders)
        r.add_prefix(home / ".wine")
        for rel in PREFIX_FOLDERS:
            for folder in r.folders(home / rel):
                r.add_prefix(folder)
        for root in list(r.prefixes.values()):
            guarded(str(root), read_prefix, r, root)
            done += 1
    except OutOfTime:
        problems.append(f"Reading the launchers' lists took longer than {seconds:g} s; {len(r.prefixes) - done} of {len(r.prefixes)} Wine prefixes weren't read")
        lib.others_late = True
    r.settle()
