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


def test_what_was_read_of_a_slow_drive_counts(tmp_path, monkeypatch):
    """A hard disk with many games that woke up only now needs longer than the page Games waits. It showed none of that drive's games."""
    root, disk = steam(tmp_path / "home"), tmp_path / "disk"
    library_file(root, root, disk)
    for i in range(8):
        manifest(disk, 1000 + i, f"Game {i}")
    real = G.read_vdf

    def slow(p):
        if p.name.startswith("appmanifest"):
            time.sleep(0.1)
        return real(p)
    monkeypatch.setattr(G, "read_vdf", slow)
    lib = G.read_library(tmp_path / "home", folder_seconds=0.45)
    assert 1 <= len(lib.apps) <= 5 and lib.slow == [str(disk)] and lib.folders == ["~/.local/share/Steam", str(disk)]
    assert lib.problems == [f"{disk}: only {len(lib.apps)} of its games could be read within 0.45 s (a disk that sleeps, or a server that's off?)"]


def test_several_silent_drives_share_one_wait(tmp_path, monkeypatch):
    root, nas, gate, real = steam(tmp_path / "home"), [tmp_path / f"nas{i}" for i in range(4)], threading.Event(), G.steamapps_dir
    library_file(root, root, *nas)
    monkeypatch.setattr(G, "steamapps_dir", lambda f: (gate.wait(20) if f in nas else None, real(f))[1])
    t0 = time.monotonic()
    assert len(G.read_library(tmp_path / "home", folder_seconds=0.5).slow) == 4 and time.monotonic() - t0 < 1.5
    gate.set()


def test_the_same_folder_and_the_same_game_count_once(tmp_path):
    root, other = steam(tmp_path), tmp_path / "other"
    manifest(root, 730, "Counter-Strike 2")
    manifest(other, 730, "Counter-Strike 2")
    (other / "steamapps/appmanifest_5.acf").write_text("{")
    (tmp_path / "link").symlink_to(other)
    library_file(root, root, other, tmp_path / "link")
    lib = G.read_library(tmp_path)
    assert [a.appid for a in lib.apps] == [730] and lib.folders == ["~/.local/share/Steam", "~/other"] and len(lib.problems) == 1


def test_other_launchers_do_not_look_into_a_silent_folder_of_steams(tmp_path, monkeypatch):
    from tgos import launchers
    root, gate, real, seen = steam(tmp_path), threading.Event(), G.steamapps_dir, []
    library_file(root, root, where="config")
    monkeypatch.setattr(G, "steamapps_dir", lambda f: (gate.wait(20) if f == root and threading.current_thread() is not threading.main_thread() else None, real(f))[1])
    monkeypatch.setattr(launchers, "read_all", lambda home, roots, folders, *a: seen.append((roots, folders, a[-1])))
    G.read_library(tmp_path, folder_seconds=0.3, end=time.monotonic() + 1)
    gate.set()
    (roots, folders, seconds), = seen
    assert roots == [] == folders and 0.1 <= seconds <= 0.6                  # what is left of the caller's time, so that what they read counts


def test_what_a_silent_drive_holds_is_left_behind_and_not_asked_again(three, monkeypatch):
    """The read is in a process of its own: a thread of the program would keep `tgos games` from ending, and the page Games would leave one more behind with each look at it."""
    home, silent, wake = three
    real, asked, forked = G._ended, [], os.fork
    monkeypatch.setattr(G, "_left", {})
    monkeypatch.setattr(G, "_ended", lambda pid, seconds=0.0: False)                                     # as if the kernel held it
    monkeypatch.setattr(os, "fork", lambda: asked.append(forked()) or asked[-1])
    lib, late, err = G.read_in_time(home, 5, 0.4)
    assert (late, err, lib.slow) == (False, "", [str(silent)]) and [x.slow for x in G._left.values()] == [{str(silent)}]
    assert not [t for t in threading.enumerate() if t.name.startswith("tgos-games")]
    t0 = time.monotonic()
    lib, late, err = G.read_in_time(home, 5, 4)
    assert time.monotonic() - t0 < 2 and lib.slow == [str(silent)] and lib.problems == [f"{silent}: its drive still doesn't answer (a disk that sleeps, or a server that's off?)"]
    assert [a.name for a in lib.apps] == ["Counter-Strike 2", "ELDEN RING"] and len(asked) == 2
    monkeypatch.setattr(G, "_ended", real)                                                              # it answers again
    wake.set()
    assert all(real(pid, 5) for pid in asked)
    lib, late, err = G.read_in_time(home, 5, 4)
    assert not G._left and not lib.slow and len(lib.apps) == 3


