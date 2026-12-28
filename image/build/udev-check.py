#!/usr/bin/python3
"""Stop the build if a udev rule of the base gives input devices, a maker of disks or a helper for virtual machines away, or runs a program as root for a device that any program can make up.

A program that may open /dev/uhid or /dev/uinput can type, aim and click as if a keyboard or a mouse did it, under any name. One that may read other devices can log what is typed.
One that may open an I2C bus can write into the mainboard's devices and memory modules (KI-265). One that may open a loop device or one of the makers of DISKS below shows the kernel a disk with contents of its own choice (KI-263).
One that may open /dev/vhost-net or /dev/vhost-vsock has the kernel load drivers that only virtual machines need (MACHINES, KI-214); systemd's own rule does that, and TGOS's takes it back (TAKEN_BACK).
The same goes for /dev/accel/accel*, a processor's part for AI calculations (AI, KI-319).
The base of 0.1.8 brought a rule that gave /dev/uhid to every user, for one racing wheel (TGOS replaces that file, 71-logi-ffb-uhid.rules). So a person has to read

  * a rule (or a line in tmpfiles.d) that lets everybody read or write a device that makes input or hands it out, gives it to a user or a group other than root, or runs a
    program as root or starts a unit for it: such a program can do the same (chown, install ...), and this check cannot read it;
  * a rule that gives such a device to the person at the screen ("uaccess") or to any session that asks for it ("xaccess-..."), and so to every program there, if it makes whole HID
    devices or disks (PRIVATE), or if the rule is about every device of a kind on which typing can be read (TYPING), every loop device or every I2C bus, not only certain products. A property that an earlier rule or the
    hardware database gives to every device of a kind names no products. /dev/uinput may belong to the person at the screen: Steam Input needs it, as in every Bazzite;
  * a rule that runs a program as root, or starts a unit, for an input device that a program can make with /dev/uinput. Such a program chooses the device's name and numbers.
    (Rules about HID devices, such as the one that changes a Logitech wheel's driver, are not looked at: no program can make those up as long as /dev/uhid belongs to root.)
  * a line in tmpfiles.d that makes a device node (c, b) that others may open, or copies one (C): a node is opened by its number, whatever its name;
  * a rule with a part that this check cannot read, or a static node that it does not follow;
  * anything that undoes TGOS's 72-tgos-input-access.rules, which takes keyboards and mice away from the person at the screen (KI-83, D-075): the file is missing, masked or
    hidden by another of its name; systemd's uaccess helper is started in a file read before it; a later rule, read before that helper, gives a hidraw, hiddev, event, mouse or
    USB node the tag again; a rule gives such a node an xaccess-... tag that 72-tgos-input-access.rules does not take away, or gives it after that file (the helper then asks for
    the tag "uaccess" among the tags that the node ever had, which a rule cannot take away); a rule starts the helper for such a node without asking for the tag; or a rule read
    before that file, or the hardware database, changes a property that it reads, so that it may pass a keyboard or a mouse over: ID_INPUT_JOYSTICK set (a keyboard called
    a game controller), ID_INPUT_KEY, ID_INPUT_KEYBOARD or ID_INPUT_MOUSE set to anything but 1, ID_USB_INTERFACES set at all, or an import that may bring one of them
    (independent review of E-154, RI-3 and RI-4). What the hardware database of the base does so was read and stands in KNOWN, entry by entry.

Patterns are matched with the C library's fnmatch(), as udev and systemd-tmpfiles match them, values written e"..." are unescaped as udev does it, and files are listed
as systemd 262 lists them. The tester of 0.1.8 found 30 lines that the real udev 255 and systemd-tmpfiles acted on and an earlier version of this check passed
(evidence/fixes/real-pc/base/prover, F1); they are in the tests.

What was read and is all right stands in KNOWN with the reason, by the rule's whole text: a rule that changes has to be read again.

The rules are not run but judged for every kind of device with yes, no or maybe, and maybe counts as yes: rather too much is found than too little. "No" is only said of what such a
device can never have. One from /dev/uinput has no USB parent, for example, so a rule that asks for a USB vendor is not about it.
"""
import argparse
import ctypes
import functools
import os
import re
import shlex
import stat
import sys
from pathlib import Path

