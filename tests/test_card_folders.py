"""Steam's folders on an SD card are made without following a link (KI-345, D-300): the program, and the build's step that puts it into the base's script."""
import contextlib
import ctypes
import importlib.machinery
import importlib.util
import os
import re
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PROGRAM = REPO / "image/files/usr/libexec/tgos/tgos-card-folders"


def load(name, path):
    spec = importlib.util.spec_from_loader(name, importlib.machinery.SourceFileLoader(name, str(path)))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


cb = load("card_folders_build", REPO / "image/build/card-folders.py")
BUILD = (REPO / "image/build/build.sh").read_text()

# What the base's steamos-automount.sh (45.20261221) does after the mount and before the card goes
SCRIPT = '''#!/usr/bin/bash
do_mount()
{
    if ! setpriv --clear-groups --reuid "${DECK_UID}" --regid "${DECK_GID}" test -w "${mount_point}"; then
        chmod 777 "${mount_point}" || true
    fi
    if [[ $BASE_IMAGE_NAME =~ "silverblue" ]]; then
        touch "${mount_point}/.trackerignore"
    fi

    #### SteamOS Btrfs Begin ####
    if [[ "${ID_FS_TYPE}" == "btrfs" ]]; then
        # Workaround for for Steam compression bug
        for d in "${mount_point}"/steamapps/{downloading,temp} ; do
            if ! btrfs subvolume show "$d" &>/dev/null; then
                btrfs subvolume create "$d"
            fi
        done
    elif [[ "${STEAMOS_BTRFS_SDCARD_COMPATDATA_BIND_MOUNT:-0}" == "1" ]]; then
        DECK_HOME="/var/home/${USER}"
        mkdir -p "${mount_point}"/steamapps/compatdata
    fi
    #### SteamOS Btrfs End ####

    echo "**** Mounted ${DEVICE} at ${mount_point} ****"
}

do_unmount()
{
    local mount_point=$(findmnt -fno TARGET "${DEVICE}" || true)
    if [[ -n $mount_point ]]; then
        #### SteamOS Btrfs Begin ####
        if mountpoint -q "${mount_point}"/steamapps/compatdata; then
            /bin/umount -l -R "${mount_point}"/steamapps/compatdata
        fi
        #### SteamOS Btrfs End ####
    else
        true
    fi
}
'''


@pytest.fixture
def card(tmp_path, monkeypatch):
    """The program with this account in the place of the first one, on an ordinary folder: a "subvolume" is an ordinary folder that is remembered by its inode."""
    p = load("tgos_card_folders", PROGRAM)
    real, made, flags = os.stat, set(), {}

    def ioctl(fd, request, arg, *more):
        if request == p.BTRFS_IOC_SUBVOL_CREATE:
            assert len(arg) == 4096 and more == (True,)
            name = bytes(arg[8:]).rstrip(b"\0").decode()
            os.mkdir(name, dir_fd=fd)
            made.add(real(name, dir_fd=fd).st_ino)
            return 0
        if request == p.FS_IOC_GETFLAGS:
            return b"\x14\0\0\0"                                              # no access times, and compression from the folder above
        assert request == p.FS_IOC_SETFLAGS
        flags[os.path.basename(os.readlink(f"/proc/self/fd/{fd}"))] = int.from_bytes(arg, "little")
        return 0

    def stat(name, **kw):
        got = real(name, **kw)
        return os.stat_result([got.st_mode, p.SUBVOLUME if got.st_ino in made else got.st_ino, *got[2:]])

    monkeypatch.setattr(p, "UID", os.getuid())
    monkeypatch.setattr(p, "GID", os.getgid())
    monkeypatch.setattr(p.fcntl, "ioctl", ioctl)
    monkeypatch.setattr(p.os, "stat", stat)
    p.flags, p.made, p.at = flags, made, tmp_path / "card"
    p.at.mkdir()
    yield p
    for fd in os.listdir("/proc/self/fd"):                                           # the program leaves its open folders to its own end, which does not come here
        with contextlib.suppress(OSError):
            if os.readlink(f"/proc/self/fd/{fd}").startswith(f"{tmp_path}/"):
                os.close(int(fd))


