#!/usr/bin/python3 -I
"""What the base's own udev says of controllers that also declare keys, of pedals without buttons and of keyboards, with the base's files alone and with TGOS's
(E-960; KI-570, KI-571; D-480, D-481).

    python3 -I tools/unpack-base.py /some/folder                                            # once: 11 GB
    sudo python3 -I evidence/fixes/controllers-with-keys/on-the-base.py /some/folder [OLD_IMAGE_FILES]

For a throwaway container, not for a PC that somebody uses. OLD_IMAGE_FILES is image/files of an older version, for a third column.

The devices are made up: a small /sys in a private mount namespace, with the report descriptors that owners published (descriptors/) and the keys and axes that Linux 7.3's hid-input
makes of them (capabilities() below follows its tables for the usages that count here; keys of the Consumer page are left out). Then the base's own `systemd-hwdb update` and
`udevadm test --action=add` run in the base's own files. "yes" means that 73-seat-late.rules hands the node to the person at the screen. udev runs no program in this test mode, so
for hidraw nodes the rule's answer is put together here from the rule file and what tgos-hid-keyboard prints. No real device, no Steam and no game had a part in this.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
# Linux 7.3, drivers/hid/hid-input.c: hid_keyboard[] for the usages 0 to 0x65 and 0xE0 to 0xE7
KEYS = [0, 0, 0, 0, 30, 48, 46, 32, 18, 33, 34, 35, 23, 36, 37, 38, 50, 49, 24, 25, 16, 19, 31, 20, 22, 47, 17, 45, 21, 44, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 28, 1, 14, 15, 57, 12, 13, 26,
        27, 43, 43, 39, 40, 41, 51, 52, 53, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 87, 88, 99, 70, 119, 110, 102, 104, 111, 107, 109, 106, 105, 108, 103, 69, 98, 55, 74, 78, 96, 79, 80, 81,
        75, 76, 77, 71, 72, 73, 82, 83, 86, 127]
MODIFIERS = [29, 42, 56, 125, 97, 54, 100, 126]
KEYBOARD = bytes.fromhex("05 01 09 06 A1 01 05 07 19 E0 29 E7 15 00 25 01 75 01 95 08 81 02 95 01 75 08 81 01 95 06 75 08 15 00 25 65 05 07 19 00 29 65 81 00 C0")
VENDOR_AND_KEYBOARD = bytes.fromhex("06 00 FF 09 01 A1 01 85 01 15 00 26 FF 00 75 08 95 40 09 01 81 02 C0 05 01 09 06 A1 01 85 03 05 07 19 E0 29 E7 15 00 25 01 75 01 95 08 81 02"
                                    " 95 06 75 08 15 00 25 65 05 07 19 00 29 65 81 00 C0")


def pedals(*axes, buttons=0):
    """A joystick collection with these Generic Desktop axes and this many buttons."""
    pressed = bytes.fromhex("05 09 19 01 29") + bytes([buttons]) + bytes.fromhex("15 00 25 01 75 01 95") + bytes([buttons]) + bytes.fromhex("81 02 05 01") if buttons else b""
    return (bytes.fromhex("05 01 09 04 A1 01") + pressed + bytes.fromhex("15 00 26 FF 03 75 10") + bytes([0x95, len(axes)]) + b"".join(bytes([0x09, a]) for a in axes)
            + bytes.fromhex("81 02 C0"))


def descriptor(name):
    return bytes.fromhex("".join(line for line in (HERE / "descriptors" / f"{name}.txt").read_text().splitlines() if not line.startswith("#")))


MOTION = "a controller's motion sensors, X Y Z"            # INPUT_PROP_ACCELEROMETER (6) set by the driver, as hid-playstation does
# what, bus, vendor, product, version, descriptor, the name that the input device has. The descriptor of 5.23 stands for 5.17 (SDL's test data has the same bytes for it) and for
# 5.13 (nobody published one)
DEVICES = [
    ("Elite 2, Bluetooth LE, firmware 5.23", 5, 0x045E, 0x0B22, 0x0523, descriptor("elite-2-ble-5.23"), "Xbox Wireless Controller"),
    ("Elite 2, 5.23, after the base's HID-BPF", 5, 0x045E, 0x0B22, 0x0523, descriptor("elite-2-ble-5.23-after-hid-bpf"), "Xbox Wireless Controller"),
    ("Elite 2, Bluetooth LE, firmware 5.13", 5, 0x045E, 0x0B22, 0x0513, descriptor("elite-2-ble-5.23"), "Xbox Wireless Controller"),
    ("Elite 2, Bluetooth LE, firmware 5.17", 5, 0x045E, 0x0B22, 0x0517, descriptor("elite-2-ble-5.23"), "Xbox Wireless Controller"),
    ("Elite 2, old firmware, 045E:0B05", 5, 0x045E, 0x0B05, 0x0903, descriptor("elite-2-old-firmware"), "Xbox Elite Wireless Controller"),
    ("Xbox One S/X pad, 045E:02FD", 5, 0x045E, 0x02FD, 0x0903, descriptor("xbox-one-s"), "Xbox Wireless Controller"),
    ("Microsoft keyboard, Bluetooth", 5, 0x045E, 0x0800, 0x0100, KEYBOARD, "Test Keyboard"),
    ("keyboard under a base rule's name", 5, 0x045E, 0x0801, 0x0100, KEYBOARD, "Xbox Wireless Controller"),
    ("keyboard that says it is 045E:0B22", 5, 0x045E, 0x0B22, 0x0523, KEYBOARD, "Xbox Wireless Controller"),
    ("keyboard that says it is 045E:0B05", 5, 0x045E, 0x0B05, 0x0903, KEYBOARD, "Test Keyboard"),
    ("RGB keyboard, cable (OpenRGB's rule)", 3, 0x0B05, 0x1866, 0x0111, VENDOR_AND_KEYBOARD, "Test RGB Keyboard"),
    ("T.Flight pedals 044f:b679, X Y Z", 3, 0x044F, 0xB679, 0x0111, pedals(0x30, 0x31, 0x32), "Thrustmaster T-Rudder"),
    ("T.Pendular 044f:b68f, X Y Z", 3, 0x044F, 0xB68F, 0x0111, pedals(0x30, 0x31, 0x32), "Thrustmaster T-Pendular-Rudder"),
    ("pedals nobody lists, X Y Z", 3, 0x1A2B, 0x3C4D, 0x0111, pedals(0x30, 0x31, 0x32), "Test Pedals"),
    ("handbrake nobody lists, Z alone", 3, 0x1A2B, 0x3C4E, 0x0111, pedals(0x32), "Test Handbrake"),
    ("handbrake with one button", 3, 0x1A2B, 0x3C4F, 0x0111, pedals(0x32, buttons=1), "Test Handbrake"),
    ("joystick with buttons", 3, 0x1A2B, 0x3C50, 0x0111, pedals(0x30, 0x31, buttons=8), "Test Joystick"),
    (MOTION, 3, 0x1A2B, 0x3C51, 0x0111, pedals(0x30, 0x31, 0x32), "Test Motion Sensors"),
]


def capabilities(data):
    """(keys, axes) of the input device that hid-input makes of a descriptor's Input items, all collections in one device (hid-microsoft and hid's default)."""
    keys, axes, usages, low, page, application, depth, i = set(), set(), [], None, 0, 0, 0, 0
    while i < len(data):
        size = (0, 1, 2, 4)[data[i] & 3]
        kind, tag, value = (data[i] >> 2) & 3, data[i] >> 4, int.from_bytes(data[i + 1:i + 1 + size], "little")
        i += 1 + size
        if kind == 1 and tag == 0:
            page = value
        elif kind == 2 and tag == 0:
            usages.append((page, value))
        elif kind == 2 and tag == 1:
            low = value
        elif kind == 2 and tag == 2:
            usages += [(page, n) for n in range(low, value + 1)]
        elif kind == 0:
            if tag == 0xA:
                application, depth = usages[-1] if depth == 0 and usages else application, depth + 1
            elif tag == 0xC:
                depth -= 1
            elif tag == 0x8 and not value & 1:                                          # an Input item with data, not padding
                for p, u in usages:
                    if p == 0x09 and 1 <= u <= 16:
                        keys.add((0x130 if application == (1, 5) else 0x120) + u - 1)     # BTN_GAMEPAD or BTN_JOYSTICK
                    elif p == 0x01 and 0x30 <= u <= 0x35:
                        axes.add(u - 0x30)
                    elif p == 0x01 and u == 0x39:
                        axes |= {0x10, 0x11}
                    elif p == 0x02 and u in (0xC4, 0xC5):
                        axes.add({0xC4: 0x09, 0xC5: 0x0A}[u])
                    elif p == 0x07 and u < len(KEYS) and KEYS[u]:
                        keys.add(KEYS[u])
                    elif p == 0x07 and 0xE0 <= u <= 0xE7:
                        keys.add(MODIFIERS[u - 0xE0])
            usages, low = [], None
    return keys, axes


def words(bits):
    out = []
    for n in range(max(bits, default=0) // 64, -1, -1):
        out.append(f"{sum(1 << (b % 64) for b in bits if b // 64 == n):x}")
    return " ".join(out)


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    (path.write_bytes if isinstance(text, bytes) else path.write_text)(text)


def link(target, at):
    at.symlink_to(os.path.relpath(target, at.parent))


def build_sys(sysfs):
    for d in ("bus/usb", "bus/hid", "class/input", "class/hidraw"):
        (sysfs / d).mkdir(parents=True)
    out = []
    for n, (what, bus, vendor, product, version, data, name) in enumerate(DEVICES):
        if bus == 3:
            usb = sysfs / f"devices/pci0000:00/0000:00:14.0/usb1/1-{n + 1}"
            usb.mkdir(parents=True)
            link(sysfs / "bus/usb", usb / "subsystem")
            write(usb / "uevent", f"MAJOR=189\nMINOR={n + 1}\nDEVNAME=bus/usb/001/{n + 1:03}\nDEVTYPE=usb_device\n")
            write(usb / "idVendor", f"{vendor:04x}\n"), write(usb / "idProduct", f"{product:04x}\n"), write(usb / "dev", f"189:{n + 1}\n")
            parent = usb / f"1-{n + 1}:1.0"
            parent.mkdir()
            link(sysfs / "bus/usb", parent / "subsystem")
            write(parent / "uevent", "DEVTYPE=usb_interface\nINTERFACE=3/0/0\n")
        else:
            parent = sysfs / "devices/virtual/misc/uhid"
        hid = parent / f"{bus:04X}:{vendor:04X}:{product:04X}.{n + 1:04X}"
        hid.mkdir(parents=True)
        link(sysfs / "bus/hid", hid / "subsystem")
        write(hid / "uevent", f"HID_ID={bus:04X}:{vendor:08X}:{product:08X}\nHID_NAME={name}\n")
        write(hid / "report_descriptor", data)
        raw = hid / f"hidraw/hidraw{n}"
        raw.mkdir(parents=True)
        link(sysfs / "class/hidraw", raw / "subsystem"), link(hid, raw / "device")
        write(raw / "uevent", f"MAJOR=243\nMINOR={n}\nDEVNAME=hidraw{n}\n"), write(raw / "dev", f"243:{n}\n")
        keys, axes = capabilities(data)
        inp = hid / f"input/input{n}"
        (inp / "id").mkdir(parents=True)
        link(sysfs / "class/input", inp / "subsystem"), link(hid, inp / "device")
        ev = {0} | ({1} if keys else set()) | ({3} if axes else set())
        codes = lambda bits: "".join(f"{b:X}," for b in sorted(bits))
        # drivers/input/input.c, input_print_modalias(): keys from KEY_MIN_INTERESTING (0x71)
        modalias = f"input:b{bus:04X}v{vendor:04X}p{product:04X}e{version:04X}-e{codes(ev)}k{codes(k for k in keys if k >= 0x71)}ra{codes(axes)}mlsfw"
        write(inp / "uevent", f'PRODUCT={bus:x}/{vendor:x}/{product:x}/{version:x}\nNAME="{name}"\nEV={words(ev)}\nKEY={words(keys)}\nABS={words(axes)}\nMODALIAS={modalias}\n')
        for cap, bits in (("ev", ev), ("key", keys), ("abs", axes)):
            write(inp / "capabilities" / cap, words(bits) + "\n")
        for cap in ("rel", "msc", "led", "sw", "ff", "snd"):
            write(inp / "capabilities" / cap, "0\n")
        write(inp / "properties", "40\n" if what == MOTION else "0\n"), write(inp / "name", name + "\n"), write(inp / "modalias", modalias + "\n")
        for attr, value in (("bustype", bus), ("vendor", vendor), ("product", product), ("version", version)):
            write(inp / "id" / attr, f"{value:04x}\n")
        node = inp / f"event{n}"
        node.mkdir()
        link(sysfs / "class/input", node / "subsystem"), link(inp, node / "device")
        write(node / "uevent", f"MAJOR=13\nMINOR={64 + n}\nDEVNAME=input/event{n}\n"), write(node / "dev", f"13:{64 + n}\n")
        out.append((what, node, raw))
    return out


def udev(root, path):
    run = root / "run/udev"
    shutil.rmtree(run, ignore_errors=True)
    run.mkdir(parents=True)
    env = {"PATH": "/usr/bin", "SYSTEMD_DEVICE_VERIFY_SYSFS": "0", "SYSTEMD_LOG_LEVEL": "debug", "LC_ALL": "C.UTF-8"}
    p = subprocess.run([shutil.which("chroot"), str(root), "/usr/bin/udevadm", "test", "--action=add", "/" + str(path.relative_to(root))], env=env, capture_output=True, text=True)
    text = p.stdout + p.stderr
    props = dict(re.findall(r"^\s*(ID_INPUT[A-Z_]*)=(.*)$", text, re.M))
    given = bool(re.search(r"73-seat-late\.rules:\d+ RUN(?: 'uaccess'|\{builtin\}\+=\"uaccess\")", text))
    tagged = bool(re.search(r"uaccess", "".join(re.findall(r"^\s*TAGS=(.*)$", text, re.M))))
    return given, tagged, props


def one(root, files, label):
    """The answers for every device with the base's files and, if given, those of image/files."""
    if files:
        for sub in ("usr/lib/udev/rules.d", "usr/lib/udev/hwdb.d"):
            for f in sorted((files / sub).glob("*")) if (files / sub).is_dir() else []:
                (root / sub).mkdir(parents=True, exist_ok=True)
                shutil.copy(f, root / sub / f.name)
        subprocess.run(["chroot", str(root), "/usr/bin/systemd-hwdb", "update"], check=True)
    helper = files / "usr/libexec/tgos/tgos-hid-keyboard" if files else None
    keep = re.search(r'KERNEL=="hidraw\*", PROGRAM==[^,]+, RESULT=="([^"]+)"', (files / "usr/lib/udev/rules.d/72-tgos-input-access.rules").read_text())[1].split("|") if files else []
    out = {}
    for what, node, raw in NODES:
        given, _, props = udev(root, node)
        _, tagged, _ = udev(root, raw)
        said = subprocess.run([sys.executable, "-I", str(helper), str(raw)], capture_output=True, text=True).stdout.strip() if helper else ""
        out[what] = (given, tagged and (not helper or said in keep), said, tagged,
                     ",".join(k[9:].lower() for k in ("ID_INPUT_JOYSTICK", "ID_INPUT_KEYBOARD", "ID_INPUT_KEY", "ID_INPUT_ACCELEROMETER", "ID_INPUT_MOUSE") if props.get(k) == "1") or "nothing")
    return label, out


