"""An SD card, and a disk named "steamgames", waits until the PC is unlocked (KI-318, D-271), and a built-in disk is left alone, with no ntfsfix on any (KI-505, D-440), but for one with games that is
there at the start (D-443): the program that waits, and the build's step that changes the base's scripts."""
import hashlib
import importlib.util
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
WAITS, OPEN = REPO / "image/files/usr/libexec/tgos/tgos-wait-for-unlock", REPO / "image/files/usr/libexec/tgos/tgos-screen-open"
spec = importlib.util.spec_from_file_location("card_wait", REPO / "image/build/card-wait.py")
cw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cw)
RULES = "usr/lib/udev/rules.d/"

# The base's block-device-event.sh (45.20261221), without its comments and what comes after
EVENT = '''#!/usr/bin/bash
set -euo pipefail
. /usr/libexec/hwsupport/common-functions
do_add()
{
    detected_us=$(make_dbus_udisks_call get-property data t "${drive}" Drive TimeMediaDetected)
    if (( detected_us / 1000000 + 30 < current_time )); then
        exit 0
    fi

    /usr/libexec/hwsupport/steamos-automount.sh add "${DEVBASE}"
}
do_remove()
{
    /usr/libexec/hwsupport/steamos-automount.sh remove "${DEVBASE}"
}
'''
# The parts of its steamos-automount.sh that repair a disk, tell Steam about errors, and mount it
MOUNTS = '''#!/usr/bin/bash
# steamos-automount.sh add NAME
    OPTS=
    ret=0
    if [[ "${ID_FS_TYPE}" == "ntfs" ]]; then
        ntfsfix "${DEVICE}" || ret=$?
    else
        fsck."${ID_FS_TYPE}" -y "${DEVICE}" || ret=$?
    fi
    if (( ret != 0 && ret != 1 )); then
        send_steam_url "system/devicemountresult" "${DEVBASE}/${FSCK_ERROR}"
        OPTS+=",ro"
    else
        OPTS+=",rw"
    fi
    mount_point=$(make_dbus_udisks_call call 'data[0]' s         \\
                                 fstype s "$FSTYPE"              \\
                                 options s "$OPTS")
    echo "mounted$OPTS after $ret"
'''
WAITING = "/dev/mmcblk0p1 is mounted when somebody has logged in or unlocked the screen\n"