@pytest.fixture
def proton(card, tmp_path, monkeypatch):
    """The same with a home, and with the kernel's calls written down. `card.rights` is the account that the program works as."""
    home, calls, rights = tmp_path / "home", [], [0]
    home.mkdir()
    monkeypatch.setattr(card.pwd, "getpwuid", lambda uid: type("P", (), {"pw_dir": str(home)}) if uid == card.UID else None)
    for name in ("setgroups", "setegid"):
        monkeypatch.setattr(card.os, name, lambda x, name=name: calls.append((name, x)))
    monkeypatch.setattr(card.os, "seteuid", lambda x: (calls.append(("seteuid", x)), rights.append(x)))
    where = lambda b: os.readlink(b.decode())
    monkeypatch.setattr(card, "libc", type("L", (), {"mount": staticmethod(lambda a, b, *rest: (calls.append(("mount", where(a), where(b), *rest)), 0)[1]),
                                                     "umount2": staticmethod(lambda a, how: (calls.append(("umount", where(a), how)), 0)[1])}))
    real = os.makedirs
    monkeypatch.setattr(card.os, "makedirs", lambda p, **kw: (calls.append(("makedirs", rights[-1])) if calls[-1][0] != "makedirs" else None, real(p, **kw)))
    card.calls, card.home = calls, home
    return card


def test_a_new_card_gets_both_folders(card):
    assert card.main(["make", str(card.at)]) == 0
    assert sorted(os.listdir(card.at / "steamapps")) == ["downloading", "temp"]
    assert card.flags == {"downloading": 0x800010, "temp": 0x800010}               # without copy-on-write, so without compression, and the other flag stays


def test_what_lies_in_a_subvolume_stays_and_an_ordinary_folder_is_made_anew(card):
    assert card.main(["make", str(card.at)]) == 0
    (card.at / "steamapps/downloading/half").write_text("game")
    os.rmdir(card.at / "steamapps/temp")
    (card.at / "steamapps/temp/deep").mkdir(parents=True)
    card.made.discard(os.lstat(card.at / "steamapps/temp").st_ino)                        # a file system may give the number out again
    card.flags.clear()
    assert card.main(["make", str(card.at)]) == 0
    assert (card.at / "steamapps/downloading/half").read_text() == "game" and card.flags == {"temp": 0x800010} and not (card.at / "steamapps/temp/deep").exists()


def test_the_folders_belong_to_the_first_account(card, monkeypatch):
    given = []
    monkeypatch.setattr(card.os, "fchown", lambda fd, u, g: given.append((os.path.basename(os.readlink(f"/proc/self/fd/{fd}")), u, g)))
    assert card.main(["make", str(card.at)]) == 0
    me = (card.UID, card.GID)
    assert given == [("steamapps", *me), ("downloading", *me), ("steamapps", *me), ("temp", *me), ("steamapps", *me)]
    assert (load("fresh", PROGRAM).UID, load("fresh", PROGRAM).GID) == (1000, 1000)


@pytest.mark.parametrize("owner, given_to", [(0, ["downloading"]), (1000, []), (1001, [])])
def test_a_subvolume_of_root_from_a_run_that_did_not_end_is_given_away(card, monkeypatch, owner, given_to):
    """The card was pulled out in between, for example. A subvolume of anybody else stays as it is."""
    assert card.main(["make", str(card.at)]) == 0
    given, stat = [], card.os.stat
    monkeypatch.setattr(card.os, "stat", lambda name, **kw: os.stat_result([*(got := stat(name, **kw))[:4], owner if name == "downloading" else 1000, *got[5:]]))
    monkeypatch.setattr(card.os, "fchown", lambda fd, u, g: given.append(os.path.basename(os.readlink(f"/proc/self/fd/{fd}"))))
    assert card.main(["make", str(card.at)]) == 0 and given == given_to


def test_a_folder_that_gets_no_flag_belongs_to_the_first_account_all_the_same(card, monkeypatch, capsys):
    given, ioctl = [], card.fcntl.ioctl

    def refuses(fd, request, *more):
        if request == card.FS_IOC_SETFLAGS:
            raise OSError(22, "Invalid argument")
        return ioctl(fd, request, *more)
    monkeypatch.setattr(card.fcntl, "ioctl", refuses)
    monkeypatch.setattr(card.os, "fchown", lambda fd, u, g: given.append(os.path.basename(os.readlink(f"/proc/self/fd/{fd}"))))
    assert card.main(["make", str(card.at)]) == 1 and given == ["steamapps", "downloading", "steamapps"] and "Invalid argument" in capsys.readouterr().err


