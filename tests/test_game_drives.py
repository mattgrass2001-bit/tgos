"""Everyday annoyances 7 and 12 of docs/linux-annoyances.md: `ujust check-game-drives` reads Steam's list of library folders and the table of mounts and says, without changing anything,
what is wrong with the drives that hold the games (not mounted, Windows format, read-only, noexec, no permission, little space). UNIT: the program is run with Python against
made-up lists and mount tables, and the recipe with `just`; no Steam was started and no real drive was looked at, so what it says about real PCs is [UNTESTED]."""
from __future__ import annotations

import errno
import importlib.machinery
import importlib.util
import os
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
import time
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


def silent(m, monkeypatch, place, seconds: float) -> None:
    """A drive that doesn't answer in this test: whoever looks at PLACE or at something in it waits a minute, and the program itself must never look. The program waits SECONDS for an answer."""
    real, parent = os.lstat, os.getpid()

    def lstat(p, *a, **k):
        if f"{os.fsdecode(p)}/".startswith(f"{place}/"):
            assert os.getpid() != parent, "looked at in the program itself"
            time.sleep(60)
        return real(p, *a, **k)
    monkeypatch.setattr(m.os, "lstat", lstat)
    for name in ("isdir", "isfile"):                                              # they ask the kernel by another way, and realpath asks lstat
        monkeypatch.setattr(m.os.path, name, lambda p, ask=getattr(os.path, name): ask(os.path.realpath(p)))
    monkeypatch.setattr(m, "ANSWER_SECONDS", seconds)
    monkeypatch.setattr(m.in_time, "__defaults__", (seconds,))
    monkeypatch.setattr(m.stops_at, "__defaults__", (seconds,))


def fails(m, monkeypatch, place: str, number: int) -> None:
    """The kernel's answer for PLACE is this error."""
    def asks(real):
        def ask(p=".", *a, **k):
            if not isinstance(p, int) and os.fsdecode(p) == place:
                raise OSError(number, os.strerror(number), p)
            return real(p, *a, **k)
        return ask
    for name in ("scandir", "stat", "listdir"):
        monkeypatch.setattr(m.os, name, asks(getattr(os, name)))
    for name in ("isdir", "exists"):
        monkeypatch.setattr(m.os.path, name, lambda p, ask=getattr(os.path, name): os.fspath(p) != place and ask(p))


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
    for opts, sup, fstype in (("ro,relatime", "rw", "ext4"), ("ro,relatime", "ro", "ext4"), ("ro,relatime", "ro", "btrfs"), ("rw,relatime", "ro", "xfs")):
        done = box.run([box.lib], [mount_line(str(box.real), fstype, opts, sup)])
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


def test_a_drive_that_stopped_taking_changes_after_an_error_is_not_called_healthy(box, monkeypatch):
    """ext4 on Linux 6.18: the table keeps `rw` and says `emergency_ro` in the file system's options (seen with a loop image and the kernel's own trigger_fs_error)."""
    line = mount_line(str(box.real), "ext4", "rw,relatime", "rw,errors=remount-ro,emergency_ro")
    done = box.run([box.lib], [line])
    assert done.returncode == 1 and levels(done.stdout) == ["PROBLEM"] and "This drive has an error and takes no changes anymore" in done.stdout and "READ-ONLY" in done.stdout, done.stdout
    m = load()
    owned_by(m, monkeypatch, {box.real: 0}, {})
    assert not any("chown" in f.text for f in m.check(str(box.lib), str(box.home), m.read_mounts(f"{ROOT_LINE}\n{line}"))[1])            # it was the same command each time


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
    assert "To have it opened at every login, a USB drive too, switch it on in System Settings, under Disks & Cameras > Device Auto-Mount." in done.stdout          # the names in Plasma 6.8.4
    assert done.returncode == 1 and "The folder is not there" in done.stdout and "nofail" in done.stdout
    assert levels(done.stdout) == ["PROBLEM"]
    link = box.tmp / "link"
    link.symlink_to(gone)
    done = box.run([link], [])
    assert done.returncode == 1 and "The folder is not there" in done.stdout and "not a folder" not in done.stdout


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


def test_the_empty_place_of_a_missing_drive_is_not_given_to_the_player(box, monkeypatch):
    """It is root's, and that keeps Steam from filling the system's drive while the other one is missing. The command for a drive that was just formatted took that away."""
    m = load()
    monkeypatch.setattr(m, "DRIVE_FOLDERS", (f"{box.real.parent}/",))
    monkeypatch.setattr(m, "disks", lambda: [])
    owned_by(m, monkeypatch, {box.real: 0}, {})
    text, = [f.text for f in m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))[1]]
    assert "that drive is not mounted" in text and "chown" not in text and "you cannot write in it. Steam's Storage settings can add a folder of your own as a library." in text


ME, SOMEONE, NOBODY_HERE = 1000, 1001, 4242


def owned_by(m, monkeypatch, owners, modes):
    """The folders in `owners` belong to these account numbers, all others to us, and only their owner can write in them; `modes`: folders of ours that are write-protected."""
    owners = {str(k): v for k, v in owners.items()}
    real, link = os.stat, os.lstat

    class Owned:
        def __init__(self, st, uid):
            self.st, self.st_uid = st, uid

        def __getattr__(self, name):
            return getattr(self.st, name)

    monkeypatch.setattr(m.os, "stat", lambda p, *a, **k: Owned(real(p, *a, **k), owners.get(str(p), ME)))
    monkeypatch.setattr(m.os, "lstat", lambda p, *a, **k: Owned(link(p, *a, **k), owners.get(str(p), ME)))
    monkeypatch.setattr(m.os, "getuid", lambda: ME)
    monkeypatch.setattr(m.os, "access", lambda p, mode: owners.get(str(p), ME) == ME and str(p) not in modes)
    monkeypatch.setattr(m, "account", {0: "root", ME: "me", SOMEONE: "alex"}.get)


@pytest.mark.parametrize("owners, fstype, says, never", [
    ({"": SOMEONE}, "ext4", ["You cannot write in this folder", "It belongs to alex, another account on this PC.", "a folder of your own"], ["chown", "account number"]),
    ({"": SOMEONE, "steamapps": SOMEONE, "steamapps/common": SOMEONE}, "ext4", ["It belongs to alex"], ["chown"]),
    ({"": 0, "steamapps/common": SOMEONE}, "ext4", ["It belongs to alex"], ["chown"]),                                   # not somebody else's games
    ({"": 0}, "ext4", ["It belongs to root", '`sudo chown -h "$USER" LIB`'], ["-R"]),
    ({"": 0, "steamapps": 0}, "btrfs", ['`sudo chown -h "$USER" LIB; sudo chown -R --from=root "$USER" LIB/steamapps`'], []),
    ({"steamapps": NOBODY_HERE}, "ext4", ["You cannot write in LIB/steamapps:", "account number 4242, which this PC does not have", '`sudo chown -R --from=4242 "$USER" LIB/steamapps`'], ["`sudo chown -h \"$USER\" LIB"]),
    ({"steamapps": NOBODY_HERE, "steamapps/common/Game": 0}, "ext4", ['`sudo chown -R --from=root "$USER" LIB/steamapps; sudo chown -R --from=4242 "$USER" LIB/steamapps`'], []),
    ({"steamapps": 0, "steamapps/common/Game": SOMEONE}, "ext4", ['`sudo chown -R --from=root "$USER" LIB/steamapps`'], ["alex"]),
    ({"steamapps/downloading": 0}, "ext4", ["You cannot write in LIB/steamapps/downloading:", '`sudo chown -R --from=root "$USER" LIB/steamapps`'], []),
    ({"steamapps/compatdata": 0}, "ext4", ["You cannot write in LIB/steamapps/compatdata:"], []),
    ({"": 0}, "exfat", ["add uid=1000,gid=1000 to its options"], ["chown"]), ({"": 0}, "vfat", ["uid=1000,gid=1000"], ["chown"]),
    ({"": 0}, "cifs", ["uid=1000,gid=1000"], ["chown"]), *(({"": 0}, fs, ["the server decides"], ["chown", "uid=", "formatted"]) for fs in ("nfs4", "9p")),
    *(({"": 0}, fs, ["the program that mounted it decides who can write there"], ["chown", "uid=", "formatted", "server"]) for fs in ("fuse.sshfs", "fuse.rclone")),
    ({"": 0}, "fuse.mergerfs", ['`sudo chown -h "$USER" LIB`'], ["decides"])])
def test_what_helps_when_a_folder_cannot_be_written_depends_on_whose_it_is(box, monkeypatch, owners, fstype, says, never):
    """KI-576: `sudo chown` was the answer also for another account's library, for FAT, and never for the folders inside, where "Nothing wrong found" stood."""
    m = load()
    (box.lib / "steamapps/common/Game").mkdir(parents=True)
    (box.lib / "steamapps/downloading").mkdir()
    (box.lib / "steamapps/compatdata").mkdir()
    owned_by(m, monkeypatch, {box.lib / k if k else box.lib: v for k, v in owners.items()}, {})
    _, findings = m.check(str(box.lib), str(box.home), m.read_mounts("\n".join([ROOT_LINE, mount_line(str(box.real), fstype)])))
    text, = [f.text for f in findings if f.level == "problem" and "cannot write" in f.text]
    for part in says:
        assert part.replace("LIB", str(box.lib)) in text, text
    for part in never:
        assert part.replace("LIB", str(box.lib)) not in text, text


