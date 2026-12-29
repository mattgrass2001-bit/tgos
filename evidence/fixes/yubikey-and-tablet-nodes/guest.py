#!/usr/bin/python3 -I
"""The first program in the small VM of run.py: made-up USB devices on the kernel's USB/IP port, the base's own udevd with all its rules, and what a program of the person at the screen (1000, then 1001) can do.

usage, by itself: guest.py; as the person: guest.py ask WHAT NODE..."""
import ctypes
import errno
import fcntl
import hashlib
import hmac
import os
import re
import select
import socket
import struct
import subprocess
import sys
import threading
import time
import traceback
from pathlib import Path

KEYS = "05 01 09 06 A1 01 05 07 19 E0 29 E7 15 00 25 01 75 01 95 08 81 02 95 01 75 08 81 01 95 05 75 01 05 08 19 01 29 05 91 02 95 01 75 03 91 01 95 06 75 08 15 00 25 65 05 07 19 00 29 65 81 00"
MOUSE = "05 01 09 02 A1 01 09 01 A1 00 05 09 19 01 29 03 15 00 25 01 95 03 75 01 81 02 95 01 75 05 81 01 05 01 09 30 09 31 15 81 25 7F 75 08 95 02 81 06 C0 C0"
FIDO = "06 D0 F1 09 01 A1 01 09 20 15 00 26 FF 00 75 08 95 40 81 02 09 21 15 00 26 FF 00 75 08 95 40 91 02 C0"
OTP = KEYS + " 09 03 75 08 95 08 B1 02 C0"                                    # a keyboard with the 8 bytes through which its settings and challenge-response go
SECRET, CODE = b"a secret of the test", [0x06, 0x05, 0x07, 0x28]              # what the key types: c b d Enter


def crc(data: bytes) -> int:
    n = 0xFFFF
    for b in data:
        n ^= b
        for _ in range(8):
            n = n >> 1 ^ 0x8408 * (n & 1)
    return n


class Device:
    """A USB device, answered over USB/IP: (class, subclass, protocol, report descriptor) of each interface, each with one endpoint for input."""
    def __init__(self, numbers: str, interfaces: list, strings: dict):
        self.ids, self.interfaces, self.strings = bytes.fromhex(numbers), [(c, bytes.fromhex(d)) for c, d in interfaces], strings
        self.waiting, self.lock = {}, threading.Lock()

    def descriptor(self, kind: int, index: int) -> bytes | None:
        if kind == 1:
            return struct.pack("<BBHBBBB2s2sHBBBB", 18, 1, 0x200, 0, 0, 0, 64, self.ids[1::-1], self.ids[:1:-1], 0x100, 0, 2, 0, 1)
        if kind == 2:
            body = b""
            for n, (kinds, report) in enumerate(self.interfaces):
                body += bytes([9, 4, n, 0, 1, *kinds, 0]) + (struct.pack("<BBHBBBH", 9, 0x21, 0x111, 0, 1, 0x22, len(report)) if report else b"") + bytes([7, 5, 0x81 + n, 3, 64, 0, 1])
            return struct.pack("<BBHBBBBB", 9, 2, 9 + len(body), len(self.interfaces), 1, 0, 0x80, 50) + body
        if kind == 3 and (text := {0: "\u0409", 2: "Made up"}.get(index) or self.strings.get(index)):
            return bytes([2 + 2 * len(text), 3]) + text.encode("utf-16-le")
        return None

    def control(self, kind: int, request: int, value: int, index: int, data: bytes) -> bytes | None:
        """The answer, or None for "no such thing"."""
        if kind & 0x80 and request == 6:
            return self.interfaces[index][1] if value >> 8 == 0x22 else self.descriptor(value >> 8, value & 255)
        if kind & 0x60 == 0x20 and index == 0 and request in (1, 9) and value == 0x300:
            return self.report(data)
        return b"" if not kind & 0x80 else b"\0\0"

    def report(self, data: bytes) -> bytes | None:
        return None

    def serve(self, s: socket.socket) -> None:
        f = s.makefile("rb")
        while len(head := f.read(48)) == 48:
            command, seq, _, inward, ep, *rest = struct.unpack(">5I5i", head[:40])
            if command == 2:
                with self.lock:
                    known = [self.waiting.pop(e) for e, waiting in list(self.waiting.items()) if waiting == rest[0] & 0xFFFFFFFF]
                s.sendall(struct.pack(">5Ii24x", 4, seq, 0, 0, 0, -errno.ECONNRESET if known else 0))
                continue
            data = f.read(rest[1]) if not inward else b""
            if ep and inward:
                with self.lock:
                    self.waiting[ep] = seq                                       # answered by touch()
                continue
            answer = self.control(*struct.unpack("<BBHH", head[40:46]), data) if not ep else b""
            self.answer(s, seq, answer if answer is None or not inward else answer[:rest[1]], len(data))

    def answer(self, s, seq, answer, taken=0):
        s.sendall(struct.pack(">5I5i8x", 3, seq, 0, 0, 0, -errno.EPIPE if answer is None else 0, len(answer or b"") or taken, 0, 0, 0) + (answer or b""))

    def touch(self, keys) -> None:
        """The first interface types these keys."""
        for key in keys:
            for held in (key, 0):
                for _ in range(100):
                    with self.lock:
                        if seq := self.waiting.pop(1, None):
                            self.answer(self.plug, seq, bytes([0, 0, held, 0, 0, 0, 0, 0]))
                            break
                    time.sleep(0.05)

    def attach(self, port: int) -> str:
        ours, self.plug = socket.socketpair()
        Path("/sys/devices/platform/vhci_hcd.0/attach").write_text(f"{port} {ours.fileno()} {port + 1} 2")
        ours.close()
        threading.Thread(target=self.serve, args=(self.plug,), daemon=True).start()
        for _ in range(200):
            for d in Path("/sys/bus/usb/devices").glob("[0-9]*-[0-9]*"):
                if ":" not in d.name and bytes.fromhex((d / "idVendor").read_text() + (d / "idProduct").read_text()) == self.ids and len(list(d.glob("*:*.*"))) == len(self.interfaces):
                    time.sleep(1)
                    subprocess.run(["/usr/bin/udevadm", "settle"])
                    return d.name
            time.sleep(0.1)
        raise SystemExit("the device does not come")