@pytest.mark.parametrize("what", ["make", "join", "part"])
@pytest.mark.parametrize("kind", ["link", "file", "pipe"])
def test_something_else_in_the_place_of_the_folder_is_left_alone(proton, tmp_path, capsys, what, kind):
    other = tmp_path / "other"
    other.mkdir()
    (other / "compatdata").mkdir()
    before = os.lstat(other)
    at = proton.at / "steamapps"
    {"link": lambda: at.symlink_to(other), "file": lambda: at.write_text("x"), "pipe": lambda: os.mkfifo(at)}[kind]()
    assert proton.main([what, str(proton.at)]) == (0 if what == "part" else 1)
    # first the times: to list the folder is to read it, and that changes one of them
    assert os.lstat(other) == before and os.listdir(other) == ["compatdata"] and not [c for c in proton.calls if c[0] in ("mount", "umount")]
    assert what == "part" or "is a link or no folder, so it is left alone" in capsys.readouterr().err


def test_a_link_in_the_place_of_an_inner_folder_goes_and_its_end_stays(card, tmp_path):
    other = tmp_path / "other"
    other.mkdir()
    (other / "file").write_text("x")
    (card.at / "steamapps").mkdir()
    (card.at / "steamapps/temp").symlink_to(other)
    (card.at / "steamapps/downloading").write_text("a file")
    assert card.main(["make", str(card.at)]) == 0
    assert (other / "file").read_text() == "x" and all((card.at / "steamapps" / n).is_dir() and not (card.at / "steamapps" / n).is_symlink() for n in ("temp", "downloading"))


def test_another_mount_is_left_alone(proton, monkeypatch, capsys):
    real = proton.mount_of
    monkeypatch.setattr(proton, "mount_of", lambda fd: "other" if "/steamapps" in os.readlink(f"/proc/self/fd/{fd}") else real(fd))
    assert proton.main(["make", str(proton.at)]) == 1 and not os.listdir(proton.at / "steamapps")
    assert proton.main(["join", str(proton.at)]) == 1
    assert "something else is mounted" in capsys.readouterr().err and not [c for c in proton.calls if c[0] == "mount"]


def test_the_number_of_a_mount_is_the_kernels(card):
    root, proc = os.open("/", os.O_RDONLY), os.open("/proc", os.O_RDONLY)
    assert card.mount_of(proc) != card.mount_of(root) and card.mount_of(proc) in [line.split()[0] for line in Path("/proc/self/mountinfo").read_text().splitlines()]


def test_protons_folder_is_made_with_the_persons_rights_and_mounted_by_open_folders(proton):
    assert proton.main(["join", str(proton.at)]) == 0
    source, target = proton.home / ".local/share/Steam/steamapps/compatdata", proton.at / "steamapps/compatdata"
    assert source.is_dir() and target.is_dir()
    assert proton.calls == [("setgroups", []), ("setegid", proton.GID), ("seteuid", proton.UID), ("makedirs", proton.UID), ("seteuid", 0), ("setegid", 0),
                            ("mount", str(source), str(target), None, 0x5000, None)]
    assert proton.main(["join", str(proton.at)]) == 0 and len(proton.calls) == 14     # the next time both folders are there


def test_a_second_join_finds_the_first_ones_mount(proton, monkeypatch):
    (proton.at / "steamapps/compatdata").mkdir(parents=True)
    real = proton.mount_of
    monkeypatch.setattr(proton, "mount_of", lambda fd: "ours" if os.readlink(f"/proc/self/fd/{fd}").endswith("compatdata") else real(fd))
    assert proton.main(["join", str(proton.at)]) == 0 and not proton.calls


def test_a_folder_of_somebody_else_is_not_mounted(proton, monkeypatch, capsys):
    real = os.fstat
    monkeypatch.setattr(proton.os, "fstat", lambda fd: os.stat_result([*real(fd)[:4], proton.UID + 1, *real(fd)[5:]]))
    assert proton.main(["join", str(proton.at)]) == 1
    assert "does not belong to the person" in capsys.readouterr().err and proton.calls[-1] == ("setegid", 0)


def test_part_ends_only_a_mount_on_the_card(proton, monkeypatch):
    assert proton.main(["part", str(proton.at)]) == 0                               # no folder at all
    (proton.at / "steamapps/compatdata").mkdir(parents=True)
    assert proton.main(["part", str(proton.at)]) == 0 and not proton.calls
    real = proton.mount_of
    monkeypatch.setattr(proton, "mount_of", lambda fd: "other" if os.readlink(f"/proc/self/fd/{fd}").endswith("compatdata") else real(fd))
    assert proton.main(["part", str(proton.at)]) == 0
    assert proton.calls == [("umount", str(proton.at / "steamapps/compatdata"), 2)]


def test_a_refusal_of_the_kernel_is_told(proton, monkeypatch, capsys):
    def refuses(*a):
        ctypes.set_errno(1)
        return -1
    monkeypatch.setattr(proton, "libc", type("L", (), {"mount": staticmethod(refuses)}))
    assert proton.main(["join", str(proton.at)]) == 1 and "mount: Operation not permitted" in capsys.readouterr().err


