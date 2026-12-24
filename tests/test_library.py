"""The library screen's list (tgos.library): Steam, Heroic and Lutris as they lie on the disk, with invented games."""
import json
import sqlite3
from hashlib import sha256

import pytest

from tgos import library as Y

JPG = b"\xff\xd8\xff" + b"0" * 100
ROOT, HEROIC, LUTRIS = ".local/share/Steam", ".config/heroic", ".local/share/lutris"
ACCOUNT = 12345                         # invented


def put(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content) if isinstance(content, bytes) else path.write_text(content)
    return path


def steam(home, *apps, played=None, recent=True):
    """apps: (id, name, flags, last played)"""
    root = home / ROOT
    put(root / "steamapps/libraryfolders.vdf", f'"libraryfolders"\n{{\n "0"\n {{\n  "path" "{root}"\n }}\n}}\n')
    for appid, name, flags, last in apps:
        put(root / f"steamapps/appmanifest_{appid}.acf",
            f'"AppState"\n{{\n "appid" "{appid}"\n "name" "{name}"\n "StateFlags" "{flags}"\n "LastPlayed" "{last}"\n "SizeOnDisk" "5000000000"\n}}\n')
    if played is not None:
        rows = "".join(f'"{a}"\n{{\n "LastPlayed" "{last}"\n "Playtime" "{minutes}"\n}}\n' for a, (last, minutes) in played.items())
        put(root / f"userdata/{ACCOUNT}/config/localconfig.vdf",
            '"UserLocalConfigStore"\n{\n"Software"\n{\n"Valve"\n{\n"Steam"\n{\n"apps"\n{\n' + rows + "}\n}\n}\n}\n}\n")
        put(root / "config/loginusers.vdf", f'"users"\n{{\n"{Y.STEAM_ACCOUNT_BASE + ACCOUNT}"\n{{\n "MostRecent" "{int(recent)}"\n}}\n}}\n')
    return root


def heroic(home, file, key, games, times=None):
    put(home / HEROIC / file, json.dumps({key: games}))
    if times is not None:
        put(home / HEROIC / "store/timestamp.json", json.dumps(times))
    return home / HEROIC


