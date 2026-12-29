"""KI-83 and KI-84 (E-154, D-075, D-076): the person at the screen gets no keyboard and no mouse node of their own, and only root and wheel may call input-remapper's service.

Part 1 tests tgos-hid-keyboard, which reads a HID report descriptor. Part 2 runs the rules through a small model of udev: the base's kinds of rules (openrgb-udev-rules, Solaar,
Valve, systemd's 70-uaccess.rules), TGOS's 72-tgos-input-access.rules and systemd's 73-seat-late.rules, for made-up devices whose properties are those that input_id and
usb_id give (seen with the real udevadm: evidence/input-devices-2026-12-15). The model follows systemd 261 and newer (the base has 262.2): TAG== asks the current tags, TAG-=
takes a tag from the current tags only, and the uaccess helper asks every tag that the node ever had. Part 3 tests the build's checks, part 4 the bus policy.
"""
from __future__ import annotations

import fnmatch
import os
import re
import shlex
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from test_update_source import REPO, module

FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")
BUILD = REPO / "image" / "build"
RULE = FILES / "usr/lib/udev/rules.d/72-tgos-input-access.rules"
HORI = FILES / "usr/lib/udev/rules.d/99-tgos-hori-keyboard.rules"
HELPER = FILES / "usr/libexec/tgos/tgos-hid-keyboard"
POLICY = FILES / "usr/share/dbus-1/system.d/inputremapper.Control.conf"
linux = pytest.mark.skipif(sys.platform != "linux", reason="the C library's fnmatch and /sys paths")

hk = module("tgos_hid_keyboard", HELPER)
uc = module("udev_check_input", BUILD / "udev-check.py")
dc = module("dbus_check", BUILD / "dbus-check.py")

# HID report descriptors (HID 1.11; the first is the boot keyboard of its appendix B.1, the second the boot mouse of B.2)
BOOT_KEYBOARD = bytes.fromhex("05 01 09 06 A1 01 05 07 19 E0 29 E7 15 00 25 01 75 01 95 08 81 02 95 01 75 08 81 01 95 05 75 01 05 08 19 01 29 05"
                              " 91 02 95 01 75 03 91 01 95 06 75 08 15 00 25 65 05 07 19 00 29 65 81 00 C0")
BOOT_MOUSE = bytes.fromhex("05 01 09 02 A1 01 09 01 A1 00 05 09 19 01 29 03 15 00 25 01 95 03 75 01 81 02 95 01 75 05 81 01 05 01 09 30 09 31"
                           " 15 81 25 7F 75 08 95 02 81 06 C0 C0")
VENDOR = bytes.fromhex("06 00 FF 09 01 A1 01 15 00 26 FF 00 75 08 95 40 09 01 81 02 09 02 91 02 09 03 B1 02 C0")
NKRO_AND_CONSUMER = bytes.fromhex("05 01 09 06 A1 01 85 01 05 07 19 00 29 77 15 00 25 01 75 01 95 78 81 02 C0"
                                  " 05 0C 09 01 A1 01 85 02 19 00 2A 3C 02 15 00 26 3C 02 75 10 95 01 81 00 C0")
VENDOR_AND_KEYBOARD = VENDOR + bytes.fromhex("05 01 09 06 A1 01 85 03 05 07 19 E0 29 E7 15 00 25 01 75 01 95 08 81 02 C0")
GAMEPAD = bytes.fromhex("05 01 09 05 A1 01 05 09 19 01 29 10 15 00 25 01 75 01 95 10 81 02 05 01 09 30 09 31 15 00 26 FF 00 75 08 95 02 81 02 C0")
# key codes in a vendor-defined collection, their Usage Minimum and Maximum given before the page (as some keyboards' extra interfaces do)
KEYS_IN_VENDOR_COLLECTION = bytes.fromhex("06 00 FF 09 01 A1 01 19 00 29 65 05 07 15 00 25 65 75 08 95 06 81 00 C0")
TRUNCATED = bytes.fromhex("06 00 FF 09 01 A1 01 15 00 26 FF")


# --- 1. tgos-hid-keyboard ---------------------------------------------------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("descriptor, keyboard", [
    (BOOT_KEYBOARD, True), (NKRO_AND_CONSUMER, True), (VENDOR_AND_KEYBOARD, True), (KEYS_IN_VENDOR_COLLECTION, True),
    (BOOT_MOUSE, False), (VENDOR, False), (GAMEPAD, False),
    (bytes.fromhex("09 06 05 01 A1 01 C0"), True),                                  # the Keyboard usage before its page: the page at the collection counts
    (bytes.fromhex("06 00 FF 0B 06 00 01 00 A1 01 C0"), True),                      # a four-byte usage carries its own page: Generic Desktop, Keyboard
    (bytes.fromhex("05 07 0B 01 00 00 FF 15 00 25 01 75 08 95 01 81 00"), False),   # ... and here a vendor page, although page 7 is in force
    (bytes.fromhex("06 00 FF 09 01 A1 01 05 07 19 E0 29 E7 75 01 95 08 91 02 C0"), True),   # key codes in an Output item count too
    (bytes.fromhex("06 00 FF 09 01 A1 01 05 07 19 E0 29 E7 75 01 95 08 B1 02 C0"), True),   # ... and in a Feature item
    (bytes.fromhex("05 07 A4 06 00 FF B4 19 00 29 65 81 00"), True),               # Push, another page, Pop: page 7 again
    (bytes.fromhex("06 00 FF A4 05 07 B4 09 01 81 00"), False),                     # Pop brings the vendor page back
    (bytes.fromhex("FE 02 10 AA BB 05 07 19 00 29 65 81 00"), True),                # a long item is skipped, as the kernel does
    (bytes.fromhex("05 07 19 00 29 65 C0"), False),                                 # usages without a main item declare nothing
])
def test_the_helper_finds_keyboard_input_in_a_report_descriptor(descriptor, keyboard):
    assert hk.declares_keyboard(descriptor) is keyboard


@pytest.mark.parametrize("descriptor", [b"", TRUNCATED, bytes.fromhex("B4"), bytes.fromhex("FE 05 10 AA"), bytes.fromhex("05")])
def test_the_helper_refuses_what_it_cannot_read(descriptor):
    with pytest.raises(hk.Unreadable):
        hk.declares_keyboard(descriptor)


def hid_device(folder: Path, name: str, descriptor: bytes) -> Path:
    d = folder / name
    d.mkdir(parents=True)
    (d / "report_descriptor").write_bytes(descriptor)
    return d


def run_helper(*args):
    return subprocess.run([sys.executable, "-I", str(HELPER), *map(str, args)], capture_output=True, text=True, timeout=60)


