"""KDE's desktop opens on a full disk (KI-229, E-359, D-178).

image/files/usr/libexec/tgos/tgos-desktop-cache runs before KDE's compositor, for the login screen and for every person. The first tests run it
with stand-ins for stat, chattr and lsattr. The last one takes a real btrfs (as root with a loop device, else it is skipped): it shows the
fault, a mapped write that ends the program with SIGBUS on a full disk, and that the same write works after the program ran. KDE's real desktop
on a full btrfs is evidence/edge-cases-1.0/tools/full_home.sh.
"""
import faulthandler
import mmap
import os
import shutil
import signal
import stat
import subprocess
from pathlib import Path

import pytest

FILES = Path(__file__).resolve().parents[1] / "image/files"
PROGRAM = FILES / "usr/libexec/tgos/tgos-desktop-cache"
BUILD = (FILES.parent / "build/build.sh").read_text()
UNITS = ("plasma-kwin_wayland", "plasma-login-kwin_wayland")


@pytest.fixture
def pc(tmp_path):
    """A home folder on a file system that says it is btrfs. A file has the attribute C when its content says so."""
    class PC:
        home, bin, log = tmp_path / "home", tmp_path / "bin", tmp_path / "log"
        cache = home / ".cache"

        def program(self, name, text):
            (self.bin / name).write_text(f"#!/bin/bash\n{text}\n")
            (self.bin / name).chmod(0o755)

        def run(self, **env):
            env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home), "LOG": str(self.log)} | env
            return subprocess.run([PROGRAM], env={k: v for k, v in env.items() if v is not None}, capture_output=True, text=True, timeout=20)

        def files(self):
            return sorted(p.name for p in self.cache.iterdir())

    p = PC()
    p.bin.mkdir()
    p.home.mkdir()
    p.log.write_text("")
    p.program("stat", 'echo btrfs')
    p.program("chattr", 'echo "chattr $*" >>"$LOG"')
    p.program("lsattr", 'f=${@: -1}; if grep -qs "^in place" -- "$f"; then echo "---------------C------ $f"; else echo "---------------------- $f"; fi')
    return p


def test_new_files_are_changed_in_place_and_old_mapped_ones_are_made_again(pc):
    pc.cache.mkdir()
    (pc.cache / "kwinsession.kcache").write_text("copy on write")
    (pc.cache / "plasma theme\n.kcache").write_text("copy on write")
    (pc.cache / "icon-cache.kcache").write_text("in place")
    (pc.cache / "ksycoca6").write_text("not mapped for writing")
    (pc.cache / "folder.kcache").mkdir()
    (pc.home / "mine").write_text("a person's own file")
    (pc.cache / "link.kcache").symlink_to(pc.home / "mine")
    r = pc.run()
    assert (r.returncode, r.stdout, r.stderr) == (0, "", "")
    assert pc.log.read_text() == f"chattr +C -- {pc.cache}\n"
    assert pc.files() == ["folder.kcache", "icon-cache.kcache", "ksycoca6", "link.kcache"]
    assert (pc.home / "mine").read_text() == "a person's own file"


def test_before_the_first_login_the_folder_is_made_for_the_person_alone(pc):
    assert pc.run().returncode == 0
    assert stat.S_IMODE(pc.cache.stat().st_mode) == 0o700 and "chattr +C" in pc.log.read_text()


def test_the_folder_that_the_person_chose_is_used(pc, tmp_path):
    (tmp_path / "other").mkdir()
    (tmp_path / "other/x.kcache").write_text("copy on write")
    pc.run(XDG_CACHE_HOME=str(tmp_path / "other"))
    assert not list((tmp_path / "other").iterdir()) and not pc.cache.exists()


@pytest.mark.parametrize("fs", ["ext2/ext3", "xfs", "tmpfs", ""])
def test_another_file_system_is_left_alone(pc, fs):
    pc.program("stat", f"echo '{fs}'")
    pc.cache.mkdir()
    (pc.cache / "kwinsession.kcache").write_text("copy on write")
    assert pc.run().returncode == 0
    assert pc.files() == ["kwinsession.kcache"] and pc.log.read_text() == ""