@pytest.fixture
def pc(tmp_path):
    """The program with a loginctl and a pgrep of our own and a folder in the place of /dev. The file `state` says what loginctl answers, `locks` with which exit code pgrep ends."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "dev").mkdir()
    (tmp_path / "dev/mmcblk0p1").touch()
    for disk, kind in (("mmcblk0", "SD"), ("mmcblk1", "MMC"), ("mmcblk2", "SDcombo"), ("mmcblk3", ""), ("mmcblk10", "SD"), ("mmcblk11", "MMC"), ("mmcblk12", "NEW")):
        (tmp_path / f"class/block/{disk}/device").mkdir(parents=True)
        (tmp_path / f"class/block/{disk}/device/type").write_text(kind and kind + "\n")
    for disk, at in (("sda1", "ata1/host0/target0:0:0/0:0:0:0"), ("sdb1", "usb2/2-1/2-1:1.0/host6/target6:0:0/6:0:0:0"),
                     ("sdc1", "usb12/12-4/12-4.1/12-4.1:1.0/host7/target7:0:0/7:0:0:0"), ("sdd1", "usb4_port1/ata2/host1/target1:0:0/1:0:0:0")):
        (tmp_path / "devices/pci0000:00/0000:00:1f.2" / at / f"block/{disk[:3]}" / disk).mkdir(parents=True)
        (tmp_path / "class/block" / disk).symlink_to(tmp_path / "devices/pci0000:00/0000:00:1f.2" / at / f"block/{disk[:3]}" / disk)
    (tmp_path / "bin/loginctl").write_text(f'''#!/bin/bash
[[ $(head -1 {tmp_path}/state) == hangs ]] && exec sleep 60
[[ -s {tmp_path}/state ]] || exit 1
case "$*" in
  "show-seat seat0 -p ActiveSession --value") head -1 {tmp_path}/state;;
  "show-session 7 -p Class -p State -p LockedHint -p User") [[ $(sed -n 2p {tmp_path}/state) == hangs ]] && exec sleep 60; tail -n +2 {tmp_path}/state;;
  *) echo "asked: $*" >&2; exit 2;;
esac
''')
    (tmp_path / "bin/id").write_text('#!/bin/bash\n[[ "$*" == "-nu 1000" ]] && echo player\n')
    (tmp_path / "bin/pgrep").write_text(f'''#!/bin/bash
[[ "$*" == "-u 100"[01]" -x kscreenlocker_g" ]] || exit 2
[[ $(< {tmp_path}/locks) == hangs ]] && exec sleep 60
exit $(< {tmp_path}/locks)
''')
    (tmp_path / "bin/lsblk").write_text(f'''#!/bin/bash
case "$*" in
  "-dnro FSTYPE /dev/"*) cat {tmp_path}/kind;;
  "-nro FSTYPE") cat {tmp_path}/kinds;;
  *) echo "asked: $*" >&2; exit 2;;
esac
''')
    (tmp_path / "bin/systemctl").write_text(f'#!/bin/bash\n[[ "$*" == is-system-running ]] || exit 2\ncat {tmp_path}/pc; exit 1\n')
    (tmp_path / "bin/findmnt").write_text(f'#!/bin/bash\n[[ "$1 $2" == "-rno TARGET" && $# == 3 && -s {tmp_path}/mounted ]] && cat {tmp_path}/mounted\n')
    for name, what in (("kind", "ntfs\n"), ("kinds", "\nvfat\next4\nswap\n"), ("pc", "running\n"), ("mounted", "")):
        (tmp_path / name).write_text(what)
    for name in ("loginctl", "pgrep", "id", "lsblk", "systemctl", "findmnt"):
        (tmp_path / "bin" / name).chmod(0o755)
    for program, changes in ((OPEN, ((r"\btimeout 10 ", "timeout 0.3 ", 3),)),
                             (WAITS, (("/sys/class/block/", f"{tmp_path}/class/block/", 2), (r"-b /dev/\$name", f"-e {tmp_path}/dev/$name", 1), (r'-N1 "/dev/', f'-N1 "{tmp_path}/dev/', 1), (r"^  sleep 2$", "  sleep 0.05", 1), ("/usr/libexec/tgos/tgos-screen-open", f"bash {tmp_path}/tgos-screen-open", 1)))):
        text = program.read_text()
        for old, new, times in changes:
            text, n = re.subn(old, new, text, flags=re.M)
            assert n == times, old
        (tmp_path / program.name).write_text(text)

    def says(state: str, locks="1"):
        for name, what in (("locks", locks), ("state", state)):
            (tmp_path / "new").write_text(what)
            (tmp_path / "new").rename(tmp_path / name)

    def start(state: str, locks="1", name="mmcblk0p1"):
        says(state, locks)
        (tmp_path / "dev" / name).touch()
        return subprocess.Popen(["bash", tmp_path / WAITS.name, name], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, env={**os.environ, "PATH": f"{tmp_path}/bin:{os.environ['PATH']}"})
    start.folder, start.says = tmp_path, says
    return start


def session(kind="user", locked="no", state="active", user=1000):
    return f"7\nLockedHint={locked}\nUser={user}\nClass={kind}\nState={state}\n"      # loginctl prints them in an order of its own


@pytest.mark.parametrize("kind", ["user", "user-light", "user-early", "user-early-light"])
def test_with_the_screen_open_nothing_waits(pc, kind):
    p = pc(session(kind))
    assert p.wait(10) == 0 and p.stdout.read() == ""


@pytest.mark.parametrize("state, locks", [
    (session(locked="yes"), "1"), (session("greeter"), "1"), (session("user-incomplete"), "1"), (session("lock-screen"), "1"), (session("manager"), "1"), (session("superuser"), "1"),
    (session(state="online"), "1"), (session(state="closing"), "1"), ("\n", "1"), ("", "1"), ("7\n", "1"), ("7\nClass=user\n", "1"), (session() + "X=1\n", "1"), ("7\nA=1\n" + session()[2:], "1"),
    ("hangs\n", "1"), ("7\nhangs\n", "1"), (session(), "0"), (session(), "2"), (session(), "hangs")],
    ids=["locked", "login screen", "half a login", "a lock screen", "no person", "an unknown class", "another session is in front", "the session is ending", "nobody at the screen", "loginctl fails",
         "no answer about the session", "half an answer", "more than was asked", "something in front of the answer", "no answer in time", "no answer about the session in time",
         "logind forgot that the screen is locked", "pgrep fails", "pgrep doesn't end"])
def test_it_waits_until_the_screen_is_open(pc, state, locks):
    p = pc(state, locks)
    time.sleep(1)
    assert p.poll() is None
    pc.says(session())
    assert p.wait(10) == 0
    assert p.stdout.read() == WAITING                                             # once, however long it waits


def test_it_ends_when_the_disk_goes(pc):
    p = pc(session(locked="yes"))
    time.sleep(0.4)
    assert p.poll() is None
    (pc.folder / "dev/mmcblk0p1").unlink()
    assert p.wait(10) == 1 and p.stdout.read() == WAITING + "/dev/mmcblk0p1 is gone\n"


@pytest.mark.parametrize("name", ["mmcblk0", "mmcblk0p12", "mmcblk2p1", "mmcblk10p1", "sdb1", "sdc1"])
def test_a_disk_that_a_person_can_take_out_goes_on(pc, name):
    p = pc(session(), name=name)
    assert p.wait(10) == 0 and p.stdout.read() == ""


@pytest.mark.parametrize("name", ["mmcblk1p3", "mmcblk1", "mmcblk11p10", "mmcblk3p1", "mmcblk12p1", "mmcblk9p1", "sda1", "sdd1", "sdz1"], ids=["eMMC", "a whole eMMC disk", "eMMC with a higher number", "no kind", "another kind", "no such card", "SATA", "SATA behind USB4", "no such disk"])
@pytest.mark.parametrize("locked", ["no", "yes"])
def test_a_disk_that_is_built_in_is_left_alone(pc, name, locked):
    """Windows on an eMMC disk was `repaired` at each start (KI-505): neither with the screen open nor after a wait does the base's script go on."""
    p = pc(session(locked=locked), name=name)
    assert p.wait(10) == 1 and p.stdout.read() == f"/dev/{name} is not an SD card or a USB disk, so it is neither repaired nor mounted by itself\n"


