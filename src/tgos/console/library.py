"""The games of Steam, Heroic, Lutris and Epic's own launcher with everything a library screen shows: how to start each one, its pictures, when and how long it was played.

`tgos games` asks which games are installed, because their anti-cheats matter. A library screen asks more, and this module answers it with the same readers
and the same rules: it reads the files of the person who runs it and nothing else. No launcher is asked, no program is started, nothing is written next to
their files, nothing is sent and nothing is looked up. A file that cannot be read costs its own games or its own picture, never the list.

  open     an address that the launcher itself has registered with the system (steam://, heroic://, lutris:, com.epicgames.launcher://), made only from an id that has the form the
           launcher gives it. The launcher starts the game, so the game is the launcher's child and never ours (INV-22).
  tall, wide, hero, logo
           pictures that the launcher, or the player, has already put on this PC, read in place. A game without one has "".

Steam's folders carry the number of the player's account. It stays in the paths of pictures and is not given out on its own.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from urllib.parse import quote

from .. import games as G
from .. import launchers as L

SECONDS = 3.0
FLATPAKS = ".var/app"
PLAIN = re.compile(r"[A-Za-z0-9._-]{1,100}")
LARGEST_PICTURE = 20 * 1024 * 1024
MAX_CONFIG_BYTES = 8 * 1024 * 1024      # Steam's localconfig.vdf of an account with many games is several MB, and 7 MB take a second to read
MAX_LIST_BYTES = 32 * 1024 * 1024       # Heroic writes down every game a player owns, about 4 KB each
STEAM_ACCOUNT_BASE = 76561197960265728  # a SteamID64 is this number and the account's number, which names the folder below userdata

# The names that Steam's pictures have had (appcache/librarycache). Since 2024 each lies in a folder of its own version below the game's folder,
# before that directly in it, before 2023 all games' pictures lay side by side with the game's number in front.
STEAM_PICTURES = {"tall": ("library_600x900.jpg", "library_capsule.jpg"), "wide": ("library_header.jpg", "header.jpg", "library_header_image.jpg"),
                  "hero": ("library_hero.jpg",), "logo": ("logo.png",)}
STEAM_OLD = {"tall": "_library_600x900.jpg", "wide": "_header.jpg", "hero": "_library_hero.jpg", "logo": "_logo.png"}
STEAM_OWN = {"tall": "p", "wide": "", "hero": "_hero", "logo": "_logo"}     # a picture the player chose: userdata/<account>/config/grid/<id><end>.<type>

# Heroic's store -> its list of the player's games, the list's name in it, the store's word in heroic://, and the name to show
HEROIC_LISTS = (("store_cache/legendary_library.json", "library", "legendary", "Epic Games"), ("store_cache/gog_library.json", "games", "gog", "GOG"),
                ("store_cache/nile_library.json", "library", "nile", "Amazon Games"), ("store_cache/zoom_library.json", "games", "zoom", "ZOOM Platform"),
                ("sideload_apps/library.json", "games", "sideload", "Heroic"))


@dataclass
class Game:
    id: str                 # the launcher and its own id of the game: "steam:620"
    name: str
    store: str              # what a person calls the place it is from: "Steam", "Epic Games", "GOG", "Lutris"
    open: str
    last: int = 0           # seconds since 1970; 0: never played, or not known
    minutes: int = 0
    size: int = 0           # bytes; 0: not known
    tall: str = ""
    wide: str = ""
    hero: str = ""
    logo: str = ""
    flatpak: bool = False   # the launcher it belongs to is the one from Flathub, whose files lie in a folder of their own


class Reading:
    """One launcher's turn. Called at every file and every game, it ends the turn when the time is over; `missed` says why games may be missing from what was read."""

    def __init__(self, seconds: float = 60.0):
        self.end, self.missed = time.monotonic() + seconds, []

    def __call__(self) -> None:
        if time.monotonic() > self.end:
            raise L.OutOfTime


