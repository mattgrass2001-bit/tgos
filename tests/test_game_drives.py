"""Everyday annoyances 7 and 12 of docs/linux-annoyances.md: `ujust check-game-drives` reads Steam's list of library folders and the table of mounts and says, without changing anything,
what is wrong with the drives that hold the games (not mounted, Windows format, read-only, noexec, no permission, little space). UNIT: the program is run with Python against
made-up lists and mount tables, and the recipe with `just`; no Steam was started and no real drive was looked at, so what it says about real PCs is [UNTESTED]."""
from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
HELPER = FILES / "usr" / "libexec" / "tgos" / "tgos-game-drives"
JUST = FILES / "usr" / "share" / "ublue-os" / "just" / "60-custom.just"


def load():
    loader = importlib.machinery.SourceFileLoader("tgos_game_drives_under_test", str(HELPER))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


def vdf(*paths: str, old: bool = False) -> str:
    if old:
        return '"LibraryFolders"\n{\n' + "".join(f'\t"{i + 1}"\t\t"{p}"\n' for i, p in enumerate(paths)) + "}\n"
    body = "".join(f'\t"{i}"\n\t{{\n\t\t"path"\t\t"{p}"\n\t\t"label"\t\t""\n\t\t"apps"\n\t\t{{\n\t\t\t"730"\t\t"1234"\n\t\t}}\n\t}}\n' for i, p in enumerate(paths))
    return '"libraryfolders"\n{\n' + body + "}\n"


def mount_line(point: str, fstype: str, opts: str = "rw,relatime", super_opts: str = "rw", source: str = "/dev/sdb1", n: int = 40) -> str:
    esc = point.replace(" ", "\\040")
    return f"{n} 36 8:17 / {esc} {opts} shared:1 - {fstype} {source} {super_opts}"


ROOT_LINE = "36 1 0:30 / / rw,relatime - btrfs /dev/nvme0n1p2 rw,ssd"


# The program with 800 GiB free on every drive, however full the disk of whoever runs these tests is.
WITH_ROOM = ("import runpy, shutil, sys, types; shutil.disk_usage = lambda p: types.SimpleNamespace(total=900 << 30, used=100 << 30, free=800 << 30); "
             "del sys.argv[0]; runpy.run_path(sys.argv[0], run_name='__main__')")


@pytest.fixture
def box(tmp_path, monkeypatch):
    """A home folder, a library folder (a real one, so that the program can look at it), and helpers to write the two files."""
    monkeypatch.setattr(shutil, "disk_usage", lambda p: SimpleNamespace(total=900 << 30, used=100 << 30, free=800 << 30))
    home = tmp_path / "home"
    lib = tmp_path / "games"
    home.mkdir()
    lib.mkdir()
    real = Path(os.path.realpath(lib))
    (tmp_path / "no-drives").mkdir()                                             # the drives of the machine that runs the tests are not asked (tests/test_built_in_drives.py has some)
    (tmp_path / "no-drives" / "lsblk").write_text("#!/bin/sh\necho '{\"blockdevices\": []}'\n")
    (tmp_path / "no-drives" / "lsblk").chmod(0o755)

    def run(libs, mounts, old=False, extra=()):
        (tmp_path / "l.vdf").write_text(vdf(*[str(l) for l in libs], old=old))
        (tmp_path / "mi").write_text("\n".join([ROOT_LINE, *mounts]) + "\n")
        return subprocess.run([sys.executable, "-I", "-c", WITH_ROOM, str(HELPER), "--vdf", str(tmp_path / "l.vdf"), "--mountinfo", str(tmp_path / "mi"), "--home", str(home), *extra],
                              capture_output=True, text=True, timeout=30, env={"PATH": f"{tmp_path / 'no-drives'}:{os.environ['PATH']}", "LC_ALL": "C"})
    return SimpleNamespace(home=home, lib=lib, real=real, run=run, tmp=tmp_path)


def levels(out: str) -> list[str]:
    return re.findall(r"^  (PROBLEM|NOTE): ", out, re.M)


# --- Steam's list ------------------------------------------------------------------------------------------------------------------------

def test_the_list_is_read_in_both_formats_and_other_keys_are_ignored():
    m = load()
    assert m.libraries(m.parse_vdf(vdf("/a/one", "/b/two"))) == ["/a/one", "/b/two"]
    assert m.libraries(m.parse_vdf(vdf("/a/one", "/b/two", old=True))) == ["/a/one", "/b/two"]
    doc = m.parse_vdf('"libraryfolders"\n{\n "0" { "path" "/x" }\n "contentstatsid" "123"\n "label" "no"\n}\n')
    assert m.libraries(doc) == ["/x"]


def test_the_reader_of_the_list_handles_comments_escapes_spaces_and_bare_words():
    m = load()
    text = '// a comment\n"libraryfolders" { // another\n "0" { "path" "C:\\\\Games\\\\My \\"Steam\\"" "apps" { "1" "2" } }\n "1" { path /plain/path }\n}\n'
    assert m.libraries(m.parse_vdf(text)) == ['C:\\Games\\My "Steam"', "/plain/path"]
    assert m.parse_vdf("") == {} and m.libraries({}) == []


@pytest.mark.parametrize("bad", ['"libraryfolders" { "0"', '"a" } "b"', '{ "a" "b" }', '"libraryfolders" { "0" } '])
def test_a_list_that_is_cut_or_wrong_is_an_error_not_a_guess(bad):
    m = load()
    with pytest.raises(ValueError):
        m.parse_vdf(bad)