@pytest.mark.parametrize("name", ["sda1", "sdd1"], ids=["SATA", "SATA behind USB4"])
@pytest.mark.parametrize("kind", ["ext4", "btrfs"])
def test_a_built_in_disk_with_games_is_mounted_as_before(pc, name, kind):
    """Its place is in Steam's list: at the start it goes on at once, before the base's service for built-in drives. One that comes later waits like a USB disk."""
    (pc.folder / "kind").write_text(kind + "\n")
    for now in ("starting", "initializing"):
        (pc.folder / "pc").write_text(now + "\n")
        p = pc("\n", name=name)
        assert p.wait(10) == 0 and p.stdout.read() == ""
    (pc.folder / "pc").write_text("degraded\n")
    p = pc(session(locked="yes"), name=name)
    time.sleep(0.6)
    assert p.poll() is None
    pc.says(session())
    assert p.wait(10) == 0 and p.stdout.read() == WAITING.replace("mmcblk0p1", name)


def ext4(state=1, journal=0x42) -> bytes:
    """What the wait reads of an ext4: whether it was closed properly, and whether its journal has to be played back (bit 4)."""
    disk = bytearray(4096)
    disk[1024 + 0x3A], disk[1024 + 0x60] = state, journal
    return bytes(disk)


@pytest.mark.parametrize("name", ["sda1", "sdb1", "mmcblk0p1"], ids=["built in", "USB", "SD card"])
@pytest.mark.parametrize("kind, disk, opens", [("ext4", ext4(), True), ("ext4", ext4(journal=0x46), False), ("ext4", ext4(state=0), False), ("ext4", b"", False), ("btrfs", ext4(), False), ("exfat", ext4(), False)],
                         ids=["ext4 that was closed", "ext4 with a journal, open", "ext4 without a journal, open", "ext4 that can't be read", "btrfs", "exFAT"])
def test_beside_a_hibernated_linux_only_what_it_has_closed_is_mounted(pc, name, kind, disk, opens):
    """It still has the disk open and writes into it when it wakes up. The service for the other built-in drives has the same rule (tests/test_built_in_drives.py)."""
    if name == "sda1" and kind == "exfat":
        name = "sdc1"                                                               # built in it is left alone in any case
    (pc.folder / "kind").write_text(kind + "\n")
    (pc.folder / "pc").write_text("starting\n")
    (pc.folder / "dev" / name).write_bytes(disk)
    for sleeps in (True, False):
        (pc.folder / "kinds").write_text("ext4\nswsuspend\n" if sleeps else "ext4\nswap\n")
        p = pc(session(), name=name)
        said = p.communicate(timeout=10)[0]
        assert (p.returncode, said) == ((0, "") if opens or not sleeps else (1, f"/dev/{name} is neither repaired nor mounted: another Linux on this PC is hibernated and may still use it. Start that Linux and shut it down.\n"))


def test_an_emmc_disk_with_ext4_is_still_left_alone(pc):
    (pc.folder / "kind").write_text("ext4\n")
    assert pc(session(), name="mmcblk1p3").wait(10) == 1


def test_a_disk_that_somebody_has_opened_meanwhile_is_left_as_it_is(pc):
    p = pc(session(locked="yes"))
    time.sleep(0.6)
    (pc.folder / "mounted").write_text("/run/media/player/CARD\n")
    pc.says(session())
    assert p.wait(10) == 1 and p.stdout.read() == WAITING + "/dev/mmcblk0p1 is mounted there already: /run/media/player/CARD\n"


@pytest.mark.parametrize("where", ["/run/media/system/CARD", "/mnt/card", "/run/media/player/CARD"])
def test_a_mount_that_is_not_another_persons_ends_the_wait(pc, where):
    (pc.folder / "mounted").write_text(where + "\n")
    p = pc(session())
    assert p.wait(10) == 1 and p.stdout.read() == f"/dev/mmcblk0p1 is mounted there already: {where}\n"


def test_a_card_that_another_person_has_opened_waits_for_the_first_account(pc):
    """The base starts this once for each card. When it ended here, the first account's games on the card stayed away until the card was taken out."""
    (pc.folder / "mounted").write_text("/run/media/guest/CARD\n")
    p = pc(session(user=1001))
    time.sleep(0.6)
    assert p.poll() is None
    pc.says(session())                                                              # the first account is there, and the card is still open for the other
    time.sleep(0.4)
    assert p.poll() is None
    (pc.folder / "mounted").write_text("")
    assert p.wait(10) == 0 and "is open for another person" in p.stdout.read()


def test_a_card_waits_while_the_pc_starts(pc):
    """In that state only a drive with ext4 or btrfs goes on at once."""
    (pc.folder / "pc").write_text("starting\n")
    for name in ("mmcblk0p1", "sdb1"):
        p = pc("\n", name=name)
        time.sleep(0.6)
        assert p.poll() is None
        pc.says(session())
        assert p.wait(10) == 0


