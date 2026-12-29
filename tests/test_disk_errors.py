"""KI-425, D-395: a disk that could not read, save or keep some data is told of, from the counts that btrfs keeps for each disk.

`tgos-disk-health errors` (tgos-disk-errors.timer, a user unit) reads /sys/fs/btrfs/*/devinfo/*/error_stats. These tests give it made-up /sys trees with the
layout and the text of a real one (evidence/disk-errors/). What raises the counts was read in the kernel's source and tried on a real btrfs (E-790)."""
from __future__ import annotations

import configparser
import inspect
import json
import os
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

import test_disk_health as disks

dh = disks.load()
FILES, REPO = disks.FILES, disks.REPO
UNITS = FILES / "usr/lib/systemd/user"
FS = "11111111-2222-3333-4444-555555555555"
NVME = "pci0000:00/0000:00:1d.0/0000:3d:00.0/nvme/nvme0"
DAY, NOW = 86400, 1_800_000_000
NAMES = ("write_errs", "read_errs", "flush_errs", "corruption_errs", "generation_errs")              # in the kernel's order


def block(root: Path, name: str, path: str = "", model: str = "", parts=(), on=()) -> None:
    """A block device as the kernel shows it: PATH of the hardware (none for loop, zram and dm), its partitions, the devices it lies on."""
    real = root / "devices" / (f"{path}/block" if path else "virtual/block") / name
    real.mkdir(parents=True)
    blk = root / "class/block"
    blk.mkdir(parents=True, exist_ok=True)
    (blk / name).symlink_to(real)
    if path:
        (real / "device").symlink_to(root / "devices" / path)
        if model:
            (root / "devices" / path / "model").write_text(f"{model:<40}\n")
    for part in parts:
        (real / part).mkdir()
        (real / part / "partition").write_text("1\n")
        (blk / part).symlink_to(real / part)
    for below in on:
        (real / "slaves").mkdir(exist_ok=True)
        (real / "slaves" / below).symlink_to(blk / below)


def btrfs(root: Path, on=("nvme0n1p3",), fs: str = FS, devid: int = 1, missing: int = 0, text: str | None = None, **counts) -> Path:
    top = root / "fs/btrfs" / fs
    info = top / "devinfo" / str(devid)
    info.mkdir(parents=True, exist_ok=True)
    (top / "devices").mkdir(exist_ok=True)
    for name in on:
        if not (link := top / "devices" / name).is_symlink():
            link.symlink_to(root / "class/block" / name)
    (info / "missing").write_text(f"{missing}\n")
    (info / "error_stats").write_text(text if text is not None else "".join(f"{n} {counts.get(n, 0)}\n" for n in NAMES))
    return info / "error_stats"


class PC:
    def __init__(self, tmp_path: Path):
        self.root, self.home, self.run, self.at, self.shown, self.works = tmp_path / "sys", tmp_path / "home", tmp_path / "run", NOW, [], True
        self.env, self.asked = {}, []                      # more of the environment; who was asked whether the home folder is read-only
        for d in (self.home, self.run):
            d.mkdir()
        block(self.root, "nvme0n1", NVME, "EXAMPLE SSD 1TB", parts=("nvme0n1p1", "nvme0n1p3"))
        self.state = self.home / ".local/state/tgos/disk-errors.json"

    def counts(self, **counts) -> None:
        btrfs(self.root, **counts)

    def look(self, later: float = 600) -> list[tuple[str, str]]:
        """One run of the program; what it showed."""
        self.at += later
        had = len(self.shown)

        def show(argv, meanwhile):
            assert argv[0] == str(dh.SHOW) and argv[1:4] == ["--urgency=normal", "--expire-time=0", "--icon=drive-harddisk"]
            self.shown.append(tuple(argv[-2:]))
            meanwhile()
            return 0 if self.works else 1
        self.ended = dh.errors(self.root, {"XDG_RUNTIME_DIR": str(self.run)} | self.env, self.home, show, lambda: self.at, lambda home, session: self.asked.append((home, session)))
        return self.shown[had:]


@pytest.fixture
def pc(tmp_path):
    return PC(tmp_path)