@pytest.mark.parametrize("broken", ["stat", "chattr", "lsattr", "rm", "mkdir"])
def test_no_failure_stops_the_login(pc, broken):
    pc.cache.mkdir()
    (pc.cache / "kwinsession.kcache").write_text("copy on write")
    pc.program(broken, "echo no >&2; exit 1")
    assert pc.run().returncode == 0
    if broken == "lsattr":                                  # what cannot be read is not removed
        assert pc.files() == ["kwinsession.kcache"]


def test_where_the_attribute_cannot_be_set_no_cache_is_thrown_away_at_every_login(pc):
    """The release review of PR 235: KDE would make each file again without the attribute."""
    pc.cache.mkdir()
    (pc.cache / "kwinsession.kcache").write_text("copy on write")
    pc.program("chattr", "exit 1")
    assert pc.run().returncode == 0 and pc.files() == ["kwinsession.kcache"]


def test_without_a_home_folder_it_ends_quietly(pc):
    assert pc.run(HOME=None).returncode == 0
    assert pc.run(HOME="/proc/no").returncode == 0


@pytest.mark.parametrize("unit", UNITS)
def test_it_runs_before_the_compositor_and_cannot_keep_it_from_starting(unit):
    text = (FILES / f"usr/lib/systemd/user/{unit}.service.d/20-tgos-desktop-cache.conf").read_text()
    assert [x for x in text.splitlines() if x and not x.startswith("#")] == ["[Service]", "ExecStartPre=-/usr/libexec/tgos/tgos-desktop-cache"]
    assert os.access(PROGRAM, os.X_OK)


def test_the_build_stops_when_kde_names_the_units_differently():
    line = next(x for x in BUILD.splitlines() if x.startswith("for u in " + " ".join(UNITS)))
    assert '[[ -f /usr/lib/systemd/user/$u.service ]]' in line and "exit 1" in line
    assert "bash -n /usr/libexec/tgos/tgos-desktop-cache" in BUILD


def mapped_write(path: Path) -> int:
    """Change every page of a file through memory, as KDE does. The signal that ended the program, or 0."""
    child = os.fork()
    if not child:
        faulthandler.disable()                              # pytest's report about the crash that is wanted here
        with path.open("r+b") as f, mmap.mmap(f.fileno(), 0) as m:
            for at in range(0, len(m), 4096):
                m[at:at + 4] = b"abcd"
            m.flush()
        os._exit(0)
    return os.waitpid(child, 0)[1] & 0x7f


@pytest.fixture
def btrfs(tmp_path):
    if not shutil.which("mkfs.btrfs"):
        pytest.skip("mkfs.btrfs is not installed")
    if os.geteuid():
        pytest.skip("only root gets a loop device")
    disk, there = tmp_path / "disk", tmp_path / "there"
    there.mkdir()
    with disk.open("wb") as f:
        f.truncate(300 << 20)
    subprocess.run(["mkfs.btrfs", "-q", disk], check=True)
    if subprocess.run(["mount", "-o", "loop", disk, there], capture_output=True).returncode:
        pytest.skip("no loop device or no btrfs in this kernel")
    yield there
    subprocess.run(["umount", there], check=True)


def test_on_a_full_btrfs_a_mapped_write_ends_the_program_and_afterwards_it_does_not(btrfs):
    cache, size = btrfs / ".cache", 1 << 20
    cache.mkdir()

    def kde_makes(name):                                    # KSharedDataCache: posix_fallocate, then writes through memory
        with (cache / name).open("wb") as f:
            os.posix_fallocate(f.fileno(), 0, size)
        assert mapped_write(cache / name) == 0
        os.sync()

    def fill():
        with (btrfs / "game").open("ab", buffering=0) as f:
            for block in (1 << 20, 4096):
                try:
                    while f.write(os.urandom(block)):
                        pass
                except OSError:
                    os.sync()

    def program():
        subprocess.run([PROGRAM], env={"PATH": "/usr/bin:/bin", "HOME": str(btrfs)}, check=True)

    kde_makes("kwinsession.kcache")
    fill()
    assert mapped_write(cache / "kwinsession.kcache") == signal.SIGBUS
    program()
    assert not (cache / "kwinsession.kcache").exists()      # KDE makes it again, or uses its own memory where there is no room
    (btrfs / "game").unlink()
    os.sync()
    kde_makes("kwinsession.kcache")
    fill()
    assert mapped_write(cache / "kwinsession.kcache") == 0
    program()
    assert (cache / "kwinsession.kcache").stat().st_size == size
