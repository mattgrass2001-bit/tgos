"""An SD card, and a disk named "steamgames", waits until the PC is unlocked (KI-318, D-271), and a built-in disk is left alone, with no ntfsfix on any (KI-505, D-440): the program that waits, and
the build's step that changes the base's scripts."""
import hashlib
import importlib.util
import os
import re
import subprocess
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
# The part of its steamos-automount.sh that repairs a disk before the mount
MOUNTS = '''#!/usr/bin/bash
# steamos-automount.sh add NAME
    ret=0
    if [[ "${ID_FS_TYPE}" == "ntfs" ]]; then
        ntfsfix "${DEVICE}" || ret=$?
    else
        fsck."${ID_FS_TYPE}" -y "${DEVICE}" || ret=$?
    fi
    echo "repaired: $ret"
'''
WAITING = "/dev/mmcblk0p1 is mounted when somebody has logged in or unlocked the screen\n"


@pytest.fixture
def pc(tmp_path):
    """The program with a loginctl and a pgrep of our own and a folder in the place of /dev. The file `state` says what loginctl answers, `locks` with which exit code pgrep ends."""
    (tmp_path / "bin").mkdir()
    (tmp_path / "dev").mkdir()
    (tmp_path / "dev/mmcblk0p1").touch()
    for disk, kind in (("mmcblk0", "SD"), ("mmcblk1", "MMC"), ("mmcblk2", "SDcombo"), ("mmcblk3", "")):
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
    (tmp_path / "bin/pgrep").write_text(f'''#!/bin/bash
[[ "$*" == "-u 1000 -x kscreenlocker_g" ]] || exit 2
[[ $(< {tmp_path}/locks) == hangs ]] && exec sleep 60
exit $(< {tmp_path}/locks)
''')
    for name in ("loginctl", "pgrep"):
        (tmp_path / "bin" / name).chmod(0o755)
    for program, changes in ((OPEN, ((r"\btimeout 10 ", "timeout 0.3 ", 3),)),
                             (WAITS, (("/sys/class/block/", f"{tmp_path}/class/block/", 2), (r"-b /dev/\$name", f"-e {tmp_path}/dev/$name", 1), (r"^  sleep 2$", "  sleep 0.05", 1), ("/usr/libexec/tgos/tgos-screen-open", f"bash {tmp_path}/tgos-screen-open", 1)))):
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


def session(kind="user", locked="no", state="active"):
    return f"7\nLockedHint={locked}\nUser=1000\nClass={kind}\nState={state}\n"      # loginctl prints them in an order of its own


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


@pytest.mark.parametrize("name", ["mmcblk0", "mmcblk0p12", "mmcblk2p1", "sdb1", "sdc1"])
def test_a_disk_that_a_person_can_take_out_goes_on(pc, name):
    p = pc(session(), name=name)
    assert p.wait(10) == 0 and p.stdout.read() == ""


@pytest.mark.parametrize("name", ["mmcblk1p3", "mmcblk1", "mmcblk3p1", "mmcblk9p1", "sda1", "sdd1", "sdz1"], ids=["eMMC", "a whole eMMC disk", "no kind", "no such card", "SATA", "SATA behind USB4", "no such disk"])
@pytest.mark.parametrize("locked", ["no", "yes"])
def test_a_disk_that_is_built_in_is_left_alone(pc, name, locked):
    """Windows on an eMMC disk was `repaired` at each start (KI-505): neither with the screen open nor after a wait does the base's script go on."""
    p = pc(session(locked=locked), name=name)
    assert p.wait(10) == 1 and p.stdout.read() == f"/dev/{name} is not an SD card or a USB disk, so it is neither repaired nor mounted by itself\n"


def test_without_a_name_it_says_so():
    assert subprocess.run(["bash", WAITS], capture_output=True).returncode not in (0, None)


@pytest.fixture
def base(tmp_path, monkeypatch):
    put(tmp_path, cw.EVENT, EVENT)
    put(tmp_path, cw.MOUNTS, MOUNTS)
    put(tmp_path, "usr/libexec/hwsupport/common-functions", "create_lock_file() { :; }\n")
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


def test_no_ntfsfix_is_left_and_other_disks_are_still_checked(base, tmp_path):
    assert cw.main(base) is None
    script = base / cw.MOUNTS
    assert [a for a, b in zip(script.read_text().splitlines(), MOUNTS.splitlines(), strict=True) if a != b] == [cw.NO_REPAIR.rstrip("\n")]
    (tmp_path / "tools").mkdir()
    for name in ("ntfsfix", "fsck.ext4"):
        (tmp_path / "tools" / name).write_text(f'#!/bin/bash\necho "{name} $*"\nexit 3\n')
        (tmp_path / "tools" / name).chmod(0o755)
    said = [subprocess.run(["bash", "-euo", "pipefail", script], capture_output=True, text=True, env={"PATH": f"{tmp_path}/tools:{os.environ['PATH']}", "ID_FS_TYPE": kind, "DEVICE": "/dev/x"}) for kind in ("ntfs", "ext4")]
    assert [(s.returncode, s.stdout, s.stderr) for s in said] == [(0, "repaired: 0\n", ""), (0, "fsck.ext4 -y /dev/x\nrepaired: 3\n", "")]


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
    assert "; type loginctl pgrep gdbus >/dev/null\n" in build and "bash -n /usr/libexec/tgos/tgos-screen-open" in build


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
    assert not [f for f in (REPO / "image/files").rglob("*") if cw.names_a_script(f)]