def test_a_folder_of_ones_own_that_is_write_protected_and_a_read_only_drive(box, monkeypatch):
    m = load()
    (box.lib / "steamapps").mkdir()
    owned_by(m, monkeypatch, {box.lib / "steamapps": ME}, {str(box.lib / "steamapps")})
    look = lambda: [f.text for f in m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))[1] if f.level == "problem"]
    for mode in (0o555, 0o600, 0o355):
        (box.lib / "steamapps").chmod(mode)
        text, = look()
        assert f"`chmod u+rwx {box.lib}/steamapps`" in text and "sudo" not in text
    # nothing is missing there, so the command would change nothing, and the next check would print it again
    (box.lib / "steamapps").chmod(0o755)
    text, = look()
    assert "It is yours, but the system lets nobody change it. Steam's Storage settings" in text and "chmod" not in text
    owned_by(m, monkeypatch, {box.lib: 0}, {})
    findings = m.check(str(box.lib), str(box.home), m.read_mounts("\n".join([ROOT_LINE, mount_line(str(box.real), "ext4", "ro,relatime")])))[1]
    assert [f.level for f in findings] == ["problem"] and "read-only" in findings[0].text and "chown" not in findings[0].text


def test_a_library_that_can_be_written_everywhere_is_clean_with_or_without_steamapps(box, monkeypatch):
    m = load()
    owned_by(m, monkeypatch, {}, {})
    assert m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))[1] == []
    (box.lib / "steamapps").mkdir()
    assert m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))[1] == []


@pytest.mark.parametrize("owners, fstype, level, says, never", [
    ({"10": SOMEONE}, "ext4", "note", ["The Windows folder of one game (its number in Steam's store is 10) belongs to alex, another account", "a library that only your account uses"], ["chown"]),
    ({"10": 0}, "ext4", "problem", ["belongs to root", 'This makes it yours: `sudo chown -R --from=root "$USER" LIB/steamapps/compatdata/10`'], ["alex", "first"]),
    ({"10": NOBODY_HERE, "20": NOBODY_HERE}, "btrfs", "problem", ["2 games (their numbers in Steam's store: 10, 20)", "belongs to account number 4242, which this PC does not have.", "This makes them yours", "/compatdata/10 LIB/steamapps/compatdata/20`"], ["to root"]),
    ({"9": 0, "10": NOBODY_HERE}, "ext4", "problem", ["(their numbers in Steam's store: 9, 10) belongs to root or account number 4242, which this PC does not have.",
                                                              '`sudo chown -R --from=root "$USER" LIB/steamapps/compatdata/9; sudo chown -R --from=4242 "$USER" LIB/steamapps/compatdata/10`'], []),
    ({"10": 0}, "ntfs3", "problem", ["belongs to root", "a drive with Btrfs or ext4"], ["chown"]), ({"10": 0}, "cifs", "problem", ["a drive with Btrfs or ext4"], ["chown"]),
    ({"10": 0}, "nfs4", "problem", ["a drive with Btrfs or ext4"], ["chown"]), ({"10": 0}, "fuse.sshfs", "problem", ["a drive with Btrfs or ext4"], ["chown"]),
    ({str(n): 0 for n in range(1, 24)}, "ext4", "problem", ["23 games (their numbers in Steam's store: 1, 2, 3, 4, 5 and more)", "This makes 20 of them yours", "/20` Then run this check again."], ["compatdata/21"]),
    ({"10": ME, "20": ME}, "ext4", None, [], []), ({"nothing": 0}, "ext4", None, [], [])])
def test_a_windows_folder_of_another_account_is_found(box, monkeypatch, owners, fstype, level, says, never):
    """KI-578: Wine starts nothing from a folder that belongs to someone else, also where this person can write. "Nothing wrong found" stood there."""
    m = load()
    for n in owners:
        (box.lib / "steamapps/compatdata" / n / "pfx").mkdir(parents=True)
    (box.lib / "steamapps/compatdata/30").mkdir()                                       # not started yet: no pfx in it
    (box.lib / "steamapps/compatdata/0").write_text("")
    owned_by(m, monkeypatch, {box.lib / "steamapps/compatdata" / n / "pfx": v for n, v in owners.items()}, {})
    found = [f for f in m.check(str(box.lib), str(box.home), m.read_mounts("\n".join([ROOT_LINE, mount_line(str(box.real), fstype)])))[1] if "Windows folder" in f.text]
    assert [f.level for f in found] == ([level] if level else [])
    for part in says:
        assert part.replace("LIB", str(box.lib)) in found[0].text, found[0].text
    assert not any(part in found[0].text for part in never)


def test_with_folders_of_two_owners_only_those_of_nobody_are_made_ones_own(box, monkeypatch):
    m = load()
    base = box.lib / "steamapps/compatdata"
    for n in ("10", "20", "30"):
        (base / n / "pfx").mkdir(parents=True)
    owned_by(m, monkeypatch, {base / "10/pfx": SOMEONE, base / "20/pfx": 0, base / "30/pfx": ME}, {})
    note, problem = [f for f in m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))[1] if "Windows folder" in f.text]
    assert (note.level, problem.level) == ("note", "problem")
    assert f'`sudo chown -R --from=root "$USER" {base}/20`' in problem.text and "alex" in note.text


def test_a_folder_that_another_account_keeps_closed_is_never_made_ones_own(box, monkeypatch):
    """The first command named compatdata as a whole: with it went a folder that nobody could look into, one without a pfx, and whatever else another account keeps there."""
    m = load()
    base = box.lib / "steamapps/compatdata"
    for n in ("10", "20/pfx", "30", "alexs-saves"):
        (base / n).mkdir(parents=True)
    owned_by(m, monkeypatch, {base / "10": SOMEONE, base / "20/pfx": 0, base / "30": SOMEONE, base / "alexs-saves": SOMEONE}, {})
    note, problem = [f.text for f in m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))[1] if "Windows folder" in f.text]
    assert "10, 30) belongs to alex" in note and f'`sudo chown -R --from=root "$USER" {base}/20`' in problem
    # also when only one thing in another account's folder is root's: with a command for it, the other person's game would not start anymore
    for part in ("20/pfx/drive_c", "20/version", "20"):
        (base / "20/pfx/drive_c").mkdir(exist_ok=True)
        (base / "20/version").touch()
        owned_by(m, monkeypatch, {base / "20/pfx": 0, base / part: SOMEONE}, {})
        found = [f for f in m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))[1] if "Windows folder" in f.text]
        assert [f.level for f in found] == ["note"] and "20) belongs to alex" in found[0].text and "chown" not in found[0].text, part


AS_ROOT = pytest.mark.skipif(os.getuid() != 0, reason="needs root: real files of several accounts")
OLD = 54321                     # a number that this PC has no account for, as on a drive from another one


@pytest.fixture
def pc():
    """A place that every account may enter. pytest closes its own folders again whenever another run of it starts."""
    with tempfile.TemporaryDirectory(dir="/tmp") as d:
        os.chmod(d, 0o755)
        yield Path(os.path.realpath(d))
        if shutil.which("chattr"):
            subprocess.run(["chattr", "-R", "-i", d], capture_output=True)


# The program as a module, for a Python of its own.
AS_M = f"import importlib.machinery as im, importlib.util as iu; s = iu.spec_from_loader('g', im.SourceFileLoader('g', {str(HELPER)!r})); m = iu.module_from_spec(s); s.loader.exec_module(m)"


def as_daemon(library, home, drives=(), mounts=(), locked=()) -> str:
    """What the check says to the account `daemon`, which then runs the commands. `locked`: folders that count as locked against every change."""
    me = pwd.getpwnam("daemon")
    script = (f"{AS_M}; import os; os.setgroups([]); os.setgid({me.pw_gid}); os.setuid({me.pw_uid}); real = m.locked; m.locked = lambda p: p in {tuple(locked)!r} or real(p); "
              f"m.DRIVE_FOLDERS += {tuple(drives)!r}; print('\\n'.join(m.show(f.text) for f in m.check({str(library)!r}, {str(home)!r}, m.read_mounts({chr(10).join([ROOT_LINE, *mounts])!r}))[1]))")
    said = subprocess.run([sys.executable, "-B", "-W", "ignore", "-c", script], capture_output=True, text=True, check=True).stdout
    for command in re.findall(r"`(sudo chown [^`]+)`", said):
        subprocess.run(["bash", "-c", 'sudo() { "$@"; }; ' + command], env={"PATH": "/usr/bin:/bin", "USER": "daemon"}, check=True)
    return said


@AS_ROOT
def test_the_commands_as_printed_never_reach_another_accounts_files(pc):
    """With real owners and the real chown. The first commands took over whole folders: also what another account keeps in a folder of root's that the check cannot look into."""
    me, other = pwd.getpwnam("daemon"), pwd.getpwnam("bin")
    top, home = pc / "disk", pc / "home"
    apps, out = top / "steamapps", pc / "mine"
    whose = {"": 0, "steamapps": 0, "steamapps/common": 0, "steamapps/common/Hers": other.pw_uid, "steamapps/common/Hers/save": other.pw_uid, "steamapps/common/Old": OLD, "steamapps/closed": 0,
             "steamapps/closed/hers": other.pw_uid, "steamapps/compatdata": 0, "steamapps/compatdata/10": 0, "steamapps/compatdata/10/pfx": 0, "steamapps/compatdata/20": other.pw_uid,
             "steamapps/compatdata/20/pfx": 0, "steamapps/compatdata/20/pfx/save": other.pw_uid}
    for d in (home, out, *(top / k for k in whose)):
        d.mkdir(parents=True, exist_ok=True)
    (apps / "common/link").symlink_to(out)
    for k, uid in whose.items():
        os.chown(top / k, uid, uid)
    (apps / "closed").chmod(0o700)
    first = as_daemon(top, home)
    assert "--from=root" in first and "--from=54321" in first
    after = {k: (top / k).stat().st_uid for k in whose}
    assert {k for k, uid in after.items() if uid == other.pw_uid} == {k for k, uid in whose.items() if uid == other.pw_uid}                          # hers stay hers
    assert {uid for k, uid in after.items() if whose[k] != other.pw_uid} == {me.pw_uid} and out.stat().st_uid == 0                                   # and nothing behind a link changes hands
    again = as_daemon(top, home)
    assert "cannot write" not in again and "chown" not in again


