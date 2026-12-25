#!/usr/bin/python3
"""The base's kernel, systemd, udev, udisks and mount scripts in QEMU, with a made-up Windows on a built-in eMMC disk. Without KVM about ten minutes (E-870).

    sudo python3 -I run.py UNPACKED-BASE published | TREE        TREE: a checkout of TGOS; "published": the base alone, as in every version up to 0.1.10

UNPACKED-BASE is made by tools/unpack-base.py and only read. QEMU needs its device `emmc` (since 9.1): set QEMU="podman run --rm -v /:/host ..." or so if the PC's own is older.
The disks are files that this makes. Before and after, the SHA-256 of each is compared. A stand-in says that somebody is logged in, and the base's scripts wait longer than on a PC; units that this does not need are switched off. Everything else is the base's own.
"""
import hashlib
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

HERE, BASE, TREE = Path(__file__).resolve().parent, Path(sys.argv[1]).resolve(), None if sys.argv[2] == "published" else Path(sys.argv[2]).resolve()
MIB = 1 << 20
sys.path.insert(0, str(HERE.parents[3] / "lab"))
from sleeping_windows import volume as ntfs          # noqa: E402


def sh(*command, **more):
    return subprocess.run([str(c) for c in command], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, **more)


def disk(path: Path, *parts: Path, mib: int) -> None:
    """A disk with a partition table and these file systems in it."""
    with path.open("wb") as f:
        f.truncate(mib * MIB)
    sh("sfdisk", "-q", path, input="label: gpt\n" + "".join(f"start={1 + n * 60}MiB, size=60MiB\n" for n in range(len(parts))), text=True)
    with path.open("r+b") as f:
        for n, part in enumerate(parts):
            f.seek((1 + n * 60) * MIB)
            f.write(part.read_bytes())


def disks(work: Path) -> dict[str, tuple[str, Path]]:
    """What is plugged in: the way, and the file."""
    p = work / "parts"
    p.mkdir()
    ntfs(p / "windows", "Windows", "system")
    sh("mkfs.vfat", "-n", "EFI", "-C", p / "efi", 60 * 1024)
    sh("mkfs.ext4", "-q", "-L", "boot", p / "boot", "60M")
    ntfs(p / "cached", "CARD-ASLEEP", "data")
    ntfs(p / "old", "CARD-OLD", "old")
    ntfs(p / "sound", "CARD-SOUND")
    sh("mkfs.ext4", "-q", "-L", "CARD-EXT4", p / "ext4", "60M")
    for n in ("sata", "usb"):
        ntfs(p / n, "steamgames", "data" if n == "sata" else "")
    out = {"emmc": ("mmc", [p / "efi", p / "boot", p / "windows"], 256)} | {f"sd-{n}": ("mmc", [p / n], 64) for n in ("cached", "old", "sound", "ext4")} | {"sata": ("ide-hd", [p / "sata"], 64), "usb": ("usb-storage", [p / "usb"], 64)}
    for name, (kind, parts, mib) in out.items():
        disk(work / name, *parts, mib=mib)
        out[name] = (kind, work / name)
    return out


def tree(work: Path) -> Path:
    """The base with this lab's parts over it, and TGOS's if a checkout is named: the two build steps that change the base's scripts, run as in the image's build."""
    top, root = work / "top", work / "root"
    for d in (top, work / "w", root):
        d.mkdir()
    sh("mount", "-t", "overlay", "overlay", "-o", f"lowerdir={BASE},upperdir={top},workdir={work}/w", root)
    if TREE:
        for f in sorted((TREE / "image/files/usr/libexec/tgos").iterdir()):
            if f.is_file():
                (root / "usr/libexec/tgos").mkdir(exist_ok=True)
                shutil.copy(f, root / "usr/libexec/tgos" / f.name)
                (root / "usr/libexec/tgos" / f.name).chmod(0o755)
        for step in ("card-wait.py", "card-folders.py"):
            sh(sys.executable, "-I", TREE / "image/build" / step, root)
        (root / "usr/libexec/tgos/tgos-screen-open").write_text("#!/usr/bin/bash\necho 1000\n")
    # Without KVM all of this takes minutes: more patience in the base's own waits, and nothing else
    for name, old, new in (("block-device-event.sh", "! udevadm settle;", "! udevadm settle -t 900;"), ("block-device-event.sh", "+ 30 <", "+ 1200 <"), ("steamos-automount.sh", "flock -e -w 20 ", "flock -e -w 900 ")):
        script = root / "usr/libexec/hwsupport" / name
        assert script.read_text().count(old) == 1
        script.write_text(script.read_text().replace(old, new))
    for link, to in (("mount.lowntfs-3g", "lowntfs-3g"), ("mount.ntfs-3g", "ntfs-3g")):      # unpack-base.py leaves a link to an absolute path as a file with that path in it
        (root / "usr/bin" / link).unlink()
        (root / "usr/bin" / link).symlink_to(to)
    for name, line in (("passwd", "player:x:1000:1000::/var/home/player:/bin/bash"), ("group", "player:x:1000:")):
        with (root / "etc" / name).open("a") as f:
            f.write(line + "\n")
    shutil.copy(HERE / "guest.sh", root / "usr/bin/lab-guest")
    (root / "usr/bin/lab-guest").chmod(0o755)
    units = root / "usr/lib/systemd/system"
    (units / "lab.target").write_text("[Unit]\nRequires=basic.target lab.service\nAfter=basic.target\nAllowIsolate=yes\n")
    (units / "lab.service").write_text("[Unit]\nAfter=basic.target dbus.socket\nRequires=dbus.socket\n[Service]\nExecStart=/usr/bin/lab-guest\nStandardOutput=tty\nStandardError=tty\nTTYPath=/dev/ttyS0\n")
    (root / "etc/systemd/system/dbus.service").unlink(missing_ok=True)            # tar left the text of a link there
    (units / "dbus.service").unlink(missing_ok=True)
    (units / "dbus.service").symlink_to("dbus-broker.service")
    for slow in ("ldconfig.service", "systemd-journal-catalog-update.service", "plymouth-start.service", "plymouth-read-write.service", "systemd-binfmt.service", "systemd-vconsole-setup.service",
                 "systemd-zram-setup@.service", "auditd.service", "lvm2-monitor.service", "multipathd.service", "systemd-hwdb-update.service"):      # not needed here, and minutes without KVM
        (units / slow).unlink(missing_ok=True)
        (units / slow).symlink_to("/dev/null")
    return root


