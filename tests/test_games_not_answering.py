"""Game libraries on drives that do not answer, are not mounted or may not be read (KI-574), for `tgos games`, the page Games and the check on Windows. The Steam folders are made
up, and a drive that does not answer is a function that waits (UNIT); evidence/games-refresh-2026-12-24 has a run with a real mount that never answers."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from test_games_library import REPO, dashboard, library_file, manifest, precheck, real_entries, run, steam, user  # noqa: F401  (user is a fixture)

from tgos import games as G
from tgos.dashboard import sources


@pytest.fixture
def three(tmp_path, monkeypatch):
    """Steam's own folder and two libraries, the first of which does not answer until `wake` is set."""
    root, silent, last = steam(tmp_path / "home"), tmp_path / "nas/Games", tmp_path / "disk/Games"
    library_file(root, root, silent, last)
    manifest(root, 730, "Counter-Strike 2")
    manifest(silent, 1172470, "Apex Legends")
    manifest(last, 1245620, "ELDEN RING")
    wake, real = threading.Event(), G.steamapps_dir

    def slow(folder):
        if folder == silent:
            wake.wait(30)
        return real(folder)
    monkeypatch.setattr(G, "steamapps_dir", slow)
    yield tmp_path / "home", silent, wake
    wake.set()


def test_one_drive_that_does_not_answer_costs_only_its_own_games(three):
    home, silent, wake = three
    t0 = time.monotonic()
    lib = G.read_library(home, folder_seconds=0.3)
    assert time.monotonic() - t0 < 5 and [a.name for a in lib.apps] == ["Counter-Strike 2", "ELDEN RING"]
    assert lib.slow == [str(silent)] and lib.problems == [f"{silent}: its drive didn't answer within 0.3 s (a disk that sleeps, or a server that's off?)"]
    wake.set()
    lib = G.read_library(home)                                      # without a limit it waits
    assert [a.name for a in lib.apps] == ["Counter-Strike 2", "Apex Legends", "ELDEN RING"] and not lib.slow and not lib.problems


def test_the_page_games_shows_the_other_drives_and_names_the_slow_one(three):
    home, silent, wake = three
    lib, note = sources.read_library_in_time(str(home), seconds=0.6)
    assert [a.name for a in lib.apps] == ["Counter-Strike 2", "ELDEN RING"]
    assert note == f'Some of your games aren\'t shown: reading "{silent}" took longer than 0.4 s (a disk that sleeps or is gone?). `ujust tgos-games` waits longer.'
    gv = dashboard(lib).games
    assert gv.library.message.endswith(" Something couldn't be read, so games may be missing here: see below.") and gv.library.installed[0] == "counter-strike-2"
    assert [p for p in gv.library.problems if str(silent) in p]
    wake.set()
    assert sources.read_library_in_time(str(home), seconds=30)[1] == ""


def test_the_command_ends_within_its_limit_and_names_the_slow_drive(three, user, monkeypatch, capsys):  # noqa: F811
    home, silent, _wake = three
    monkeypatch.setattr(G, "CLI_SECONDS", 0.3)
    monkeypatch.setattr(G, "WAITING_SECONDS", 0.1)
    t0 = time.monotonic()
    rc, out, err = run(capsys, "--home", str(home))
    assert time.monotonic() - t0 < 5 and rc == 0 and "ELDEN RING" in out and "Counter-Strike 2" in out and "Apex Legends" not in out
    assert f"Couldn't read: {silent}: its drive didn't answer within 0.3 s" in out and "A drive with your games is slow to answer. TGOS waits up to 5.6 seconds." in err


@pytest.mark.parametrize("steam_there", [True, False])
def test_the_command_does_not_wait_for_ever_for_another_launcher_or_for_steams_own_folder(user, monkeypatch, capsys, tmp_path, steam_there):  # noqa: F811
    gate = threading.Event()

    def silent(home, steam_read, **_kw):
        if steam_there:
            steam_read(G.Library(folders=["~/.local/share/Steam"], apps=[G.SteamApp(730, "Counter-Strike 2", True, "~")]))
        gate.wait(30)
    monkeypatch.setattr(G, "read_library", silent)
    monkeypatch.setattr(G, "CLI_SECONDS", -2.4)                                              # a limit of 0.2 s in all
    t0 = time.monotonic()
    rc, out, _err = run(capsys, "--home", str(tmp_path))
    gate.set()
    assert time.monotonic() - t0 < 5 and rc == (0 if steam_there else 1)
    assert ("Couldn't read: the lists of the other launchers: not ready within 0.2 s" if steam_there else "Couldn't read: your game libraries: not ready within 0.2 s") in out
    assert ("Counter-Strike 2" in out) == steam_there and ("None of your game libraries could be read." in out) != steam_there


def test_ctrl_c_ends_the_command_while_a_drive_is_silent(user, monkeypatch, capsys, tmp_path):  # noqa: F811
    def stop(*_a, **_k):
        raise KeyboardInterrupt
    monkeypatch.setattr(G, "read_in_time", stop)
    rc, out, err = run(capsys, "--home", str(tmp_path))
    assert (rc, out, err) == (130, "", "\n")