# --- the table of mounts --------------------------------------------------------------------------------------------------------------

def test_the_table_is_read_with_escapes_optional_fields_and_super_options():
    m = load()
    lines = "\n".join([ROOT_LINE, mount_line("/mnt/My Games", "ntfs3", "rw,noexec,relatime", "rw,uid=1000", "/dev/sdb1"), "garbage", "1 2 3"])
    mounts = m.read_mounts(lines)
    assert [x.point for x in mounts] == ["/", "/mnt/My Games"]
    g = mounts[1]
    assert g.fstype == "ntfs3" and g.source == "/dev/sdb1" and "noexec" in g.options and "uid=1000" in g.super_options


def test_the_mount_of_a_path_is_the_longest_one_that_contains_it_by_whole_names():
    m = load()
    mounts = m.read_mounts("\n".join([ROOT_LINE, mount_line("/mnt/games", "ext4"), mount_line("/mnt/gam", "ntfs3"), mount_line("/mnt/games/old", "vfat")]))
    assert m.mount_of("/mnt/games/steam", mounts).fstype == "ext4"
    assert m.mount_of("/mnt/games", mounts).fstype == "ext4"
    assert m.mount_of("/mnt/games/old/x", mounts).fstype == "vfat"
    assert m.mount_of("/mnt/gamesfoo", mounts).fstype == "btrfs"          # not a part of "/mnt/games"
    assert m.mount_of("/elsewhere", mounts).point == "/"
    stacked = m.read_mounts("\n".join([mount_line("/mnt/d", "ntfs3"), mount_line("/mnt/d", "ext4")]))
    assert m.mount_of("/mnt/d/x", stacked).fstype == "ext4"               # what was mounted last covers the earlier one


# --- what it says -------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("fstype,words", [("ntfs3", "NTFS"), ("ntfs", "NTFS"), ("ntfs-3g", "NTFS"), ("fuse.ntfs-3g", "NTFS"), ("fuseblk", "fuseblk"), ("vfat", "no Unix permissions"),
                                           ("exfat", "no Unix permissions"), ("fuse.exfat", "no Unix permissions"), ("msdos", "no Unix permissions")])
def test_a_windows_format_is_a_problem(box, fstype, words):
    done = box.run([box.lib], [mount_line(str(box.real), fstype)])
    assert done.returncode == 1 and levels(done.stdout) == ["PROBLEM"] and words in done.stdout, done.stdout


@pytest.mark.parametrize("fstype", ["ext4", "btrfs", "xfs", "f2fs"])
def test_a_linux_format_with_nothing_wrong_is_clean_and_says_where_it_looked(box, fstype):
    done = box.run([box.lib], [mount_line(str(box.real), fstype)])
    assert done.returncode == 0 and "Nothing wrong found." in done.stdout and levels(done.stdout) == [], done.stdout
    assert f"file system {fstype}, read-write" in done.stdout and "/dev/sdb1" in done.stdout
    assert done.stdout.rstrip().endswith("0 problems in 1 library. Nothing was changed.")


def test_read_only_is_found_in_the_mount_options_and_in_the_file_system_options(box):
    for opts, sup in (("ro,relatime", "rw"), ("rw,relatime", "ro")):
        done = box.run([box.lib], [mount_line(str(box.real), "ext4", opts, sup)])
        assert done.returncode == 1 and "mounted read-only" in done.stdout and "READ-ONLY" in done.stdout and "Windows" not in done.stdout, (opts, sup, done.stdout)


def test_a_windows_that_sleeps_on_this_very_drive_is_not_ended_by_ntfsfix(box):
    """The driver keeps the drive read-only for the file `hiberfil.sys` on it. ntfsfix leaves that file alone, empties the journal, and the drive stays read-only (KI-505)."""
    mounts = [mount_line(str(box.real), "ntfs3", "ro,relatime")]
    said = box.run([box.lib], mounts).stdout
    assert "Only if that Windows is gone for good, close the drive in the file manager and run `sudo ntfsfix /dev/sdb1` once:" in said and "stays read-only" not in said
    (box.real / "hiberfil.sys").touch()
    (box.real / "Games/SteamLibrary").mkdir(parents=True)
    for library in (box.lib, box.lib / "Games/SteamLibrary"):                      # the file is at the top of the drive, not in the library
        said = box.run([library], mounts).stdout
        assert "Only if that Windows is gone for good, copy your games to a drive with Btrfs or ext4: this one stays read-only." in said and "ntfsfix" not in said


@pytest.mark.parametrize("fstype, why", [("exfat", True), ("vfat", True), ("ext4", True), ("btrfs", False)])
def test_a_card_that_tgos_opened_read_only_says_why(box, monkeypatch, fstype, why):
    """The notice is gone after a minute, and this tool said only that the drive is read-only."""
    line = mount_line(str(box.real), fstype, "ro,relatime")
    for at in (str(box.real), "/mnt/games"):
        text = HELPER.read_text().replace('"/run/media/"', f'"{box.real.parent}/"' if at == str(box.real) else '"/run/media/"')
        (box.tmp / "helper").write_text(text)
        said = subprocess.run([sys.executable, "-I", "-c", WITH_ROOM, str(box.tmp / "helper"), *files(box, [line])], capture_output=True, text=True, env={"PATH": f"{box.tmp / 'no-drives'}:{os.environ['PATH']}", "LC_ALL": "C"}).stdout
        assert "The drive is mounted read-only" in said and ("Copy what matters to you to another drive first" in said and "its lock switch is on" in said) == (why and at != "/mnt/games"), said


