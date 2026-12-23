#!/usr/bin/python3 -I
"""The first program in the small VM of evidence/fixes/usb-while-locked/small-vm/run.py with "card": SD cards come to and leave a slot while the stand-in for the screen is open or locked, and it looks whether the kernel makes
a disk of them. Making one reads the card."""
import ctypes
import json
import os
import re
import signal
import socket
import subprocess
import threading
import time
import traceback
from pathlib import Path

libc = ctypes.CDLL(None, use_errno=True)
os.environ["PATH"] = "/usr/bin"
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp"), ("tmpfs", "/run"), ("tmpfs", "/etc")):
    os.makedirs(where, exist_ok=True)
    libc.mount(b"none", where.encode(), kind.encode(), 0, None)
CARDS, PROGRAM = Path("/sys/bus/mmc"), "/usr/libexec/tgos/tgos-devices-while-locked"
MEDIA = Path("/sys/module/block/parameters/events_dfl_poll_msecs")
FAILED = []


def host(what: str, wait: float, **arguments) -> None:
    print("HOST:", what, json.dumps(arguments), flush=True)
    time.sleep(wait)


def put_in(card: int, where: str = "card") -> None:
    host("blockdev-insert-medium", 0.2, id=where, **{"node-name": f"c{card}"})
    if where == "reader":
        host("blockdev-close-tray", 0, id=where)
    time.sleep(10 if where == "reader" else 4)                                  # QEMU tells the kernel of a new card in three steps, one each time that it is asked


def take_out(where: str = "card") -> None:
    if where == "reader":                                                       # QEMU gives every disk that can be changed a tray
        host("blockdev-open-tray", 0.2, id=where, force=True)
    host("blockdev-remove-medium", 4, id=where)


def screen(is_open: bool) -> None:
    (Path("/tmp/open").touch if is_open else Path("/tmp/open").unlink)()
    time.sleep(4)


def sleep(title: str, *while_asleep) -> None:
    """The kernel's own test of sleeping: programs and devices really sleep, and the processor waits for six seconds."""
    print(f"-- {title}\nASLEEP:", json.dumps(while_asleep), flush=True)
    before = Path("/sys/power/suspend_stats/success").read_text()
    Path("/sys/power/state").write_text("freeze")
    time.sleep(6)
    if int(Path("/sys/power/suspend_stats/success").read_text()) != int(before) + 1:
        FAILED.append("no sleep")
        print("FAILED the VM did not sleep", flush=True)


def check(says: str, wanted: str, by_itself: str) -> None:
    """The driver of the card in the slot and the size of its disk, "-" for a card without a driver, or nothing."""
    got = [(c / "driver").readlink().name if (c / "driver").exists() else "-" for c in (CARDS / "devices").iterdir()]
    disks = [f"{int((d / 'size').read_text()) >> 11} MB" for d in Path("/sys/block").glob("mmcblk*")]
    switches = {(Path("/sys/bus") / bus / "drivers_autoprobe").read_text().strip() for bus in ("mmc", "sdio")}
    good = " ".join(got + disks) == wanted and switches == {by_itself}
    if not good:
        FAILED.append(says)
    print("PASS" if good else "FAILED", says, "|", " ".join(got + disks) or "nothing", "" if switches == {by_itself} else f"| the switches are at {switches}", flush=True)


def udev() -> None:
    """What udev does for a disk that is new or whose card has changed: it opens it (its own blkid), and the kernel reads the partition table. The kernel tells of the next card only after that."""
    news = socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15)
    news.bind((0, 1))
    names = [d.name.encode() for d in Path("/sys/block").glob("sd*")]
    while True:
        for name in names:
            try:
                os.close(os.open(b"/dev/" + name, os.O_RDONLY | os.O_NONBLOCK))
            except OSError:                                                     # no card
                pass
        said = news.recv(1 << 16)
        names = re.findall(rb"\0DEVNAME=(sd[a-z]+)\0", said) if b"DISK_MEDIA_CHANGE=1" in said else []


def reader(says: str, wanted: str, asks: str) -> None:
    """The size of the card in the USB reader, as the kernel knows it, how often the kernel has read it, and how often it asks for a new one: all readers, and this one if it has an interval of its own. In a locked PC nothing is read."""
    disk = next(d for d in Path("/sys/block").glob("sd*") if "usb" in str(d.resolve()))
    size, reads, often = int((disk / "size").read_text()) >> 11, int((disk / "stat").read_text().split()[0]), f"{MEDIA.read_text().strip()}/{(disk / 'events_poll_msecs').read_text().strip()}"
    good = f"{size} MB" == wanted and often == asks and (asks.startswith("2000") or reads == reader.reads)
    reader.reads = reads
    if not good:
        FAILED.append(says)
    print("PASS" if good else "FAILED", says, "|", f"{size} MB, {reads} reads so far, asks every {often} ms", flush=True)


