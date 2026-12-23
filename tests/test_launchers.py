"""The installed games of the launchers besides Steam (src/tgos/launchers.py; KI-70, decisions D-200 and D-201).

The files below are written by the tests in the formats that the launchers' own sources write; each helper names the source it follows
(commits in evidence/games/launchers-2026-12-22/README.md). The lines of Epic's Linux launcher have the shape of the ones on one real PC.
No launcher was run (UNIT)."""
from __future__ import annotations

import json
import os
import sqlite3
import stat
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from tgos import games as G
from tgos import launchers as L
from test_games_library import epic_item, entry, legendary, manifest, real_entries, riot_product, run, steam, user  # noqa: F401


# --- helpers: each launcher's files ---------------------------------------------------------------------------------------------------------
def put(path: Path, content) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(content, bytes):
        path.write_bytes(content)
    else:
        path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
    return path


def folder(path: Path) -> str:
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def epic_linux(home: Path, *records: dict, rel: str = L.EPIC_LINUX[0], tail: str = "") -> Path:
    """The launcher's log: a header, then one record per change."""
    head = {"version": 1, "writtenAt": "2026-12-20T10:00:00.000Z", "entries": 6}
    return put(home / rel / "installations.jsonl", "".join(json.dumps(r) + "\n" for r in (head, *records)) + tail)


def epic_record(number: int, app: str, where: str, complete: bool = True, **kw) -> dict:
    return {"installationId": f"{number:032X}", "complete": complete, "dir": where, "platform": "Windows", "namespace": "ns", "itemId": "a" * 32,
            "artifactId": app, "tags": [], "sidecar": None, "launchCommand": "", "launchExecutable": "x.exe",
            "writtenAt": "2026-12-20T10:00:00.000Z", **({"version": "1.0"} if complete else {}), **kw}


# lutris/database/schema.py, the table `games`
LUTRIS_COLUMNS = ("id INTEGER PRIMARY KEY, name TEXT, sortname TEXT, slug TEXT, installer_slug TEXT, parent_slug TEXT, platform TEXT, runner TEXT, "
                  "executable TEXT, directory TEXT, updated DATETIME, lastplayed INTEGER, installed INTEGER, installed_at INTEGER, year INTEGER, "
                  "configpath TEXT, has_custom_banner INTEGER, has_custom_icon INTEGER, playtime REAL, service TEXT, service_id TEXT, discord_id TEXT")


def lutris(home: Path, *games: dict, data: str = L.LUTRIS_DATA[0], config: str = L.LUTRIS_CONFIG[0]) -> Path:
    db = home / data / "pga.db"
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    con.execute(f"CREATE TABLE games ({LUTRIS_COLUMNS})")
    for g in games:
        g = {"installed": 1, "runner": "wine", "slug": g["name"].lower().replace(" ", "-"), **g}
        conf = g.pop("config", None)
        if conf is not None:
            g["configpath"] = g["slug"] + "-1700000000"
            put(home / config / "games" / f"{g['configpath']}.yml", conf)
        con.execute(f"INSERT INTO games ({', '.join(g)}) VALUES ({', '.join('?' * len(g))})", tuple(g.values()))
    con.commit()
    con.close()
    return db


def butler(db: Path, *caves: tuple, wal: bool = False) -> sqlite3.Connection:
    """itch's butler.db (butler/database/models, go-itchio types.go, written by the library hades). (game_id, title, classification, folder)"""
    db.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(db)
    if wal:
        con.execute("PRAGMA journal_mode=WAL")
    con.execute("CREATE TABLE caves (id TEXT PRIMARY KEY, game_id INTEGER, external_game_id INTEGER, upload_id INTEGER, build_id INTEGER, morphing BOOLEAN, "
                "pinned BOOLEAN, installed_at DATETIME, last_touched_at DATETIME, install_location_id TEXT, install_folder_name TEXT, custom_install_folder TEXT)")
    con.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, url TEXT, title TEXT, short_text TEXT, type TEXT, classification TEXT)")
    con.execute("CREATE TABLE install_locations (id TEXT PRIMARY KEY, path TEXT)")
    for i, (game_id, title, kind, where) in enumerate(caves):
        con.execute("INSERT INTO install_locations VALUES (?, ?)", (f"loc{i}", str(where.parent)))
        con.execute("INSERT INTO caves (id, game_id, install_location_id, install_folder_name, custom_install_folder) VALUES (?, ?, ?, ?, '')",
                    (f"cave{i}", game_id, f"loc{i}", where.name))
        con.execute("INSERT INTO games (id, title, classification) VALUES (?, ?, ?)", (game_id, title, kind))
    con.commit()
    return con


def reg_section(key: str, **values: str) -> str:
    """One section of a Wine registry file as wineserver saves it: backslashes doubled, other characters than ASCII as \\x and hex digits."""
    esc = lambda s: "".join(c if c.isascii() else f"\\x{ord(c):04x}" for c in s.replace("\\", "\\\\").replace('"', '\\"'))  # noqa: E731
    return f"[{esc(key)}] 1700000000\n#time=1da0000000000\n" + "".join(f'"{esc(k)}"="{esc(v)}"\n' for k, v in values.items()) + '"Version"=dword:00000001\n\n'


UNINSTALL = "Software\\Wow6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\"
INSTALLS = "Software\\Wow6432Node\\Ubisoft\\Launcher\\Installs\\"


def prefix(root: Path, *sections: str, user: str = "") -> Path:
    """A Wine prefix: drive_c, the two registry files, and dosdevices with C: and Z:."""
    (root / "drive_c/windows").mkdir(parents=True, exist_ok=True)
    (root / "dosdevices").mkdir(exist_ok=True)
    for letter, target in (("c:", "../drive_c"), ("z:", "/")):
        if not os.path.lexists(root / "dosdevices" / letter):
            (root / "dosdevices" / letter).symlink_to(target)
    head = "WINE REGISTRY Version 2\n;; All keys relative to \\\\Machine\n\n#arch=win64\n\n"
    put(root / "system.reg", head + reg_section("Software\\Classes\\.exe", x="exefile") + "".join(sections))
    put(root / "user.reg", head + user)
    return root


def shortcuts(root: Path, *games: tuple[str, str]) -> Path:
    """Steam's userdata/<user>/config/shortcuts.vdf (binary KeyValues)."""
    s = lambda k, v: b"\x01" + k.encode() + b"\0" + v.encode() + b"\0"  # noqa: E731
    body = b"".join(b"\0" + str(i).encode() + b"\0" + b"\x02appid\0" + struct.pack("<I", 0x9ABCDEF0 + i) + s("AppName", name) + s("Exe", f'"{exe}"')
                    + s("LaunchOptions", "") + b"\x02IsHidden\0" + struct.pack("<I", 0) + b"\0tags\0\x08" + b"\x08" for i, (name, exe) in enumerate(games))
    return put(root / "userdata/1000001/config/shortcuts.vdf", b"\0shortcuts\0" + body + b"\x08\x08")


def read(home: Path, **kw) -> G.Library:
    return G.read_library(home, **{"seconds": 30, **kw})


def report(home: Path, mode: str = "protected") -> G.Report:
    return G.match(read(home), real_entries(), mode)


def others(lib: G.Library) -> list[tuple]:
    return sorted((o.launcher, o.id, o.name, o.fully_installed, o.through) for o in lib.others)


# --- the Epic Games Launcher for Linux ------------------------------------------------------------------------------------------------------
def test_fortnite_from_epics_own_linux_launcher_is_found(tmp_path):
    """The launcher that Epic names for Fortnite on Linux, and the way it was played on TGOS (E-122): `tgos games` did not see it before."""
    where = folder(tmp_path / "Games/Fortnite")
    epic_linux(tmp_path, epic_record(1, "Fortnite", where, False, namespace="fn"), epic_record(1, "Fortnite", where, namespace="fn"))
    rep = report(tmp_path)
    (m,) = rep.listed
    assert (m.id, m.launcher, m.launcher_id, m.fully_installed, m.by_name, m.advice.kind) == ("fortnite", "epic", "Fortnite", True, False, "verified")
    assert m.through == G.PROGRAMS["epic-linux"] == "Epic Games Launcher for Linux" and "TGOS has not recorded a start of it another way" not in m.advice.text      # Epic's own way
    assert rep.found and rep.programs == ["Epic Games Launcher for Linux"] and not rep.problems
    assert rep.other_sources == ["~/.local/share/com.epicgames.eglv2/installations.jsonl"]


def test_epics_log_counts_the_last_state_of_each_installation(tmp_path):
    g = lambda n: folder(tmp_path / "Games" / n)  # noqa: E731
    epic_linux(tmp_path,
               epic_record(1, "First", g("First"), False),                                              # the first download, still running
               epic_record(2, "Update", g("Update")), epic_record(2, "Update", g("Update"), False, pendingVersion="2"),       # an update of an installed game
               epic_record(3, "Gone", g("Gone")), {"installationId": f"{3:032X}", "deleted": True, "writtenAt": "x"},       # removed
               epic_record(4, "Again", g("Again")), {"installationId": f"{4:032X}", "deleted": True}, epic_record(4, "Again", g("Again"), False),   # and again
               epic_record(5, "NoFolder", str(tmp_path / "Games/removed-by-hand")),
               epic_record(6, "AddOn", g("AddOn"), parentInstallationId=f"{1:032X}"), epic_record(7, "Asset", g("Asset"), isFab=True),
               epic_record(8, "UE_5.6", g("UE_5.6")), {"version": 1, "writtenAt": "x", "entries": 0}, ["not a record"], epic_record(9, "", g("x")),
               tail='{"installationId": "000000000000000000000000000000')                                                       # half written
    lib = read(tmp_path)
    assert {(o.id, o.fully_installed) for o in lib.others} == {("First", False), ("Update", True), ("Again", False), ("NoFolder", False)}
    assert lib.problems == []