def files(box, mounts) -> list[str]:
    box.run([box.lib], mounts)
    return ["--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)]


def test_a_library_on_built_in_emmc_storage_is_told_apart_from_an_sd_card(box, monkeypatch, tmp_path):
    """Both are called mmcblk, and `lsblk` says of both that they can be unplugged. TGOS mounts neither at the start; a card is opened when it is put in."""
    m = load()
    for name, kind in (("mmcblk0", "MMC"), ("mmcblk1", "SD")):
        (tmp_path / "sys" / name / "device").mkdir(parents=True)
        (tmp_path / "sys" / name / "device/type").write_text(kind + "\n")
    monkeypatch.setattr(m, "Path", lambda *parts: Path(str(Path(*parts)).replace("/sys/class/block", str(tmp_path / "sys"))))
    part = lambda name, **more: {"name": f"/dev/{name}", "type": "part", "fstype": "ext4", "size": "58G", "hotplug": True, "mountpoints": [None], "label": "Games", "partlabel": None, "uuid": name} | more
    drives = [part("mmcblk0p3"), part("mmcblk1p1", label="Card"), part("mmcblk0p1", fstype="ntfs"), part("mmcblk0p2", mountpoints=["/x"]), part("mmcblk9p1")]
    monkeypatch.setattr(m, "disks", lambda: drives)
    said = m.not_there("/gone/SteamLibrary", [], {}).text
    assert said.endswith("TGOS doesn't mount a drive on built-in eMMC storage by itself: /dev/mmcblk0p3 (Games, 58G). If your games are on it, open it in the file manager after each start, or give it a place in /etc/fstab."), said
    del drives[0]
    assert "eMMC" not in m.not_there("/gone/SteamLibrary", [], {}).text


@pytest.mark.parametrize("fstype", ["ntfs3", "ntfs-3g", "fuseblk"])
def test_a_read_only_windows_drive_says_first_that_windows_did_not_let_go_of_it(box, fstype):
    """Fast Startup is on by default: TGOS opens such a drive read-only, and nothing else said why (IN-24)."""
    for opts, sup in (("ro,relatime", "rw"), ("rw,relatime", "ro")):
        done = box.run([box.lib], [mount_line(str(box.real), fstype, opts, sup)])
        assert done.returncode == 1 and levels(done.stdout) == ["PROBLEM", "PROBLEM", "NOTE"], done.stdout
        first = next(l for l in done.stdout.splitlines() if l.startswith("  PROBLEM: "))
        assert "did not let go of it" in first and "Fast Startup" in first and "hibernation" in first and "Start Windows" in first and "Do not force" in first, done.stdout
        assert "pulled out of a running Windows" in first and "eject it there" in first, done.stdout
        assert done.stdout.count("mounted read-only") == 1, done.stdout


@pytest.mark.parametrize("fstype", ["ext4", "btrfs", "exfat"])
def test_a_read_only_drive_that_is_not_windows_own_does_not_blame_windows(box, fstype):
    done = box.run([box.lib], [mount_line(str(box.real), fstype, "ro,relatime")])
    assert "mounted read-only" in done.stdout and "Fast Startup" not in done.stdout and "did not let go" not in done.stdout, done.stdout


def test_noexec_is_a_problem_and_nosuid_is_not(box):
    done = box.run([box.lib], [mount_line(str(box.real), "ext4", "rw,nosuid,nodev,noexec,relatime")])
    assert done.returncode == 1 and "`noexec`" in done.stdout and "noexec" in done.stdout.split("Drive:")[1].splitlines()[0]
    done = box.run([box.lib], [mount_line(str(box.real), "ext4", "rw,nosuid,nodev,relatime")])
    assert done.returncode == 0, done.stdout


def test_a_folder_that_is_not_there_is_a_problem_that_names_the_mount(box):
    gone = box.tmp / "no" / "such" / "folder"
    done = box.run([gone], [])
    assert done.returncode == 1 and "The folder is not there" in done.stdout and "nofail" in done.stdout
    assert levels(done.stdout) == ["PROBLEM"]


def test_a_library_behind_a_link_is_judged_by_the_drive_the_link_leads_to(box):
    link = box.tmp / "link-to-games"
    link.symlink_to(box.lib)
    done = box.run([link], [mount_line(str(box.real), "ntfs3")])
    assert done.returncode == 1 and "NTFS" in done.stdout


def test_a_mount_point_with_a_space_is_found(box):
    spaced = box.tmp / "My Games"
    spaced.mkdir()
    done = box.run([spaced], [mount_line(str(Path(os.path.realpath(spaced))), "exfat")])
    assert done.returncode == 1 and "no Unix permissions" in done.stdout


def test_several_libraries_each_get_their_own_verdict_and_the_count_is_right(box):
    bad = box.tmp / "windows"
    bad.mkdir()
    gone = box.tmp / "gone"
    done = box.run([box.lib, bad, gone], [mount_line(str(box.real), "ext4"), mount_line(str(Path(os.path.realpath(bad))), "ntfs3", n=41)])
    assert done.returncode == 1 and done.stdout.rstrip().endswith("2 problems in 3 libraries. Nothing was changed.")
    assert done.stdout.count("Nothing wrong found.") == 1


def test_the_older_format_of_the_list_is_checked_too(box):
    done = box.run([box.lib], [mount_line(str(box.real), "ntfs3")], old=True)
    assert done.returncode == 1 and "NTFS" in done.stdout


# --- the cases that need a changed world: run in the program's own process ------------------------------------------------------------

@pytest.mark.parametrize("place", ["/mnt/games", "/var/mnt/games", "/media/games", "/run/media/player/games"])
def test_a_folder_in_a_place_for_drives_that_is_on_the_system_drive_means_the_drive_is_not_mounted(box, monkeypatch, place):
    m = load()
    monkeypatch.setattr(m.os.path, "realpath", lambda p: p)
    monkeypatch.setattr(m.os.path, "isdir", lambda p: not p.endswith("/steamapps"))          # the folder is there; Steam has not made steamapps in it
    monkeypatch.setattr(m.os, "access", lambda p, mode: True)
    monkeypatch.setattr(m.shutil, "disk_usage", lambda p: SimpleNamespace(total=900 * m.GIB, used=1, free=800 * m.GIB))
    only_root = m.read_mounts(ROOT_LINE)
    _, findings = m.check(place, "/var/home/player", only_root)
    assert any(f.level == "problem" and "should be another drive" in f.text for f in findings), findings
    # the same through the /var mount of an ostree system
    var_mount = m.read_mounts(ROOT_LINE + "\n30 22 0:40 /root/var /var rw,relatime - btrfs /dev/nvme0n1p3 rw,subvol=/root")
    if place.startswith("/var/"):
        assert any(f.level == "problem" and "should be another drive" in f.text for f in m.check(place, "/var/home/player", var_mount)[1])
    # a drive of its own mounted there: quiet
    own = m.read_mounts(ROOT_LINE + "\n" + mount_line(place, "ext4"))
    assert not any("should be another drive" in f.text for f in m.check(place, "/var/home/player", own)[1])
    # Steam has used the folder (steamapps is in it): it may be a plain folder of a PC with one drive, so only a note
    monkeypatch.setattr(m.os.path, "isdir", lambda p: True)
    _, findings = m.check(place, "/var/home/player", only_root)
    assert [f.level for f in findings if "should be another drive" in f.text] == ["note"]
    # a folder outside the places for drives, on the system drive, is just a folder
    assert not any("should be another drive" in f.text for f in m.check("/srv/games", "/var/home/player", only_root)[1])


def test_no_permission_to_write_is_a_problem_with_the_command_that_fixes_the_owner(box, monkeypatch):
    m = load()
    monkeypatch.setattr(m.os, "access", lambda p, mode: False)
    _, findings = m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))
    text = " ".join(f.text for f in findings if f.level == "problem")
    assert "cannot write" in text and "sudo chown \"$USER\"" in text
    quoted = box.tmp / "it's here"
    quoted.mkdir()
    _, findings = m.check(str(quoted), str(box.home), m.read_mounts(ROOT_LINE))
    assert "'" + str(quoted).replace("'", "'\\''") + "'" in " ".join(f.text for f in findings)