class YubiKey(Device):
    """Slot 2 is set to challenge-response with HMAC-SHA1, without a touch (Yubico's protocol, as the base's ykman and libykpers speak it)."""
    frame, pending = bytearray(70), []

    def report(self, data):
        if not data:
            return self.pending.pop(0) if len(self.pending) > 1 else self.pending[0] if self.pending else bytes([0, 5, 4, 3, 1, 2, 0, 0])
        if data[7] in (0x8F, 0xFF):
            self.pending = []
        elif data[7] & 0x80:
            n = data[7] & 0x1F
            self.frame[7 * n:7 * n + 7] = data[:7]
            if n == 9:
                said, slot, self.frame = bytes(self.frame[:64]), self.frame[64], bytearray(70)
                answer = {0x38: hmac.digest(SECRET, said.rstrip(said[-1:]), hashlib.sha1), 0x13: bytes([16, 1, 2, 2, 0x3F, 3, 2, 2, 0x3F, 4, 1, 1, 5, 3, 5, 4, 3])}.get(slot, b"")
                answer += struct.pack("<H", crc(answer) ^ 0xFFFF)
                parts = [answer[i:i + 7].ljust(7, b"\0") for i in range(0, len(answer), 7)]
                self.pending = [p + bytes([0x40 | i]) for i, p in enumerate(parts)] + [bytes(7) + b"\x40"]
        return b""


def nodes(port: str) -> dict:
    d, found = Path("/sys/bus/usb/devices", port), {}
    found["USB node"] = f"/dev/bus/usb/{int((d / 'busnum').read_text()):03}/{int((d / 'devnum').read_text()):03}"
    for kind in ("hidraw", "event", "mouse"):
        for f in sorted(d.resolve().rglob(f"{kind}[0-9]*")):
            found[f"interface {next(p for p in f.parts if p.startswith(port + ':'))[-1]} {kind}"] = str(Path("/dev", "" if kind == "hidraw" else "input", f.name))
    return found


def ask(what: str, *names: str) -> None:
    """As the person's program."""
    if what == "open":
        for name in names:
            try:
                os.close(os.open(name, os.O_RDWR | os.O_NONBLOCK))
                print("opens", end=" ")
            except OSError as e:
                print(errno.errorcode[e.errno], end=" ")
        return
    fd, libc = os.open(names[0], os.O_RDWR), ctypes.CDLL(None, use_errno=True)

    def usbfs(request, argument):
        if (n := libc.ioctl(fd, ctypes.c_ulong(request), argument)) < 0:
            raise OSError(ctypes.get_errno(), os.strerror(ctypes.get_errno()))
        return n
    typed = []
    if what == "listen":                                                        # to the hidraw node
        print("ready", flush=True)
        while len(typed) < 2 * len(CODE) and select.select([fd], [], [], 5)[0]:
            typed.append(os.read(fd, 8)[2])
    elif what in ("take", "keep"):                                              # the interface away from the keyboard's driver, and its reports from the endpoint
        if what == "keep":                                                      # the node is open, and the program waits for its moment
            print("open", flush=True)
            sys.stdin.readline()
        usbfs(0xC0105512, struct.pack("iiP", 0, 0x5516, 0))
        usbfs(0x8004550F, struct.pack("I", 0))
        print("ready", flush=True)
        while len(typed) < 2 * len(CODE):
            got = ctypes.create_string_buffer(8)
            usbfs(0xC0185502, struct.pack("IIIxxxxP", 0x81, 8, 5000, ctypes.addressof(got)))
            typed.append(got.raw[2])
        usbfs(0x80045510, struct.pack("I", 0))
        usbfs(0xC0105512, struct.pack("iiP", 0, 0x5517, 0))
    elif what == "string":                                                      # as OpenTabletDriver asks for the name of a tablet
        got = ctypes.create_string_buffer(255)
        n = usbfs(0xC0185500, struct.pack("BBHHHIxxxxP", 0x80, 6, 0x3C9, 0x409, 255, 1000, ctypes.addressof(got)))
        print(got.raw[2:n].decode("utf-16-le"))
        return
    print("the keys", [k for k in typed if k])