def picture(path: Path) -> str:
    """The file's address, or "" when it is not a file that a screen should load."""
    try:
        return path.resolve(strict=True).as_uri() if path.is_file() and 0 < path.stat().st_size <= LARGEST_PICTURE else ""
    except (OSError, ValueError, RuntimeError):
        return ""


def first(paths) -> str:
    return next(filter(None, map(picture, paths)), "")


def when(value) -> int:
    """Seconds since 1970, 0 for never. A time that is still to come is a wrong clock and counts as never."""
    try:
        seconds = datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() if isinstance(value, str) and not value.isdigit() else float(value or 0)
        return int(seconds) if 0 < seconds < time.time() + 86400 else 0
    except (ValueError, TypeError, OverflowError, AttributeError, OSError):
        return 0


def count(value) -> int:
    """A whole number that is not negative and not absurd; else 0."""
    try:
        number = float(value)
        return int(number) if 0 < number < 2 ** 50 else 0
    except (ValueError, TypeError, OverflowError):
        return 0


def read_json(path: Path, missed: list | None = None):
    """None when there is no such file, or it can't be read; MISSED hears of the second."""
    try:
        return json.loads(G.read_small(path, MAX_LIST_BYTES).decode("utf-8-sig", "replace"))
    except (OSError, G.VdfError, ValueError, RecursionError) as e:
        if missed is not None and path.exists():
            missed.append(f"{path.name}: {e}")
        return None


def read_vdf(path: Path, limit: int = G.MAX_VDF_BYTES) -> dict:
    try:
        return G.parse_vdf(G.read_small(path, limit).decode("utf-8", "replace"))
    except (OSError, G.VdfError):
        return {}


def below(tree, *names) -> dict:
    """The section at a path of names in one of Steam's files, whatever their case; {} when it is not there."""
    for name in names:
        tree = G.get_ci(tree, name) if isinstance(tree, dict) else None
    return tree if isinstance(tree, dict) else {}


# --------------------------------------------------------------------------------------------------------------
# Steam
# --------------------------------------------------------------------------------------------------------------
def steam_account(root: Path) -> Path | None:
    """The folder of the account that signed in last (config/loginusers.vdf), or the only one there is."""
    try:
        folders = {p.name: p for p in (root / "userdata").iterdir() if p.name.isascii() and p.name.isdigit() and p.name != "0"}
    except OSError:
        return None
    users = below(read_vdf(root / "config/loginusers.vdf"), "users")
    for number, user in users.items():
        if isinstance(user, dict) and G.get_ci(user, "MostRecent") == "1" and number.isascii() and number.isdigit() and len(number) <= 20:
            return folders.get(str(int(number) - STEAM_ACCOUNT_BASE))
    return next(iter(folders.values())) if len(folders) == 1 else None


def steam_pictures(cache: Path, account: Path | None, appid: int) -> dict[str, str]:
    grid, folder, found = account / "config/grid" if account else None, cache / str(appid), {}
    try:
        versions = sorted((p for p in folder.iterdir() if p.is_dir()), key=lambda p: p.stat().st_mtime, reverse=True)[:20]
    except OSError:
        versions = []
    for kind, names in STEAM_PICTURES.items():
        own = [grid / f"{appid}{STEAM_OWN[kind]}.{end}" for end in ("png", "jpg", "jpeg", "webp")] if grid else []
        found[kind] = first(own + [folder / n for n in names] + [v / n for v in versions for n in names] + [cache / f"{appid}{STEAM_OLD[kind]}"])
    return found