def test_little_free_space_is_a_note_and_not_a_problem(box, monkeypatch):
    m = load()
    monkeypatch.setattr(m.shutil, "disk_usage", lambda p: SimpleNamespace(total=500 * m.GIB, used=495 * m.GIB, free=5 * m.GIB))
    look, findings = m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))
    assert [f.level for f in findings] == ["note"] and "5 GiB free of 500 GiB" in look
    monkeypatch.setattr(m.shutil, "disk_usage", lambda p: SimpleNamespace(total=500 * m.GIB, used=100 * m.GIB, free=400 * m.GIB))
    assert m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))[1] == []


def test_a_full_drive_is_a_problem_with_one_thing_to_do(box, monkeypatch):
    """Steam can't update a game there anymore, and "0 problems" said that all was well (E-760)."""
    m = load()
    for free, level in ((0, "problem"), (m.GIB - 1, "problem"), (m.GIB, "note")):
        monkeypatch.setattr(m.shutil, "disk_usage", lambda p, free=free: SimpleNamespace(total=500 * m.GIB, used=500 * m.GIB - free, free=free))
        (finding,) = m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))[1]
        assert finding.level == level and ("Almost no space is left here, so Steam may not be able to update games. Delete a game" in finding.text) is (level == "problem"), finding


def test_a_library_under_var_outside_the_home_folder_is_a_note_with_the_way_out(box, monkeypatch):
    m = load()
    mounts = m.read_mounts(ROOT_LINE)
    _, f = m.check("/var/mnt/games", "/var/home/player", mounts)
    note = [x for x in f if x.level == "note" and "under /var" in x.text]
    assert len(note) == 1 and note[0].text.endswith("add it again by the path /mnt/games (the same folder) in Steam's Storage settings.")
    other, = [x for x in m.check("/var/games", "/var/home/player", mounts)[1] if "under /var" in x.text]
    assert other.text.endswith("as working places.")                              # only /var/mnt has a second name
    assert not [x for x in m.check("/var/home/player/Games", "/var/home/player", mounts)[1] if x.level == "note"]
    assert not [x for x in m.check("/mnt/games", "/var/home/player", mounts)[1] if "/var" in x.text]
    assert not [x for x in m.check("/home/player/Games", "/var/home/player", mounts)[1] if "/var" in x.text]


# --- not finding things ------------------------------------------------------------------------------------------------------------------

def test_without_steam_it_says_so_and_exits_with_2(tmp_path):
    home = tmp_path / "h"
    home.mkdir()
    done = subprocess.run([sys.executable, "-I", str(HELPER)], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "HOME": str(home)}, timeout=30)
    assert done.returncode == 2 and "not found" in done.stderr and "Start Steam" in done.stderr and done.stdout == ""