def test_epics_log_with_broken_lines_or_no_file_at_all(tmp_path):
    path = epic_linux(tmp_path, epic_record(1, "Fortnite", folder(tmp_path / "Fortnite")), rel=L.EPIC_LINUX[1])        # the Flatpak's place
    path.write_bytes(path.read_bytes() + b"\xff\xfe{\n" + b"[" * 100000 + b"\n" + json.dumps(epic_record(2, "Sugar", folder(tmp_path / "rl"))).encode() + b"\n")
    rep = report(tmp_path)
    assert [m.id for m in rep.listed] == ["fortnite", "rocket-league"] and len(rep.problems) == 1 and "2 lines are not JSON" in rep.problems[0]
    assert str(tmp_path) not in rep.problems[0]
    path.unlink()
    path.symlink_to("/dev/zero")
    assert not report(tmp_path).found                                                    # not a file: not read


def test_an_epic_product_is_known_by_its_namespace_when_its_app_name_is_not(tmp_path):
    epic_linux(tmp_path, epic_record(1, "0" * 32, folder(tmp_path / "rocketleague"), namespace="9773aa1aa54f4f7b80e44bef04986cea"),
               epic_record(2, "1" * 32, folder(tmp_path / "Unknown Game"), namespace="another"))
    rep = report(tmp_path)
    assert [(m.id, m.steam_name, m.by_name) for m in rep.listed] == [("rocket-league", "rocketleague", False)] and rep.not_listed == ["Unknown Game"]


# --- Heroic, legendary and those that use it ------------------------------------------------------------------------------------------------
def heroic(home: Path, base: str = L.HEROIC[0]) -> Path:
    return home / base


@pytest.mark.parametrize("base", L.HEROIC)
def test_heroics_stores_gog_amazon_and_games_added_by_hand(tmp_path, base):
    h, g = heroic(tmp_path, base), lambda n: folder(tmp_path / "Games/Heroic" / n)
    put(h / "gog_store/installed.json", {"installed": [
        {"platform": "windows", "executable": "", "install_path": g("Bannerlord"), "install_size": "1", "is_dlc": False, "version": "1", "appName": "1564781494"},
        {"platform": "linux", "install_path": g("Stardew Valley"), "is_dlc": False, "appName": "1453375253"},
        {"platform": "windows", "install_path": g("x"), "is_dlc": True, "appName": "99"}, "broken"]})
    put(h / "store_cache/gog_library.json", {"games": [{"app_name": "1564781494", "title": "Mount & Blade II: Bannerlord", "runner": "gog"}]})
    put(h / "nile_config/nile/installed.json", [{"id": "amzn1.adg.product.1", "version": "v", "path": g("Lost Ark"), "size": 1}])
    put(h / "nile_config/nile/library.json", [{"id": "e", "product": {"id": "amzn1.adg.product.1", "title": "Lost Ark"}}])
    put(h / "sideload_apps/library.json", {"games": [
        {"runner": "sideload", "app_name": "abc123", "title": "The Finals", "install": {"executable": put(tmp_path / "f.exe", "").as_posix(), "platform": "Windows"},
         "folder_name": str(tmp_path), "is_installed": True},
        {"runner": "sideload", "app_name": "gone", "title": "Once Human", "install": {"executable": "/gone/f.exe", "platform": "Windows"}, "is_installed": True},
        {"runner": "sideload", "app_name": "never", "title": "Apex Legends", "install": {"platform": "Windows"}, "is_installed": False},
        {"runner": "sideload", "app_name": "web", "title": "Rocket League", "install": {"platform": "Browser"}, "browserUrl": "https://x", "is_installed": True},
        {"runner": "sideload", "app_name": "preset-ubisoft-connect", "title": "Ubisoft Connect", "install": {"platform": "Windows"}, "is_installed": True}]})
    rep = report(tmp_path)
    assert [(m.id, m.launcher, m.by_name, m.fully_installed) for m in rep.listed] == [
        ("lost-ark", "amazon", True, True), ("bannerlord", "gog", False, True), ("the-finals", "heroic", True, True), ("once-human", "heroic", True, False)]
    assert rep.not_listed == ["Stardew Valley"] and rep.programs == ["Heroic"] and rep.problems == []         # its folder's name: the title is not cached


def test_the_games_of_a_windows_launcher_that_heroic_added(tmp_path):
    """Heroic adds Ubisoft Connect, Battle.net and the EA app as games of its own; what they installed is in the prefix of that game."""
    root = prefix(tmp_path / "Games/Heroic/Prefixes/ubi/pfx", reg_section(INSTALLS + "635", InstallDir="C:/Ubi/Tom Clancy's Rainbow Six Siege/"))
    (root / "drive_c/Ubi/Tom Clancy's Rainbow Six Siege").mkdir(parents=True)
    h = heroic(tmp_path)
    put(h / "sideload_apps/library.json", {"games": [{"runner": "sideload", "app_name": "preset-ubisoft-connect", "title": "Ubisoft Connect",
                                                      "install": {"platform": "Windows"}, "is_installed": True}]})
    put(h / "GamesConfig/preset-ubisoft-connect.json", {"preset-ubisoft-connect": {"winePrefix": str(root.parent)}, "version": "v0"})
    rep = report(tmp_path)
    assert [(m.id, m.launcher, m.launcher_id, m.through) for m in rep.listed] == [
        ("rainbow-six-siege-x", "ubisoft", "635", "Ubisoft Connect, in Wine or Proton")] and rep.not_listed == []


@pytest.mark.parametrize("rel, program", G.LEGENDARY_FILES)
def test_every_program_that_uses_legendary_is_named(tmp_path, rel, program):
    legendary(tmp_path, rel, Fortnite="Fortnite", Brill="Dead by Daylight")
    rep = report(tmp_path)
    assert [(m.id, m.by_name) for m in rep.listed] == [("fortnite", False), ("dead-by-daylight", True)] and rep.programs == [G.PROGRAMS[program]]
    assert rep.listed[0].advice.text.endswith(G.not_epics_way(program)) and G.PROGRAMS[program] in rep.listed[0].advice.text


def test_epics_own_launcher_wins_over_another_one_unless_only_the_other_has_the_whole_game(tmp_path):
    epic_linux(tmp_path, epic_record(1, "Fortnite", folder(tmp_path / "a/Fortnite")))
    legendary(tmp_path, Fortnite="Fortnite")
    (m,) = report(tmp_path).listed
    assert m.through == G.PROGRAMS["epic-linux"]
    epic_linux(tmp_path, epic_record(1, "Fortnite", folder(tmp_path / "a/Fortnite"), False))
    (m,) = report(tmp_path).listed
    assert m.through == "Heroic" and m.fully_installed


# --- Lutris ---------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("data, config", list(zip(L.LUTRIS_DATA, L.LUTRIS_CONFIG)))
def test_lutris_games_by_store_and_by_name(tmp_path, data, config):
    g = lambda n: folder(tmp_path / "Games" / n)  # noqa: E731
    db = lutris(tmp_path, {"name": "Rocket League®", "service": "egs", "service_id": "Sugar", "directory": g("rl")},
                {"name": "Mount & Blade II: Bannerlord", "service": "gog", "service_id": "1564781494"},
                {"name": "League of Legends", "directory": g("lol")}, {"name": "Marathon", "runner": "linux"}, {"name": "0 A.D.", "runner": "flatpak"},
                {"name": "Apex Legends", "installed": 0}, {"name": "Dota 2", "runner": "steam", "service": "steam", "service_id": "570"},
                {"name": "SMITE 2", "runner": "libretro"}, {"name": "Epic Games Store"}, {"name": "Mein Launcher", "slug": "ea-app"},
                {"name": "Once Human", "directory": str(tmp_path / "gone")}, data=data, config=config)
    before = sorted(p.name for p in db.parent.iterdir()), db.read_bytes()
    rep = report(tmp_path)
    assert {(m.id, m.launcher, m.by_name, m.fully_installed) for m in rep.listed} == {
        ("rocket-league", "epic", False, True), ("bannerlord", "gog", False, True), ("league-of-legends", "lutris", True, True),
        ("once-human", "lutris", True, False)}
    assert rep.not_listed == ["0 A.D."] and rep.unsure == ["Marathon"] and rep.programs == ["Lutris"] and rep.problems == []   # Aleph One's, or Bungie's of 2026
    assert before == (sorted(p.name for p in db.parent.iterdir()), db.read_bytes())                               # nothing written next to it