LIB, OTHER = "disk/Lib", "disk/steamapps"          # a library, and a folder steamapps in another place
# what is there: a folder ends with "/" and is root's unless it says whose; `a -> b` is a link. Then the words at the end, or None when all is well, and whether the first run gives a command.
ADVICE = {
    "formatted": ([f"{LIB}/"], None, True),
    "steamapps elsewhere": ([f"{LIB}/", f"{LIB}/steamapps -> {OTHER}", f"{OTHER}/common/"], None, True),
    "steamapps under another name": ([f"{LIB}/", f"{LIB}/steamapps -> disk/games", "disk/games/common/Game/", "disk/games/compatdata/10/pfx/"], None, True),
    "steamapps leads to a folder that isn't Steam's": ([f"{LIB}/ daemon", f"{LIB}/steamapps -> disk/backup daemon", "disk/backup/etc/"], None, True),
    "all but compatdata mine": ([f"{LIB}/ daemon", f"{LIB}/steamapps/ daemon", f"{LIB}/steamapps/compatdata/"], None, True),
    "compatdata elsewhere": ([f"{LIB}/steamapps/", f"{LIB}/steamapps/compatdata -> disk/proton", "disk/proton/10/pfx/drive_c/"], None, True),
    "compatdata in the library": ([f"{LIB}/steamapps/", f"{LIB}/steamapps/compatdata -> {LIB}/proton", f"{LIB}/proton/10/pfx/"], None, True),
    "all from another PC": ([f"{LIB}/ {OLD}", f"{LIB}/steamapps/ {OLD}", f"{LIB}/steamapps/compatdata -> disk/proton {OLD}", f"disk/proton/ {OLD}", f"disk/proton/10/ {OLD}", f"disk/proton/10/pfx/ {OLD}"], None, True),
    "the library is a link from another PC": (["disk/real/", f"{LIB} -> disk/real {OLD}"], None, True),
    "only the Windows folder elsewhere": ([f"{LIB}/ daemon", f"{LIB}/steamapps/ daemon", f"{LIB}/steamapps/compatdata/ daemon", f"{LIB}/steamapps/compatdata/10/", f"{LIB}/steamapps/compatdata/10/pfx -> disk/p daemon",
                                           "disk/p/drive_c/"], None, True),
    "root's folder around my Windows folder": ([f"{LIB}/ daemon", f"{LIB}/steamapps/ daemon", f"{LIB}/steamapps/compatdata/ daemon", f"{LIB}/steamapps/compatdata/10/", f"{LIB}/steamapps/compatdata/10/pfx/ daemon"], None, True),
    # what another account can make, so that a command would give away what is not the player's
    "her link in the library": ([f"{LIB}/steamapps/", f"{LIB}/steamapps/downloading -> secret bin", "secret/ root 700"], "TMP/disk/Lib/steamapps/downloading belongs to bin, another account on this PC.", True),
    "her library": (["shared/ bin", "secret/", "shared/Lib -> secret bin"], "TMP/shared belongs to bin", False),
    "her library, with a slash": (["shared/ root 777", "secret/", "shared/Lib -> secret bin"], "TMP/shared/Lib belongs to bin", False),
    "my link to her link": (["shared/ root 777", "secret/", "shared/Lib -> secret bin", f"{LIB} -> shared/Lib daemon"], "TMP/shared/Lib belongs to bin", False),
    "my steamapps leads to her link": (["shared/ root 777", f"{LIB}/ daemon", f"{OTHER}/common/x/", f"shared/apps -> {OTHER} bin", f"{LIB}/steamapps -> shared/apps daemon"], "TMP/shared/apps belongs to bin", False),
    "her link above the library": (["shared/ root 777", "secret/Lib/", "shared/games -> secret bin", f"{LIB} -> shared/games/Lib daemon"], "TMP/shared/games belongs to bin", False),
    "her link holds root's Windows folders": (["shared/ root 777", "secret/ root 777", "secret/steamapps/ root 777", "secret/steamapps/compatdata/ root 777", "secret/steamapps/compatdata/10/pfx/drive_c/", "shared/Lib -> secret bin",
                                               f"{LIB} -> shared/Lib daemon"], "TMP/shared/Lib belongs to bin", False),
    "root's library in her folder": (["shared/ bin", "shared/Lib/", f"{LIB} -> shared/Lib daemon"], "TMP/shared belongs to bin", False),
    "made in her container": ([f"{LIB}/ 525287"], "It belongs to account number 525287, which this PC does not have. Steam's Storage settings", False),
    "another PC's link to a folder of this one": ([f"{LIB}/ daemon", f"{LIB}/steamapps -> other/secret {OLD}", "other/secret/common/", "other/secret/etc/"],
                                                  "TMP/disk/Lib/steamapps is a link that you didn't make, and it leads to another drive: TMP/other/secret. Steam's Storage settings", False),
    "another PC's root made it": ([f"{LIB}/steamapps/ daemon", f"{LIB}/steamapps/compatdata -> other/secret", "other/secret/"], "TMP/disk/Lib/steamapps/compatdata is a link that you didn't make", True),
    "a Windows folder that is closed to me": ([f"{LIB}/steamapps/compatdata/ daemon", f"{LIB}/steamapps/compatdata/10 -> disk/closed/10 daemon", "disk/closed/ root 755", "disk/closed/10/pfx/drive_c/", "disk/closed/10/pfx/ root 700"],
                                              "TMP/disk/Lib/steamapps/compatdata/10 can't be looked at.", True),
    "my own link to another drive": ([f"{LIB}/ daemon", f"{LIB}/steamapps -> other/games daemon", "other/games/common/", "other/games/compatdata/10/pfx/"], None, True),
    "Japanese and Persian names": ([f"{LIB}/ daemon", f"{LIB}/steamapps -> disk/ゲーム\u3000it's\u200cنیم daemon", "disk/ゲーム\u3000it's\u200cنیم/common/"], None, True),
    "a locked folder in the middle": ([f"{LIB}/steamapps/ {OLD}", f"{LIB}/steamapps/common/ root locked", f"{LIB}/steamapps/compatdata/ {OLD}"], "TMP/disk/Lib/steamapps/common is locked against every change (`chattr +i`).", True),
    "a locked library": ([f"{LIB}/ root locked"], "TMP/disk/Lib is locked against every change", False),
    "my own locked library": ([f"{LIB}/ daemon locked"], "TMP/disk/Lib is locked against every change", False),
    # drives on which a command changes nothing: it was the same one each time
    "a read-only drive": ([f"{LIB}/ daemon", f"{LIB}/steamapps -> ro/steamapps daemon", "ro/steamapps/"], "TMP/disk/Lib/steamapps is on a drive that is mounted read-only. Steam's Storage settings", False),
    "a read-only drive for one game": ([f"{LIB}/steamapps/compatdata/ daemon", f"{LIB}/steamapps/compatdata/10 -> ro/10 daemon", "ro/10/pfx/drive_c/"], "TMP/disk/Lib/steamapps/compatdata/10 is on a drive that is mounted read-only.", True),
    "a Windows drive for compatdata": ([f"{LIB}/steamapps/common/", f"{LIB}/steamapps/compatdata -> ntfs/proton", "ntfs/proton/"], "On this file system the mount options say whose the files are.", True),
}


@AS_ROOT
@pytest.mark.parametrize("case", ADVICE)
def test_whoever_follows_the_advice_gets_to_the_end_of_it(pc, case):
    """The check is run again and again, and each time its commands as well. It ends when nothing is left to do, or with words instead of a command, and what is `secret` or another account's stays as it is."""
    there, words, command = ADVICE[case]
    locked = []
    home = pc / "home"
    home.mkdir()
    number = lambda who: int(who) if who.isdigit() else pwd.getpwnam(who).pw_uid
    for line in there:
        what, _, rest = line.partition(" ")
        path, more = pc / what, rest.split(" ") if rest else []
        if more[:1] == ["->"]:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.symlink_to(pc / more[1])
            os.lchown(path, number((more[2:] or ["root"])[0]), 0)
        else:
            path.mkdir(parents=True, exist_ok=True)
            os.chown(path, number((more or ["root"])[0]), 0)
            if "locked" in more:
                if not shutil.which("chattr") or subprocess.run(["chattr", "+i", str(path)], capture_output=True).returncode:
                    locked.append(str(path))                     # a container may not do it: then the program is told that it is
            else:
                path.chmod(int((more[1:] or ["755"])[0], 8))
    not_mine = lambda: {p: p.lstat().st_uid for p in (pc, *pc.rglob("*")) if p.lstat().st_uid not in (0, OLD, pwd.getpwnam("daemon").pw_uid) or "secret" in p.parts or p.is_relative_to(pc / "shared")}
    before = not_mine()
    library = f"{pc}/{'shared/Lib' if 'her library' in case else LIB}{'/' if 'slash' in case else ''}"
    mounts = [mount_line(str(pc), "ext4"), mount_line(f"{pc}/ro", "ext4", n=41, opts="ro"), mount_line(f"{pc}/ntfs", "ntfs3", n=42), mount_line(f"{pc}/other", "ext4", n=43)]
    said = [as_daemon(library, home, (f"{pc}/",), mounts, locked) for _ in range(4)]
    assert ("chown" in said[0]) is command and "``" not in said[0], said[0]
    assert "chown" not in said[2] and said[2] == said[3], said[2:]
    assert words.replace("TMP", str(pc)) in said[3] if words else not re.search("cannot write|Windows folder", said[3]), said[3]
    assert not_mine() == before
    if case == "steamapps under another name":
        assert (pc / "disk/games/common/Game").stat().st_uid == pwd.getpwnam("daemon").pw_uid
    if case == "steamapps leads to a folder that isn't Steam's":
        assert (pc / "disk/backup/etc").stat().st_uid == 0