def test_the_default_places_are_searched_and_a_link_to_the_same_file_counts_once(tmp_path):
    home = tmp_path / "h"
    steam = home / ".local" / "share" / "Steam" / "config"
    steam.mkdir(parents=True)
    lib = tmp_path / "games"
    lib.mkdir()
    (steam / "libraryfolders.vdf").write_text(vdf(str(lib)))
    (home / ".steam").mkdir()
    (home / ".steam" / "steam").symlink_to(home / ".local" / "share" / "Steam")
    flat = home / ".var" / "app" / "com.valvesoftware.Steam" / ".local" / "share" / "Steam" / "config"
    flat.mkdir(parents=True)
    (flat / "libraryfolders.vdf").write_text(vdf(str(lib)))
    mi = tmp_path / "mi"
    mi.write_text(ROOT_LINE + "\n")
    done = subprocess.run([sys.executable, "-I", str(HELPER), "--mountinfo", str(mi)], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "HOME": str(home)}, timeout=30)
    assert done.returncode == 0, done.stdout + done.stderr
    assert done.stdout.count("Steam's list:") == 2                      # the native one (once, although two names lead to it) and the Flatpak's
    assert "com.valvesoftware.Steam" in done.stdout


def test_a_table_of_mounts_that_cannot_be_read_is_exit_2_not_a_clean_bill(box):
    (box.tmp / "l.vdf").write_text(vdf(str(box.lib)))
    done = subprocess.run([sys.executable, "-I", str(HELPER), "--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "none"), "--home", str(box.home)], capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"]}, timeout=30)
    assert done.returncode == 2 and "table of mounts" in done.stderr


def test_a_list_that_is_not_a_list_of_libraries_is_exit_2(box):
    (box.tmp / "l.vdf").write_text('"libraryfolders" { "0"')
    (box.tmp / "mi").write_text(ROOT_LINE + "\n")
    done = subprocess.run([sys.executable, "-I", str(HELPER), "--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)], capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"]}, timeout=30)
    assert done.returncode == 2 and "cannot be read" in done.stderr


@pytest.mark.parametrize("args", [["--nope"], ["--vdf"], ["extra"]])
def test_wrong_use_is_exit_2(box, args):
    done = subprocess.run([sys.executable, "-I", str(HELPER), *args], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "HOME": str(box.home)}, timeout=30)
    assert done.returncode == 2 and "usage" in done.stderr


# --- it changes nothing -------------------------------------------------------------------------------------------------------------------

def test_it_changes_nothing_and_starts_no_program_but_lsblk(box):
    log = box.tmp / "called"
    bin_dir = box.tmp / "bin"
    bin_dir.mkdir()
    for prog in ("sudo", "pkexec", "chown", "mount", "umount", "systemctl", "udisksctl", "chmod"):
        (bin_dir / prog).write_text(f'#!/bin/sh\necho "$0 $*" >> {log}\n')
        (bin_dir / prog).chmod(0o755)
    (box.lib / "keep").write_text("x")
    (box.tmp / "l.vdf").write_text(vdf(str(box.lib)))
    (box.tmp / "mi").write_text("\n".join([ROOT_LINE, mount_line(str(box.real), "ntfs3", "ro,noexec")]) + "\n")

    def snapshot():
        return sorted((str(p.relative_to(box.tmp)), p.lstat().st_mtime_ns, p.lstat().st_mode) for p in box.tmp.rglob("*"))
    before = snapshot()
    done = subprocess.run([sys.executable, "-I", str(HELPER), "--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)], capture_output=True, text=True,
                          env={"PATH": f"{bin_dir}:{os.environ['PATH']}"}, timeout=30)
    assert done.returncode == 1
    assert snapshot() == before and (box.lib / "keep").read_text() == "x" and not log.exists()
    src = HELPER.read_text()
    assert re.findall(r"subprocess\.(?:run|call|check_\w+|Popen|getoutput|getstatusoutput)\(\S*", src) == ['subprocess.run(["lsblk",'], "it only asks which drives there are"
    assert not re.search(r"os\.system|os\.popen|os\.exec|os\.remove|os\.unlink|os\.chmod|os\.chown|shutil\.(rmtree|move|copy)|open\([^)]*[\"']w", src)


# --- real shapes of the files: a layout like Bazzite's, a byte order mark, deep nesting, control characters ---------------------------------------

BAZZITE_TABLE = "\n".join([
    "22 1 0:21 / / ro,relatime shared:1 - overlay composefs ro,lowerdir=/run/ostree",
    "30 22 0:40 /root/var /var rw,relatime shared:5 - btrfs /dev/nvme0n1p3 rw,ssd,subvol=/root",
    "31 30 0:40 /root/var/home /var/home rw,relatime shared:5 - btrfs /dev/nvme0n1p3 rw,ssd,subvol=/root",
    "50 22 259:5 / /var/mnt/games rw,nosuid,nodev,relatime shared:9 - ext4 /dev/nvme1n1p1 rw",
    "51 22 8:17 / /run/media/player/DATA rw,nosuid,nodev,relatime shared:10 - btrfs /dev/sdb1 rw",
])


def as_if_on_bazzite(m, monkeypatch):
    """The program's own functions on a made-up Fedora-Atomic layout: /home is /var/home, /mnt is /var/mnt, the folders exist and are writable."""
    def real(p):
        for a, b in (("/home/", "/var/home/"), ("/mnt/", "/var/mnt/")):
            if p.startswith(a):
                return b + p[len(a):]
        return p
    monkeypatch.setattr(m.os.path, "realpath", real)
    monkeypatch.setattr(m.os.path, "isdir", lambda p: True)
    monkeypatch.setattr(m.os, "access", lambda p, mode: True)
    monkeypatch.setattr(m.shutil, "disk_usage", lambda p: SimpleNamespace(total=900 * m.GIB, used=100 * m.GIB, free=800 * m.GIB))


def test_the_usual_bazzite_layout_gets_no_problem(monkeypatch):
    m = load()
    as_if_on_bazzite(m, monkeypatch)
    mounts = m.read_mounts(BAZZITE_TABLE)
    home = "/var/home/player"
    for lib in ("/var/home/player/.local/share/Steam", "/home/player/.local/share/Steam", "/mnt/games", "/var/mnt/games", "/run/media/player/DATA/SteamLibrary", "/home/player/Games"):
        look, findings = m.check(lib, home, mounts)
        assert [f for f in findings if f.level == "problem"] == [], (lib, look, findings)
    assert [f.level for f in m.check("/var/mnt/games", home, mounts)[1]] == ["note"]                   # the /var note, and only that
    assert [x for x in m.check("/var/home/player2/Games", home, mounts)[1] if "under /var" in x.text]   # another person's home folder is not ours: "/var/home/player" is not a prefix by name
    assert m.check("/mnt/games", home, mounts)[1] == []


def test_the_same_layout_with_the_drive_not_mounted_is_found(monkeypatch):
    m = load()
    as_if_on_bazzite(m, monkeypatch)
    monkeypatch.setattr(m.os.path, "isdir", lambda p: not p.endswith("/steamapps"))           # an empty mount point: Steam has not made steamapps in it
    without = m.read_mounts("\n".join(l for l in BAZZITE_TABLE.splitlines() if "nvme1n1p1" not in l))
    _, findings = m.check("/mnt/games", "/var/home/player", without)
    assert any(f.level == "problem" and "should be another drive" in f.text for f in findings)


def test_a_list_with_a_byte_order_mark_and_windows_line_ends_is_read(box):
    text = vdf(str(box.lib)).replace("\n", "\r\n")
    (box.tmp / "l.vdf").write_bytes(b"\xef\xbb\xbf" + text.encode())
    (box.tmp / "mi").write_text("\n".join([ROOT_LINE, mount_line(str(box.real), "ext4")]) + "\n")
    done = subprocess.run([sys.executable, "-I", "-c", WITH_ROOM, str(HELPER), "--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)], capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"]}, timeout=30)
    assert done.returncode == 0 and "Nothing wrong found." in done.stdout, done.stdout + done.stderr


