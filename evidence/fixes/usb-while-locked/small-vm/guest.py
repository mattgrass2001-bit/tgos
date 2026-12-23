#!/usr/bin/python3 -I
"""The first program in the small VM: it plugs devices in, locks and unlocks the stand-in for the screen, and looks which driver of the kernel has each part of each device."""
import ctypes
import fcntl
import json
import os
import socket
import subprocess
import time
import traceback
from pathlib import Path

libc = ctypes.CDLL(None, use_errno=True)
os.environ["PATH"] = "/usr/bin"
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp"), ("tmpfs", "/run"), ("tmpfs", "/etc")):
    os.makedirs(where, exist_ok=True)
    libc.mount(b"none", where.encode(), kind.encode(), 0, None)
USB, PROGRAM = Path("/sys/bus/usb"), "/usr/libexec/tgos/tgos-devices-while-locked"
FAILED = []


def host(what: str, **arguments) -> None:
    print("HOST:", what, json.dumps(arguments), flush=True)
    time.sleep(1.8)


def add(driver: str, id: str, port: str, **more) -> None:
    host("device_add", driver=driver, id=id, bus="x.0", port=port, **more)


def gone(id: str) -> None:
    host("device_del", id=id)


def screen(is_open: bool) -> None:
    (Path("/tmp/open").touch if is_open else Path("/tmp/open").unlink)()
    time.sleep(4 if is_open else 1)                                             # the keyboards start again one after the other


def sleep(title: str, *while_asleep) -> None:
    """To sleep, and on again after QEMU has done this meanwhile. The kernel's own test of sleeping: programs and devices really sleep, and the processor waits for six seconds."""
    before = Path("/sys/power/suspend_stats/success").read_text()
    print(f"-- {title}\nASLEEP:", json.dumps(while_asleep), flush=True)
    Path("/sys/power/state").write_text("freeze")                                 # returns once everything is awake again
    time.sleep(4)
    if int(Path("/sys/power/suspend_stats/success").read_text()) != int(before) + 1:
        FAILED.append("no sleep")
        print("FAILED the VM did not sleep", flush=True)


def take(d: Path) -> int:
    """What a program does that wants the first part of a device for itself."""
    fd = os.open("/dev/bus/usb/%03d/%03d" % tuple(int((d / n).read_text()) for n in ("busnum", "devnum")), os.O_RDWR)
    try:
        fcntl.ioctl(fd, 0x8004550F, bytes(4))                                     # USBDEVFS_CLAIMINTERFACE
    except OSError:
        os.close(fd)
        raise
    return fd


def phones() -> None:
    """Whatever is at port 12 is an iPhone here. This does with it what 39-usbmuxd.rules, libusb and usbmuxd do: at each "add" it is set to no configuration; a program that knows it already (by its number) does no more.
    One that does not chooses a configuration and takes it, once. "remove" makes the program forget it."""
    d, known, mine = USB / "devices/1-12", "", None
    with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15) as news:
        news.bind((0, 1))
        while True:
            said = news.recv(1 << 16).split(b"\0")
            if not said[0].endswith(b"/1-12"):
                continue
            if said[0].startswith(b"remove@"):
                if mine is not None:
                    os.close(mine)
                known, mine = "", None
            elif said[0].startswith(b"add@"):
                (d / "bConfigurationValue").write_text("0")
                if known != (known := (d / "devnum").read_text()):
                    (d / "bConfigurationValue").write_text("1")
                    try:
                        mine = take(d)
                    except OSError as e:
                        print("the phone's program:", os.strerror(e.errno), flush=True)


def reader() -> str:
    """What a program gets that wants the card reader. The kernel has no driver for it: programs like those for fingerprint readers talk to such a device themselves."""
    for d in (USB / "devices").glob("*-*"):
        if ":" not in d.name and (d / "product").read_text().strip() == "QEMU USB CCID":
            try:
                os.close(take(d))
                return "it is theirs"
            except OSError as e:
                return os.strerror(e.errno)
    return "no reader"


def programs(says: str, wanted: str) -> None:
    if (got := reader()) != wanted:
        FAILED.append(says)
    print("PASS" if got == wanted else "FAILED", says, "|", got, flush=True)