# --- what is told ------------------------------------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("count, title, why", [
    ("read_errs", "The disk EXAMPLE SSD 1TB (nvme0n1) couldn't read some of its data", "The disk may be failing, or it loses its connection."),
    ("write_errs", "The disk EXAMPLE SSD 1TB (nvme0n1) couldn't save some data", "The disk may be failing, or it loses its connection."),
    ("flush_errs", "The disk EXAMPLE SSD 1TB (nvme0n1) couldn't save some data", "The disk may be failing, or it loses its connection."),
    ("corruption_errs", "Some data from the disk EXAMPLE SSD 1TB (nvme0n1) came back damaged", "A file or a game may be broken."),
    ("generation_errs", "Some data from the disk EXAMPLE SSD 1TB (nvme0n1) came back damaged", "A file or a game may be broken."),
])
def test_an_error_is_told_once_with_the_disk_and_what_to_do(pc, count, title, why):
    pc.counts()
    assert pc.look() == [] and pc.ended == 0
    pc.counts(**{count: 1})
    ((said, body),) = pc.look()
    assert said == title and body.startswith("Copy your important files to another disk now. " + why) and "a while ago" not in body
    assert pc.look() == [] and pc.look(later=30 * DAY) == []                                   # nothing new: nothing more


def test_a_healthy_disk_is_told_of_by_nobody(pc):
    pc.counts()
    assert [pc.look(DAY) for _ in range(5)] == [[]] * 5 and pc.ended == 0


def test_errors_from_before_the_first_look_are_told_as_old(pc):
    pc.counts(read_errs=7)
    ((title, body),) = pc.look()
    assert "couldn't read" in title and "This may have happened a while ago." in body
    assert pc.look(30 * DAY) == []


def test_the_same_kind_comes_once_a_week_and_another_kind_at_once(pc):
    """Reading one damaged file counts every time, so a file that is opened each day would bring a notice each day."""
    pc.counts()
    pc.look()
    told = []
    for day in range(1, 16):
        pc.counts(corruption_errs=day)
        if pc.look(DAY):
            told.append(day)
    assert told == [1, 8, 15]
    pc.counts(corruption_errs=15, write_errs=2)
    ((title, _),) = pc.look()
    assert "couldn't save" in title


def test_errors_of_the_quiet_week_are_not_told_after_it(pc):
    """The help page has Steam check the game's files. That reads the damaged one again, which counts, and repairs it. A second notice a week later would send somebody to buy a disk."""
    pc.counts(corruption_errs=3)
    assert pc.look()
    pc.counts(corruption_errs=5)
    assert pc.look(DAY / 24) == [] and pc.look(8 * DAY) == []
    pc.counts(corruption_errs=6)
    assert len(pc.look()) == 1


def test_several_kinds_at_once_are_one_notice(pc):
    pc.counts()
    pc.look()
    pc.counts(read_errs=4, write_errs=2, corruption_errs=1)
    ((title, _),) = pc.look()
    assert "couldn't read" in title
    assert pc.look() == []


def test_counts_that_somebody_set_back_start_again(pc):
    """`btrfs device stats --reset`, or another file system on a disk that was exchanged."""
    pc.counts(read_errs=50)
    pc.look()
    pc.counts()
    assert pc.look(DAY) == []
    pc.counts(read_errs=1)
    assert len(pc.look(DAY)) == 1                                                              # the quiet week of the old disk does not go on


def test_a_clock_that_was_wrong_silences_nothing_for_long(pc):
    pc.counts(read_errs=1)
    pc.at += 900 * DAY
    assert pc.look()
    pc.at -= 900 * DAY                                                                         # the clock was years ahead
    pc.counts(read_errs=2)
    assert len(pc.look()) == 1


def test_a_notice_that_the_desktop_did_not_take_comes_again(pc):
    pc.counts()
    pc.look()
    pc.counts(write_errs=1)
    pc.works = False
    assert len(pc.look()) == 1 and pc.ended == 1
    pc.works = True
    assert len(pc.look()) == 1 and pc.ended == 0 and pc.look() == []


def test_a_first_notice_that_the_desktop_did_not_take_still_says_that_the_errors_can_be_old(pc):
    pc.counts(write_errs=2)
    pc.works = False
    first = pc.look()
    pc.works = True
    assert "This may have happened a while ago." in first[0][1] and pc.look() == first and pc.look() == []


