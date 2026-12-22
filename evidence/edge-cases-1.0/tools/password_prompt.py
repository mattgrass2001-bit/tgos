#!/usr/bin/env python3
"""Leave the disk's password prompt alone for hours, then type the password (the owner's edge cases 1.2 and 11.7).

  sudo python3 password_prompt.py KERNEL INITRAMFS HOURS[s] [MORE KERNEL PARAMETERS]

VIRTUAL: QEMU without KVM starts TGOS's own kernel and initramfs (image/build/build-initramfs.sh, run in the unpacked base) with a small
LUKS disk made here. There is no TGOS on that disk: what is shown is that the prompt still takes the password and that the file system
behind it is mounted. HOURS with an "s", as in 12s (**[UNTESTED]**: no such run has ended yet): the VM's own clock skips the time in which nothing runs, and each instruction takes 32 ns of it (QEMU's
-icount with sleep=off), so that twelve hours pass for the kernel and for systemd's timers, and two or three for you. The start itself then takes long by
that clock, so systemd's default limits for devices to appear and for units to start are raised to 12 h with kernel parameters (limits that a unit
sets itself stay, and the run without "s" changes none). Needs qemu-system-x86_64, qemu-utils, cryptsetup and e2fsprogs. Writes only into a new folder in /tmp.
"""
import re
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

kernel, initramfs, skip, hours, more = sys.argv[1], sys.argv[2], sys.argv[3].endswith("s"), float(sys.argv[3].rstrip("s")), " ".join(sys.argv[4:])
D = Path(tempfile.mkdtemp(prefix="prompt-"))
ROOT, PASSWORD = "11111111-2222-4333-8444-555555555555", "correct horse 9"


def sh(*cmd):
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, text=True).stdout


for d in ("proc", "sys", "dev", "run", "etc", "usr", "var", "tmp"):
    (D / "in" / d).mkdir(parents=True)
(D / "pass").write_text(PASSWORD)
sh("mke2fs", "-q", "-t", "ext4", "-U", ROOT, "-d", D / "in", D / "inner.img", "256M")
sh("qemu-img", "convert", "-f", "raw", "-O", "luks", "--object", f"secret,id=s,file={D}/pass,format=raw", "-o", "key-secret=s,iter-time=10",
   D / "inner.img", D / "luks.img")
luks = sh("cryptsetup", "luksUUID", D / "luks.img").strip()
pc = subprocess.Popen([
    "qemu-system-x86_64", "-M", "q35", "-cpu", "max", "-m", "3G", "-accel", "tcg", "-display", "none", "-no-reboot", "-net", "none",
    "-kernel", kernel, "-initrd", initramfs, "-append",
    f"rd.luks.uuid=luks-{luks} root=UUID={ROOT} rw console=ttyS0 plymouth.enable=0 systemd.show_status=1 {'systemd.default_device_timeout_sec=43200 systemd.default_timeout_start_sec=43200 ' if skip else ''}{more}",
    "-drive", f"if=virtio,format=raw,file={D}/luks.img", *(["-icount", "shift=5,sleep=off", "-rtc", "clock=vm"] if skip else []),
    "-chardev", f"socket,id=s,path={D}/serial,server=on,wait=off,logfile={D}/serial.log", "-serial", "chardev:s"])
time.sleep(2)
port = socket.socket(socket.AF_UNIX)
port.connect(str(D / "serial"))
port.setblocking(False)


def said():
    return re.sub(r"\x1b\[[0-9;]*[A-Za-z]|\r", "", (D / "serial.log").read_bytes().decode(errors="replace"))


def wait(what, limit):
    until = time.time() + limit
    while pc.poll() is None and time.time() < until:
        try:
            port.recv(65536)
        except BlockingIOError:
            pass
        if re.search(what, said()):
            return True
        time.sleep(1)
    return False


def waited():
    """How long the longest job runs already, in seconds, as systemd says on the console: "(11h 59min 58s / no limit)"."""
    found = re.findall(r"\((?:(\d+)d )?(?:(\d+)h ?)?(?:(\d+)min ?)?(?:(\d+)s)? / ", said()[-20000:])
    return max((int(d or 0) * 86400 + int(h or 0) * 3600 + int(m or 0) * 60 + int(s or 0) for d, h, m, s in found), default=0)


try:
    print(f"kernel parameters: {more or 'none added'}")
    assert wait(r"Please enter passphrase", 1800), "no prompt"
    asked = time.time()
    print("the prompt is there", flush=True)
    if skip:
        while waited() < hours * 3600 and pc.poll() is None:
            wait(r"no such line", 5)
        print(f"after {waited() / 3600:.2f} h by the VM's own clock ({(time.time() - asked) / 60:.0f} minutes here) ", end="")
    else:
        wait(r"no such line", hours * 3600)
        print(f"after {(time.time() - asked) / 3600:.2f} h ", end="")
    print("the PC " + ("still waits" if pc.poll() is None else "has stopped"))
    for job in dict.fromkeys(re.findall(r"Job (\S+?) ?start running \([^/]*/ ([^)]*)\)", said())):
        print(f"  systemd: job {job[0]} running, limit: {job[1]}")
    for word in ("Timed out", "emergency", "Emergency", "Could not boot", "DEPEND"):
        assert word not in said(), word
    port.sendall(PASSWORD.encode() + b"\r")
    ok = wait(r"(Mounted|Reached target) \S*(sysroot|initrd-root-fs)", 300)
    print("the password was taken and the file system behind it is mounted" if ok else "NOT mounted 300 s after the password")
    print(*[ln for ln in said().splitlines() if re.search(r"cryptsetup@\S* *\.*$|Local Encrypted|initrd-root-fs|sysroot", ln)][-6:], sep="\n")
    sys.exit(not ok)
finally:
    pc.kill()