def test_braces_nested_thousands_deep_are_an_error_not_a_traceback(box):
    (box.tmp / "l.vdf").write_text('"libraryfolders" ' + '{ "0" ' * 5000)
    (box.tmp / "mi").write_text(ROOT_LINE + "\n")
    done = subprocess.run([sys.executable, "-I", str(HELPER), "--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)], capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"]}, timeout=60)
    assert done.returncode == 2 and "Traceback" not in done.stderr and "cannot be read" in done.stderr


def test_control_characters_in_a_path_are_not_sent_to_the_terminal(box):
    (box.tmp / "l.vdf").write_text('"libraryfolders" { "0" { "path" "/no/such\x1b[31mred\x07\x08\r/folder" } }')
    (box.tmp / "mi").write_text(ROOT_LINE + "\n")
    done = subprocess.run([sys.executable, "-I", str(HELPER), "--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)], capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"]}, timeout=30)
    assert done.returncode == 1
    assert not re.search(r"[\x00-\x08\x0b-\x1f\x7f]", done.stdout + done.stderr), repr(done.stdout)


# --- found by the independent review of the check --------------------------------------------------------------------------------------

def quiet_world(m, monkeypatch):
    monkeypatch.setattr(m.os.path, "isdir", lambda p: True)
    monkeypatch.setattr(m.os.path, "exists", lambda p: True)
    monkeypatch.setattr(m.os, "access", lambda p, mode: True)
    monkeypatch.setattr(m.shutil, "disk_usage", lambda p: SimpleNamespace(total=900 * m.GIB, used=1, free=800 * m.GIB))


def test_the_message_follows_what_bazzites_faq_says_and_no_more(box):
    for fstype in ("ntfs3", "fuseblk", "exfat"):
        text = box.run([box.lib], [mount_line(str(box.real), fstype)]).stdout
        assert "compatibility problems or data loss" in text and "FAT32 and exFAT" in text and "Btrfs or ext4" in text, text
        assert "fail to start" not in text and "Proton" not in text