def drivers() -> dict:
    """The port of each device below the controller, and the drivers of its parts."""
    found = {}
    for part in sorted((USB / "devices").glob("*-*:*")):
        if "-0:" not in part.name:
            names = [(p / "driver").readlink().name if (p / "driver").exists() else "-" for p in (part, *part.glob("0003:*"))]          # a HID device has a second driver, one level down
            found.setdefault(part.name.partition(":")[0].partition("-")[2], []).append(" ".join(names))
    return {port: " ".join(names) for port, names in found.items()}


def check(says: str, **wanted) -> None:
    got, wanted = drivers(), {port.lstrip("p").replace("_", "."): names for port, names in wanted.items()}
    good = got == wanted and (USB / "drivers_autoprobe").read_text() == "1\n"
    if not good:
        FAILED.append(says)
    print("PASS" if good else "FAILED", says, "|", ", ".join(f"port {p}: {n}" for p, n in got.items()), flush=True)


DISK = {"driver": "usb-storage", "bus": "x.0"}
ALL = {"p1": "usbhid cherry", "p2": "usb-storage", "p4": "cdc_ether cdc_ether", "p5": "-"}                 # what is there when the screen is locked: port 5 is the card reader
try:
    print("kernel", os.uname().release, flush=True)
    Path("/sys/power/pm_test").write_text("devices")
    Path("/sys/module/suspend/parameters/pm_test_delay").write_text("6")
    for module in ("/mii.ko", "/usbnet.ko", "/cdc_ether.ko", "/hid-cherry.ko"):
        assert libc.syscall(313, fd := os.open(module, os.O_RDONLY), b"", 0) == 0, module        # finit_module; udev is not here to load it
        os.close(fd)
    Path("/sys/bus/hid/drivers/cherry/new_id").write_text("3 0627 0001")           # one of the drivers for single models takes QEMU's mice and keyboards from now on
    screen(True)
    add("usb-mouse", "mouse", "1")
    program = subprocess.Popen([PROGRAM])
    time.sleep(2)
    add("usb-storage", "one", "2", drive="d1", serial="ONE")
    add("usb-net", "net", "4", netdev="n")
    add("usb-ccid", "reader", "5")
    check("screen open: a mouse, a disk, a network adapter and a card reader work", **ALL)
    programs("and a program can have the reader", "it is theirs")
    screen(False)
    check("locked: what is there goes on", **ALL)
    add("usb-storage", "two", "3", drive="d2", serial="TWO")
    check("locked: a second disk waits", **ALL, p3="-")
    add("usb-kbd", "keys", "6")
    check("locked: a keyboard works, with the plain driver", **ALL, p3="-", p6="usbhid hid-generic")
    (USB / "drivers/usb-storage/new_id").write_text("0627 0001")                  # QEMU's own mouse has these numbers
    add("usb-mouse", "liar", "7")
    check("locked: a mouse with numbers that the disks' driver takes goes to the keyboards' driver", **ALL, p3="-", p6="usbhid hid-generic", p7="usbhid hid-generic")
    add("usb-hub", "hub", "8")
    add("usb-kbd", "far", "8.1")
    ALL |= {"p6": "usbhid hid-generic", "p7": "usbhid hid-generic", "p8": "hub", "p8_1": "usbhid hid-generic"}
    check("locked: a hub works, and a keyboard behind it", **ALL, p3="-")
    gone("one")
    gone("net")
    add("usb-storage", "one", "2", drive="d1", serial="ONE")
    add("usb-net", "net", "4", netdev="n")
    check("locked: the first disk and the network adapter are pulled out and come back at their ports, and work", **ALL, p3="-")
    gone("one")
    add("usb-storage", "one", "2", drive="d1", serial="OTHER")
    check("locked: a disk with another serial number at that port waits", **(ALL | {"p2": "-"}), p3="-")
    gone("reader")
    add("usb-ccid", "reader", "9")
    programs("locked: a card reader at another port waits too, for programs", "No such device")
    print("waiting:", [name for name, _ in json.loads(Path("/run/tgos-devices/state").read_text())["held"]], flush=True)
    screen(True)
    del ALL["p5"]
    ALL |= {"p9": "-", "p6": "usbhid cherry", "p7": "usbhid cherry", "p8_1": "usbhid cherry"}
    check("unlocked: everything works, and the keyboards have their own driver", **ALL, p3="usb-storage")
    programs("the reader too", "it is theirs")

    screen(False)
    if not (phone := os.fork()):
        try:
            phones()
        finally:
            os._exit(1)
    add("usb-ccid", "phone", "12")
    check("locked: a phone waits, and its program could not take it", **ALL, p3="usb-storage", p12="-")
    screen(True)
    check("unlocked: its program has it", **ALL, p3="usb-storage", p12="usbfs")
    screen(False)
    check("locked: it keeps it", **ALL, p3="usb-storage", p12="usbfs")
    gone("phone")
    add("usb-ccid", "phone", "12")
    time.sleep(2)
    check("locked: the phone is pulled out and comes back, and its program could not take it", **ALL, p3="usb-storage", p12="-")
    screen(True)
    check("unlocked: its program has it", **ALL, p3="usb-storage", p12="usbfs")
    gone("phone")
    os.kill(phone, 9)
    screen(False)
    (USB / "devices/1-9/bConfigurationValue").write_text("1")
    time.sleep(1)
    programs("locked: the reader's configuration is chosen again, which makes its part anew, and a program can have it", "it is theirs")

    sleep("locked, to sleep and back")
    check("everything that was there works", **ALL, p3="usb-storage")
    programs("the reader too", "it is theirs")
    comes = [["device_del", {"id": n}] for n in ("one", "net", "reader", "hub", "far")] + [
        ["device_add", {**DISK, "id": "one", "drive": "d1", "serial": "OTHER", "port": "2"}], ["device_add", {"driver": "usb-net", "bus": "x.0", "id": "net", "netdev": "n", "port": "4"}],
        ["device_add", {"driver": "usb-ccid", "bus": "x.0", "id": "reader", "port": "9"}], ["device_add", {"driver": "usb-hub", "bus": "x.0", "id": "hub", "port": "8"}],
        ["device_add", {"driver": "usb-kbd", "bus": "x.0", "id": "far", "port": "8.1"}]]
    sleep("locked, and during the sleep the disk, the network adapter, the reader and the hub with its keyboard lose their power", *comes)
    check("they are back and work", **ALL, p3="usb-storage")
    programs("the reader too", "it is theirs")
    sleep("locked, and during the sleep somebody changes the second disk for another", ["device_del", {"id": "two"}], ["device_add", {**DISK, "id": "two", "drive": "d2", "serial": "NEW", "port": "3"}])
    check("the new one waits", **ALL, p3="-")

    add("usb-kbd", "last", "10")
    check("a new keyboard has the plain driver", **ALL, p3="-", p10="usbhid hid-generic")
    gone("far")
    add("usb-kbd", "far", "8.1")
    ALL["p8_1"] = "usbhid hid-generic"
    check("a keyboard that was there comes back, and has the plain driver now too", **ALL, p3="-", p10="usbhid hid-generic")
    program.kill()
    program.wait()
    gone("net")
    add("usb-net", "net", "4", netdev="n")
    add("usb-serial", "stranger", "11", chardev="nobody", **{"always-plugged": True})
    check("the program was killed: what comes meanwhile has no driver", **(ALL | {"p4": "- -"}), p3="-", p10="usbhid hid-generic", p11="-")
    program = subprocess.Popen([PROGRAM])
    time.sleep(6)                                                               # Python alone takes a second here to start
    check("started again it goes on from there: what is known works, the rest waits", **ALL, p3="-", p10="usbhid hid-generic", p11="-")
    program.terminate()
    program.wait()
    time.sleep(2)
    ALL["p8_1"] = "usbhid cherry"
    check("it is stopped, and lets everything in, and the keyboards have their own driver", **ALL, p3="usb-storage", p10="usbhid cherry", p11="-")
    print("the switches:", Path("/sys/module/hid/parameters/ignore_special_drivers").read_text().strip(), *((b / "interface_authorized_default").read_text().strip() for b in (USB / "devices").glob("usb*")),
          (USB / "devices/1-11:1.0/authorized").read_text().strip(), flush=True)
    print("checks failed:", len(FAILED), flush=True)
except Exception:
    traceback.print_exc()
    time.sleep(1)                                                               # until the serial port has said it
finally:
    libc.sync()
    libc.reboot(0x4321FEDC)