def steam(home: Path, tick: Reading):
    seen_apps: set[int] = set()
    for root in G.steam_roots(home):
        account = steam_account(root)
        played = below(read_vdf(account / "config/localconfig.vdf", MAX_CONFIG_BYTES), "UserLocalConfigStore", "Software", "Valve", "Steam", "apps") if account else {}
        seen: set[Path] = set()                      # a drive can stand in both of Steam's lists, and behind a link
        for folder in G.library_folders(root, tick.missed, home)[:G.MAX_LIBRARIES]:
            apps = G.steamapps_dir(folder)
            if not apps:
                if G._key(folder) != G._key(root) or G.why_not_there(folder):    # a new Steam has no steamapps folder of its own before its first game
                    tick.missed.append("a folder with games is not there")       # a drive that isn't plugged in, or not yet
                continue
            if (real := apps.resolve()) in seen:
                continue
            seen.add(real)
            for file in sorted(apps.glob("appmanifest_*.acf"))[:G.MAX_MANIFESTS]:
                tick()
                if not (state := below(read_vdf(file), "AppState")):
                    tick.missed.append(f"{file.name} can't be read")
                appid, name, flags = G.number(G.get_ci(state, "appid")), G.get_ci(state, "name"), G.number(G.get_ci(state, "StateFlags"))
                if not appid or appid in seen_apps or not isinstance(name, str) or G.TOOL_NAME.match(name) or not (flags or 0) & G.STATE_FULLY_INSTALLED:
                    continue
                seen_apps.add(appid)
                mine = below(played, str(appid))
                yield Game(f"steam:{appid}", name, "Steam", f"steam://rungameid/{appid}", max(when(G.get_ci(state, "LastPlayed")), when(G.get_ci(mine, "LastPlayed"))),
                           count(G.get_ci(mine, "Playtime")), count(G.get_ci(state, "SizeOnDisk")), **steam_pictures(root / "appcache/librarycache", account, appid), flatpak=root.is_relative_to(home / FLATPAKS))


# --------------------------------------------------------------------------------------------------------------
# Heroic
# --------------------------------------------------------------------------------------------------------------
def heroic_picture(base: Path, address) -> str:
    """Heroic keeps a picture under the SHA-256 of its address. A game that was added by hand has a file of the player's."""
    address = L.text(address)
    if address.startswith(("/", "file:///")):
        return picture(Path(address.removeprefix("file://")))
    return picture(base / "images-cache" / sha256(address.encode("utf-8", "replace")).hexdigest()) if address else ""


def heroic(home: Path, tick: Reading):
    for base in (home / rel for rel in L.HEROIC):
        times = read_json(base / "store/timestamp.json")
        times = times if isinstance(times, dict) else {}
        for file, key, runner, store in HEROIC_LISTS:
            library = read_json(base / file, tick.missed)
            for game in L.dicts(library.get(key) if isinstance(library, dict) else None):
                tick()
                app, name = L.text(game.get("app_name")), L.text(game.get("title"))
                install = game["install"] if isinstance(game.get("install"), dict) else {}
                here = game.get("is_installed") is not False if runner == "sideload" else game.get("is_installed") is True
                if not here or not name or not PLAIN.fullmatch(app) or install.get("is_dlc") is True or install.get("platform") == "Browser" or L.is_launcher(name):
                    continue
                note = times.get(app) if isinstance(times.get(app), dict) else {}
                art = {kind: heroic_picture(base, game.get(field)) for kind, field in
                       (("tall", "art_square"), ("wide", "art_cover"), ("hero", "art_background"), ("logo", "art_logo"))}
                yield Game(f"heroic:{runner}:{app}", name, store, f"heroic://launch?appName={quote(app)}&runner={runner}&gui=false",
                           when(note.get("lastPlayed")), count(note.get("totalPlayed")), **art, flatpak=base.is_relative_to(home / FLATPAKS))