def test_the_same_words_come_once_in_a_look(pc):
    """Two file systems on one disk, or one on two disks. A second notice would look like the disk failing again."""
    btrfs(pc.root, on=("nvme0n1p1",), fs=FS.replace("1", "9"), read_errs=2)
    pc.counts(read_errs=2)
    btrfs(pc.root, on=(), devid=2, read_errs=3)
    pc.works = False
    assert len(pc.look()) == 1 and not pc.state.exists()                                       # nobody saw it: none of the three is noted as told
    pc.works = True
    assert len(pc.look()) == 1 and pc.look() == [] and len(json.loads(pc.state.read_text())) == 3
    pc.counts(read_errs=4)
    btrfs(pc.root, on=("nvme0n1p1",), fs=FS.replace("1", "8"), read_errs=9)                    # new errors, and a file system that nobody has looked at: not the same words
    assert sorted("a while ago" in body for _, body in pc.look(8 * DAY)) == [False, True]


# --- which disk --------------------------------------------------------------------------------------------------------------------------------------------

def test_an_encrypted_disk_has_the_name_of_the_real_one(pc):
    block(pc.root, "dm-0", on=("nvme0n1p3",))
    pc.counts(on=("dm-0",), read_errs=1)
    ((title, _),) = pc.look()
    assert title.startswith("The disk EXAMPLE SSD 1TB (nvme0n1) ")


def test_two_disks_of_one_file_system_are_both_named(pc):
    """/sys does not say which of them has which number."""
    block(pc.root, "sda", disks.SATA, "EXAMPLE HDD", parts=("sda1",))
    btrfs(pc.root, on=("nvme0n1p3", "sda1"))
    btrfs(pc.root, on=(), devid=2, write_errs=3)
    ((title, _),) = pc.look()
    assert title == "One of the disks nvme0n1, sda couldn't save some data"
    assert dh.about_errors("read", [f"sd{x}" for x in "abcde"], False, pc.root)[0] == "One of 5 disks (sda, sdb, sdc, ...) couldn't read some of its data"


def test_the_healthy_disk_is_not_blamed_alone_for_one_that_died(pc):
    """A disk that is gone has no name below its encrypted device anymore. The kernel tells btrfs nothing of it (drivers/md/dm.c opens the disk without a holder), so `missing` stays 0."""
    block(pc.root, "sda", disks.SATA, "GOOD HDD", parts=("sda1",))
    block(pc.root, "dm-1", on=("sda1",))
    block(pc.root, "dm-2")
    btrfs(pc.root, on=("dm-1", "dm-2"))
    btrfs(pc.root, on=(), devid=2, write_errs=900)
    assert [t for t, _ in pc.look()] == ["One of the disks dm-2, sda couldn't save some data"]


def test_an_encrypted_raid_is_followed_to_its_disks(pc):
    block(pc.root, "sda", disks.SATA, "EXAMPLE HDD", parts=("sda1",))
    block(pc.root, "sdb", disks.SATA2, "EXAMPLE HDD", parts=("sdb1",))
    block(pc.root, "md0", on=("sda1", "sdb1"))
    block(pc.root, "dm-0", on=("md0",))
    assert dh.whole_disks("dm-0", pc.root) == {"sda", "sdb"}


def test_a_file_system_that_is_unmounted_while_it_is_read_ends_nothing(pc, monkeypatch):
    block(pc.root, "sda", disks.SATA, "EXAMPLE HDD", parts=("sda1",))
    gone = btrfs(pc.root, on=("sda1",), fs="0" * 8, read_errs=1)
    pc.counts(read_errs=1)
    read = Path.read_text

    def meanwhile(self, *a, **kw):
        if self == gone:
            raise FileNotFoundError(2, "No such file or directory")
        return read(self, *a, **kw)
    monkeypatch.setattr(Path, "read_text", meanwhile)
    assert [t for t, _ in pc.look()] == ["The disk EXAMPLE SSD 1TB (nvme0n1) couldn't read some of its data"]