def load(*names: str) -> None:
    for name in names:
        assert libc.syscall(313, fd := os.open(f"/{name}.ko", os.O_RDONLY), b"", 0) == 0, (name, os.strerror(ctypes.get_errno()))          # finit_module; udev is not here to load it
        os.close(fd)


try:
    print("kernel", os.uname().release, flush=True)
    Path("/sys/power/pm_test").write_text("devices")
    Path("/sys/module/suspend/parameters/pm_test_delay").write_text("6")
    screen(True)
    program = subprocess.Popen([PROGRAM])
    time.sleep(3)
    load("mmc_core", "rpmb-core", "mmc_block", "sdhci", "sdhci-uhs2", "cqhci", "sdhci-pci")
    time.sleep(2)
    put_in(1)
    check("screen open: a card works", "mmcblk 64 MB", "1")
    says = {f: (next((CARDS / "devices").iterdir()) / f).read_text().strip() for f in ("cid", "csd", "type")}
    if not all(says.values()):
        FAILED.append("attributes")
    print("PASS" if all(says.values()) else "FAILED", "the kernel has what the program reads of a card |", says, flush=True)
    screen(False)
    check("locked: it goes on", "mmcblk 64 MB", "0")
    take_out()
    check("locked: it is taken out", "", "0")
    put_in(2)
    check("locked: another one waits", "-", "0")
    take_out()
    put_in(1)
    check("locked: the first one comes back, and works", "mmcblk 64 MB", "0")
    take_out()
    put_in(2)
    screen(True)
    check("unlocked: the other one works", "mmcblk 128 MB", "1")
    take_out()
    screen(False)
    program.kill()
    program.wait()
    put_in(1)
    check("the program was killed: nothing gets a driver meanwhile", "-", "0")
    program = subprocess.Popen([PROGRAM])
    time.sleep(6)
    check("started again it goes on from there: a card that was here before works", "mmcblk 64 MB", "0")
    sleep("locked, and nobody touches the card", )
    check("after the sleep it works", "mmcblk 64 MB", "0")
    program.terminate()
    program.wait()
    time.sleep(2)
    check("the program is stopped: everything as before", "mmcblk 64 MB", "1")
    take_out()
    screen(True)
    threading.Thread(target=udev, daemon=True).start()
    MEDIA.write_text("2000")                                                    # as udev does it on a whole system (60-block.rules)
    program = subprocess.Popen([PROGRAM])
    time.sleep(3)
    take_out("reader")
    put_in(3, "reader")
    reader("screen open: the kernel sees a card in a USB reader", "64 MB", "2000/-1")
    screen(False)
    reader("locked: only this reader is asked, because a card is in it", "64 MB", "0/499")
    program.kill()
    program.wait()
    program = subprocess.Popen([PROGRAM])
    time.sleep(6)
    reader("the program was killed and started again: the same", "64 MB", "0/499")
    host("block_resize", 4, **{"node-name": "c3", "size": 65 << 20})              # QEMU's reader then says "maybe changed", as others do after a sleep
    reader.reads += 1
    reader("locked: the reader says that something has changed, with the same card in it. It is still asked", "65 MB", "0/499")
    take_out("reader")
    reader("locked: the card is taken out, and the kernel knows it. The reader is not asked any more", "0 MB", "0/-1")
    put_in(4, "reader")
    reader("locked: another card is put in, and the kernel reads nothing", "0 MB", "0/-1")
    program.kill()
    program.wait()
    program = subprocess.Popen([PROGRAM])
    time.sleep(6)
    reader("the program was killed and started again: the same", "0 MB", "0/-1")
    screen(True)
    reader("unlocked: the kernel sees the other card", "128 MB", "2000/-1")
    take_out("reader")
    screen(False)
    reader("locked with an empty reader: it is not asked", "0 MB", "0/-1")
    put_in(3, "reader")
    reader("locked: a card is put in, and the kernel reads nothing", "0 MB", "0/-1")
    program.terminate()
    program.wait()
    time.sleep(3)
    reader("the program is stopped: as before", "64 MB", "2000/-1")
    take_out("reader")
    put_in(4, "reader")
    reader("without the program the kernel reads a new card at once", "128 MB", "2000/-1")
    print("checks failed:", len(FAILED), flush=True)
except Exception:
    traceback.print_exc()
    time.sleep(1)                                                               # until the serial port has said it
finally:
    libc.sync()
    libc.reboot(0x4321FEDC)
