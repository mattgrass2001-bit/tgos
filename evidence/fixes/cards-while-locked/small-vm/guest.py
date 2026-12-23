#!/usr/bin/python3 -I
"""The first program in the small VM of evidence/fixes/usb-while-locked/small-vm/run.py with "card": SD cards come to and leave a slot while the stand-in for the screen is open or locked, and it looks whether the kernel makes
a disk of them. Making one reads the card."""
import ctypes
import json
import os
import signal
import subprocess
import time
import traceback
from pathlib import Path

libc = ctypes.CDLL(None, use_errno=True)
os.environ["PATH"] = "/usr/bin"
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp"), ("tmpfs", "/run"), ("tmpfs", "/etc")):
    os.makedirs(where, exist_ok=True)
    libc.mount(b"none", where.encode(), kind.encode(), 0, None)
CARDS, PROGRAM = Path("/sys/bus/mmc"), "/usr/libexec/tgos/tgos-devices-while-locked"
FAILED = []


def host(what: str, wait: float, **arguments) -> None:
    print("HOST:", what, json.dumps(arguments), flush=True)
    time.sleep(wait)


def put_in(card: int) -> None:
    host("blockdev-insert-medium", 4, id="card", **{"node-name": f"c{card}"})


def take_out() -> None:
    host("blockdev-remove-medium", 4, id="card")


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
    print("checks failed:", len(FAILED), flush=True)
except Exception:
    traceback.print_exc()
    time.sleep(1)                                                               # until the serial port has said it
finally:
    libc.sync()
    libc.reboot(0x4321FEDC)