def inside(base, old):
    work = Path("/tmp/controllers-with-keys")
    subprocess.run(["mount", "-t", "tmpfs", "tmpfs", str(work)], check=True)
    results = []
    for label, files in (("base alone", None), *((("older TGOS", old),) if old else ()), ("this TGOS", REPO / "image/files")):
        root, up, wk = (work / label.replace(" ", "-") / n for n in ("root", "up", "wk"))
        for d in (root, up, wk):
            d.mkdir(parents=True)
        subprocess.run(["mount", "-t", "overlay", "overlay", "-o", f"lowerdir={base},upperdir={up},workdir={wk}", str(root)], check=True)
        for d in ("sys", "run", "dev", "proc"):
            (root / d).mkdir(exist_ok=True)
            subprocess.run(["mount", "-t", "tmpfs", "tmpfs", str(root / d)], check=True)
        subprocess.run(["mount", "-t", "proc", "proc", str(root / "proc")], check=True)
        os.mknod(root / "dev/null", 0o20666, os.makedev(1, 3))
        global NODES
        NODES = build_sys(root / "sys")
        results.append(one(root, files, label))
    version = subprocess.run(["chroot", str(root), "/usr/bin/udevadm", "--version"], capture_output=True, text=True).stdout.strip()
    release = re.search(r"^OSTREE_VERSION='?(.*?)'?$", (base / "usr/lib/os-release").read_text(), re.M)
    print(f"udev {version} of the base {release[1] if release else '?'}; E: the event node, H: the hidraw node; yes: the player's programs get it, no: they don't, -: the base does not give it either")
    print(f"{'':42}" + "".join(f"{label:24}" for label, _ in results) + "udev calls it (last column); tgos-hid-keyboard")
    for what, _, _ in NODES:
        cells = "".join(f"{'E ' + ('yes' if r[what][0] else 'no') + '  H ' + ('yes' if r[what][1] else 'no' if r[what][3] else '-'):24}" for _, r in results)
        print(f"{what:42}{cells}{results[-1][1][what][4]}; {results[-1][1][what][2]}")


def main(argv):
    if len(argv) not in (2, 3) or os.geteuid() != 0 or not (Path(argv[1]) / "usr/bin/udevadm").is_file():
        print(__doc__, file=sys.stderr)
        return 2
    base, old = Path(argv[1]).resolve(), Path(argv[2]).resolve() if len(argv) == 3 else None
    if os.environ.get("TGOS_INSIDE") != "1":
        os.makedirs("/tmp/controllers-with-keys", exist_ok=True)
        return subprocess.run(["unshare", "-m", "--propagation", "private", sys.executable, "-I", str(Path(__file__).resolve()), str(base), *([str(old)] if old else [])],
                              env=dict(os.environ, TGOS_INSIDE="1")).returncode
    inside(base, old)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
