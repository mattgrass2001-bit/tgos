#!/usr/bin/python3
"""Start the base's own kernel, systemd and udev in a small VM with a network card (QEMU's e1000e), and see whether the card's driver loads when `module_blacklist=` names it: alone, with TGOS's
word behind it, with TGOS's word behind it and the unit tgos-keep-blacklist of TGOS's initramfs, and after the command that K-6 gives, in both modes. The last line is the advice that was not taken:
`modprobe.blacklist=`. It needs neither KVM nor root nor an installed system: QEMU, 5 GB of memory and a base unpacked by tools/unpack-base.py.

    python3 -I two-blacklists.py REPOSITORY BASE     from the repository's own lab/small-kernel-vm.py it takes the archive's maker
"""
import importlib.util
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO, BASE = Path(sys.argv[1]).resolve(), Path(sys.argv[2])
spec = importlib.util.spec_from_file_location("small", REPO / "lab/small-kernel-vm.py")
small = importlib.util.module_from_spec(spec)
spec.loader.exec_module(small)

INIT = r'''#!/usr/bin/python3 -I
import ctypes, os                                                   # the archive holds no links: make them, then become systemd
for folder in ("proc", "sys", "dev", "run", "tmp", "var"):
    os.makedirs("/" + folder, exist_ok=True)
ctypes.CDLL(None).mount(b"proc", b"/proc", b"proc", 0, None)
os.symlink("usr/lib", "/lib")
wants = "/etc/systemd/system/sysinit.target.wants"
os.makedirs(wants)
units = ["systemd-udevd.service", "systemd-udev-trigger.service"] + ([] if "without-the-unit" in open("/proc/cmdline").read().split() else ["tgos-keep-blacklist.service"])
for unit in units:
    os.symlink("/usr/lib/systemd/system/" + unit, wants + "/" + unit)
os.symlink("/usr/lib/systemd/system/the-test.target", "/etc/systemd/system/default.target")
os.execv("/usr/lib/systemd/systemd", ["/init"])
'''

TEST = r'''
import glob, os, subprocess, time
os.environ["PATH"] = "/usr/bin:/usr/sbin"
out = open("/dev/console", "w", buffering=1)
def say(*words):
    print(*words, file=out)
loaded = lambda name: "loaded" if os.path.exists("/sys/module/" + name) else "not loaded"
def run(*cmd):
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    return f"exit {p.returncode}" + (f" ({p.stdout.strip()})" if p.stdout.strip() else "")
def show(unit, *names):
    said = dict(l.split("=", 1) for l in subprocess.run(["systemctl", "show", unit], stdout=subprocess.PIPE, text=True).stdout.splitlines() if "=" in l)
    return [said.get(n, "") for n in names]
try:
    say("kernel", os.uname().release, "with", subprocess.run(["systemctl", "--version"], stdout=subprocess.PIPE, text=True).stdout.splitlines()[0])
    say("the line's words:", " ".join(w for w in open("/proc/cmdline").read().split() if "blacklist" in w))
    say("the kernel's own list:", open("/sys/module/kernel/parameters/module_blacklist").read().strip())
    state, condition, end = show("tgos-keep-blacklist.service", "ActiveState", "ConditionResult", "ExecMainExitTimestampMonotonic")
    begin, = show("systemd-udevd.service", "ExecMainStartTimestampMonotonic")
    say("tgos-keep-blacklist.service:", state + (", it ended before udev began" if state == "active" and 0 < int(end) < int(begin) else ""))
    if os.path.exists("/run/modprobe.d/00-tgos-module-blacklist.conf"):
        say("its file:", " / ".join(open("/run/modprobe.d/00-tgos-module-blacklist.conf").read().splitlines()))
    say("udevadm settle:", run("udevadm", "settle", "--timeout=100"))
    say("after udev: e1000e is", loaded("e1000e"))
    say("modprobe -b, as the kernel's own requests by alias:", run("modprobe", "-b", next(open(f).read().strip() for f in glob.glob("/sys/bus/pci/devices/*/modalias") if "d000010D3" in open(f).read())), "->", loaded("e1000e"))
    say("modprobe e1000e:", run("modprobe", "e1000e"), "->", loaded("e1000e"))
    say("modprobe wireguard, which needs udp_tunnel:", run("modprobe", "wireguard"), "-> wireguard", loaded("wireguard") + ", udp_tunnel", loaded("udp_tunnel"))
    folder = "/usr/lib/modules/" + os.uname().release
    say("insmod e1000e.ko:", run("insmod", glob.glob(folder + "/**/e1000e.ko*", recursive=True)[0]), "->", loaded("e1000e"))
    say("THE END")
finally:
    time.sleep(0.5)
    open("/proc/sysrq-trigger", "w").write("o")
    time.sleep(60)
'''
TARGET = b"[Unit]\nRequires=sysinit.target\nWants=the-test.service\n"
SERVICE = b"[Unit]\nDefaultDependencies=no\nAfter=sysinit.target\n[Service]\nType=oneshot\nExecStart=/usr/bin/python3 -I /the-test.py\n"