def test_for_another_person_the_card_stays_closed_until_the_first_one_comes(pc):
    """The base mounts it for the first account, and then nobody else could read it. It starts this once for each disk, so the end of this would keep the first person's games away until the next start."""
    p = pc(session(user=1001))
    said = [p.stdout.readline()]                                                    # it has seen this person, however busy the machine is
    pc.says(session("greeter"))
    said.append(p.stdout.readline())
    pc.says(session(user=1001))
    time.sleep(0.4)
    assert p.poll() is None
    pc.says(session())
    assert p.wait(10) == 0 and p.stdout.read() == ""                                # each once
    assert "only for the first account" in said[0] and said[1] == WAITING


@pytest.mark.parametrize("state, says", [(session(user=1001), "1001\n"), (session(locked="yes"), ""), (session("greeter"), "")])
def test_the_screen_says_who_is_there_only_when_it_is_open(pc, state, says):
    pc.says(state)
    ask = lambda *words: subprocess.run(["bash", pc.folder / OPEN.name, *words], capture_output=True, text=True, env={**os.environ, "PATH": f"{pc.folder}/bin:{os.environ['PATH']}"})
    assert (ask("user").returncode, ask("user").stdout, ask().stdout) == (int(not says), says, "")


def test_without_a_name_it_says_so():
    assert subprocess.run(["bash", WAITS], capture_output=True).returncode not in (0, None)


@pytest.fixture
def base(tmp_path, monkeypatch):
    put(tmp_path, cw.EVENT, EVENT)
    put(tmp_path, cw.MOUNTS, MOUNTS)
    put(tmp_path, "usr/libexec/hwsupport/common-functions", "create_lock_file() { :; }\n")
    put(tmp_path, "etc/default/steamos-btrfs", 'STEAMOS_BTRFS_SDCARD_NTFS_MOUNT_OPTS="rw"\n')
    for name in cw.AS_READ:
        if name.endswith(".rules"):
            put(tmp_path, name, 'ACTION=="add", RUN+="/usr/bin/systemd-run --no-block --collect /usr/libexec/hwsupport/block-device-event.sh add %k"\n')
    put(tmp_path, RULES + "99-systemd.rules", 'SUBSYSTEM=="module", KERNEL=="fuse", TAG+="systemd", ENV{SYSTEMD_WANTS}+="sys-fs-fuse-connections.mount"\n')
    put(tmp_path, RULES + "60-persistent-storage.rules", '# RUN: mount nothing here\nENV{ID_FS_USAGE}=="filesystem", SYMLINK+="disk/by-uuid/$env{ID_FS_UUID_ENC}"\n')
    monkeypatch.setattr(cw, "AS_READ", {name: hashlib.sha256((tmp_path / name).read_bytes()).hexdigest() for name in cw.AS_READ})
    return tmp_path


def put(root, name, text):
    (root / name).parent.mkdir(parents=True, exist_ok=True)
    (root / name).write_text(text)


def test_the_build_puts_the_wait_between_the_check_and_the_mount(base):
    assert cw.main(base) is None
    lines = (base / cw.EVENT).read_text().splitlines()
    at = lines.index('    /usr/libexec/tgos/tgos-wait-for-unlock "$DEVBASE" || exit 0')
    assert lines[at + 1] == '    /usr/libexec/hwsupport/steamos-automount.sh add "${DEVBASE}"' and lines[:at] + lines[at + 1:] == EVENT.splitlines()
    assert subprocess.run(["bash", "-n", base / cw.EVENT]).returncode == 0
    assert "has changed" in cw.main(base)                                          # not twice


def mounts(base: Path, kind: str, look: int = 0, mount: int = 0, steam: int = 0, disk: str = "x", mended: int = 0, locked: int = 0, tells: int = 0, journal: int = 0, unplayable: int = 0) -> tuple[int, list[str]]:
    """What the changed script does with a disk of this KIND, when the look at it, the mount and the message to Steam end like this. DISK is its name, MENDED the end of `fsck.ext4 -p`, JOURNAL that of the same
    program when it only plays the journal back, UNPLAYABLE that of the look at the journal before, LOCKED the switch of the card, TELLS the end of the notice."""
    tools = base / "tools"
    tools.mkdir(exist_ok=True)
    for name in ("ntfsfix", "fsck.ext4", "fsck.f2fs", "fsck.vfat", "fsck.btrfs", "tgos-card-check"):
        (tools / name).write_text(f'#!/bin/bash\necho "{name} $*"\n[[ $1 != -y ]] || exit 3\n[[ $1 != look || $2 != journal ]] || exit {unplayable}\n[[ $1 != look ]] || exit {look}\n[[ $* != "-p -E journal_only "* ]] || exit {journal}\n[[ $1 != -p ]] || exit {mended}\n[[ $1 != open && $1 != closed ]] || exit {tells}\n')
        (tools / name).chmod(0o755)
    (tools / "blockdev").write_text(f"#!/bin/bash\n[[ $* != '--getro /dev/{disk}' ]] || echo {locked}\n")
    (tools / "blockdev").chmod(0o755)
    script = (base / cw.MOUNTS).read_text().replace("/usr/libexec/tgos/", "")
    r = subprocess.run(["bash", "-euo", "pipefail", "-c", f'send_steam_url() {{ echo "Steam: $*"; return {steam}; }}; make_dbus_udisks_call() {{ (({mount} == 0)) || exit 1; echo /m; }}\n' + script], capture_output=True, text=True,
                       env={"PATH": f"{tools}:{os.environ['PATH']}", "ID_FS_TYPE": kind, "ID_FS_LABEL": "A B", "DEVICE": f"/dev/{disk}", "DEVBASE": disk, "FSCK_ERROR": "1", "FSTYPE": kind})
    assert not r.stderr
    return r.returncode, r.stdout.splitlines()


