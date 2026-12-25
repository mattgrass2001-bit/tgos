#!/usr/bin/python3
"""Start the base's own kernel, udev, systemd and mounting service in a small VM with emulated SATA, NVMe, USB and eMMC disks, and show what is mounted after the start. As root, on a throwaway machine: it makes its disks
with loop devices. It needs QEMU with 9p, 3 GB of memory and a base unpacked by tools/unpack-base.py; without KVM a start takes one to three minutes.

    python3 -I evidence/fixes/built-in-drives/small-vm.py BASE FOLDER [NUMBER]... > runs.txt        FOLDER: an empty one, for the disks and the consoles. NUMBER: only these starts. 3 and 4 go on from the start before.

Start 5 needs a QEMU with the device `emmc` (11 has it, 8.2 has not); QEMU=PROGRAM names another one than qemu-system-x86_64.

The base is read over 9p and changed only in the VM's memory: a target of its own with only what the service needs, a line in /etc/fstab, a person `player` with a list of Steam's libraries, and, where a start says "with this change",
the script after image/build/built-in-drives.py and tgos-game-drives. /var/lib/tgos is a disk of its own, which stays from one start to the next.
"""
import importlib.util
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
BASE, OUT = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
QEMU, ONLY = os.environ.get("QEMU", "qemu-system-x86_64"), sys.argv[3:]