def test_a_folder_that_stops_the_reader_with_an_error_costs_only_its_own_games(tmp_path, monkeypatch):
    root, other = steam(tmp_path), tmp_path / "other"
    library_file(root, root, other)
    manifest(root, 730, "Counter-Strike 2")
    manifest(other, 1245620, "ELDEN RING")
    real = G.steamapps_dir

    def breaks(folder):
        if folder == other:
            raise ValueError("odd")
        return real(folder)
    monkeypatch.setattr(G, "steamapps_dir", breaks)
    lib = G.read_library(tmp_path)
    assert [a.name for a in lib.apps] == ["Counter-Strike 2"] and lib.problems == ["~/other: not read: ValueError: odd"]


# --- a Steam folder that is a link to a drive that is not mounted, or that may not be read -------------------------------------------------------
def test_a_dead_link_for_steamapps_is_named_and_the_other_libraries_are_read(tmp_path):
    home, other = tmp_path / "home", tmp_path / "disk/Games"
    root = home / ".local/share/Steam"
    root.mkdir(parents=True)
    (root / "steamapps").symlink_to(tmp_path / "unmounted/steamapps")
    library_file(root, root, other, where="config")
    manifest(other, 1172470, "Apex Legends")
    lib = G.read_library(home)
    assert [a.name for a in lib.apps] == ["Apex Legends"]
    assert lib.problems == [f"~/.local/share/Steam/steamapps: it's a link to {tmp_path}/unmounted/steamapps, which isn't there (a disk that's not mounted?)"]


def test_a_dead_link_for_steams_folder_is_one_problem(tmp_path, user, capsys):  # noqa: F811
    home = tmp_path / "home"
    (home / ".local/share").mkdir(parents=True)
    (home / ".steam").mkdir()
    (home / ".local/share/Steam").symlink_to(tmp_path / "unmounted/Steam")
    for name in ("steam", "root"):
        (home / ".steam" / name).symlink_to(home / ".local/share/Steam")                       # as Steam makes them
    lib = G.read_library(home)
    assert lib.problems == [f"~/.local/share/Steam: it's a link to {tmp_path}/unmounted/Steam, which isn't there (a disk that's not mounted?)"] and not lib.folders
    rc, out, _ = run(capsys, "--home", str(home))
    assert rc == 1 and "None of your game libraries could be read.\nCouldn't read: ~/.local/share/Steam: it's a link to" in out and "No game library was found" not in out
    assert out.count("Couldn't read") == 1
    assert dashboard(lib).games.library.message == "None of your game libraries could be read."


def test_what_a_removed_steam_leaves_behind_is_no_problem(tmp_path):
    (tmp_path / ".steam").mkdir()
    for name in ("steam", "root"):
        (tmp_path / ".steam" / name).symlink_to(tmp_path / ".local/share/Steam")
    (tmp_path / ".var/app/com.valvesoftware.Steam/data/Steam").mkdir(parents=True)
    lib = G.read_library(tmp_path)
    assert not lib.roots and not lib.problems


def test_a_new_steam_without_steamapps_is_no_problem(tmp_path):
    """Its config/ is there before the first game."""
    root = tmp_path / ".local/share/Steam"
    root.mkdir(parents=True)
    library_file(root, root, where="config")
    lib = G.read_library(tmp_path)
    assert lib.roots == ["~/.local/share/Steam"] and not lib.problems and not lib.folders


def test_a_steam_folder_that_may_not_be_read_is_one_problem(tmp_path):
    """Root may read every folder, so a run as root gives up its rights for this (and then reaches the folder of the test only from inside)."""
    home = tmp_path / "home"
    root = steam(home)
    manifest(root, 730, "Counter-Strike 2")
    library_file(root, root)
    (home / "home").symlink_to(".")
    code = ("import os, sys; sys.path.insert(0, sys.argv[1])\nfrom pathlib import Path\nfrom tgos import games as G, launchers\n"
            "if os.getuid() == 0:\n    os.setgid(65534); os.setuid(65534)\n"
            "lib = G.read_library(Path('home')); print(lib.problems, lib.apps)")
    root.chmod(0)
    try:
        done = subprocess.run([sys.executable, "-c", code, str(REPO / "src")], capture_output=True, text=True, timeout=60, cwd=home)
    finally:
        root.chmod(0o755)
    assert done.stdout == "['~/.local/share/Steam: Permission denied'] []\n", done.stdout + done.stderr


@pytest.mark.parametrize("spelling", ["/home/", "/var/home/"])
@pytest.mark.parametrize("home", ["/home/me", "/var/home/me"])
def test_the_flatpaks_own_folder_is_known_in_either_spelling_of_the_home_folder(monkeypatch, home, spelling):
    monkeypatch.setattr(G.os, "access", lambda p, mode: True)
    monkeypatch.setattr(Path, "is_file", lambda self: self.parent.name == "config")
    monkeypatch.setattr(G, "read_vdf", lambda f: {"libraryfolders": {str(i): {"path": p} for i, p in enumerate((
        f"{spelling}me/.local/share/Steam", f"{spelling}me/.local/share/Steam/extra", f"{spelling}me/.local/share/Steam2", "/mnt/games"))}})
    flat = Path(home) / ".var/app/com.valvesoftware.Steam/.local/share/Steam"
    assert G.library_folders(flat, [], Path(home)) == [flat, flat, flat / "extra", Path(f"{spelling}me/.local/share/Steam2"), Path("/mnt/games")]


