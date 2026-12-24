#!/usr/bin/python3 -I
"""The first program in the small VM of ../../usb-while-locked/small-vm/run.py UNPACKED-BASE razer: keyboards that openrazer's driver takes, at a locked PC. The screen is a stand-in, and so is udev: a program here
hears the kernel's news of HID devices and starts the base's own programs for them, as 99-razer.rules and 72-logitech-g923-rebind.rules do."""
import ctypes
import json
import os
import re
import select
import socket
import struct
import subprocess
import time
import traceback
from pathlib import Path

libc = ctypes.CDLL(None, use_errno=True)
os.environ["PATH"] = "/usr/bin"
for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp"), ("tmpfs", "/run"), ("tmpfs", "/etc")):
    os.makedirs(where, exist_ok=True)
    libc.mount(b"none", where.encode(), kind.encode(), 0, None)
Path("/etc/group").write_text("root:x:0:\nplugdev:x:46:\n")
os.symlink("usr/bin", "/bin")
os.symlink("bash", "/usr/bin/sh")
USB, HID, PROGRAM = Path("/sys/bus/usb"), Path("/sys/bus/hid"), "/usr/libexec/tgos/tgos-devices-while-locked"
FAILED, NUMBER = [], 0


def udev(version: str, g923: bool = False, more: int = 0) -> int:
    """Starts VERSION's program for each HID device that comes, and writes a line for it: razer_mount at "add"; the rule for the wheel G923, which also listens to "bind", as if its numbers were these keyboards'.
    MORE: so many times something else takes the device away from the plain driver after that, as soon as it is back there."""
    if pid := os.fork():
        time.sleep(1)
        return pid
    os.setsid()
    rule = re.search(r"""RUN\+="/bin/sh -c '(.*)'"$""", Path(f"/{version}-72-logitech-g923-rebind.rules").read_text(), re.M)[1].replace('\\"', '"').replace("$$", "$")
    with socket.socket(socket.AF_NETLINK, socket.SOCK_DGRAM, 15) as news:
        news.bind((0, 1))
        while True:
            said = news.recv(1 << 16).split(b"\0")
            what, name = said[0].split(b"@")[0].decode(), said[0].rpartition(b"/")[2].decode()
            if b"SUBSYSTEM=hid" in said and what in ("add", "bind")[:1 + g923]:
                done = subprocess.run(["/usr/bin/sh", "-c", rule.replace("%k", name)] if g923 else ["/usr/bin/sh", f"/{version}-razer_mount", "razerkbd", name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                with open("/tmp/udev", "a") as f:
                    f.write(f"{what} exit {done.returncode}\n")
                for _ in range(more):
                    for _ in range(50):
                        if (HID / "drivers/hid-generic" / name).exists():
                            (HID / "drivers/hid-generic/unbind").write_text(name)
                            with open("/tmp/udev", "a") as f:
                                f.write("taken away again\n")
                            break
                        time.sleep(0.1)


def host(what: str, **arguments) -> None:
    print("HOST:", what, json.dumps(arguments), flush=True)
    time.sleep(2.5)


def keyboard(port: int) -> str:
    """A new keyboard at this port, the drivers that it has now, and whether a letter typed there arrives."""
    global NUMBER
    NUMBER += 1
    if NUMBER > 1:
        host("device_del", id=f"keys{NUMBER - 1}")
    host("device_add", driver="usb-kbd", id=f"keys{NUMBER}", bus="x.0", port=str(port))
    return drivers(port)


def drivers(port: int) -> str:
    part, = (USB / "devices").glob(f"*-{port}:1.0")
    h, = part.glob("0003:*")
    return " ".join((p / "driver").readlink().name if (p / "driver").exists() else "no driver" for p in (part, h))


def types() -> str:
    """Whether the kernel hears a key of the only keyboard here."""
    files = {os.open(f, os.O_RDONLY | os.O_NONBLOCK): f for f in map(str, Path("/dev/input").glob("event*"))}
    print("HOST: send-key", json.dumps({"keys": [{"type": "qcode", "data": "t"}]}), flush=True)
    end, heard = time.monotonic() + 4, False
    while time.monotonic() < end and files:
        for f in select.select(list(files), [], [], 0.5)[0]:
            said = os.read(f, 24 * 64)
            heard = heard or any(struct.unpack_from("HHi", said, at + 16) == (1, 20, 1) for at in range(0, len(said), 24))          # EV_KEY, KEY_T, pressed
    for f in files:
        os.close(f)
    return "types" if heard else "does not type"


def check(says: str, got: str, wanted: str) -> None:
    if got != wanted:
        FAILED.append(says)
    print("PASS" if got == wanted else "FAILED", says, "|", got, flush=True)


def screen(is_open: bool) -> None:
    (Path("/tmp/open").touch if is_open else Path("/tmp/open").unlink)()
    time.sleep(4 if is_open else 1.5)


def runs() -> list:
    try:
        return Path("/tmp/udev").read_text().splitlines()
    finally:
        Path("/tmp/udev").write_text("")


try:
    print("kernel", os.uname().release, flush=True)
    for module, driver in (("/razerkbd.ko", "razerkbd"), ("/hid-logitech-dd.ko", "logitech-dd")):
        if libc.syscall(313, fd := os.open(module, os.O_RDONLY), b"", 0):                    # finit_module; udev is not here to load it
            print("cannot load", module, os.strerror(ctypes.get_errno()), flush=True)
        os.close(fd)
        print(driver, (HID / "drivers" / driver).is_dir(), flush=True)
    (HID / "drivers/razerkbd/new_id").write_text("3 0627 0001")                            # QEMU's keyboards are Razer's from now on
    Path("/tmp/udev").touch()
    screen(True)
    program = subprocess.Popen([PROGRAM])
    time.sleep(6)
    for version, first in (("base", 1), ("image", 4)):                          # each at a port of its own: what was there while the screen was open is known
        title = {"base": "the base's own program", "image": "the program as the image has it"}[version]
        rules = udev(version)
        check(f"{title}: screen open: a new keyboard has openrazer's driver", f"{keyboard(first)}, {types()}", "usbhid razerkbd, types")
        screen(False)
        check(f"{title}: locked: a new keyboard has the plain driver", f"{keyboard(first + 1)}, {types()}", "usbhid hid-generic, types")
        ran = runs()
        check(f"{title}: locked: how it ended", ran[-1], "add exit 1" if version == "base" else "add exit 0")
        screen(True)
        check(f"{title}: unlocked: the keyboard has openrazer's driver", f"{drivers(first + 1)}, {types()}", "usbhid razerkbd, types")
        os.killpg(rules, 9)
    rules = udev("image")                                                       # one that was here before, and a new one: the switch is on for the new one, and the other has openrazer's driver
    known = keyboard(9)
    time.sleep(6)                                                               # until the program has noted it
    h, = next((USB / "devices").glob("*-9:1.0")).glob("0003:*")
    screen(False)
    host("device_add", driver="usb-kbd", id="new", bus="x.0", port="10")
    for f in h.resolve().rglob("*"):
        os.chown(f, 0, 0, follow_symlinks=False)
    done = subprocess.run(["/usr/bin/sh", "/image-razer_mount", "razerkbd", h.name], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode
    check("locked, with a new keyboard too: a known one goes through the program as the image has it", f"{known}, then {drivers(9)}, the new one {drivers(10)}; exit {done}, its files are for group {(h / 'uevent').stat().st_gid}",
          "usbhid razerkbd, then usbhid razerkbd, the new one usbhid hid-generic; exit 0, its files are for group 46")
    host("device_del", id="new")
    os.killpg(rules, 9)
    screen(True)
    for more, port, wanted in ((3, 7, "usbhid hid-generic, types"), (9, 8, "usbhid no driver, does not type")):
        rules = udev("base", more=more)
        screen(False)
        keyboard(port)
        time.sleep(5)                                                           # until all of it is over
        got = f"{drivers(port)}, {types()}"
        ran = runs().count("taken away again")
        check(f"locked: a new keyboard that is taken away {more + 1} times", f"{got}; taken away {ran + 1} times", f"{wanted}; taken away {min(more, 5) + 1} times")
        os.killpg(rules, 9)
        screen(True)
        check(f"locked: a new keyboard that is taken away {more + 1} times, and unlocked", f"{drivers(port)}, {types()}", "usbhid razerkbd, types")
    for version, port in (("base", 3), ("image", 6)):
        rules = udev(version, g923=True)
        screen(False)
        now, ran = keyboard(port), 0
        for _ in range(20):
            time.sleep(1)
            ran += len(runs())
            if ran > 10:
                break
        check(f"the rule for the wheel G923, {'as the base has it' if version == 'base' else 'as the image has it'}: locked: it", "goes on without end" if ran > 10 else "ends", "goes on without end" if version == "base" else "ends")
        print("it ran", ran, "times;", now, flush=True)
        os.killpg(rules, 9)
        time.sleep(1)
        screen(True)
    print("checks failed:", len(FAILED), flush=True)
except Exception:
    traceback.print_exc()
    time.sleep(1)                                                               # until the serial port has said it
finally:
    libc.sync()
    libc.reboot(0x4321FEDC)