@pytest.mark.parametrize("needs", [0.5, 1.3])
def test_a_slow_disk_with_steams_lists_and_a_silent_drive(three, monkeypatch, needs):
    """The time of the folders began only after the lists were read. A disk that woke up and a server that was off took more than the page waits, and it then showed no game
    until the dashboard was started again, because the process that the drive held counted as one that Steam's own folder held."""
    home, silent, _wake = three
    real, slow = G.read_vdf, []

    def read(p):
        if p.name == "libraryfolders.vdf" and not slow:
            slow.append(time.sleep(needs))
        return real(p)
    monkeypatch.setattr(G, "read_vdf", read)
    monkeypatch.setattr(G, "_left", {})
    monkeypatch.setattr(G, "_ended", lambda pid, seconds=0.0: False)                       # the drive holds the process
    lib, late, err = G.read_in_time(home, 1.4, 1.2)
    if needs < 1:
        assert [a.name for a in lib.apps] == ["Counter-Strike 2", "ELDEN RING"] and lib.slow == [str(silent)] and not late
    assert not any(x.steam for x in G._left.values())
    slow.append(1)                                                                         # the disk is awake now
    for _ in range(2):
        lib, late, err = G.read_in_time(home, 1.4, 1.2)
        assert [a.name for a in lib.apps] == ["Counter-Strike 2", "ELDEN RING"] and lib.slow == [str(silent)] and not late


def test_the_reading_process_leaves_what_the_program_threw_away(tmp_path, monkeypatch):
    """Python would take it apart there: windows of GTK, without the connection that they need."""
    import gc
    monkeypatch.setattr(G, "read_library", lambda *a, **k: G.Library(folders=[str(gc.isenabled())]))
    assert G.read_in_time(tmp_path, 10, 5)[0].folders == ["False"] and gc.isenabled()


@pytest.mark.parametrize("steam_read_first", [True, False])
def test_after_a_silent_launcher_or_steam_folder_the_next_look_does_not_wait(tmp_path, monkeypatch, steam_read_first):
    calls = []

    def silent(home, steam_read, other_launchers, lists_read, **_kw):
        lib = G.Library(folders=["~/.local/share/Steam"], apps=[G.SteamApp(730, "Counter-Strike 2", True, "~")])
        if steam_read_first:
            lists_read()
            steam_read(lib)
        if other_launchers:
            time.sleep(30)
        return lib
    monkeypatch.setattr(G, "read_library", silent)
    monkeypatch.setattr(G, "_left", {})
    monkeypatch.setattr(G, "_ended", lambda pid, seconds=0.0: calls.append(pid) and False)
    for limit in (0.4, 20):                                         # the second look would wait for that long
        t0 = time.monotonic()
        lib, late, err = G.read_in_time(tmp_path, limit, limit)
        assert time.monotonic() - t0 < 5 and late and not err and bool(lib) is steam_read_first, limit


def test_the_reading_process_keeps_nothing_open_and_its_end_is_an_error(tmp_path, monkeypatch):
    """What a drive holds must not hold the window's connection to the desktop: then the dashboard could not be opened again."""
    r, w = os.pipe()

    def reads(home, **_kw):
        kept = [fd for fd in os.listdir("/proc/self/fd") if int(fd) > 2 and os.path.exists(f"/proc/self/fd/{fd}")]     # any number: late in a long run the pipe's is above 200
        return G.Library(folders=[f"{len(kept)} {os.readlink('/proc/self/fd/0')} {os.readlink('/proc/self/fd/1')} {os.readlink('/proc/self/fd/2')}"])
    monkeypatch.setattr(G, "read_library", reads)
    lib, late, err = G.read_in_time(tmp_path, 10, 5)
    assert (lib.folders, late, err) == (["1 /dev/null /dev/null /dev/null"], False, "")                   # one: the pipe that it writes to
    monkeypatch.setattr(G, "read_library", lambda *a, **k: os._exit(3))
    assert G.read_in_time(tmp_path, 10, 5) == (None, False, "the reading ended without a result")
    os.close(r)
    os.close(w)