def test_two_file_systems_are_told_of_each_for_itself(pc):
    block(pc.root, "sda", disks.SATA, "EXAMPLE HDD", parts=("sda1",))
    btrfs(pc.root, read_errs=1)
    btrfs(pc.root, on=("sda1",), fs=FS.replace("1", "9"), write_errs=1)
    said = pc.look()
    assert [t for t, _ in said] == ["The disk EXAMPLE SSD 1TB (nvme0n1) couldn't read some of its data", "The disk EXAMPLE HDD (sda) couldn't save some data"]
    assert "cable" not in said[0][1] and "or its cable is loose" in said[1][1]                 # an NVMe disk has none


def test_what_is_no_disk_of_this_pc_is_left_out(pc):
    """A disk image, memory, a disk that was unplugged while it was in use (its name is gone from /sys), one that btrfs itself misses, and one without counts."""
    block(pc.root, "loop0")
    block(pc.root, "zram0")
    btrfs(pc.root, on=("loop0",), fs="a" * 8, read_errs=5)
    btrfs(pc.root, on=("zram0",), fs="b" * 8, corruption_errs=5)
    btrfs(pc.root, on=("sdz1",), fs="c" * 8, write_errs=5)
    btrfs(pc.root, fs="d" * 8, missing=1, write_errs=5)
    btrfs(pc.root, fs="e" * 8, text="invalid\n")
    assert pc.look() == [] and not pc.state.exists()
    assert dh.error_counts(pc.root / "nothing") == {}


def test_a_disk_without_a_model_and_one_with_a_strange_name(pc):
    block(pc.root, "mmcblk0", "pci0000:00/0000:00:1c.0/mmc_host/mmc0/mmc0:0001", parts=("mmcblk0p1",))
    block(pc.root, "sdb", disks.SATA2, "<b>\x1b[1mBAD\u202e", parts=("sdb1",))
    btrfs(pc.root, on=("mmcblk0p1",), read_errs=1)
    btrfs(pc.root, on=("sdb1",), fs=FS.replace("1", "9"), read_errs=1)
    first, second = (t for t, _ in pc.look())
    assert first == "The disk mmcblk0 couldn't read some of its data"
    assert "<" not in second and "\x1b" not in second and "\u202e" not in second and second.endswith("(sdb) couldn't read some of its data")


# --- the note ----------------------------------------------------------------------------------------------------------------------------------------------

def test_the_note_is_kept_over_a_restart_and_holds_counts_only(pc):
    pc.counts(read_errs=1, corruption_errs=2)
    pc.look()
    assert json.loads(pc.state.read_text()) == {f"{FS}/1": {"read": 1, "write": 0, "damaged": 2, "read_told": pc.at, "damaged_told": pc.at}}
    assert pc.state.parent.stat().st_mode & 0o777 == 0o700


@pytest.mark.parametrize("text", ["", "{", "[]", '{"x": 1}', '{"x": {"read": "7"}}', '{"x": {"read": true}}', "[" * 100_000, "\x00\xff"])
def test_a_broken_note_is_written_anew(pc, text):
    pc.state.parent.mkdir(parents=True)
    pc.state.write_bytes(text.encode("latin-1"))
    pc.counts(read_errs=1)
    assert len(pc.look()) == 1 and pc.look() == []


def test_a_home_that_cannot_be_written_does_not_bring_the_notice_every_ten_minutes(pc):
    """A full disk, or one that went read-only because of these errors: the note lives in memory then, and moves home as soon as it can."""
    (pc.home / ".local").write_text("in the way")
    pc.counts(write_errs=1)
    assert len(pc.look()) == 1 and pc.look() == []
    in_memory = pc.run / "tgos/disk-errors.json"
    assert in_memory.exists()
    (pc.home / ".local").unlink()
    assert pc.look() == [] and pc.state.exists() and not in_memory.exists()                    # before the restart empties the memory
    assert pc.look() == []
    pc.counts(write_errs=2)
    assert len(pc.look(8 * DAY)) == 1 and pc.look() == []