def test_no_ntfsfix_is_left_and_other_disks_are_still_checked(base):
    assert cw.main(base) is None
    text = (base / cw.MOUNTS).read_text()
    for old, new in [(cw.REPAIR, cw.NO_REPAIR), *cw.TELLS]:
        assert MOUNTS.count(old) == 1
        text = text.replace(new, old)
    assert text == MOUNTS and "ntfsfix \"" not in (base / cw.MOUNTS).read_text()                                    # nothing else has changed
    assert mounts(base, "ntfs") == (0, ["mounted,rw after 0"]) and mounts(base, "ext4") == (0, ["fsck.ext4 -y /dev/x", "Steam: system/devicemountresult x/1", "mounted,ro after 3"])


CARD = "mmcblk0p1"
FIRST, JOURNAL, LOOKED, MENDED, TOLD = f"tgos-card-check look journal /dev/{CARD}", f"fsck.ext4 -p -E journal_only /dev/{CARD}", f"tgos-card-check look ext4 /dev/{CARD}", f"fsck.ext4 -p /dev/{CARD}", f"Steam: system/devicemountresult {CARD}/1"


def test_no_file_on_an_sd_card_with_ext4_is_deleted_without_a_question(base):
    """`fsck.ext4 -p` ends with 4 where -y would delete. A disk named steamgames (sda1) and f2fs are checked as in the base."""
    assert cw.main(base) is None
    for played in (0, 1):
        for fine in (0, 1):
            assert mounts(base, "ext4", disk=CARD, journal=played, mended=fine) == (0, [FIRST, JOURNAL, LOOKED, MENDED, f"mounted,rw after {fine}"])
    for left in (4, 5, 12):
        assert mounts(base, "ext4", disk=CARD, mended=left) == (0, [FIRST, JOURNAL, LOOKED, MENDED, TOLD, "tgos-card-check open 7 A B", f"mounted,ro after {left}"])
        assert mounts(base, "ext4", disk=CARD, mended=left, mount=1) == (1, [FIRST, JOURNAL, LOOKED, MENDED, TOLD, f"tgos-card-check closed 7 A B /dev/{CARD}"])
        assert mounts(base, "ext4", disk=CARD, journal=left) == (0, [FIRST, JOURNAL, TOLD, "tgos-card-check open 7 A B", f"mounted,ro after {left}"])
    assert mounts(base, "ext4", disk="sda1")[1][0] == "fsck.ext4 -y /dev/sda1" and mounts(base, "f2fs", disk=CARD)[1][0] == f"fsck.f2fs -y /dev/{CARD}"


@pytest.mark.parametrize("found", [5, 7])
def test_an_sd_card_with_ext4_is_not_repaired_when_the_look_finds_a_file_that_would_go(base, found):
    """`fsck.ext4 -p` deletes the name of a file whose entry reads as empty and ends with 1. The look comes between the journal and the repair; after one that did not come to its end there is no repair either."""
    assert cw.main(base) is None
    assert mounts(base, "ext4", disk=CARD, look=found) == (0, [FIRST, JOURNAL, LOOKED, TOLD, f"tgos-card-check open {found} A B", "mounted,ro after 4"])
    assert mounts(base, "ext4", disk=CARD, look=found, mount=1) == (1, [FIRST, JOURNAL, LOOKED, TOLD, f"tgos-card-check closed {found} A B /dev/{CARD}"])


def test_a_damaged_journal_is_not_thrown_away(base):
    """`fsck.ext4 -p -E journal_only` clears it, with what was saved last in it, and goes on with the whole repair. So nothing runs after the first look then. The kernel refuses such a card, unless it is told to
    leave the journal alone; udisks lets `noload` pass."""
    assert cw.main(base) is None
    assert mounts(base, "ext4", disk=CARD, unplayable=7) == (0, [FIRST, TOLD, "tgos-card-check open 7 A B", "mounted,noload,ro after 4"])
    assert mounts(base, "ext4", disk=CARD, unplayable=7, mount=1) == (1, [FIRST, TOLD, f"tgos-card-check closed 7 A B /dev/{CARD}"])


def test_an_sd_card_with_ext4_that_cannot_be_written_to_is_not_called_damaged(base):
    """With its lock switch on the journal can't be played back, and a look would then find errors that are none."""
    assert cw.main(base) is None
    assert mounts(base, "ext4", disk=CARD, journal=8, look=7) == (0, [FIRST, JOURNAL, TOLD, "mounted,ro after 8"])