def test_the_page_games_shows_the_other_drives_and_names_the_slow_one(three):
    home, silent, wake = three
    lib, note = sources.read_library_in_time(str(home), seconds=3)               # the silent drive waits for `wake`; a busy machine needs time for the others
    assert [a.name for a in lib.apps] == ["Counter-Strike 2", "ELDEN RING"]
    assert note == f'Some of your games aren\'t shown: reading "{silent}" took longer than the page waits (a disk that sleeps or is gone?). The command ujust tgos-games waits longer.'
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
    _home, _silent, wake = three
    wake.set()
    rc, out, err = run(capsys, "--home", str(home))
    assert rc == 0 and "Apex Legends" in out and err == ""                                   # nothing to wait for: not a word of it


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


def test_steams_folder_on_a_drive_that_belongs_into_this_home(tmp_path, user, capsys):  # noqa: F811
    """`tgos games` said "No game library was found for this user": only Steam's own links in ~/.steam stay behind when Steam is removed."""
    (tmp_path / ".local/share").mkdir(parents=True)
    (tmp_path / ".local/share/Steam").symlink_to(tmp_path / "Drive/Steam")
    assert G.read_library(tmp_path).problems == ["~/.local/share/Steam: it's a link to ~/Drive/Steam, which isn't there (a disk that's not mounted?)"]
    assert "No game library was found" not in run(capsys, "--home", str(tmp_path))[1]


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


def test_the_page_looks_a_second_time_as_long_as_the_command_does(tmp_path, monkeypatch):
    """The other launchers' lists had a second and a half the second time too, so games of Heroic on a disk that woke up later stayed away."""
    first, second = sources.LibraryRead.LOOKS
    assert first[0] < sources.LIBRARY_SECONDS and second == (2 * G.CLI_SECONDS + 5, G.CLI_SECONDS, G.CLI_SECONDS)          # the first word is there before the page says that it takes long
    from tgos import launchers
    root = steam(tmp_path)
    library_file(root, root)
    awake, real = tmp_path / "awake", launchers.read_legendary_lists

    def slow(r):
        while not awake.exists():
            r.tick()
            time.sleep(0.01)
        return real(r)
    monkeypatch.setattr(launchers, "read_legendary_lists", slow)
    monkeypatch.setattr(sources.LibraryRead, "LOOKS", ((0.4, 0.3, 0.2), (20, 10, 10)))
    lists = tmp_path / ".config/heroic/legendaryConfig/legendary"
    lists.mkdir(parents=True)
    (lists / "installed.json").write_text('{"zed": {"app_name": "zed", "title": "Zebra Game", "is_dlc": false, "install_path": "/x"}}')
    said = []
    read = sources.LibraryRead(str(tmp_path), lambda: said.append(read.known) or awake.touch())
    read.thread.join(15)
    (early, _), (late, note) = said[0], said[-1]
    assert early.others_late and not early.others and dashboard(early).games.library.message.startswith("No games were found, but not everything could be read.")
    assert [o.name for o in late.others] == ["Zebra Game"] and note == "" and read.whole and len(said) == 2
    late_note = lambda longer: sources.library_note(G.Library(slow=["~/disk"]), False, "", 45, longer)          # noqa: E731
    assert late_note(True).endswith(" The command ujust tgos-games waits longer.") and "ujust" not in late_note(False) and "ujust" not in sources.library_note(early, True, "", 45, False)


def test_a_reading_ends_with_the_window(tmp_path):
    """The process that waited for a disk stayed until the disk answered."""
    code = ("import os, sys, time; from tgos import games as G; from tgos.dashboard import sources\n"
            "def roots(_home):\n    open(sys.argv[1], 'w').write(str(os.getpid()))\n    time.sleep(60)\n"
            "G.steam_roots = roots; sources.LibraryRead(sys.argv[2])\n"
            "while not (os.path.exists(sys.argv[1]) and open(sys.argv[1]).read()): time.sleep(0.01)\n")
    subprocess.run([sys.executable, "-c", code, str(tmp_path / "pid"), str(tmp_path)], check=True, timeout=30, env={**os.environ, "PYTHONPATH": str(REPO / "src")})
    pid, end = int((tmp_path / "pid").read_text()), time.monotonic() + 5
    while (Path("/proc") / str(pid)).exists() and "Z" not in (Path("/proc") / str(pid) / "stat").read_text().rpartition(")")[2][:3]:
        assert time.monotonic() < end
        time.sleep(0.02)