def test_the_newer_note_counts_when_the_home_folder_went_read_only(pc, monkeypatch):
    """The older one at home can still be read then."""
    pc.counts(read_errs=1)
    pc.look()
    replace = os.replace
    monkeypatch.setattr(dh.os, "replace", lambda a, b: replace(a, b) if pc.home not in Path(b).parents else (_ for _ in ()).throw(OSError(30, "Read-only file system")))
    pc.counts(read_errs=1, write_errs=1)
    assert len(pc.look()) == 1 and pc.look() == []


def test_the_note_does_not_grow_without_end(pc):
    for i in range(60, 0, -1):
        btrfs(pc.root, fs=f"{i:08}")
        pc.look()
        subprocess.run(["rm", "-r", str(pc.root / "fs/btrfs" / f"{i:08}")], check=True)
    note = json.loads(pc.state.read_text())
    assert len(note) == dh.KEPT and "00000001/1" in note and "00000051/1" not in note and "00000050/1" in note


def test_the_pcs_own_disk_is_not_forgotten_for_sixty_others(pc):
    pc.counts(fs="0" * 8, corruption_errs=7)
    assert len(pc.look()) == 1
    for i in range(1, 61):
        btrfs(pc.root, fs=f"{i:08}")
        assert pc.look() == []
        subprocess.run(["rm", "-r", str(pc.root / "fs/btrfs" / f"{i:08}")], check=True)


def test_where_the_note_lies_and_when_it_is_written(pc, tmp_path, monkeypatch):
    """Nothing is written while nothing changes. XDG_STATE_HOME counts only as a whole path, as its rules say."""
    pc.counts(read_errs=1)
    monkeypatch.chdir(tmp_path)
    pc.env = {"XDG_STATE_HOME": "relative"}
    pc.look()
    os.utime(pc.state, (1, 1))
    assert pc.look() == [] and pc.state.stat().st_mtime == 1
    pc.env = {"XDG_STATE_HOME": str(tmp_path / "elsewhere")}
    assert len(pc.look()) == 1 and (tmp_path / "elsewhere/tgos/disk-errors.json").exists()


# --- a disk that stopped taking data -----------------------------------------------------------------------------------------------------------------------

def stops_writing(monkeypatch, home) -> list[int]:
    """The home folder's file system: what the kernel says of it, with the flag "read-only" as soon as the first entry of the answer has it."""
    flag = [os.ST_NOSUID]
    monkeypatch.setattr(dh.os, "statvfs", lambda p: SimpleNamespace(f_flag=flag[0] if p == home else 0))
    return flag


def test_a_home_that_went_read_only_is_told_at_once_and_once(tmp_path, monkeypatch):
    ran, flag, code = [], stops_writing(monkeypatch, tmp_path), [1]
    run = lambda argv: ran.append(argv) or SimpleNamespace(returncode=code[0])  # noqa: E731
    assert dh.tell_read_only(tmp_path, tmp_path / "run", run) is False and ran == []
    flag[0] = os.ST_RDONLY | os.ST_NOSUID
    assert dh.tell_read_only(tmp_path, tmp_path / "run", run) is True                          # the desktop did not take it: it comes again
    code[0] = 0
    assert dh.tell_read_only(tmp_path, tmp_path / "run", run) is dh.tell_read_only(tmp_path, tmp_path / "run", run) is True
    assert len(ran) == 2 and ran[1][:-2] == [str(dh.SHOW), "--urgency=critical", "--icon=drive-harddisk", "--hint=string:x-tgos-opens:updates"]              # no time limit: it stays until it is closed
    title, body = ran[1][-2:]
    assert title == "TGOS can't save your files right now" and len(title) <= 95 and len(body) <= 280


@pytest.mark.parametrize("options, stopped", [("rw,errors=remount-ro", False), ("rw,errors=remount-ro,emergency_ro", True), ("rw,shutdown", True), ("rw,shutdown_not", False)])
def test_an_ext4_that_gave_up_is_seen_by_its_own_options(tmp_path, options, stopped):
    """Since Linux 6.15 the mount stays "rw". The lines are those of Linux 6.18 after an error that was set off by hand (/sys/fs/ext4/loop1/trigger_fs_error)."""
    dev = tmp_path.stat().st_dev
    lines = tmp_path / "mountinfo"
    lines.write_text(f"70 28 {os.major(dev)}:{os.minor(dev) + 1} / /other rw,relatime - ext4 /dev/loop2 rw,emergency_ro\n71 28 {os.major(dev)}:{os.minor(dev)} / /home rw,relatime shared:1 - ext4 /dev/loop1 {options}\n")
    assert dh.stopped_writing(tmp_path, lines) is stopped
    assert dh.stopped_writing(tmp_path, tmp_path / "nothing") is False