root, more = BASE / "usr", {}
def add(path, to=None):                                             # a program of the base with the libraries it needs
    real = path.resolve() if path.is_symlink() else path
    more[to or str(path.relative_to(BASE))] = real
    said = subprocess.run([root / "lib64/ld-linux-x86-64.so.2", "--library-path", f"{root}/lib64:{root}/lib64/systemd", "--list", real], capture_output=True, text=True).stdout
    more.update({f"usr/lib64/{Path(p).name}": Path(p) for p in re.findall(r"=> (/\S+)", said)})
for name in ("kmod", "bash", "false", "udevadm", "mkdir", "systemctl"):
    add(root / "bin" / name)
for name in ("modprobe", "insmod"):
    more[f"usr/bin/{name}"] = root / "bin/kmod"
for name in ("systemd", "systemd-executor"):
    add(root / "lib/systemd" / name)
more |= {"usr/bin/sh": root / "bin/bash", "bin/sh": root / "bin/bash", "usr/lib/systemd/systemd-udevd": root / "bin/udevadm"}
for lib in ("libkmod.so.2", "liblzma.so.5", "libzstd.so.1", "libcrypto.so.3", "libz.so.1", "libacl.so.1", "libblkid.so.1", "libmount.so.1", "libseccomp.so.2", "libselinux.so.1", "libpam.so.0", "libaudit.so.1"):   # opened when they are needed
    if (root / "lib64" / lib).exists():
        add(root / "lib64" / lib)
for unit in ("sysinit.target", "systemd-udevd.service", "systemd-udev-trigger.service", "systemd-udevd-kernel.socket", "systemd-udevd-varlink.socket"):
    more[f"usr/lib/systemd/system/{unit}"] = root / "lib/systemd/system" / unit
kernel, = (root / "lib/modules").glob("*/vmlinuz")
for pattern in ("modules.*", "**/e1000e.ko*", "**/wireguard.ko*", "**/udp_tunnel.ko*", "**/ip6_udp_tunnel.ko*", "**/libcurve25519.ko*"):
    more |= {str(f.relative_to(BASE)): f for f in kernel.parent.glob(pattern) if f.is_file()}
more["usr/lib/udev/rules.d/80-drivers.rules"] = root / "lib/udev/rules.d/80-drivers.rules"
more["usr/lib/modprobe.d/tgos-closed-hardware-access.conf"] = REPO / "image/files/usr/lib/modprobe.d/tgos-closed-hardware-access.conf"
ours = REPO / "image/files/usr/lib/dracut/modules.d/99tgos-pin"     # both files where module-setup.sh puts them
more |= {"usr/libexec/tgos-keep-blacklist": ours / "tgos-keep-blacklist.sh", "usr/lib/systemd/system/tgos-keep-blacklist.service": ours / "tgos-keep-blacklist.service"}
more |= {"etc/initrd-release": b"ID=test\n", "etc/passwd": b"root:x:0:0::/:/usr/bin/sh\n", "etc/group": b"root:x:0:\n", "etc/machine-id": b"", "the-test.py": TEST.encode(),
         "usr/lib/systemd/system/the-test.target": TARGET, "usr/lib/systemd/system/the-test.service": SERVICE}

BLOCKED, AFTER = "module_blacklist=e1000e,udp_tunnel", "module_blacklist=ryzen_smu,e1000e,udp_tunnel"
PROTECTED = "tgos.mode=protected lockdown=integrity module.sig_enforce=1 "
LINES = {"The line of 0.1.10, with a player's own word": BLOCKED + " without-the-unit",
         "TGOS's word behind it": BLOCKED + " module_blacklist=ryzen_smu without-the-unit",
         "TGOS's word behind it, and the unit tgos-keep-blacklist": BLOCKED + " module_blacklist=ryzen_smu",
         "TGOS's word alone, and the unit": "module_blacklist=ryzen_smu",
         "After K-6's command, without the unit": BLOCKED + " module_blacklist=ryzen_smu " + AFTER + " without-the-unit",
         "After K-6's command, General Mode": BLOCKED + " " + AFTER + " tgos.mode=general",
         "Not taken: the names in modprobe.blacklist=": "modprobe.blacklist=e1000e,udp_tunnel module_blacklist=ryzen_smu"}
with tempfile.TemporaryDirectory() as folder:
    archive = Path(folder, "initrd")
    small.initrd(BASE, archive, INIT.encode(), more)
    for title, words in LINES.items():
        said = subprocess.run(["qemu-system-x86_64", "-M", "q35", "-accel", "kvm", "-accel", "tcg,thread=multi", "-cpu", "max", "-smp", "2", "-m", "1500", "-nographic", "-no-reboot", "-nic", "none", "-device", "e1000e",
                               "-kernel", kernel, "-initrd", archive, "-append", f"console=ttyS0 quiet loglevel=4 panic=-1 systemd.show_status=0 systemd.log_level=err {'' if 'general' in words else PROTECTED}{words}"],
                              stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=500).stdout.decode(errors="replace").replace("\r", "")
        print(f"=== {title}\n{said[max(said.find('kernel 7'), 0):].strip()}\n", flush=True)