def test_a_drive_that_mounts_on_first_use_is_seen_after_the_folder_was_looked_at(box, monkeypatch, capsys):
    """x-systemd.automount: the table first shows an autofs entry; looking at the folder mounts the real drive, and the table is read again."""
    m = load()
    real = str(box.real)
    mi = box.tmp / "mi"
    mi.write_text("\n".join([ROOT_LINE, mount_line(real, "autofs", "rw,relatime", "rw", "systemd-1")]) + "\n")
    (box.tmp / "l.vdf").write_text(vdf(str(box.lib)))
    real_isdir = m.os.path.isdir
    touched = []

    def isdir(p):
        if p == str(box.lib) and not touched:
            touched.append(p)
            mi.write_text(mi.read_text() + mount_line(real, "ntfs3", n=41) + "\n")       # the drive mounts now
        return real_isdir(p)
    monkeypatch.setattr(m.os.path, "isdir", isdir)
    rc = m.main(["--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(mi), "--home", str(box.home)])
    out = capsys.readouterr().out
    assert rc == 1 and "NTFS" in out and "Nothing wrong found" not in out, out


def test_a_drive_that_is_still_an_automount_entry_says_so(box):
    done = box.run([box.lib], [mount_line(str(box.real), "autofs", "rw", "rw", "systemd-1")])
    assert done.returncode == 0 and "NOTE" in done.stdout and "autofs" in done.stdout and "Run this again" in done.stdout


def test_a_library_that_is_a_file_is_not_called_an_unmounted_drive(box):
    f = box.tmp / "afile"
    f.write_text("x")
    done = box.run([f], [])
    assert done.returncode == 1 and "names a file, not a folder" in done.stdout and "not mounted" not in done.stdout


def test_a_note_alone_is_exit_0_and_is_counted_as_no_problem(box, monkeypatch, capsys):
    m = load()
    monkeypatch.setattr(m.shutil, "disk_usage", lambda p: SimpleNamespace(total=500 * m.GIB, used=498 * m.GIB, free=2 * m.GIB))
    (box.tmp / "l.vdf").write_text(vdf(str(box.lib)))
    (box.tmp / "mi").write_text("\n".join([ROOT_LINE, mount_line(str(box.real), "ext4")]) + "\n")
    rc = m.main(["--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)])
    out = capsys.readouterr().out
    assert rc == 0 and "NOTE: Less than" in out and "0 problems in 1 library" in out, out


def test_exactly_ten_gib_free_is_enough_and_one_byte_less_is_a_note(box, monkeypatch):
    m = load()
    for free, expect in ((10 * m.GIB, []), (10 * m.GIB - 1, ["note"])):
        monkeypatch.setattr(m.shutil, "disk_usage", lambda p, free=free: SimpleNamespace(total=500 * m.GIB, used=1, free=free))
        assert [f.level for f in m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))[1]] == expect


def test_a_failing_look_at_the_free_space_is_not_a_crash_and_not_a_finding(box, monkeypatch):
    m = load()

    def broken(p):
        raise OSError("no such device")
    monkeypatch.setattr(m.shutil, "disk_usage", broken)
    look, findings = m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))
    assert findings == [] and "free" not in look


def test_the_check_for_write_permission_asks_for_write_and_search_together(box, monkeypatch):
    m = load()
    asked = []
    monkeypatch.setattr(m.os, "access", lambda p, mode: asked.append(mode) or mode == (os.W_OK | os.X_OK))
    assert m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))[1] == []
    assert asked == [os.W_OK | os.X_OK]


def test_a_home_that_is_missing_or_relative_is_exit_2(box):
    env = {"PATH": os.environ["PATH"]}
    done = subprocess.run([sys.executable, "-I", str(HELPER)], capture_output=True, text=True, env=env, timeout=30)
    assert done.returncode == 2 and "No home folder" in done.stderr
    done = subprocess.run([sys.executable, "-I", str(HELPER), "--home", "relative/dir"], capture_output=True, text=True, env=env, timeout=30)
    assert done.returncode == 2 and "No home folder" in done.stderr