@pytest.mark.parametrize("disk", ["mmcblk0", "mmcblk1p1", "mmcblk2p3", "mmcblk10p2"])
def test_an_sd_card_with_ext4_is_looked_at_in_every_slot(base, disk):
    assert cw.main(base) is None
    assert mounts(base, "ext4", disk=disk)[1][:4] == [f"tgos-card-check look journal /dev/{disk}", f"fsck.ext4 -p -E journal_only /dev/{disk}", f"tgos-card-check look ext4 /dev/{disk}", f"fsck.ext4 -p /dev/{disk}"]


@pytest.mark.parametrize("kind", ["exfat", "vfat", "ntfs"])
def test_a_card_with_its_lock_switch_on_is_opened_read_only(base, kind):
    """`fsck.exfat -n` finds nothing on it, and the kernel refuses to open it for writing: the card was not there at all."""
    assert cw.main(base) is None
    assert mounts(base, kind, locked=1)[1][-1] == "mounted,rw,ro after 0" and mounts(base, kind, look=4, locked=1)[1][-1].startswith("mounted,r")


@pytest.mark.parametrize("kind", ["vfat", "exfat"])
@pytest.mark.parametrize("found", [4, 5, 127])
def test_a_card_with_errors_is_mounted_read_only_and_the_notice_says_what_became_of_it(base, kind, found):
    """The notice comes after the mount: "You can read it" would be wrong for a card that the kernel refuses. When Steam does not listen, the card is mounted all the same."""
    assert cw.main(base) is None
    looked, told = [f"tgos-card-check look {kind} /dev/x"], "Steam: system/devicemountresult x/1"
    assert mounts(base, kind) == (0, [*looked, "mounted,rw after 0"])
    for steam in (0, 1):
        assert mounts(base, kind, look=found, steam=steam) == (0, [*looked, told, f"tgos-card-check open {found} A B", "mounted,ro after 4"])
        assert mounts(base, kind, look=found, mount=1, steam=steam) == (1, [*looked, told, f"tgos-card-check closed {found} A B /dev/x"])
    assert mounts(base, kind, mount=1) == (1, [*looked, f"tgos-card-check closed {kind} A B /dev/x"])               # no errors were found: it says only that the card can't be opened


@pytest.mark.parametrize("kind", ["exfat", "vfat"])
def test_a_notice_that_nobody_takes_changes_nothing(base, kind):
    """Nobody may be logged in anymore. The script would end there, and Steam would not hear of the card."""
    assert cw.main(base) is None
    assert mounts(base, kind, look=4, tells=1) == mounts(base, kind, look=4) and mounts(base, kind, look=4, mount=1, tells=1) == mounts(base, kind, look=4, mount=1)


def test_a_card_with_ntfs_that_does_not_open_is_told_of(base):
    """One that was pulled out during a copy can have two first entries that differ. ntfsfix made it open again, but nobody may run that by itself (KI-505), so the notice says who can repair it."""
    assert cw.main(base) is None
    assert mounts(base, "ntfs", mount=1) == (1, ["tgos-card-check closed ntfs A B /dev/x"])
    for kind in ("btrfs", "ext4", "f2fs"):
        assert mounts(base, kind, mount=1)[1][-1] == f"tgos-card-check closed {kind} A B /dev/x"


@pytest.mark.parametrize("old, new", [('send_steam_url "system', 'send_steam "system'), ('options s "$OPTS")', 'options s "$OPTIONS")')])
def test_the_build_stops_when_the_mount_is_another(base, monkeypatch, old, new):
    put(base, cw.MOUNTS, changed := MOUNTS.replace(old, new))
    monkeypatch.setitem(cw.AS_READ, cw.MOUNTS, hashlib.sha256((base / cw.MOUNTS).read_bytes()).hexdigest())
    assert "does not have this line once" in cw.main(base) and (base / cw.EVENT).read_text() == EVENT and (base / cw.MOUNTS).read_text() == changed


@pytest.mark.parametrize("line", ["", "        ntfsfix \"${DEVICE}\" || ret=$?\n" * 2, "        ntfsfix -d \"${DEVICE}\" || ret=$?\n", cw.REPAIR + "        ntfsfix -d \"${DEVICE}\"\n"], ids=["none", "two", "another", "one more"])
def test_the_build_stops_when_ntfsfix_is_started_in_another_way(base, monkeypatch, line):
    put(base, cw.MOUNTS, MOUNTS.replace(cw.REPAIR, line))
    monkeypatch.setitem(cw.AS_READ, cw.MOUNTS, hashlib.sha256((base / cw.MOUNTS).read_bytes()).hexdigest())
    assert "does not start ntfsfix once" in cw.main(base) and (base / cw.EVENT).read_text() == EVENT


@pytest.mark.parametrize("name", list(cw.AS_READ))
def test_the_build_stops_when_a_file_of_the_base_changed_or_is_gone(base, name):
    text = (base / name).read_text()
    (base / name).write_text(text + "# more\n")
    assert f"/{name} has changed" in cw.main(base)
    (base / name).unlink()
    assert f"/{name} is not there" in cw.main(base)
    assert name == cw.EVENT or (base / cw.EVENT).read_text() == EVENT
    assert name == cw.MOUNTS or (base / cw.MOUNTS).read_text() == MOUNTS