# A file hides one of the same name in a later folder
RULES = ("etc/udev/rules.d", "run/udev/rules.d", "usr/local/lib/udev/rules.d", "usr/lib/udev/rules.d")
TMPFILES = ("etc/tmpfiles.d", "run/tmpfiles.d", "usr/local/lib/tmpfiles.d", "usr/lib/tmpfiles.d")
HWDB = ("etc/udev/hwdb.d", "usr/lib/udev/hwdb.d")
# A value may start with e (C escapes are read, as by udev's cunescape), i (case is ignored) or both, in either order
TOKEN = re.compile(r'([A-Z_]+)\s*(?:\{([^}]*)\})?\s*(==|!=|\+=|-=|:=|=)\s*(ei|ie|e|i|)"((?:[^"\\]|\\.)*)"')
ESCAPES = {"a": "\a", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t", "v": "\v", "\\": "\\", '"': '"', "'": "'", "s": " "}
ESCAPED = re.compile(r"\\(?:x([0-9a-fA-F]{2})|u([0-9a-fA-F]{4})|U([0-9a-fA-F]{8})|([0-7]{3})|(.))", re.S)
YES, MAYBE, NO = 2, 1, 0
ASKS = ("==", "!=")
NUMBERS = [*range(100), *range(100, 1024, 7), 255, 256, 999, 1000, 1023]      # names go up to event1023 (second tester, A11)
FNM_CASEFOLD = 1 << 4


@functools.cache
def _libc():
    libc = ctypes.CDLL(None)
    libc.fnmatch.argtypes, libc.fnmatch.restype = (ctypes.c_char_p, ctypes.c_char_p, ctypes.c_int), ctypes.c_int
    return libc


def fnmatch(pattern: str, name: str, nocase: bool = False) -> bool:
    """The C library's fnmatch(), with which udev and systemd-tmpfiles match: it knows classes such as [[:digit:]], [^...] and backslashes. (Python's fnmatch knows none of
    them: KERNEL=="uh[[:alpha:]]d" did not fit "uhid" here, but did for udev. Tester of 0.1.8, F1.)"""
    return _libc().fnmatch(pattern.encode(errors="surrogateescape"), name.encode(errors="surrogateescape"), FNM_CASEFOLD if nocase else 0) == 0


class Device:
    """A kind of device: its names, its nodes under /dev, its subsystem, its parents' names and their subsystem, and the attributes and properties that the kernel gives it.
    parents=None stands for real hardware, which may have any parent, attribute and property."""
    def __init__(self, what, names, subsystem, folder=None, parents=None, attrs=(), env=(), above="input"):
        self.what, self.names, self.subsystem, self.parents, self.attrs, self.env = what, names, subsystem, parents, {"dev", "uevent", *attrs}, set(env)
        self.above = [above] * bool(parents)
        self.nodes = [f"/dev/{folder}{n}" for n in names] if folder is not None else []


def numbered(name):
    return [f"{name}{n}" for n in NUMBERS]


# They make whole HID devices, the Bluetooth adapter to which such a device would be connected, or whole disks
# (/dev/ublk-control makes disks that belong to who asked; /dev/nbd* and /dev/mapper/control ask for CAP_SYS_ADMIN, whoever may open them. Read in Linux 7.3.9)
DISKS = ("/dev/vhba_ctl", "/dev/loop-control", "/dev/ublk-control", "/dev/zloop-control", "/dev/nvme-fabrics", "/dev/vduse/control")
# The kernel's helpers for virtual machines. Opening one loads its driver and the sockets between a PC and its virtual machines (KI-214)
MACHINES = ("/dev/vhost-net", "/dev/vhost-vsock")
# The part of a processor for AI calculations: young drivers that no game asks for anything (KI-319)
AI = "/dev/accel/accel*"
PRIVATE = ("/dev/uhid", "/dev/vhci", AI, *DISKS, *MACHINES)
LOOP = "/dev/loop*"                                             # who may write to one puts a file of their own behind it; a program that root runs for one reads the disk
I2C = "/dev/i2c-*"                                             # the mainboard's buses among them, which 72-tgos-mainboard-bus.rules keeps for root
TYPING = ("/dev/hidraw*", "/dev/usb/hiddev*", "/dev/usbmon*", "/dev/input/event*")
# The attributes that name a product or its maker, and the properties that every keyboard has. A rule that asks for nothing but other attributes and these properties is about every
# device of a kind.
PRODUCT = ("idVendor", "idProduct", "bcdDevice", "manufacturer", "product", "serial", "interface", "name", "phys", "uniq", "modalias", "id/vendor", "id/product", "id/version")
NUMBERED = ("idVendor", "idProduct", "bcdDevice", "id/vendor", "id/product", "id/version")
ORDINARY = ("AT Translated Set 2 keyboard", "Generic USB Keyboard", "USB Keyboard", "HID Keyboard Device", "USB Optical Mouse", "Power Button", "isa0060/serio0/input0",
            "usb-0000:00:14.0-1/input0", "input:b0011v0001p0001eAB41-e0,1,4,11,14,k71,72,ram4,l0,1,2,sfw", "hid:b0003g0001v00001A2Bp00003C4D")
UNUSUAL = ("0000", "ffff", "1a2b", "e5c7")
NO_KEYS = re.compile(r"0|(\[[1248]+\]|[1248])0{8,15} 0 0 0 0")         # capabilities/key of a device without a key, or with a single one of a joystick or gamepad (288 to 319)
BUSES, HID_MAKERS = ("0003", "0005", "0006", "0018", "001F"), ("1A2B:3C4D.0001", "E5C7:9F80.0002")       # a HID device's name: bus, maker, product, number
COMMON = ("ACTION", "DEV*", "DRIVER", "SUBSYSTEM", "MAJOR", "MINOR", "TAGS", "*SEAT", "ID_BUS", "ID_TYPE", "ID_PATH*", "ID_INPUT", "ID_INPUT_KEY*", "ID_INTEGRATION",
          "ID_USB_DRIVER", "ID_USB_INTERFACE*", "ID_USB_TYPE")
NODES = [Device("/dev/uhid", ["uhid"], "misc", "", []), Device("/dev/vhci", ["vhci"], "misc", "", []), Device("/dev/uinput", ["uinput"], "misc", "", []),
         *(Device(f"/dev/{n}", [n], "misc", "", []) for n in ("vhba_ctl", "loop-control", "ublk-control", "zloop-control", "nvme-fabrics", "vhost-net", "vhost-vsock")),
         Device("/dev/vduse/control", ["control"], "vduse", "vduse/", []),
         Device(AI, numbered("accel"), "accel", "accel/", ["0000:c5:00.1", "0000:00:0b.0", "pci0000:00"], ("vendor", "device", "class", "revision", "subsystem_vendor", "subsystem_device", "boot_vga",
                                                                                                "enable", "numa_node", "power_state", "modalias"), above="pci"),
         Device(LOOP, numbered("loop"), "block", "", [], ("size", "ro", "removable", "partition", "diskseq", "loop/backing_file", "loop/autoclear", "loop/partscan"), ["DISKSEQ"]),
         Device(I2C, numbered("i2c-"), "i2c-dev", "", attrs=("name",)),
         Device("/dev/hidraw*", numbered("hidraw"), "hidraw", ""), Device("/dev/usb/hiddev*", numbered("hiddev"), "usbmisc", "usb/"),
         Device("/dev/usbmon*", numbered("usbmon"), "usbmon", ""), Device("/dev/input/event*", numbered("event"), "input", "input/"),
         Device("/dev/input/js*", numbered("js"), "input", "input/"), Device("/dev/input/mouse*", [*numbered("mouse"), "mice"], "input", "input/")]

# What a program can make with /dev/uinput: an input device, its nodes and its lights. The attributes and properties are those of drivers/input/input.c and drivers/leds/led-class.c
INPUT = [f"id/{a}" for a in ("bustype", "vendor", "product", "version")] + [f"capabilities/{a}" for a in ("ev", "key", "rel", "abs", "msc", "led", "snd", "ff", "sw")] + \
        ["name", "phys", "uniq", "modalias", "properties", "inhibited"]
UEVENT = ("PRODUCT", "NAME", "PHYS", "UNIQ", "PROP", "EV", "KEY", "REL", "ABS", "MSC", "LED", "SND", "FF", "SW", "MODALIAS")
LIGHTS = ("numlock", "capslock", "scrolllock", "compose", "kana", "sleep", "suspend", "mute", "misc", "mail", "charging")
MADE = [Device("the device itself", numbered("input"), "input", None, [], INPUT, UEVENT),
        *(Device(f"its {n} node", numbered(n), "input", "input/", numbered("input"), INPUT) for n in ("event", "js", "mouse")),
        Device("its lights", [f"{i}::{n}" for i in numbered("input") for n in LIGHTS], "leds", None, numbered("input"), [*INPUT, "brightness", "max_brightness", "trigger"])]
ANY_ENV = ("ACTION", "DEVPATH", "SEQNUM", "TAGS", "CURRENT_TAGS", "USEC_INITIALIZED", "DEVLINKS", "MAJOR", "MINOR")
BUILTIN = {"input_id": ["ID_INPUT*"], "path_id": ["ID_PATH*"], "keyboard": [], "uaccess": [], "kmod": [],                           # the properties that udev's own helpers set
           "usb_id": ["ID_VENDOR*", "ID_MODEL*", "ID_REVISION", "ID_SERIAL*", "ID_TYPE", "ID_INSTANCE", "ID_BUS", "ID_USB_*"]}


def masks(f: Path) -> bool:
    """A link to /dev/null or an empty file: it hides the file of the same name in a later folder, and is no file of its own."""
    try:
        if f.is_symlink() and os.path.normpath(os.readlink(f)) == "/dev/null":
            return True
        st = f.stat()
    except OSError:
        return False
    return stat.S_ISCHR(st.st_mode) and st.st_rdev == os.makedev(1, 3) or stat.S_ISREG(st.st_mode) and st.st_size == 0


def files(root: Path, folders, suffix: str) -> list[Path]:
    """The files that count, in the order in which they are read, as systemd 262 lists them (CONF_FILES_REGULAR | CONF_FILES_FILTER_MASKED): only a mask hides the file of the
    same name in a later folder. An entry that is neither a mask nor a regular file (a folder, a link that leads nowhere) is passed over, and the later file counts. (Before, such an
    entry hid it from this check, but not from udev 262. Tester of 0.1.8, F1.)"""
    seen, masked = {}, set()
    for d in folders:
        for f in sorted((root / d).glob("*" + suffix)):
            if f.name in seen or f.name in masked:
                continue
            if masks(f):
                masked.add(f.name)
            elif f.is_file():
                seen[f.name] = f
    return [seen[n] for n in sorted(seen)]


def rules(root: Path):
    """[(file, line number, text, [(key, attribute, operator, ignore case, value)])], continued lines joined as udev does it: a comment inside such a rule is skipped."""
    out = []
    for f in files(root, RULES, ".rules"):
        start, whole = 0, ""
        for n, line in enumerate(f.read_text(errors="replace").splitlines() + [""], 1):
            line = line.strip()
            if line.startswith("#"):
                continue
            start, more = start or n, line.endswith("\\")
            whole += line[:-1] + " " if more else line
            if not more:
                if whole.strip():
                    out.append((f, start, re.sub(r"\s+", " ", whole).strip(), [(k, a, op, "i" in e, unescape(v) if "e" in e else v) for k, a, op, e, v in TOKEN.findall(whole)]))
                start, whole = 0, ""
    return out


def unescape(value: str) -> str:
    """A value written e"...", read as udev reads it. udev refuses the line on an escape it does not know; the check then keeps the text as written."""
    def one(m):
        if m.group(5) is not None:
            if m.group(5) not in ESCAPES:
                raise ValueError(m.group(0))
            return ESCAPES[m.group(5)]
        code = int(m.group(1) or m.group(2) or m.group(3), 16) if m.group(4) is None else int(m.group(4), 8)
        if not 0 < code < 0x110000 or (m.group(4) and code > 255):
            raise ValueError(m.group(0))
        return chr(code)
    try:
        return ESCAPED.sub(one, value)
    except ValueError:
        return value


def hwdb_names(root: Path) -> set[str]:
    """The properties that the hardware database can give to a device."""
    names = set()
    for f in files(root, HWDB, ".hwdb"):
        names.update(re.findall(r"^ ([^\s#=]+)=", f.read_text(errors="replace"), re.M))
    return names or {"*"}


def hwdb_wide(root: Path) -> set[str]:
    """The properties that the hardware database can give to every device of a kind: those of an entry with a match that names no maker's number (v and four hex digits),
    such as "evdev:input:b*" or "evdev:name:*". Fail closed: without a hardware database every property counts."""
    names, matches = set(), []
    for f in files(root, HWDB, ".hwdb"):
        for line in f.read_text(errors="replace").splitlines():                   # (as systemd reads it: an empty line ends an entry, a comment is skipped)
            if not line.strip():
                matches = []
            elif line.lstrip().startswith("#"):
                continue
            elif not line[0].isspace():
                matches.append(line)
            elif any(not re.search(r"v[0-9A-Fa-f]{4}", match) for match in matches) and (prop := re.match(r"\s+([^\s#=]+)=", line)):
                names.add(prop[1])
    return names if hwdb_names(root) != {"*"} else {"*"}


def answer(values, op: str, nocase: bool, pattern: str) -> int:
    """Does "a|b*" fit? All values: yes, some: maybe, none: no. The other way around for !=."""
    hits = sum(any(fnmatch(p, v, nocase) for p in pattern.split("|")) for v in values)
    got = YES if hits == len(values) else MAYBE if hits else NO
    return got if op == "==" else YES - got


def asks(token, dev: Device, env: set[str]) -> int:
    """Does this part of a rule hold for such a device? env: the properties that it can have by now; a name with * stands for many."""
    key, attr, op, nocase, value = token
    if key == "KERNEL":
        return answer(dev.names, op, nocase, value)
    if key == "SUBSYSTEM":
        return answer([dev.subsystem], op, nocase, value)
    if key == "ENV" and attr == "DEVTYPE" and attr not in env:                                                # of these kinds of devices only disks and AI processors have one
        return answer({"block": ["disk", "partition"], "accel": ["accel_minor"]}.get(dev.subsystem, [""]), op, nocase, value)
    if key == "ENV" and attr in ("DEVNAME", "SUBSYSTEM") and not any(fnmatch(e, attr) for e in env):
        # the kernel's, for real hardware too (a rule cannot rename a node), as long as no import can have given the property another value (second tester, F3)
        return answer((dev.nodes or [""]) if attr == "DEVNAME" else [dev.subsystem], op, nocase, value)
    if key == "ATTR" and dev.parents is None and re.fullmatch(r"(power/)?[A-Za-z0-9_-]+", attr) and attr not in ("device", "subsystem", "driver", "module"):
        # ATTR asks the device itself, ATTRS its parents too. The node of real hardware is a class device whose own attributes the kernel fixes: dev, uevent and power/...
        # (an idVendor is the USB device's, so 40-usb_modeswitch.rules' ATTR{idVendor}=="..." is not about it; the first builds on GitHub, 2026-12-15). Only a plain name is
        # answered so: udev also reads "/device/x", ".//device/x", and names with % or $ that it fills in first, such as "%Pdevice/x" (second tester, F1)
        return MAYBE if attr in dev.attrs or "*" in dev.attrs or attr.startswith("power/") else NO          # ("*": a USB device's own node, which has many)
    if dev.parents is None:
        return MAYBE
    if dev.above == ["pci"] and key in ("KERNELS", "DRIVERS"):                                                # its place on the PCI bus and its driver differ from model to model
        return MAYBE
    if key == "KERNELS":                                                                                      # the keys with an S at the end also ask the parents
        return answer(dev.names + dev.parents, op, nocase, value)
    if key == "SUBSYSTEMS":
        return answer([dev.subsystem] + dev.above, op, nocase, value)
    if key in ("DRIVER", "DRIVERS"):
        return answer([""], op, nocase, value)
    if key in ("ATTR", "ATTRS"):                                                                              # an attribute that is missing fits neither == nor !=
        if re.search(r"[%$]", attr):                                                                          # udev fills in % and $ first (second tester, E4)
            return MAYBE
        plain = re.sub(r"^(/+|\./+|device/+)+", "", attr)                                                     # udev reads "/name", ".//name" and "device/name" as well
        return MAYBE if plain in dev.attrs or re.match(r"\[|power/|.*\.\.", plain) else NO                    # ("[dmi/id]board_name" asks another device)
    if key == "ENV" and attr not in env and not any("*" in e and fnmatch(e, attr) for e in env):
        return answer([""], op, nocase, value)                                                                # nothing sets it, so it is empty
    return MAYBE


def narrow(key: str, attr: str, pattern: str, nocase: bool) -> bool:
    """Does every alternative of a pattern fit only certain products? Not if it fits the empty string (a device without the attribute too) or begins with a wildcard
    ("*Keyboard*", "[0-9a-f]*"), if it fits a value that ordinary keyboards and mice have or a number that no rule names, or, for a parent's name, if it fits HID devices of any
    maker on one bus ("*0003:*"). (Before, "*|x", "[0-9a-f]*" and "*Keyboard*" counted as certain products. Tester of 0.1.8, F1.)"""
    for p in pattern.split("|"):
        if fnmatch(p, "", nocase):
            return False
        if key == "KERNELS":
            if not re.search(r"[:*][0-9A-Fa-f]{4}", p) or any(all(fnmatch(p, f"{bus}:{maker}", nocase) for maker in HID_MAKERS) for bus in BUSES):
                return False
        elif p[:1] in ("*", "?", "[") or any(fnmatch(p, v, nocase) for v in (UNUSUAL if attr in NUMBERED else ORDINARY)):
            return False
    return True


def picks(token, broad=frozenset()) -> int:
    """1: only certain devices fit this condition, by their maker, their product or a kind that nobody types on. -1: all but such devices fit. 0: it is about something else.
    broad: properties that an earlier rule sets for every such device; a condition on one of them picks only by a value that names certain products."""
    key, attr, op, nocase, value = token
    if key == "ENV" and any(fnmatch(b, attr) for b in broad):
        certain = narrow(key, attr, value, nocase) and not any(fnmatch(p, v, nocase) for p in value.split("|") for v in ("0", "1", "x", "yes", "true"))
        return 0 if not certain else 1 if op == "==" else -1
    if key == "ENV" and not any(fnmatch(c, attr) for c in COMMON):                                          # a property that only certain devices have
        alternatives = value.split("|")
        if any(fnmatch(p, "", nocase) for p in alternatives) != (op == "=="):                                 # it does not hold without the property: ENV{X}=="?*", ENV{X}!=""
            return 1
        return -1 if op == "!=" or not any(fnmatch(p, v, nocase) for p in alternatives for v in ("0", "1", "x")) else 0          # ENV{X}=="" or !="1"; ENV{X}=="*" is all
    if key in ("ATTR", "ATTRS"):
        attr = re.sub(r"^(\./|device/)+", "", attr)
        certain = attr in PRODUCT and narrow(key, attr, value, nocase) or attr == "capabilities/key" and op == "==" and all(NO_KEYS.fullmatch(p) for p in value.split("|"))
    else:
        certain = key == "KERNELS" and narrow(key, attr, value, nocase)                                     # the maker's number, as in "0003:046D:C2DD.*" and "*28DE:*"
    return 0 if not certain else 1 if op == "==" else -1


def static_nodes(tokens) -> list[str]:
    return [v.removeprefix("static_node=") for key, _, op, _, v in tokens if key == "OPTIONS" and op not in ASKS and v.startswith("static_node=")]


def static_node(name: str) -> str | None:
    """The node that OPTIONS+="static_node=NAME" gives its rights to at every start of udevd: it opens "/dev/" + NAME and follows links. None if NAME is not a plain name (".",
    "..", "//", or a folder of links such as char/, block/ and by-id/): this check does not follow those. (Before, "./uhid" and "input/../uhid" were not read as /dev/uhid.
    Tester of 0.1.8, F1.)"""
    parts = name.split("/")
    if any(p in ("", ".", "..") or p.startswith("by-") for p in parts) or parts[0] in ("char", "block"):
        return None
    return "/dev/" + name


def braces(path: str) -> list[str]:
    """{a,b} expanded, as glob() does it for systemd-tmpfiles (GLOB_BRACE)."""
    m = re.search(r"\{([^{}]*)\}", path)
    if not m:
        return [path]
    return [x for option in m[1].split(",") for x in braces(path[:m.start()] + option + path[m.end():])]


def tmpfiles_paths(path: str) -> list[str]:
    """The paths that a tmpfiles.d line names, as patterns: a specifier ("%h") may be anything, braces are expanded, and the path is cleaned as path_simplify() does it ("//",
    "/./"); ".." is taken away too, which systemd-tmpfiles 255 refuses. (Before, "//dev/uhid", "/dev/./uhid" and "/dev/{uhid,uinput}" were not read. Tester of 0.1.8, F1.)"""
    path = re.sub(r"%.", lambda m: "%" if m[0] == "%%" else "*", path)
    paths = braces(path) if path.count("{") <= 8 else ["*"]                       # (more than that: anything)
    return [os.path.normpath(re.sub(r"^/+", "/", p)) for p in paths]


def tmpfiles_opens(part: list[str]) -> bool:
    """Does a tmpfiles.d line give what it names to anybody but root: an ACL, an extended attribute (a security label), rights for others, or a user or group?"""
    mode, user, group = (part[2:5] + ["-"] * 3)[:3]
    if part[0][:1] in ("a", "A", "t", "T"):
        return True
    if mode != "-" and (not re.fullmatch(r"[:~]*[0-7]+", mode) or int(mode.lstrip(":~"), 8) & 0o006):
        return True
    return any(v.lstrip(":") not in ("-", "", "root", "0") for v in (user, group))


def tmpfiles_covers(part: list[str], node: str) -> bool:
    """Does the line act on this node: by its path, or (Z and A) on a folder above it?"""
    return any(fnmatch(p, node) or part[0][:1] in ("Z", "A") and fnmatch(p.rstrip("/") + "/*", node) for p in tmpfiles_paths(part[1]))


def for_device(all_rules, dev: Device, hwdb: set[str], wide: set[str] = frozenset()):
    """The rules that can apply to such a device, and whether each is about every one of its kind. A GOTO is followed on all ways that a device can take, so no rule is left out.
    wide: the properties that the hardware database can give to every device of a kind (hwdb_wide)."""
    env, broad, file = {*ANY_ENV, *dev.env}, set(), None
    labels = {(f, value): i for i, (f, _, _, tokens) in enumerate(all_rules) for key, _, _, _, value in tokens if key == "LABEL"}
    # what an AI processor's driver adds to sysfs differs from model to model: in a file that names such devices every attribute may be one of theirs
    about_ai = {f for f, _, _, tokens in all_rules if dev.what == AI and any(key in ("KERNEL", "SUBSYSTEM", "SUBSYSTEMS", "ENV") and "accel" in value for key, _, _, _, value in tokens)}
    for i, (f, n, text, tokens) in enumerate(all_rules):
        if f != file:
            file, here, ways = f, True, {}                                       # here: who gets to this rule? True: every such device, False: certain ones, None: nobody
        for key, _, _, _, value in tokens:                                       # ways: the same for those who jump to a label ahead
            if key == "LABEL" and value in ways:
                here = bool(here) or ways.pop(value)
        asked = [(t, MAYBE if t[0] in ("PROGRAM", "IMPORT") or (t[0] == "ATTRS" or t[0] == "ATTR" and "device/" in t[1]) and f in about_ai else asks(t, dev, env)) for t in tokens if t[2] in ASKS or t[0] in ("PROGRAM", "IMPORT")]
        applies = here is not None and all(a != NO for _, a in asked)
        static = any(static_node(v) in dev.nodes for v in static_nodes(tokens))
        if not applies and not static:                                           # (a static node gets its rights at every start, whatever is asked and whoever gets here)
            continue
        # the name of an I2C bus, "SMBus I801 adapter at 0400", says what kind of bus it is and names no product; the name of an input device does, and no such bus is below one
        bus_name = dev.what == I2C and not any(key == "SUBSYSTEMS" and op == "==" and value == "input" for key, _, op, _, value in tokens)
        picked = [0 if bus_name and t[1] == "name" else picks(t, broad) for t, a in asked if a == MAYBE]
        every = bool(here) and 1 not in picked
        yield f, n, text, tokens, every
        for key, attr, op, _, value in tokens if applies else []:
            if key == "ENV" and op not in ASKS:
                env.add(attr)
                if every:                                                        # set for every such device: a later ENV{X}=="1" picks nobody in particular
                    broad.add(attr)
            elif key == "IMPORT" and attr == "builtin":
                name = value.split()[0]
                env.update(hwdb if name == "hwdb" else BUILTIN.get(name, ["*"]))
                if name == "hwdb" and every:
                    broad.update(wide)
            elif key == "IMPORT" and attr in ("db", "parent", "cmdline"):
                env.add("*" if attr == "parent" and re.search(r"[%$]", value) else value)
                if attr == "cmdline" and every:                                  # the same boot line for every device
                    broad.add(value)
            elif key == "IMPORT" and attr == "file":                             # (what a program prints is for the person who reads the rule)
                env.add("*")
                if every:                                                        # the same file for every device
                    broad.add("*")
            elif key == "GOTO" and labels.get((f, value), -1) > i:               # udev ignores a GOTO without a label ahead
                ways[value] = ways.get(value, False) or every
                here = here and any(p >= 0 for p in picked) if picked else None


def gives_away(dev: Device, tokens, every: bool) -> bool:
    """Does the rule give such a device to anybody but root, or may it? A program that root runs for the device may (chown, chgrp, install ...), so every such program counts,
    and so does every owner and group but root. (Before, only chmod and setfacl in a program counted, and owner and group not at all. Tester of 0.1.8, F1.)"""
    if runs_as_root(tokens) and dev.what != LOOP:
        return True
    late = any(key == "TAG" and op == "==" and "uaccess" in value for key, _, op, _, value in tokens)          # systemd's own last step for the devices that have the tag
    for key, attr, op, _, value in tokens:
        if key in ("RUN", "PROGRAM", "IMPORT") and re.search(r"\b(chmod|chown|chgrp|setfacl)\b", value):
            return True
        if op in (*ASKS, "-="):
            continue
        if key in ("OWNER", "GROUP") and value not in ("root", "0"):               # (with a group and no MODE udev makes it 0660)
            return True
        if key == "MODE" and (not re.fullmatch(r"[0-7]+", value) or int(value, 8) & 0o006):
            return True
        handed_out = re.fullmatch(r"uaccess|xaccess-.*", value) and (key == "TAG" or key in ("RUN", "IMPORT") and attr == "builtin" and not late)
        if handed_out and (dev.what in PRIVATE or every and dev.what in (*TYPING, LOOP, I2C)):
            return True
    return False


LATER = ("SYSTEMD_WANTS", "REMOVE_CMD")                                         # properties with which root starts a unit, or a command when the device goes away


def runs_as_root(tokens) -> bool:
    return any(key in ("RUN", "PROGRAM", "IMPORT") and attr in ("", "program") or key == "ENV" and attr in LATER and op not in ASKS
               for key, attr, op, _, value in tokens if value)


# A program that only removes the device's own node takes access away and gives none. Bazzite 45.20261207's 51-these-are-not-joysticks-rm.rules does it for hundreds of
# keyboards and other devices that call themselves joysticks (the first build on GitHub, 2026-12-15). $devnode and %N are always the node's own name. %E{DEVNAME} and
# $env{DEVNAME} are the property, which udev 255 let a hardware database, an imported file and a program's output change (second tester, F2, UNIT): they pass only while no
# rule can give it another value: none sets ENV{DEVNAME} (udev refuses that), none imports a file, none imports a pattern that fits DEVNAME or that udev fills in first
# (IMPORT{parent}, IMPORT{db}, IMPORT{cmdline}), and the hardware database sets no DEVNAME. Not followed: what a program run with IMPORT{program} prints; each such program
# for an input device is read (KNOWN), but whether one can print a line of its own (from a name that a device chose) was not checked (KI-49).
REMOVES_NODE = re.compile(r"(?:/usr)?/bin/rm (?:%E\{DEVNAME\}|\$env\{DEVNAME\}|\$devnode|%N)")


def devname_fixed(all_rules, hwdb=frozenset()) -> bool:
    """Can no rule change DEVNAME? (Fail closed: an import of a file, or of a pattern that fits DEVNAME, counts as a change.)"""
    for *_, tokens in all_rules:
        for key, attr, op, _, value in tokens:
            if op in ASKS:
                continue
            if key == "ENV" and attr == "DEVNAME" or key == "IMPORT" and (attr == "file" or attr in ("parent", "db", "cmdline") and any(fnmatch(p, "DEVNAME") for p in value.split("|"))):
                return False
            if key == "IMPORT" and attr == "parent" and re.search(r"[%$]", value):                               # udev fills in this pattern first
                return False
    return not any(fnmatch(n, "DEVNAME") for n in hwdb)


def without_removal(tokens, fixed: bool):
    """The rule without the programs that only remove the device's own node (REMOVES_NODE): by $devnode or %N always, by DEVNAME while no rule can change it."""
    return [t for t in tokens if not (t[0] == "RUN" and t[1] in ("", "program") and t[2] not in ASKS and REMOVES_NODE.fullmatch(t[4])
                                      and (fixed or re.search(r"\$devnode|%N", t[4])))]


# A program that root runs for some other device can still open an input node by its path: "chmod 0666 /dev/hidraw*" in a rule for a USB device. Which device a rule is for
# does not matter then, so the programs of every rule are searched for the input nodes and for uaccess (second tester, F5). What a script does inside is not read (KI-49).
NAMES_INPUT = re.compile(r"/dev/(?:uhid|uinput|vhci|vhost-|accel|hidraw|usb/hiddev|usbmon|input)|hidraw|hiddev|usbmon|uaccess|xaccess")


def names_input(tokens) -> bool:
    return any((key in ("RUN", "PROGRAM") and attr in ("", "program") or key == "IMPORT" and attr == "program" or key == "ENV" and attr in LATER and op not in ASKS)
               and NAMES_INPUT.search(value) for key, attr, op, _, value in tokens)


def fields(line: str) -> list[str]:
    try:
        return shlex.split(line)
    except ValueError:
        return line.split()


PEDALS = ('ATTRS{id/bustype}=="0003", ATTRS{properties}=="0", ATTRS{capabilities/rel}=="0", ATTRS{capabilities/abs}=="[1-9a-f]|[1-9a-f][0-9a-f]|[1-7][0-9a-f][0-9a-f]", '
          'ATTRS{capabilities/key}=="0|' + "|".join(f"[1248]{'0' * n} 0 0 0 0" for n in range(8, 16)) + '", ENV{ID_INPUT_ACCELEROMETER}="", ENV{ID_INPUT_JOYSTICK}="1"')
TAKER = "72-tgos-input-access.rules"                                           # TGOS's: takes the tag "uaccess" from keyboards and mice (KI-83, D-075)
TAKEN = ("/dev/hidraw*", "/dev/usb/hiddev*", "/dev/input/event*", "/dev/input/mouse*", "/dev/bus/usb/*")
# A USB device's own node (/dev/bus/usb/BBB/DDD), which TAKER takes from keyboards and mice. It is not among NODES: the base gives many USB devices to their users, and that
# is not what the rest of this check is about. (Independent review of E-154, RI-3: a later rule could give it back unseen.)
USB_DEVICE = Device("/dev/bus/usb/*", ["usb1", "usb2", "1-1", "1-2", "2-1", "1-1.4", "3-2.1", "1-1.4.2"], "usb", None, None, ["*"], ["DEVTYPE"])
# The properties that TAKER reads, for each kind of node: a value that may pass a keyboard or a mouse over. ID_INPUT_JOYSTICK set (other than to "" or "0") makes TAKER keep
# the node, as a game controller; ID_INPUT_KEY, ID_INPUT_KEYBOARD and ID_INPUT_MOUSE set to anything but "1" take away what it asks for; ID_USB_INTERFACES is usb_id's alone.
# (The touch and tablet properties that TAKER also asks for are not followed: libwacom's database sets ID_INPUT_TABLET=0 on the keyboard and mouse nodes of the tablets it knows, which
# still have ID_INPUT_KEY or ID_INPUT_MOUSE. A residual of KI-83.)
READS = {"/dev/input/event*": ("ID_INPUT_JOYSTICK", "ID_INPUT_KEY", "ID_INPUT_KEYBOARD", "ID_INPUT_MOUSE"),
         "/dev/input/mouse*": ("ID_INPUT_JOYSTICK", "ID_INPUT_KEY", "ID_INPUT_KEYBOARD", "ID_INPUT_MOUSE"), "/dev/bus/usb/*": ("ID_USB_INTERFACES",)}


def unmarks(prop: str, op: str, value: str) -> bool:
    """Can this setting of a property that TAKER reads make it pass a keyboard or a mouse over? A value with % or $ may be anything; += adds to what is there."""
    if prop == "ID_INPUT_JOYSTICK":
        return op == "+=" or value not in ("", "0")
    if prop in ("ID_INPUT_KEY", "ID_INPUT_KEYBOARD", "ID_INPUT_MOUSE"):
        return op == "+=" or value != "1"
    return prop == "ID_USB_INTERFACES"


def hwdb_settings(root: Path):
    """(file, line, the entry's matches, property, value) for every property line of the hardware database, as systemd reads it: an empty line ends an entry, a comment is
    skipped, and a property may begin with ":" or "=" (its priority)."""
    for f in files(root, HWDB, ".hwdb"):
        matches = []
        for n, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
            if not line.strip():
                matches = []
            elif line.lstrip().startswith("#"):
                continue
            elif not line[0].isspace():
                matches.append(line.strip())
            elif prop := re.match(r"\s+[:=]?([^\s#=]+)=(.*)$", line):
                yield f, n, tuple(matches), prop[1], prop[2].rstrip()


def changes_what_taker_reads(root: Path, all_rules, hwdb, wide) -> dict:
    """Rules read before TAKER, and the hardware database, that may set a property that TAKER reads (READS) to a value that passes a keyboard or a mouse over. An import
    from a file, or of a pattern that fits one of those names, counts too. (Programs that root runs for an input node are found as "gives away" and read by a person.)"""
    out = {}
    for dev in [*NODES, USB_DEVICE]:
        props = READS.get(dev.what, ())
        for f, n, text, tokens, _ in for_device(all_rules, dev, hwdb, wide) if props else []:
            if f.name >= TAKER:
                continue
            for key, attr, op, _, value in tokens:
                if op in ASKS:
                    continue
                if key == "ENV" and attr in props and unmarks(attr, op, value) or key == "IMPORT" and (
                        attr == "file" or attr in ("parent", "db", "cmdline") and (re.search(r"[%$]", value) or any(fnmatch(v, p) for v in value.split("|") for p in props))):
                    out.setdefault((f, n, text, f"changes a property that {TAKER} reads, before it ({attr if key == 'ENV' else key + '{' + attr + '}=' + value}), for"),
                                   []).append(dev.what)
    for f, n, matches, prop, value in hwdb_settings(root):
        if any(prop in props for props in READS.values()) and unmarks(prop, "=", value):
            out[f, n, f"{' | '.join(matches)}: {prop}={value}", f"the hardware database changes a property that {TAKER} reads, so that it may pass a keyboard or a mouse over"] = []
    return out


def starts_uaccess(tokens) -> bool:
    """Does the rule start systemd's uaccess helper, which gives the node to the person at the screen?"""
    return any(key in ("RUN", "IMPORT") and attr == "builtin" and op not in ASKS and value.split()[:1] == ["uaccess"] for key, attr, op, _, value in tokens)


def undoes_taker(root: Path, all_rules, hwdb, wide) -> dict:
    """What would undo 72-tgos-input-access.rules. systemd 262 gives a node to the person at the screen when 73-seat-late.rules finds the tag "uaccess" (or an xaccess-... tag)
    among the node's current tags and starts the uaccess helper; TAKER takes the tag away just before. The helper itself asks for "uaccess" among every tag that the node ever had
    (udev-builtin-uaccess.c), and TAG-= cannot take a tag from that list."""
    out = {}
    listed = {f.name: f for f in files(root, RULES, ".rules")}
    if listed.get(TAKER) != root / RULES[-1] / TAKER:
        out[root / RULES[-1] / TAKER, 0, TAKER, "TGOS's rule that takes keyboards and mice from the person at the screen is missing, masked or hidden by another file (KI-83)"] = []
    helper = max((f.name for f, _, _, tokens in all_rules if starts_uaccess(tokens)), default="")
    taken = {value for f, _, _, tokens in all_rules if f.name == TAKER for key, _, op, _, value in tokens if key == "TAG" and op == "-="}       # the tags that TAKER takes away
    for dev in [*NODES, USB_DEVICE]:
        if dev.what not in TAKEN:
            continue
        for f, n, text, tokens, _ in for_device(all_rules, dev, hwdb, wide):
            given = [value for key, _, op, _, value in tokens if key == "TAG" and op not in (*ASKS, "-=")]
            # an xaccess tag starts the helper as "uaccess" does; one that TAKER takes away (systemd's xaccess-debug-appliance) may come before it, as "uaccess" may.
            # (A tag filled in from a property, as 73-seat-late.rules' seat, is not followed.)
            if any(re.fullmatch(r"xaccess-.*", v) and not (f.name < TAKER and v in taken) for v in given):
                out.setdefault((f, n, text, f"gives an xaccess tag that {TAKER} does not take away, or gives it after that file, to"), []).append(dev.what)
            if "uaccess" in given and TAKER < f.name <= helper:
                out.setdefault((f, n, text, f"gives the tag uaccess back after {TAKER} to"), []).append(dev.what)
            # RUN{builtin} runs after the last rule, whatever has been taken away by then: only a start that asks for the tag after TAKER is systemd's last step
            if starts_uaccess(tokens) and (f.name < TAKER or not any(key == "TAG" and op == "==" and "uaccess" in value for key, _, op, _, value in tokens)):
                out.setdefault((f, n, text, f"starts the uaccess helper before {TAKER}, or without asking for the tag uaccess, for"), []).append(dev.what)
    return out


HORI, HORI_TAKER = "99-hori-wheel.rules", "99-tgos-hori-keyboard.rules"         # the base's, and TGOS's, which takes the keyboard and the mouse back (D-231)
# Files of the wheel's driver that the base's rule opens to every account, read in hid-hori 1.1.3: numbers for the wheel, its pedals and its motors, the order of the axes, and
# whether the stick moves a pointer. None says what is typed. `keymap` does, and build.sh takes it out of the base's rule. ("swapp" is a typing error in the rule of driver 1.0.0,
# in the base of 0.1.8 and 0.1.9: there is no such file. A build on that base has to stay possible, D-088.)
HORI_FILES = {"range", "wheel_deadzone", "wheel_sensitivity", "throttle_sensitivity", "brake_sensitivity", "clutch_sensitivity", "ffb_strength", "ffb_vibration", "stick_level",
              "swap", "swapp", "virtual_mouse"}
HORI_RUN = re.compile(r"/bin/sh -c 'cd /sys%p && chmod 666((?: [a-z_]+)+)'|/usr/local/bin/hori-tcs-keymap apply")      # (the second: the base has no such program)


def opens_hori(root: Path, all_rules) -> dict:
    """What the base's rule for HORI's wheel opens without TGOS's taking it back."""
    out = {}
    base = [(f, n, text, tokens) for f, n, text, tokens in all_rules if f.name == HORI]
    if base and {f.name: f for f in files(root, RULES, ".rules")}.get(HORI_TAKER) != root / RULES[-1] / HORI_TAKER:
        out[base[0][0], 0, HORI_TAKER, "TGOS's rule that closes the keyboard of HORI's wheel is missing, masked or hidden by another file (KI-83, D-231)"] = []
    for f, n, text, tokens in base:
        for key, _, op, _, value in tokens:
            if key in ("RUN", "PROGRAM", "IMPORT") and op not in ASKS:
                run = HORI_RUN.fullmatch(value)
                if run is None or not set((run[1] or "").split()) <= HORI_FILES:
                    out[f, n, text, "opens a file of HORI's driver, or runs a program, that nobody read (D-231)"] = []
    return out


def found(root: Path) -> list[tuple[Path, int, str, str]]:
    """(file, line, text, what is wrong) for every rule that gives input away or runs a program for a made-up device. One line for each rule and kind of wrong."""
    all_rules, hwdb, wide, out = rules(root), hwdb_names(root), hwdb_wide(root), {}
    fixed = devname_fixed(all_rules, hwdb)
    for name in sorted(hwdb & set(LATER)):
        out[root / HWDB[-1], 0, name, "the hardware database sets a property with which root runs a program"] = []
    for f, n, text, tokens in all_rules:
        if re.sub(r"[\s,]", "", TOKEN.sub("", text)):
            out[f, n, text, "has a part that this check cannot read"] = []
        if any(static_node(v) is None for v in static_nodes(tokens)):
            out[f, n, text, "names a static node in a way that this check does not follow"] = []
        if names_input(without_removal(tokens, True)):
            out[f, n, text, "runs a program that names an input node or uaccess, for whatever device"] = []
    for dev in NODES:
        for f, n, text, tokens, every in for_device(all_rules, dev, hwdb, wide):
            if gives_away(dev, without_removal(tokens, fixed), every):
                out.setdefault((f, n, text, "gives away"), []).append(dev.what)
    for f in files(root, TMPFILES, ".conf"):
        for n, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
            if line.lstrip().startswith("#") or len(part := fields(line)) < 2:
                continue
            text = " ".join(line.split())
            if part[0][:1] in ("c", "b") and (tmpfiles_opens(part) or (part[2:3] or ["-"])[0] == "-"):          # (without a mode such a node gets 0644)
                out[f, n, text, "makes a device node that others may open"] = []                           # (the number may be that of uhid or of a hidraw node)
            if part[0][:1] == "C" and len(part) > 6 and any(tmpfiles_covers(["Z", part[6]], node) for dev in NODES for node in dev.nodes):
                out[f, n, text, "copies a device node, which keeps its number"] = []
            if not tmpfiles_opens(part):
                continue
            for dev in NODES:
                if any(tmpfiles_covers(part, node) for node in dev.nodes):
                    out.setdefault((f, n, text, "gives away"), []).append(dev.what)
    out.update(undoes_taker(root, all_rules, hwdb, wide))
    out.update(changes_what_taker_reads(root, all_rules, hwdb, wide))
    out.update(opens_hori(root, all_rules))
    for dev in MADE:
        for f, n, text, tokens, _ in for_device(all_rules, dev, hwdb, wide):
            if runs_as_root(without_removal(tokens, fixed)):
                out.setdefault((f, n, text, "runs a program as root for what any program can make up with /dev/uinput:"), []).append(dev.what)
    return [(f, n, text, f"{what} {', '.join(devices)}".strip()) for (f, n, text, what), devices in out.items()]


# (file, the rule's whole text): why it is all right. The first fifteen were read in the bases of 0.1.8; all of them were in the base of 0.1.7 too, except the one of
# logitech-trueforce. The next six were added when owner, group, every program and every unit came to count (tester of 0.1.8, F1). The last seventeen were printed by the first
# builds on GitHub, 2026-12-15, and the two of 80-gpu-reset.rules after them. Their text is systemd 262.2's as it stands in
# systemd's source, and the package's as evidence/fixes/real-pc/base/wheel-package.txt shows it. Whether Fedora's text is the same shows at the next build of the image.
WHEEL = ("only a real racing wheel with this maker's USB number: its axes and buttons can be read and turned by other users' programs too. (hid-hori 1.1.3 also makes a "
         "keyboard and a mouse below HORI's wheel; 99-tgos-hori-keyboard.rules, read later, closes those two; opens_hori asks for it.)")
SETTINGS = " ".join("/sys/class/hidraw/%k/device/" + name for name in (
    "wheel_*", "range", "range_restore", "gain", "autocenter", "combine_pedals", "damper_level", "spring_level", "friction_level"))
KNOWN = {
    ("50-udev-default.rules", 'SUBSYSTEM=="input", KERNEL=="js[0-9]*", MODE="0664"'): "systemd's own: everybody may read the old joystick nodes; keyboards and mice have none",
    ("99-fanatec-wheel-perms.rules", 'SUBSYSTEMS=="usb", ATTRS{idVendor}=="0eb7", MODE="0666"'): WHEEL,
    ("50-udev-default.rules", 'KERNEL=="loop-control", GROUP="disk", OPTIONS+="static_node=loop-control"'):
        "systemd's own: the group disk may use every disk anyway, and TGOS's installer puts its user into wheel only",
    ("50-udev-default.rules", 'SUBSYSTEM=="block", GROUP="disk"'): "systemd's own: every disk belongs to the group disk, and TGOS's installer puts its user into wheel only",
    ("60-openrgb.rules", 'KERNEL=="i2c-[0-99]*", TAG+="uaccess"'): "72-tgos-mainboard-bus.rules takes the tag away again, except for graphics cards, docks and USB (D-237)",
    ("60-ddcutil-i2c.rules", 'SUBSYSTEM=="i2c-dev", KERNEL=="i2c-[0-9]*", ATTRS{class}=="0x03*", TAG+="uaccess"'): "the buses of graphics cards: KDE sets the brightness of monitors",
    ("69-vhba.rules", 'KERNEL=="vhba_ctl", SUBSYSTEM=="misc", TAG+="uaccess"'): "the driver vhba is closed (D-235, tgos-closed-virtual-drives.conf; modules-check.py keeps it "
        "so), and without it there is no such node. Whoever opens it for CDEmu needs this rule",
    **{("99-hori-wheel.rules", f'SUBSYSTEM=="{s}", ATTRS{{idVendor}}=="0f0d", ATTRS{{idProduct}}=="{p}", MODE="0666", '
        'ENV{ID_INPUT_JOYSTICK}="1", ENV{ID_CLASS}="joystick", TAG+="uaccess"'): WHEEL for s in ("hidraw", "input") for p in ("0186", "017a")},
    **{(f, f'{start}KERNEL=="input*", ATTRS{{name}}=="Lic Pro Controller", RUN{{program}}+="/bin/sh -c \'udevadm test-builtin uaccess /sys/%p/../../hidraw/hidraw*\'"'):
       "gives the person at the screen the hidraw node beside such a controller; a made-up device has none there, and nothing that its maker chose gets into the command"
       for f, start in (("60-steam-input.rules", ""), ("71-powera-gdu.rules", 'ACTION!="remove", '))},
    ("71-seat.rules", 'SUBSYSTEM=="input", ATTR{name}=="Wiebetech LLC Wiebetech", RUN+="/usr/bin/loginctl lock-sessions"'):
        "systemd's own: locks the screen, which a program may do anyway",
    **{("50-udev-default.rules", f'KERNEL=="{n}", GROUP="kvm", MODE="0666", OPTIONS+="static_node={n}"'): "systemd's own, as Fedora sets it: 72-tgos-vm-devices.rules, read later, "
       "gives the device to root and the group kvm only (D-260)" for n in ("vhost-net", "vhost-vsock")},
    **{("72-tgos-vm-devices.rules", f'KERNEL=="{n}", GROUP="kvm", MODE="0660", OPTIONS+="static_node={n}"'): "TGOS's own (KI-214, D-260): nobody is in the group kvm until the "
       "owner says so" for n in ("vhost-net", "vhost-vsock")},
    ("50-udev-default.rules", 'SUBSYSTEM=="accel", GROUP="render", MODE="0666"'): "systemd's own, as Fedora sets it: 72-tgos-ai-processor.rules, read later, gives the device to root and "
       "the group render only (D-272)",
    ("72-tgos-ai-processor.rules", 'SUBSYSTEM=="accel", GROUP="render", MODE="0660"'): "TGOS's own (KI-319, D-272): no person is in the group render until the PC's owner says so",
    ("80-iio-sensor-proxy.rules", 'TAG+="systemd", ENV{SYSTEMD_WANTS}+="iio-sensor-proxy.service"'):
        "starts the service that reads the sensors for turning the screen; it gets no more than numbers",
    ("80-libinput-device-groups.rules", 'ATTRS{phys}=="?*", IMPORT{program}="/usr/lib/udev/libinput-device-group %S%p"'):
        "libinput's own: reads the device's entry in /sys and prints a group name",
    **{("90-libinput-fuzz-override.rules", f'ATTRS{{capabilities/abs}}!="0", ENV{{{e}}}=="1", IMPORT{{program}}="/usr/lib/udev/libinput-fuzz-extract %S%p", '
        'RUN{program}+="/usr/lib/udev/libinput-fuzz-to-zero %S%p", GOTO="libinput_fuzz_override_end"'):
       "libinput's own: sets the noise filter of this one device" for e in ("ID_INPUT_TOUCHPAD", "ID_INPUT_TOUCHSCREEN")},
    ("99-input-remapper.rules", 'ACTION=="add", SUBSYSTEM=="input", KERNEL=="event*", ENV{ID_PATH}!="platform-sound", ATTRS{phys}!="input-remapper*", '
     'TEST=="/run/tgos-input-remapper", RUN+="/bin/input-remapper-control --command autoload --device $env{DEVNAME}"'):          # (quiet-start.py added TEST)
        "asks the input remapper for the key map that the user has saved for a device of this name",
    ("70-logitech-trueforce.rules", rf'''RUN+="/bin/sh -c 'for f in {SETTINGS}; do [ -e \"$$f\" ] || continue; chmod 0666 \"$$f\"; done'"'''):
        "only a real Logitech wheel: everybody may change its settings (range, force, pedals, lights). The one file among them that takes raw commands for the wheel, "
        "wheel_hidpp_debug, is not in the driver of the image",
    ("50-udev-default.rules", 'SUBSYSTEM=="input", GROUP="input"'): "systemd's own: every input node belongs to the group input. TGOS's installer "
        "puts its user into wheel only (lab/image-iso.sh); whoever is put into input later can read every keyboard",
    ("50-udev-default.rules", 'ACTION=="remove", ENV{REMOVE_CMD}!="", RUN+="$env{REMOVE_CMD}"'): "systemd's own: when a device goes away it runs what a rule or the hardware "
        "database put into REMOVE_CMD, and this check counts each of those as running a program",
    ("60-fido-id.rules", 'SUBSYSTEM=="hidraw", IMPORT{program}="fido_id"'): "systemd's own: reads the HID description of the device in /sys and prints whether it is a "
        "security key (FIDO); it changes no rights",
    ("99-systemd.rules", 'ENV{ID_SMARTCARD_READER}=="?*", TAG+="systemd", ENV{SYSTEMD_WANTS}+="smartcard.target", ENV{SYSTEMD_USER_WANTS}+="smartcard.target"'):
        "systemd's own: a smart-card reader starts the target of that name, which is no program",
    ("99-systemd.rules", 'ENV{SYSTEMD_MACHINE_TAG}=="?*", TAG+="systemd", ENV{SYSTEMD_WANTS}+="systemd-machine-tag@$env{SYSTEMD_MACHINE_TAG}.service"'):
        "systemd's own: a device with this property adds a word to the machine's tags in systemd-hostnamed (systemd-machine-tag@.service); nothing is done with the device",
    ("70-logitech-trueforce.rules", 'SUBSYSTEM=="input", KERNEL=="event*", ATTRS{idVendor}=="046d", ATTRS{idProduct}=="c262|c266|c267|c26d|c26e|c268|c272|c276", '
     'GROUP="input", MODE="0660", TAG+="uaccess"'): "only a real Logitech wheel with these USB numbers: its event nodes get the group that every input node has, and go to the "
        "person at the screen",
    # The rest were printed by the first builds on GitHub (2026-12-15), which read the real base; only the line itself was seen, not the rest of its file.
    ("11-dm-lvm.rules", 'IMPORT{program}="/usr/bin/dmsetup splitname --nameprefixes --noheadings --rows $env{DM_NAME}"'):
        "lvm2's own: prints the parts of a device-mapper name (DM_NAME, which the kernel gives such devices) as properties; it changes no rights",
    ("95-dm-notify.rules", 'ENV{DM_COOKIE}=="?*", RUN+="/usr/bin/dmsetup udevcomplete $env{DM_COOKIE}"'):
        "lvm2's own: tells the tool that waits for a device-mapper event (DM_COOKIE, from the kernel) that udev is done with it; it changes no rights",
    ("70-uaccess.rules", 'ENV{ID_GPHOTO2}=="?*", TAG+="uaccess"'): "systemd's own: gives the person at the screen what libgphoto2's hardware database calls a camera. "
        "The database names cameras by USB number or by the still-image interface class; a keyboard or a HID node gets the property only if the hardware is built to look so",
    **{("80-stelladaptor-joystick.rules", f'KERNEL=="event*", NAME="input/%k", ATTRS{{idVendor}}=="04d8", ATTRS{{idProduct}}=="{p}", ACTION=="add", '
        'RUN+="/usr/bin/evdev-joystick --e /dev/input/%k --d 0"'): "only a real USB adapter for old joysticks with these USB numbers: evdev-joystick (linuxconsoletools) sets "
       "the dead zone of its axes to 0; it changes no rights" for p in ("beef", "fa1d", "f947", "f809", "f6ec", "f6eb", "d4e2", "edec", "edd9")},
    ("90-dolphin-motion.rules", 'SUBSYSTEM=="input", KERNEL=="event*", ATTRS{name}=="*Motion Sensors", TAG+="uaccess"'):
        "Dolphin's: gives the person at the screen the motion sensors that the kernel's drivers for game controllers make (hid-playstation and hid-nintendo name them "
        "'... Motion Sensors'). A device made with /dev/uinput under such a name belongs to the program that made it; a real keyboard would have to call itself so",
    ("99-fanatec-wheel-perms.rules", 'RUN{program}+="/usr/bin/evdev-joystick --evdev $devnode --deadzone 0 --fuzz 0"'):
        "evdev-joystick sets the dead zone and noise filter of the node's axes ($devnode is the kernel's name); it changes no rights",
    ("99-fanatec.rules", "RUN+=\"/bin/sh -c '/usr/bin/evdev-joystick --evdev $devnode --deadzone 0 --fuzz 0 --flatness 0; /usr/bin/evdev-joystick --evdev $devnode "
     "--axis 3 --min -128 --max 128; /usr/bin/evdev-joystick --evdev $devnode --axis 4 --min -128 --max 128'\""):
        "evdev-joystick sets the dead zone, noise filter and range of the node's axes ($devnode is the kernel's name, put in by udev before the shell runs); it changes no rights",
    ("99-fanatec.rules", 'SUBSYSTEMS=="usb", ATTRS{idVendor}=="0eb7", GROUP="games", MODE="0660"'):
        "only a real racing wheel with this maker's USB number: its nodes go to the group games. TGOS's installer puts its user into wheel only; whoever is put into games "
        "can read and write them (KI-53)",
    ("99-razer.rules", 'SUBSYSTEM=="usb|input|hid", GROUP:="plugdev"'): "openrazer's: the nodes that this file reaches go to the group plugdev. Its test of Razer's USB "
        "number was not seen; without it every input node goes to plugdev, as 50-udev-default.rules gives every input node to the group input. TGOS's installer puts its user "
        "into wheel only; whoever is put into plugdev can read and write those nodes (KI-53)",
    **{("72-tgos-input-access.rules", f'SUBSYSTEM=="{s}", KERNEL=="{k}*", PROGRAM=="/usr/libexec/tgos/tgos-hid-keyboard %S%p", RESULT=="{r}", '
        'GOTO="tgos_input_access_end"'): "TGOS's own (KI-83, D-075, D-077, D-480): reads the report descriptors of the node's HID device in /sys and prints keyboard, none, "
       "valve-controller or known-controller; it changes no rights, and unless it prints none (or, for a hidraw node, one of the two controllers) the next line takes the node "
       "away from the person at the screen" for s, k, r in (("hidraw", "hidraw", "none|valve-controller|known-controller"), ("usbmisc", "hiddev", "none"))},
    ("60-input-tgos-pedals.rules", PEDALS): "TGOS's own (KI-571, D-481): pedals and handbrakes that udev takes for a motion sensor or for nothing count as game controllers. It asks for "
       "a USB device with axes 0 to 10 alone, no relative axis, and no key or a single joystick button, so no keyboard, mouse or touch surface is one",
    **{("80-gpu-reset.rules", f'ACTION=="change", ENV{{DEVNAME}}=="/dev/dri/card0", ENV{{RESET}}=="1", {cond}, RUN+="{run}"'): "the GPU's reset event: kills the process that the "
       "event names, or restarts the login screen; it changes no rights on any node. (The check answers its DEVNAME question exactly only while no import can have set it)"
       for cond, run in (('ENV{PID}!="0"', "/sbin/kill -9 %E{PID}"), ('ENV{FLAGS}=="1"', "/usr/sbin/systemctl restart sddm"))},
}


# Lines of game-devices-udev (the base's 71-*-gdu.rules) that set ID_INPUT_JOYSTICK before 72-tgos-input-access.rules, so that Steam Input and SDL read
# these controllers as controllers: each names one controller by its exact name (one name prefix) or by 8BitDo's USB numbers. The first builds on GitHub
# printed all 24 (2026-12-15, the check of the independent review's RI-4). A keyboard that carried one of these names or numbers would keep its node as a
# controller does (KI-83, a residual); a line that matches more, or sets more, still stops the build.
GDU = ("game-devices-udev: one game controller, named by its exact name or its maker's USB numbers, counts as a joystick so that Steam Input and SDL read it; "
       "the rule keeps its node as a controller's")
_GDU_LINE = 'ACTION!="remove", {s}=="input", {m}, ENV{{ID_INPUT_JOYSTICK}}="1", TAG+="uaccess"'
KNOWN_GDU = {(f, _GDU_LINE.format(s=s, m=m)): GDU for f, s, m in (
    *(("71-8bitdo-gdu.rules", "SUBSYSTEM", f'ATTRS{{name}}=="{n}"') for n in (
        "8Bitdo FC30 GamePad", "8Bitdo FC30 II", "8Bitdo NES30 GamePad", "8Bitdo SFC30 GamePad", "8Bitdo SNES30 GamePad", "8Bitdo FC30 Pro",
        "8Bitdo NES30 Pro", "8Bitdo SF30 Pro", "8Bitdo SN30 Pro", "8BitDo SN30 Pro+", "8Bitdo SF30 Pro 8BitDo SN30 Pro+", "8Bitdo Joy",
        "8Bitdo NES30 Arcade", "8Bitdo Zero GamePad", "8Bitdo N64 GamePad", "8BitDo Pro 2", "8BitDo Pro 3", "8BitDo Arcade Stick",
        "8BitDo Ultimate 2 Wireless")),
    *(("71-8bitdo-gdu.rules", "SUBSYSTEM", f'ATTR{{id/vendor}}=="2dc8", ATTR{{id/product}}=="{p}"') for p in ("6006", "6003", "6009")),
    ("71-8bitdo-gdu.rules", "SUBSYSTEMS", 'ATTRS{id/product}=="3010", ATTRS{id/vendor}=="2dc8"'),
    ("71-personal_communication_systems_inc-gdu.rules", "SUBSYSTEM", 'ATTRS{name}=="Twin USB Gamepad*"'))}

# Entries of the hardware database that change a property that 72-tgos-input-access.rules reads (independent review of E-154, RI-4): (file, "matches: PROPERTY=value"): why
# it is all right. They are systemd v262.2's 60-input-id.hwdb (sha256 fae575e3...; tests/fixtures/udev), each named by systemd's comment; the base has systemd 262.2. A
# device that the database calls a game controller keeps its node (as a game controller does); "id-input:modalias:" matches one product's vendor and product numbers.
CONTROLLER = "a game controller that input_id does not recognize as one (systemd's comment names it); no keyboard, so the rule keeps its node as a controller's"
STILL_KEYS = ("a keyboard that systemd says is no mouse; its node keeps ID_INPUT_KEY and ID_INPUT_KEYBOARD (input_id sets them for its keys; the entry does not touch them), "
              "and the rule takes it by those")
ELITE = ("a game controller that also declares a keyboard, for the keys that its owner puts on a button; its node keeps ID_INPUT_KEYBOARD, and the rule keeps it as a controller's "
         "(KI-570, D-480)")
NO_INPUT = "systemd says this is no input device (it also sets ID_INPUT to 0 or nothing): an LED or RGB controller that reports itself as a mouse or a keyboard"
KNOWN_HWDB = {("60-input-id.hwdb", f"{m}: {s}"): why for m, s, why in (
    ("id-input:modalias:input:b0003v07C0p1125*", "ID_INPUT_MOUSE=", "Code Mercenaries' 'Virtual RC USB', an adapter for a model's remote control in simulators: " + CONTROLLER),
    ("id-input:modalias:input:b0003v07C0p1125*", "ID_INPUT_JOYSTICK=1", "Code Mercenaries' 'Virtual RC USB': " + CONTROLLER),
    ("id-input:modalias:input:b0003v2516p01C9*", "ID_INPUT_MOUSE=0", "Cooler Master's 'ARGB GEN-2 controller': " + NO_INPUT),
    ("id-input:modalias:input:b0003v1781p0898*", "ID_INPUT_JOYSTICK=1", "'GOLD WARRIOR SIM PhoenixRC 10411R', a simulator's remote-control adapter: " + CONTROLLER),
    ("id-input:modalias:input:b0005v045Ep0B22e0517*", "ID_INPUT_JOYSTICK=1", "Microsoft's 'XBox Series Elite controller' over Bluetooth, one firmware: " + ELITE),
    ("id-input:modalias:input:b0003v046DpC098e0111-e0,1,2,3,* | id-input:modalias:input:b0003v046DpC0A9e0111-e0,1,2,3,*", "ID_INPUT_KEYBOARD=0",
     "Logitech's G502 X Lightspeed and PRO X3 SUPERSTRIKE by cable, 'the macro/G-key interface is not a keyboard': the entry leaves ID_INPUT_KEY, which input_id sets "
     "for its keys, and the rule takes the node by that"),
    ("id-input:modalias:input:b0005v046DpB35Fe0022*", "ID_INPUT_MOUSE=0", "Logitech's G915 TKL over Bluetooth: " + STILL_KEYS),
    ("id-input:modalias:input:b0003v046Dp408Ae0111*", "ID_INPUT_MOUSE=0", "Logitech's MX Keys: " + STILL_KEYS),
    ("id-input:modalias:input:b0003v046Dp4066e0111*", "ID_INPUT_MOUSE=0", "Logitech's Craft keyboard: " + STILL_KEYS),
    ("id-input:modalias:input:b0003v068Ep00F2*", "ID_INPUT_JOYSTICK=1", "CH Products' Pro Pedals: " + CONTROLLER),
    ("id-input:modalias:input:b0003v044FpB68F*", "ID_INPUT_JOYSTICK=1", "Thrustmaster's T.Pendular Rudder: " + CONTROLLER),
    ("id-input:modalias:input:b0003v26CEp01A2*", "ID_INPUT_KEY=", "ASRock's 'LED Controller': " + NO_INPUT),
    ("id-input:modalias:input:b0003v06A3p0763*", "ID_INPUT_JOYSTICK=1", "Saitek's PLC Pro Flight Rudder Pedals: " + CONTROLLER),
    ("id-input:modalias:input:b0003v11FFpA701*", "ID_INPUT_JOYSTICK=1", "PXN's HB S handbrake: " + CONTROLLER))}
KNOWN_HWDB["61-tgos-controllers.hwdb", " | ".join(f"id-input:modalias:input:b0005v045Ep{p}*k*,130,131,*ra0,1,*" for p in ("0B22", "0B05")) + ": ID_INPUT_JOYSTICK=1"] = (
    "TGOS's own: the Xbox Elite Series 2 over Bluetooth, every firmware, only with the buttons A and B and the left stick: " + ELITE)


# Lines of tmpfiles.d that were read: (file, the line with single spaces): why it is all right. The four of CUPS were found by the first build on GitHub (2026-12-15).
LP = "the parallel port's printers: character major 6 is theirs in Linux's list of fixed device numbers (devices.txt), and no input device has it; group lp"
# All right only while this file of TGOS's, read later, has this line
TAKEN_BACK = {("60-openrgb.rules", 'KERNEL=="i2c-[0-99]*", TAG+="uaccess"'): ("72-tgos-mainboard-bus.rules", 'TAG-="uaccess"'),
              ("50-udev-default.rules", 'SUBSYSTEM=="accel", GROUP="render", MODE="0666"'): ("72-tgos-ai-processor.rules", 'SUBSYSTEM=="accel", GROUP="render", MODE="0660"'),
              **{("50-udev-default.rules", f'KERNEL=="{n}", GROUP="kvm", MODE="0666", OPTIONS+="static_node={n}"'):
                 ("72-tgos-vm-devices.rules", f'KERNEL=="{n}", GROUP="kvm", MODE="0660", OPTIONS+="static_node={n}"') for n in ("vhost-net", "vhost-vsock")},
              **{("static-nodes-permissions.conf", f"z /dev/{n} 0666 - kvm -"): ("zz-tgos-vm-devices.conf", f"z /dev/{n} 0660 - kvm -") for n in ("vhost-net", "vhost-vsock")}}


def still_taken_back(root: Path, file: Path, text: str) -> bool:
    """Is TGOS's file there, not masked or hidden by another of its name, and does it still have the line?"""
    if (file.name, text) not in TAKEN_BACK:
        return True
    name, line = TAKEN_BACK[file.name, text]
    folders = RULES if name.endswith(".rules") else TMPFILES
    other = {f.name: f for f in files(root, folders, Path(name).suffix)}.get(name)
    return other == root / folders[-1] / name and line in [" ".join(x.split()) for x in other.read_text().splitlines()]


KNOWN_LINES = {**{("cups-lp.conf", f"c /dev/lp{n} 0660 root lp - 6:{n}"): LP for n in range(4)},
               ("static-nodes-permissions.conf", "z /dev/loop-control 0660 - disk -"): "systemd's own: the group disk may use every disk anyway",
               **{("static-nodes-permissions.conf", f"z /dev/{n} 0666 - kvm -"): "systemd's own, as Fedora sets it: zz-tgos-vm-devices.conf, read last, takes it back (D-260)"
                  for n in ("vhost-net", "vhost-vsock")},
               **{("zz-tgos-vm-devices.conf", f"z /dev/{n} 0660 - kvm -"): "TGOS's own (KI-214, D-260)" for n in ("vhost-net", "vhost-vsock")}}


def check(root: Path) -> list[str]:
    return [f"{f.relative_to(root)}:{n} {what}: {text}" for f, n, text, what in found(root)
            if (not ((f.name, text) in KNOWN or (f.name, text) in KNOWN_LINES or (f.name, text) in KNOWN_HWDB) or not still_taken_back(root, f, text))
            and not ((f.name, text) in KNOWN_GDU and what.startswith(f"changes a property that {TAKER} reads"))]


def nothing_read(root: Path) -> list[str]:
    """Without the base's files check() finds nothing, and that must not count as a base that was read (E-734)."""
    names = {f for f, _ in (*KNOWN, *KNOWN_LINES, *KNOWN_GDU) if f.endswith(".rules") and "-tgos-" not in f}
    if any((root / d / name).is_file() for d in RULES for name in names):
        return []
    return [f"none of the base's {len(names)} rules that were read is there: where does the base keep its udev rules now?"]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default="/", type=Path)
    a = ap.parse_args()
    bad = check(a.root) + nothing_read(a.root)
    for line in bad:
        print("udev-check:", line, file=sys.stderr)
    if not bad:
        print(f"udev-check: no rule gives input, a maker of disks or a helper for virtual machines away, or runs a program for a made-up device, except the {len(KNOWN) + len(KNOWN_LINES) + len(KNOWN_HWDB) + len(KNOWN_GDU)} that were read")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
