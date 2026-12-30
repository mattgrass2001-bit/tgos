"""The library screen's list (tgos.console.library): Steam, Heroic, Lutris and Epic's launcher as they lie on the disk, with invented games."""
import json
import os
import signal
import sqlite3
import time
from hashlib import sha256

import pytest

from tgos import games as G
from tgos.console import library as Y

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


def gog(base, *games, store="gog", there=None):
    """As Heroic writes it: every game of the list stands there as not installed, and the ones that are installed (THERE, or all of them) stand in a file of their own."""
    put(base / f"store_cache/{store}_library.json", json.dumps({"games": [{"is_installed": False, **g} for g in games]}))
    put(base / f"{store}_store/installed.json", json.dumps({"installed": [{"appName": g["app_name"], "platform": "windows", "is_dlc": False} for g in (games if there is None else there)]}))


def lutris(home, *rows):
    db = home / LUTRIS / "pga.db"
    db.parent.mkdir(parents=True)
    con = sqlite3.connect(db)
    con.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, name TEXT, slug TEXT, runner TEXT, installed INTEGER, lastplayed INTEGER, playtime REAL, service TEXT)")
    con.executemany("INSERT INTO games VALUES (?,?,?,?,?,?,?,?)", rows)
    con.commit()
    con.close()
    return home / LUTRIS


def epic(home, *records):
    return put(home / Y.L.EPIC_LINUX[0] / "installations.jsonl", "".join(json.dumps(r) + "\n" for r in ({"version": 1}, *records)))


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


def test_epics_own_launcher(tmp_path):
    where = tmp_path / "Games/Fort Night"
    where.mkdir(parents=True)
    one = {"installationId": "1", "artifactId": "Fort", "namespace": "fn", "itemId": "4fe75bbc", "dir": str(where), "complete": True}
    epic(tmp_path, one, {**one, "installationId": "2", "artifactId": "Gone", "dir": str(tmp_path / "gone")}, {**one, "installationId": "3", "artifactId": "AddOn", "parentInstallationId": "1"},
         {**one, "installationId": "4", "artifactId": "a?action=x&b"}, {**one, "installationId": "5", "artifactId": "Old"}, {"installationId": "5", "deleted": True},
         {**one, "installationId": "6", "artifactId": "Loading", "complete": False})
    (game,) = Y.games(tmp_path)
    assert (game.id, game.name, game.store) == ("epic:Fort", "Fort Night", "Epic Games")
    assert game.open == "com.epicgames.launcher://apps/fn%3A4fe75bbc%3AFort?action=launch&silent=true"
    assert (game.last, game.minutes, game.tall) == (0, 0, "")            # not seen yet where it keeps these


def test_a_long_list_of_owned_games_hides_no_installed_one(tmp_path):
    owned = [{"app_name": f"a{i}", "title": f"Owned {i}", "is_installed": i == 1500, "extra": "x" * 4000} for i in range(1600)]
    path = heroic(tmp_path, "store_cache/legendary_library.json", "library", owned) / "store_cache/legendary_library.json"
    assert path.stat().st_size > 6_000_000
    assert [g.name for g in Y.games(tmp_path)] == ["Owned 1500"]


def test_a_web_page_in_heroic_is_no_game(tmp_path):
    heroic(tmp_path, "sideload_apps/library.json", "games", [{"app_name": "w", "title": "A page", "is_installed": True, "install": {"platform": "Browser"}}, {"app_name": "g", "title": "By Hand"}])
    assert [g.name for g in Y.games(tmp_path)] == ["By Hand"]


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


def test_odd_words_cost_only_their_own_value(tmp_path):
    root = steam(tmp_path, (620, "Night Harbor", 4, 0), played={620: (1, 1)})
    put(root / "config/loginusers.vdf", '"users" { "' + "7" * 5000 + '" { "MostRecent" "1" } }')
    gog(tmp_path / HEROIC, {"app_name": "1", "title": "Fernwood", "art_square": "https://x/\ud800"}, {"app_name": "2", "title": "North Ridge"})
    left_out = []
    assert [g.name for g in Y.games(tmp_path, left_out=left_out)] == ["Night Harbor", "Fernwood", "North Ridge"] and left_out == []