@pytest.mark.parametrize("args", [[], ["make"], ["other", "/"], ["make", "/", "x"]])
def test_other_words_do_nothing(card, args):
    assert card.main(args) == 2


def test_a_mount_point_that_is_a_link_or_gone(card, tmp_path):
    (tmp_path / "link").symlink_to(card.at)
    assert card.main(["make", str(tmp_path / "link")]) == 1 and card.main(["make", str(tmp_path / "gone")]) == 1 and not os.listdir(card.at)


@pytest.fixture
def base(tmp_path):
    (tmp_path / cb.SCRIPT).parent.mkdir(parents=True)
    (tmp_path / cb.SCRIPT).write_text(SCRIPT)
    return tmp_path


def test_the_build_puts_the_program_in_the_place_of_the_lines(base):
    assert cb.main(base) is None
    text = (base / cb.SCRIPT).read_text()
    assert re.findall(r"tgos-card-folders (\w+) \"\$\{mount_point\}\" \|\| true\n", text) == ["make", "join", "part"]
    assert not re.search(r"\b(mkdir|chown|chattr|umount|btrfs subvolume|rm -rf)\b", text) and "DECK_HOME" not in text
    assert subprocess.run(["bash", "-n", base / cb.SCRIPT]).returncode == 0
    assert "once" in cb.main(base)                                                  # not twice