def initrd(work: Path) -> Path:
    """busybox, and the modules that open the folder of the host."""
    d, modules = work / "initrd.d", next((BASE / "usr/lib/modules").glob("*/kernel"))
    for n in ("bin", "m", "proc", "sys", "dev", "lower", "rw", "root"):
        (d / n).mkdir(parents=True)
    shutil.copy(shutil.which("busybox"), d / "bin/busybox")
    names = ["fs/netfs/netfs.ko", "net/9p/9pnet.ko", "net/9p/9pnet_virtio.ko", "fs/9p/9p.ko", "fs/overlayfs/overlay.ko"]
    for n in names:
        if (modules / n).is_file():
            shutil.copy(modules / n, d / "m")
    (d / "init").write_text("#!/bin/busybox sh\nb=/bin/busybox\n$b mount -t proc proc /proc; $b mount -t sysfs sys /sys; $b mount -t devtmpfs dev /dev\n"
                            + "".join(f"[ -f /m/{Path(n).name} ] && $b insmod /m/{Path(n).name}\n" for n in names)
                            + "$b mount -t 9p -o trans=virtio,version=9p2000.L,msize=512000,cache=loose,ro host /lower && $b mount -t tmpfs tmpfs /rw && $b mkdir /rw/u /rw/w\n"
                              "$b mount -t overlay overlay -o lowerdir=/lower,upperdir=/rw/u,workdir=/rw/w /root || exec $b sh\n"
                              "$b umount /proc; $b umount /sys; $b mount -o move /dev /root/dev; exec $b switch_root /root /usr/lib/systemd/systemd\n")
    (d / "init").chmod(0o755)
    out = work / "initrd"
    with out.open("wb") as f:
        subprocess.run("find . | cpio --quiet -o -H newc", shell=True, cwd=d, stdout=f, check=True)
    return out


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="emmc-vm.", dir="/var/tmp"))
    try:
        plugged, root = disks(work), tree(work)
        before = {n: hashlib.sha256(f.read_bytes()).hexdigest() for n, (_, f) in plugged.items()}
        devices = ["-device", "qemu-xhci,id=x", "-device", "ich9-ahci,id=sata"]
        for name, (kind, f) in plugged.items():
            devices += ["-blockdev", f"driver=raw,node-name={name},file.driver=file,file.filename={f}"]
            if kind == "mmc":
                devices += ["-device", "sdhci-pci", "-device", f"{'emmc' if name == 'emmc' else 'sd-card'},drive={name}"]      # each goes to the reader that has none yet
            else:
                devices += ["-device", f"{kind},drive={name},bus={'x.0' if kind == 'usb-storage' else 'sata.0'}"]
        kernel = next((BASE / "usr/lib/modules").glob("*/vmlinuz"))
        vm = subprocess.Popen([*shlex.split(os.environ.get("QEMU", "qemu-system-x86_64")), "-M", "q35", "-accel", "kvm", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "4", "-m", "3000", "-nographic", "-no-reboot", "-nic", "none", "-monitor", "none",
                               "-kernel", str(kernel), "-initrd", str(initrd(work)), "-append", "console=ttyS0 quiet loglevel=3 selinux=0 panic=-1 systemd.unit=lab.target systemd.show_status=0 udev.event_timeout=900",
                               "-fsdev", f"local,id=host,path={root},security_model=passthrough,readonly=on", "-device", "virtio-9p-pci,fsdev=host,mount_tag=host", "-serial", "stdio", *devices],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        limit = threading.Timer(1800, vm.kill)
        limit.start()
        ran = 0
        for line in vm.stdout:
            text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", line.decode(errors="replace").rstrip("\r\n"))
            ran += text.startswith("=== ")
            print(text, flush=True)
        vm.wait()
        limit.cancel()
        if ran < 3:                                         # then "the same" would say nothing
            print("\nTHE VM DID NOT RUN TO ITS END")
            return 1
        print("\nThe disks after it, against before:")
        for name, (_, f) in plugged.items():
            print(f"  {name:10} {'the same' if hashlib.sha256(f.read_bytes()).hexdigest() == before[name] else 'CHANGED'}")
        return 0
    finally:
        subprocess.run(["umount", work / "root"], stderr=subprocess.DEVNULL)
        shutil.rmtree(work)


if __name__ == "__main__":
    sys.exit(main())
