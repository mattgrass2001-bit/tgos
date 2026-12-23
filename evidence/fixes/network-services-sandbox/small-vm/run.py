"""The base's own kernel, systemd, NetworkManager, wpa_supplicant and avahi-daemon in QEMU, with two simulated radios and TGOS's drop-ins from this repository. About three minutes, without KVM too.

    python3 -I evidence/fixes/network-services-sandbox/small-vm/run.py UNPACKED-BASE HOSTAPD [KEY=VALUE ...]

UNPACKED-BASE comes from tools/unpack-base.py. HOSTAPD is the folder in which Fedora's package hostapd was unpacked (lab/edge-cases.py, GET_HOSTAPD, has its address and checksum); it plays the access point.
guest.py is the test and runs as a service in the VM. The base is read over 9p and nothing is written to it. SELinux is off here, because an unpacked base has no labels: that a service still changes to its own
SELinux domain is seen only in a whole PC (lab/edge-cases.py)."""
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO, BASE, HOSTAPD, WORDS = HERE.parents[3], Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve(), sys.argv[3:]
MODULES = next((BASE / "usr/lib/modules").glob("*/modules.dep")).parent
NEEDED = ("fs/netfs/netfs", "net/9p/9pnet", "net/9p/9pnet_virtio", "fs/9p/9p", "fs/overlayfs/overlay")
INIT = """#!/bin/busybox sh
export PATH=/bin
/bin/busybox --install -s /bin
mount -t proc proc /proc; mount -t sysfs sys /sys; mount -t devtmpfs dev /dev
for m in %s; do insmod /m/$m.ko || echo "no $m"; done
for d in base image lab; do mkdir -p /l/$d; mount -t 9p -o trans=virtio,version=9p2000.L,ro,msize=512000,cache=loose $d /l/$d || echo "no $d"; done
mkdir -p /rw /new; mount -t tmpfs -o size=700m rw /rw; mkdir /rw/up /rw/work
mount -t overlay -o lowerdir=/l/lab:/l/image:/l/base,upperdir=/rw/up,workdir=/rw/work root /new || sh
for d in proc sys dev run tmp var/home var/roothome boot sysroot; do mkdir -p /new/$d; done
umount /proc /sys; mount --move /dev /new/dev
exec switch_root /new /usr/lib/systemd/systemd
"""
SERVICE = """[Unit]
After=NetworkManager.service wpa_supplicant.service avahi-daemon.service systemd-udev-settle.service
Wants=NetworkManager.service wpa_supplicant.service avahi-daemon.service dbus-broker.service
[Service]
Type=oneshot
ExecStart=/usr/bin/python3 -I /lab/guest.py
ExecStopPost=/usr/bin/systemctl poweroff --force --force
StandardOutput=file:/dev/ttyS0
StandardError=file:/dev/ttyS0
"""


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="net-vm."))
    root, lab = work / "initrd", work / "lab"
    for folder in (root / "bin", root / "m", root / "proc", root / "sys", root / "dev", lab / "lab", lab / "etc/systemd/system", lab / "opt"):
        folder.mkdir(parents=True)
    shutil.copy("/usr/bin/busybox", root / "bin/busybox")
    for name in NEEDED:
        shutil.copy(MODULES / f"kernel/{name}.ko", root / "m")
    (root / "init").write_text(INIT % " ".join(Path(n).name for n in NEEDED))
    (root / "init").chmod(0o755)
    names = subprocess.run(["find", "."], cwd=root, check=True, stdout=subprocess.PIPE).stdout
    with (work / "initrd.img").open("wb") as f:
        subprocess.run(["cpio", "-o", "-H", "newc", "--quiet"], cwd=root, check=True, input=names, stdout=f)
    for name in ("guest.py", "probe.py"):
        shutil.copy(HERE / name, lab / "lab")
    shutil.copy(HOSTAPD / "usr/bin/hostapd", lab / "lab")
    for path in (BASE / "etc").rglob("*"):                                       # tools/unpack-base.py writes a link with a whole path as a file that holds the path
        if path.is_file() and not path.is_symlink() and path.stat().st_size < 200 and re.fullmatch(rb"/(usr|run|etc|var|proc|dev)/[!-~]+", text := path.read_bytes()):
            (link := lab / path.relative_to(BASE)).parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(text.decode())
    (lab / "etc/systemd/system/lab.service").write_text(SERVICE)
    (lab / "etc/systemd/system/lab.target").write_text("[Unit]\nRequires=sysinit.target lab.service\nAfter=sysinit.target\nAllowIsolate=yes\n")
    share = lambda tag, folder: ["-virtfs", f"local,path={folder},mount_tag={tag},security_model=none,readonly=on,multidevs=remap"]
    masked = [f"systemd.mask={u}" for u in ("systemd-hwdb-update.service", "ldconfig.service", "systemd-tmpfiles-setup-dev-early.service", "plymouth-start.service", "systemd-firstboot.service", "lvm2-monitor.service",
                                            "systemd-journal-catalog-update.service", "systemd-vconsole-setup.service", "NetworkManager-wait-online.service", "systemd-homed.service", "ostree-remount.service", "firewalld.service")]
    line = ["console=ttyS0", "quiet", "loglevel=3", "panic=-1", "selinux=0", "audit=0", "systemd.unit=lab.target", "systemd.show_status=0", "systemd.machine_id=" + "a" * 32, "mac80211_hwsim.radios=2", *masked, *(f"lab.{w}" for w in WORDS)]
    vm = subprocess.Popen(["qemu-system-x86_64", "-M", "q35", "-accel", "kvm", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "3", "-m", "2500", "-nographic", "-no-reboot", "-net", "none", "-monitor", "none", "-serial", "stdio",
                           "-kernel", str(MODULES / "vmlinuz"), "-initrd", str(work / "initrd.img"), "-append", " ".join(line), *share("base", BASE), *share("image", REPO / "image/files"), *share("lab", lab)],
                          stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    failed = 1
    try:
        for raw in vm.stdout:
            print(text := raw.decode(errors="replace").rstrip("\r\n"), flush=True)
            if m := re.search(r"checks failed: (\d+)", text):
                failed = int(m[1])
    finally:
        vm.kill()
        vm.wait()
        shutil.rmtree(work)
    return int(failed != 0)


if __name__ == "__main__":
    os.umask(0o022)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))                       # so that `timeout` ends the VM too
    sys.exit(main())