def test_a_disk_that_stopped_saving_has_one_notice_with_one_order(pc, monkeypatch):
    """MX-01: "Restart the PC now, then copy your files" came together with "Copy your files now". The copy comes first: after the restart the disk may not start the PC anymore, and then the installer's stick is the way to the files."""
    urgent, flag = [], stops_writing(monkeypatch, pc.home)
    monkeypatch.setattr(dh, "file_system", lambda place: FS if place == pc.home else "")
    look = lambda: dh.errors(pc.root, {"XDG_RUNTIME_DIR": str(pc.run)}, pc.home, lambda argv, meanwhile: pc.shown.append(tuple(argv[-2:])) or 0, lambda: NOW,  # noqa: E731
                             lambda home, session: dh.tell_read_only(home, session, lambda argv: urgent.append(argv[-2:]) or SimpleNamespace(returncode=0)))
    pc.counts()
    look()
    other = "99999999-2222-3333-4444-555555555555"
    block(pc.root, "sda", "pci0000:00/0000:00:17.0/ata1", "OTHER DISK", parts=("sda1",))
    btrfs(pc.root, on=("sda1",), fs=other)
    pc.counts(write_errs=17)
    btrfs(pc.root, on=("sda1",), fs=other, read_errs=1)
    flag[0] = os.ST_RDONLY
    assert [look(), look()] == [0, 0]
    ((title, body),) = urgent
    order = [body.index(word) for word in ("copy your important files", "restart the PC", "If it doesn't start", "USB stick with the TGOS installer", "help page")]
    assert title == "TGOS can't save your files right now" and order == sorted(order)
    assert [title for title, _ in pc.shown] == ["The disk OTHER DISK (sda) couldn't read some of its data"]            # another disk has its own notice as ever: nothing should be copied to it
    flag[0] = 0                                                                                # after the restart, if btrfs could still save its counts. A disk that refused every write has kept none
    look()
    assert pc.shown[-1][0] == "The disk EXAMPLE SSD 1TB (nvme0n1) couldn't save some data" and len(pc.shown) == 2 and len(urgent) == 1


def test_the_file_system_is_asked_of_the_kernel(tmp_path, monkeypatch):
    raw = bytes(16) + bytes.fromhex(FS.replace("-", "")) + bytes(1024 - 32)
    monkeypatch.setattr(dh.fcntl, "ioctl", lambda fd, what, size: raw if what == 0x94 << 8 | 31 | 1024 << 16 | 2 << 30 and len(size) == 1024 else b"")
    assert dh.file_system(tmp_path) == FS
    monkeypatch.undo()
    (tmp_path / "file").touch()
    assert dh.file_system(Path("/proc/self")) == dh.file_system(tmp_path / "missing") == ""    # not btrfs, and not there


def test_each_look_asks_for_it_first_and_again_while_a_notice_waits(pc):
    pc.counts()
    pc.look()
    assert set(pc.asked) == {(pc.home, pc.run / "tgos")}
    before = len(pc.asked)
    pc.counts(read_errs=1)
    pc.look()
    assert len(pc.asked) > before + 1


def test_a_pc_without_btrfs_is_told_too_that_its_disk_stopped_saving(pc, monkeypatch):
    """ext4 has no counts, so the look finds no disk at all."""
    stops_writing(monkeypatch, pc.home)[0] = os.ST_RDONLY
    monkeypatch.setattr(dh, "file_system", lambda place: "")
    urgent = []
    assert dh.error_counts(pc.root) == {}
    assert not dh.errors(pc.root, {"XDG_RUNTIME_DIR": str(pc.run)}, pc.home, None, lambda: NOW, lambda home, session: dh.tell_read_only(home, session, lambda argv: urgent.append(argv[-2]) or SimpleNamespace(returncode=0)))
    assert urgent == ["TGOS can't save your files right now"]