def lutris(home, *rows):
    db = home / LUTRIS / "pga.db"
    db.parent.mkdir(parents=True)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, name TEXT, slug TEXT, runner TEXT, installed INTEGER, lastplayed INTEGER, playtime REAL, service TEXT)")
    con.executemany("INSERT INTO games VALUES (?,?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
    return home / LUTRIS


def test_nothing_is_there(tmp_path):
    assert Y.games(tmp_path) == []


def test_steam(tmp_path):
    steam(tmp_path, (620, "Night Harbor", 4, 100), (630, "Half Loaded", 1026, 0), (228980, "Steamworks Common Redistributables", 4, 0),
          played={620: (1_790_000_000, 840), 999: (5, 5)})
    game, = Y.games(tmp_path)
    assert (game.id, game.name, game.store, game.open) == ("steam:620", "Night Harbor", "Steam", "steam://rungameid/620")
    assert (game.last, game.minutes, game.size) == (1_790_000_000, 840, 5_000_000_000)


def test_the_account_that_signed_in_last_counts(tmp_path):
    root = steam(tmp_path, (620, "Night Harbor", 4, 0), played={620: (1_790_000_000, 840)})
    put(root / "userdata/777/config/localconfig.vdf", "")
    assert Y.games(tmp_path)[0].minutes == 840
    steam(tmp_path, played={620: (1_790_000_000, 840)}, recent=False)
    assert Y.games(tmp_path)[0].minutes == 0             # two accounts and no word which one: neither


@pytest.mark.parametrize("places", [
    {"tall": "620/library_600x900.jpg", "wide": "620/header.jpg", "hero": "620/library_hero.jpg", "logo": "620/logo.png"},
    {"tall": "620/0a1b/library_capsule.jpg", "wide": "620/2c3d/library_header.jpg", "hero": "620/4e5f/library_hero.jpg", "logo": "620/6a7b/logo.png"},
    {"tall": "620_library_600x900.jpg", "wide": "620_header.jpg", "hero": "620_library_hero.jpg", "logo": "620_logo.png"}])
def test_steams_pictures_in_all_three_layouts(tmp_path, places):
    root = steam(tmp_path, (620, "Night Harbor", 4, 0))
    for place in places.values():
        put(root / "appcache/librarycache" / place, JPG)
    game, = Y.games(tmp_path)
    assert {k: getattr(game, k) for k in places} == {k: (root / "appcache/librarycache" / v).as_uri() for k, v in places.items()}


def test_a_picture_that_the_player_chose_wins(tmp_path):
    root = steam(tmp_path, (620, "Night Harbor", 4, 0), played={})
    put(root / "appcache/librarycache/620/library_600x900.jpg", JPG)
    own = put(root / f"userdata/{ACCOUNT}/config/grid/620p.png", JPG)
    assert Y.games(tmp_path)[0].tall == own.as_uri()


def test_heroic(tmp_path):
    art = "https://example.invalid/tall.jpg"
    base = heroic(tmp_path, "store_cache/legendary_library.json", "library",
                  [{"app_name": "Kite", "title": "Kite Season", "is_installed": True, "art_square": art}, {"app_name": "Owned", "title": "Only owned", "is_installed": False},
                   {"app_name": "bad id&x=1", "title": "Bad", "is_installed": True}], {"Kite": {"lastPlayed": "2026-11-01T10:00:00.000Z", "totalPlayed": 90}})
    heroic(tmp_path, "sideload_apps/library.json", "games", [{"app_name": "abc", "title": "By Hand"}, {"app_name": "bn", "title": "Battle.net"}])
    tall = put(base / "images-cache" / sha256(art.encode()).hexdigest(), JPG)
    kite, by_hand = Y.games(tmp_path)
    assert (kite.name, kite.store, kite.minutes, kite.tall) == ("Kite Season", "Epic Games", 90, tall.as_uri())
    assert kite.open == "heroic://launch?appName=Kite&runner=legendary&gui=false" and kite.last == 1_793_527_200
    assert (by_hand.id, by_hand.store) == ("heroic:sideload:abc", "Heroic")


def test_lutris(tmp_path):
    base = lutris(tmp_path, (7, "Old Quest", "old-quest", "libretro", 1, 1_780_000_000, 1.5, None), (8, "From Steam", "x", "steam", 1, 0, 0, None),
                  (9, "From Steam too", "y", "wine", 1, 0, 0, "steam"), (10, "Gone", "z", "wine", 0, 0, 0, None), (11, "Out", "../../x", "wine", 1, None, None, None))
    tall = put(base / "coverart/old-quest.jpg", JPG)
    quest, out = Y.games(tmp_path)
    assert (quest.id, quest.open, quest.minutes, quest.tall) == ("lutris:7", "lutris:rungameid/7", 90, tall.as_uri())
    assert (out.name, out.last, out.minutes, out.tall) == ("Out", 0, 0, "")


def test_the_last_played_first_then_by_name(tmp_path):
    steam(tmp_path, (1, "Zebra", 4, 0), (2, "apple", 4, 0), (3, "Middle", 4, 1_790_000_000), (4, "Tomorrow", 4, 99_999_999_999))
    assert [g.name for g in Y.games(tmp_path)] == ["Middle", "apple", "Tomorrow", "Zebra"]       # a time to come is a wrong clock


def test_broken_files_cost_only_their_own_games(tmp_path):
    root = steam(tmp_path, (620, "Night Harbor", 4, 0), played={620: (1, 1)})
    put(root / "steamapps/appmanifest_5.acf", b"\0\xff{{{")
    put(root / f"userdata/{ACCOUNT}/config/localconfig.vdf", '"UserLocalConfigStore" { "Software" "no section" }')
    put(root / "config/loginusers.vdf", '"users" { "not a number" { "MostRecent" "1" } }')
    put(tmp_path / HEROIC / "store_cache/gog_library.json", "[1, 2")
    put(tmp_path / HEROIC / "store_cache/legendary_library.json", '{"library": [5, {"app_name": 7, "is_installed": true}]}')
    put(tmp_path / LUTRIS / "pga.db", "no database")
    assert [g.name for g in Y.games(tmp_path)] == ["Night Harbor"]


def test_no_time_left_is_an_empty_list_and_no_error(tmp_path):
    steam(tmp_path, (620, "Night Harbor", 4, 0))
    assert Y.games(tmp_path, seconds=0) == []


def test_a_picture_must_be_a_file_of_a_sane_size(tmp_path):
    (tmp_path / "folder.jpg").mkdir()
    empty, big = put(tmp_path / "empty.jpg", b""), tmp_path / "big.jpg"
    with open(big, "wb") as f:
        f.truncate(Y.LARGEST_PICTURE + 1)
    assert [Y.picture(p) for p in (tmp_path / "folder.jpg", empty, big, tmp_path / "none.jpg", tmp_path / "a\0b")] == [""] * 5
