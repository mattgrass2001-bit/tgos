#!/usr/bin/python3 -I
"""The first program in the small VM: it plugs devices in, locks and unlocks the stand-in for the screen, and looks which driver of the kernel has each part of each device."""
import ctypes
import json
import os
import subprocess
import time
from pathlib import Path

libc = ctypes.CDLL(None, use_errno=True)
os.environ["PATH"] = "/usr/bin"
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp"), ("tmpfs", "/run"), ("tmpfs", "/etc")):
    os.makedirs(where, exist_ok=True)
    libc.mount(b"none", where.encode(), kind.encode(), 0, None)
USB, PROGRAM = Path("/sys/bus/usb"), "/usr/libexec/tgos/tgos-usb-while-locked"
FAILED = []


def host(what: str, **arguments) -> None:
    print("HOST:", what, json.dumps(arguments), flush=True)
    time.sleep(2.5)


def add(driver: str, id: str, port: str, **more) -> None:
    host("device_add", driver=driver, id=id, bus="x.0", port=port, **more)


def gone(id: str) -> None:
    host("device_del", id=id)


def screen(is_open: bool) -> None:
    (Path("/tmp/open").touch if is_open else Path("/tmp/open").unlink)()
    time.sleep(1.5)


def drivers() -> dict:
    """The port of each device below the controller, and the drivers of its parts."""
    found = {}
    for part in sorted((USB / "devices").glob("*-*:*")):
        if "-0:" not in part.name:
            found.setdefault(part.name.partition(":")[0].partition("-")[2], []).append((part / "driver").readlink().name if (part / "driver").exists() else "-")
    return {port: " ".join(names) for port, names in found.items()}


def check(says: str, **wanted) -> None:
    got, wanted = drivers(), {port.lstrip("p").replace("_", "."): names for port, names in wanted.items()}
    good = got == wanted and (USB / "drivers_autoprobe").read_text() == "1\n"
    if not good:
        FAILED.append(says)
    print("PASS" if good else "FAILED", says, "|", ", ".join(f"port {p}: {n}" for p, n in got.items()), flush=True)


try:
    print("kernel", os.uname().release, flush=True)
    time.sleep(1)
    screen(True)
    add("usb-mouse", "mouse", "1")
    program = subprocess.Popen([PROGRAM])
    time.sleep(2)
    add("usb-storage", "one", "2", drive="d1", serial="ONE")
    check("screen open: a mouse and a disk work", p1="usbhid", p2="usb-storage")
    screen(False)
    check("locked: what is there goes on", p1="usbhid", p2="usb-storage")
    add("usb-storage", "two", "3", drive="d2", serial="TWO")
    check("locked: a second disk waits", p1="usbhid", p2="usb-storage", p3="-")
    add("usb-kbd", "keys", "4")
    check("locked: a keyboard works", p1="usbhid", p2="usb-storage", p3="-", p4="usbhid")
    (USB / "drivers/usb-storage/new_id").write_text("0627 0001")                  # QEMU's own mouse has these numbers
    add("usb-mouse", "liar", "5")
    check("locked: a mouse with numbers that the disks' driver takes goes to the keyboards' driver", p1="usbhid", p2="usb-storage", p3="-", p4="usbhid", p5="usbhid")
    add("usb-hub", "hub", "6")
    add("usb-kbd", "far", "6.1")
    check("locked: a hub works, and a keyboard behind it", p1="usbhid", p2="usb-storage", p3="-", p4="usbhid", p5="usbhid", p6="hub", p6_1="usbhid")
    gone("one")
    check("locked: the first disk is pulled out", p1="usbhid", p3="-", p4="usbhid", p5="usbhid", p6="hub", p6_1="usbhid")
    add("usb-storage", "one", "2", drive="d1", serial="ONE")
    check("locked: it comes back at its port and works", p1="usbhid", p2="usb-storage", p3="-", p4="usbhid", p5="usbhid", p6="hub", p6_1="usbhid")
    gone("one")
    add("usb-storage", "one", "2", drive="d1", serial="OTHER")
    check("locked: a disk with another serial number at that port waits", p1="usbhid", p2="-", p3="-", p4="usbhid", p5="usbhid", p6="hub", p6_1="usbhid")
    print("waiting:", Path("/run/tgos-usb/held").read_text().split(), flush=True)
    screen(True)
    check("unlocked: everything works", p1="usbhid", p2="usb-storage", p3="usb-storage", p4="usbhid", p5="usbhid", p6="hub", p6_1="usbhid")
    screen(False)
    gone("two")
    add("usb-storage", "two", "7", drive="d2", serial="TWO")
    check("locked again: the second disk at another port waits", p1="usbhid", p2="usb-storage", p4="usbhid", p5="usbhid", p6="hub", p6_1="usbhid", p7="-")
    program.kill()
    program.wait()
    subprocess.run([PROGRAM, "release"], check=True)
    time.sleep(1)
    check("the program was killed, and its way back lets everything in", p1="usbhid", p2="usb-storage", p4="usbhid", p5="usbhid", p6="hub", p6_1="usbhid", p7="usb-storage")
    print("checks failed:", len(FAILED), flush=True)
finally:
    libc.sync()
    libc.reboot(0x4321FEDC)