@AS_ROOT
def test_thirty_games_of_two_owners_take_two_commands(pc):
    lib, base = pc / "Lib", pc / "Lib/steamapps/compatdata"
    (pc / "home").mkdir()
    for n in range(1, 31):
        (base / f"{n}/pfx").mkdir(parents=True)
        os.chown(base / f"{n}", OLD, OLD)
    for d in (lib, lib / "steamapps", base):
        os.chown(d, pwd.getpwnam("daemon").pw_uid, 0)
    first, second, third = (as_daemon(lib, pc / "home") for _ in range(3))
    assert "30 games" in first and "This makes 20 of them yours" in first and "10 games" in second and "This makes them yours" in second and "again" not in second and "Windows folder" not in third


def test_a_slow_disk_with_many_games_is_not_called_silent(box, monkeypatch):
    """500 games on a hard disk needed more than the ten seconds, and the drive was then "not answering" and "may be failing"."""
    m = load()
    for n in range(1, 9):
        (box.lib / f"steamapps/compatdata/{n}/pfx").mkdir(parents=True)
    owned_by(m, monkeypatch, {box.lib / f"steamapps/compatdata/{n}/pfx": 0 for n in range(1, 9)}, {})
    monkeypatch.setattr(m, "LOOK_SECONDS", 0.2)
    real = m.owned
    monkeypatch.setattr(m, "owned", lambda p: (time.sleep(0.05), real(p))[1])
    problem, note = m.windows_folders(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE), ME)
    assert "sudo chown -R --from=root" in problem.text and "compatdata/8" not in problem.text and note == m.Finding("note", "This drive is slow, so not every game's Windows folder was looked at. "
                                                                                                                    "Run this check again to look at more of them.")


NOT_LOOKED_FOR = "Another drive didn't answer in time, so the library was not looked for on the other drives. Run this check again when that drive answers or is unplugged."


@pytest.mark.parametrize("outlives_the_kill", [False, True])
@pytest.mark.parametrize("missing", [True, False])
def test_another_drive_that_is_silent_is_not_taken_for_the_one_of_this_library(box, monkeypatch, capsys, missing, outlives_the_kill):
    """A library that is not in its place is looked for on the drives that are there. When one of those does not answer, that is said, and the drive that does answer is not called silent.
    A process that a drive holds in the kernel cannot be ended: it keeps what it has open, and with it the pipe of the one that waits for this answer, if it was given that."""
    m = load()
    monkeypatch.setattr(m, "ANSWER_SECONDS", 3.0)
    monkeypatch.setattr(m, "OTHERS_SECONDS", 0.3)
    monkeypatch.setattr(m, "disks", lambda: [])

    def silent(*_a):
        if outlives_the_kill and os.fork():                                       # the one that is left over keeps everything that the killed one had open
            os.waitpid(-1, 0)
        time.sleep(6)
        os._exit(0)
    monkeypatch.setattr(m, "moved", silent)
    library = Path("/run/media/me/Gone/SteamLibrary") if missing else box.lib
    if not missing:
        (library / "libraryfolder.vdf").write_text('"libraryfolder" { "contentid" "222" }')
    (box.tmp / "l.vdf").write_text(f'"libraryfolders" {{ "0" {{ "path" "{library}" "contentid" "111" }} }}')
    (box.tmp / "mi").write_text(ROOT_LINE + "\n")
    begun = time.monotonic()
    assert m.main(["--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)]) == 1
    said = capsys.readouterr().out
    assert (f"The folder is not there. {NOT_LOOKED_FOR} If it is on another drive" if missing else f"PROBLEM: Another library is in this place now, not the one that Steam's list means. {NOT_LOOKED_FOR}") in said, said
    assert "did not answer within" not in said and "same name" not in said and time.monotonic() - begun < 2.5


def test_the_search_on_the_other_drives_ends_with_the_time_of_the_library(box, monkeypatch):
    """Two disks that sleep: the first took its time to wake up, and the second one took the rest. The healthy one was called silent then."""
    m, given = load(), []
    monkeypatch.setattr(m, "disks", lambda: [])
    monkeypatch.setattr(m, "time", SimpleNamespace(monotonic=lambda: 100.0))
    monkeypatch.setattr(m, "in_time", lambda work, seconds: given.append(seconds))
    (box.lib / "libraryfolder.vdf").write_text('"libraryfolder" { "contentid" "222" }')
    for library in (str(box.lib), "/run/media/me/Gone/SteamLibrary"):
        for end in (102.0, float("inf")):
            m.check(library, str(box.home), m.read_mounts(ROOT_LINE), end, {library: "111"})
    assert given == [2.0, m.OTHERS_SECONDS] * 2


def test_a_server_that_is_off_does_not_hide_where_a_library_is(box, monkeypatch):
    """No folder on a server can be the one that was found on a disk, so it is not looked at: that took all the time, at every run, for as long as the server was off."""
    m = load()
    games, nas = box.tmp / "disk/SteamLibrary", box.tmp / "nas/SteamLibrary"
    for library in (games, nas):
        (library / "steamapps").mkdir(parents=True)
    (games / "libraryfolder.vdf").write_text('"libraryfolder" { "contentid" "111" }')
    mounts = m.read_mounts("\n".join([ROOT_LINE, mount_line(str(box.tmp / "disk"), "ext4"), mount_line(str(box.tmp / "nas"), "nfs4", source="server:/share")]))
    looked = []
    for name in ("folder_id", "number_in"):
        monkeypatch.setattr(m, name, lambda path, real=getattr(m, name): (looked.append(path), real(path))[1])
    gone = "/run/media/me/Gone/SteamLibrary"
    assert m.moved(gone, mounts, {gone: "111", str(nas): "222"})[0] == [str(games)] and str(nas) not in looked
    assert m.moved(gone, mounts, {gone: "111", str(games): "111", str(nas): "222"})[2] == [str(games)] and str(nas) not in looked


def test_a_library_that_the_list_names_through_a_link_of_the_system_is_on_a_disk(monkeypatch):
    """/mnt is a link to /var/mnt, and the mount table has the second way of writing only."""
    m = load()
    real = os.path.realpath
    monkeypatch.setattr(m.os.path, "realpath", lambda p, **k: "/var/mnt" if p == "/mnt" else real(p, **k))
    mounts = m.read_mounts("\n".join(["36 1 0:30 / / ro - overlay composefs ro", mount_line("/var/mnt/games", "ext4"), mount_line("/var/mnt/nas", "nfs4", source="server:/share"), mount_line("/var/mnt/box", "fuse.sshfs", source="me@box:")]))
    assert [m.may_be_on_a_disk(p, mounts) for p in ("/mnt/games/SteamLibrary", "/var/mnt/games/SteamLibrary", "/opt/SteamLibrary", "/mnt/nas/SteamLibrary", "/var/mnt/nas/SteamLibrary", "/mnt/box/x")] == [True, True, True, False, False, False]


def test_no_owner_is_changed_in_another_library(box, monkeypatch):
    """The drive of a friend with the same name: the first sentence said that this is not the player's library, and the second one gave the command that takes over all of it."""
    m = load()
    (box.lib / "steamapps").mkdir()
    (box.lib / "libraryfolder.vdf").write_text('"libraryfolder" { "contentid" "222" }')
    monkeypatch.setattr(m, "disks", lambda: [])
    for name, found in (("not_writable", m.Finding("problem", "`sudo chown -R`")), ("windows_folders", [m.Finding("problem", "`sudo chown -R`")])):
        with monkeypatch.context() as patch:
            patch.setattr(m, "not_writable", lambda *a: None)
            patch.setattr(m, name, lambda *a, found=found: found)
            for number, other in (("222", False), ("", False), ("111", True)):
                said = " ".join(f.text for f in m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE), float("inf"), {str(box.lib): number})[1])
                assert ("sudo" not in said) == ("Another library is in this place now" in said) == other, (name, number, said)