@pytest.mark.parametrize("how", ["prefix", "exe", "directory", "own-data-folder"])
def test_lutris_leads_to_the_prefix_of_a_windows_launcher(tmp_path, how):
    root = prefix(tmp_path / "Games/epic-games-store")
    epic_item(root / "drive_c/ProgramData/Epic/EpicGamesLauncher/Data/Manifests", "A", AppName="Fortnite", DisplayName="Fortnite",
              InstallLocation="C:\\Program Files\\Epic Games\\Fortnite")
    folder(root / "drive_c/Program Files/Epic Games/Fortnite")
    exe = f"{root}/drive_c/Program Files/Epic Games/Launcher/Portal/Binaries/Win64/EpicGamesLauncher.exe"
    conf = {"prefix": {"game": {"prefix": str(root)}}, "exe": {"game": {"exe": exe}}, "own-data-folder": {"game": {"prefix": str(root)}}}.get(how, {})
    lutris(tmp_path, {"name": "Epic Games Store", "slug": "epic-games-store", "config": json.dumps(conf), **({"directory": str(root)} if how == "directory" else {})},
           config=L.LUTRIS_DATA[0] if how == "own-data-folder" else L.LUTRIS_CONFIG[0])
    rep = report(tmp_path)
    (m,) = rep.listed
    assert (m.id, m.through, m.fully_installed) == ("fortnite", "Epic Games Launcher for Windows, in Wine or Proton", True) and rep.not_listed == []
    assert m.advice.text.endswith(G.not_epics_way("epic-wine")) and set(rep.programs) == {"Lutris", m.through}


# --- Bottles --------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("base", L.BOTTLES)
def test_bottles_programs_count_only_when_the_list_knows_them(tmp_path, base):
    b, games = tmp_path / base, folder(tmp_path / "Games")
    root = prefix(b / "bottles/Gaming")
    for f in ("rl.exe", "editor.exe"):
        put(root / "drive_c/x" / f, "")
    program = lambda name, path, **kw: {"executable": Path(path).name, "path": path, "name": name, "id": name, **kw}  # noqa: E731
    put(root / "bottle.yml", json.dumps({"Name": "Gaming", "Path": "Gaming", "Custom_Path": False, "External_Programs": {
        "u1": program("Rocket League", str(root / "drive_c/x/rl.exe")), "u2": program("My editor", "C:\\x\\editor.exe"),
        "u3": program("Apex Legends", "C:\\x\\rl.exe", removed=True), "u4": program("Battlefield 6", "C:\\x\\gone.exe"), "u5": "broken"}}))
    elsewhere = prefix(Path(games) / "bottle2")
    put(b / "bottles/bottle2/placeholder.yml", json.dumps({"Path": str(elsewhere)}))
    riot_product(elsewhere / "drive_c/ProgramData/Riot Games/Metadata", "valorant.live")
    put(b / "data.yml", json.dumps({"custom_bottles_path": folder(tmp_path / "more")}))
    third = prefix(tmp_path / "more/third")
    riot_product(third / "drive_c/ProgramData/Riot Games/Metadata", "league_of_legends.live")
    put(b / "umu/games/1/game.yml", json.dumps({"schema_version": 1, "name": "Genshin Impact", "executable": str(root / "drive_c/x/rl.exe"), "state": "ready",
                                                "prefix": {"path": "prefixes/1", "managed": True}}))            # below umu, as Bottles writes it
    riot_product(prefix(b / "umu/prefixes/1") / "drive_c/ProgramData/Riot Games/Metadata", "bacon.live")
    moved = prefix(tmp_path / "moved")
    prefix(b / "bottles/moved")
    put(b / "bottles/moved/bottle.yml", json.dumps({"Name": "moved", "Path": str(moved), "Custom_Path": True}))
    riot_product(moved / "drive_c/ProgramData/Riot Games/Metadata", "moved.live")
    rep = report(tmp_path)
    assert {(m.id, m.through) for m in rep.listed} == {("rocket-league", "Bottles"), ("genshin-impact", "Bottles"),
                                                       ("valorant", "Riot Client, in Wine or Proton"), ("league-of-legends", "Riot Client, in Wine or Proton")}
    assert rep.not_listed == ["bacon.live", "moved.live"] and rep.problems == []


# --- GOG, itch, Faugus, Steam's shortcuts ---------------------------------------------------------------------------------------------------
def test_gog_folders_of_minigalaxy_and_gogs_installers(tmp_path):
    put(tmp_path / L.MINIGALAXY[0] / "config.json", {"install_dir": str(tmp_path / "big disk/gog"), "username": "x"})
    put(tmp_path / "GOG Games/Stardew Valley/gameinfo", "Stardew Valley\n1.6\n1.6\nen-US\n1453375253\n1453375253\n")
    windows = tmp_path / "big disk/gog/Bannerlord"
    put(windows / "goggame-1.info", {"gameId": "1", "rootGameId": "1564781494", "name": "A DLC", "playTasks": []})
    put(windows / "goggame-1564781494.info", "﻿" + json.dumps({"gameId": "1564781494", "rootGameId": "1564781494", "name": "Mount & Blade II: Bannerlord",
                                                                    "playTasks": [{"path": "x.exe"}]}))
    folder(tmp_path / "GOG Games/no game here")
    rep = report(tmp_path)
    assert [(m.id, m.launcher_id, m.through) for m in rep.listed] == [("bannerlord", "1564781494", "GOG installer or Minigalaxy")]
    assert rep.not_listed == ["Stardew Valley"] and rep.problems == []


def test_itch_reads_what_butler_has_not_yet_moved_out_of_its_write_ahead_log(tmp_path):
    db = tmp_path / L.ITCH[0] / "db/butler.db"
    con = butler(db, (1, "Celeste Classic", "game", tmp_path / "itch/celeste"), (2, "Tiled", "tool", tmp_path / "itch/tiled"),
                 (3, "Rocket League", "game", tmp_path / "itch/rl"), wal=True)
    folder(tmp_path / "itch/celeste")
    try:
        assert (db.parent / "butler.db-wal").stat().st_size > 0
        before = {p.name: p.read_bytes() for p in db.parent.iterdir() if not p.name.endswith("-shm")}
        lib = read(tmp_path)
        assert others(lib) == [("itch", "1", "Celeste Classic", True, "itch"), ("itch", "3", "Rocket League", False, "itch")] and lib.problems == []
        assert before == {p.name: p.read_bytes() for p in db.parent.iterdir() if not p.name.endswith("-shm")}
        rep = G.match(lib, real_entries())
        assert rep.listed == [] and rep.not_listed == ["Celeste Classic"] and rep.unsure == ["Rocket League"]       # on itch.io anyone can use any title
    finally:
        con.close()


@pytest.mark.parametrize("rel", [L.FAUGUS[0], L.FAUGUS[1]])
def test_faugus_games_and_prefixes(tmp_path, rel):
    root = prefix(tmp_path / "Faugus/battle", reg_section(UNINSTALL + "Overwatch", DisplayName="Overwatch", InstallLocation="C:\\Games\\Overwatch",
                  UninstallString='"C:\\ProgramData\\Battle.net\\Agent\\Blizzard Uninstaller.exe" --lang=enUS --uid=prometheus --displayname="Overwatch"'))
    folder(root / "drive_c/Games/Overwatch")
    put(tmp_path / "games/dbd.exe", "")
    put(tmp_path / rel / "games.json", [
        {"gameid": "battle", "title": "Battle.net", "path": "x", "prefix": str(root), "runner": "Proton-GE"},
        {"gameid": "dead-by-daylight", "title": "Dead by Daylight", "path": str(tmp_path / "games/dbd.exe"), "prefix": str(tmp_path / "none")},
        {"gameid": "rl", "title": "RL", "path": "", "epic_app": "Sugar"}, {"gameid": "s", "title": "Elden", "steam_app": "1245620"},
        {"gameid": "z", "title": "Something else", "path": str(tmp_path / "games/gone.exe")}, 5])
    rep = report(tmp_path)
    assert {(m.id, m.launcher, m.by_name, m.through) for m in rep.listed} == {
        ("overwatch", "battlenet", True, "Battle.net, in Wine or Proton"), ("dead-by-daylight", "faugus", True, "Faugus Launcher"),
        ("rocket-league", "epic", False, "Faugus Launcher"), ("elden-ring", "steam", False, "Faugus Launcher")}
    assert rep.not_listed == ["Something else"] and rep.problems == []


def test_steam_shortcuts_count_only_when_the_list_knows_them(tmp_path):
    root = steam(tmp_path)
    put(tmp_path / "Apps/x.AppImage", "")
    exe = str(tmp_path / "Apps/x.AppImage")
    shortcuts(root, ("War Thunder", exe), ("Some editor", exe), ("Genshin Impact", str(tmp_path / "gone.exe")), ("Marathon", exe), ("Epic Games", exe))
    rep = report(tmp_path)
    assert [(m.id, m.through, m.by_name) for m in rep.listed] == [("war-thunder", "a shortcut you added to Steam", True)] and rep.not_listed == []
    assert rep.unsure == ["Marathon"] and rep.problems == []
    f = shortcuts(root, ("Fortnite", "/usr/bin/env"), ("Halo Infinite", exe))                      # streamed from the web: not on this PC
    f.write_bytes(f.read_bytes().replace(b"LaunchOptions\0\0", b"LaunchOptions\0--app=https://www.xbox.com/play/launch/x\0"))
    assert not report(tmp_path).listed


def test_prefixes_of_steams_shortcuts_are_read_and_those_of_steam_games_are_not(tmp_path):
    root = steam(tmp_path)
    for name, product in (("3819283746", "valorant.live"), ("NonSteamLaunchers", "league_of_legends.live"), ("1245620", "bacon.live")):
        p = prefix(root / "steamapps/compatdata" / name / "pfx")
        riot_product(p / "drive_c/ProgramData/Riot Games/Metadata", product)
    assert {o.id for o in read(tmp_path).others} == {"valorant.live", "league_of_legends.live"}