def test_a_home_folder_over_two_disks_has_one_notice_whichever_counted_the_errors(pc, monkeypatch):
    """The errors stand with one of the disks, and the notice about the home folder is for both."""
    stops_writing(monkeypatch, pc.home)[0] = os.ST_RDONLY
    monkeypatch.setattr(dh, "file_system", lambda place: FS)
    block(pc.root, "sda", disks.SATA, "EXAMPLE HDD", parts=("sda1",))
    btrfs(pc.root, on=("nvme0n1p3", "sda1"))
    btrfs(pc.root, on=(), devid=2, write_errs=3)
    other = "00000000-2222-3333-4444-555555555555"                                   # a file system for games on the second disk
    block(pc.root, "sdb", disks.SATA2, "OTHER HDD", parts=("sdb1",))
    btrfs(pc.root, on=("sdb1",), fs=other, read_errs=1)
    look = lambda: dh.errors(pc.root, {"XDG_RUNTIME_DIR": str(pc.run)}, pc.home, lambda argv, meanwhile: pc.shown.append(argv[-2]) or 0, lambda: NOW, lambda home, session: True)  # noqa: E731
    look()
    assert pc.shown == ["The disk OTHER HDD (sdb) couldn't read some of its data"]


def test_another_file_system_on_one_of_two_home_disks_has_no_notice_of_its_own(pc, monkeypatch):
    """The urgent notice about the home folder is about that disk already."""
    stops_writing(monkeypatch, pc.home)[0] = os.ST_RDONLY
    monkeypatch.setattr(dh, "file_system", lambda place: FS)
    block(pc.root, "sda", disks.SATA, "EXAMPLE HDD", parts=("sda1", "sda2"))
    btrfs(pc.root, on=("nvme0n1p3", "sda1"))
    btrfs(pc.root, on=(), devid=2, write_errs=3)
    btrfs(pc.root, on=("sda2",), fs="00000000-2222-3333-4444-555555555555", read_errs=1)
    dh.errors(pc.root, {"XDG_RUNTIME_DIR": str(pc.run)}, pc.home, lambda argv, meanwhile: pc.shown.append(argv[-2]) or 0, lambda: NOW, lambda home, session: True)
    assert pc.shown == []


@pytest.mark.parametrize("about", ["home", "beside", "other"])
def test_the_home_disk_stops_while_a_notice_waits_for_a_game_to_end(pc, tmp_path, monkeypatch, about):
    """Through the program itself. The waiting notice about the home folder's disk is taken back and not noted as told. One about another disk waits on, for the person is about to copy files there, and the one about the home
    folder's disk does not come after it. BESIDE: errors in another file system on the home folder's disk, such as one for games."""
    urgent, flag, game, sent, other = [], stops_writing(monkeypatch, pc.home), tmp_path / "game", tmp_path / "sent", "00000000-2222-3333-4444-555555555555"
    monkeypatch.setattr(dh, "file_system", lambda place: FS)
    (tmp_path / "show").write_text(f'#!/bin/bash\nwhile [[ -e {game} ]]; do sleep 0.05; done; echo "${{@: -2:1}}" >>{sent}\n')
    (tmp_path / "show").chmod(0o755)
    monkeypatch.setattr(dh, "SHOW", tmp_path / "show")
    block(pc.root, "sda", "pci0000:00/0000:00:17.0/ata1", "OTHER DISK", parts=("sda1",))
    btrfs(pc.root, on=("sda1",) if about != "beside" else ("nvme0n1p1",), fs=other, read_errs=int(about != "home"))
    pc.counts(write_errs=int(about == "home"))
    game.touch()
    waits = []

    def show(argv, meanwhile):
        def later():
            waits.append(1)
            if len(waits) == 2:
                flag[0] = os.ST_RDONLY
                pc.counts(write_errs=5)
            if len(waits) == 4:
                game.unlink()                                                                  # the player leaves the game
            return meanwhile()
        return dh.show_and_watch(argv, later, 0.1)
    monkeypatch.setattr(dh, "error_counts", lambda root, real=dh.error_counts: dict(sorted(real(root).items())))              # the other disk first
    code = dh.errors(pc.root, {"XDG_RUNTIME_DIR": str(pc.run)}, pc.home, show, lambda: NOW, lambda home, session: dh.tell_read_only(home, session, lambda argv: urgent.append(argv[-2]) or SimpleNamespace(returncode=0)))
    assert urgent == ["TGOS can't save your files right now"]
    if about != "other":
        assert code == 1 and len(waits) == 2 and not sent.exists() and "_told" not in "".join(f.read_text() for f in tmp_path.rglob("disk-errors.json"))
    else:
        assert code == 0 and len(waits) == 4 and sent.read_text() == "The disk OTHER DISK (sda) couldn't read some of its data\n"