def load(path):
    spec = importlib.util.spec_from_file_location(path.stem.replace("-", "_"), path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


vm, build = load(REPO / "lab/small-kernel-vm.py"), load(REPO / "image/build/built-in-drives.py")

INIT = r'''#!/usr/bin/python3 -I
import ctypes, os, sys, traceback
libc = ctypes.CDLL(None, use_errno=True)
def mount(what, where, kind, flags=0, data=""):
    os.makedirs(where, exist_ok=True)
    if libc.mount(what.encode(), where.encode(), kind.encode() if kind else None, flags, data.encode() or None):
        raise OSError(ctypes.get_errno(), "mount " + where)
def put(name, text, mode=0o644):
    os.makedirs(os.path.dirname("/new/" + name), exist_ok=True)
    if os.path.lexists("/new/" + name):
        os.remove("/new/" + name)
    with open("/new/" + name, "w") as f:
        f.write(text)
    os.chmod("/new/" + name, mode)
try:
    mount("none", "/proc", "proc"); mount("none", "/sys", "sysfs"); mount("none", "/dev", "devtmpfs")
    for name in MODULES:
        fd = os.open("/modules/" + name, os.O_RDONLY)
        if libc.syscall(313, fd, b"", 0):
            raise OSError(ctypes.get_errno(), name)
    mount("base", "/lower", "9p", 1, "trans=virtio,version=9p2000.L,msize=512000,cache=loose")
    mount("rw", "/rw", "tmpfs")
    os.mkdir("/rw/up"); os.mkdir("/rw/work")
    mount("overlay", "/new", "overlay", 0, "lowerdir=/lower,upperdir=/rw/up,workdir=/rw/work")
    for name in os.listdir("/put"):
        put(name.replace("+", "/"), open("/put/" + name).read(), 0o755 if "libexec" in name else 0o644)
    for name in ("etc/machine-id",):
        put(name, "")
    for where in ("proc", "sys", "dev"):
        mount("/" + where, "/new/" + where, "", 8192)                          # MS_MOVE
    os.chdir("/new"); os.chroot("/new"); os.chdir("/")
    os.execv("/usr/lib/systemd/systemd", ["systemd", "--unit=lab.target"])
except BaseException:
    traceback.print_exc()
    os.system("sleep 5")
    libc.reboot(0x4321FEDC)
'''
# what has nothing to do with disks and takes minutes without KVM
WORDS = "plymouth.enable=0 systemd.mask=" + " systemd.mask=".join(("ldconfig.service", "systemd-hwdb-update.service", "systemd-journal-catalog-update.service", "systemd-tmpfiles-setup.service", "systemd-binfmt.service",
                                                                  "systemd-vconsole-setup.service", "plymouth-start.service", "systemd-zram-setup@zram0.service", "dev-zram0.swap"))
TARGET = "[Unit]\nRequires=local-fs.target lab-disks.service\nAfter=local-fs.target\nWants=lab.service\nDefaultDependencies=no\n"
SERVICE = """[Unit]
DefaultDependencies=no
After=local-fs.target lab-disks.service ublue-os-media-automount.service
Wants=ublue-os-media-automount.service lab-disks.service
[Service]
Type=oneshot
StandardOutput=tty
StandardError=tty
TTYPath=/dev/ttyS0
ExecStart=/usr/bin/bash /usr/libexec/lab.sh
"""
# On a PC the service comes last, after the splash screen. Nothing draws one here, so this waits until udev knows the disks, and all of them are there: the kernel finds eMMC storage later than the others.
DISKS = "[Unit]\nDefaultDependencies=no\nWants=systemd-udevd.service\nAfter=systemd-udevd.service systemd-udev-trigger.service\nBefore=ublue-os-media-automount.service\n[Service]\nType=oneshot\nExecStart=udevadm trigger --settle --subsystem-match=block\n" \
        "ExecStart=bash -c 'until [ $$(lsblk -dno NAME | grep -cE \"^(sd|nvme|mmcblk)\") -ge $$(cat /usr/share/lab-disks) ]; do sleep 1; done; udevadm settle'\n"
SHOW = r"""
export TERM=dumb u=ublue-os-media-automount.service
sleep 5; while [ "$(systemctl show -P MainPID $u)" != 0 ]; do sleep 1; done; sleep 5; while systemctl list-jobs --no-legend | grep -q run-media; do sleep 1; done
echo "THE START"
echo "order: $(lsblk -dno NAME,SERIAL | grep -vE '^(vd|sr|zram)' | xargs)"
echo "service: $(systemctl show -P ActiveState -P Result $u | xargs)"
[ -e /sys/block/mmcblk0 ] && echo "seconds since the start: $(journalctl -b -o short-monotonic --no-pager | grep -E "mmcblk0: |Starting $u|Started $u" | sed -E 's/^\[ *([0-9.]+)\] \S+ /\1 /' | cut -c1-90 | paste -sd';')"
journalctl -b -o cat --no-pager -u $u | grep -vE '^(Started|Starting) |^Traceback|^  |^$' | cut -c1-300
echo "mounted:"
findmnt -rno SOURCE,TARGET,FSTYPE | grep /run/media | sort
for m in /run/media/system/*; do mountpoint -q "$m" && echo "in $m: $(cat "$m/who" 2>/dev/null)"; done
[ -e /var/lib/tgos/drive-places.json ] && echo "places: $(cat /var/lib/tgos/drive-places.json)"
journalctl -b -k -o cat --no-pager | grep -iE '(EXT4-fs|BTRFS).*(sd|nvme).*(recover|orphan|mounted filesystem|first mount)' | grep -v 'vda' | cut -c1-160
if [ -e /usr/libexec/tgos/tgos-game-drives ]; then
  echo "lsblk, as a player without rights:"; setpriv --reuid 1000 --regid 1000 --clear-groups lsblk --list --output=NAME,TYPE,FSTYPE,SIZE,HOTPLUG,SUBSYSTEMS,LABEL | grep -vE '^(vd|sr|zram)'
  setpriv --reuid 1000 --regid 1000 --clear-groups env HOME=/home/player python3 -I /usr/libexec/tgos/tgos-game-drives --home /tmp --vdf /usr/share/lab-libraries.vdf
fi
echo "THE END"
sync; systemctl poweroff --force --force
"""


def modules() -> list[Path]:
    folder, = (BASE / "usr/lib/modules").glob("*/vmlinuz")
    folder = folder.parent
    needs = {a: b.split() for a, _, b in (line.partition(":") for line in (folder / "modules.dep").read_text().splitlines())}
    found: list[str] = []

    def add(name):
        for x in reversed(needs[name]):
            add(x)
        if name not in found:
            found.append(name)
    for name in ("kernel/net/9p/9pnet_virtio.ko", "kernel/fs/9p/9p.ko", "kernel/fs/overlayfs/overlay.ko"):
        add(name)
    return [folder / x for x in found]


def sh(*cmd):
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, text=True).stdout.strip()


def number(name: str) -> str:
    """The number that Steam gives the library on the drive with this name."""
    return str(int.from_bytes(name.encode(), "big"))