def person(*command: str, uid: int = 1000) -> subprocess.Popen:
    return subprocess.Popen(command, user=uid, group=uid, extra_groups=[], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, cwd="/tmp", env={"PATH": "/usr/bin", "HOME": "/tmp", "LC_ALL": "C.UTF-8"})


def said(p: subprocess.Popen) -> str:
    return " | ".join(p.communicate(timeout=200)[0].split("\n")).strip(" |")


def me(*words: str, uid: int = 1000) -> subprocess.Popen:
    return person("/usr/bin/python3", "-I", "/init", "ask", *words, uid=uid)


def opens(at: dict, uid: int = 1000) -> str:
    return ", ".join(f"{n} {a}" for n, a in zip(at, said(me("open", *at.values(), uid=uid)).split()))


def at_the_screen(uid: int) -> None:
    """What logind does when an account comes to the screen (seat_trigger_devices() in logind-seat.c, systemd 262.2): it writes the account down, and has udev look again at every device that has the tag now."""
    os.makedirs("/run/systemd/seats", exist_ok=True)
    Path("/run/systemd/seats/seat0").write_text(f"IS_SEAT0=1\nACTIVE=1\nACTIVE_UID={uid}\nSESSIONS=1\nUIDS={uid}\n")
    if tagged := [f"/sys/dev/char/{f.name[1:]}" for f in Path("/run/udev/data").glob("c*") if "Q:uaccess\n" in f.read_text()]:
        subprocess.run(["/usr/bin/udevadm", "trigger", "--settle", "--action=change", *tagged])


def types(device: Device, at: dict, p: subprocess.Popen) -> str:
    """The key types while this program of 1000 listens at the hidraw node or takes the interface at the USB node."""
    event, reached = os.open(at["interface 0 event"], os.O_RDONLY | os.O_NONBLOCK), 0
    if (line := p.stdout.readline()).strip() == "ready":
        device.touch(CODE)
        line = said(p)
        try:
            while select.select([event], [], [], 0.5)[0]:
                reached += sum(k == 1 and v == 1 for _, _, k, _, v in struct.iter_unpack("qqHHi", os.read(event, 24 * 64)))
        except OSError:                                                         # the node went with the driver
            pass
        line += f"; {reached} of {len(CODE)} keys reach the desktop's node"
    else:
        line = (line + said(p)).replace("\n", " | ").rpartition(" | ")[2]
    os.close(event)
    return line