def test_it_is_told_too_while_another_notice_waits_for_a_game_to_end(tmp_path):
    looked = []
    began = time.monotonic()
    assert dh.show_and_watch(["sh", "-c", "sleep 1; exit 3"], lambda: looked.append(1), 0.2) == 3
    assert 3 <= len(looked) <= 6 and time.monotonic() - began < 5


def test_a_notice_that_still_waits_is_taken_back_when_the_disk_stops_saving(tmp_path):
    began = time.monotonic()
    assert dh.show_and_watch(["sh", "-c", "exec sleep 30"], lambda: True, 0.2) != 0 and time.monotonic() - began < 5      # not shown, so it is not noted as told
    assert inspect.signature(dh.show_and_watch).parameters["seconds"].default == 60


# --- as installed ------------------------------------------------------------------------------------------------------------------------------------------

def test_the_timer_looks_in_every_session_and_mode():
    timer, service = (configparser.ConfigParser(strict=False, interpolation=None) for _ in range(2))
    for c, name in ((timer, "timer"), (service, "service")):
        c.optionxform = str
        c.read_string((UNITS / f"tgos-disk-errors.{name}").read_text())
        assert c["Unit"]["PartOf"] == "graphical-session.target" and not any(k.startswith("Condition") for k in c["Unit"])
    assert dict(timer["Timer"]) == {"OnActiveSec": "2min", "OnUnitInactiveSec": "10min", "AccuracySec": "1min"}
    assert service["Service"]["ExecStart"] == "/usr/libexec/tgos/tgos-disk-health errors" and service["Service"]["Type"] == "oneshot"
    assert {k: service["Service"][k] for k in ("Nice", "NoNewPrivileges", "RestrictAddressFamilies")} == {"Nice": "19", "NoNewPrivileges": "yes", "RestrictAddressFamilies": "AF_UNIX"}
    assert service["Unit"]["After"] == "graphical-session.target"
    build = (REPO / "image/build/build.sh").read_text()
    assert "ln -sfn ../tgos-disk-errors.timer /usr/lib/systemd/user/graphical-session.target.wants/tgos-disk-errors.timer" in build
    assert "/usr/lib/systemd/user/tgos-*.timer" in build                                       # checked with the others


def test_the_command_that_the_unit_calls(monkeypatch):
    monkeypatch.setattr(dh, "errors", lambda: 7)
    assert dh.main(["tgos-disk-health", "errors"]) == 7


def test_the_whole_way_to_notify_send(pc, tmp_path, monkeypatch):
    """With the image's own tgos-show-notice, up to the arguments of notify-send."""
    places = tmp_path / "bin"
    places.mkdir()
    (places / "notify-send").write_text(f'#!/bin/bash\nprintf "%s\\n" "$@" >>{tmp_path}/sent\n')
    (places / "notify-send").chmod(0o755)
    monkeypatch.setenv("PATH", f"{places}:/usr/bin:/bin")
    pc.counts(read_errs=1)
    assert dh.errors(pc.root, {"XDG_RUNTIME_DIR": str(pc.run)}, pc.home) == 0
    *how, title, _body = (tmp_path / "sent").read_text().splitlines()
    assert title == "The disk EXAMPLE SSD 1TB (nvme0n1) couldn't read some of its data"
    assert {"--app-name=TGOS", "--urgency=normal", "--expire-time=0"} <= set(how)
    assert dh.errors(pc.root, {"XDG_RUNTIME_DIR": str(pc.run)}, pc.home) == 0
    assert len((tmp_path / "sent").read_text().splitlines()) == len(how) + 2
