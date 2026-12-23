#!/usr/bin/python3 -I
"""The first program in the small VM of evidence/fixes/usb-while-locked/small-vm/run.py with "pci": devices come to and leave slots of PCI Express, as at a Thunderbolt socket, while the stand-in for the screen is open or
locked, and it looks which driver of the kernel each of them has."""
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
PCI, PROGRAM = Path("/sys/bus/pci"), "/usr/libexec/tgos/tgos-devices-while-locked"
FAILED = []


def host(what: str, wait: float, **arguments) -> None:
    print("HOST:", what, json.dumps(arguments), flush=True)
    time.sleep(wait)


def add(driver: str, slot: int, **more) -> None:
    host("device_add", 4, driver=driver, id=f"in{slot}", bus=f"rp{slot}", **more)


def gone(slot: int) -> None:
    host("device_del", 9, id=f"in{slot}")                                       # the kernel waits five seconds after the button at the slot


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


def drivers() -> dict:
    """Of the device in each slot. The slot is the port above it."""
    found = {}
    for d in (PCI / "devices").iterdir():
        port = d.resolve().parent
        if (port / "slot").exists() or (port / "driver").exists() and (port / "driver").readlink().name == "pcieport":
            slot = next((s.name for s in (PCI / "slots").iterdir() if (s / "address").read_text().strip() == d.name.rpartition(".")[0]), "?")
            found[slot] = (d / "driver").readlink().name if (d / "driver").exists() else "-"
    return dict(sorted(found.items()))


def usb() -> list:
    return sorted((p / "driver").readlink().name if (p / "driver").exists() else "-" for p in Path("/sys/bus/usb/devices").glob("*-*:*") if "-0:" not in p.name)


def check(says: str, wanted: dict, by_itself: str, behind: list = []) -> None:
    got, switch = drivers(), (PCI / "drivers_autoprobe").read_text().strip()
    good = got == {str(slot): name for slot, name in wanted.items()} and switch == by_itself and usb() == behind
    if not good:
        FAILED.append(says)
    print("PASS" if good else "FAILED", says, "|", ", ".join(f"slot {s}: {n}" for s, n in got.items()), f"| behind the USB controller: {' '.join(usb())}" if usb() else "", "" if switch == by_itself else f"| the switch is {switch}", flush=True)


def load() -> None:
    assert libc.syscall(313, fd := os.open("/e1000e.ko", os.O_RDONLY), b"", 0) == 0, os.strerror(ctypes.get_errno())          # finit_module; udev is not here to load it
    os.close(fd)


try:
    print("kernel", os.uname().release, flush=True)
    Path("/sys/power/pm_test").write_text("devices")
    Path("/sys/module/suspend/parameters/pm_test_delay").write_text("6")
    load()
    screen(True)
    program = subprocess.Popen([PROGRAM])
    time.sleep(3)
    add("nvme", 1, drive="d1", serial="ONE")
    add("e1000e", 2)
    check("screen open: an SSD and a network card work", {1: "nvme", 2: "e1000e"}, "1")
    screen(False)
    check("locked: what is there goes on", {1: "nvme", 2: "e1000e"}, "0")
    add("nvme", 3, drive="d2", serial="TWO")
    check("locked: a second SSD waits", {1: "nvme", 2: "e1000e", 3: "-"}, "0")
    add("qemu-xhci", 4)
    host("device_add", 2, driver="usb-kbd", id="keys", bus="in4.0")
    host("device_add", 3, driver="usb-ccid", id="reader", bus="in4.0")
    check("locked: a USB controller, as in a dock, works, and a keyboard at it. A card reader there waits", {1: "nvme", 2: "e1000e", 3: "-", 4: "xhci_hcd"}, "0", ["-", "usbhid"])
    gone(2)
    check("locked: the network card is pulled out", {1: "nvme", 3: "-", 4: "xhci_hcd"}, "0", ["-", "usbhid"])
    add("e1000e", 2)
    check("locked: it comes back to its slot and works", {1: "nvme", 2: "e1000e", 3: "-", 4: "xhci_hcd"}, "0", ["-", "usbhid"])
    add("e1000e", 5)
    check("locked: one like it in another slot waits", {1: "nvme", 2: "e1000e", 3: "-", 4: "xhci_hcd", 5: "-"}, "0", ["-", "usbhid"])
    assert libc.syscall(176, b"e1000e", 0) == 0                                 # delete_module
    load()
    time.sleep(2)
    check("locked: the network card's driver is taken out and loaded again: the one that was there has it, the other one waits", {1: "nvme", 2: "e1000e", 3: "-", 4: "xhci_hcd", 5: "-"}, "0", ["-", "usbhid"])
    screen(True)
    ALL = {1: "nvme", 2: "e1000e", 3: "nvme", 4: "xhci_hcd", 5: "e1000e"}
    check("unlocked: everything works", ALL, "1", ["-", "usbhid"])
    screen(False)
    sleep("locked, and during the sleep somebody plugs in a network card", ["device_add", {"driver": "e1000e", "id": "in6", "bus": "rp6"}])
    check("what was there works after the sleep, and the new card waits", ALL | {6: "-"}, "0", ["-", "usbhid"])
    program.kill()
    program.wait()
    gone(2)
    add("e1000e", 2)
    check("the program was killed: nothing gets a driver meanwhile", ALL | {2: "-", 6: "-"}, "0", ["-", "usbhid"])
    program = subprocess.Popen([PROGRAM])
    time.sleep(6)
    check("started again it goes on from there: what is known works, the new card waits", ALL | {6: "-"}, "0", ["-", "usbhid"])
    screen(True)
    gone(5)
    del ALL[5]
    ALL[6] = "e1000e"
    check("unlocked, and a card is pulled out", ALL, "1", ["-", "usbhid"])
    program.send_signal(signal.SIGSTOP)                                         # the PC is locked and asleep before the program hears of either
    screen(False)
    add("nvme", 5, serial="THREE")
    check("the program does not run, and an SSD gets its driver", ALL | {5: "nvme"}, "1", ["-", "usbhid"])
    program.send_signal(signal.SIGCONT)
    time.sleep(4)
    check("the program goes on, and takes it away", ALL | {5: "-"}, "0", ["-", "usbhid"])
    program.terminate()
    program.wait()
    time.sleep(2)
    check("it is stopped, and lets everything in", ALL | {5: "nvme"}, "1", ["-", "usbhid"])
    print("checks failed:", len(FAILED), flush=True)
except Exception:
    traceback.print_exc()
    time.sleep(1)                                                               # until the serial port has said it
finally:
    libc.sync()
    libc.reboot(0x4321FEDC)