def main() -> None:
    libc = ctypes.CDLL(None, use_errno=True)
    for kind, where in (("proc", "/proc"), ("sysfs", "/sys"), ("devtmpfs", "/dev"), ("tmpfs", "/tmp"), ("tmpfs", "/run")):
        os.makedirs(where, exist_ok=True)
        if libc.mount(b"none", where.encode(), kind.encode(), 0, None):
            print("cannot mount", kind, os.strerror(ctypes.get_errno()))
    os.chmod("/tmp", 0o1777)
    for module in ("usbip-core", "vhci-hcd"):
        with open(f"/{module}.ko", "rb") as f:
            if libc.syscall(313, f.fileno(), b"", 0):
                print("cannot load", module, os.strerror(ctypes.get_errno()))
    print("kernel", os.uname().release, "udev", subprocess.run(["/usr/bin/udevadm", "--version"], capture_output=True, text=True).stdout.strip(), flush=True)
    otp, fido, card = ((3, 1, 1), OTP), ((3, 0, 0), FIDO), ((11, 0, 0), "")
    whole, small = ("a YubiKey (1050:0407)", YubiKey("1050 0407", [otp, fido, card], {})), ("a YubiKey without a smart-card interface (1050:0403)", YubiKey("1050 0403", [otp, fido], {}))
    others = [("a device with Yubico's vendor number that the base does not name (1050:0499)", YubiKey("1050 0499", [otp, fido], {})),
              ("a keyboard that openrgb-udev-rules names and that calls itself a security key and a smart-card reader (KEYBOARD)", Device("KEYBOARD", [((3, 1, 1), KEYS + " C0 " + FIDO), card], {})),
              ("a tablet (256c:006e)", Device("256c 006e", [((3, 0, 0), "06 00 FF 09 01 A1 01 15 00 26 FF 00 75 08 95 0C 09 01 81 02 C0"), ((3, 1, 2), MOUSE)], {201: "HUION_T173_000000"}))]
    old, new, tablets, stopgap = (Path("/", f).read_text() for f in ("rule.before", "rule.after", "tablets.rules", "stopgap.rules"))
    rules, own = Path("/usr/lib/udev/rules.d/72-tgos-input-access.rules"), Path("/etc/udev/rules.d")
    states = {"before": (old, ("71-opentabletdriver.rules", tablets), [whole, small, *others]), "after": (new, ("72-zz-opentabletdriver.rules", tablets), [whole, small, *others]),
              "before, with the file that KI-556 names": (old, ("72-zz-yubikey.rules", stopgap), [whole, small]),
              "after, without the line for bind": (re.sub(r'(?m)^ACTION=="bind".*\n', "", new), None, [small]), "Bazzite, without TGOS's file": ("", None, [small]),
              "after, with a file that closes the keys": (new, ("71-close-yubikey.rules", 'SUBSYSTEM=="usb", ATTRS{idVendor}=="1050", TAG-="uaccess"\nSUBSYSTEM=="hidraw", KERNELS=="0003:1050:*", TAG-="uaccess"\n'), [small])}
    at_the_screen(1000)
    own.mkdir(parents=True, exist_ok=True)
    for state, (rule, more, devices) in states.items():
        rules.write_text(rule)
        for f in own.glob("7*-*"):
            f.unlink()
        if more:
            (own / more[0]).write_text(more[1])
        if state == "before":
            subprocess.run(["/usr/lib/systemd/systemd-udevd", "--daemon"], check=True)
        subprocess.run(["/usr/bin/udevadm", "control", "--reload"], check=True)
        print("---", state, flush=True)
        for name, device in devices:
            print(name, flush=True)
            at, say = nodes(device.attach(0)), lambda *words: print("   ", *words, flush=True)
            say("1000 is at the screen:", opens(at))
            if more and "closes" not in state and device in (whole[1], small[1]) and (state, device) != ("before", small[1]):
                say("ykchalresp -2 test:", said(person("/usr/bin/ykchalresp", "-2", "test")), "(right:", hmac.new(SECRET, b"test", "sha1").hexdigest() + ")")
                time.sleep(1)                                                   # ykchalresp gave the keyboard interface back to the kernel, which makes a new hidraw node
                subprocess.run(["/usr/bin/udevadm", "settle"])
                say("ykman otp calculate 2 74657374:", said(person("/usr/bin/python3", "/usr/bin/ykman", "otp", "calculate", "2", "74657374")).rpartition(" | ")[2])
            if device == whole[1] and state in ("before", "after"):
                say("it types, and a program of 1000 listens at the hidraw node:", types(device, at, me("listen", at["interface 0 hidraw"])))
                say("it types, and a program of 1000 takes the interface at the USB node:", types(device, at, me("take", at["USB node"])))
            if "a tablet" in name:
                say("OpenTabletDriver's question for its name (string 201):", said(me("string", at["USB node"])).rpartition(" | ")[2])
            if keeps := (state, device) == ("after", small[1]):
                (kept := me("keep", at["USB node"])).stdout.readline()
            at_the_screen(1001)
            say("then 1001 is at the screen, for 1001:", opens(at, 1001))
            say("then 1001 is at the screen, for 1000:", opens(at))
            if device == small[1]:
                say("it types for 1001, and a program of 1000 that still runs takes the interface at the USB node:", types(device, at, me("take", at["USB node"])))
            if keeps:
                kept.stdin.write("\n")
                kept.stdin.flush()
                say("it types for 1001, and a program of 1000 that has had the USB node open since before takes the interface:", types(device, at, kept))
            at_the_screen(1000)
            if device == small[1]:
                say("then 1000 again, without unplugging it:", opens(at))
            Path("/sys/devices/platform/vhci_hcd.0/detach").write_text("0")
            time.sleep(1)
    print("THE END", flush=True)


if sys.argv[1:2] == ["ask"]:
    ask(*sys.argv[2:])
else:
    try:
        main()
    except Exception:
        traceback.print_exc()
    finally:
        sys.stderr.flush()
        os.sync()
        ctypes.CDLL(None).reboot(0x4321FEDC)