@pytest.mark.parametrize("trouble, left", [
    ("nothing", []), ("a drive that isn't plugged in", ["steam"]), ("a game's file is broken", ["steam"]), ("Heroic is writing its list", ["heroic"]), ("Lutris holds its list", ["lutris"]), ("Epic's file is broken", ["epic"])])
def test_a_launcher_that_could_not_be_read_whole_is_told(tmp_path, trouble, left):
    """Otherwise the home screen says "No games yet" to somebody whose drive with the games is still starting."""
    root = steam(tmp_path, (620, "Night Harbor", 4, 0))
    gog(tmp_path / HEROIC, {"app_name": "1", "title": "Fernwood"})
    if "drive" in trouble:
        put(root / "steamapps/libraryfolders.vdf", f'"libraryfolders" {{ "0" {{ "path" "{root}" }} "1" {{ "path" "{tmp_path}/a-drive" }} }}')
    elif "game's" in trouble:
        put(root / "steamapps/appmanifest_5.acf", b"\0\xff{{{")
    elif "Heroic" in trouble:
        put(tmp_path / HEROIC / "store_cache/legendary_library.json", '{"library": [')
    elif "Lutris" in trouble:
        put(tmp_path / LUTRIS / "pga.db", "no database")
    elif "Epic" in trouble:
        put(tmp_path / Y.L.EPIC_LINUX[0] / "installations.jsonl", '{"version": 1\n{"version": 1}\n')
    told = []
    assert [g.name for g in Y.games(tmp_path, left_out=told)] == ["Fernwood", "Night Harbor"] and told == left


@pytest.mark.parametrize("linked", [False, True])
def test_a_steam_without_a_game_yet_is_not_one_with_missing_games(tmp_path, linked):
    """A Steam that nobody has installed a game with can have the list of its libraries in config/ and no steamapps folder."""
    root = tmp_path / (".local/share/Steam-on-a-disk" if linked else ROOT)
    root.mkdir(parents=True)
    if linked:
        (tmp_path / ROOT).symlink_to(root)

    def left_out(*libraries):
        put(root / "config/libraryfolders.vdf", '"libraryfolders" {' + "".join(f' "{n}" {{ "path" "{p}" }}' for n, p in enumerate(libraries)) + " }")
        told = []
        assert Y.games(tmp_path, left_out=told) == []
        return told

    assert left_out(tmp_path / ROOT) == [] and left_out(root) == []
    assert left_out(tmp_path / ROOT, tmp_path / "a-drive") == ["steam"]
    (root / "steamapps").symlink_to(tmp_path / "a-drive")
    assert left_out(root) == ["steam"]


def test_which_of_two_launchers_a_game_belongs_to(tmp_path):
    """The one from Flathub is another program with games of its own: starting the wrong one says that the game isn't installed."""
    steam(tmp_path, (620, "Night Harbor", 4, 0))
    steam(tmp_path / ".var/app/com.valvesoftware.Steam", (400, "Portal", 4, 0))
    for place, app in zip(Y.L.HEROIC, "12"):
        gog(tmp_path / place, {"app_name": app, "title": f"Fernwood {app}"})
    assert {g.name: g.flatpak for g in Y.games(tmp_path)} == {"Night Harbor": False, "Portal": True, "Fernwood 1": False, "Fernwood 2": True}


def test_no_time_left_is_said_and_no_error(tmp_path):
    steam(tmp_path, (620, "Night Harbor", 4, 0))
    left_out = []
    assert Y.games(tmp_path, seconds=0, left_out=left_out) == [] and "steam" in left_out


def test_a_slow_launcher_takes_no_time_from_the_next(tmp_path):
    steam(tmp_path, (620, "Night Harbor", 4, 0))

    def slow(home, tick):
        while True:
            time.sleep(0.01)            # it waits, as one with a slow drive does. One that computes without a pause holds Python itself, and every file of the next one then costs 5 ms
            tick()
        yield
    left_out = []
    assert [g.name for g in Y.games(tmp_path, seconds=0.2, launchers=(slow, Y.steam), left_out=left_out)] == ["Night Harbor"] and left_out == ["slow"]