@pytest.mark.parametrize("name", ["etc/systemd/system/x@.service", "usr/lib/systemd/system/x@.service", "usr/lib/udev/x.sh", "usr/libexec/x", "usr/bin/x", "usr/share/ublue-os/just/x.just",
                                  "usr/share/applications/x.desktop", "usr/share/dbus-1/system-services/x.service", "usr/share/polkit-1/actions/x.policy", "etc/xdg/autostart/x.desktop"])
@pytest.mark.parametrize("script", [cw.EVENT, cw.MOUNTS])
def test_the_build_stops_when_something_else_starts_one_of_the_scripts(base, name, script):
    put(base, name, f"ExecStart=/{script} add %i\n")
    assert name in cw.main(base) and (base / cw.EVENT).read_text() == EVENT


@pytest.mark.parametrize("name", ["usr/libexec/hwsupport/format-device.sh", "usr/lib/systemd/system/x@.service", "usr/bin/x", "etc/udev/rules.d/99-x.rules"])
@pytest.mark.parametrize("line", ["/usr/bin/ntfsfix /dev/sda1", "mount -t ntfs-3g -o rw,remove_hiberfile /dev/sda1 /mnt"])
def test_the_build_stops_when_something_else_may_harm_a_sleeping_windows(base, name, line):
    """The programs of ntfs-3g themselves are no reason to stop."""
    for program in ("ntfsfix", "lowntfs-3g"):
        put(base, f"usr/bin/{program}", "\x7fELF ntfsfix remove_hiberfile")
    put(base, name, line + "\n")
    assert f"ntfsfix or remove_hiberfile: {name}" in cw.main(base) and (base / cw.MOUNTS).read_text() == MOUNTS
    (base / name).unlink()
    assert cw.main(base) is None


def test_as_a_program_it_ends_with_an_error_when_the_build_has_to_stop(base):
    """The build goes by the exit code."""
    p = subprocess.run([sys.executable, "-I", REPO / "image/build/card-wait.py", base], capture_output=True, text=True)
    assert p.returncode == 1 and "has changed" in p.stderr and not p.stdout and (base / cw.EVENT).read_text() == EVENT


def test_a_link_to_one_of_the_scripts_counts_and_other_links_do_not(base):
    (base / "usr/bin").mkdir(parents=True)
    (base / "usr/bin/x").symlink_to("../lib/udev/rules.d/99-steamos-automount.rules")
    (base / "usr/bin/gone").symlink_to("nowhere")
    assert cw.main(base) is None
    put(base, cw.EVENT, EVENT)
    put(base, cw.MOUNTS, MOUNTS)
    (base / "usr/bin/mount-it").symlink_to("../libexec/hwsupport/steamos-automount.sh")
    assert "usr/bin/mount-it" in cw.main(base)


@pytest.mark.parametrize("rule", ['ACTION=="add", RUN+="/usr/bin/systemd-mount --no-block $devnode"', 'KERNEL=="sd*", RUN{program}+="/usr/bin/udisksctl mount -b $devnode"',
                                  'KERNEL=="sd*", ENV{SYSTEMD_WANTS}+="usb-mount@%k.service"', 'KERNEL=="sd*", RUN+="/usr/bin/systemd-run --no-block \\\n  /usr/bin/mount $devnode /mnt"',
                                  'KERNEL=="sd*", RUN+="/usr/bin/busctl call org.freedesktop.UDisks2 $env{X} org.freedesktop.UDisks2.Filesystem Mount a{sv} 0"',
                                  'KERNEL=="sd*", ENV{SYSTEMD_USER_WANTS}+="usb-mount@%k.service"', 'KERNEL=="sd*", PROGRAM="/usr/bin/mount $devnode /mnt"',
                                  'KERNEL=="sd*", IMPORT{program}="/usr/bin/mount $devnode /mnt"', 'KERNEL=="sd*", ENV{SYSTEMD_WANTS}+="sys-fs-fuse-connections.mount"'])
@pytest.mark.parametrize("folder", ["etc/udev/rules.d/", "usr/lib/udev/rules.d/"])
def test_the_build_stops_when_another_rule_mounts(base, folder, rule):
    put(base, folder + "90-x.rules", rule + "\n")
    assert "another udev rule names a mount" in cw.main(base) and (base / cw.EVENT).read_text() == EVENT


def test_the_image_has_both():
    build = (REPO / "image/build/build.sh").read_text()
    assert build.count('python3 "$CTX/image/build/card-wait.py"\n') == 1
    assert build.index('install -m "$mode" "$CTX/image/files/$f"') < build.index("card-wait.py")
    assert "; type loginctl pgrep gdbus lsblk findmnt blockdev fsck.vfat fsck.exfat od timeout iconv >/dev/null\n" in build and "bash -n /usr/libexec/tgos/tgos-card-check" in build and "bash -n /usr/libexec/tgos/tgos-screen-open" in build


# what the base's logind says it has (262.2, --bus-introspect), without the lines that nobody asks for; and KDE's library (6.8.4), whose text is Qt's, with two bytes for each letter
LOGIND = '''  <property name="ActiveSession" type="(so)" access="read">
  <property name="User" type="(uo)" access="read">
  <property name="Class" type="s" access="read">
  <property name="State" type="s" access="read">
  <property name="LockedHint" type="b" access="read">
  <method name="SetLockedHint">
'''
KDE = b"\x7fELF\0KSldApp\0" + "../libexec/kscreenlocker_greet\0/usr/libexec/kscreenlocker_greet\0SetLockedHint\0".encode("utf-16-le")