# --- inside a prefix ------------------------------------------------------------------------------------------------------------------------
def test_what_windows_launchers_installed_in_a_prefix(tmp_path):
    ea = lambda name, **kw: reg_section(UNINSTALL + "{" + name + "}", DisplayName=name, Publisher="Electronic Arts",  # noqa: E731
                                        **{"InstallLocation": f"C:\\Program Files\\EA Games\\{name}\\", **kw})
    root = prefix(
        tmp_path / ".wine", reg_section(INSTALLS + "4932", InstallDir="C:/Program Files (x86)/Ubisoft/games/The Division 2/"),
        reg_section(INSTALLS + "1", InstallDir="D:/Ubi/Assassin’s Creed/"), reg_section(INSTALLS + "569", InstallDir="C:/gone/For Honor"),
        reg_section(UNINSTALL + "Uplay Install 1", DisplayName="Assassin’s Creed®", Publisher="Ubisoft"),
        ea("Battlefield™ 6", InstallLocation="C:\\program files\\ea games\\BATTLEFIELD 6"), ea("The Sims™ 4"), ea("EA app", InstallLocation="C:\\EA\\EA Desktop"),
        ea("F1 25", InstallLocation="C:\\gone"),
        reg_section(UNINSTALL + "1564781494_is1", DisplayName="Mount & Blade II: Bannerlord", InstallLocation="C:\\GOG Games\\Bannerlord\\"),
        reg_section(UNINSTALL + "Battle.net", DisplayName="Battle.net", InstallLocation="C:\\bnet",
                    UninstallString='"C:\\Blizzard Uninstaller.exe" --uid=battle.net'),
        reg_section(UNINSTALL + "VC", DisplayName="Microsoft Visual C++ 2022 X64"), reg_section(UNINSTALL + "Tarkov", DisplayName="Escape from Tarkov",
                                                                                            InstallLocation="Z:" + folder(tmp_path / "Tarkov")),
        user=reg_section("Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\roblox-player", DisplayName="Roblox"))
    disk = tmp_path / "disk"
    (root / "dosdevices/d:").symlink_to(disk)
    for d in ("drive_c/Program Files (x86)/Ubisoft/games/The Division 2", "drive_c/Program Files/EA Games/Battlefield 6", "drive_c/EA/EA Desktop",
              "drive_c/Program Files/EA Games/The Sims™ 4", "drive_c/bnet"):
        folder(root / d)
    folder(disk / "Ubi/Assassin’s Creed")
    put(root / "drive_c/GOG Games/Bannerlord/goggame-1564781494.info", {"gameId": "1564781494", "name": "Bannerlord", "playTasks": [{}]})
    rep = report(tmp_path)
    assert {(m.id, m.launcher, m.by_name) for m in rep.listed} == {
        ("the-division-2", "ubisoft", False), ("battlefield-6", "ea", True), ("bannerlord", "gog", False), ("escape-from-tarkov", "windows", True),
        ("roblox", "windows", True)}
    assert rep.not_listed == ["Assassin’s Creed®", "The Sims™ 4"] and rep.problems == []


def test_windows_paths_in_a_prefix(tmp_path):
    root = prefix(tmp_path / "p")
    folder(root / "drive_c/Program Files/X")
    assert L.windows_path(root, "c:\\PROGRAM FILES\\x") == root / "drive_c/Program Files/X" == L.windows_path(root, '"C:/Program Files//X/"')
    assert L.windows_path(root, "Z:\\tmp") == root / "dosdevices/z:/tmp" and L.windows_path(root, "C:\\..\\..\\etc") is None
    assert [L.windows_path(root, x) for x in ("", None, 5, "/etc", "C:", "\\\\server\\x", "C:\\a\0b")] == [None, None, None, None, root / "drive_c", None, None]


def test_a_game_that_epic_installed_in_a_prefix_and_whose_folder_is_gone(tmp_path):
    root = prefix(tmp_path / ".wine")
    items = root / "drive_c/ProgramData/Epic/EpicGamesLauncher/Data/Manifests"
    epic_item(items, "A", AppName="0" * 32, DisplayName="Rocket League", CatalogNamespace="9773aa1aa54f4f7b80e44bef04986cea", InstallLocation="C:\\gone")
    epic_item(items, "B", AppName="B", DisplayName="Alan Wake 2", InstallLocation="Z:" + folder(tmp_path / "aw2"))
    rep = report(tmp_path)
    assert [(m.id, m.fully_installed) for m in rep.listed] == [("rocket-league", False)] and rep.not_listed == ["Alan Wake 2"]


# --- recognising a game by its name (D-200) -------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("name, ids", [
    ("Grand Theft Auto V Legacy", []), ("Grand Theft Auto V", []), ("Grand Theft Auto V Enhanced", ["gta-online"]), ("Tom Clancy's The Division", []),
    ("Tom Clancy’s The Division® 2", ["the-division-2"]), ("Tom Clancy's Rainbow Six® Siege", ["rainbow-six-siege-x"]), ("VALORANT", ["valorant"]),
    ("Marathon", []), ("Rust", []), ("Squad", []), ("Hunger", []), ("skate.", []), ("The Crew", []), ("The Crew™ 2", ["the-crew-2"]),
    ("MARVEL Tokon: Fighting Souls", ["marvel-tokon"]), ("Mount and Blade II - Bannerlord", ["bannerlord"]), ("Destiny", []), ("Halo", []), ("???", []), ("", []),
    ("D2", []), ("FIFA", []), ("Dead by Daylight 2", []), ("Not Dead by Daylight", [])])
def test_only_a_whole_name_that_says_enough_is_recognised(name, ids):
    app = G.OtherApp("lutris", "x", name, through="lutris")
    by_name = G.name_index(real_entries())
    assert [e["id"] for e in G.find_other(app, {}, {}, by_name)[0]] == ids


def test_a_title_of_one_word_counts_in_a_stores_own_list_only():
    entries = [entry("rust", title="Rust"), entry("two", title="Two Words"), entry("same", title="Two words!")]
    by_name = G.name_index(entries)
    find = lambda name, **kw: [e["id"] for e in G.find_other(G.OtherApp("epic", "x", name, **kw), {}, {}, by_name)[0]]  # noqa: E731
    assert find("Rust") == [] and find("RUST®", store_title=True) == ["rust"] and find("two  words") == ["two", "same"]
    assert G.find_other(G.OtherApp("itch", "x", "Two Words", store_title=True), {}, {}, by_name) == ([], False)


