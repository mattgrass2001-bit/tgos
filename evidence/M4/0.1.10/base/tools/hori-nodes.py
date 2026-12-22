#!/usr/bin/python3 -I
"""What the base's real udevadm gives to the nodes of a made-up HORI truck wheel, before and after what the TGOS build does about it (KI-83, D-231, E-500).

    hori-nodes.py REPO        as root, inside a throw-away copy of the base (chroot in a mount namespace of its own: it mounts empty file systems over /sys, /run and /dev)

The /sys holds one USB device 0f0d:017a with one HID device and the three input devices that hid-hori 1.1.3 makes for it (hid-hori.c 1383-1448, 1593-1605): the wheel, a virtual
mouse and a virtual keyboard, and a keyboard under a name that the driver does not use today. All rules are the base's own; TGOS's rules are copied from REPO, and the step of its
build.sh that changes the base's rule is run on it. "udevadm test" prints what it would do and does nothing; the programs that it names for the HID device are then run here, in its
order, on that device's made-up files.
"""
import os
import re
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

RULES = Path("/usr/lib/udev/rules.d")
WHEEL = {"name": "HORI Truck Control System Wheel", "ev": "20000b", "key": "ffff00000000 0 0 0 0", "rel": "0", "abs": "1003f", "properties": "0"}
MOUSE = {"name": "HORI Truck Control System Virtual Mouse", "ev": "7", "key": "30000 0 0 0 0", "rel": "3", "abs": "0", "properties": "1"}
KEYBOARD = {"name": "HORI Truck Control System Wheel Keyboard", "ev": "100003", "key": "ffffffffffffffff ffffffffffffffff ffffffffffffffff fffffffffffffffe", "rel": "0", "abs": "0", "properties": "0"}

RENAMED = {**KEYBOARD, "name": "A name of a later driver"}


def write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def link(target: str, at: Path) -> None:
    at.symlink_to(os.path.relpath(target, at.parent))


def main() -> int:
    repo = Path(sys.argv[1])
    for where in ("/sys", "/run", "/dev"):
        subprocess.run(["mount", "-t", "tmpfs", "tgos-test", where], check=True)
    os.mknod("/dev/null", 0o20666, os.makedev(1, 3))
    Path("/run/udev").mkdir()
    for d in ("bus/usb", "bus/hid", "class/input"):
        Path("/sys", d).mkdir(parents=True)
    usb = Path("/sys/devices/pci0000:00/0000:00:14.0/usb1/1-1")
    for attr, value in {"idVendor": "0f0d", "idProduct": "017a", "uevent": "MAJOR=189\nMINOR=1\nDEVNAME=bus/usb/001/002\nDEVTYPE=usb_device\nPRODUCT=f0d/17a/100\nTYPE=0/0/0"}.items():
        write(usb / attr, value + "\n")
    link("/sys/bus/usb", usb / "subsystem")
    intf = usb / "1-1:1.0"
    write(intf / "uevent", "DEVTYPE=usb_interface\nINTERFACE=3/0/0\n")
    link("/sys/bus/usb", intf / "subsystem")
    hid = intf / "0003:0F0D:017A.0001"
    write(hid / "uevent", "DRIVER=hid-hori-control-systems\nHID_ID=0003:00000F0D:0000017A\nHID_NAME=HORI\n")
    link("/sys/bus/hid", hid / "subsystem")
    Path("/sys/bus/hid/drivers/hid-hori-control-systems").mkdir(parents=True)
    link("/sys/bus/hid/drivers/hid-hori-control-systems", hid / "driver")
    settings = ("range", "wheel_deadzone", "wheel_sensitivity", "throttle_sensitivity", "brake_sensitivity", "clutch_sensitivity", "ffb_strength", "ffb_vibration", "stick_level",
                "swap", "virtual_mouse", "keymap")
    for name in settings:
        write(hid / name, "0\n")
    nodes = []
    for n, dev in enumerate((WHEEL, MOUSE, KEYBOARD, RENAMED)):
        inp = hid / f"input/input{n}"
        write(inp / "uevent", f'PRODUCT=3/f0d/17a/111\nNAME="{dev["name"]}"\nEV={dev["ev"]}\nKEY={dev["key"]}\n')
        write(inp / "name", dev["name"] + "\n")
        write(inp / "properties", dev["properties"] + "\n")
        for cap in ("ev", "key", "rel", "abs", "msc", "led", "sw", "ff", "snd"):
            write(inp / "capabilities" / cap, dev.get(cap, "0") + "\n")
        for attr, value in (("bustype", "0003"), ("vendor", "0f0d"), ("product", "017a"), ("version", "0111")):
            write(inp / "id" / attr, value + "\n")
        link("/sys/class/input", inp / "subsystem")
        node = inp / f"event{n}"
        write(node / "uevent", f"MAJOR=13\nMINOR={64 + n}\nDEVNAME=input/event{n}\n")
        write(node / "dev", f"13:{64 + n}\n")
        link("/sys/class/input", node / "subsystem")
        nodes.append((dev["name"], node))
    env = dict(os.environ, SYSTEMD_DEVICE_VERIFY_SYSFS="0")
    print("udevadm --version:", subprocess.run(["udevadm", "--version"], capture_output=True, text=True).stdout.strip())
    for ours in (False, True):
        for name in ("72-tgos-input-access.rules", "99-tgos-hori-keyboard.rules"):
            (RULES / name).unlink(missing_ok=True)
            if name.startswith("72") or ours:
                shutil.copy(repo / "image/files/usr/lib/udev/rules.d" / name, RULES)
        print(f"--- {'the same with what the TGOS build does: 99-tgos-hori-keyboard.rules, and no keymap in the rule of the base' if ours else 'the rules of the base'}")
        if ours:
            step = re.search(r"^horis_rule=.*\nif .*\n", (repo / "image/build/build.sh").read_text(), re.M)[0]
            subprocess.run(["bash", "-euo", "pipefail", "-c", step], check=True)
        for name, node in nodes:
            p = subprocess.run(["udevadm", "test", "--action=add", str(node)], env=env, capture_output=True, text=True)
            text = p.stdout + p.stderr
            mode = re.findall(r"Set mode: (\S+)", text)
            group = re.findall(r"Set group ID: (.+)", text)
            props = sorted(set(re.findall(r"^\s*(ID_INPUT(?:_[A-Z]+)?=\S*)", text, re.M)))
            print(f"{name:42} exit {p.returncode}  mode {(mode or ['?'])[-1]}  group {(group or ['?'])[-1]}  {' '.join(props)}")
            if "-v" in sys.argv:
                print(text)
        for name in settings:
            (hid / name).chmod(0o644)                                        # as the driver makes them (DEVICE_ATTR_RW, 0664 for some)
        p = subprocess.run(["udevadm", "test", "--action=add", str(hid)], env=env, capture_output=True, text=True)
        programs = re.findall(r"^\s*RUN\{program\}\s*:\s*(.+)$", p.stdout + p.stderr, re.M)
        for line in programs:
            print("runs:", line)
            subprocess.run(shlex.split(line), capture_output=True) if "/usr/local/" not in line else None
        if not programs or "-v" in sys.argv:
            print(p.stdout + p.stderr)
        print("afterwards:", " ".join(f"{name} {(hid / name).stat().st_mode & 0o777:o}" for name in settings))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