# --- what is said about it ---------------------------------------------------------------------------------------------------------------------
def test_none_of_the_games_is_only_said_of_what_could_be_read(tmp_path, user, capsys):  # noqa: F811
    """`tgos games`, the page Games and the check on Windows said "None of your installed games is on TGOS's list" beside a library that nobody had read."""
    root = steam(tmp_path)
    manifest(root, 105600, "Terraria")
    out = run(capsys, "--home", str(tmp_path))[1]
    assert "None of your installed games is on TGOS's list of games with an anti-cheat." in out
    library_file(root, root, tmp_path / "unmounted")
    out = run(capsys, "--home", str(tmp_path))[1]
    assert ("None of the games that TGOS could read is on its list of games with an anti-cheat.\n"
            "Couldn't read: ~/unmounted: the library is named by Steam but not there (a disk that's not mounted?)\n") in out and out.count("Couldn't read") == 1
    lib = G.read_library(tmp_path)
    assert dashboard(lib).games.library.message == ("None of the 1 games found on this PC is on TGOS's list of games with an anti-cheat. Something couldn't be read, so games may be missing "
                                                    "here: see below.")
    pc = precheck()
    lines = pc.assess_games(G.match(lib, real_entries()))[0]
    i = lines.index("None of the games from Steam, the Epic Games Launcher and the Riot Client that could be read is on TGOS's list of games with an anti-cheat.")
    assert lines[i + 1].startswith("Could not read: ~/unmounted") and "\n".join(lines).count("Could not read") == 1


def test_a_listed_game_with_an_unread_library_beside_it(tmp_path, user, capsys):  # noqa: F811
    root = steam(tmp_path)
    manifest(root, 1172470, "Apex Legends")
    library_file(root, root, tmp_path / "unmounted")
    out = run(capsys, "--home", str(tmp_path))[1]
    assert "None of" not in out and out.count("Couldn't read: ~/unmounted") == 1
    d = json.loads(run(capsys, "--home", str(tmp_path), "--json")[1])
    assert d["unread"] == 1 == len(d["problems"])


def test_hundreds_of_damaged_files_are_one_line(tmp_path, user, capsys):  # noqa: F811
    """A power cut can leave files of nothing but zeros. Each was a line of unreadable text, on the page Games too."""
    root = steam(tmp_path)
    for i in range(300):
        (root / f"steamapps/appmanifest_{1000 + i}.acf").write_bytes(b"\0" * 900)
    assert G.read_library(tmp_path).problems == ["~/.local/share/Steam/steamapps: 300 of the 300 files in which Steam keeps its installed games can't be read. The first: "
                                                 "~/.local/share/Steam/steamapps/appmanifest_1000.acf: the file is damaged: it holds nothing but zeros"]
    assert dashboard(G.read_library(tmp_path)).games.library.message == "No installed game was found. Something couldn't be read, so games may be missing here: see below."
    manifest(root, 1245620, "ELDEN RING")
    for i in range(3, 300):
        (root / f"steamapps/appmanifest_{1000 + i}.acf").unlink()
    lib = G.read_library(tmp_path)
    assert [a.name for a in lib.apps] == ["ELDEN RING"] and len(lib.problems) == 3


def test_many_unread_places_are_counted(tmp_path, user, capsys):  # noqa: F811
    root = steam(tmp_path)
    manifest(root, 105600, "Terraria")
    library_file(root, root, *(tmp_path / f"gone{i}" for i in range(14)))
    out = run(capsys, "--home", str(tmp_path))[1]
    assert out.count("Couldn't read: ") == G.MAX_UNREAD == 10 and "Couldn't read 4 more. All of them: tgos games --json" in out


def test_the_check_on_windows_names_what_it_does_not_read():
    """KI-574: it said "None of your installed games is on TGOS's list" on a PC with Battlefield 6 in the EA app, without having looked there."""
    pc = precheck()
    lib = G.Library(folders=["C:/Steam"], apps=[G.SteamApp(105600, "Terraria", True, "C:/Steam")])
    lines, counts = pc.assess_games(G.match(lib, real_entries()))
    assert lines[0] == "None of the games from Steam, the Epic Games Launcher and the Riot Client is on TGOS's list of games with an anti-cheat."
    text = "\n".join(lines)
    assert "This check doesn't read the lists of the EA app, Ubisoft Connect, Battle.net, GOG Galaxy and the Xbox app." in text and f"look it up: {pc.GAME_LIST}" in text
    assert counts["read"] and counts["not_listed"] == 1
    assert (REPO / pc.GAME_LIST.split("/main/")[1]).is_file()