def test_a_library_that_the_flatpak_made_in_the_home_folder_is_read(tmp_path):
    """Its sandbox keeps what it makes there in ~/.var/app/com.valvesoftware.Steam, and its list has the path as it sees it."""
    flat = tmp_path / G.FLATPAK_ROOTS[0]
    (flat / "config").mkdir(parents=True)
    kept = tmp_path / G.FLATPAK_HOME / "Games"
    manifest(kept, 1245620, "ELDEN RING")
    library_file(flat, flat, tmp_path / "Games", tmp_path / "Gone")
    assert G.library_folders(flat, [], tmp_path)[-2:] == [kept, tmp_path / "Gone"]
    assert "ELDEN RING" in [a.name for a in G.read_library(tmp_path).apps]
    (tmp_path / "Games").mkdir()                                       # it was given this place: then the path is the real one
    assert G.library_folders(flat, [], tmp_path)[-2] == tmp_path / "Games"
    assert G.library_folders(tmp_path / G.NATIVE_ROOT, [], tmp_path) == [tmp_path / G.NATIVE_ROOT]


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
    """A power loss can leave files of nothing but zeros. Each was a line of unreadable text, on the page Games too."""
    root = steam(tmp_path)
    for i in range(300):
        (root / f"steamapps/appmanifest_{1000 + i}.acf").write_bytes(b"\0" * 900)
    assert G.read_library(tmp_path).problems == ["~/.local/share/Steam/steamapps: 300 of the 300 files in which Steam keeps its installed games can't be read. The first: "
                                                 "~/.local/share/Steam/steamapps/appmanifest_1000.acf: the file is damaged: it holds nothing but zeros"]
    assert dashboard(G.read_library(tmp_path)).games.library.message == "No games were found, but not everything could be read. A disk that isn't connected can be the reason."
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


def test_the_check_on_windows_names_a_steam_folder_that_it_cannot_read(tmp_path, monkeypatch):
    """It said "No list of installed games was found" and not a word of the drive that is not plugged in."""
    pc = precheck()
    lib = pc.read_games({"steam": str(tmp_path / "D/Steam")}, tmp_path)
    assert lib.problems == ["~/D/Steam: Windows names this as Steam's folder, but no games are there (Steam was removed, or its drive isn't there)"]
    lines = pc.assess_games(G.match(lib, real_entries()))[0]
    assert lines[0].startswith("No list of installed games was found") and lines[1] == f"Could not read: {lib.problems[0]}"
    assert pc.read_games({"steam": None}, tmp_path).problems == []
    root, gate, real = steam(tmp_path), threading.Event(), G.steamapps_dir
    library_file(root, root, tmp_path / "nas")
    manifest(root, 730, "Counter-Strike 2")
    monkeypatch.setattr(pc, "GAME_SECONDS", 0.3)
    monkeypatch.setattr(pc.games, "steamapps_dir", lambda f: (gate.wait(20) if f == silent else None, real(f))[1])
    silent = tmp_path / "nas"
    lib = pc.read_games({"steam": str(root)}, tmp_path)
    assert [a.name for a in lib.apps] == ["Counter-Strike 2"] and lib.problems == ["~/nas: its drive didn't answer within 0.3 s (a disk that sleeps, or a server that's off?)"]
    silent = root
    assert pc.read_games({"steam": str(root)}, tmp_path).problems == ["~/.local/share/Steam: its drive didn't answer within 0.3 s"]
    gate.set()


def test_the_check_on_windows_lists_a_game_whose_online_play_alone_needs_it():
    pc = precheck()
    lib = G.Library(folders=["C:/Steam"], apps=[G.SteamApp(3240220, "Grand Theft Auto V Enhanced", True, "C:/Steam")])
    lines, counts = pc.assess_games(G.match(lib, real_entries()))
    i = lines.index("Keep Windows to play these online: the rest of the game runs without the anti-cheat:")
    assert "Grand Theft Auto V" in lines[i + 1] and counts["pending"] == 1


def test_a_problem_of_the_game_list_is_not_counted_as_an_unread_library(tmp_path, user, capsys):  # noqa: F811
    manifest(steam(tmp_path), 105600, "Terraria")
    odd = tmp_path / "games.yaml"
    odd.write_text(json.dumps({"schema": "tgos-games/1", "games": [{"id": "x"}, {"id": "y", "title": "Y", "status": "not_tested", "anti_cheat": []}]}))
    d = json.loads(run(capsys, "--home", str(tmp_path), "--games", str(odd), "--json")[1])
    assert d["unread"] == 0 and len(d["problems"]) == 1
    assert "None of your installed games is on TGOS's list" in run(capsys, "--home", str(tmp_path), "--games", str(odd))[1]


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