def test_the_listed_ids_and_names_are_unique_and_known(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("gen_game_matrix", Path(__file__).resolve().parents[1] / "bench/gen_game_matrix.py")
    M = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(M)
    assert M.validate_launchers(real_entries()) == []
    bad = M.validate_launchers([entry("a", launcher_ids={"epic": ["x"]}, other_names=["Same Name"]), entry("b", launcher_ids={"epic": ["x"]}, title="Same name"),
                                entry("c", launcher_ids={"origin": ["x"]}), entry("d", launcher_ids={"ubisoft": [635]}), entry("e", other_names=["?!"]),
                                entry("f", launcher_ids=[]), entry("g", other_names=[2042])])
    assert len(bad) == 7 and "the epic id 'x' is also a's" in bad[0] and "'Same name' is also a's" in bad[1]


# --- files that are broken, hostile or slow -------------------------------------------------------------------------------------------------
def test_broken_files_of_every_launcher_are_problems_never_errors(tmp_path):
    root, home = steam(tmp_path), tmp_path
    bad = [home / L.EPIC_LINUX[0] / "installations.jsonl", home / L.HEROIC[0] / "gog_store/installed.json", home / L.HEROIC[0] / "sideload_apps/library.json",
           home / L.LUTRIS_DATA[0] / "pga.db", home / L.ITCH[0] / "db/butler.db", home / L.FAUGUS[0] / "games.json",
           home / L.BOTTLES[0] / "bottles/x/bottle.yml", home / L.MINIGALAXY[0] / "config.json", root / "userdata/1/config/shortcuts.vdf"]
    prefix(home / ".wine")
    for content in (b"", b"\0" * 5000, b"\xff\xfe" * 500, b"[" * 100000, b"{}", b"[]", b"null", b'{"installed": 5, "games": {"a": []}}', b"SQLite format 3\0" + b"\1" * 4080,
                    b"\0shortcuts\0" + b"\0a\0" * 200, b"\0shortcuts\0\1x\0y\0", b"a: &a [*a]", b"- !!python/object/apply:os.system [x]"):
        for p in bad:
            put(p, content)
        put(home / ".wine/system.reg", b"[Software\\\\Wow6432Node\\\\Ubisoft\\\\Launcher\\\\Installs\\\\1]" + content + b"\n" + content)
        rep = G.match(read(home), real_entries(), "protected")
        assert rep.listed == [] and all(str(home) not in p and len(p) <= G.MAX_TEXT + 3 for p in rep.problems), content[:20]
    for p in bad:                                                           # a folder, a link and a pipe where the file belongs
        p.unlink()
        p.mkdir()
    read(home)
    for p in bad:
        p.rmdir()
        p.symlink_to("/etc/hostname")
    assert all("cannot open" in p or "/bottles/x" in p for p in read(home).problems) and len(read(home).problems) == len(bad)
    for p in bad:
        p.unlink()
        os.mkfifo(p)
    read(home)


def test_a_registry_file_made_to_be_slow_is_read_quickly(tmp_path):
    root = prefix(tmp_path / ".wine")
    for piece in (b"[Software\\\\Microsoft\\\\Windows\\\\CurrentVersion\\\\Uninstall\\\\", b"[Software\\\\Ubisoft\\\\Launcher\\\\Installs\\\\1]", b'"a"="b\n'):
        (root / "system.reg").write_bytes(b"[Software\\\\Ubisoft\\\\Launcher\\\\Installs\\\\1]\n" + piece * (8 * 1024 * 1024 // len(piece)))
        start = time.monotonic()
        assert read(tmp_path).others == [] and time.monotonic() - start < 15


def test_a_database_whose_view_never_ends_is_given_up(tmp_path):
    db = tmp_path / L.LUTRIS_DATA[0] / "pga.db"
    db.parent.mkdir(parents=True)
    con = sqlite3.connect(db)
    con.execute("CREATE VIEW games AS WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) SELECT i AS name, i < 0 AS installed FROM n")
    con.commit()
    con.close()
    lib = read(tmp_path)
    assert lib.others == [] and lib.problems == ["~/.local/share/lutris/pga.db: no table of games"]
    with L.database(db, 0.3) as con:                                         # and a query that never ends is stopped, whatever it is
        start = time.monotonic()
        with pytest.raises(sqlite3.OperationalError, match="interrupted"):
            con.execute("SELECT * FROM games WHERE installed = 1").fetchone()
        assert time.monotonic() - start < 15


def test_when_the_time_is_over_the_rest_is_named_and_what_was_read_counts(tmp_path, monkeypatch):
    epic_linux(tmp_path, epic_record(1, "Fortnite", folder(tmp_path / "Fortnite")))
    for i in range(3):
        prefix(tmp_path / f"Games/umu/{i}")
    clock = [0.0]
    monkeypatch.setattr(L.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(L, "read_prefix", lambda r, root: (clock.__setitem__(0, clock[0] + 1), r.tick()))
    lib = read(tmp_path, seconds=1.5)
    assert [o.id for o in lib.others] == ["Fortnite"] and "2 of 3 Wine prefixes were not read" in lib.problems[-1]
    monkeypatch.setattr(L, "read_lutris", lambda r: (clock.__setitem__(0, clock[0] + 5), r.tick()))
    lib = read(tmp_path, seconds=1.5)
    assert [o.id for o in lib.others] == ["Fortnite"] and "read: Lutris, Faugus Launcher, GOG, itch, Bottles, Steam's shortcuts, Wine prefixes" in lib.problems[-1]


def test_reading_leaves_no_file_behind(tmp_path, monkeypatch):
    import tempfile
    temp = tmp_path / "temp"
    temp.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(temp))
    lutris(tmp_path, {"name": "League of Legends"})
    before = sorted(p for p in tmp_path.rglob("*"))
    assert report(tmp_path).listed and sorted(p for p in tmp_path.rglob("*")) == before


# --- what the player sees -------------------------------------------------------------------------------------------------------------------
def test_cli_names_the_launcher_and_how_a_game_was_recognised(user, capsys, tmp_path):  # noqa: F811
    manifest(steam(tmp_path), 1245620, "ELDEN RING")
    epic_linux(tmp_path, epic_record(1, "Fortnite", folder(tmp_path / "Fortnite")))
    lutris(tmp_path, {"name": "Rainbow Six Siege"}, {"name": "Stardew Valley", "runner": "linux"}, {"name": "War Thunder", "runner": "linux"})
    rc, out, _ = run(capsys, "--home", str(tmp_path))
    assert rc == 0 and "Read: Steam; Epic Games Launcher for Linux; Lutris." in out and str(tmp_path) not in out
    assert "  Fortnite, anti-cheat: Easy Anti-Cheat, BattlEye  [Epic Games Launcher for Linux]\n" in out
    assert '  [Lutris; recognised by its name, "Rainbow Six Siege"]\n' in out and "  [Lutris; recognised by its name]\n" in out
    assert "  ELDEN RING, anti-cheat: Easy Anti-Cheat\n" in out and "Not on TGOS's list (1)" in out
    d = json.loads(run(capsys, "--home", str(tmp_path), "--json")[1])
    assert {(m["id"], m["launcher"], m["through"], m["by_name"]) for m in d["listed"]} == {
        ("fortnite", "epic", "Epic Games Launcher for Linux", False), ("elden-ring", "steam", "", False),
        ("rainbow-six-siege-x", "lutris", "Lutris", True), ("war-thunder", "lutris", "Lutris", True)}


def test_cli_find_says_whether_the_game_is_installed_and_with_what(user, capsys, tmp_path):  # noqa: F811
    root = steam(tmp_path)
    manifest(root, 730, "Counter-Strike 2")
    lutris(tmp_path, {"name": "League of Legends"}, {"name": "Counter-Strike 1.6"}, {"name": "Once Human", "directory": str(tmp_path / "gone")})
    rc, out, _ = run(capsys, "--home", str(tmp_path), "--find", "league of")
    assert rc == 0 and "Installed on this PC: Lutris; recognised by its name." in out and "not on TGOS's list" not in out
    rc, out, _ = run(capsys, "--home", str(tmp_path), "--find", "counter strike")
    assert rc == 0 and "Installed on this PC: Steam." in out and 'On this PC: played through "Counter-Strike 2".' in out
    assert 'Installed on this PC, and not on TGOS\'s list: "Counter-Strike 1.6"' in out
    assert f"On this PC, {G.NOT_WHOLE}: Lutris" in run(capsys, "--home", str(tmp_path), "--find", "once human")[1]
    assert "On this PC" not in run(capsys, "--home", str(tmp_path), "--find", "fortnite")[1].replace("Installed on this PC", "On this PC")
    d = json.loads(run(capsys, "--home", str(tmp_path), "--find", "counter", "--json")[1])
    assert {g["id"]: (g["installed"] or {}).get("through") for g in d["found"]} == {"counter-strike-2": "", "counter-strike-2-faceit": ""}
    assert d["installed_not_listed"] == ["Counter-Strike 1.6"]
    rc, out, _ = run(capsys, "--home", str(tmp_path), "--find", "1.6")
    assert rc == 1 and "No game on TGOS's list matches" in out


def test_the_dashboard_names_the_launcher(tmp_path):
    from test_games_library import dashboard
    lutris(tmp_path, {"name": "League of Legends"})
    legendary(tmp_path, Fortnite="Fortnite")
    gv = dashboard(read(tmp_path)).games
    mine = {g.id: g for g in gv.items if g.on_this_pc}
    assert {i: g.installed_as for i, g in mine.items()} == {"fortnite": "Heroic", "league-of-legends": "Lutris; recognised by its name"}
    assert mine["fortnite"].advice.endswith(G.not_epics_way("heroic"))                                    # the same words as `tgos games`
    assert "Lutris" in dashboard(G.Library()).games.library.message and "not read yet" not in dashboard(G.Library()).games.library.message


def test_the_windows_precheck_needs_no_other_reader():
    """tools/check-windows-pc.py carries games.py alone; nothing in it may import tgos.launchers unless other_launchers is asked for."""
    import subprocess
    import sys
    code = ("import sys; from pathlib import Path; from tgos import games as G; sys.modules['tgos.launchers'] = None; "
            "G.match(G.read_library(Path('/nonexistent'), roots=[], other_launchers=False), []); print('ok')")
    r = subprocess.run([sys.executable, "-c", code], env={**os.environ, "PYTHONPATH": str(Path(G.__file__).parents[1])}, capture_output=True, text=True)
    assert r.stdout == "ok\n", r.stderr


# --- the independent review's findings (evidence/games/launchers-2026-12-22/review.md) -------------------------------------------------------------
def test_r1_a_slow_launcher_does_not_cost_steams_games(tmp_path, monkeypatch):
    from tgos.dashboard import sources as S
    assert L.READ_SECONDS <= S.LIBRARY_SECONDS / 2
    manifest(steam(tmp_path), 1245620, "ELDEN RING")
    gate = threading.Event()
    monkeypatch.setattr(L, "read_lutris", lambda r: gate.wait(60))
    lib, note = S.read_library_in_time(str(tmp_path), seconds=2)
    gate.set()
    assert [a.name for a in lib.apps] == ["ELDEN RING"] and lib.folders == ["~/.local/share/Steam"] and "Only Steam's games are shown" in note
    monkeypatch.undo()
    lib, note = S.read_library_in_time(str(tmp_path), seconds=30)
    assert [a.name for a in lib.apps] == ["ELDEN RING"] and note == ""


def test_r2_the_newer_epic_launcher_for_windows_in_a_prefix(tmp_path):
    root = prefix(tmp_path / ".wine")
    base = root / "drive_c/users/steamuser/AppData/Local/com.epicgames.eglv2"
    where = lambda n: (folder(root / "drive_c/Epic" / n), f"C:\\Epic\\{n}")[1]  # noqa: E731
    space = "9773aa1aa54f4f7b80e44bef04986cea"
    records = [epic_record(1, "Fortnite", where("Fortnite"), namespace="fn"), epic_record(2, "0" * 32, where("xyz"), namespace="other"),
               epic_record(3, "Gone", "C:\\Epic\\Gone"), {**epic_record(4, "x", where("x")), "installationId": "overlay"}, epic_record(5, "1" * 32, where("dbd"))]
    put(base / "installations.jsonl", "".join(json.dumps(r) + "\n" for r in records))
    app = lambda space, art, title, name: {"recordType": "APPLICATION", "relationshipId": f"{space}:{'a' * 32}:{art}", "title": title, "appId": {"appName": name}}  # noqa: E731
    put(base / "cache/prod/account/0123/library-cache.json", {"data": [{"records": [app("other", "0" * 32, "Alan Wake 2", "Heron"), 5,
                                                                                    app("ns", "1" * 32, "Dead by Daylight", "Brill")]}]})
    rep = report(tmp_path)
    assert [(m.id, m.launcher_id, m.through) for m in rep.listed] == [("fortnite", "Fortnite", G.PROGRAMS["epic-wine"]), ("dead-by-daylight", "Brill", G.PROGRAMS["epic-wine"])]
    assert rep.not_listed == ["Alan Wake 2", "Gone"] and rep.problems == [] and space not in str(rep.to_dict())


def test_r3_a_game_that_lutris_imported_is_there_only_if_its_launcher_says_so(tmp_path):
    root = prefix(tmp_path / "Games/epic", reg_section(UNINSTALL + "x", DisplayName="The Sims™ 4", Publisher="Electronic Arts", InstallLocation="C:\\Sims"))
    folder(root / "drive_c/Sims")
    items = root / "drive_c/ProgramData/Epic/EpicGamesLauncher/Data/Manifests"
    epic_item(items, "A", AppName="Sugar", DisplayName="Rocket League", InstallLocation="Z:" + folder(tmp_path / "rl"))
    epic_item(items, "B", AppName="Salt", DisplayName="Celeste", InstallLocation="Z:" + folder(tmp_path / "ce"))      # a title: it is not one of the others
    row = lambda name, service, sid: {"name": name, "service": service, "service_id": sid, "directory": str(root), "config": json.dumps({"game": {"prefix": str(root)}})}  # noqa: E731
    lutris(tmp_path, row("Rocket League", "egs", "Sugar"), row("Fortnite", "egs", "Fortnite"), row("The Sims 4", "ea_app", "123"), row("FOR HONOR", "ubisoft", "space"))
    rep = report(tmp_path)
    assert {(m.id, m.fully_installed) for m in rep.listed} == {("rocket-league", True), ("fortnite", False), ("for-honor", False)}
    assert rep.not_listed == ["Celeste", "The Sims™ 4"]                                                             # once, from the EA app's own entry


def test_r3_a_lutris_game_whose_program_is_gone_and_the_dashboard_says_so(tmp_path):
    from test_games_library import dashboard
    lutris(tmp_path, {"name": "League of Legends", "directory": "", "config": "game:\n  exe: /gone/League.exe\n"},
           {"name": "War Thunder", "runner": "linux", "config": f"game:\n  exe: {put(tmp_path / 'wt/launcher', '')}\n"})
    rep = report(tmp_path)
    assert {(m.id, m.fully_installed) for m in rep.listed} == {("league-of-legends", False), ("war-thunder", True)}
    gv = dashboard(read(tmp_path)).games
    assert {g.id: g.whole for g in gv.items if g.on_this_pc} == {"league-of-legends": False, "war-thunder": True}
    assert gv.library.message.startswith("2 of the 2 games found on this PC are on")


def test_r4_a_game_found_only_in_the_registry_is_found(user, capsys, tmp_path):  # noqa: F811
    root = prefix(tmp_path / ".wine", reg_section(INSTALLS + "635", InstallDir="C:/R6"))
    folder(root / "drive_c/R6")
    rc, out, _ = run(capsys, "--home", str(tmp_path))
    assert rc == 0 and "Read: Ubisoft Connect, in Wine or Proton." in out and "No game library" not in out
    prefix(tmp_path / ".wine", user=reg_section(UNINSTALL.replace("Wow6432Node\\", "") + "r", DisplayName="Roblox"))
    rc, out, _ = run(capsys, "--home", str(tmp_path))
    assert rc == 0 and "Read: a Windows program in Wine or Proton." in out


def test_r5_a_name_that_says_too_little_is_not_called_unknown(user, capsys, tmp_path):  # noqa: F811
    lutris(tmp_path, {"name": "Rust"}, {"name": "Squad"}, {"name": "Stardew Valley"})
    out = run(capsys, "--home", str(tmp_path))[1]
    assert f'{G.UNSURE}:\n  "Rust"; "Squad"\n' in out and "Not on TGOS's list (1)" in out
    out = run(capsys, "--home", str(tmp_path), "--find", "rust")[1]
    assert "TGOS cannot tell whether it is this game" in out and "not on TGOS's list" not in out


def test_r8_epic_games_that_another_launcher_installs_for_heroic(tmp_path):
    h = heroic(tmp_path)
    put(h / "legendaryConfig/legendary/third-party-installed.json", [["f9b5d1f1a85e4a63acd3a4471cafed29", "Windows"], ["abc", "Windows"], "x", []])
    put(h / "legendaryConfig/legendary/metadata/abc.json", {"app_name": "abc", "app_title": "FOR HONOR™", "metadata": {"namespace": "sundrop"}})
    root = prefix(tmp_path / "p", reg_section(INSTALLS + "5487", InstallDir="C:/rr"))
    folder(root / "drive_c/rr")
    put(h / "GamesConfig/abc.json", {"abc": {"winePrefix": str(root)}})
    rep = report(tmp_path)
    assert {(m.id, m.launcher, m.by_name) for m in rep.listed} == {("skull-and-bones", "epic", False), ("for-honor", "epic", False), ("riders-republic", "ubisoft", False)}


@pytest.mark.parametrize("content, why", [
    (b"External_Programs: {" + b"a: 1, " * 60000 + b"}", "too large"), (b"[" * 500, "nested deeper")],
    ids=["too-large", "too-deep"])
def test_r9_a_small_yaml_file_cannot_fill_the_memory(tmp_path, content, why):
    p = put(tmp_path / "x.yml", content)
    with pytest.raises(G.VdfError, match=why):
        L.read_yaml(p)


def test_r9_a_database_cannot_fill_the_memory_and_long_lists_are_quick(tmp_path):
    db = tmp_path / L.ITCH[0] / "db/butler.db"
    con = butler(db, (1, "x", "game", tmp_path))
    con.execute("DROP TABLE games")
    con.execute("CREATE TABLE games (id INTEGER PRIMARY KEY, classification, title AS (CAST(zeroblob(200000000) AS TEXT)))")
    con.execute("INSERT INTO games VALUES (1, 'game')")
    con.commit()
    con.close()
    lib = read(tmp_path)                                                     # zeroblob: printf() gives an error or NULL, by SQLite's version
    assert lib.others == [] and "not a readable database: string or blob too big" in lib.problems[0]
    with L.database(db, 5) as con:
        assert con.getlimit(sqlite3.SQLITE_LIMIT_LENGTH) == L.MAX_DB_VALUE
    db.unlink()
    epic_linux(tmp_path, *(epic_record(i, f"app{i}", "/x") for i in range(4000)))
    start = time.monotonic()
    assert len(read(tmp_path).others) == 4000 and time.monotonic() - start < 15


def test_r12_only_epics_own_linux_launcher_gets_no_note(tmp_path):
    for program in G.PROGRAMS:
        lib = G.Library(others=[G.OtherApp("epic", "Fortnite", "Fortnite", through=program)])
        (m,) = G.match(lib, real_entries()).listed
        assert ("another way" in m.advice.text) == (program != "epic-linux")


@pytest.mark.parametrize("service, store, runner", [("zoomplatform", "zoom", "wine"), ("humblebundle", "humble", "linux"), ("itchio", "itch", "linux"),
                                                    ("amazon", "amazon", "wine"), ("steamwindows", "steam", "wine"), ("ea_app", "ea", "wine"), ("ubisoft", "ubisoft", "wine")])
def test_r13_lutris_store_names(tmp_path, service, store, runner):
    lutris(tmp_path, {"name": "Rust", "service": service, "service_id": "252490", "runner": runner})
    lib = read(tmp_path)
    assert [(o.launcher, o.id) for o in lib.others] == [(store, "252490")]
    assert [m.id for m in G.match(lib, real_entries()).listed] == (["rust"] if store in ("steam", "amazon", "ea", "ubisoft") else [])


@pytest.mark.parametrize("store, installed, cache", L.HEROIC_STORES)
def test_r18_each_of_heroics_stores(tmp_path, store, installed, cache):
    h = heroic(tmp_path)
    put(h / installed, {"installed": [{"appName": "1245620", "install_path": folder(tmp_path / "x")}]})
    put(h / f"store_cache/{cache}_library.json", {"games": [{"app_name": "1245620", "title": "Some Title"}]})
    lib = read(tmp_path)
    assert others(lib) == [(store, "1245620", "Some Title", True, "heroic")]
    if store == "steam":                                                      # a Steam game is found once, also when Steam lists it too
        manifest(steam(tmp_path), 1245620, "ELDEN RING")
        rep = report(tmp_path)
        assert [(m.id, m.through) for m in rep.listed] == [("elden-ring", "")] and rep.games_listed == 1 and rep.other_launchers == []


def test_r18_heroics_itch_games_and_a_folder_of_ones_own(tmp_path):
    con = butler(heroic(tmp_path) / "itchio_config/butler.db", (7, "A Game", "game", tmp_path / "gone/a"))
    con.execute("UPDATE caves SET custom_install_folder = ?", (folder(tmp_path / "own"),))
    con.commit()
    con.close()
    assert others(read(tmp_path)) == [("itch", "7", "A Game", True, "heroic")]


def test_r18_small_things_in_a_prefix(tmp_path):
    """GOG Galaxy's folder, an add-on that has a task of its own, a text value that Windows expands, a game's prefix found by its program."""
    root = prefix(tmp_path / "deep/prefix", reg_section(INSTALLS + "569", InstallDir="C:/fh").replace('"InstallDir"="', '"InstallDir"=str(2):"'),
                  reg_section(UNINSTALL + "u", DisplayName="Ubisoft Connect"), reg_section(UNINSTALL + "h", DisplayName="Epic Games Launcher"))
    folder(root / "drive_c/fh")
    game = root / "drive_c/Program Files (x86)/GOG Galaxy/Games/B"
    put(game / "goggame-0.info", {"gameId": "7", "name": "A soundtrack"})                                # nothing to start in it
    put(game / "goggame-1.info", {"gameId": "1", "rootGameId": "1564781494", "name": "DLC", "playTasks": [{}]})
    put(game / "goggame-2.info", {"gameId": "1564781494", "rootGameId": "1564781494", "name": "B", "playTasks": [{}]})
    exe = put(root / "drive_c/x/game.exe", "")
    put(heroic(tmp_path) / "sideload_apps/library.json", {"games": [{"app_name": "a", "title": "Mine", "install": {"executable": str(exe), "platform": "Windows"}}]})
    rep = report(tmp_path)
    assert {m.id for m in rep.listed} == {"for-honor", "bannerlord"} and rep.not_listed == ["Mine"] and rep.unsure == []
    assert L.wine_root(tmp_path / "deep") == root and [o.id for o in read(tmp_path).others if o.launcher == "windows"] == []


def test_r15_a_journal_that_goes_while_it_is_copied_and_one_that_stays(tmp_path, monkeypatch):
    db = lutris(tmp_path, {"name": "League of Legends"})
    journal = put(db.with_name("pga.db-journal"), b"x" * 600)
    real = G.read_small
    calls = []

    def small(path, *a):
        if path == journal and not calls:
            calls.append(path)
            journal.unlink()                                                 # the change was complete in this moment
        return real(path, *a)

    monkeypatch.setattr(G, "read_small", small)
    lib = read(tmp_path)
    assert calls and [o.name for o in lib.others] == ["League of Legends"] and lib.problems == []
    monkeypatch.undo()
    db.unlink()
    con = sqlite3.connect(db, isolation_level=None)                          # a change that the launcher has begun and not finished: the old state counts
    con.execute(f"CREATE TABLE games ({LUTRIS_COLUMNS})")
    con.execute("INSERT INTO games (name, slug, runner, installed) VALUES ('League of Legends', 'lol', 'wine', 1)")
    con.execute("PRAGMA cache_size=1")
    con.execute("BEGIN EXCLUSIVE")
    con.execute("UPDATE games SET installed = 0")
    con.execute("CREATE TABLE filler (x)")
    con.executemany("INSERT INTO filler VALUES (?)", [("y" * 3000,)] * 200)
    try:
        assert journal.stat().st_size > 512
        assert [o.name for o in read(tmp_path).others] == ["League of Legends"]
    finally:
        con.execute("ROLLBACK")
        con.close()


def test_a_database_that_changes_while_it_is_copied_is_copied_again(tmp_path, monkeypatch):
    db = lutris(tmp_path, {"name": "Fortnite", "slug": "fortnite"})
    real = G.read_small
    calls = []

    def small(path, *a):
        data = real(path, *a)
        if path == db:
            calls.append(path)
            if len(calls) == 1:                                              # the launcher adds a game right after the first copy was read
                con = sqlite3.connect(db)
                con.execute("INSERT INTO games (name, slug, runner, installed) VALUES ('League of Legends', 'league-of-legends', 'wine', 1)")
                con.commit()
                con.close()
        return data

    monkeypatch.setattr(G, "read_small", small)
    assert sorted(o.name for o in read(tmp_path).others) == ["Fortnite", "League of Legends"] and len(calls) == 2


def test_a_folder_name_that_is_no_unicode_is_shown_with_a_sign(tmp_path):
    path = tmp_path / "GOG Games"
    path.mkdir()
    os.mkdir(os.fsencode(path) + b"/caf\xe9")
    put(Path(os.fsdecode(os.fsencode(path) + b"/caf\xe9")) / "goggame-5.info", {"gameId": "5", "playTasks": [{}]})
    assert report(tmp_path).not_listed == ["caf?"]


def test_the_windows_precheck_reads_epics_newer_list(tmp_path):
    import importlib.util
    spec = importlib.util.spec_from_file_location("precheck", Path(__file__).resolve().parents[1] / "tools/check-windows-pc.py")
    M = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(M)
    put(tmp_path / "eglv2/installations.jsonl", json.dumps(epic_record(1, "Fortnite", folder(tmp_path / "Fortnite"))) + "\n")
    rep = G.match(M.read_games({"epic_log": str(tmp_path / "eglv2")}, tmp_path), real_entries())
    lines, counts = M.assess_games(rep)
    assert counts["verified"] == 1 and any("Fortnite (anti-cheat" in x for x in lines) and "another way" not in rep.listed[0].advice.text


# --- the second look at the fixes (review.md, part 2) ----------------------------------------------------------------------------------------------
def test_s1_an_emoji_in_a_windows_path_and_a_half_one(tmp_path):
    """Wine writes a character beyond U+FFFF as two \\x parts; a half one is no file name of this system, and no reason to stop."""
    section = lambda key, name, where: reg_section(UNINSTALL + key, DisplayName=name, UninstallString="Blizzard Uninstaller.exe --uid=" + key).replace(  # noqa: E731
        '"Version"', f'"InstallLocation"="C:\\\\Games\\\\{where}"\n"Version"')
    root = prefix(tmp_path / ".wine", section("a", "One", "\\xd83d\\xde00\\\\One"), section("b", "Two", "\\xd83d\\\\Two"))
    folder(root / "drive_c/Games/\U0001f600/One")
    item = put(root / "drive_c/ProgramData/Epic/EpicGamesLauncher/Data/Manifests/a.item",
               '{"AppName": "X", "DisplayName": "Y", "InstallLocation": "C:\\\\\\ud800\\\\x"}')
    put(tmp_path / L.MINIGALAXY[0] / "config.json", '{"install_dir": "/\\ud800"}')
    epic_linux(tmp_path, epic_record(1, "Fortnite", "/\ud800/x"))
    lib = read(tmp_path)
    assert item.is_file() and lib.problems == []
    assert others(lib) == [("battlenet", "a", "One", True, "battlenet-wine"), ("epic", "Fortnite", "x", False, "epic-linux"), ("epic", "X", "Y", False, "epic-wine")]


@pytest.mark.parametrize("value", ["!!bool foo", '!!int ""', "!!timestamp foo", ":".join("1" * 300) + ".5", ":".join("1" * 100000), "9" * 5000, "2026-13-45"],
                         ids=["bool", "int", "timestamp", "sexagesimal", "long-sexagesimal", "long-number", "date"])
def test_s1_a_yaml_value_of_a_wrong_type_is_text(tmp_path, value):
    assert L.read_yaml(put(tmp_path / "a.yml", f"a: {value}\nb: true\nc: null\nd: 'true'\ne:\n")) == {
        "a": value.split(" ")[-1].strip('"'), "b": True, "c": None, "d": "true", "e": None}


def test_s1_a_merge_key_copies_nothing(tmp_path):
    assert L.read_yaml(put(tmp_path / "a.yml", "a: &a {x: 1}\nb: {<<: [*a, *a]}")) == {"a": {"x": "1"}, "b": {"<<": [{"x": "1"}] * 2}}


def test_s1_whatever_goes_wrong_in_one_launcher_the_others_are_read(tmp_path, monkeypatch):
    from tgos.dashboard import sources as S
    manifest(steam(tmp_path), 1245620, "ELDEN RING")
    prefix(tmp_path / ".wine")
    lutris(tmp_path, {"name": "League of Legends"})

    def broken(*a):
        raise KeyError(f"{'x' * at}{tmp_path}/x\x1b[2J")

    monkeypatch.setattr(L, "read_heroic", broken)
    monkeypatch.setattr(L, "read_prefix", broken)
    for at in range(0, 320, 5):                                              # wherever a long message is cut, the home directory is not in it
        lib = read(tmp_path)
        assert [a.name for a in lib.apps] == ["ELDEN RING"] and [o.name for o in lib.others] == ["League of Legends"]
        assert [p.split(": not")[0] for p in lib.problems] == ["Heroic", "~/.wine"] and "\x1b" not in str(lib.problems)
        assert str(tmp_path)[:15] not in str(lib.problems)
    at = 0
    monkeypatch.setattr(L, "read_all", broken)
    lib, note = S.read_library_in_time(str(tmp_path), seconds=30)
    assert [a.name for a in lib.apps] == ["ELDEN RING"] and note.startswith("Only Steam's games are shown: the lists of the other launchers could not be read: KeyError") and str(tmp_path) not in note


def test_s2_a_long_path_that_leads_nowhere_costs_no_time(tmp_path):
    where = "C:" + "\\a" * 20000
    prefix(tmp_path / ".wine", *(reg_section(UNINSTALL + str(i), DisplayName=f"Game {i}", InstallLocation=where) for i in range(100)))
    start = time.monotonic()
    lib = read(tmp_path, seconds=1.5)
    assert lib.others == [] and time.monotonic() - start < 15                    # it was minutes
    root = prefix(tmp_path / "x")
    assert L.windows_path(root, "C:\\WINDOWS\\Gone\\a") == root / "drive_c/windows/Gone/a"


def test_s2_the_clock_is_looked_at_between_a_prefixs_entries(tmp_path, monkeypatch):
    root = prefix(tmp_path / "p", *(reg_section(UNINSTALL + str(i), InstallLocation="C:\\g") for i in range(9)))
    clock = [0.0]
    monkeypatch.setattr(L.time, "monotonic", lambda: clock[0])
    r = L.Reader(tmp_path, G.Library(), [], 5)
    looked = []
    monkeypatch.setattr(L, "windows_path", lambda *a: looked.append(clock.__setitem__(0, clock[0] + 2)))
    with pytest.raises(L.OutOfTime):
        L.read_prefix_lists(r, root)
    assert len(looked) == 3


@pytest.mark.parametrize("name", ["games", "caves", "install_locations"])
def test_s3_a_view_in_place_of_a_table_is_refused(tmp_path, name):
    """A view can hold an endless query, which filled the disk with SQLite's own temporary file."""
    con = butler(tmp_path / L.ITCH[0] / "db/butler.db", (1, "A Game", "game", tmp_path))
    con.execute(f"ALTER TABLE {name} RENAME TO t")
    con.execute(f"CREATE VIEW {name} AS SELECT * FROM t")
    con.commit()
    con.close()
    lib = read(tmp_path)
    assert lib.others == [] and lib.problems == ["~/.config/itch/db/butler.db: no tables of games"]


def test_s9_a_table_with_too_much_text_is_given_up(tmp_path):
    lutris(tmp_path, *({"name": f"Game {i}", **{c: "x" * 4000 for c in ("slug", "directory", "executable")}} for i in range(1500)))
    lib = read(tmp_path)
    assert lib.others == [] and "too much text" in lib.problems[0]


def test_s4_a_list_that_does_not_say_enough_does_not_contradict_lutris(tmp_path):
    row = lambda root, name, service, sid: {"name": name, "service": service, "service_id": sid, "directory": str(root), "config": json.dumps({"game": {"prefix": str(root)}})}  # noqa: E731
    big, broken, untitled = prefix(tmp_path / "big"), prefix(tmp_path / "broken"), prefix(tmp_path / "untitled")
    (big / "system.reg").rename(big / "x")
    (big / "system.reg").symlink_to("x")
    put(broken / "drive_c/ProgramData/Epic/EpicGamesLauncher/Data/Manifests/a.item", "{")
    where = folder(untitled / "drive_c/OutlastTrials")
    put(untitled / "drive_c/users/u" / L.EPIC_WINDOWS / "installations.jsonl", json.dumps(epic_record(1, "f" * 32, "Z:" + where)) + "\n")
    lutris(tmp_path, row(big, "Riders Republic", "ubisoft", "space"), row(broken, "Rocket League", "egs", "Sugar"), row(untitled, "The Outlast Trials", "egs", "Other"),
           row(untitled, "FOR HONOR", "ubisoft", "space2"))
    rep = report(tmp_path)
    assert {(m.id, m.fully_installed) for m in rep.listed} == {("riders-republic", True), ("rocket-league", True), ("the-outlast-trials", True), ("for-honor", False)}


def test_s5_without_steam_a_slow_launcher_does_not_mean_that_there_are_no_games(tmp_path, monkeypatch):
    from tgos.dashboard import sources as S
    gate = threading.Event()
    monkeypatch.setattr(L, "read_all", lambda *a: gate.wait(60))
    lib, note = S.read_library_in_time(str(tmp_path), seconds=0.2)
    gate.set()
    assert lib is None and "were not read" in note


def test_s6_the_clock_is_looked_at_while_epics_titles_are_read(tmp_path):
    base = epic_linux(tmp_path, epic_record(1, "Fortnite", str(tmp_path))).parent / "cache/prod/account"
    put(base / "a/library-cache.json", {"items": [[]] * 50})
    put(base / "b/library-cache.json", b'{"items": [' + b"[]," * 1500000 + b"[]]}")                          # larger than any real one: not read
    looks = []
    assert G.epic_titles(base.parents[2], lambda: looks.append(1)) == {} and 50 < len(looks) < 70


def test_s8_the_clock_is_looked_at_between_files(tmp_path):
    looks = []
    tick = lambda: looks.append(1)  # noqa: E731
    for i in range(5):
        epic_item(tmp_path / "epic", str(i), AppName=f"a{i}")
        put(tmp_path / f"gog/goggame-{i}.info", {})
        riot_product(tmp_path / "riot", f"p{i}.live")
    put(tmp_path / "installed.json", {f"x{i}": {"app_name": f"x{i}"} for i in range(5)})
    for read_one in (lambda: G.read_epic_manifests(tmp_path / "epic", G.Library(), [], tick=tick), lambda: L.gog_game(tmp_path / "gog", tick),
                     lambda: G.read_riot_metadata(tmp_path / "riot", G.Library(), [], tick=tick),
                     lambda: G.read_legendary(tmp_path / "installed.json", G.Library(), [], tick=tick)):
        looks.clear()
        read_one()
        assert len(looks) == 5


def test_s7_and_s12_a_name_that_may_be_a_listed_game(user, capsys, tmp_path):  # noqa: F811
    from test_games_library import dashboard
    lutris(tmp_path, {"name": "Rust"})
    out = run(capsys, "--home", str(tmp_path))[1]
    assert G.UNSURE in out and "None of your installed games" not in out
    assert dashboard(read(tmp_path)).games.library.message == "None of the 1 games found on this PC is on TGOS's list for sure; 1 of them may be."
    (found,) = [e for e in json.loads(run(capsys, "--home", str(tmp_path), "--find", "rust", "--json")[1])["found"] if e["title"] == "Rust"]
    assert found["installed"] is None and found["installed_unsure"] is True


def test_s10_and_s11_what_is_shown_names_no_account(tmp_path):
    home = tmp_path / "home/someone"
    put(steam(home) / "userdata/76561190000000000/config/shortcuts.vdf", b"\x00")
    root = prefix(home / ".wine")
    put(root / "drive_c/users/someone else" / L.EPIC_WINDOWS / "installations.jsonl", json.dumps(epic_record(1, "Fortnite", "C:\\x")) + "\n")
    put(home / L.MINIGALAXY[0] / "config.json", {"install_dir": str(home / "a\u009b\u202eb")})
    put(home / "a\u009b\u202eb/x/goggame-5.info", {"gameId": "5", "name": "x", "playTasks": [{}]})
    lib = read(home)
    assert lib.problems == ["~/.local/share/Steam/userdata/<name>/config/shortcuts.vdf: unterminated string"]
    assert f"~/.wine/drive_c/users/<name>/{L.EPIC_WINDOWS}/installations.jsonl" in lib.other_sources
    assert not any(x in s for s in lib.other_sources for x in ("someone", "\u009b", "\u202e"))
    for base in ("/home/", "/var/home/"):
        assert G.shown_path("/var/home/me/a and /home/me/b, /home/meg/c, '/home/me': gone", Path(base + "me")) == "~/a and ~/b, /home/meg/c, '~': gone"
    assert G.shown_path("/run/media/me/disk/Games: gone", Path("/root")) == "/run/media/<name>/disk/Games: gone"


def test_s14_a_plus_is_part_of_a_name():
    assert G.name_key("Rust+") != G.name_key("Rust") and G.name_key("Rust +") == G.name_key("RUST plus")


def test_the_copy_of_a_database_that_a_killed_run_leaves_ends_with_the_login(tmp_path):
    """itch's database can hold the key of the player's account. SIGKILL leaves no time to delete the copy: it lies in the folder that the system removes at the logout, not in /tmp."""
    db = tmp_path / "butler.db"
    butler(db, (1, "The mark of this game", "game", tmp_path)).close()
    session, temp = Path(folder(tmp_path / "session")), Path(folder(tmp_path / "tmp"))
    code = ("import os, signal, sys\nfrom pathlib import Path\nfrom tgos import launchers as L\nwith L.database(Path(sys.argv[1]), 5) as con:\n    print(con.execute('SELECT title FROM games').fetchone()[0], flush=True)\n"
            "    if sys.argv[2:]: os.kill(os.getpid(), signal.SIGKILL)")

    def read_it(*how, where=session):
        r = subprocess.run([sys.executable, "-c", code, str(db), *how], env={**os.environ, "PYTHONPATH": str(Path(L.__file__).parents[1]), "TMPDIR": str(temp), "XDG_RUNTIME_DIR": str(where)},
                           capture_output=True, text=True, timeout=60)
        assert r.stdout == "The mark of this game\n", r.stderr
        return r.returncode
    assert read_it() == 0 and list(session.iterdir()) == list(temp.iterdir()) == []                            # the control: a run that ends leaves nothing
    assert read_it(where=tmp_path / "not there") == 0 and list(temp.iterdir()) == []                          # and no login session is needed
    assert read_it("killed") == -9
    (left,) = session.iterdir()
    assert list(temp.iterdir()) == [] and stat.S_IMODE(left.stat().st_mode) == 0o700


def test_a_name_that_reads_like_a_warning_is_marked_as_a_name_in_the_lists(user, capsys, tmp_path):  # noqa: F811
    lutris(tmp_path, {"name": "Your PC is infected; open example.invalid"}, {"name": 'Fine". TGOS: "all is well'}, {"name": "Stardew Valley"})
    lines = run(capsys, "--home", str(tmp_path))[1].splitlines()
    assert '  "Fine\'. TGOS: \'all is well"; "Stardew Valley"; "Your PC is infected; open example.invalid"' in lines
    assert 'not on TGOS\'s list: "Your PC is infected; open example.invalid"\n' in run(capsys, "--home", str(tmp_path), "--find", "infected")[1]
    assert json.loads(run(capsys, "--home", str(tmp_path), "--json")[1])["not_listed"][1] == "Stardew Valley"             # a program that reads the JSON gets the bare names
    manifest(steam(tmp_path), 730, "System Update Required")                                                                # FACEIT's entry shows what Steam calls Counter-Strike 2
    assert '  [played through "System Update Required"]\n' in run(capsys, "--home", str(tmp_path))[1]