def test_a_picture_must_be_a_file_of_a_sane_size(tmp_path):
    (tmp_path / "folder.jpg").mkdir()
    empty, big = put(tmp_path / "empty.jpg", b""), tmp_path / "big.jpg"
    with open(big, "wb") as f:
        f.truncate(Y.LARGEST_PICTURE + 1)
    assert [Y.picture(p) for p in (tmp_path / "folder.jpg", empty, big, tmp_path / "none.jpg", tmp_path / "a\0b")] == [""] * 5


@pytest.mark.parametrize("store, name", [("gog", "GOG"), ("zoom", "ZOOM Platform")])
def test_which_games_of_gog_and_zoom_are_installed_stands_in_a_file_of_its_own(tmp_path, store, name):
    """Heroic's list says of each of them that it is not installed, so none was ever shown."""
    owned = [{"app_name": app, "title": title} for app, title in (("1", "Fernwood"), ("2", "Only owned"), ("3", "An add-on"))]
    gog(tmp_path / HEROIC, *owned, store=store, there=owned[:1])
    file = tmp_path / HEROIC / f"{store}_store/installed.json"
    listed = json.loads(file.read_text())["installed"]
    file.write_text(json.dumps({"installed": [*listed, {"appName": "3", "is_dlc": True}, "?", {"appName": None}]}))
    left_out = []
    game, = Y.games(tmp_path, left_out=left_out)
    assert (game.id, game.name, game.store, left_out) == (f"heroic:{store}:1", "Fernwood", name, []) and game.open == f"heroic://launch?appName=1&runner={store}&gui=false"
    file.unlink()                                                            # nothing was ever installed
    assert Y.games(tmp_path, left_out=left_out) == [] == left_out
    file.write_text('{"installed": [')                                       # Heroic is writing it
    assert Y.games(tmp_path, left_out=left_out) == [] and left_out == ["heroic"]


def test_when_a_game_of_amazons_was_played(tmp_path):
    """Heroic's settings take each dot of its id for a step down."""
    app = "amzn1.adg.product.0b1c-22"
    note = {"lastPlayed": "2026-11-01T10:00:00.000Z", "totalPlayed": 90}
    base = heroic(tmp_path, "store_cache/nile_library.json", "library", [{"app_name": app, "title": "Clay Street", "is_installed": True}], {"amzn1": {"adg": {"product": {"0b1c-22": note}}}})
    for times in ({"amzn1": {"adg": {"product": {"0b1c-22": note}}}}, {app: note}):
        put(base / "store/timestamp.json", json.dumps(times))
        assert [(g.last, g.minutes) for g in Y.games(tmp_path)] == [(1_793_527_200, 90)]
    for times in ({"amzn1": 5}, {"amzn1": {"adg": []}}, {app: 5}):
        put(base / "store/timestamp.json", json.dumps(times))
        assert [(g.last, g.minutes) for g in Y.games(tmp_path)] == [(0, 0)]


# --- a drive that doesn't answer -------------------------------------------------------------------------------------------------------------------------------------

@pytest.fixture
def away(tmp_path, monkeypatch):
    """A folder on a drive that doesn't answer for as long as the file next to it is there. Whoever asks for something in it waits, and a process with such a thread doesn't end by itself, as in the kernel."""
    folder, sleeps, asked, waits = tmp_path / "share", tmp_path / "sleeps", tmp_path / "asked", []
    stat, end = os.stat, os._exit

    def wait():
        while os.path.lexists(sleeps):
            time.sleep(0.01)

    def slow_stat(path, *a, **k):
        if isinstance(path, (str, os.PathLike)) and str(path).startswith(str(folder)) and os.path.lexists(sleeps):
            waits.append(path)
            with open(asked, "a") as f:
                f.write("x")
            wait()
        return stat(path, *a, **k)
    monkeypatch.setattr(os, "stat", slow_stat)
    monkeypatch.setattr(os, "_exit", lambda code: waits and wait() or end(code))
    folder.mkdir()
    return folder, sleeps, asked