@pytest.mark.parametrize("fs, on, want", [("btrfs", "0", "make"), ("btrfs", "1", "make"), ("ext4", "1", ""), ("vfat", "0", ""), ("vfat", "1", "join"), ("exfat", "1", "join"), ("ntfs", "1", "join")])
def test_the_script_calls_it_for_the_same_cards_as_before(base, fs, on, want):
    assert cb.main(base) is None
    text = (base / cb.SCRIPT).read_text().replace("/usr/libexec/tgos/tgos-card-folders", "says")
    out = subprocess.run(["bash", "-euc", f'says() {{ echo "says $*"; return 1; }}; DEVICE=x DECK_UID=1000 DECK_GID=1000 BASE_IMAGE_NAME=kinoite ID_FS_TYPE={fs} mount_point=/m/x\n'
                          f'setpriv() {{ :; }}; findmnt() {{ echo /m/x; }}; STEAMOS_BTRFS_SDCARD_COMPATDATA_BIND_MOUNT={on}\n{text}\ndo_mount; do_unmount'], capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert out.stdout == "says free /m/x\n" + (f"says {want} /m/x\n" if want else "") + "**** Mounted x at /m/x ****\nsays part /m/x\n"


@pytest.mark.parametrize("free, writable, opens", [(1, 1, ""), (0, 1, "chmod 777 /m/x\n"), (0, 0, "")])
def test_the_top_folder_is_opened_to_everybody_only_on_a_free_card(base, free, writable, opens):
    assert cb.main(base) is None
    text = (base / cb.SCRIPT).read_text().replace("/usr/libexec/tgos/tgos-card-folders", "card")
    out = subprocess.run(["bash", "-euc", f'card() {{ [[ $1 != free ]] || return {free}; }}; chmod() {{ echo "chmod $*"; }}; DEVICE=x DECK_UID=1000 DECK_GID=1000 BASE_IMAGE_NAME=kinoite ID_FS_TYPE=ext4 mount_point=/m/x\n'
                          f'setpriv() {{ return {writable}; }}\n{text}\ndo_mount'], capture_output=True, text=True)
    assert out.returncode == 0 and out.stdout == opens + "**** Mounted x at /m/x ****\n", out.stderr


@pytest.mark.parametrize("names, free", [
    ((), True), (("lost+found",), True), ((".Trash-1000", ".directory"), True), (("steamapps/common",), True), (("steamapps/common", "Music"), True), (("steamapps/downloading", "steamapps/temp"), True),
    (("SteamLibrary", "Music"), True), (("steamapps", "libraryfolder.vdf", "steam.dll"), True),
    (("etc",), False), (("usr",), False), (("bin", "home"), False), (("@", "@home"), False), (("@rootfs",), False), (("ostree", "boot"), False), (("vmlinuz-7.3", "grub2", "loader"), False), (("anna",), False), (("Music",), False), (("Music", "steamapps/downloading", "steamapps/temp"), False),
    (("etc", "usr", "steamapps/downloading", "steamapps/temp"), False), (("etc", "usr", "steamapps/common"), False), (("etc", "usr", "SteamLibrary"), False), (("etc", "steamapps/common"), True)],
    ids=lambda x: " ".join(x) if isinstance(x, tuple) else "")
def test_a_card_with_files_of_its_own_stays_as_it_is(card, names, free):
    """Such as the card of a Raspberry Pi, also when an earlier version has made Steam's two folders there. An empty card, and one with Steam's games, get them."""
    for name in names:
        (card.at / name).mkdir(parents=True, exist_ok=True)
    with pytest.raises(SystemExit) as end:
        card.main(["free", str(card.at)])
    assert int(end.value.code) == (not free)
    before = sorted(str(f) for f in card.at.rglob("*"))
    assert card.main(["make", str(card.at)]) == 0
    assert free or sorted(str(f) for f in card.at.rglob("*")) == before
    assert not free or {"downloading", "temp"} <= set(os.listdir(card.at / "steamapps"))


def test_a_link_in_the_place_of_steams_folder_makes_no_card_free(card, tmp_path):
    (tmp_path / "home/common").mkdir(parents=True)
    (card.at / "steamapps").symlink_to(tmp_path / "home")
    assert card.main(["free", str(card.at)]) == 1


def test_a_card_that_is_gone_is_not_free(card):
    assert card.main(["free", str(card.at / "gone")]) == 1


@pytest.mark.parametrize("old, new", [('test -w "${mount_point}"; then', 'test -w "${mount_point}" -a 1; then'), ('chmod 777 "${mount_point}" || true\n', 'chmod 777 "${mount_point}" || true\n        chmod 755 x\n')])
def test_the_build_stops_when_the_card_is_opened_in_another_way(base, old, new):
    (base / cb.SCRIPT).write_text(SCRIPT.replace(old, new))
    assert "does not open the top folder" in cb.main(base) and (base / cb.SCRIPT).read_text() == SCRIPT.replace(old, new)


@pytest.mark.parametrize("old, new", [("        # Workaround for for Steam", "        # Something for Steam"), ("if mountpoint -q", "if ismount -q"), ("    #### SteamOS Btrfs End ####\n\n", "\n")])
def test_the_build_stops_when_the_lines_are_others(base, old, new):
    assert SCRIPT.count(old) == 1
    (base / cb.SCRIPT).write_text(SCRIPT.replace(old, new))
    assert "does not have its lines" in cb.main(base) and (base / cb.SCRIPT).read_text() == SCRIPT.replace(old, new)


@pytest.mark.parametrize("line", ['chown 1000 "${mount_point}"/x', 'chown 1000 "${mount_point}/x"', 'mkdir -p $mount_point/x', 'chown 1000 "${DECK_HOME}"/x'])
def test_the_build_stops_when_root_still_names_something_on_the_card(base, line):
    (base / cb.SCRIPT).write_text(SCRIPT.replace('    echo "**** Mounted', f'    {line}\n    echo "**** Mounted'))
    assert line in cb.main(base) and line in (base / cb.SCRIPT).read_text() and "tgos-card-folders" not in (base / cb.SCRIPT).read_text()


def test_the_image_has_both():
    assert BUILD.count('python3 "$CTX/image/build/card-folders.py"\n') == 1 and BUILD.index("card-wait.py") < BUILD.index("card-folders.py")
    assert "bash -n /usr/libexec/hwsupport/steamos-automount.sh; python3 -I -c 'import ast" in BUILD
    assert os.access(PROGRAM, os.X_OK)


def test_the_rule_for_misread_sandisk_cards_names_a_program_that_is_there(tmp_path):
    lines = BUILD[BUILD.index("rescan_rule=/usr"):].splitlines()[:2]
    rule, program = tmp_path / "usr/lib/udev/rules.d/99-sdcard-rescan.rules", tmp_path / "usr/libexec/hwsupport/sdcard-rescan.sh"
    rule.parent.mkdir(parents=True)
    program.parent.mkdir(parents=True)
    text = 'ACTION=="add", SUBSYSTEM=="mmc", ENV{MMC_NAME}=="SD032", RUN+="/bin/systemd-run --no-block --collect /usr/lib/hwsupport/sdcard-rescan.sh %k"\n'
    script = "set -eu\n" + "\n".join(lines).replace("rule=/usr", f"rule={tmp_path}/usr").replace("-x /usr", f"-x {tmp_path}/usr")
    rule.write_text(text)
    subprocess.run(["bash", "-c", script], check=True)
    assert rule.read_text() == text                                                 # without the program nothing changes
    program.touch(0o755)
    for _ in range(2):
        subprocess.run(["bash", "-c", script], check=True)
        assert rule.read_text() == text.replace("/usr/lib/hwsupport", "/usr/libexec/hwsupport")
