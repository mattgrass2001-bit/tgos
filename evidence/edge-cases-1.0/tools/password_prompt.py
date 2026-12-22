#!/usr/bin/env python3
"""Leave the disk's password prompt alone for hours, then type the password (the owner's edge cases 1.2 and 11.7).

  sudo python3 password_prompt.py KERNEL INITRAMFS HOURS [MORE KERNEL PARAMETERS]
  sudo python3 password_prompt.py --part FOLDER HOURS ALL_HOURS [KERNEL INITRAMFS [MORE KERNEL PARAMETERS]]

VIRTUAL: QEMU without KVM starts TGOS's own kernel and initramfs (image/build/build-initramfs.sh, run in the unpacked base) with a small
LUKS disk made here. There is no TGOS on that disk: what is shown is that the prompt still takes the password and that the file system
behind it is mounted. Needs qemu-system-x86_64, qemu-utils, cryptsetup and e2fsprogs. Writes only into a new folder in /tmp. The VM's clock is
this machine's: a clock that skips the idle time (QEMU's -icount) was tried in five runs, and none was usable.

--part: GitHub ends a job after six hours. The VM then stands still, its memory and its disk are kept in FOLDER, and the next part goes on with
them on another machine; the VM does not notice, and only the hours in which it runs are counted. The part in which ALL_HOURS are full types the
password. KERNEL and INITRAMFS are for the first part. .github/workflows/lab-long.yml does this.
"""
import json
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

if sys.argv[1] == "--part":
    D, part, hours, first = Path(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4]), sys.argv[5:]
    D.mkdir(parents=True, exist_ok=True)
else:
    first, D = sys.argv[1:3] + sys.argv[4:], Path(tempfile.mkdtemp(prefix="prompt-"))
    part = hours = float(sys.argv[3])
KEPT = D / "kept.json"                                   # the hours so far and the kernel's parameters
goes_on = json.loads(KEPT.read_text()) if KEPT.exists() else None
ROOT, PASSWORD = "11111111-2222-4333-8444-555555555555", "correct horse 9"


def sh(*cmd):
    return subprocess.run([str(c) for c in cmd], check=True, capture_output=True, text=True).stdout


if not goes_on:
    kernel, initramfs, more = first[0], first[1], " ".join(first[2:])
    for d in ("proc", "sys", "dev", "run", "etc", "usr", "var", "tmp"):
        (D / "in" / d).mkdir(parents=True)
    (D / "pass").write_text(PASSWORD)
    sh("mke2fs", "-q", "-t", "ext4", "-U", ROOT, "-d", D / "in", D / "inner.img", "256M")
    sh("qemu-img", "convert", "-f", "raw", "-O", "luks", "--object", f"secret,id=s,file={D}/pass,format=raw", "-o", "key-secret=s,iter-time=10",
       D / "inner.img", D / "luks.img")
    luks = sh("cryptsetup", "luksUUID", D / "luks.img").strip()
    for name, file in (("kernel", kernel), ("initramfs", initramfs)):
        shutil.copyfile(file, D / name)
    goes_on = {"hours": 0.0, "parts": 0, "append": f"rd.luks.uuid=luks-{luks} root=UUID={ROOT} rw console=ttyS0 plymouth.enable=0 systemd.show_status=1 {more}"}
    print(f"kernel parameters: {more or 'none added'}")
pc = subprocess.Popen([
    "qemu-system-x86_64", "-M", "pc-q35-8.2", "-cpu", "max", "-m", "3G", "-accel", "tcg", "-display", "none", "-no-reboot", "-net", "none",
    "-kernel", D / "kernel", "-initrd", D / "initramfs", "-append", goes_on["append"],
    "-drive", f"if=virtio,format=raw,file={D}/luks.img", "-qmp", f"unix:{D}/qmp,server=on,wait=off",
    "-chardev", f"socket,id=s,path={D}/serial,server=on,wait=off,logfile={D}/serial.log,logappend=on", "-serial", "chardev:s",
    *(["-incoming", f"exec:zstd -dc {D}/memory.zst"] if goes_on["parts"] else [])])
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


def qmp(*commands):
    """The answers to these commands of QEMU's monitor."""
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(str(D / "qmp"))
        f = s.makefile("rw")
        f.readline()
        answers = []
        for c in ({"execute": "qmp_capabilities"}, *commands):
            f.write(json.dumps(c) + "\n")
            f.flush()
            while not {"return", "error"} & (answer := json.loads(f.readline())).keys():
                pass
            answers.append(answer)
        return answers[1:]


def until(query, field, value, limit=900):
    end = time.time() + limit
    while (now := qmp({"execute": query})[0]["return"].get(field)) != value:
        assert now != "failed" and time.time() < end, f"{query}: {field} is {now}, not {value}"
        time.sleep(1)


try:
    if goes_on["parts"]:
        KEPT.unlink()
        until("query-status", "status", "paused")            # its memory is here again, and it stands still as it was left
        qmp({"execute": "cont"})
        until("query-status", "status", "running")
        print(f"part {goes_on['parts'] + 1}: the VM runs again, with {goes_on['hours']:.2f} h so far")
    else:
        assert wait(r"Please enter passphrase", 1800), "no prompt"
        print("the prompt is there", flush=True)
    asked = time.time()
    left = hours - goes_on["hours"]
    wait(r"no such line", min(part, left) * 3600)
    goes_on = goes_on | {"hours": goes_on["hours"] + (time.time() - asked) / 3600, "parts": goes_on["parts"] + 1}
    print(f"after {goes_on['hours']:.2f} h ", end="")
    print("the PC " + ("still waits" if pc.poll() is None else "has stopped"))
    for job in dict.fromkeys(re.findall(r"Job (\S+?) ?start running \([^/]*/ ([^)]*)\)", said())):
        print(f"  systemd: job {job[0]} running, limit: {job[1]}")
    for word in ("Timed out", "emergency", "Emergency", "Could not boot", "DEPEND"):
        assert word not in said(), word
    if part < left:                                      # not this part: the VM stands still, and its memory is kept
        qmp({"execute": "stop"}, {"execute": "migrate-set-parameters", "arguments": {"max-bandwidth": 1 << 40}},
            {"execute": "migrate", "arguments": {"uri": f"exec:zstd -q -f -T0 -o {D}/memory.zst"}})
        until("query-migrate", "status", "completed")
        KEPT.write_text(json.dumps(goes_on))
        print(f"kept for the next part: {(D / 'memory.zst').stat().st_size >> 20} MB of memory")
        sys.exit(0)
    port.sendall(PASSWORD.encode() + b"\r")
    ok = wait(r"(Mounted|Reached target) \S*(sysroot|initrd-root-fs)", 300)
    print("the password was taken and the file system behind it is mounted" if ok else "NOT mounted 300 s after the password")
    print(*[ln for ln in said().splitlines() if re.search(r"cryptsetup@\S* *\.*$|Local Encrypted|initrd-root-fs|sysroot", ln)][-6:], sep="\n")
    sys.exit(not ok)
finally:
    pc.kill()