# --------------------------------------------------------------------------------------------------------------
# Lutris
# --------------------------------------------------------------------------------------------------------------
def lutris(home: Path, tick: Reading):
    """Every installed game, the ones it runs in an emulator too. Steam's own games in its list are left to Steam."""
    for data in (home / rel for rel in L.LUTRIS_DATA):
        path = data / "pga.db"
        tick()
        if not path.is_file():
            continue
        try:
            with L.database(path, 1.0) as con:
                cols = {row["name"] for row in con.execute("PRAGMA table_info(games)")} if L.real_table(con, "games") else set()
                if not {"id", "name", "installed"} <= cols:
                    continue
                want = [c for c in ("name", "slug", "runner", "service") if c in cols]
                numbers = [c for c in ("lastplayed", "playtime") if c in cols]
                rows = [dict(r) for r in con.execute("SELECT id, " + ", ".join([f"substr({c}, 1, 400) AS {c}" for c in want] + numbers) +
                                                     f" FROM games WHERE installed = 1 LIMIT {G.MAX_OTHER}")]
        except (OSError, G.VdfError) as e:
            tick.missed.append(f"{path.name}: {e}")
            continue
        for row in rows:
            tick()
            name, slug = L.text(row.get("name")), L.text(row.get("slug"))
            if not name or not isinstance(row["id"], int) or "steam" in (row.get("runner"), row.get("service")) or L.is_launcher(name):
                continue
            art = {kind: first(data / folder / f"{slug}.{end}" for end in ("jpg", "png")) if PLAIN.fullmatch(slug) else ""
                   for kind, folder in (("tall", "coverart"), ("wide", "banners"))}
            yield Game(f"lutris:{row['id']}", name, "Lutris", f"lutris:rungameid/{row['id']}", when(row.get("lastplayed")), count(float(count_hours(row)) * 60), **art, flatpak=data.is_relative_to(home / FLATPAKS))


# --------------------------------------------------------------------------------------------------------------
# Epic's own launcher for Linux
# --------------------------------------------------------------------------------------------------------------
def epic(home: Path, tick: Reading):
    """Where it keeps pictures and how it writes down the time played was not seen yet, so both stay empty."""
    for folder in (home / rel for rel in L.EPIC_LINUX):
        records = G.epic_records(folder, tick.missed, tick) or []
        titles = G.epic_titles(folder, tick) if records else {}
        for game in records:
            tick()
            space, item, app = ids = [L.text(game.get(k)) for k in ("namespace", "itemId", "artifactId")]
            if not all(map(PLAIN.fullmatch, ids)) or game.get("parentInstallationId") or game.get("isFab") is True or app.startswith("UE_"):
                continue
            place = Path(L.text(game.get("dir")) or ".")
            if not place.is_absolute() or not place.is_dir() or (game.get("complete") is False and not game.get("version")):
                continue
            yield Game(f"epic:{app}", titles.get((space, app), ("", ""))[0] or place.name or app, "Epic Games",
                       f"com.epicgames.launcher://apps/{space}%3A{item}%3A{app}?action=launch&silent=true", flatpak=folder.is_relative_to(home / FLATPAKS))


def count_hours(row: dict) -> float:
    value = row.get("playtime")
    return value if isinstance(value, (int, float)) and value == value else 0.0      # NaN is not equal to itself


def games(home: Path, seconds: float = SECONDS, launchers=(epic, heroic, lutris, steam), left_out: list | None = None) -> list[Game]:
    """All of them, the one that was played last first, then by name. Each launcher has `seconds`; one that needs longer keeps what was read by then.
    `left_out` gets the name of every launcher whose games may be missing, because it was slow, a file of it can't be read or a drive is not there, so that a screen does not say
    "No games yet" then."""
    found: dict[str, Game] = {}
    for launcher in launchers:
        turn = Reading(seconds)
        try:
            for game in launcher(home, turn):
                game.name = G.clean(game.name, 120)
                if game.name:
                    found.setdefault(game.id, game)
        except Exception as e:  # noqa: BLE001 - one launcher's broken file, or slow one, must not hide the games of the others
            turn.missed.append(f"{type(e).__name__}: {e}")
        if turn.missed and left_out is not None:
            left_out.append(launcher.__name__)
    return sorted(found.values(), key=lambda g: (-g.last, G.name_key(g.name), g.id))


if __name__ == "__main__":
    missing: list[str] = []
    print(json.dumps({"games": [asdict(g) for g in games(Path.home(), left_out=missing)], "left_out": missing}))