@linux
def test_the_helper_reads_the_hid_device_of_a_hidraw_node_and_every_one_of_a_hiddev_node(tmp_path):
    intf = tmp_path / "devices/usb1/1-1/1-1:1.0"
    keyboard = hid_device(intf, "0003:1A2B:3C4D.0001", BOOT_KEYBOARD)
    raw = keyboard / "hidraw/hidraw0"
    raw.mkdir(parents=True)
    (raw / "device").symlink_to("../..")
    dev = intf / "usbmisc/hiddev0"
    dev.mkdir(parents=True)
    (dev / "device").symlink_to("../..")
    (intf / "power").mkdir()                                                        # not a HID device: passed over
    assert [d.resolve() for d in hk.descriptors(raw)] == [d.resolve() for d in hk.descriptors(dev)] == [keyboard / "report_descriptor"]
    assert (run_helper(raw).stdout, run_helper(dev).stdout) == ("keyboard\n", "keyboard\n")
    (keyboard / "report_descriptor").write_bytes(VENDOR)
    assert (run_helper(raw).stdout, run_helper(dev).stdout) == ("none\n", "none\n")
    hid_device(intf, "0003:1A2B:3C4D.0002", BOOT_KEYBOARD)                            # a second HID device of the interface: the hiddev node sees it, the hidraw node not
    assert (run_helper(raw).stdout, run_helper(dev).stdout) == ("none\n", "keyboard\n")
    (keyboard / "report_descriptor").write_bytes(TRUNCATED)
    r = run_helper(raw)
    assert (r.returncode, r.stdout) == (1, "") and "runs past the end" in r.stderr
    (keyboard / "report_descriptor").write_bytes(b"\x05\x07" * (hk.LIMIT // 2 + 1))
    assert run_helper(raw).returncode == 1
    (keyboard / "report_descriptor").unlink()
    assert run_helper(raw).returncode == 1
    for wrong in (tmp_path / "devices/input/event3", "relative/hidraw0"):
        assert run_helper(wrong).returncode == 1
    assert run_helper().returncode == 1
    empty = tmp_path / "other/usbmisc/hiddev1"
    empty.mkdir(parents=True)
    (empty / "device").symlink_to("..")
    assert run_helper(empty).returncode == 1                                         # a hiddev node with no HID device beside it


def test_the_helper_is_installed_executable_and_reads_only():
    text = HELPER.read_text()
    assert text.startswith("#!/usr/bin/python3 -I\n")
    assert "./usr/bin/*|./usr/libexec/*) mode=0755" in (BUILD / "build.sh").read_text()
    assert not re.search(r"\bopen\([^)]*['\"][wa+]", text) and "subprocess" not in text and "os.system" not in text


# --- 2. the rules, through a model of udev ------------------------------------------------------------------------------------------------------------------------------------
# The base's kinds of rules (their form as the packages write them; evidence/input-devices-2026-12-15/README.md names the sources). systemd's lines are v262.2's.
OPENRGB = 'SUBSYSTEMS=="usb|hidraw", ATTRS{idVendor}=="1a2b", ATTRS{idProduct}=="3c4d", TAG+="uaccess", TAG+="Test_RGB_Keyboard"\n' \
          'SUBSYSTEMS=="usb|hidraw", ATTRS{idVendor}=="1a2b", ATTRS{idProduct}=="3c50", TAG+="uaccess", TAG+="Test_RGB_Gamepad"\n'
SOLAAR = 'ACTION == "remove", GOTO="solaar_end"\nSUBSYSTEM != "hidraw", GOTO="solaar_end"\nATTRS{idVendor}=="046d", GOTO="solaar_apply"\nGOTO="solaar_end"\n' \
         'LABEL="solaar_apply"\nTAG+="uaccess"\nLABEL="solaar_end"\n'
STEAM = 'SUBSYSTEM=="usb", ATTRS{idVendor}=="28de", MODE="0660", TAG+="uaccess"\nKERNEL=="hidraw*", ATTRS{idVendor}=="28de", MODE="0660", TAG+="uaccess"\n'
DEBUG_APPLIANCE = 'ENV{ID_DEBUG_APPLIANCE}=="?*", TAG+="uaccess", TAG+="xaccess-debug-appliance"'     # systemd v262.2's 70-uaccess.rules, line 130
SYSTEMD_70 = 'ACTION=="remove", GOTO="uaccess_end"\nENV{MAJOR}=="", GOTO="uaccess_end"\nSUBSYSTEM=="input", ENV{ID_INPUT_JOYSTICK}=="?*", TAG+="uaccess"\n' \
             f'{DEBUG_APPLIANCE}\nLABEL="uaccess_end"\n'
SYSTEMD_73 = 'ACTION=="remove", GOTO="seat_late_end"\nTAG=="uaccess|xaccess-*", ENV{MAJOR}!="", RUN{builtin}+="uaccess"\nLABEL="seat_late_end"\n'
BASE = {"42-logitech-unify-permissions.rules": SOLAAR, "60-openrgb.rules": OPENRGB, "60-steam-input.rules": STEAM, "70-uaccess.rules": SYSTEMD_70,
        "73-seat-late.rules": SYSTEMD_73}
HELPER_PATH = "/usr/libexec/tgos/tgos-hid-keyboard"


class Node:
    """A device node: its own subsystem, name, properties and attributes, its parents (nearest first), and its folder in a made-up /sys."""
    def __init__(self, subsystem, kernel, env=(), attrs=(), parents=(), syspath=None):
        self.subsystem, self.kernel, self.env, self.attrs, self.parents, self.syspath = subsystem, kernel, {"MAJOR": "13", **dict(env)}, dict(attrs), list(parents), syspath
        self.driver, self.mode, self.ran = "", "0660", []                   # apply_rules sets the last two: the node's mode, and the programs that udev runs after the last rule
        self.db = {}                                                       # the properties that the event before this one left (IMPORT{db})


def usb(vendor, product):
    return ("usb", "1-1", {"idVendor": vendor, "idProduct": product})


def apply_rules(rules_dir: Path, node: Node, action="add", programs=None):
    """Run the rules for one event as udev 262 does. Returns (current tags, every tag, whether the uaccess helper gives the node to the person at the screen)."""
    current, every, run, result = set(), set(), [], None
    by_file = {}
    for f, n, text, tokens in uc.rules(rules_dir.parent.parent.parent.parent):
        by_file.setdefault(f, []).append(tokens)
    for f in sorted(by_file, key=lambda p: p.name):
        lines, i = by_file[f], 0
        while i < len(lines):
            tokens, i, ok = lines[i], i + 1, True
            parent_keys = [t for t in tokens if t[0] in ("SUBSYSTEMS", "KERNELS", "DRIVERS", "ATTRS")]
            for key, attr, op, nocase, value in tokens:
                if op not in ("==", "!=") and key not in ("PROGRAM",) and (key, attr) != ("IMPORT", "db"):
                    continue
                if key == "PROGRAM":
                    cmd = value.replace("%S%p", str(node.syspath))
                    assert cmd.split()[0] == HELPER_PATH, cmd                                        # the only program of these rules
                    programs is not None and programs.append(cmd)
                    r = subprocess.run([sys.executable, "-I", str(HELPER), *cmd.split()[1:]], capture_output=True, text=True, timeout=60)
                    hit, result = r.returncode == 0, r.stdout.strip()
                elif key == "IMPORT" and attr == "db":
                    if hit := value in node.db:
                        node.env[value] = node.db[value]
                elif key in ("SUBSYSTEMS", "KERNELS", "DRIVERS", "ATTRS"):
                    continue                                                                          # (below: all on one parent)
                else:
                    values = {"ACTION": [action], "DRIVER": [node.driver], "SUBSYSTEM": [node.subsystem], "KERNEL": [node.kernel], "ENV": [node.env.get(attr, "")], "TAG": sorted(current),
                              "RESULT": [result or ""], "TEST": [value if (rules_dir.parents[3] / value.lstrip("/")).exists() else "no such file"], "ATTR": [node.attrs[attr]] if attr in node.attrs else None}[key]
                    if values is None:                                                                # a missing attribute fits neither == nor !=
                        hit = False
                    elif key == "TAG":
                        found = any(uc.fnmatch(p, v) for v in values for p in value.split("|"))
                        hit = found if op == "==" else not found
                    else:
                        hit = any(uc.fnmatch(p, values[0], nocase) for p in value.split("|")) == (op == "==")
                if not hit:
                    ok = False
                    break
            if ok and parent_keys:
                chain = [(node.subsystem, node.kernel, node.attrs), *node.parents]
                ok = any(all(any(uc.fnmatch(p, {"SUBSYSTEMS": s, "KERNELS": k, "DRIVERS": a.get("(driver)", "")}.get(key, a.get(attr, "\0")), nocase) for p in value.split("|")) == (op == "==")
                             and (key != "ATTRS" or attr in a) for key, attr, op, nocase, value in parent_keys) for s, k, a in chain)
            if not ok:
                continue
            for key, attr, op, nocase, value in tokens:
                if key == "TAG" and op == "+=":
                    current.add(value), every.add(value)
                elif key == "TAG" and op == "-=":
                    current.discard(value)
                elif key == "TAG" and op in ("=", ":="):
                    current, every = {value}, {value}
                elif key == "ENV" and op in ("=", ":="):
                    node.env[attr] = value
                elif key == "RUN" and attr == "builtin":
                    run.append(value)
                elif key == "RUN":
                    node.ran = [value] if op in ("=", ":=") else [*node.ran, value]
                elif key == "MODE" and op in ("=", ":="):
                    node.mode = value
                elif key == "GOTO":
                    labels = [j for j, t in enumerate(lines) if any(k == "LABEL" and v == value for k, _, _, _, v in t)]
                    i = labels[0] if labels and labels[0] >= i else i
    return current, every, "uaccess" in run and "uaccess" in every


def rules_root(tmp_path: Path, with_tgos=True, **extra) -> Path:
    d = tmp_path / "root/usr/lib/udev/rules.d"
    d.mkdir(parents=True)
    for name, text in {**BASE, **extra}.items():
        (d / name).write_text(text)
    if with_tgos:
        shutil.copy(RULE, d / RULE.name)
    return d


def sysfs_hid(tmp_path: Path, kernel: str, descriptors: list[bytes]) -> Path:
    """A hidraw or hiddev node's folder in a made-up /sys, beside HID devices with these descriptors."""
    intf = tmp_path / "sys/devices/usb1/1-1/1-1:1.0"
    hids = [hid_device(intf, f"0003:1A2B:3C4D.{n + 1:04X}", d) for n, d in enumerate(descriptors)]
    node = (hids[0] / "hidraw" / kernel) if kernel.startswith("hidraw") else (intf / "usbmisc" / kernel)
    node.mkdir(parents=True)
    (node / "device").symlink_to("../..")
    return node


KEYBOARD = {"ID_INPUT": "1", "ID_INPUT_KEY": "1", "ID_INPUT_KEYBOARD": "1"}
RGB_KEYBOARD = [("hid", "0003:1A2B:3C4D.0001", {}), ("usb", "1-1:1.0", {}), usb("1a2b", "3c4d")]


@linux
@pytest.mark.parametrize("what, node, kept", [
    ("a keyboard's event node under a device that openrgb-udev-rules names", Node("input", "event5", KEYBOARD, {}, RGB_KEYBOARD), False),
    ("a key-only node of the same keyboard (media keys)", Node("input", "event6", {"ID_INPUT": "1", "ID_INPUT_KEY": "1"}, {}, RGB_KEYBOARD), False),
    ("a node that only the hardware database calls a keyboard", Node("input", "event10", {"ID_INPUT": "1", "ID_INPUT_KEYBOARD": "1"}, {}, RGB_KEYBOARD), False),
    ("a mouse's event node", Node("input", "event7", {"ID_INPUT": "1", "ID_INPUT_MOUSE": "1"}, {}, RGB_KEYBOARD), False),
    ("a mouse's old mouse node", Node("input", "mouse0", {"ID_INPUT": "1", "ID_INPUT_MOUSE": "1"}, {}, RGB_KEYBOARD), False),
    ("the keyboard's USB node (boot keyboard interface)", Node("usb", "1-1", {"DEVTYPE": "usb_device", "ID_USB_INTERFACES": ":030101:030000:"},
                                                               {"idVendor": "1a2b", "idProduct": "3c4d"}, [("usb", "usb1", {})]), False),
    ("a mouse's USB node (boot mouse interface)", Node("usb", "1-1", {"DEVTYPE": "usb_device", "ID_USB_INTERFACES": ":030102:"},
                                                       {"idVendor": "1a2b", "idProduct": "3c4d"}, [("usb", "usb1", {})]), False),
    ("a keyboard node of what systemd calls a debug appliance (uaccess and xaccess-debug-appliance)",
     Node("input", "event11", {**KEYBOARD, "ID_DEBUG_APPLIANCE": "test"}, {}, [("hid", "0003:1A2B:3C53.0004", {}), usb("1a2b", "3c53")]), False),
    ("the USB node of such a debug appliance with a boot keyboard interface", Node("usb", "1-3", {"DEVTYPE": "usb_device", "ID_USB_INTERFACES": ":030101:ff4201:",
                                                                                   "ID_DEBUG_APPLIANCE": "test"}, {"idVendor": "1a2b", "idProduct": "3c53"},
                                                                                  [("usb", "usb1", {})]), False),
    # kept
    ("a game controller with keys, which 70-uaccess.rules gives", Node("input", "event8", {"ID_INPUT": "1", "ID_INPUT_JOYSTICK": "1", "ID_INPUT_KEY": "1"},
                                                                         {}, [("hid", "0003:1A2B:3C50.0003", {}), usb("1a2b", "3c50")]), True),
    ("a game controller under a device that openrgb-udev-rules names", Node("input", "event9", {"ID_INPUT": "1", "ID_INPUT_JOYSTICK": "1"}, {},
                                                                            [("hid", "0003:1A2B:3C50.0003", {}), usb("1a2b", "3c50")]), True),
    ("a Valve controller's USB node, although it has a keyboard interface", Node("usb", "1-2", {"DEVTYPE": "usb_device", "ID_USB_INTERFACES": ":030101:030102:030000:"},
                                                                              {"idVendor": "28de", "idProduct": "1102"}, [("usb", "usb1", {})]), True),
    ("the USB node of a device with no boot interface (KI-83: kept)", Node("usb", "1-1", {"DEVTYPE": "usb_device", "ID_USB_INTERFACES": ":030000:"},
                                                                           {"idVendor": "1a2b", "idProduct": "3c4d"}, [("usb", "usb1", {})]), True),
    ("the USB node of a debug appliance without a keyboard or mouse interface", Node("usb", "1-3", {"DEVTYPE": "usb_device", "ID_USB_INTERFACES": ":ff4201:",
                                                                                    "ID_DEBUG_APPLIANCE": "test"}, {"idVendor": "1a2b", "idProduct": "3c53"},
                                                                                   [("usb", "usb1", {})]), True),
])
def test_keyboards_and_mice_lose_the_tag_and_game_controllers_keep_it(tmp_path, what, node, kept):
    d = rules_root(tmp_path)
    assert apply_rules(rules_root(tmp_path / "old", with_tgos=False), node, programs=[])[2], f"the old rules already kept {what} back"
    current, every, given = apply_rules(d, node)
    assert given is kept, what
    assert "uaccess" in every                                                             # the tag that the node ever had stays (systemd keeps it)
    assert apply_rules(d, node, action="change")[2] is kept                                # logind asks again with "change" when the seat's session changes
    assert apply_rules(d, node, action="remove")[2] is False


@linux
@pytest.mark.parametrize("kernel, descriptors, kept", [
    ("hidraw0", [VENDOR], True),                              # the lighting interface of a keyboard: OpenRGB keeps working
    ("hidraw1", [BOOT_KEYBOARD], False),
    ("hidraw2", [NKRO_AND_CONSUMER], False),
    ("hidraw3", [VENDOR_AND_KEYBOARD], False),                # lighting and keys in one interface: the lighting goes too (D-075)
    ("hidraw4", [KEYS_IN_VENDOR_COLLECTION], False),
    ("hidraw5", [TRUNCATED], False),                          # cannot tell: taken away
    ("hidraw6", [BOOT_MOUSE], True),                          # an interface that declares only a mouse keeps it; Logitech G mice declare a keyboard there too (RI-2)
    ("hiddev0", [VENDOR], True),
    ("hiddev1", [VENDOR, BOOT_KEYBOARD], False),              # a hiddev node sees every HID device of its interface
])
def test_hid_nodes_lose_the_tag_where_the_descriptor_declares_keys(tmp_path, kernel, descriptors, kept):
    path = sysfs_hid(tmp_path, kernel, descriptors)
    subsystem = "hidraw" if kernel.startswith("hidraw") else "usbmisc"
    node = Node(subsystem, kernel, {}, {}, RGB_KEYBOARD, path)
    assert apply_rules(rules_root(tmp_path / "old", with_tgos=False), node)[2]
    programs = []
    assert apply_rules(rules_root(tmp_path), node, programs=programs)[2] is kept
    assert programs == [f"{HELPER_PATH} {path}"]


@linux
def test_solaar_and_valve_hidraw_nodes(tmp_path):
    """Solaar's rule gives every hidraw node of a Logitech device, Valve's every hidraw node of Valve's: their keyboard interfaces go, the others stay. A Logitech receiver's
    vendor interface stays, although its reports carry the keystrokes of the keyboards paired with it (KI-83, residual)."""
    d = rules_root(tmp_path)
    for vendor in ("046d", "28de"):
        for kernel, descriptor, kept in (("hidraw10", BOOT_KEYBOARD, False), ("hidraw11", VENDOR, True)):
            path = sysfs_hid(tmp_path / vendor / kernel, kernel, [descriptor])
            node = Node("hidraw", kernel, {}, {}, [("hid", "0003:046D:0FFF.0001", {}), ("usb", "1-1:1.0", {}), usb(vendor, "0fff")], path)
            assert apply_rules(d, node)[2] is kept, (vendor, kernel)


@linux
def test_a_node_that_no_rule_gives_is_left_alone(tmp_path):
    """The rule asks for the tag first: an untagged node does not even start the helper."""
    path = sysfs_hid(tmp_path, "hidraw0", [BOOT_KEYBOARD])
    programs = []
    node = Node("hidraw", "hidraw0", {}, {}, [("hid", "0003:1A2B:3D00.0001", {}), usb("1a2b", "3d00")], path)
    assert apply_rules(rules_root(tmp_path), node, programs=programs) == (set(), set(), False) and programs == []


@linux
def test_the_rule_is_read_after_the_base_and_before_the_helper(tmp_path):
    """Ordered after 73-seat-late.rules, or with the property's name misspelled, the rule takes nothing away (planted faults of E-154)."""
    node = Node("input", "event5", KEYBOARD, {}, RGB_KEYBOARD)
    late = rules_root(tmp_path / "late", with_tgos=False)
    shutil.copy(RULE, late / "74-tgos-input-access.rules")
    assert apply_rules(late, node)[2] is True
    assert RULE.name < "73-seat-late.rules" and RULE.name > "70-uaccess.rules" and RULE.name > "60-openrgb.rules" and RULE.name > "42-logitech-unify-permissions.rules"
    text = RULE.read_text()
    for prop in ("ID_INPUT_KEY", "ID_INPUT_KEYBOARD", "ID_INPUT_MOUSE", "ID_INPUT_POINTINGSTICK", "ID_INPUT_TOUCHPAD", "ID_INPUT_TOUCHSCREEN", "ID_INPUT_TABLET",
                 "ID_INPUT_TABLET_PAD"):
        assert f'ENV{{{prop}}}=="1", TAG-="uaccess"' in text
    assert 'ATTR{idVendor}!="28de|1050"' in text and text.count('ENV{ID_INPUT_JOYSTICK}!="1"') == 8


@linux
def test_an_xaccess_tag_brings_the_access_back(tmp_path):
    """systemd's helper asks for "uaccess" among every tag that the node ever had: a rule that gives an input node an xaccess-... tag undoes the rule. udev-check stops the
    build for it (part 3); this shows why."""
    node = Node("input", "event5", KEYBOARD, {}, RGB_KEYBOARD)
    d = rules_root(tmp_path, **{"71-x.rules": 'SUBSYSTEM=="input", TAG+="xaccess-games"\n'})
    assert apply_rules(d, node)[2] is True


@linux
def test_the_rule_takes_systemds_xaccess_tag_from_keyboards_also_alone(tmp_path):
    """systemd's 70-uaccess.rules gives "xaccess-debug-appliance" together with "uaccess"; the rule takes both from a keyboard, and also the xaccess tag where a rule before it
    gave that alone (then the helper would give the node to every session that asks for that kind of device). A controller keeps it."""
    d = rules_root(tmp_path, **{"71-x.rules": 'SUBSYSTEM=="input", TAG+="xaccess-debug-appliance"\n'})
    current, _, given = apply_rules(d, Node("input", "event5", KEYBOARD, {}, RGB_KEYBOARD))
    assert "xaccess-debug-appliance" not in current and "uaccess" not in current and given is False
    plain = Node("input", "event12", KEYBOARD, {}, [("hid", "0003:1A2B:3D00.0001", {}), usb("1a2b", "3d00")])     # a keyboard that no rule gives "uaccess"
    assert apply_rules(d, plain)[0] == set()
    current, _, _ = apply_rules(d, Node("input", "event9", {"ID_INPUT": "1", "ID_INPUT_JOYSTICK": "1"}, {}, [("hid", "0003:1A2B:3C60.0001", {}), usb("1a2b", "3c60")]))
    assert current == {"uaccess", "xaccess-debug-appliance"}                                # (uaccess from systemd's line for controllers)
    one_maker = 'SUBSYSTEM=="input", ATTRS{idVendor}=="046d", TAG+="xaccess-debug-appliance"\n'                # (for every input node the older check says "gives away")
    assert uc.check(image_root(tmp_path / "check", **{"71-x.rules": one_maker})) == []


def test_the_rules_file_passes_udevadm_verify_where_there_is_one():
    try:
        version = subprocess.run(["udevadm", "--version"], capture_output=True, text=True, timeout=60).stdout.strip()
    except (FileNotFoundError, PermissionError):
        pytest.skip("no udevadm")
    if not version[:3].isdigit() or int(version[:3]) < 254:
        pytest.skip(f"udevadm {version!r} has no verify")
    r = subprocess.run(["udevadm", "verify", "--resolve-names=never", str(RULE), str(HORI)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


# --- 3. the build's checks -----------------------------------------------------------------------------------------------------------------------------------------------


# The lines of the base's 99-hori-wheel.rules (45.20261221) that open something, for the wheel and for the shifter
HORI_SETTINGS = "range wheel_deadzone wheel_sensitivity throttle_sensitivity brake_sensitivity clutch_sensitivity ffb_strength ffb_vibration stick_level swap keymap virtual_mouse"
HORI_BASE = "".join(f'SUBSYSTEM=="input", ATTRS{{idVendor}}=="0f0d", ATTRS{{idProduct}}=="{p}", MODE="0666", ENV{{ID_INPUT_JOYSTICK}}="1", ENV{{ID_CLASS}}="joystick", TAG+="uaccess"\n'
                    f'SUBSYSTEM=="hid", DRIVER=="hid-hori-control-systems", ATTRS{{idVendor}}=="0f0d", ATTRS{{idProduct}}=="{p}", RUN+="/bin/sh -c \'cd /sys%p && chmod 666 {names}\'", '
                    f'RUN+="/usr/local/bin/hori-tcs-keymap apply"\n' for p, names in (("0186", "keymap"), ("017a", HORI_SETTINGS)))
MOUSE = {"ID_INPUT": "1", "ID_INPUT_MOUSE": "1"}
STICK = {"ID_INPUT": "1", "ID_INPUT_JOYSTICK": "1"}


# ... and what the base of 0.1.8 and 0.1.9 (45.20261207) has for the wheel's settings, with its typing error
HORI_OLD = ('SUBSYSTEM=="hid", DRIVER=="hid-hori-control-systems", ATTRS{idVendor}=="0f0d", ATTRS{idProduct}=="017a", RUN+="/bin/sh -c \'cd /sys%p && chmod 666 range wheel_deadzone '
            'wheel_sensitivity throttle_sensitivity brake_sensitivity clutch_sensitivity ffb_strength ffb_vibration stick_level swapp\'"\n')


def without_keymap(rule: Path) -> None:
    """The step of build.sh that takes `keymap` out of the base's rule."""
    step = re.search(r"^horis_rule=.*\nif .*\n", (REPO / "image/build/build.sh").read_text(), re.M)[0]
    subprocess.run(["bash", "-euo", "pipefail", "-c", step.replace("horis_rule=/usr/lib/udev/rules.d/99-hori-wheel.rules", f"horis_rule={shlex.quote(str(rule))}")], check=True)


def hori_rules(tmp_path: Path) -> Path:
    d = rules_root(tmp_path, **{"99-hori-wheel.rules": HORI_BASE})
    without_keymap(d / "99-hori-wheel.rules")
    shutil.copy(HORI, d / HORI.name)
    return d


@linux
@pytest.mark.parametrize("product, kernel, name, env, mode", [
    ("017a", "event5", "HORI Truck Control System Wheel Keyboard", KEYBOARD, "0660"),
    ("0186", "event6", "HORI Truck Control System Shifter Keyboard", KEYBOARD, "0660"),
    ("017a", "event7", "HORI Truck Control System Virtual Mouse", MOUSE, "0660"),
    ("017a", "mouse1", "HORI Truck Control System Virtual Mouse", MOUSE, "0660"),
    # the names alone, should input_id say nothing of the node, and what input_id says alone, should a later driver choose other names
    ("017a", "event5", "HORI Truck Control System Wheel Keyboard", {"ID_INPUT": "1"}, "0660"),
    ("017a", "event7", "HORI Truck Control System Virtual Mouse", {"ID_INPUT": "1"}, "0660"),
    ("017a", "event5", "HORI Truck Control System Virtual Keyboard 2", KEYBOARD, "0660"),
    ("0186", "event5", "Another name", KEYBOARD, "0660"), ("0186", "mouse2", "Another name", MOUSE, "0660"),
    # games read these
    ("017a", "event4", "HORI Truck Control System Wheel", STICK, "0666"), ("017a", "js0", "HORI Truck Control System Wheel", STICK, "0666"),
    ("0186", "event4", "HORI CO.,LTD. HORI TRUCK CONTROL SYSTEM SHIFTER", STICK, "0666"),
])
@pytest.mark.parametrize("action", ["add", "change", "bind"])
def test_the_keyboard_and_mouse_of_horis_driver_are_closed_again(tmp_path, product, kernel, name, env, mode, action):
    """hid-hori 1.1.3 (the base of 0.1.10) makes them below the wheel, whose rule opens every node below it to every account. The names stand in the driver's source
    and in the base's module; the real udevadm gave the same modes (evidence/M4/0.1.10/base/hori-nodes.txt)."""
    parents = [("input", "input9", {"name": name}), ("hid", f"0003:0F0D:{product.upper()}.0001", {}), ("usb", "1-1:1.0", {}), usb("0f0d", product)]
    node = Node("input", kernel, env, {}, parents)
    current, _, _ = apply_rules(hori_rules(tmp_path), node, action)
    assert node.mode == mode and ("uaccess" in current) == (mode == "0666")
    node = Node("input", kernel, env, {}, [("input", "input9", {"name": "Another Keyboard"}), ("hid", "x", {}), usb("0f0d", "0092")])
    assert apply_rules(tmp_path / "root/usr/lib/udev/rules.d", node, action) and node.mode == "0660"            # another device of HORI's: no rule of theirs reaches it


@linux
@pytest.mark.parametrize("product, names", [("017a", HORI_SETTINGS), ("0186", "keymap")])
@pytest.mark.parametrize("action", ["add", "change", "bind"])
def test_the_keys_of_horis_buttons_are_the_administrators(tmp_path, product, names, action):
    """`keymap` says what key a button types, with Ctrl, Alt and Meta; the base opens it to every account. It has to keep the driver's own mode from the first moment: a program
    that opened it in between would keep its handle after a chmod."""
    hid = tmp_path / "sys/hid"
    hid.mkdir(parents=True)
    for name in names.split():
        (hid / name).write_text("0")
        (hid / name).chmod(0o644)
    node = Node("hid", f"0003:0F0D:{product.upper()}.0001", {}, {}, [("usb", "1-1:1.0", {}), usb("0f0d", product)])
    node.driver = "hid-hori-control-systems"
    apply_rules(hori_rules(tmp_path), node, action)
    assert node.ran.pop() == "/usr/local/bin/hori-tcs-keymap apply" and len(node.ran) == (product == "017a") and not any("keymap" in cmd for cmd in node.ran)
    for cmd in node.ran:
        subprocess.run(shlex.split(cmd.replace("/sys%p", str(hid))), check=True)
    assert {name: (hid / name).stat().st_mode & 0o777 for name in names.split()} == {name: 0o644 if name == "keymap" else 0o666 for name in names.split()}
    node.ran, node.driver = [], "hid-generic"
    apply_rules(tmp_path / "root/usr/lib/udev/rules.d", node, action)
    assert node.ran == []


@linux
def test_the_step_of_the_build_takes_one_word_and_nothing_else(tmp_path):
    rule = tmp_path / "99-hori-wheel.rules"
    rule.write_text(HORI_BASE)
    without_keymap(rule)
    once = rule.read_text()
    assert once == HORI_BASE.replace(", RUN+=\"/bin/sh -c 'cd /sys%p && chmod 666 keymap'\"", "").replace(" keymap", "")
    without_keymap(rule)
    assert rule.read_text() == once                                          # (an image that is built on a build of TGOS)
    rule.write_text(HORI_OLD)
    without_keymap(rule)
    assert rule.read_text() == HORI_OLD
    rule.unlink()
    without_keymap(rule)
    assert not rule.exists()


@linux
def test_the_older_base_can_still_be_built_on(tmp_path):
    """D-088: when a base is bad, the way back is the one before it."""
    root = image_root(tmp_path, **{"99-hori-wheel.rules": HORI_OLD})
    shutil.copy(HORI, root / "usr/lib/udev/rules.d" / HORI.name)
    assert uc.check(root) == []


@linux
def test_the_build_asks_for_horis_rule_while_the_base_opens_the_wheel(tmp_path):
    root = image_root(tmp_path, **{"99-hori-wheel.rules": HORI_BASE})
    assert len([x for x in uc.check(root) if "that nobody read (D-231)" in x]) == 2          # `keymap`, for the wheel and for the shifter
    without_keymap(root / "usr/lib/udev/rules.d/99-hori-wheel.rules")
    d = root / "usr/lib/udev/rules.d"
    missing = "TGOS's rule that closes the keyboard of HORI's wheel is missing, masked or hidden by another file (KI-83, D-231)"
    assert [x for x in uc.check(root) if missing in x] and len(uc.check(root)) == 1
    shutil.copy(HORI, d / HORI.name)
    assert uc.check(root) == []
    (etc := root / "etc/udev/rules.d").mkdir(parents=True)
    (etc / HORI.name).write_text("# another file of this name hides it\n")
    assert len(uc.check(root)) == 1 and missing in uc.check(root)[0]
    (etc / HORI.name).unlink()
    (d / HORI.name).unlink()
    (d / "99-hori-wheel.rules").unlink()
    assert uc.check(root) == []                                              # a base without that rule needs none of ours


@linux
@pytest.mark.parametrize("before, after", [
    ("chmod 666 keymap'", "chmod 666 keymap report_descriptor'"), ("swap keymap", "swap ../../../../authorized keymap"), ("chmod 666 keymap'", "chmod 777 keymap'"),
    ("cd /sys%p && chmod 666 keymap'", "chmod 666 /dev/input/*'"), ("hori-tcs-keymap apply", "hori-tcs-keymap apply && x"), ("/usr/local/bin/hori-tcs-keymap apply", "/usr/bin/hori")])
def test_a_base_that_opens_more_of_horis_wheel_stops_the_build(tmp_path, before, after):
    assert before in HORI_BASE
    root = image_root(tmp_path, **{"99-hori-wheel.rules": HORI_BASE.replace(before, after)})
    without_keymap(root / "usr/lib/udev/rules.d/99-hori-wheel.rules")
    shutil.copy(HORI, root / "usr/lib/udev/rules.d" / HORI.name)
    assert uc.check(root) and all("that nobody read (D-231)" in x or "gives away" in x or "runs a program" in x for x in uc.check(root))


def image_root(tmp_path: Path, **rules) -> Path:
    root = tmp_path / "image"
    d = root / "usr/lib/udev/rules.d"
    d.mkdir(parents=True)
    shutil.copy(RULE, d / RULE.name)
    (d / "73-seat-late.rules").write_text(SYSTEMD_73)
    for name, text in rules.items():
        (d / name).write_text(text)
    return root


@linux
def test_udev_check_passes_the_images_rule_and_systemds_last_step(tmp_path):
    assert uc.check(image_root(tmp_path)) == []
    assert uc.check(image_root(tmp_path / "70", **{"70-uaccess.rules": SYSTEMD_70})) == []           # with systemd's xaccess-debug-appliance, which the rule takes away too


@linux
def test_udev_check_stops_the_build_without_the_rule(tmp_path):
    root = image_root(tmp_path)
    missing = "usr/lib/udev/rules.d/72-tgos-input-access.rules:0 TGOS's rule that takes keyboards and mice from the person at the screen is missing"
    (root / "usr/lib/udev/rules.d" / RULE.name).unlink()
    assert [f for f in uc.check(root) if f.startswith(missing)]
    shutil.copy(RULE, root / "usr/lib/udev/rules.d" / RULE.name)
    etc = root / "etc/udev/rules.d"
    etc.mkdir(parents=True)
    for hide in (lambda f: f.symlink_to("/dev/null"), lambda f: f.write_text(""), lambda f: f.write_text("# another file of the same name\n")):
        hide(etc / RULE.name)
        assert [f for f in uc.check(root) if f.startswith(missing)], hide
        (etc / RULE.name).unlink()
    assert uc.check(root) == []


@linux
@pytest.mark.parametrize("name, rule, finding", [
    ("70-x.rules", 'TAG=="uaccess|xaccess-*", ENV{MAJOR}!="", RUN{builtin}+="uaccess"', "starts the uaccess helper before 72-tgos-input-access.rules"),
    ("99-x.rules", 'SUBSYSTEM=="input", KERNEL=="event*", RUN{builtin}+="uaccess"', "starts the uaccess helper before 72-tgos-input-access.rules, or without asking"),
    ("72-zz.rules", 'SUBSYSTEM=="input", KERNEL=="event*", ATTRS{idVendor}=="046d", TAG+="uaccess"', "gives the tag uaccess back after 72-tgos-input-access.rules"),
    ("73-a.rules", 'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="046d", TAG+="uaccess"', "gives the tag uaccess back after 72-tgos-input-access.rules"),
    ("60-x.rules", 'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="046d", TAG+="xaccess-games"', "gives an xaccess tag that 72-tgos-input-access.rules does not take away, or gives it after that file, to /dev/hidraw*"),
    ("99-x.rules", 'KERNEL=="mouse*", TAG+="xaccess-x"', "gives an xaccess tag that 72-tgos-input-access.rules does not take away, or gives it after that file, to /dev/input/mouse*"),
    ("72-zz.rules", 'SUBSYSTEM=="input", ATTRS{idVendor}=="046d", TAG+="xaccess-debug-appliance"', "gives an xaccess tag that 72-tgos-input-access.rules does not take away, or"),
    ("73-a.rules", 'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="046d", TAG+="uaccess", TAG+="xaccess-debug-appliance"', "gives an xaccess tag that"),
])
def test_udev_check_stops_a_rule_that_undoes_it(tmp_path, name, rule, finding):
    found = uc.check(image_root(tmp_path, **{name: rule + "\n"}))
    assert any(f.startswith(f"usr/lib/udev/rules.d/{name}:1 {finding}") for f in found), found
    assert "idVendor" not in rule or not [f for f in found if " gives away " in f]       # (one maker's devices: the old check passes them)


@linux
@pytest.mark.parametrize("name, rule", [
    ("60-x.rules", 'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="046d", TAG+="uaccess"'),        # before it: what it is there to take away
    ("99-x.rules", 'SUBSYSTEM=="input", ATTRS{idVendor}=="046d", TAG+="uaccess"'),         # after systemd's last step: no access (as 99-hori-wheel.rules)
    ("70-x.rules", 'SUBSYSTEM=="drm", KERNEL=="renderD*", TAG+="uaccess", TAG+="xaccess-render"'),  # systemd's own, for no input node
    ("70-x.rules", DEBUG_APPLIANCE),                                                        # systemd's own: a tag that the rule takes away with "uaccess"
])
def test_udev_check_lets_other_rules_be(tmp_path, name, rule):
    assert uc.check(image_root(tmp_path, **{name: rule + "\n"})) == []


@linux
def test_udev_check_knows_the_rules_program_lines_only_as_they_stand(tmp_path):
    lines = [line for line in RULE.read_text().splitlines() if "PROGRAM" in line]
    assert len(lines) == 2 and all((RULE.name, re.sub(r"\s+", " ", line).strip()) in uc.KNOWN for line in lines)
    changed = RULE.read_text().replace(HELPER_PATH, "/usr/libexec/tgos/other")
    root = image_root(tmp_path)
    (root / "usr/lib/udev/rules.d" / RULE.name).write_text(changed)
    assert len([f for f in uc.check(root) if " gives away /dev/" in f]) == 2


def version_check(tmp_path: Path, printed: str | None) -> int:
    """The lines of build.sh that refuse a udev older than 261, run with a made-up udevadm."""
    build = (BUILD / "build.sh").read_text()
    lines = re.search(r"^udev_version=.*\n.*-ge 261.*\n", build, re.M)
    assert lines, "build.sh no longer checks udev's version"
    bindir = tmp_path / f"bin-{len(list(tmp_path.glob('bin-*')))}"
    bindir.mkdir()
    (bindir / "udevadm").write_text("#!/bin/sh\nexit 1\n" if printed is None else f"#!/bin/sh\necho '{printed}'\n")     # None: udevadm fails
    (bindir / "udevadm").chmod(0o755)
    env = {"PATH": f"{bindir}:/usr/bin:/bin"}
    return subprocess.run(["bash", "-euo", "pipefail", "-c", lines[0]], env=env, capture_output=True, text=True, timeout=60).returncode


@linux
def test_the_build_refuses_a_udev_that_would_ignore_the_rule(tmp_path):
    """udev 260 and older match a tag that TAG-= took away when the device has no database entry yet (sd-device's fallback, removed in systemd 261; seen with udevadm 255.4
    and 259.5, E-154). The base of 0.1.7 has systemd 262.1, that of 0.1.8 262.2."""
    if shutil.which("bash") is None:
        pytest.skip("no bash")
    assert [version_check(tmp_path, v) for v in ("262 (262.2-1.fc45)", "261", "300")] == [0, 0, 0]
    assert [version_check(tmp_path, v) for v in ("260 (260.1-1.fc44)", "255", "", "abc", None)] == [1, 1, 1, 1, 1]


def test_the_build_runs_both_checks_after_installing_the_files():
    build = (BUILD / "build.sh").read_text()
    assert build.index('install -m "$mode" "$CTX/image/files/$f"') < build.index('python3 "$CTX/image/build/udev-check.py"\n') \
        < build.index("udev_version=$(udevadm --version") < build.index('python3 "$CTX/image/build/dbus-check.py"\n') < build.index("# --- 8. self-checks")


# --- 4. input-remapper's service on the system bus --------------------------------------------------------------------------------------------------------------------------
SYSTEM_CONF = """<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <type>system</type>
  <policy context="default">
    <allow user="*"/>
    <deny own="*"/>
    <deny send_type="method_call"/>
    <allow send_type="signal"/>
    <allow send_requested_reply="true" send_type="method_return"/>
    <allow send_requested_reply="true" send_type="error"/>
    <allow receive_type="method_call"/>
    <allow send_destination="org.freedesktop.DBus" send_interface="org.freedesktop.DBus"/>
    <allow send_destination="org.freedesktop.DBus" send_interface="org.freedesktop.DBus.Introspectable"/>
  </policy>
  <include ignore_missing="yes">/etc/dbus-1/system.conf</include>
  <includedir>system.d</includedir>
  <includedir>/etc/dbus-1/system.d</includedir>
  <include ignore_missing="yes">/etc/dbus-1/system-local.conf</include>
  <include if_selinux_enabled="yes" selinux_root_relative="yes">contexts/dbus_contexts</include>
</busconfig>
"""
# (the default policy of dbus 1.14's system.conf, in part; input-remapper 2.2.1's file)
UPSTREAM = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-BUS Bus Configuration 1.0//EN"
"http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <policy context="default">
    <allow own="inputremapper.Control"/>
    <allow send_destination="inputremapper.Control"/>
  </policy>
</busconfig>
"""


def bus_root(tmp_path: Path, policy: str | None = None, **etc) -> Path:
    root = tmp_path / "bus"
    (root / "usr/share/dbus-1/system.d").mkdir(parents=True)
    (root / "usr/share/dbus-1/system.conf").write_text(SYSTEM_CONF)
    (root / "usr/share/dbus-1/system.d/inputremapper.Control.conf").write_text(POLICY.read_text() if policy is None else policy)
    (root / "usr/share/dbus-1/system.d/org.freedesktop.other.conf").write_text(
        '<busconfig><policy user="root"><allow own="org.freedesktop.other"/></policy><policy context="default"><allow send_destination="org.freedesktop.other"/></policy></busconfig>')
    for name, text in etc.items():
        (root / "etc/dbus-1/system.d").mkdir(parents=True, exist_ok=True)
        (root / "etc/dbus-1/system.d" / f"{name}.conf").write_text(f"<busconfig>{text}</busconfig>")
    return root


def test_tgos_policy_lets_root_own_and_call_and_wheel_call():
    tree = ET.parse(POLICY).getroot()
    got = [(p.attrib, [(r.tag, r.attrib) for r in p]) for p in tree.findall("policy")]
    assert got == [({"context": "default"}, [("deny", {"own": "inputremapper.Control"}), ("deny", {"send_destination": "inputremapper.Control"})]),
                   ({"user": "root"}, [("allow", {"own": "inputremapper.Control"}), ("allow", {"send_destination": "inputremapper.Control"})]),
                   ({"group": "wheel"}, [("allow", {"send_destination": "inputremapper.Control"})])]


def bus_check(root: Path) -> list[str]:
    return dc.check(root, {"org.freedesktop.other", "org.freedesktop.DBus"})


def test_dbus_check_passes_tgos_policy_and_refuses_input_remappers_own(tmp_path):
    assert bus_check(bus_root(tmp_path / "tgos")) == []
    found = bus_check(bus_root(tmp_path / "upstream", UPSTREAM))
    assert "a user in no group but their own may own inputremapper.Control" in found
    assert f"a user in no group but their own may call {', '.join(dc.METHODS)}" in found


@pytest.mark.parametrize("etc, finding", [
    ('<policy context="default"><allow send_destination="inputremapper.Control"/></policy>', "a user in no group but their own may call stop_injecting"),
    ('<policy context="default"><allow send_type="method_call"/></policy>', "a user in no group but their own may call stop_injecting"),
    ('<policy context="default"><allow send_interface="inputremapper.Control" send_member="quit"/></policy>', "a user in no group but their own may call quit"),
    ('<policy context="default"><allow send_destination_prefix="inputremapper"/></policy>', "a user in no group but their own may call"),
    ('<policy context="default"><allow own_prefix="inputremapper"/></policy>', "a user in no group but their own may own inputremapper.Control"),
    ('<policy group="input"><allow send_destination="inputremapper.Control"/></policy>', "a member of the group input may call"),
    ('<policy group="*"><allow send_destination="inputremapper.Control"/></policy>', "a user in no group but their own may call"),
    ('<policy user="gamer"><allow own="inputremapper.Control"/></policy>', "the user gamer may own inputremapper.Control"),
    ('<policy at_console="true"><allow send_destination="inputremapper.Control"/></policy>', "a user at the console may call"),
    ('<policy context="mandatory"><allow send_path="/inputremapper/Control"/></policy>', "a user in no group but their own may call"),
    ('<policy context="default"><allow send_destination="inputremapper.Control" send_requested_reply="true"/></policy>', "a user in no group but their own may call"),     # says nothing about a call
    ('<policy context="mandatory"><deny send_destination="inputremapper.Control"/></policy>', "root may not call stop_injecting"),
    ('<policy group="wheel"><deny send_destination="inputremapper.Control" send_member="set_config_dir"/></policy>', "a member of wheel may not call set_config_dir"),
    ('<policy context="mandatory"><deny own="*"/></policy>', "root may not own inputremapper.Control"),
    ('<policy context="other"/>', "cannot read the bus's configuration"),
])
def test_dbus_check_reads_every_file_of_the_bus(tmp_path, etc, finding):
    found = bus_check(bus_root(tmp_path, None, **{"zz-local": etc}))
    assert any(f.startswith(finding) for f in found), found


@pytest.mark.parametrize("etc", [
    '<policy context="default"><allow send_destination="org.freedesktop.other" send_interface="inputremapper.Control"/></policy>',     # another destination
    '<policy context="default"><allow send_destination="inputremapper.Control" send_type="signal"/></policy>',                        # signals only
    '<policy group="wheel"><allow own="org.freedesktop.other"/></policy>',
    '<policy context="default"><allow receive_sender="inputremapper.Control"/></policy>',
])
def test_dbus_check_lets_other_rules_be(tmp_path, etc):
    assert bus_check(bus_root(tmp_path, None, **{"zz-local": etc})) == []


def test_dbus_check_needs_the_whole_configuration(tmp_path):
    root = bus_root(tmp_path)
    (root / "etc/dbus-1/system.d").mkdir(parents=True)
    (root / "etc/dbus-1/system.d/broken.conf").write_text("<busconfig><policy")
    assert bus_check(root)[0].startswith("cannot read the bus's configuration: /etc/dbus-1/system.d/broken.conf")
    (root / "usr/share/dbus-1/system.conf").unlink()
    assert bus_check(root) == ["cannot read the bus's configuration: /usr/share/dbus-1/system.conf is missing"]


# --- 5. the independent review of E-154 (RI-1 to RI-6, a planted fault it saw missed) ---------------------------------------------------------------------------------------
# Each test of this part fails on b0cfa60 unless its name says "control" or it tests code that b0cfa60 already had (the keypad test, which catches the planted fault the
# review saw missed). evidence/input-devices-2026-12-15/review-response.md lists them.
# Valve's steam-devices rules: the older Bluetooth line (as in the base's form of the record) and the lines of steam-devices' master branch, read 2026-12-15.
STEAM_BT_OLD = 'KERNEL=="hidraw*", KERNELS=="*28DE:*", MODE="0660", TAG+="uaccess"\n'
STEAM_MASTER = 'SUBSYSTEMS=="usb", ATTRS{idVendor}=="28de", MODE="0660", TAG+="uaccess"\nKERNEL=="hidraw*", ATTRS{idVendor}=="28de", MODE="0660", TAG+="uaccess"\n' \
               'SUBSYSTEM=="hidraw", KERNELS=="000[356]:28DE:*", MODE="0660", TAG+="uaccess"\nSUBSYSTEM=="input", ATTRS{id/vendor}=="28de", MODE="0660", TAG+="uaccess"\n'
# A Valve controller in lizard mode: a keyboard and a mouse collection (the keys and pointer that the controller makes from its buttons and pads) beside Valve's own
# vendor-defined collection. A stand-in: no real descriptor of a Valve controller was read.
LIZARD = BOOT_KEYBOARD + BOOT_MOUSE + VENDOR
BLUETOOTH = [("misc", "uhid", {})]


def hid_node(tmp_path: Path, hid_name: str, descriptor: bytes, kernel="hidraw0", inside: Path | None = None) -> Path:
    """A hidraw node in a made-up /sys, below a HID device of this name (inside another folder, such as another HID device, if given)."""
    d = (inside or tmp_path / "sys/devices/virtual/misc/uhid") / hid_name
    d.mkdir(parents=True)
    (d / "report_descriptor").write_bytes(descriptor)
    node = d / "hidraw" / kernel
    node.mkdir(parents=True)
    (node / "device").symlink_to("../..")
    return node


def hidraw(path: Path, hid_name: str, parents) -> Node:
    return Node("hidraw", path.name, {}, {}, [("hid", hid_name, {}), *parents], path)


@linux
@pytest.mark.parametrize("what, hid_name, parents, steam", [
    ("the 2015 Steam Controller over Bluetooth (hid-generic), Valve's older line", "0005:28DE:1106.0001", BLUETOOTH, STEAM_BT_OLD),
    ("the 2015 Steam Controller over Bluetooth, steam-devices' current line", "0005:28DE:1106.0001", BLUETOOTH, STEAM_MASTER),
    ("the 2026 Steam Controller over Bluetooth: hid-steam's client node, which has the device's own descriptor", "0005:28DE:1303.0002", BLUETOOTH, STEAM_MASTER),
    ("the 2026 Steam Controller by cable: one interface for everything (hid-steam's comment)", "0003:28DE:1302.0003",
     [("usb", "1-2:1.0", {}), usb("28de", "1302")], STEAM + STEAM_BT_OLD),
])
def test_ri1_steam_keeps_a_valve_controllers_hidraw_node_that_also_declares_lizard_modes_keyboard(tmp_path, what, hid_name, parents, steam):
    path = hid_node(tmp_path, hid_name, LIZARD)
    node = hidraw(path, hid_name, parents)
    assert apply_rules(rules_root(tmp_path / "old", with_tgos=False, **{"60-steam-input.rules": steam}), node)[2] is True, what      # Steam had it before
    programs = []
    assert apply_rules(rules_root(tmp_path / "new", **{"60-steam-input.rules": steam}), node, programs=programs)[2] is True, what
    assert programs == [f"{HELPER_PATH} {path}"]


@linux
@pytest.mark.parametrize("what, hid_name, descriptor, inside, parents, kept", [
    ("control: a Valve HID device over Bluetooth that declares a keyboard and no vendor collection", "0005:28DE:1106.0001", BOOT_KEYBOARD, None, BLUETOOTH, False),
    ("control: the Steam Deck's emulated keyboard interface (USB interface 1)", "0003:28DE:1205.0002", BOOT_KEYBOARD, None,
     [("usb", "1-3:1.1", {}), usb("28de", "1205")], False),
    ("control: a keyboard of another maker on a hub with Valve's number", "0003:1A2B:3C4D.0003", VENDOR_AND_KEYBOARD, None,
     [("usb", "1-1.2:1.0", {}), ("usb", "1-1.2", {"idVendor": "1a2b", "idProduct": "3c4d"}), ("usb", "1-1", {"idVendor": "28de", "idProduct": "2000"})], False),
    ("control: a keyboard's HID device inside a HID device with Valve's number", "0003:1A2B:3C4D.0004", LIZARD, "0005:28DE:1106.0001", BLUETOOTH, False),
    ("control: Valve's vendor interface alone (no keyboard)", "0005:28DE:1106.0001", VENDOR, None, BLUETOOTH, True),
])
def test_ri1_the_valve_exception_gives_no_keyboard_back(tmp_path, what, hid_name, descriptor, inside, parents, kept):
    outer = None
    if inside:
        outer = tmp_path / "sys/devices/virtual/misc/uhid" / inside
        outer.mkdir(parents=True)
        (outer / "report_descriptor").write_bytes(LIZARD)
        parents = [("hid", inside, {}), *parents]
    path = hid_node(tmp_path, hid_name, descriptor, inside=outer)
    node = hidraw(path, hid_name, parents)
    d = rules_root(tmp_path / "new", **{"60-steam-input.rules": STEAM_MASTER + STEAM_BT_OLD})
    assert apply_rules(rules_root(tmp_path / "old", with_tgos=False, **{"60-steam-input.rules": STEAM_MASTER + STEAM_BT_OLD}), node)[2] is True, what
    assert apply_rules(d, node)[2] is kept, what


@linux
def test_ri1_control_a_keyboard_on_a_hub_with_valves_number_loses_its_event_and_usb_nodes(tmp_path):
    """steam-devices' current first line (SUBSYSTEMS=="usb", ATTRS{idVendor}=="28de") reaches every node below a USB device with Valve's number, so below such a hub
    too, if one exists (not checked). The keyboard's own nodes are taken as any other keyboard's."""
    hub = [("usb", "1-1.2:1.0", {}), ("usb", "1-1.2", {"idVendor": "1a2b", "idProduct": "3c4d"}), ("usb", "1-1", {"idVendor": "28de", "idProduct": "2000"})]
    d = rules_root(tmp_path, **{"60-steam-input.rules": STEAM_MASTER})
    assert apply_rules(d, Node("input", "event5", KEYBOARD, {}, [("hid", "0003:1A2B:3C4D.0001", {}), *hub]))[2] is False
    usb_node = Node("usb", "1-1.2", {"DEVTYPE": "usb_device", "ID_USB_INTERFACES": ":030101:"}, {"idVendor": "1a2b", "idProduct": "3c4d"},
                    [("usb", "1-1", {"idVendor": "28de", "idProduct": "2000"})])
    assert apply_rules(d, usb_node)[2] is False


@linux
def test_ri1_the_helper_names_a_valve_controller_only_by_its_own_hid_device(tmp_path):
    def answer(name, descriptor, inside=None, kernel="hidraw0"):
        root = tmp_path / str(len(list(tmp_path.iterdir())))
        outer = None
        if inside:
            outer = root / "sys" / inside
            outer.mkdir(parents=True)
            (outer / "report_descriptor").write_bytes(LIZARD)
        r = run_helper(hid_node(root, name, descriptor, inside=outer))
        return r.stdout.strip()
    assert answer("0005:28DE:1106.0001", LIZARD) == "valve-controller"
    assert answer("0003:28DE:1302.0002", BOOT_KEYBOARD + VENDOR) == "valve-controller"
    assert answer("0005:28DE:1106.0001", BOOT_KEYBOARD + BOOT_MOUSE) == "keyboard"                 # no vendor collection
    assert answer("0005:28DE:1106.0001", VENDOR) == "none"
    assert answer("0005:1A2B:28DE.0001", LIZARD) == "keyboard"                                       # Valve's number as the product
    assert answer("0005:28de:1106.0001", LIZARD) == "keyboard"                                       # the kernel writes upper case
    assert answer("0003:1A2B:3C4D.0002", LIZARD, inside="0005:28DE:1106.0001") == "keyboard"        # only the node's own HID device counts
    # the vendor collection must be on a vendor page whichever page counts: a Usage given on a vendor page, the collection after a Generic Desktop page, does not make one
    assert answer("0005:28DE:1106.0001", BOOT_KEYBOARD + bytes.fromhex("06 00 FF 09 01 05 01 A1 01 C0")) == "keyboard"
    assert answer("0005:28DE:1106.0001", BOOT_KEYBOARD + bytes.fromhex("06 00 FF 0B 01 00 00 FF 05 01 A1 01 C0")) == "valve-controller"     # four bytes: its own page
    # a hiddev node: no exception
    intf = tmp_path / "hiddev/sys/devices/usb1/1-2/1-2:1.0"
    hid_device(intf, "0003:28DE:1302.0005", LIZARD)
    dev = intf / "usbmisc/hiddev0"
    dev.mkdir(parents=True)
    (dev / "device").symlink_to("../..")
    assert run_helper(dev).stdout == "keyboard\n"


@linux
def test_ri1_control_a_valve_hiddev_node_that_declares_a_keyboard_is_taken(tmp_path):
    intf = tmp_path / "sys/devices/usb1/1-2/1-2:1.0"
    hid_device(intf, "0003:28DE:1302.0001", LIZARD)
    dev = intf / "usbmisc/hiddev0"
    dev.mkdir(parents=True)
    (dev / "device").symlink_to("../..")
    node = Node("usbmisc", "hiddev0", {}, {}, [("usb", "1-2:1.0", {}), usb("28de", "1302")], dev)
    assert apply_rules(rules_root(tmp_path / "old", with_tgos=False, **{"60-steam-input.rules": STEAM_MASTER}), node)[2] is True     # (its first line reaches it)
    assert apply_rules(rules_root(tmp_path / "new", **{"60-steam-input.rules": STEAM_MASTER}), node)[2] is False


# RI-2. Logitech G mice: the interface that carries their HID++ commands (lighting, DPI) also declares a keyboard, so it goes (D-075, the cost).
# G502 X (046d:c099), interface 1: the report descriptor as published with its lsusb output in https://gist.github.com/patte/34f0d73f30aa0d2f78d67c594f464259
# (interface 0 is a boot mouse, interface 1 is 03/00/00): a Keyboard collection (report 1), Consumer and System Control, and two HID++ collections on page FF00.
G502_X_IF1 = bytes.fromhex(
    "05 01 09 06 A1 01 85 01 05 07 19 E0 29 E7 15 00 25 01 75 01 95 08 81 02 81 03 95 06 75 08 15 00 26 FF 00 19 00 2A FF 00 81 00 C0 05 0C 09 01 A1 01 85 03 75 10"
    " 95 02 15 01 26 8C 02 19 01 2A 8C 02 81 00 C0 05 01 09 80 A1 01 85 04 75 02 95 01 15 01 25 03 09 82 09 81 09 83 81 60 75 06 81 03 C0 06 00 FF 09 01 A1 01 85 10"
    " 75 08 95 06 15 00 26 FF 00 09 01 81 00 09 01 91 00 C0 06 00 FF 09 02 A1 01 85 11 75 08 95 13 15 00 26 FF 00 09 02 81 00 09 02 91 00 C0")
# Linux's hid-logitech-dj.c (master, sha256 9f972112...): a device paired with a Lightspeed or "eQUAD step 4 Gaming" receiver gets STD_KEYBOARD, so the HID device
# that the kernel makes for it begins with kbd_descriptor; a gaming mouse then gets mse_high_res_descriptor and the HID++ collections (hidpp_descriptor).
KBD_DESCRIPTOR = bytes.fromhex("05 01 09 06 A1 01 85 01 95 08 75 01 15 00 25 01 05 07 19 E0 29 E7 81 02 95 06 75 08 15 00 26 FF 00 05 07 19 00 2A FF 00 81 00 85 0E"
                               " 05 08 95 05 75 01 15 00 25 01 19 01 29 05 91 02 95 01 75 03 91 01 C0")
MSE_HIGH_RES = bytes.fromhex("05 01 09 02 A1 01 85 02 09 01 A1 00 05 09 19 01 29 10 15 00 25 01 95 10 75 01 81 02 05 01 16 01 80 26 FF 7F 75 10 95 02 09 30 09 31"
                             " 81 06 15 81 25 7F 75 08 95 01 09 38 81 06 05 0C 0A 38 02 95 01 81 06 C0 C0")
HIDPP = bytes.fromhex("06 00 FF 09 01 A1 01 85 10 75 08 95 06 15 00 26 FF 00 09 01 81 00 09 01 91 00 C0 06 00 FF 09 02 A1 01 85 11 75 08 95 13 15 00 26 FF 00 09 02"
                      " 81 00 09 02 91 00 C0 06 00 FF 09 04 A1 01 85 20 75 08 95 0E 15 00 26 FF 00 09 41 81 00 09 41 91 00 85 21 95 1F 15 00 26 FF 00 09 42 81 00 09 42"
                      " 91 00 C0")
LIGHTSPEED = [("hid", "0003:046D:C539.0003", {}), ("usb", "1-1:1.2", {}), usb("046d", "c539")]


@linux
@pytest.mark.parametrize("what, hid_name, descriptor, parents, kept", [
    ("control: a wired G502 X's HID++ interface (OpenRGB and Solaar use it)", "0003:046D:C099.0002", G502_X_IF1, [("usb", "1-1:1.1", {}), usb("046d", "c099")], False),
    ("control: a Lightspeed G mouse's HID device (OpenRGB's 'Logitech G502 Wireless Gaming Mouse', 046d:407f)", "0003:046D:407F.0004", KBD_DESCRIPTOR + MSE_HIGH_RES + HIDPP,
     LIGHTSPEED, False),
    ("control: the Lightspeed receiver's own HID++ interface (Solaar, OpenRGB's 'Logitech Lightspeed Receiver')", "0003:046D:C539.0003", HIDPP,
     [("usb", "1-1:1.2", {}), usb("046d", "c539")], True),
])
def test_ri2_control_logitech_g_mice_lose_the_interface_that_also_declares_a_keyboard(tmp_path, what, hid_name, descriptor, parents, kept):
    assert hk.declares_keyboard(descriptor) is not kept
    path = hid_node(tmp_path, hid_name, descriptor)
    node = hidraw(path, hid_name, parents)
    assert apply_rules(rules_root(tmp_path / "old", with_tgos=False), node)[2] is True, what                    # Solaar's rule gives every Logitech hidraw node
    assert apply_rules(rules_root(tmp_path / "new"), node)[2] is kept, what


@linux
def test_ri2_control_the_way_back_for_one_mouse_names_its_own_hid_device(tmp_path):
    """docs/linux-annoyances.md: a local rule between 72 and 73 gives one device back. For a mouse behind a receiver it must name the mouse's own HID device: the
    receiver's USB numbers would also give back a keyboard paired with the same receiver."""
    mouse = hidraw(hid_node(tmp_path / "m", "0003:046D:407F.0004", KBD_DESCRIPTOR + MSE_HIGH_RES + HIDPP), "0003:046D:407F.0004", LIGHTSPEED)
    keyboard = hidraw(hid_node(tmp_path / "k", "0003:046D:4075.0005", KBD_DESCRIPTOR + HIDPP), "0003:046D:4075.0005", LIGHTSPEED)
    by_name = rules_root(tmp_path / "name", **{"72-zz-local-lighting.rules": 'SUBSYSTEM=="hidraw", KERNELS=="0003:046D:407F.*", TAG+="uaccess"\n'})
    assert (apply_rules(by_name, mouse)[2], apply_rules(by_name, keyboard)[2]) == (True, False)
    by_usb = rules_root(tmp_path / "usb", **{"72-zz-local-lighting.rules": 'SUBSYSTEM=="hidraw", ATTRS{idVendor}=="046d", ATTRS{idProduct}=="c539", TAG+="uaccess"\n'})
    assert (apply_rules(by_usb, mouse)[2], apply_rules(by_usb, keyboard)[2]) == (True, True)


# RI-3. A later rule that gives a keyboard's or a mouse's USB node back.
@linux
@pytest.mark.parametrize("name, rule, finding", [
    ("72-zz-usb.rules", 'SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTRS{idVendor}=="1a2b", TAG+="uaccess"', "gives the tag uaccess back after 72-tgos-input-access.rules to /dev/bus/usb/*"),
    ("73-a-usb.rules", 'SUBSYSTEM=="usb", ATTR{idVendor}=="046d", TAG+="uaccess"', "gives the tag uaccess back after 72-tgos-input-access.rules to /dev/bus/usb/*"),
    ("60-x.rules", 'SUBSYSTEM=="usb", ATTR{idVendor}=="046d", TAG+="xaccess-games"', "gives an xaccess tag that 72-tgos-input-access.rules does not take away"),
    ("70-x.rules", 'SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", RUN{builtin}+="uaccess"', "starts the uaccess helper before 72-tgos-input-access.rules"),
])
def test_ri3_udev_check_stops_a_rule_that_gives_a_usb_node_back(tmp_path, name, rule, finding):
    found = uc.check(image_root(tmp_path, **{name: rule + "\n"}))
    assert any(f.startswith(f"usr/lib/udev/rules.d/{name}:1 {finding}") and "/dev/bus/usb/*" in f for f in found), found


@linux
def test_ri3_a_later_rule_gives_the_usb_node_back_in_the_model(tmp_path):
    keyboard_usb = Node("usb", "1-1", {"DEVTYPE": "usb_device", "ID_USB_INTERFACES": ":030101:030000:"}, {"idVendor": "1a2b", "idProduct": "3c4d"}, [("usb", "usb1", {})])
    rule = 'SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTRS{idVendor}=="1a2b", TAG+="uaccess"\n'
    assert apply_rules(rules_root(tmp_path, **{"72-zz-usb.rules": rule}), keyboard_usb)[2] is True                # what the check above stops
    assert uc.check(image_root(tmp_path / "c", **{"72-zz-usb.rules": rule}))


@linux
@pytest.mark.parametrize("name, rule", [
    ("60-steam-input.rules", 'SUBSYSTEMS=="usb", ATTRS{idVendor}=="28de", MODE="0660", TAG+="uaccess"'),                 # before it: what it is there to take away
    ("70-uaccess.rules", 'SUBSYSTEM=="usb", ENV{ID_USB_INTERFACES}=="*:060101:*", TAG+="uaccess"'),                       # systemd's own (cameras), before it
    ("99-x.rules", 'SUBSYSTEM=="usb", ATTR{idVendor}=="046d", TAG+="uaccess"'),                                           # after systemd's last step: no access
])
def test_ri3_control_udev_check_lets_usb_rules_before_the_file_be(tmp_path, name, rule):
    assert uc.check(image_root(tmp_path, **{name: rule + "\n"})) == []


# RI-4. A rule or a hardware database entry read before the file that changes the properties it reads: a keyboard called a game controller, keys taken away.
@linux
@pytest.mark.parametrize("name, rule, what", [
    ("71-joy.rules", 'SUBSYSTEM=="input", ATTRS{idVendor}=="1a2b", ENV{ID_INPUT_JOYSTICK}="1"', "ID_INPUT_JOYSTICK"),
    ("60-x.rules", 'SUBSYSTEM=="input", ATTRS{idVendor}=="1a2b", ENV{ID_INPUT_KEY}="", ENV{ID_INPUT_KEYBOARD}=""', "ID_INPUT_KEY"),
    ("60-x.rules", 'KERNEL=="mouse*", ENV{ID_INPUT_MOUSE}="0"', "ID_INPUT_MOUSE"),
    ("60-x.rules", 'SUBSYSTEM=="input", ENV{ID_INPUT_JOYSTICK}="$attr{device/x}"', "ID_INPUT_JOYSTICK"),
    ("60-x.rules", 'SUBSYSTEM=="input", ENV{ID_INPUT_KEYBOARD}+="1"', "ID_INPUT_KEYBOARD"),
    ("60-x.rules", 'SUBSYSTEM=="input", IMPORT{parent}="ID_INPUT_*"', "ID_INPUT_*"),
    ("60-x.rules", 'SUBSYSTEM=="input", IMPORT{file}="/run/tgos-x"', "/run/tgos-x"),
    ("60-x.rules", 'SUBSYSTEM=="usb", ATTR{idVendor}=="1a2b", ENV{ID_USB_INTERFACES}=":030000:"', "ID_USB_INTERFACES"),
])
def test_ri4_udev_check_stops_a_rule_that_changes_what_the_file_reads(tmp_path, name, rule, what):
    found = uc.check(image_root(tmp_path, **{name: rule + "\n"}))
    assert any(f.startswith(f"usr/lib/udev/rules.d/{name}:1 changes a property that 72-tgos-input-access.rules reads, before it") and what in f for f in found), found


@linux
def test_ri4_a_keyboard_called_a_game_controller_keeps_its_access_in_the_model(tmp_path):
    joy = 'SUBSYSTEM=="input", ATTRS{idVendor}=="1a2b", ENV{ID_INPUT_JOYSTICK}="1"\n'
    assert apply_rules(rules_root(tmp_path, **{"71-joy.rules": joy}), Node("input", "event5", dict(KEYBOARD), {}, RGB_KEYBOARD))[2] is True   # what the check stops
    assert uc.check(image_root(tmp_path / "c", **{"71-joy.rules": joy}))


@linux
@pytest.mark.parametrize("hwdb, what", [
    ("id-input:modalias:input:b0003v1A2Bp3C4D*\n ID_INPUT_JOYSTICK=1\n", "ID_INPUT_JOYSTICK=1"),
    ("evdev:name:*Keyboard*:*\n ID_INPUT_KEYBOARD=0\n ID_INPUT_KEY=0\n", "ID_INPUT_KEY=0"),
    ("# two matches, one entry\nid-input:modalias:input:b0003v1A2Bp3C4D*\nid-input:modalias:input:b0003v1A2Bp3C4E*\n ID_INPUT_MOUSE=\n", "ID_INPUT_MOUSE="),
    ("usb:v1A2Bp3C4D*\n ID_USB_INTERFACES=:030000:\n", "ID_USB_INTERFACES=:030000:"),
    # systemd v262.2's entry for an LED controller, with another product's number: the reading of the real one does not cover it
    ("id-input:modalias:input:b0003v26CEp01A3*\n ID_INPUT_JOYSTICK=\n ID_INPUT_KEY=\n ID_INPUT=\n", "ID_INPUT_KEY="),
])
def test_ri4_udev_check_stops_a_hardware_database_entry_that_changes_what_the_file_reads(tmp_path, hwdb, what):
    root = image_root(tmp_path)
    (root / "usr/lib/udev/hwdb.d").mkdir(parents=True)
    (root / "usr/lib/udev/hwdb.d/60-x.hwdb").write_text(hwdb)
    found = uc.check(root)
    assert any(f.startswith("usr/lib/udev/hwdb.d/60-x.hwdb:") and "the hardware database changes a property that 72-tgos-input-access.rules reads" in f
               and what in f for f in found), found


@linux
@pytest.mark.parametrize("rules, hwdb", [
    ({"99-x.rules": 'SUBSYSTEM=="input", ATTRS{idVendor}=="0f0d", ENV{ID_INPUT_JOYSTICK}="1", TAG+="uaccess"'}, None),     # after it (as 99-hori-wheel.rules)
    ({"60-x.rules": 'SUBSYSTEM=="input", ATTRS{idVendor}=="1a2b", ENV{ID_INPUT_JOYSTICK}="", ENV{ID_INPUT_KEY}="1"'}, None),   # stricter: the file takes more
    ({"60-x.rules": 'SUBSYSTEM=="input", ATTRS{idVendor}=="3434", ENV{ID_INPUT_JOYSTICK}="0"'}, None),                      # a keyboard that is no controller
    ({}, "libwacom:name:*:input:b0003v056Ap0357*\n ID_INPUT=1\n ID_INPUT_TABLET=1\n ID_INPUT_JOYSTICK=0\n\nlibwacom:name:* Keyboard:input:b0003v056Ap0357*\n"
         " ID_INPUT_TABLET=0\n ID_INPUT_TABLET_PAD=0\n"),                                                                     # as libwacom-update-db.py writes it
    ({}, "evdev:name:*:*\n ID_INPUT_KEY=1\n"),
])
def test_ri4_control_udev_check_lets_harmless_settings_be(tmp_path, rules, hwdb):
    root = image_root(tmp_path, **{n: t + "\n" for n, t in rules.items()})
    if hwdb:
        (root / "usr/lib/udev/hwdb.d").mkdir(parents=True)
        (root / "usr/lib/udev/hwdb.d/65-libwacom.hwdb").write_text(hwdb)
    assert uc.check(root) == []


@linux
def test_ri4_control_systemds_own_hardware_database_passes(tmp_path):
    """systemd v262.2's 60-input-id.hwdb (tests/fixtures/udev, sha256 fae575e3...) sets such properties in 13 entries: pedals, rudders, a handbrake, an RC adapter and
    an Xbox controller that input_id misses; LED and RGB controllers; Logitech keyboards that are no mice; a Logitech mouse's macro interface. udev-check names each
    entry as it stands there (KNOWN), so the file passes; the base has systemd 262.2."""
    root = image_root(tmp_path)
    (root / "usr/lib/udev/hwdb.d").mkdir(parents=True)
    shutil.copy(REPO / "tests/fixtures/udev/systemd-v262.2-60-input-id.hwdb", root / "usr/lib/udev/hwdb.d/60-input-id.hwdb")
    assert uc.check(root) == []



def gdu_files() -> dict[str, str]:
    """The base's game-devices-udev lines that the first GitHub builds of this fix printed (tests/fixtures/udev/game-devices-udev-lines.tsv), each file
    rebuilt with its lines at their numbers."""
    files: dict[str, list[str]] = {}
    for line in (REPO / "tests/fixtures/udev/game-devices-udev-lines.tsv").read_text().splitlines():
        if line.startswith("#"):
            continue
        name, n, text = line.split("\t")
        rows = files.setdefault(name, [])
        rows.extend([""] * (int(n) - len(rows)))
        rows[int(n) - 1] = text
    return {name: "\n".join(rows) + "\n" for name, rows in files.items()}


@linux
def test_ri4_control_the_bases_game_controller_lines_pass(tmp_path):
    """game-devices-udev (the base's 71-*-gdu.rules) makes 24 named controllers joysticks before the file, so that Steam Input and SDL read them. The first
    builds on GitHub stopped at them; udev-check now names each line as it stands (KNOWN_GDU), for that finding only."""
    files = gdu_files()
    assert sum(t.count("ID_INPUT_JOYSTICK") for t in files.values()) == 24
    assert uc.check(image_root(tmp_path, **files)) == []


@linux
@pytest.mark.parametrize("name, rule", [
    ("71-8bitdo-gdu.rules", 'ACTION!="remove", SUBSYSTEM=="input", ATTRS{name}=="8BitDo*", ENV{ID_INPUT_JOYSTICK}="1", TAG+="uaccess"'),      # every name
    ("71-8bitdo-gdu.rules", 'ACTION!="remove", SUBSYSTEM=="input", ATTR{id/vendor}=="2dc8", ENV{ID_INPUT_JOYSTICK}="1", TAG+="uaccess"'),     # every product
    ("71-other-gdu.rules", 'ACTION!="remove", SUBSYSTEM=="input", ATTRS{name}=="8BitDo Pro 2", ENV{ID_INPUT_JOYSTICK}="1", TAG+="uaccess"'),   # another file
    ("71-8bitdo-gdu.rules", 'ACTION!="remove", SUBSYSTEM=="input", ATTRS{name}=="8BitDo Pro 2", ENV{ID_INPUT_JOYSTICK}="1", ENV{ID_INPUT_KEY}="", '
     'TAG+="uaccess"'),                                                                                                                     # sets more
])
def test_ri4_a_game_controller_line_that_matches_or_sets_more_still_stops_the_build(tmp_path, name, rule):
    found = uc.check(image_root(tmp_path, **{name: rule + "\n"}))
    assert any(f.startswith(f"usr/lib/udev/rules.d/{name}:1 changes a property that 72-tgos-input-access.rules reads, before it") for f in found), found

# RI-5. Touchpads, touchscreens, tablets and pointing sticks under a device that a rule tags: a program could move and click the desktop's pointer with them.
OPENRGB_DS = 'SUBSYSTEMS=="usb|hidraw", ATTRS{idVendor}=="054c", ATTRS{idProduct}=="0ce6", TAG+="uaccess", TAG+="Sony_DualSense"\n'
DUALSENSE = [("input", "input20", {}), ("hid", "0003:054C:0CE6.0005", {}), ("usb", "1-4:1.3", {}), usb("054c", "0ce6")]


@linux
@pytest.mark.parametrize("what, env, kept", [
    ("the DualSense's touchpad (hid-playstation)", {"ID_INPUT": "1", "ID_INPUT_TOUCHPAD": "1"}, False),
    ("a touchscreen", {"ID_INPUT": "1", "ID_INPUT_TOUCHSCREEN": "1"}, False),
    ("a tablet's pen", {"ID_INPUT": "1", "ID_INPUT_TABLET": "1"}, False),
    ("a tablet's pad", {"ID_INPUT": "1", "ID_INPUT_TABLET_PAD": "1"}, False),
    ("a pointing stick", {"ID_INPUT": "1", "ID_INPUT_POINTINGSTICK": "1"}, False),
    ("control: the DualSense's motion sensors (emulators read them)", {"ID_INPUT": "1", "ID_INPUT_ACCELEROMETER": "1"}, True),
    ("control: the DualSense's game controller node", {"ID_INPUT": "1", "ID_INPUT_JOYSTICK": "1", "ID_INPUT_KEY": "1"}, True),
    ("control: a touchpad that is also a game controller", {"ID_INPUT": "1", "ID_INPUT_JOYSTICK": "1", "ID_INPUT_TOUCHPAD": "1"}, True),
])
def test_ri5_pointer_nodes_lose_the_tag_and_controllers_and_sensors_keep_it(tmp_path, what, env, kept):
    node = Node("input", "event20", env, {}, DUALSENSE)
    assert apply_rules(rules_root(tmp_path / "old", with_tgos=False, **{"60-openrgb.rules": OPENRGB + OPENRGB_DS}), node)[2] is True, what
    assert apply_rules(rules_root(tmp_path / "new", **{"60-openrgb.rules": OPENRGB + OPENRGB_DS}), node)[2] is kept, what


# The planted fault that the review saw missed: Generic Desktop's Keypad usage (0x07) left out of the collections that count.
@pytest.mark.parametrize("descriptor", [
    bytes.fromhex("05 01 09 07 A1 01 05 09 19 01 29 10 15 00 25 01 75 01 95 10 81 02 C0"),          # a Keypad collection whose keys are on the Button page
    bytes.fromhex("0B 07 00 01 00 A1 01 05 09 19 01 29 10 15 00 25 01 75 01 95 10 81 02 C0"),       # the same usage in four bytes
])
def test_the_helper_counts_a_keypad_collection_as_a_keyboard(descriptor):
    assert hk.declares_keyboard(descriptor) is True


# --- 6. controllers that also declare a keyboard (KI-570, D-480) and pedals without buttons (KI-571, D-481). Rounds of edge cases, 2026-12-24 -------------------------------
# The report descriptors are those that owners published (evidence/fixes/controllers-with-keys/README.md); no such controller was here. on-the-base.py runs the same cases with the
# base's own udev and hardware database.
PADS = REPO / "evidence/fixes/controllers-with-keys/descriptors"
ELITE, ELITE_BPF, ELITE_OLD = (bytes.fromhex("".join(line for line in (PADS / f"{n}.txt").read_text().splitlines() if not line.startswith("#")))
                               for n in ("elite-2-ble-5.23", "elite-2-ble-5.23-after-hid-bpf", "elite-2-old-firmware"))
CONTROLLERS_HWDB = FILES / "usr/lib/udev/hwdb.d/61-tgos-controllers.hwdb"
PEDALS = FILES / "usr/lib/udev/rules.d/60-input-tgos-pedals.rules"
STEAM_XBOX = 'KERNEL=="hidraw*", KERNELS=="*045E:0B22*", MODE="0660", TAG+="uaccess"\n'
XBOX_PARENTS = [("misc", "uhid", {})]


def said(root: Path, name: str, descriptor: bytes, **more) -> str:
    return run_helper(hid_node(root / str(len(list(root.iterdir()))), name, descriptor, **more)).stdout.strip()


def test_ki571_the_rule_for_pedals_is_read_where_a_controllers_stable_names_are_made():
    """systemd's 60-persistent-input.rules makes /dev/input/by-id/...-joystick of what udev knows by then (review)."""
    assert "60-input-id.rules" < PEDALS.name < "60-persistent-input.rules" and PEDALS.is_file()


@linux
@pytest.mark.parametrize("name, descriptor, answer", [
    ("0005:045E:0B22.0001", ELITE, "known-controller"),
    ("0005:045E:0B22.0001", ELITE_BPF, "known-controller"),
    ("0005:045E:0B22.0001", BOOT_KEYBOARD, "keyboard"),                            # its number, and nothing but a keyboard
    ("0005:045E:0B22.0001", BOOT_KEYBOARD + VENDOR + BOOT_MOUSE, "keyboard"),
    ("0005:045E:0B22.0001", GAMEPAD, "none"),
    ("0005:045E:0B22.0001", TRUNCATED, ""),
    ("0003:045E:0B22.0001", ELITE, "keyboard"),                                    # another bus
    ("0005:045E:0B13.0001", ELITE, "keyboard"),                                    # another model of the maker: the list names single models
    ("0005:1A2B:0B22.0001", ELITE, "keyboard"),
    ("0005:045e:0b22.0001", ELITE, "keyboard"),                                    # the kernel writes upper case
    ("0005:045E:0B05.0001", ELITE_OLD, "keyboard"),                                # the base gives this one's node to nobody, so there is nothing to keep
    ("0005:045E:0B22.0001", BOOT_KEYBOARD + GAMEPAD.replace(b"\xa1\x01", b"\xa1\x00", 1), "keyboard"),                  # Game Pad, but no application collection
    ("0005:045E:0B22.0001", BOOT_KEYBOARD + bytes.fromhex("06 00 FF 09 05 05 01 A1 01 C0"), "keyboard"),                # the usage was given on another page
    ("0005:045E:0B22.0001", BOOT_KEYBOARD + bytes.fromhex("05 07 0B 05 00 01 00 A1 01 C0"), "known-controller"),        # four bytes: its own page
])
def test_ki570_the_helper_names_a_known_controller_by_its_number_and_its_game_pad_collection(tmp_path, name, descriptor, answer):
    assert said(tmp_path, name, descriptor) == answer


@linux
def test_ki570_the_exception_is_for_the_nodes_own_hid_device_and_for_hidraw_alone(tmp_path):
    outer = tmp_path / "0005:045E:0B22.0001"
    outer.mkdir()
    (outer / "report_descriptor").write_bytes(ELITE)
    assert run_helper(hid_node(tmp_path, "0005:1A2B:3C4D.0002", ELITE, inside=outer)).stdout == "keyboard\n"
    intf = tmp_path / "devices/usb1/1-2/1-2:1.0"
    hid_device(intf, "0005:045E:0B22.0005", ELITE)
    dev = intf / "usbmisc/hiddev0"
    dev.mkdir(parents=True)
    (dev / "device").symlink_to("../..")
    assert run_helper(dev).stdout == "keyboard\n"


@linux
@pytest.mark.parametrize("name, descriptor, kept", [("0005:045E:0B22.0001", ELITE, True), ("0005:045E:0B22.0002", BOOT_KEYBOARD, False)])
def test_ki570_steam_keeps_the_hidraw_node_of_an_elite_2_and_not_of_a_keyboard_with_its_number(tmp_path, name, descriptor, kept):
    node = hidraw(hid_node(tmp_path, name, descriptor), name, XBOX_PARENTS)
    assert apply_rules(rules_root(tmp_path / "old", with_tgos=False, **{"60-steam-input.rules": STEAM_XBOX}), node)[2] is True
    assert apply_rules(rules_root(tmp_path / "new", **{"60-steam-input.rules": STEAM_XBOX}), node)[2] is kept


def hwdb_says(text: str, modalias: str) -> dict[str, str]:
    """The properties that the entries of a hardware database file give a device with this modalias."""
    out, matches = {}, []
    for line in [*text.splitlines(), ""]:
        if line.startswith("#"):
            continue
        if not line.strip():
            matches = []
        elif line[0].isspace():
            if any(uc.fnmatch(m, "id-input:modalias:" + modalias) for m in matches):
                key, _, value = line.strip().partition("=")
                out[key] = value
        else:
            matches.append(line)
    return out


ELITE_KEYS = "71,72,73,74,75,77,79,7B,7C,7D,7E,7F,80,81,82,83,84,85,86,87,88,89,8A,8C,8E,96,98,9E,9F,A1,A3,A4,A5,A6,"


@linux
@pytest.mark.parametrize("modalias, joystick", [
    *((f"input:b0005v045Ep{p}e{e}-e0,1,3,4,14,15,k{ELITE_KEYS}130,131,133,134,136,137,13A,13B,13C,13D,13E,ra0,1,2,5,9,A,10,11,28,m4,lsf50,51,58,59,5A,60,w", True)
      for p, e in (("0B22", "0517"), ("0B22", "0523"), ("0B22", "0509"), ("0B22", "0600"), ("0B05", "0903"))),
    (f"input:b0005v045Ep0B22e0523-e0,1,4,11,14,k{ELITE_KEYS}ram4,l0,1,2,sfw", False),                         # a keyboard that gives itself this number
    (f"input:b0005v045Ep0B22e0523-e0,1,2,4,k{ELITE_KEYS}110,111,112,r0,1,8,am4,lsfw", False),                   # ... or a keyboard with a pointer
    (f"input:b0005v045Ep0B22e0523-e0,1,3,4,k{ELITE_KEYS}130,ra0,1,mlsfw", False),                               # one gamepad button is none
    (f"input:b0005v045Ep0B22e0523-e0,1,3,4,k{ELITE_KEYS}130,131,ra28,mlsfw", False),                            # no stick
    (f"input:b0003v045Ep0B22e0523-e0,1,3,4,k{ELITE_KEYS}130,131,ra0,1,mlsfw", False),                           # another bus
    ("input:b0005v045Ep0B13e0523-e0,1,3,4,k130,131,133,134,ra0,1,2,5,mlsfw", False),                            # another model: input_id knows it by itself
])
def test_ki570_the_hardware_database_calls_the_elite_2_a_controller_and_nothing_that_only_types(modalias, joystick):
    assert hwdb_says(CONTROLLERS_HWDB.read_text(), modalias) == ({"ID_INPUT_JOYSTICK": "1"} if joystick else {})


@linux
def test_ki570_the_elite_2_event_node_is_kept_with_the_databases_answer_and_was_taken_without(tmp_path):
    parents = [("input", "input20", {}), ("hid", "0005:045E:0B22.0001", {}), *XBOX_PARENTS]
    d = rules_root(tmp_path, **{"60-x.rules": 'SUBSYSTEM=="input", TAG+="uaccess"\n'})
    assert apply_rules(d, Node("input", "event20", KEYBOARD, {}, parents))[2] is False
    assert apply_rules(d, Node("input", "event20", {**KEYBOARD, "ID_INPUT_JOYSTICK": "1"}, {}, parents))[2] is True


def test_ki570_the_helpers_list_and_the_hardware_database_name_the_same_controller():
    text = CONTROLLERS_HWDB.read_text()
    for number, what in hk.CONTROLLERS.items():
        bus, vendor, product = number.split(":")
        assert f"id-input:modalias:input:b{bus}v{vendor}p{product}*k*,130,131,*ra0,1,*\n" in text, what


BUTTONS = "ffff00000000 0 0 0 0"


@linux
@pytest.mark.parametrize("what, attrs, env, joystick", [
    ("rudder pedals, X Y Z (udev says motion sensor)", {"capabilities/abs": "7"}, {"ID_INPUT_ACCELEROMETER": "1"}, True),
    ("a handbrake with one axis (udev says nothing)", {"capabilities/abs": "1"}, {}, True),
    ("load cells on gas, brake and clutch", {"capabilities/abs": "700"}, {}, True),
    ("a wheel base without a rim: wheel, gas, brake", {"capabilities/abs": "703"}, {}, True),
    ("a handbrake with one button", {"capabilities/abs": "4", "capabilities/key": "100000000 0 0 0 0"}, {}, True),
    ("a handbrake with one gamepad button", {"capabilities/abs": "4", "capabilities/key": "1000000000000 0 0 0 0"}, {}, True),
    # left as they are
    ("a motion sensor by the driver's word (DualSense)", {"capabilities/abs": "3f", "properties": "40"}, {"ID_INPUT_ACCELEROMETER": "1"}, False),
    ("a controller, which udev knows", {"capabilities/abs": "3001b", "capabilities/key": BUTTONS}, {}, False),
    ("a volume knob", {"capabilities/abs": "100000000"}, {}, False),
    ("a touch surface", {"capabilities/abs": "260800000000003"}, {}, False),
    ("a pen", {"capabilities/abs": "1000003", "capabilities/key": "1c03 0 0 0 0 0"}, {"ID_INPUT_TABLET": "1"}, False),
    ("a keyboard with a wheel's axis", {"capabilities/abs": "1", "capabilities/key": "1000000000007 ff9f207ac14057ff febeffdfffefffff fffffffffffffffe"}, KEYBOARD, False),
    ("one key and an axis", {"capabilities/abs": "1", "capabilities/key": "40000000"}, {"ID_INPUT_KEY": "1"}, False),
    ("one mouse button and axes (a virtual PC's tablet)", {"capabilities/abs": "3", "capabilities/key": "10000 0 0 0 0"}, {"ID_INPUT_MOUSE": "1"}, False),
    ("a joystick button and a key", {"capabilities/abs": "1", "capabilities/key": "100000000 0 0 0 2"}, {}, False),
    ("two joystick buttons and no stick (udev decides)", {"capabilities/abs": "4", "capabilities/key": "300000000 0 0 0 0"}, {}, False),
    ("a pointer with axes", {"capabilities/abs": "1", "capabilities/rel": "3"}, {"ID_INPUT_MOUSE": "1"}, False),
    ("no axis at all", {"capabilities/abs": "0"}, {}, False),
    ("a laptop's motion sensor (not on USB)", {"capabilities/abs": "7", "id/bustype": "0018"}, {"ID_INPUT_ACCELEROMETER": "1"}, False),
])
def test_ki571_pedals_without_buttons_are_controllers_and_nothing_else_is(tmp_path, what, attrs, env, joystick):
    d = rules_root(tmp_path)
    if PEDALS.exists():
        shutil.copy(PEDALS, d / PEDALS.name)
    device = {"id/bustype": "0003", "properties": "0", "capabilities/rel": "0", "capabilities/key": "0", **attrs}
    for kernel in ("event20", "js0"):
        node = Node("input", kernel, {"ID_INPUT": "1", **env}, {}, [("input", "input20", device), ("hid", "0003:1A2B:3C60.0005", {}), usb("1a2b", "3c60")])
        given = apply_rules(d, node)[2]
        assert (node.env.get("ID_INPUT_JOYSTICK", ""), given) == (("1", True) if joystick else ("", False)), (what, kernel)
        assert not joystick or node.env.get("ID_INPUT_ACCELEROMETER", "") == ""


@linux
@pytest.mark.parametrize("before", ["0", "1"])
def test_ki571_what_was_said_of_a_device_before_stays(tmp_path, before):
    d = rules_root(tmp_path)
    shutil.copy(PEDALS, d / PEDALS.name)
    device = {"id/bustype": "0003", "properties": "0", "capabilities/rel": "0", "capabilities/key": "0", "capabilities/abs": "7"}
    node = Node("input", "event20", {"ID_INPUT_JOYSTICK": before, "ID_INPUT_ACCELEROMETER": "1"}, {}, [("input", "input20", device), usb("1a2b", "3c60")])
    apply_rules(d, node)
    assert (node.env["ID_INPUT_JOYSTICK"], node.env["ID_INPUT_ACCELEROMETER"]) == (before, "1")


@linux
def test_ki570_ki571_udev_check_knows_both_files_as_they_stand_and_stops_wider_ones(tmp_path):
    def found(rule, hwdb):
        root = image_root(tmp_path / str(len(list(tmp_path.iterdir()))), **{PEDALS.name: rule, "70-uaccess.rules": SYSTEMD_70})
        (root / "usr/lib/udev/hwdb.d").mkdir(parents=True)
        (root / "usr/lib/udev/hwdb.d" / CONTROLLERS_HWDB.name).write_text(hwdb)
        return uc.check(root)
    rule, hwdb = PEDALS.read_text(), CONTROLLERS_HWDB.read_text()
    assert found(rule, hwdb) == []
    for wider in (rule.replace('ATTRS{capabilities/key}=="0|', 'ATTRS{capabilities/key}=="?*|'), re.sub(r'ATTRS\{capabilities/key\}=="[^"]*", ', "", rule),
                  rule.replace("[1248]00000000 0 0 0 0", "[1248]00000000 0 0 0 *"), rule.replace("[1248]00000000 0 0 0 0", "[1248]0000000 0 0 0 0")):
        assert wider != rule
        out = found(wider, hwdb)
        assert any(f.startswith(f"usr/lib/udev/rules.d/{PEDALS.name}:") and "changes a property that 72-tgos-input-access.rules reads" in f for f in out), out
        assert any(f.startswith("usr/lib/udev/rules.d/70-uaccess.rules:") and "gives away /dev/input/event*" in f for f in out), out       # every input node could be one
    for wider in (hwdb.replace("p0B22*k*,130,131,*ra0,1,*", "p0B22*"), hwdb.replace("p0B22*", "p*"), hwdb.replace("b0005v045Ep0B22", "b*")):
        assert wider != hwdb
        assert any(CONTROLLERS_HWDB.name in f and "the hardware database changes a property" in f for f in found(rule, wider))


# --- 7. security keys and tablets (KI-556, KI-557, D-474) ------------------------------------------------------------------------------------------------------------------
# The base's 69-yubikey.rules as it is, and what 60-fido-id.rules and 70-uaccess.rules make of it (45.20261221). fido_id gives ID_SECURITY_TOKEN to every hidraw node whose
# descriptor has a FIDO collection, whoever made the device; a smart-card interface (class 0b) gives the USB node.
SECURITY_KEYS = {"69-yubikey.rules": 'ACTION!="add|change", GOTO="yubico_end"\nATTRS{idVendor}=="1050", ATTRS{idProduct}=="0010|0110|0111|0114|0116|0401|0403|0405|0407|0410", \\\n'
                                     '    ENV{ID_SECURITY_TOKEN}="1"\nLABEL="yubico_end"\n',
                 "60-fido-id.rules": 'SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ENV{ID_USB_INTERFACES}=="*:0b????:*", ENV{ID_SMARTCARD_READER}="1"\n',
                 "70-uaccess.rules": SYSTEMD_70 + 'ENV{ID_SMARTCARD_READER}=="?*", TAG+="uaccess"\nENV{ID_SECURITY_TOKEN}=="?*", TAG+="uaccess"\n'}
KEYS_AND_FIDO = BOOT_KEYBOARD + bytes.fromhex("06 D0 F1 09 01 A1 01 09 20 15 00 26 FF 00 75 08 95 40 81 02 09 21 15 00 26 FF 00 75 08 95 40 91 02 C0")


def usb_node(vendor, product, interfaces, parents=(("usb", "usb1", {"idVendor": "1d6b", "idProduct": "0002"}),)):
    return Node("usb", "1-1", {"DEVTYPE": "usb_device", "ID_USB_INTERFACES": interfaces}, {"idVendor": vendor, "idProduct": product}, parents)


def last_event(d, make, *events):
    """The same device through several events: each starts with the device's own properties, and with what the one before left."""
    left = {}
    for event in events:
        node = make()
        node.db = left
        result, left = apply_rules(d, node, event), node.env
    return result


@linux
@pytest.mark.parametrize("product, interfaces", [("0407", ":030101:030000:0b0000:"), ("0403", ":030101:030000:"), ("0010", ":030101:")])
def test_a_yubikey_keeps_the_nodes_for_challenge_response_and_not_its_event_node(tmp_path, product, interfaces):
    """KeePassXC and ykchalresp use the USB node, ykman the hidraw node of the interface that also types."""
    d = rules_root(tmp_path, **SECURITY_KEYS)
    name = f"0003:1050:{product}.0001"
    parents = [("usb", "1-1:1.0", {}), usb("1050", product)]
    for action in ("add", "change"):
        assert apply_rules(d, usb_node("1050", product, interfaces), action)[2] is True
        assert apply_rules(d, Node("hidraw", "hidraw0", {}, {}, [("hid", name, {}), *parents], hid_node(tmp_path / action, name, BOOT_KEYBOARD)), action)[2] is True
        assert apply_rules(d, Node("input", "event5", KEYBOARD, {}, [("hid", name, {}), *parents]), action)[1:] == ({"uaccess"}, False)
    # The kernel's last event for a new device: the base's line for YubiKeys passes it over. logind asks for the tag that it left when another account comes to the screen, and
    # without one the USB node stays open to the account before.
    current, _, given = last_event(d, lambda: usb_node("1050", product, interfaces), "add", "bind")
    assert "uaccess" in current and given is True


@linux
@pytest.mark.parametrize("node, events", [
    (lambda: usb_node("1050", "0499", ":030101:030000:"), ("add", "bind")),                                          # Yubico's, and not in the base's list
    *((lambda i=i: usb_node("1a2b", "3d00", i, [("usb", "1-1", {"idVendor": "1050", "idProduct": "0407"})]), ("add", "bind")) for i in (":030101:", ":030000:")),    # on a hub with a YubiKey's numbers
    (lambda: usb_node("1a2b", "3c4d", ":030101:"), ("add", "bind")),                                                 # a keyboard that openrgb-udev-rules names
    (lambda: usb_node("1050", "0403", ":030101:030000:"), ("bind",)),                                                # nothing says that the base gave it: closed until it is plugged in again
])
def test_control_the_last_event_gives_no_usb_node_that_the_base_did_not_give(tmp_path, node, events):
    current, _, given = last_event(rules_root(tmp_path, **SECURITY_KEYS), node, *events)
    assert current & {"uaccess", "xaccess-debug-appliance"} == set() and given is False


@linux
@pytest.mark.parametrize("product, file, line", [*(("0403", file, 'SUBSYSTEM=="usb", ATTR{idVendor}=="1050", TAG-="uaccess"\n') for file in ("71-close.rules", "72-zz-close.rules")),
                                                 ("0403", "71-close.rules", 'ACTION=="add|change", SUBSYSTEM=="usb", ATTR{idVendor}=="1050", TAG-="uaccess"\n'),
                                                 *(("0499", file, 'SUBSYSTEM=="usb", ATTR{idProduct}=="0499", ENV{ID_SECURITY_TOKEN}="1"\n') for file in ("71-token.rules", "99-token.rules"))])
def test_control_a_rule_of_the_administrators_decides_about_a_yubikey_too(tmp_path, product, file, line):
    """One that takes the right away, and one that calls another device a security key where 70-uaccess.rules no longer asks."""
    d = rules_root(tmp_path, **SECURITY_KEYS | {file: line})
    current, _, given = last_event(d, lambda: usb_node("1050", product, ":030101:030000:"), "add", "bind")
    assert "uaccess" not in current and given is False


@linux
def test_control_of_a_yubikeys_hid_nodes_only_hidraw_over_usb_stays(tmp_path):
    d, old = rules_root(tmp_path / "new", **SECURITY_KEYS), rules_root(tmp_path / "old", with_tgos=False, **SECURITY_KEYS)
    intf = tmp_path / "sys/devices/usb1/1-1/1-1:1.0"
    hid_device(intf, "0003:1050:0407.0001", BOOT_KEYBOARD)
    dev = intf / "usbmisc/hiddev0"
    dev.mkdir(parents=True)
    (dev / "device").symlink_to("../..")
    bluetooth = "0005:1050:0407.0002"
    for node in (Node("usbmisc", "hiddev0", {}, {}, [("usb", "1-1:1.0", {}), usb("1050", "0407")], dev),
                 Node("hidraw", "hidraw0", {"ID_SECURITY_TOKEN": "1"}, {}, [("hid", bluetooth, {})], hid_node(tmp_path, bluetooth, KEYS_AND_FIDO))):
        assert apply_rules(old, node)[2] is True and apply_rules(d, node)[2] is False


@linux
@pytest.mark.parametrize("parents", [[("usb", "usb1", {})], [("usb", "1-1", {"idVendor": "1050", "idProduct": "0407"})]])
def test_control_a_keyboard_that_calls_itself_a_security_key_gets_nothing(tmp_path, parents):
    """Also with a smart-card reader in it, and on a hub with a YubiKey's numbers."""
    d, old = rules_root(tmp_path / "new", **SECURITY_KEYS), rules_root(tmp_path / "old", with_tgos=False, **SECURITY_KEYS)
    name, own = "0003:1A2B:0407.0001", ("usb", "1-1.2", {"idVendor": "1a2b", "idProduct": "0407"})                    # (a YubiKey's product number, and not its maker's)
    raw = Node("hidraw", "hidraw0", {"ID_SECURITY_TOKEN": "1"}, {}, [("hid", name, {}), ("usb", "1-1.2:1.0", {}), own, *parents], hid_node(tmp_path, name, KEYS_AND_FIDO))
    for node in (usb_node("1a2b", "0407", ":030101:0b0000:", parents), raw):
        assert apply_rules(old, node)[2] is True and apply_rules(d, node)[2] is False


# The two lines of Bazzite's recipe that name the file, and the lines that OpenTabletDriver 0.6.7's generate-rules.sh writes for a tablet (here the Huion H640P)
RECIPE = r"""opentabletdriver ACTION="":
    #!/usr/bin/bash
    install_opentabletdriver() {
        mkdir -p /tmp/OpenTabletDriver && \
        sudo cp /tmp/OpenTabletDriver/etc/udev/rules.d/70-opentabletdriver.rules /etc/udev/rules.d/71-opentabletdriver.rules && \
        rm -rf /tmp/OpenTabletDriver
    }
    uninstall_opentabletdriver() {
        echo "Uninstalling OpenTabletDriver..."
        sudo rm /etc/udev/rules.d/71-opentabletdriver.rules && \
        echo "Removed"
    }
    {{ ACTION }}_opentabletdriver
"""
TABLET = "".join(f'{which}, ATTRS{{idVendor}}=="256c", ATTRS{{idProduct}}=="006e", TAG+="uaccess", TAG+="udev-acl"\n' for which in ('KERNEL=="hidraw*"', 'SUBSYSTEM=="usb"'))
needs_just = pytest.mark.skipif(shutil.which("just") is None, reason="just is not installed (pip install rust-just)")


def tablet_step(recipe: Path):
    """The step of build.sh that changes the recipe."""
    step = re.search(r"^tablets=.*\n(?:.*\n)*?  \{ echo .*\n", (BUILD / "build.sh").read_text(), re.M)[0]
    return subprocess.run(["bash", "-euo", "pipefail", "-c", re.sub(r"^tablets=.*", f"tablets={shlex.quote(str(recipe))}", step)], capture_output=True, text=True)


@linux
@needs_just
def test_opentabletdrivers_rules_come_after_the_file_that_takes_the_usb_node(tmp_path):
    recipe, d = tmp_path / "82-bazzite-apps.just", rules_root(tmp_path)
    recipe.write_text(RECIPE)

    def run(what):
        (tmp_path / "release/etc/udev/rules.d").mkdir(parents=True, exist_ok=True)
        (tmp_path / "release/etc/udev/rules.d/70-opentabletdriver.rules").write_text(TABLET)
        here = tmp_path / "here.just"
        here.write_text(recipe.read_text().replace(" /etc/", f" {tmp_path}/root/etc/").replace("/tmp/OpenTabletDriver", f"{tmp_path}/release").replace("sudo ", ""))
        r = subprocess.run(["just", "--justfile", here, "opentabletdriver", what], capture_output=True, text=True, timeout=60)
        assert r.returncode == 0, r.stderr
        return sorted(f.name for f in etc.iterdir())
    etc = tmp_path / "root/etc/udev/rules.d"
    etc.mkdir(parents=True)
    tablet, keyboard = usb_node("256c", "006e", ":030000:030102:"), usb_node("1a2b", "3c4d", ":030101:")
    assert run("install") == ["71-opentabletdriver.rules"] and apply_rules(d, tablet)[2] is False                     # Bazzite's own recipe
    r = tablet_step(recipe)
    assert r.returncode == 0, r.stderr
    assert run("uninstall") == []                                                                                     # straight from the old file
    (etc / "71-opentabletdriver.rules").write_text(TABLET)
    assert run("install") == ["72-zz-opentabletdriver.rules"] and apply_rules(d, tablet)[2] is True                   # the old file goes
    assert apply_rules(d, keyboard)[2] is False
    assert run("uninstall") == [] and apply_rules(d, tablet)[2] is False
    once = recipe.read_text()
    assert tablet_step(recipe).returncode == 0 and recipe.read_text() == once                                       # (an image that is built on a build of TGOS)


@linux
@needs_just
@pytest.mark.parametrize("old, new", [("71-", "75-"), ("sudo rm", "sudo unlink"), ("sudo cp", "sudo install -m 644"), ("/70-open", "/70-Open"), ("opentabletdriver ACTION", "tablets ACTION"),
                                      ('echo "Removed"', "sudo rm -f /etc/udev/rules.d/70-uinput.rules"), ('echo "Removed"', "cd /etc/udev/rules.d && sudo mv 72-zz-opentabletdriver.rules 71-otd.rules"),
                                      ("{{ ACTION }}", "{{ ACTION")])
def test_the_build_stops_at_another_recipe_for_opentabletdriver(tmp_path, old, new):
    assert old in RECIPE
    (recipe := tmp_path / "82-bazzite-apps.just").write_text(RECIPE.replace(old, new))
    r = tablet_step(recipe)
    assert r.returncode == 1 and "KI-557" in r.stderr, r.stderr
