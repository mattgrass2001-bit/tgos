#!/usr/bin/python3 -I
"""Run the real udevadm on made-up keyboards, mice and controllers, with and without 72-tgos-input-access.rules (KI-107, D-075, E-154).

Usage, as root:  udevadm-cases.py SYSTEMD_RULES_DIR REPO OUT_DIR UDEVADM [ARG...]
  SYSTEMD_RULES_DIR  systemd's rules.d sources (E-154: tag v262.2): 60-input-id.rules, 70-uaccess.rules.in, 73-seat-late.rules.in
  REPO               the TGOS worktree whose image/files holds the rule and /usr/libexec/tgos/tgos-hid-keyboard
  OUT_DIR            where the full udevadm output of every node goes; a summary is printed
  UDEVADM [ARG...]   the command that runs udevadm, e.g. a newer distribution's dynamic loader with --library-path, then its udevadm

The program starts itself again in a private mount namespace (unshare -m) and mounts empty tmpfs file systems over /sys, /run, /dev,
/usr/lib/udev/rules.d and /usr/libexec there. It builds a small /sys with made-up USB devices, installs the rules, and runs
"udevadm test --action=add" for every node twice: once as a new device (no udev database entry, as when it is plugged in or at boot) and once as a
"change" event with the entry that the first run wrote (as when logind asks udev to apply the access again). "udevadm test"
prints the tags and the RUN list but runs no RUN program and changes no real device. Nothing outside the
namespace is touched; the nine made-up devices use the vendor numbers 1a2b (nobody's), 28de (Valve) and 046d (Logitech) with made-up products.

The rules stand in for the base's: lines of the form that openrgb-udev-rules, Solaar and Valve use, systemd's own files with the
template lines ({% ... %}) taken out, and usb_id from 50-udev-default.rules. The hwdb is empty; for the ninth device a rule
stands in for its entry in systemd's 70-debug-appliance.hwdb.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# HID report descriptors (HID 1.11). Each is a whole descriptor of one HID device.
BOOT_KEYBOARD = bytes.fromhex("05 01 09 06 A1 01 05 07 19 E0 29 E7 15 00 25 01 75 01 95 08 81 02 95 01 75 08 81 01 95 05 75 01 05 08 19 01 29 05"
                              " 91 02 95 01 75 03 91 01 95 06 75 08 15 00 25 65 05 07 19 00 29 65 81 00 C0")
BOOT_MOUSE = bytes.fromhex("05 01 09 02 A1 01 09 01 A1 00 05 09 19 01 29 03 15 00 25 01 95 03 75 01 81 02 95 01 75 05 81 01 05 01 09 30 09 31"
                           " 15 81 25 7F 75 08 95 02 81 06 C0 C0")
VENDOR = bytes.fromhex("06 00 FF 09 01 A1 01 15 00 26 FF 00 75 08 95 40 09 01 81 02 09 02 91 02 09 03 B1 02 C0")
NKRO_AND_CONSUMER = bytes.fromhex("05 01 09 06 A1 01 85 01 05 07 19 00 29 77 15 00 25 01 75 01 95 78 81 02 C0"
                                  " 05 0C 09 01 A1 01 85 02 19 00 2A 3C 02 15 00 26 3C 02 75 10 95 01 81 00 C0")
VENDOR_AND_KEYBOARD = bytes.fromhex("06 00 FF 09 01 A1 01 85 01 15 00 26 FF 00 75 08 95 40 09 01 81 02 09 02 91 02 C0"
                                    " 05 01 09 06 A1 01 85 03 05 07 19 E0 29 E7 15 00 25 01 75 01 95 08 81 02 C0")
GAMEPAD = bytes.fromhex("05 01 09 05 A1 01 05 09 19 01 29 10 15 00 25 01 75 01 95 10 81 02 05 01 09 30 09 31 15 00 26 FF 00 75 08 95 02 81 02 C0")
TRUNCATED = bytes.fromhex("06 00 FF 09 01 A1 01 15 00 26 FF")      # the last item wants two bytes and has one
HIDPP = bytes.fromhex("06 00 FF 09 01 A1 01 85 10 95 06 75 08 15 00 26 FF 00 09 01 81 00 09 01 91 00 C0")

# Event capabilities, as /sys shows them (hex words, the highest first).
KEYBOARD_CAPS = {"ev": "120013", "key": "1000000000007 ff9f207ac14057ff febeffdfffefffff fffffffffffffffe", "rel": "0", "abs": "0", "msc": "10", "led": "1f"}
NKRO_CAPS = {"ev": "120013", "key": "1000000000007 ff9f207ac14057ff febeffdfffefffff fffffffffffffffe", "rel": "0", "abs": "0", "msc": "10", "led": "0"}
MOUSE_CAPS = {"ev": "17", "key": "1f0000 0 0 0 0", "rel": "903", "abs": "0", "msc": "10", "led": "0"}
GAMEPAD_CAPS = {"ev": "1b", "key": "7fff000000000000 0 8000000000 0 0", "rel": "0", "abs": "3", "msc": "10", "led": "0"}

# Devices: (port, vendor, product, name, rule lines, [(class/subclass/protocol, descriptor, [input nodes: (caps, [nodes])], hiddev?)]).
OPENRGB = 'SUBSYSTEMS=="usb|hidraw", ATTRS{{idVendor}}=="{v}", ATTRS{{idProduct}}=="{p}", TAG+="uaccess", TAG+="{n}"'
DEVICES = [
    ("1", "1a2b", "3c4d", "Test_RGB_Keyboard", "60-openrgb.rules", OPENRGB, [
        ((3, 1, 1), BOOT_KEYBOARD, [(KEYBOARD_CAPS, ["event"])], False),
        ((3, 0, 0), NKRO_AND_CONSUMER, [(NKRO_CAPS, ["event"])], False),
        ((3, 0, 0), VENDOR, [], True)]),
    ("2", "1a2b", "3c4e", "Test_Lighting_Declares_Keys", "60-openrgb.rules", OPENRGB, [
        ((3, 0, 0), VENDOR_AND_KEYBOARD, [], True)]),
    ("3", "1a2b", "3c4f", "Test_RGB_Mouse", "60-openrgb.rules", OPENRGB, [
        ((3, 1, 2), BOOT_MOUSE, [(MOUSE_CAPS, ["event", "mouse"])], False),
        ((3, 0, 0), VENDOR, [], False)]),
    ("4", "1a2b", "3c50", "Test_Gamepad", "60-game-devices.rules",
     'KERNEL=="hidraw*", ATTRS{{idVendor}}=="{v}", ATTRS{{idProduct}}=="{p}", MODE="0660", TAG+="uaccess"', [
        ((3, 0, 0), GAMEPAD, [(GAMEPAD_CAPS, ["event"])], False)]),
    ("5", "28de", "0fff", "Test_Valve_Controller", "60-steam-input.rules",
     'SUBSYSTEM=="usb", ATTRS{{idVendor}}=="{v}", MODE="0660", TAG+="uaccess"\nKERNEL=="hidraw*", ATTRS{{idVendor}}=="{v}", MODE="0660", TAG+="uaccess"', [
        ((3, 1, 1), BOOT_KEYBOARD, [(KEYBOARD_CAPS, ["event"])], False),
        ((3, 1, 2), BOOT_MOUSE, [(MOUSE_CAPS, ["event"])], False),
        ((3, 0, 0), VENDOR, [], False)]),
    ("6", "1a2b", "3c51", "Test_Unreadable", "60-openrgb.rules", OPENRGB, [
        ((3, 0, 0), TRUNCATED, [], False)]),
    ("7", "1a2b", "3c52", "Test_Plain_Keyboard", None, None, [
        ((3, 1, 1), BOOT_KEYBOARD, [(KEYBOARD_CAPS, ["event"])], False)]),
    ("8", "046d", "0fff", "Test_Logitech_Receiver", None, None, [
        ((3, 1, 1), BOOT_KEYBOARD, [(KEYBOARD_CAPS, ["event"])], False),
        ((3, 1, 2), BOOT_MOUSE, [(MOUSE_CAPS, ["event", "mouse"])], False),
        ((3, 0, 0), HIDPP, [], True)]),
    # What systemd's 70-debug-appliance.hwdb names by its USB numbers gets ID_DEBUG_APPLIANCE on every node below it, and 70-uaccess.rules then gives "uaccess" and
    # "xaccess-debug-appliance". The hwdb here is empty, so a rule stands in for that entry.
    ("9", "1a2b", "3c53", "Test_Debug_Appliance", "65-test-debug-appliance.rules",
     'SUBSYSTEMS=="usb", ATTRS{{idVendor}}=="{v}", ATTRS{{idProduct}}=="{p}", ENV{{ID_DEBUG_APPLIANCE}}="test_mode"', [
        ((3, 1, 1), BOOT_KEYBOARD, [(KEYBOARD_CAPS, ["event"])], False),
        ((3, 0, 0), VENDOR, [], False)]),
]
SOLAAR = """ACTION == "remove", GOTO="solaar_end"
SUBSYSTEM != "hidraw", GOTO="solaar_end"
ATTRS{idVendor}=="046d", GOTO="solaar_apply"
GOTO="solaar_end"
LABEL="solaar_apply"
TAG+="uaccess"
LABEL="solaar_end"
"""


def link(target: Path, at: Path):
    at.symlink_to(os.path.relpath(target, at.parent))


def write(path: Path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    (path.write_bytes if isinstance(text, bytes) else path.write_text)(text)


def usb_descriptors(vendor, product, interfaces):
    dev = bytes([18, 1, 0, 2, 0, 0, 0, 64]) + int(vendor, 16).to_bytes(2, "little") + int(product, 16).to_bytes(2, "little") + bytes([0, 1, 1, 2, 0, 1])
    body = b""
    for n, (cls, sub, proto) in enumerate(interfaces):
        body += bytes([9, 4, n, 0, 1, cls, sub, proto, 0]) + bytes([7, 5, 0x81 + n, 3, 8, 0, 1])     # interface, one interrupt endpoint
    conf = bytes([9, 2]) + (9 + len(body)).to_bytes(2, "little") + bytes([len(interfaces), 1, 0, 0xA0, 50])
    return dev + conf + body


def build(sysfs: Path):
    """Make /sys. Returns [(label, syspath)] of the nodes to test."""
    for d in ("bus/usb", "bus/hid", "class/input", "class/hidraw", "class/usbmisc"):
        (sysfs / d).mkdir(parents=True)
    nodes, counters = [], {"hid": 0, "hidraw": 0, "hiddev": 0, "input": 0, "event": 0, "mouse": 0}
    for port, vendor, product, name, _, _, interfaces in DEVICES:
        usb = sysfs / "devices/pci0000:00/0000:00:14.0/usb1" / f"1-{port}"
        usb.mkdir(parents=True)
        link(sysfs / "bus/usb", usb / "subsystem")
        write(usb / "uevent", f"MAJOR=189\nMINOR={port}\nDEVNAME=bus/usb/001/00{port}\nDEVTYPE=usb_device\nPRODUCT={vendor}/{product}/100\nTYPE=0/0/0\n")
        for attr, value in (("idVendor", vendor), ("idProduct", product), ("dev", f"189:{port}"), ("bDeviceClass", "00"), ("bcdDevice", "0100"),
                            ("product", name.replace("_", " ")), ("manufacturer", "Test")):
            write(usb / attr, value + "\n")
        write(usb / "descriptors", usb_descriptors(vendor, product, [c for c, *_ in interfaces]))
        nodes.append((f"{name} usb_device", usb))
        for n, ((cls, sub, proto), descriptor, inputs, hiddev) in enumerate(interfaces):
            intf = usb / f"1-{port}:1.{n}"
            intf.mkdir()
            link(sysfs / "bus/usb", intf / "subsystem")
            write(intf / "uevent", f"DEVTYPE=usb_interface\nINTERFACE={cls}/{sub}/{proto}\n")
            for attr, value in (("bInterfaceClass", cls), ("bInterfaceSubClass", sub), ("bInterfaceProtocol", proto), ("bInterfaceNumber", n)):
                write(intf / attr, f"{value:02x}\n")
            counters["hid"] += 1
            hid = intf / f"0003:{vendor.upper()}:{product.upper()}.{counters['hid']:04X}"
            hid.mkdir()
            link(sysfs / "bus/hid", hid / "subsystem")
            write(hid / "uevent", f"HID_ID=0003:0000{vendor.upper()}:0000{product.upper()}\nHID_NAME={name}\n")
            write(hid / "report_descriptor", descriptor)
            k = counters["hidraw"]
            counters["hidraw"] += 1
            raw = hid / "hidraw" / f"hidraw{k}"
            raw.mkdir(parents=True)
            link(sysfs / "class/hidraw", raw / "subsystem")
            link(hid, raw / "device")
            write(raw / "uevent", f"MAJOR=243\nMINOR={k}\nDEVNAME=hidraw{k}\n")
            write(raw / "dev", f"243:{k}\n")
            nodes.append((f"{name} if{n} hidraw", raw))
            if hiddev:
                k = counters["hiddev"]
                counters["hiddev"] += 1
                dev = intf / "usbmisc" / f"hiddev{k}"
                dev.mkdir(parents=True)
                link(sysfs / "class/usbmisc", dev / "subsystem")
                link(intf, dev / "device")
                write(dev / "uevent", f"MAJOR=180\nMINOR={96 + k}\nDEVNAME=usb/hiddev{k}\n")
                write(dev / "dev", f"180:{96 + k}\n")
                nodes.append((f"{name} if{n} hiddev", dev))
            for caps, kinds in inputs:
                k = counters["input"]
                counters["input"] += 1
                inp = hid / "input" / f"input{k}"
                (inp / "capabilities").mkdir(parents=True)
                (inp / "id").mkdir()
                link(sysfs / "class/input", inp / "subsystem")
                write(inp / "uevent", f'PRODUCT=3/{vendor}/{product}/111\nNAME="{name}"\nEV={caps["ev"]}\nKEY={caps["key"]}\n')
                for cap, value in caps.items():
                    write(inp / "capabilities" / cap, value + "\n")
                for cap in ("sw", "ff", "snd"):
                    write(inp / "capabilities" / cap, "0\n")
                write(inp / "properties", "0\n")
                for attr, value in (("bustype", "0003"), ("vendor", vendor), ("product", product), ("version", "0111")):
                    write(inp / "id" / attr, value + "\n")
                write(inp / "name", name + "\n")
                for kind in kinds:
                    m = counters[kind]
                    counters[kind] += 1
                    node = inp / f"{kind}{m}"
                    node.mkdir()
                    link(sysfs / "class/input", node / "subsystem")
                    minor = (64 if kind == "event" else 32) + m
                    write(node / "uevent", f"MAJOR=13\nMINOR={minor}\nDEVNAME=input/{kind}{m}\n")
                    write(node / "dev", f"13:{minor}\n")
                    nodes.append((f"{name} if{n} {kind}", node))
    return nodes


def install_rules(rules: Path, systemd: Path, repo: Path, with72: bool):
    for f in rules.iterdir():
        f.unlink()
    write(rules / "42-logitech-unify-permissions.rules", SOLAAR)
    write(rules / "50-udev-default.rules", 'SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", IMPORT{builtin}="usb_id"\n')
    shutil.copy(systemd / "60-input-id.rules", rules / "60-input-id.rules")
    files = {}
    for _, vendor, product, name, file, form, _ in DEVICES:
        if file:
            files.setdefault(file, []).append(form.format(v=vendor, p=product, n=name))
    for file, lines in files.items():
        write(rules / file, "\n".join(dict.fromkeys(lines)) + "\n")
    for src, dst in (("70-uaccess.rules.in", "70-uaccess.rules"), ("73-seat-late.rules.in", "73-seat-late.rules")):
        text = (systemd / src).read_text()
        write(rules / dst, "".join(line for line in text.splitlines(keepends=True) if not line.lstrip().startswith("{%")))
    if with72:
        shutil.copy(repo / "image/files/usr/lib/udev/rules.d/72-tgos-input-access.rules", rules / "72-tgos-input-access.rules")


def inside(udevadm: list, systemd: Path, repo: Path, out: Path):
    for where in ("/sys", "/run", "/dev", "/usr/lib/udev/rules.d", "/usr/libexec"):
        subprocess.run(["mount", "-t", "tmpfs", "tgos-test", where], check=True)
    os.mknod("/dev/null", 0o20666, os.makedev(1, 3))
    os.chmod("/dev/null", 0o666)
    Path("/run/udev").mkdir()
    helper = Path("/usr/libexec/tgos/tgos-hid-keyboard")
    helper.parent.mkdir()
    shutil.copy(repo / "image/files/usr/libexec/tgos/tgos-hid-keyboard", helper)
    helper.chmod(0o755)
    nodes = build(Path("/sys"))
    env = dict(os.environ, SYSTEMD_DEVICE_VERIFY_SYSFS="0", SYSTEMD_LOG_LEVEL="debug")       # the made-up /sys is a tmpfs, not sysfs
    results = {}
    version = subprocess.run(udevadm + ["--version"], capture_output=True, text=True, env=env).stdout.strip()
    for with72 in (False, True):
        install_rules(Path("/usr/lib/udev/rules.d"), systemd, repo, with72)
        for label, path in nodes:
            shutil.rmtree("/run/udev")
            Path("/run/udev").mkdir()
            for action in ("add", "change"):
                p = subprocess.run(udevadm + ["test", f"--action={action}", str(path)], env=env, capture_output=True, text=True)
                text = p.stdout + p.stderr
                slug = re.sub(r"[^A-Za-z0-9]+", "-", label).strip("-").lower()
                write(out / ("with-72" if with72 else "without-72") / f"{slug}-{action}.txt", text)
                current = re.findall(r"^\s*CURRENT_TAGS=(.*)$", text, re.M)          # 255 and 259 print properties at the start of a line, 262 indents them
                props = dict(re.findall(r"^\s*(ID_INPUT[A-Z_]*|ID_USB_INTERFACES)=(.*)$", text, re.M))
                said = (re.findall(r"tgos-hid-keyboard [^\n]*\(out\) '(keyboard|none)'", text) or re.findall(r"tgos-hid-keyboard: ([^\n']+)", text)
                        or ["not run (test mode)"] * bool(re.search(r"Running in test mode, skipping execution of '/usr/libexec/tgos/tgos-hid-keyboard", text)))
                uaccess = bool(re.search(r"73-seat-late\.rules:\d+ RUN(?: 'uaccess'|\{builtin\}\+=\"uaccess\")", text))
                results.setdefault(label, {})[(with72, action)] = (p.returncode, uaccess, current[-1] if current else "(none)", props, said)
    print(f"udevadm --version: {version}")
    print("A cell is 'uaccess' when 73-seat-late.rules queued the uaccess builtin for the node (it gives the person at the screen an ACL).")
    print(f"{'node':40} {'without 72':19} {'with 72':19} with 72: CURRENT_TAGS, tgos-hid-keyboard, input_id/usb_id")
    print(f"{'':40} {'add':9} {'change':9} {'add':9} {'change':9}")
    for label, by in results.items():
        cells = " ".join(f"{'uaccess' if by[k][1] else 'no':9}" for k in ((False, 'add'), (False, 'change'), (True, 'add'), (True, 'change')))
        bad = [f"{k[1]}{'+72' if k[0] else ''} exit {v[0]}" for k, v in by.items() if v[0] != 0]
        props = " ".join(f"{k}={v}" for k, v in sorted(by[(True, 'add')][3].items()) if k in ("ID_INPUT_KEY", "ID_INPUT_KEYBOARD", "ID_INPUT_MOUSE", "ID_INPUT_JOYSTICK", "ID_USB_INTERFACES"))
        said = ",".join(by[(True, 'add')][4])
        print(f"{label:40} {cells} {by[(True, 'add')][2]} {said} {props} {' '.join(bad)}".rstrip())

def main(argv):
    if len(argv) < 5:
        print(__doc__, file=sys.stderr)
        return 2
    systemd, repo, out, udevadm = Path(argv[1]).resolve(), Path(argv[2]).resolve(), Path(argv[3]).resolve(), argv[4:]
    if os.environ.get("TGOS_UDEVADM_CASES_INSIDE") != "1":
        if os.geteuid() != 0:
            print("run as root: it needs a private mount namespace", file=sys.stderr)
            return 2
        env = dict(os.environ, TGOS_UDEVADM_CASES_INSIDE="1")
        return subprocess.run(["unshare", "-m", "--propagation", "private", sys.executable, "-I", os.path.abspath(__file__), str(systemd), str(repo), str(out), *udevadm], env=env).returncode
    inside(udevadm, systemd, repo, out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