def names_step(tmp_path, logind=LOGIND, kde=KDE, greeter="kscreenlocker_greet"):
    """The build's look at the names that tgos-screen-open depends on, on files of our own."""
    step = re.search(r"^logind=\$\(.*?^\[\[ -x /usr/libexec/kscreenlocker_greet [^\n]*$", (REPO / "image/build/build.sh").read_text(), re.M | re.S)[0]
    for folder in ("usr/lib/systemd", "usr/lib64", "usr/libexec"):
        (tmp_path / folder).mkdir(parents=True)
    (tmp_path / "usr/lib64/libKScreenLocker.so.6.8.4").write_bytes(kde)
    (tmp_path / "usr/lib64/libKScreenLocker.so.6").symlink_to("libKScreenLocker.so.6.8.4")
    (tmp_path / "said").write_text(logind)
    for program, text in ((tmp_path / "usr/lib/systemd/systemd-logind", f"[[ $* == --bus-introspect=/org/freedesktop/login1/@(seat|session) ]] && cat {tmp_path}/said"), (tmp_path / "usr/libexec" / greeter, "")):
        program.write_text(f"#!/bin/bash\n{text}\n")
        program.chmod(0o755)
    for old, new, times in (("/usr/lib/systemd/", f"{tmp_path}/usr/lib/systemd/", 1), ("/usr/lib64/", f"{tmp_path}/usr/lib64/", 1), ("-x /usr/libexec/", f"-x {tmp_path}/usr/libexec/", 1)):
        assert step.count(old) == times
        step = step.replace(old, new)
    return subprocess.run(["bash", "-euo", "pipefail", "-c", step], capture_output=True, text=True, timeout=30)


def test_the_build_goes_on_with_the_names_of_the_base(tmp_path):
    done = names_step(tmp_path)
    assert (done.returncode, done.stderr) == (0, "")


@pytest.mark.parametrize("change, says", [
    ({"logind": LOGIND.replace('"LockedHint"', '"Locked"')}, 'no property name="LockedHint"'),                    # the word is still there, as the end of SetLockedHint
    ({"logind": LOGIND.replace('"SetLockedHint"', '"SetLocked"')}, 'no method name="SetLockedHint"'),
    ({"logind": LOGIND.replace('"Class"', '"Kind"')}, 'no property name="Class"'),
    ({"logind": ""}, 'no property name="ActiveSession"'),
    ({"kde": KDE.replace("SetLockedHint".encode("utf-16-le"), "SetLocked".encode("utf-16-le"))}, "no longer has SetLockedHint"),
    ({"kde": KDE.replace("_greet".encode("utf-16-le"), b"")}, "no longer has /usr/libexec/kscreenlocker_greet"),
    ({"kde": b""}, "no longer has SetLockedHint"),
    ({"greeter": "kscreenlocker"}, "is no longer /usr/libexec/kscreenlocker_greet")],
    ids=["LockedHint", "SetLockedHint", "Class", "nothing from logind", "KDE sends no hint", "KDE starts another program", "nothing from KDE", "the program is gone"])
def test_the_build_stops_when_a_name_that_tells_a_locked_pc_is_gone(tmp_path, change, says):
    done = names_step(tmp_path, **change)
    assert done.returncode == 1 and says in done.stderr and done.stderr.endswith("read tgos-screen-open again (KI-559)\n"), done


def test_the_build_looks_for_every_name_that_the_program_asks_for():
    asks, build = OPEN.read_text(), (REPO / "image/build/build.sh").read_text()
    names = set(re.findall(r" -p (\w+)", asks))
    assert names == {"ActiveSession", "Class", "State", "LockedHint", "User"} and all(f"'property name=\"{name}\"'" in build for name in names)
    assert f" -x {'kscreenlocker_greet'[:15]} " in asks


def test_no_file_of_tgos_names_the_scripts():
    """card-wait.py runs after TGOS's files are in place, and would stop at one."""
    files = REPO / "image/files"
    assert not [f for f in files.rglob("*") if cw.names_a_script(f)]
    looked_at = {str(f.relative_to(files)) for top in cw.LOOKED_AT for f in (files / top).rglob("*") if f.is_file() and f.parent.name != "__pycache__" and cw.HARMS_WINDOWS.search(f.read_bytes())}
    assert looked_at == cw.SAYS_IT                                                 # and those only say the word
    program = (files / "usr/libexec/tgos/tgos-game-drives").read_text()
    assert program.count("ntfsfix") == 2 and program.count("run `sudo ntfsfix {shlex_quote(m.source)}` once") == 1 and "# A Windows that sleeps on this very disk keeps it read-only by a file, which ntfsfix does not touch" in program


def test_the_build_goes_on_with_tgos_own_files_in_place(base):
    """build.sh puts them there before this step."""
    files = REPO / "image/files"
    for f in files.rglob("*"):
        if f.is_file() and not f.is_symlink() and f.parent.name != "__pycache__":
            (base / f.relative_to(files)).parent.mkdir(parents=True, exist_ok=True)
            (base / f.relative_to(files)).write_bytes(f.read_bytes())
    assert cw.main(base) is None