def test_the_flatpaks_libraries_are_looked_at_one_by_one(box, monkeypatch, capsys):
    """Where each path of the list is inside the Flatpak was looked up for every library again: one silent drive, and no library had an answer."""
    m, looked = load(), []
    flat = box.home / ".var/app/com.valvesoftware.Steam"
    libraries = [box.home / name / "SteamLibrary" for name in ("One", "Two", "Three")]
    for library in libraries:
        (flat / library.relative_to(box.home) / "steamapps").mkdir(parents=True)
    config = flat / ".local/share/Steam/config"
    config.mkdir(parents=True)
    (config / "libraryfolders.vdf").write_text(vdf(*map(str, libraries)))
    (box.tmp / "mi").write_text(ROOT_LINE + "\n")
    real = m.in_its_sandbox
    monkeypatch.setattr(m, "in_its_sandbox", lambda path, *a: (looked.append(path), real(path, *a))[1])
    monkeypatch.setattr(m, "in_time", lambda work, seconds=0: work())
    m.main(["--vdf", str(config / "libraryfolders.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)])
    assert looked == [str(x) for x in libraries], capsys.readouterr().out


def test_the_flatpaks_library_that_moved_is_known_by_the_path_in_the_list(box):
    """The list says ~/Games/SteamLibrary for the folder in the Flatpak's own one: to add it once more would be wrong advice."""
    flat = box.home / ".var/app/com.valvesoftware.Steam"
    library, config = flat / "Games/SteamLibrary", flat / ".local/share/Steam/config"
    (library / "steamapps").mkdir(parents=True)
    (library / "libraryfolder.vdf").write_text('"libraryfolder" { "contentid" "111" }')
    config.mkdir(parents=True)
    (box.tmp / "mi").write_text(ROOT_LINE + "\n" + mount_line(str(flat / "Games"), "ext4") + "\n")
    for paths, words in ((["/run/media/me/Gone/SteamLibrary"], "Add that path in Steam's Storage settings."), (["/run/media/me/Gone/SteamLibrary", f"{box.home}/Games/SteamLibrary"], "This is an old line in Steam's list.")):
        (config / "libraryfolders.vdf").write_text('"libraryfolders" {' + "".join(f' "{n}" {{ "path" "{p}" "contentid" "111" }}' for n, p in enumerate(paths)) + " }")
        done = subprocess.run([sys.executable, "-I", "-c", WITH_ROOM, str(HELPER), "--vdf", str(config / "libraryfolders.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)], capture_output=True, text=True, timeout=30)
        assert words in done.stdout and str(library) in done.stdout, done.stdout + done.stderr


def test_the_flatpaks_library_that_does_not_answer_is_named_with_its_own_drive(box, monkeypatch, capsys):
    """The path in the list is in the home folder, and the drive is mounted in the Flatpak's own folder."""
    m, asked = load(), []
    flat = box.home / ".var/app/com.valvesoftware.Steam"
    config = flat / ".local/share/Steam/config"
    config.mkdir(parents=True)
    (config / "libraryfolders.vdf").write_text(vdf(f"{box.home}/Games/SteamLibrary"))
    (box.tmp / "mi").write_text(ROOT_LINE + "\n" + mount_line(str(flat / "Games"), "ext4") + "\n")
    real = m.in_time
    monkeypatch.setattr(m, "in_time", lambda work, seconds=9.0: None if work.__name__ == "look_at_it" else real(work, seconds))
    monkeypatch.setattr(m, "stops_at", lambda paths: (asked.append(paths), ("", next(p for p in paths if ".var" in p)))[1])
    assert m.main(["--vdf", str(config / "libraryfolders.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)]) == 1
    assert f"/dev/sdb1 mounted at {flat}/Games" in capsys.readouterr().out and asked[0][0] == f"{box.home}/Games/SteamLibrary/"


def test_the_number_of_a_library_in_the_flatpaks_sandbox_is_compared_too(box):
    """Steam's Flatpak lists ~/Games/SteamLibrary, and the folder is in its own one: the number in the list belongs to that place."""
    flat = box.home / ".var/app/com.valvesoftware.Steam"
    library = flat / "Games/SteamLibrary"
    (library / "steamapps").mkdir(parents=True)
    config = flat / ".local/share/Steam/config"
    config.mkdir(parents=True)
    (config / "libraryfolders.vdf").write_text(f'"libraryfolders" {{ "0" {{ "path" "{box.home}/Games/SteamLibrary" "contentid" "123" }} }}')
    (box.tmp / "mi").write_text(ROOT_LINE + "\n")
    for number, other in (("123", False), ("456", True)):
        (library / "libraryfolder.vdf").write_text(f'"libraryfolder" {{ "contentid" "{number}" }}')
        done = subprocess.run([sys.executable, "-I", "-c", WITH_ROOM, str(HELPER), "--vdf", str(config / "libraryfolders.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)], capture_output=True, text=True, timeout=30)
        assert ("Another library is in this place now" in done.stdout) == other, done.stdout + done.stderr


def test_a_disk_that_took_long_to_wake_up_leaves_less_time_for_the_games(box, monkeypatch):
    """The five seconds began when the disk was awake: with six seconds for that, the whole look took longer than ten."""
    m, ends = load(), []
    (box.lib / "steamapps").mkdir(exist_ok=True)
    now = [100.0]
    monkeypatch.setattr(m, "in_time", lambda work, seconds=0: work())
    monkeypatch.setattr(m, "time", SimpleNamespace(monotonic=lambda: now[0]))
    isdir = os.path.isdir
    monkeypatch.setattr(m.os.path, "isdir", lambda p: (now.__setitem__(0, 106.0) if str(p) == str(box.lib) else None, isdir(p))[1])
    monkeypatch.setattr(m, "windows_folders", lambda *a: ends.append(a[-1]) or [])
    (box.tmp / "l.vdf").write_text(vdf(str(box.lib)))
    (box.tmp / "mi").write_text(ROOT_LINE + "\n")
    m.main(["--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)])
    assert ends == [108.0]


def test_links_get_a_command_that_reaches_what_they_lead_to_or_none(box, monkeypatch):
    m = load()
    monkeypatch.setattr(m, "DRIVE_FOLDERS", (f"{box.real.parent}/disk/",))
    apps, disk = box.lib / "steamapps", box.real.parent / "disk/proton data"
    (disk / "10/pfx").mkdir(parents=True)
    apps.mkdir()
    (apps / "compatdata").symlink_to(disk)
    where = str(disk.parent)
    owned_by(m, monkeypatch, {apps / "compatdata/10/pfx": 0}, {})
    found = lambda word, *mounts: [f.text for f in m.check(str(box.lib), str(box.home), m.read_mounts("\n".join([ROOT_LINE, *mounts])))[1] if word in f.text]      # noqa: E731
    command = f"`sudo chown -R --from=root \"$USER\" '{disk}/10'`"
    assert command in found("Windows folder")[0]                                                                                # chown -R leaves alone what a link leads to
    # the drive that counts is the one the link leads to: Valve's own advice for a library on NTFS is such a link
    assert command in found("Windows folder", mount_line(str(box.lib), "ntfs3"), mount_line(where, "ext4", n=41))[0]
    text, = found("Windows folder", mount_line(str(box.lib), "ext4"), mount_line(where, "ntfs3", n=41))
    assert "chown" not in text and "On this drive that can't be changed from here." in text
    owned_by(m, monkeypatch, {apps / "compatdata": 0}, {})
    text, = found("cannot write")
    assert f"`sudo chown -h \"$USER\" '{disk}'`" in text and "-R" not in text                                                       # the folder alone: what else is there may not be Steam's
    assert "chown" not in found("cannot write", mount_line(where, "fuse.sshfs", n=41))[0]
    # one game's folder on another disk
    (disk / "10/pfx").rmdir()
    (disk.parent / "moved/drive_c").mkdir(parents=True)
    (disk / "10/pfx").symlink_to(disk.parent / "moved")
    owned_by(m, monkeypatch, {apps / "compatdata/10/pfx": 0}, {})
    assert f"`sudo chown -R --from=root \"$USER\" '{disk}/10' {disk.parent}/moved`" in found("Windows folder")[0]
    # a link that another account can have made: nothing outside the games is given away, and nobody is told to lose saved games
    (disk.parent / "another system").mkdir()
    for target, why in (("/etc", "outside your games"), (f"{disk.parent}/another system", "which is no Windows folder")):
        (disk / "10/pfx").unlink()
        (disk / "10/pfx").symlink_to(target)
        text, = found("Windows folder")
        assert "chown" not in text and "delete" not in text and f"{apps}/compatdata/10/pfx is a link to {target}, {why}. Steam's Storage settings can add a folder of your own as a library." in text
    (apps / "downloading").symlink_to("/etc")
    owned_by(m, monkeypatch, {apps / "downloading": 0, apps: 0}, {})
    text, = found("cannot write")
    assert f"{apps}/downloading is a link to /etc, outside your games" in text and '"$USER" /etc' not in text and f'`sudo chown -R --from=root "$USER" {apps}`' in text


def test_a_library_that_leads_into_the_system_gets_no_command(box, monkeypatch):
    m = load()
    link = box.real.parent / "library"
    link.symlink_to("/etc")
    owned_by(m, monkeypatch, {link: 0, "/etc": 0, "/usr/share": 0, "/usr": 0, "/": 0, "/var": 0, "/home": 0, "/srv": 0}, {})
    for lib, says in ((str(link), f"It leads to {os.path.realpath('/etc')}, a folder of the system."), *((d, "It is a folder of the system." if os.path.realpath(d) == d else f"It leads to {os.path.realpath(d)}, a folder of the system.")          # /home and /srv are links on TGOS
                                for d in ("/usr/share", "/", "/var", "/home", "/srv", "/usr"))):
        text, = [f.text for f in m.check(lib, str(box.home), m.read_mounts(ROOT_LINE))[1] if "cannot write" in f.text]
        assert says in text and "chown" not in text, lib
    # a drive that is mounted right there is one: on Bazzite /mnt, /srv and /opt are links that the system made
    text, = [f.text for f in m.check("/srv", str(box.home), m.read_mounts("\n".join([ROOT_LINE, mount_line(os.path.realpath("/srv"), "ext4", n=41)])))[1] if "cannot write" in f.text]
    assert f'`sudo chown -h "$USER" {os.path.realpath("/srv")}`' in text
    owned_by(m, monkeypatch, {box.real: 0}, {})
    for d in ("/var/usrlocal/bin", "/var/usrlocal", "/var/lib", "/etc"):
        monkeypatch.setattr(m.os.path, "realpath", lambda p, d=d: d)
        assert f"It leads to {d}, a folder of the system." in m.not_writable(str(box.real), str(box.home), m.read_mounts(ROOT_LINE), ME).text, d
    for d in ("/run/media/me/Games", "/var/mnt/games", "/var/home/me/x", "/srv/games", "/var/games", "/mnt/x", "/opt/games"):
        monkeypatch.setattr(m.os.path, "realpath", lambda p, d=d: d)
        assert "folder of the system" not in m.not_writable(str(box.real), str(box.home), m.read_mounts(ROOT_LINE), ME).text, d


def test_a_path_in_a_command_is_quoted(box, monkeypatch):
    m = load()
    lib = box.tmp / "my games' drive"
    (lib / "steamapps/compatdata/10/pfx").mkdir(parents=True)
    owned_by(m, monkeypatch, {lib / "steamapps/compatdata/10/pfx": 0}, {})
    text, = [f.text for f in m.check(str(lib), str(box.home), m.read_mounts(ROOT_LINE))[1] if "Windows folder" in f.text]
    said_by_bash = lambda words: subprocess.run(["bash", "-c", "printf %s\\\\n " + words.split("`")[0]], capture_output=True, text=True).stdout          # noqa: E731
    assert said_by_bash(text.split('"$USER" ')[1]) == f"{lib}/steamapps/compatdata/10\n"
    lib.chmod(0o555)
    owned_by(m, monkeypatch, {}, {str(lib)})
    text, = [f.text for f in m.check(str(lib), str(box.home), m.read_mounts(ROOT_LINE))[1] if "cannot write" in f.text]
    assert said_by_bash(text.split("`chmod u+rwx ")[1]) == f"{lib}\n"
    lib.chmod(0o755)


def test_a_folder_in_one_that_may_not_be_entered_is_not_called_missing(box, monkeypatch):
    m = load()
    real = os.stat

    def stat(p, *a, **k):
        if str(p) == "/run/media/alex/Games":
            raise PermissionError(13, "Permission denied")
        return real(p, *a, **k)
    monkeypatch.setattr(m.os, "stat", stat)
    text, = [f.text for f in m.check("/run/media/alex/Games", str(box.home), m.read_mounts(ROOT_LINE))[1]]
    assert text.startswith("You may not open this folder") and "not there" not in text


def test_a_drive_that_does_not_answer_is_named_and_the_next_one_is_checked(box, monkeypatch, capsys):
    """KI-576: the check stood still at such a drive, without its name, and did not react to Ctrl+C. Here looking at it takes a minute."""
    import time
    m = load()
    slow, last = box.tmp / "server", box.tmp / "last"
    slow.mkdir()
    last.mkdir()
    silent(m, monkeypatch, slow, 0.5)
    (box.tmp / "l.vdf").write_text(vdf(str(box.lib), str(slow), str(last)))
    (box.tmp / "mi").write_text("\n".join([ROOT_LINE, mount_line(str(slow), "nfs4", source="nas:/games")]) + "\n")
    t0 = time.monotonic()
    assert m.main(["--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)]) == 1
    out = capsys.readouterr().out
    assert time.monotonic() - t0 < 10
    one, two, three = out.split("\n\n")[1:4]
    assert one.startswith(str(box.lib)) and "Nothing wrong found." in one and three.startswith(str(last)) and "Nothing wrong found." in three
    assert two.startswith(f"{slow}\n  Drive: nas:/games mounted at {slow}, file system nfs4\n  PROBLEM: This drive did not answer within 0.5 seconds.")
    assert "1 problem in 3 libraries. Nothing was changed." in out


def test_steams_own_folder_on_a_drive_that_does_not_answer(box, monkeypatch, capsys):
    """The list of the libraries lies in it, so nothing at all was printed."""
    m = load()
    nas, share = box.tmp / "nas/Steam", box.home / ".local/share"
    nas.mkdir(parents=True)
    share.mkdir(parents=True)
    (share / "Steam").symlink_to(nas)
    (box.home / ".steam").mkdir()
    (box.home / ".steam/steam").symlink_to(share / "Steam")
    silent(m, monkeypatch, nas, 0.3)
    (box.tmp / "mi").write_text("\n".join([ROOT_LINE, mount_line(str(box.tmp / "nas"), "nfs4", source="nas:/games")]) + "\n")
    assert m.main(["--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)]) == 1
    out = capsys.readouterr().out
    assert out.count("did not answer") == 1 and f"{os.path.realpath(box.home)}/.local/share/Steam\n  Drive: nas:/games mounted at" in out and "1 problem in 1 library" in out


def test_a_list_that_does_not_answer_is_named_and_the_other_list_is_checked(box, monkeypatch, capsys):
    """Steam and its Flatpak have one each. The first one was found, and then its drive stopped answering."""
    m = load()
    first, second = box.tmp / "Steam/a.vdf", box.tmp / "b.vdf"
    first.parent.mkdir()
    for f in (first, second):
        f.write_text(vdf(str(box.lib)))
    real = Path.read_text
    monkeypatch.setattr(Path, "read_text", lambda self, *a, **k: time.sleep(60) if self == first else real(self, *a, **k))
    monkeypatch.setattr(m.in_time, "__defaults__", (0.3,))
    (box.tmp / "mi").write_text(ROOT_LINE + "\n")
    assert m.main(["--vdf", str(first), "--vdf", str(second), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)]) == 1
    out = capsys.readouterr().out
    assert out.count("  PROBLEM: This drive ") == 1 and f"\n{first}\n" in out and f"\n{box.lib}\n" in out and "1 problem in 2 libraries" in out, out


def test_no_test_loads_a_program_as_python_3_15_cannot_do_it_anymore():
    """`load_module()` is gone there, and Fedora 45 has that version: the unit tests in the lab stopped."""
    here = Path(__file__).resolve().parent
    old = "load_" + "module("
    assert not [p.name for p in here.rglob("*.py") if f".{old}" in p.read_text(encoding="utf-8")]


def test_the_drive_that_is_named_is_the_one_that_does_not_answer(box, monkeypatch, capsys):
    """A link leads to it: /mnt on Bazzite, or compatdata in a library on a healthy drive. The drive that holds the link was named, with the words that it may be failing."""
    m = load()
    server, link = box.real.parent / "server", box.real.parent / "link"
    (server / "Games").mkdir(parents=True)
    link.symlink_to(server)
    (box.lib / "steamapps").mkdir()
    (box.lib / "steamapps/compatdata").symlink_to(link / "proton")
    table = [ROOT_LINE, mount_line(str(box.real), "ext4", n=41), mount_line(str(server), "nfs4", source="nas:/games", n=42)]
    real = os.lstat
    silent(m, monkeypatch, server, 0.4)
    (box.tmp / "l.vdf").write_text(vdf(str(link / "Games"), str(box.lib)))
    (box.tmp / "mi").write_text("\n".join(table) + "\n")
    assert m.main(["--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)]) == 1
    out = capsys.readouterr().out
    drive = f"  Drive: nas:/games mounted at {server}, file system nfs4\n  PROBLEM: "
    assert f"{link}/Games\n{drive}This drive did not answer within 0.4 seconds." in out, out
    assert f"{box.lib}\n{drive}A link in this library leads to {server}. That drive did not answer within 0.4 seconds." in out, out
    # it has woken up by now: the drive that the path leads to
    monkeypatch.setattr(m.os, "lstat", real)
    assert m.stops_at([str(link / "Games"), str(box.lib)]) == (f"{server}/Games", "") and m.stops_at([str(link / "not there")]) == (f"{server}/not there", "")
    monkeypatch.setattr(m.os, "lstat", lambda p, *a, **k: time.sleep(60))
    assert m.stops_at(["/mnt/../srv/games"]) == ("", "/mnt")


@pytest.mark.parametrize("link", ["steamapps/compatdata/730", "steamapps/compatdata/730/pfx", "steamapps/compatdata/730/pfx/drive_c"])
def test_one_game_on_a_silent_drive_does_not_blame_the_librarys_own(box, monkeypatch, capsys, link):
    """The check looks into each game's Windows folder. With one of them on a silent drive, the drive of the library was called silent and maybe failing, once the system's own."""
    m = load()
    server = box.real.parent / "server"
    (server / "proton/drive_c").mkdir(parents=True)
    (box.lib / link).parent.mkdir(parents=True)
    (box.lib / link).symlink_to(server / "proton")
    (box.lib / "steamapps/compatdata/0").mkdir()
    silent(m, monkeypatch, server / "proton", 0.4)
    (box.tmp / "l.vdf").write_text(vdf(str(box.lib)))
    (box.tmp / "mi").write_text("\n".join([ROOT_LINE, mount_line(str(server), "nfs4", source="nas:/games", n=42)]) + "\n")
    # what the check asks first of such a folder is whose it is; drive_c alone is not looked at when the folder is this person's
    monkeypatch.setattr(m, "check", lambda *a: time.sleep(60))
    assert m.main(["--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)]) == 1
    out = capsys.readouterr().out
    assert f"{box.lib}\n  Drive: nas:/games mounted at {server}, file system nfs4\n  PROBLEM: A link in this library leads to {server}/proton. That drive did not answer" in out, out


@pytest.mark.parametrize("times,says", [(1, "Nothing wrong found."), (2, "PROBLEM: This drive needed longer than 10 seconds. Run this check again.")])
def test_a_disk_that_wakes_up_slowly_is_not_called_silent(box, monkeypatch, capsys, times, says):
    """It answered the program's second look, and the person read that it may be failing and is to be plugged in again."""
    m, real, looks = load(), None, []
    real = m.in_time

    def in_time(work, seconds=10.0):
        if work.__name__ == "look_at_it":
            looks.append(work)
            if len(looks) <= times:
                return None
        return real(work, seconds)
    monkeypatch.setattr(m, "in_time", in_time)
    (box.tmp / "l.vdf").write_text(vdf(str(box.lib)))
    (box.tmp / "mi").write_text("\n".join([ROOT_LINE, mount_line(str(box.real), "ext4")]) + "\n")
    assert m.main(["--vdf", str(box.tmp / "l.vdf"), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)]) == times - 1
    out = capsys.readouterr().out
    assert f"/dev/sdb1 mounted at {box.real}, file system ext4" in out and says in out and "failing" not in out and "did not answer" not in out and len(looks) == 2


def test_a_long_walk_is_not_a_silent_drive(box, monkeypatch):
    """Hundreds of games on a slow disk: each step comes in time, and all of them together take longer than a silent drive is given."""
    m = load()
    for n in range(1, 13):
        (box.lib / f"steamapps/compatdata/{n}/pfx").mkdir(parents=True)
    real = os.lstat
    monkeypatch.setattr(m.os, "lstat", lambda p, *a, **k: (time.sleep(0.01), real(p, *a, **k))[1])
    paths = [str(box.lib), f"{box.lib}/steamapps/compatdata"]
    t0 = time.monotonic()
    assert m.stops_at(paths, 0.4) == (str(box.real), "")
    assert time.monotonic() - t0 > 0.6
    monkeypatch.setattr(m, "ANSWER_SECONDS", 0.2)                                          # and it doesn't go on forever
    t0 = time.monotonic()
    assert m.stops_at(paths, 0.4) == (str(box.real), "")
    assert time.monotonic() - t0 < 1.0


# --- a drive with an error --------------------------------------------------------------------------------------------------------------------

ANSWERS = "This drive answers with an error"
CLOSED = "This drive has an error and takes no changes anymore"


@pytest.mark.parametrize("fstype,options,on_the_whole,says", [
    ("ext4", "rw,relatime", "rw,errors=remount-ro,shutdown", ANSWERS), ("ext4", "rw,relatime", "rw,errors=remount-ro,emergency_ro", CLOSED), ("ext4", "rw,relatime", "ro", CLOSED),
    ("btrfs", "rw,relatime", "ro,ssd", CLOSED), ("f2fs", "rw,relatime", "ro", CLOSED), ("vfat", "rw,relatime", "ro", CLOSED), ("exfat", "rw,relatime", "ro", CLOSED),
    ("btrfs", "ro,relatime", "ro,ssd", ""), ("btrfs", "ro,relatime", "rw,ssd", ""), ("btrfs", "rw,relatime", "rw,ssd", ""), ("ntfs3", "rw,relatime", "ro", ""),
])
def test_a_drive_that_linux_closed_after_an_error(box, fstype, options, on_the_whole, says):
    """ext4 whose disk is gone was fine ("Nothing wrong found."), and Btrfs after an error was only read-only."""
    done = box.run([box.lib], [mount_line(str(box.real), fstype, options, on_the_whole)])
    assert (says in done.stdout if says else ANSWERS not in done.stdout and CLOSED not in done.stdout), done.stdout
    assert (done.returncode == 0) == ("ro" not in options + "," + on_the_whole and "shutdown" not in on_the_whole) and ("READ-ONLY" in done.stdout) == (says == CLOSED or not says and done.returncode == 1), done.stdout


@pytest.mark.parametrize("fstype", ["btrfs", "ext4", "vfat"])
@pytest.mark.parametrize("switch", ["1", "0", None])
def test_a_card_whose_lock_switch_is_on_has_no_error(box, monkeypatch, tmp_path, fstype, switch):
    """Btrfs on a write-protected device looks in the table of mounts as it does after an error (seen on Linux 6.18): "Copy what you need from it ... the drive may be failing"."""
    m = load()
    monkeypatch.setattr(m, "DEVICES", str(tmp_path / "block"))
    if switch:
        (tmp_path / "block/sdb1").mkdir(parents=True)
        (tmp_path / "block/sdb1/ro").write_text(switch + "\n")
    said = " ".join(f.text for f in m.check(str(box.lib), str(box.home), m.read_mounts("\n".join([ROOT_LINE, mount_line(str(box.real), fstype, "rw,relatime", "ro")])))[1])
    assert (CLOSED in said) is (switch != "1") and ("The drive is mounted read-only" in said and "lock switch" in said) is (switch == "1") and "app Disks" not in said, said


def test_a_drive_that_mounts_when_it_is_used_and_is_not_plugged_in(box, monkeypatch):
    """systemd answers "No such device" for its place."""
    m = load()
    fails(m, monkeypatch, str(box.lib), errno.ENODEV)
    monkeypatch.setattr(m, "disks", lambda: [])
    said = {}
    for fstype in ("autofs", "ext4"):
        said[fstype] = " ".join(f.text for f in m.check(str(box.lib), str(box.home), m.read_mounts("\n".join([ROOT_LINE, mount_line(str(box.real), fstype)])))[1])
    assert ANSWERS in said["ext4"] and ANSWERS not in said["autofs"] and "failing" not in said["autofs"] and "The folder is not there" in said["autofs"], said


@pytest.mark.parametrize("number,where", [(errno.EIO, ""), (errno.ENOTCONN, ""), (errno.ESTALE, ""), (errno.EUCLEAN, "steamapps"), (errno.EIO, "steamapps/compatdata"), (errno.EACCES, None), (errno.ENOENT, None)])
def test_a_drive_that_answers_with_an_error_is_not_a_folder_that_is_not_there(box, monkeypatch, number, where):
    """An XFS disk that was unplugged, a FUSE program that has ended, a server that forgot the folder: "The folder is not there. Open that drive in the file manager." """
    m = load()
    (box.lib / "steamapps/compatdata").mkdir(parents=True)
    bad = os.path.join(str(box.lib), where or "").rstrip("/")
    fails(m, monkeypatch, bad, number)
    monkeypatch.setattr(m, "disks", lambda: [])
    look, findings = m.check(str(box.lib), str(box.home), m.read_mounts("\n".join([ROOT_LINE, mount_line(str(box.real), "xfs")])))
    said = " ".join(f.text for f in findings)
    if where is None:
        assert ANSWERS not in said and said and "failing" not in said
        return
    assert look == f"/dev/sdb1 mounted at {box.real}, file system xfs" and [f.level for f in findings] == ["problem"]
    assert said.startswith(f"{ANSWERS} ({os.strerror(number)}): Steam cannot play, install or update games here.") and "not there" not in said and "chown" not in said


def test_the_drive_with_the_error_is_named_and_not_the_one_with_the_link_to_it(box, monkeypatch):
    m = load()
    other = box.real.parent / "other"
    (other / "compatdata").mkdir(parents=True)
    (box.lib / "steamapps").mkdir()
    (box.lib / "steamapps/compatdata").symlink_to(other / "compatdata")
    fails(m, monkeypatch, f"{box.lib}/steamapps/compatdata", errno.EIO)
    mounts = [ROOT_LINE, mount_line(str(box.real), "ext4", n=41), mount_line(str(other), "ext4", source="/dev/sdc1", n=42)]
    assert m.check(str(box.lib), str(box.home), m.read_mounts("\n".join(mounts)))[0] == f"/dev/sdc1 mounted at {other}, file system ext4"
    # what can still be read is to be copied first, also when one folder can't be
    mounts[2] = mount_line(str(other), "ext4", super_opts="rw,emergency_ro", source="/dev/sdc1", n=42)
    assert ANSWERS not in str(m.check(str(box.lib), str(box.home), m.read_mounts("\n".join(mounts)))[1])
    mounts = [ROOT_LINE, mount_line(str(box.real), "ext4", super_opts="rw,emergency_ro", n=41)]
    (box.lib / "steamapps/compatdata").unlink()
    (box.lib / "steamapps/compatdata").mkdir()
    said = str(m.check(str(box.lib), str(box.home), m.read_mounts("\n".join(mounts)))[1])
    assert ANSWERS not in said and "Copy what you need from it" in said


def test_a_btrfs_copy_that_takes_no_changes_gets_no_command(box, monkeypatch):
    """What `btrfs receive` made is read-only as a whole. The table of mounts doesn't show it, and `chmod u+rwx` and `chown` end with "Read-only file system" each time."""
    m = load()
    (box.lib / "steamapps").mkdir()
    monkeypatch.setattr(m, "read_only_copy", lambda path: path.startswith(str(box.real)))
    for owner in (ME, 0, 1005):
        owned_by(m, monkeypatch, {box.lib: owner, box.lib / "steamapps": owner}, {str(box.lib), str(box.lib / "steamapps")})
        text, = [f.text for f in m.check(str(box.lib), str(box.home), m.read_mounts("\n".join([ROOT_LINE, mount_line(str(box.real), "btrfs")])))[1]]
        assert "is in a copy that takes no changes" in text and text.endswith("Steam's Storage settings can add a folder of your own as a library.") and not re.search("chmod|chown", text)


def test_the_kernel_says_that_a_copy_takes_no_changes(tmp_path):
    m = load()
    assert not m.read_only_copy(str(tmp_path)) and not m.read_only_copy(str(tmp_path / "not there"))
    (tmp_path / "mine").mkdir(mode=0o555)
    assert not m.read_only_copy(str(tmp_path / "mine"))
    read_only = next((x.point for x in m.read_mounts(Path("/proc/self/mountinfo").read_text()) if "ro" in x.options and os.path.isdir(x.point) and x.fstype not in ("autofs",)), "")
    if read_only:
        assert m.read_only_copy(read_only)


def test_the_empty_place_of_a_drive_in_the_pcs_memory(box, monkeypatch):
    """IN-22: the start mounts built-in drives in /run/media/system. When it can't, an empty folder of root's stays there, in memory. The command for a drive that was just formatted gave it away, and the
    games that Steam then installed were gone after the restart."""
    m = load()
    monkeypatch.setattr(m, "DRIVE_FOLDERS", (f"{box.real.parent}/",))
    monkeypatch.setattr(m, "disks", lambda: [])
    mounts = m.read_mounts("\n".join([ROOT_LINE, mount_line(str(box.real.parent), "tmpfs", source="tmpfs")]))
    for owner, apps in ((0, False), (ME, False), (ME, True)):
        if apps:
            (box.lib / "steamapps").mkdir()
        owned_by(m, monkeypatch, {box.real: owner}, {})
        look, findings = m.check(str(box.lib), str(box.home), mounts)
        text, = [f.text for f in findings]
        assert text.startswith("This folder is in the PC's memory, not on a drive: its drive is not mounted, and a game that is installed here is gone after a restart. If it is on another drive, open that drive")
        assert findings[0].level == "problem" and not re.search("chown |chmod|free of", text + look) and look.startswith("tmpfs mounted at")
    monkeypatch.setattr(m, "DRIVE_FOLDERS", ("/mnt/",))                                     # a home folder in memory is nobody's drive
    assert not any("memory" in f.text for f in m.check(str(box.lib), str(box.home), mounts)[1])


def test_a_link_that_the_base_made_for_a_card_is_the_systems_own(box, monkeypatch):
    """steamos-automount.sh makes /run/media/Card for a card that is at /run/media/player/Card, as root. By that path the check gave no command, and by the other one the right one."""
    m = load()
    media, card = box.real.parent / "media", box.real.parent / "card"
    card.mkdir()
    media.mkdir()
    (media / "Card").symlink_to(card)
    (card / "steamapps").mkdir()
    monkeypatch.setattr(m, "DRIVE_FOLDERS", (f"{media}/",))
    link = m.os.lstat(media / "Card")
    step = SimpleNamespace(st_mode=link.st_mode, st_uid=0)
    for place, foreign in (("/run", False), ("/", False), ("/var", False), (str(media), True)):
        monkeypatch.setattr(m, "mount_of", lambda path, mounts, place=place: m.Mount(place if path.startswith(str(media)) else str(card), "x", "x", frozenset(), frozenset()))
        assert m.to_another_drive(str(media / "Card"), step, ME, []) is foreign
        assert m.to_another_drive(str(media / "Card"), SimpleNamespace(st_mode=link.st_mode, st_uid=1005), ME, [])


def test_a_locked_steamapps_gets_no_command(box, monkeypatch):
    """`chattr +i` on steamapps alone: the check called it locked and printed a command for it that ends with "Operation not permitted"."""
    m = load()
    for d in ("common", "downloading", "compatdata"):
        (box.lib / "steamapps" / d).mkdir(parents=True)
    everything = [box.lib, *(box.lib / d for d in m.STEAMS_OWN)]
    owned_by(m, monkeypatch, dict.fromkeys(everything, 0), {str(p) for p in everything})
    monkeypatch.setattr(m, "locked", lambda path: path == f"{box.real}/steamapps")
    text, = [f.text for f in m.check(str(box.lib), str(box.home), m.read_mounts("\n".join([ROOT_LINE, mount_line(str(box.real), "ext4")])))[1] if "cannot write" in f.text]
    assert re.findall("`([^`]*)`", text) == [f'sudo chown -h "$USER" {box.real}', "chattr +i"] and "steamapps is locked against every change" in text


@pytest.mark.parametrize("first", [True, False])
def test_a_damaged_list_does_not_keep_the_other_steams_from_being_checked(box, first):
    good, cut = box.tmp / "good.vdf", box.tmp / "cut.vdf"
    good.write_text(vdf(str(box.lib)))
    cut.write_text(vdf(str(box.lib))[:60])
    (box.tmp / "mi").write_text("\n".join([ROOT_LINE, mount_line(str(box.real), "ext4")]) + "\n")
    run = lambda *lists: subprocess.run([sys.executable, "-I", "-c", WITH_ROOM, str(HELPER), *(x for l in lists for x in ("--vdf", str(l))), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)],
                                        capture_output=True, text=True, timeout=30)
    done = run(*((cut, good) if first else (good, cut)))
    assert done.returncode == 2 and done.stderr.count("cannot be read as a list of libraries") == 1 and str(cut) in done.stderr
    assert f"{box.lib}\n  Drive: /dev/sdb1" in done.stdout and "0 problems in 1 library. Nothing was changed." in done.stdout
    done = run(cut)
    assert (done.returncode, done.stdout, done.stderr.count("\n")) == (2, "", 1)


def test_what_a_silent_drive_holds_keeps_nothing_of_the_program(box):
    """The process that is left behind had the program's output open, so `... | less` never ended; and it is told to end."""
    code = (f"import sys, time; sys.argv = ['x']; {AS_M}\n"
            "import signal; pids = []; fork = m.os.fork; m.os.fork = lambda: pids.append(fork()) or pids[-1]\n"
            "ends = lambda: signal.signal(signal.SIGTERM, signal.SIG_IGN) and 0 or time.sleep(20)\n"
            "print(m.in_time(ends, 0.3), flush=True); time.sleep(0.2); print(m.os.waitpid(pids[0], m.os.WNOHANG)[1], flush=True)\n"
            "print(m.in_time(lambda: print('not seen') or 5), flush=True)\n")
    done = subprocess.run([sys.executable, "-W", "ignore", "-c", code], capture_output=True, text=True, timeout=15)
    assert done.stdout == "None\n9\n5\n" and not done.stderr


def test_it_works_where_the_program_that_started_it_ignores_its_children(box):
    """That is handed on, also through a shell. Then nobody can ask how a child ended, and every list was "damaged"."""
    code = "import os, signal, sys; signal.signal(signal.SIGCHLD, signal.SIG_IGN); os.execv(sys.argv[1], sys.argv[1:])"
    steam = box.home / ".local/share/Steam/config"
    steam.mkdir(parents=True)
    (steam / "libraryfolders.vdf").write_text(f'"libraryfolders" {{ "0" {{ "path" "{box.lib}" }} }}')
    done = subprocess.run([sys.executable, "-c", code, sys.executable, "-I", str(HELPER), "--home", str(box.home)], capture_output=True, text=True, timeout=30)
    assert done.stderr == "" and "1 library folder" in done.stdout and done.returncode in (0, 1)


def test_ctrl_c_and_a_damaged_list_end_without_a_traceback(box):
    code = (f"import sys, runpy, json; sys.argv = [{str(HELPER)!r}]\ndef stop(*a, **k): raise KeyboardInterrupt\n"
            "import re; re.compile = (lambda real: lambda *a: real(*a))(re.compile); import os; os.path.realpath = stop\n"
            f"runpy.run_path({str(HELPER)!r}, run_name='__main__')")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30, env={"HOME": str(box.home), "PATH": os.environ["PATH"]})
    assert (done.returncode, done.stderr) == (130, "\n")
    m = load()
    assert m.libraries({"libraryfolders": {"0": {"path": "/a\0b"}, "1": {"path": "/games"}}}) == ["/games"]


def test_the_look_in_a_process_of_its_own(box, capfd):
    m = load()
    assert m.in_time(lambda: ["a", 1, None]) == ["a", 1, None] and m.in_time(lambda: "x" * 300000) == "x" * 300000            # more than a pipe holds
    with pytest.raises(ZeroDivisionError):                          # a fault of the program itself is not called a slow drive
        m.in_time(lambda: 1 / 0)
    assert m.in_time(lambda: time.sleep(30), 0.2) is None


@pytest.mark.parametrize("native", [False, True])
@pytest.mark.parametrize("spelling", ["/home/", "/var/home/"])
def test_the_folder_of_steams_flatpak_is_found_whichever_way_the_home_folder_is_written(box, native, spelling):
    """KI-576: its list names ~/.local/share/Steam, the path inside its sandbox, and the check called that folder missing."""
    m = load()
    vdf_file = "/var/home/me/.var/app/com.valvesoftware.Steam/.local/share/Steam/config/libraryfolders.vdf"
    own = "/var/home/me/.var/app/com.valvesoftware.Steam/.local/share/Steam"
    for text, is_ in ((f"{spelling}me/.local/share/Steam", own), (f"{spelling}me/.local/share/Steam/extra", f"{own}/extra"), (f"{spelling}me/.local/share/Steam2", f"{spelling}me/.local/share/Steam2"),
                      ("/mnt/games", "/mnt/games"), (f"{spelling}meg/.local/share/Steam", f"{spelling}meg/.local/share/Steam")):
        assert m.flatpaks(text, vdf_file, "/var/home/me") == is_
        assert m.flatpaks(text, "/var/home/me/.local/share/Steam/config/libraryfolders.vdf", "/var/home/me") == text            # the image's own Steam
    flat = box.home / ".var/app/com.valvesoftware.Steam/.local/share/Steam"
    (flat / "config").mkdir(parents=True)
    if native:
        (box.home / ".local/share/Steam").mkdir(parents=True)
    home = Path(os.path.realpath(box.home))
    (flat / "config/libraryfolders.vdf").write_text(vdf(str(home / ".local/share/Steam")))
    (box.tmp / "mi").write_text(ROOT_LINE + "\n")
    done = subprocess.run([sys.executable, "-I", "-c", WITH_ROOM, str(HELPER), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)], capture_output=True, text=True, timeout=30,
                          env={"PATH": os.environ["PATH"]})
    assert done.returncode == 0 and f"\n{home}/.var/app/com.valvesoftware.Steam/.local/share/Steam\n" in done.stdout, done.stdout + done.stderr


def test_a_library_that_steams_flatpak_made_in_the_home_folder_is_found(box):
    """Its sandbox keeps what it makes there in a folder of its own, and its list has the path as it sees it."""
    home = Path(os.path.realpath(box.home))
    flat = home / ".var/app/com.valvesoftware.Steam"
    (flat / ".local/share/Steam/config").mkdir(parents=True)
    (flat / "Games").mkdir()
    (flat / "Both").mkdir()
    (home / "Both").mkdir()                          # it may see this one: that is the library
    (flat / ".local/share/Steam/config/libraryfolders.vdf").write_text(vdf(str(home / "Games"), str(home / "Both"), str(home / "Gone")))
    (box.tmp / "mi").write_text(ROOT_LINE + "\n")
    done = subprocess.run([sys.executable, "-I", "-c", WITH_ROOM, str(HELPER), "--mountinfo", str(box.tmp / "mi"), "--home", str(box.home)], capture_output=True, text=True, timeout=30,
                          env={"PATH": os.environ["PATH"]})
    assert re.findall(r"^/.*", done.stdout, re.M) == [f"{flat}/Games", f"{home}/Both", f"{home}/Gone"] and done.stdout.count("The folder is not there") == 1, done.stdout + done.stderr


def test_no_permission_to_write_is_a_problem_with_the_command_that_fixes_the_owner(box, monkeypatch):
    m = load()
    owned_by(m, monkeypatch, {box.lib: 0}, {})
    monkeypatch.setattr(m.os, "access", lambda p, mode: False)
    _, findings = m.check(str(box.lib), str(box.home), m.read_mounts(ROOT_LINE))
    text = " ".join(f.text for f in findings if f.level == "problem")
    assert "cannot write" in text and f"`sudo chown -h \"$USER\" {box.lib}`" in text and "-R" not in text
    quoted = box.tmp / "it's here"
    quoted.mkdir()
    owned_by(m, monkeypatch, {quoted: 0}, {})
    monkeypatch.setattr(m.os, "access", lambda p, mode: False)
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
        assert finding.level == level and ("Almost no space is left here, so Steam may not be able to update games. Free some space" in finding.text) is (level == "problem"), finding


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
    """Every audit event of Python that writes, creates, removes, renames or starts something, over runs that reach every branch of the check. The process of its own in which
    each folder is looked at (in_time) is left out here, so that what it does is seen."""
    import sys as _sys
    m = load()
    monkeypatch.setattr(m, "in_time", lambda work, seconds=0: work())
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
    assert [(event, what[0]) for event, what in events] == [("subprocess.Popen", "lsblk")], events            # asked once in each process that looks at a missing folder; here all of them are one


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