def test_a_second_list_that_is_cut_stops_the_check_even_after_a_good_one(box):
    (box.tmp / "good.vdf").write_text(vdf(str(box.lib)))
    (box.tmp / "cut.vdf").write_text('"libraryfolders" { "0"')
    (box.tmp / "mi").write_text("\n".join([ROOT_LINE, mount_line(str(box.real), "ext4")]) + "\n")
    done = subprocess.run([sys.executable, "-I", str(HELPER), "--vdf", str(box.tmp / "good.vdf"), "--vdf", str(box.tmp / "cut.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)],
                          capture_output=True, text=True, env={"PATH": os.environ["PATH"]}, timeout=30)
    assert done.returncode == 2 and "cannot be read as a list" in done.stderr


def test_a_list_with_no_library_a_table_without_mounts_or_an_unclosed_quote_is_exit_2_not_a_clean_bill(box):
    (box.tmp / "mi").write_text(ROOT_LINE + "\n")
    for text in ("", '"foo" { }', '"libraryfolders" "x"', '"libraryfolders" { "0" { "path" { } } }'):
        (box.tmp / "l.vdf").write_text(text)
        done = subprocess.run([sys.executable, "-I", str(HELPER), "--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)],
                              capture_output=True, text=True, env={"PATH": os.environ["PATH"]}, timeout=30)
        assert done.returncode == 2 and "0 problems" not in done.stdout, (text, done.stdout, done.stderr)
    (box.tmp / "l.vdf").write_text(vdf(str(box.lib)))
    (box.tmp / "mi").write_text("garbage\n")
    done = subprocess.run([sys.executable, "-I", str(HELPER), "--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)], capture_output=True, text=True,
                          env={"PATH": os.environ["PATH"]}, timeout=30)
    assert done.returncode == 2 and "empty" in done.stderr
    m = load()
    with pytest.raises(ValueError):
        m.parse_vdf('"libraryfolders" { "0" { "path" "/never/closed } }')


def test_the_same_folder_in_two_lists_is_checked_and_counted_once(box):
    (box.tmp / "a.vdf").write_text(vdf(str(box.lib)))
    (box.tmp / "b.vdf").write_text(vdf(str(box.lib)))
    (box.tmp / "mi").write_text("\n".join([ROOT_LINE, mount_line(str(box.real), "ntfs3")]) + "\n")
    done = subprocess.run([sys.executable, "-I", str(HELPER), "--vdf", str(box.tmp / "a.vdf"), "--vdf", str(box.tmp / "b.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)],
                          capture_output=True, text=True, env={"PATH": os.environ["PATH"]}, timeout=30)
    assert done.returncode == 1 and done.stdout.rstrip().endswith("1 problem in 1 library. Nothing was changed.")


def test_control_characters_are_hidden_everywhere_they_are_printed_and_other_letters_are_not(box, monkeypatch, capsys):
    m = load()
    esc = "\x1b[31m"
    odd = box.tmp / f"dir{esc}x"
    odd.mkdir()
    uni = box.tmp / "Spiele Größe ★"
    uni.mkdir()
    vdf_path = box.tmp / f"list{esc}.vdf"
    vdf_path.write_text(vdf(str(odd), str(uni)))
    mi = box.tmp / "mi"
    mi.write_text("\n".join([ROOT_LINE, mount_line(str(Path(os.path.realpath(odd))), "ntfs3", source=f"/dev/sd{esc}b1"), mount_line(str(Path(os.path.realpath(uni))), "ext4", n=41)]) + "\n")
    monkeypatch.setattr(m.os, "access", lambda p, mode: False)                     # so that the message with the folder's name in it is printed too
    m.main(["--vdf", str(vdf_path), "--mountinfo", str(mi), "--home", str(box.home)])
    out = capsys.readouterr().out
    assert not re.search(r"[\x00-\x08\x0b-\x1f\x7f]", out), repr(out)
    assert "\\x1b[31m" in out and "Spiele Größe ★" in out


def test_it_writes_nothing_and_starts_only_lsblk_in_any_branch_not_only_in_one(box, monkeypatch, capsys):
    """Every audit event of Python that writes, creates, removes, renames or starts something, over runs that reach every branch of the check."""
    import sys as _sys
    m = load()
    events = []
    active = [False]
    writing_flags = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
    names = {"os.mkdir", "os.rename", "os.remove", "os.rmdir", "os.chmod", "os.chown", "os.link", "os.symlink", "os.truncate", "os.utime", "os.setxattr", "os.removexattr",
             "os.system", "os.exec", "os.posix_spawn", "os.spawn", "os.fork", "subprocess.Popen", "shutil.copyfile", "shutil.copymode", "shutil.copystat", "shutil.rmtree", "shutil.move"}

    def hook(event, args):
        if not active[0]:
            return
        if event in names or (event == "open" and isinstance(args[2], int) and args[2] & writing_flags) or (event == "open" and isinstance(args[1], str) and set(args[1]) & set("wax+")):
            events.append((event, args[:2]))
    _sys.addaudithook(hook)
    (box.tmp / "keep").write_text("x")
    gone = box.tmp / "gone"
    afile = box.tmp / "afile"
    afile.write_text("x")
    spaced = box.tmp / "My Games"
    spaced.mkdir()
    lines = [ROOT_LINE, mount_line(str(box.real), "ntfs3", "ro,noexec"), mount_line(str(Path(os.path.realpath(spaced))), "autofs", n=41)]
    (box.tmp / "mi").write_text("\n".join(lines) + "\n")
    (box.tmp / "l.vdf").write_text(vdf(str(box.lib), str(gone), str(afile), str(spaced), "/var/mnt/zzz-none", "/mnt/zzz-none"))
    args = ["--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)]
    active[0] = True
    try:
        m.main(args)                                                           # the real world: missing, file, ntfs3 ro noexec, autofs, /var
        monkeypatch.setattr(m.os, "access", lambda p, mode: False)             # no permission
        m.main(args)
        monkeypatch.setattr(m.shutil, "disk_usage", lambda p: SimpleNamespace(total=500 * m.GIB, used=499 * m.GIB, free=1 * m.GIB))   # little space
        m.main(args)
    finally:
        active[0] = False
    capsys.readouterr()
    assert [(event, what[0]) for event, what in events] == [("subprocess.Popen", "lsblk")], events            # asked once, for the folders that are not there


# --- the recipe and the image ---------------------------------------------------------------------------------------------------------

needs_just = pytest.mark.skipif(shutil.which("just") is None, reason="just is not installed (pip install rust-just)")


@needs_just
def test_the_recipe_runs_the_check_and_prints_no_error_banner_for_a_problem(box):
    home = box.home
    steam = home / ".local" / "share" / "Steam" / "config"
    steam.mkdir(parents=True)
    (steam / "libraryfolders.vdf").write_text(vdf(str(box.tmp / "gone")))
    d = box.tmp / "j"
    d.mkdir()
    (d / "t.just").write_text(JUST.read_text().replace("/usr/libexec/tgos/tgos-game-drives", str(HELPER)))
    done = subprocess.run(["just", "--justfile", str(d / "t.just"), "check-game-drives"], capture_output=True, text=True, env={"PATH": os.environ["PATH"], "HOME": str(home)}, timeout=60)
    assert done.returncode == 1 and "The folder is not there" in done.stdout
    assert "error:" not in done.stderr                                  # [no-exit-message]: exit status 1 is the answer, not a failed recipe


def test_the_recipe_is_in_the_gaming_group_and_takes_no_words():
    text = JUST.read_text()
    assert re.search(r'\[group\("gaming"\)\]\n\[no-exit-message\]\ncheck-game-drives:\n    #!/usr/bin/bash\n    exec /usr/libexec/tgos/tgos-game-drives\n', text)


def test_the_helper_is_a_python_program_that_the_build_checks():
    text = HELPER.read_text()
    assert text.startswith("#!/usr/bin/python3 -I\n")
    compile(text, str(HELPER), "exec")
    assert "/usr/libexec/tgos/tgos-game-drives" in (REPO / "image" / "build" / "build.sh").read_text()