def disk(name: str, *parts, table: bool = True, beside: str = "") -> Path:
    """PARTS: (kind, label, name of the partition, uuid or None). `open`: an ext4 copied while it was mounted, as a sleeping system leaves it; `bare`: the same without a journal. `pool`: a btrfs over this disk and the disk BESIDE."""
    path = OUT / f"{name}.raw"
    path.write_bytes(b"")
    with path.open("r+b") as f:
        f.truncate(sum(130 for _ in parts) * 1048576 + 4 * 1048576)
    if table:
        subprocess.run(["sfdisk", "-q", path], input="label: gpt\n" + "".join("size=128MiB" + (f', name="{part}"' if part else "") + "\n" for _, _, part, _ in parts), text=True, check=True)
    for n, (kind, label, part, uuid) in enumerate(parts, 1):
        single = OUT / "part.raw"
        single.write_bytes(b"")
        with single.open("r+b") as f:
            f.truncate(128 << 20)
        named, same = (["-L", label] if label else []), (["-U", uuid] if uuid else [])
        if kind == "swsuspend":
            sh("mkswap", single)
            with single.open("r+b") as f:
                f.seek(4086)
                f.write(b"S1SUSPEND\0")
        else:
            if beside:
                shutil.copy(single, OUT / "other-part.raw")
            loops = [sh("losetup", "-f", "--show", x) for x in ([single, OUT / "other-part.raw"] if beside else [])]
            if loops:
                sh("mkfs.btrfs", "-q", "-d", "raid1", "-m", "raid1", *named, *loops)
                sh("btrfs", "device", "scan", *loops)
            else:
                sh("mkfs.btrfs" if kind == "btrfs" else "mkfs.ext4", "-q", *(["-O", "^has_journal"] if kind == "bare" else []), *named, *same, single)
            at = OUT / "mnt"
            at.mkdir(exist_ok=True)
            sh("mount", *(loops[:1] or ["-o", "loop", single]), at)
            (at / "who").write_text(f"{name}{n}\n")
            for folder in ("SteamLibrary/steamapps",):
                (at / folder).mkdir(parents=True)
            (at / "SteamLibrary/libraryfolder.vdf").write_text(f'"libraryfolder" {{ "contentid" "{number(name + str(n))}" }}\n')
            if kind in ("open", "bare"):
                sh("sync", "-f", at / "who")
                (at / "still-open").write_text("x")
                shutil.copyfile(single, OUT / "asleep.raw")
            sh("umount", at)
            for loop in loops:
                sh("losetup", "-d", loop)
            if kind in ("open", "bare"):
                (OUT / "asleep.raw").rename(single)
        start = 2048 * 512 + (n - 1) * (128 << 20) if table else 0
        with path.open("r+b") as f, single.open("rb") as s:
            f.seek(start)
            shutil.copyfileobj(s, f)
        if beside:
            other = disk(beside, ("ext4", "x", None, None))
            with other.open("r+b") as f, (OUT / "other-part.raw").open("rb") as s:
                f.seek(start)
                shutil.copyfileobj(s, f)
    return path