def two_libraries(home, folder):
    root = steam(home, (620, "Night Harbor", 4, 0))
    put(root / "steamapps/libraryfolders.vdf", f'"libraryfolders" {{ "0" {{ "path" "{root}" }} "1" {{ "path" "{folder}" }} "2" {{ "path" "{home}/third" }} }}')
    for place, app, name in ((folder, 400, "Portal"), (home / "third", 500, "Third")):
        put(place / f"steamapps/appmanifest_{app}.acf", f'"AppState" {{ "appid" "{app}" "name" "{name}" "StateFlags" "4" }}')
    gog(home / HEROIC, {"app_name": "1", "title": "Fernwood"})


def test_a_folder_that_does_not_answer_costs_only_its_own_games(tmp_path, away):
    """One of Steam's folders on a share whose server is off: every game was gone, and the home screen waited for 25 seconds."""
    folder, sleeps, _asked = away
    two_libraries(tmp_path, folder)
    sleeps.touch()
    left_out, before = [], time.monotonic()
    assert [g.name for g in Y.games(tmp_path, seconds=0.5, left_out=left_out)] == ["Fernwood", "Night Harbor", "Third"] and left_out == ["steam"]
    assert time.monotonic() - before < 5
    sleeps.unlink()
    left_out.clear()
    assert [g.name for g in Y.games(tmp_path, left_out=left_out)] == ["Fernwood", "Night Harbor", "Portal", "Third"] and left_out == []
    sleeps.touch()                                                           # the disk sleeps again: its games stay
    assert [g.name for g in Y.games(tmp_path, seconds=0.5, left_out=left_out)] == ["Fernwood", "Night Harbor", "Portal", "Third"] and left_out == ["steam"]


def test_a_game_of_epics_on_a_drive_that_does_not_answer(tmp_path, away):
    folder, sleeps, _asked = away
    one = {"namespace": "fn", "itemId": "4fe75bbc", "complete": True}
    (tmp_path / "Games/Here").mkdir(parents=True)
    epic(tmp_path, {**one, "installationId": "1", "artifactId": "A", "dir": str(folder / "Away")}, {**one, "installationId": "2", "artifactId": "B", "dir": str(tmp_path / "Games/Here")})
    sleeps.touch()
    left_out = []
    assert [g.name for g in Y.games(tmp_path, seconds=0.5, left_out=left_out)] == ["Here"] and left_out == ["epic"]


def test_readings_do_not_pile_up_behind_a_drive_that_does_not_answer(tmp_path, away, monkeypatch):
    """A reading that hangs in the kernel can't be ended. Every question left another one behind."""
    folder, sleeps, asked = away
    two_libraries(tmp_path, folder)
    sleeps.touch()
    with monkeypatch.context() as m:
        m.setattr(os, "kill", lambda pid, how: None)                         # not even this ends it
        for _ in range(4):
            left_out, before = [], time.monotonic()
            assert [g.name for g in Y.games(tmp_path, seconds=0.5, left_out=left_out)] == ["Fernwood", "Night Harbor", "Third"] and left_out == ["steam"]
        assert time.monotonic() - before < 0.5                               # nothing waits for it anymore
    assert len(Y.HELD) == 1 and asked.read_text() == "x"
    [pid] = Y.HELD
    os.kill(pid, signal.SIGKILL)
    sleeps.unlink()
    assert G._ended(pid, 5)
    assert "Portal" in [g.name for g in Y.games(tmp_path)] and not Y.HELD    # and it is asked again once it answers


def test_a_reading_that_breaks_off_leaves_every_launcher_out(tmp_path, monkeypatch):
    steam(tmp_path, (620, "Night Harbor", 4, 0))
    assert [g.name for g in Y.games(tmp_path)] == ["Night Harbor"]
    monkeypatch.setattr(Y, "read", lambda *_: os._exit(1))
    left_out = []
    assert [g.name for g in Y.games(tmp_path, left_out=left_out)] == ["Night Harbor"] and left_out == ["epic", "heroic", "lutris", "steam"]