def start(title: str, sata: list[Path], nvme: list[Path] = (), new: bool = True, libraries: list[tuple[str, str]] = (), keep: Path | None = None, more_disks: list[str] = ()) -> None:
    """LIBRARIES: (path, the name of the drive that it is on)."""
    if ONLY and title[0] not in ONLY:
        return
    script = BASE / build.SCRIPT
    if new:
        root = OUT / "patched"
        (root / build.SCRIPT).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(script, root / build.SCRIPT)
        if why := build.main(root):
            raise SystemExit(why)
        script = root / build.SCRIPT
    listed = '"libraryfolders" {' + "".join(f' "{n}" {{ "path" "{x}" "contentid" "{number(on)}" }}' for n, (x, on) in enumerate(libraries)) + " }\n"
    put = {"usr/libexec/lab.sh": SHOW, "usr/lib/systemd/system/lab.target": TARGET, "usr/lib/systemd/system/lab.service": SERVICE, "usr/lib/systemd/system/lab-disks.service": DISKS, build.SCRIPT: script.read_text(), "usr/share/lab-libraries.vdf": listed, "usr/share/lab-disks": str(len(sata) + len(nvme) + bool(more_disks)),
           "etc/fstab": "tmpfs /tmp tmpfs defaults 0 0\n/dev/vda /var/lib/tgos ext4 nofail,x-systemd.device-timeout=900 0 0\n",
           **({"usr/libexec/tgos/tgos-game-drives": (REPO / "image/files/usr/libexec/tgos/tgos-game-drives").read_text()} if libraries else {})}
    files = modules()
    more = {f"modules/{f.name}": f for f in files} | {f"put/{k.replace('/', '+')}": v.encode() for k, v in put.items()}
    archive = OUT / "initrd"
    vm.initrd(BASE, archive, INIT.replace("MODULES:", "[*%r]:" % [f.name for f in files]).encode(), more)
    if keep is None:
        keep = OUT / "state.raw"
        keep.write_bytes(b"")
        with keep.open("r+b") as f:
            f.truncate(32 << 20)
        sh("mkfs.ext4", "-q", keep)
    kernel, = (BASE / "usr/lib/modules").glob("*/vmlinuz")
    drives = [x for n, d in enumerate(sata) for x in ("-drive", f"file={d},if=none,id=s{n},format=raw,snapshot=on", "-device", f"ide-hd,drive=s{n},bus=ide.{n},serial={d.stem}")]
    drives += [x for n, d in enumerate(nvme) for x in ("-drive", f"file={d},if=none,id=n{n},format=raw,snapshot=on", "-device", f"nvme,drive=n{n},serial={d.stem}")]
    console = OUT / (re.sub(r"\W+", "-", title) + ".console")
    subprocess.run([QEMU, "-M", "q35", "-accel", "kvm", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "3", "-m", "2500", "-nographic", "-no-reboot", "-net", "none", "-kernel", kernel, "-initrd", archive,
                    "-append", "console=ttyS0 no_timer_check cryptomgr.notests quiet loglevel=3 panic=-1 selinux=0 systemd.show_status=0 systemd.firstboot=0 systemd.default_device_timeout_sec=900 systemd.default_timeout_start_sec=900 " + WORDS,
                    "-virtfs", f"local,path={BASE},mount_tag=base,security_model=none,readonly=on,multidevs=remap", "-drive", f"file={keep},if=virtio,format=raw", *drives, *more_disks],
                   stdin=subprocess.DEVNULL, stdout=console.open("wb"), stderr=subprocess.STDOUT, timeout=1200)
    said = re.sub(r"\x1bP[^\x1b]*\x1b\\|\x1b\[[0-9;?]*[A-Za-z]", "", console.read_text(errors="replace").replace("\r", ""))
    body = said[said.find("THE START") + 10:said.find("THE END")] if "THE END" in said else "THE VM DID NOT COME TO ITS END\n" + said[-3000:]
    print(f"=== {title}\n{body.strip()}\n", flush=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    linux = disk("linux", ("open", "root", None, None), ("swsuspend", None, None, None), ("btrfs", "home", None, None), ("ext4", "Clean", None, None), ("bare", "NoJournal", None, None))
    one = disk("one", ("ext4", "Games", None, "11111111-aaaa-4aaa-8aaa-111111111111"))
    two = disk("two", ("ext4", "Games", None, "22222222-bbbb-4bbb-8bbb-222222222222"))
    other, fast = disk("other", ("ext4", "Bob's Games", None, None)), disk("fast", ("btrfs", "Fast", None, None))
    bare, plain = disk("bare", ("ext4", None, None, None)), disk("plain", ("ext4", "Plain", None, None), table=False)
    pool, state = disk("pool", ("btrfs", "Pool", None, None), beside="pool-b"), OUT / "state.raw"
    emmc = disk("emmc", ("swsuspend", None, None, None))
    with emmc.open("r+b") as f:
        f.truncate(256 << 20)                                                  # an SD card or an eMMC device has the size of a power of two
    usb = lambda file: ["-device", "qemu-xhci", "-drive", f"file={file},if=none,id=u0,format=raw,snapshot=on", "-device", "usb-storage,drive=u0,serial=usb"]
    start("1. a hibernated Linux, two drives named Games and one named Bob's Games: the base's script", [linux, one, two, other], [fast], new=False)
    start("2. the same drives with this change", [linux, one, two, other], [fast],
          libraries=[("/run/media/player/Games1/SteamLibrary", "two1"), ("/run/media/player/Bob/SteamLibrary", "other1"), ("/run/media/system/Games/SteamLibrary", "one1"), ("/run/media/system/Fast/SteamLibrary", "fast1")])
    start("3. the next start: the hibernated Linux is gone, the others are found in another order, and there are a drive without a name and one without a partition table", [two, other, one, bare, plain], [fast],
          keep=state, libraries=[("/run/media/player/1234-abcd/SteamLibrary", "bare1"), ("/run/media/player/Games1/SteamLibrary", "two1"), ("/run/media/system/Games-22222222/SteamLibrary", "two1")])
    start("4. only the second of the two, and a btrfs over two disks", [two, pool, OUT / "pool-b.raw"], keep=state, libraries=[("/run/media/player/Pool/SteamLibrary", "pool1"), ("/run/media/player/Gone/SteamLibrary", "gone")])
    start("5. the hibernated Linux is on built-in eMMC storage", [disk("shared", ("open", "Shared", None, None)), other], libraries=[("/run/media/system/Shared/SteamLibrary", "shared1")],
          more_disks=["-device", "sdhci-pci", "-drive", f"file={emmc},if=none,id=c0,format=raw,snapshot=on", "-device", "emmc,drive=c0"])
    start("6. the first start with this change, with a USB disk that has the name of the built-in drive", [], [one], more_disks=usb(two))
    start("7. the next start, without the USB disk", [], [one], keep=state)


if __name__ == "__main__":
    main()
