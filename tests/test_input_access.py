"""KI-107 and KI-108 (E-154, D-075, D-076): the person at the screen gets no keyboard and no mouse node of their own, and only root and wheel may call input-remapper's service.

Part 1 tests tgos-hid-keyboard, which reads a HID report descriptor. Part 2 runs the rules through a small model of udev: the base's kinds of rules (openrgb-udev-rules, Solaar,
Valve, systemd's 70-uaccess.rules), TGOS's 72-tgos-input-access.rules and systemd's 73-seat-late.rules, for made-up devices whose properties are those that input_id and
usb_id give (seen with the real udevadm: evidence/input-devices-2026-12-15). The model follows systemd 261 and newer (the base has 262.2): TAG== asks the current tags, TAG-=
takes a tag from the current tags only, and the uaccess helper asks every tag that the node ever had. Part 3 tests the build's checks, part 4 the bus policy.
"""
from __future__ import annotations

import os
import re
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
            parent_keys = [t for t in tokens if t[0] in ("SUBSYSTEMS", "KERNELS", "ATTRS")]
            for key, attr, op, nocase, value in tokens:
                if op not in ("==", "!=") and key not in ("PROGRAM",):
                    continue
                if key == "PROGRAM":
                    cmd = value.replace("%S%p", str(node.syspath))
                    assert cmd.split()[0] == HELPER_PATH, cmd                                        # the only program of these rules
                    programs is not None and programs.append(cmd)
                    r = subprocess.run([sys.executable, "-I", str(HELPER), *cmd.split()[1:]], capture_output=True, text=True, timeout=60)
                    hit, result = r.returncode == 0, r.stdout.strip()
                elif key in ("SUBSYSTEMS", "KERNELS", "ATTRS"):
                    continue                                                                          # (below: all on one parent)
                else:
                    values = {"ACTION": [action], "SUBSYSTEM": [node.subsystem], "KERNEL": [node.kernel], "ENV": [node.env.get(attr, "")], "TAG": sorted(current),
                              "RESULT": [result or ""], "ATTR": [node.attrs[attr]] if attr in node.attrs else None}[key]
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
                ok = any(all(any(uc.fnmatch(p, {"SUBSYSTEMS": s, "KERNELS": k}.get(key, a.get(attr, "\0")), nocase) for p in value.split("|")) == (op == "==")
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
    ("the USB node of a device with no boot interface (KI-107: kept)", Node("usb", "1-1", {"DEVTYPE": "usb_device", "ID_USB_INTERFACES": ":030000:"},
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
    ("hidraw6", [BOOT_MOUSE], True),                          # mouse reports carry no keystrokes; OpenRGB drives many mice there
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
    vendor interface stays, although its reports carry the keystrokes of the keyboards paired with it (KI-107, residual)."""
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
    """Ordered after 73-seat-late.rules, or with the property's name misspelt, the rule takes nothing away (planted faults of E-154)."""
    node = Node("input", "event5", KEYBOARD, {}, RGB_KEYBOARD)
    late = rules_root(tmp_path / "late", with_tgos=False)
    shutil.copy(RULE, late / "74-tgos-input-access.rules")
    assert apply_rules(late, node)[2] is True
    assert RULE.name < "73-seat-late.rules" and RULE.name > "70-uaccess.rules" and RULE.name > "60-openrgb.rules" and RULE.name > "42-logitech-unify-permissions.rules"
    text = RULE.read_text()
    for prop in ("ID_INPUT_KEY", "ID_INPUT_KEYBOARD", "ID_INPUT_MOUSE"):
        assert f'ENV{{{prop}}}=="1", TAG-="uaccess"' in text
    assert 'ATTR{idVendor}!="28de"' in text and text.count('ENV{ID_INPUT_JOYSTICK}!="1"') == 3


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
    r = subprocess.run(["udevadm", "verify", "--resolve-names=never", str(RULE)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr


# --- 3. the build's checks -----------------------------------------------------------------------------------------------------------------------------------------------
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


def test_dbus_check_passes_tgos_policy_and_refuses_input_remappers_own(tmp_path):
    assert dc.check(bus_root(tmp_path / "tgos")) == []
    found = dc.check(bus_root(tmp_path / "upstream", UPSTREAM))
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
    ('<policy context="mandatory"><deny send_destination="inputremapper.Control"/></policy>', "root may not call stop_injecting"),
    ('<policy group="wheel"><deny send_destination="inputremapper.Control" send_member="set_config_dir"/></policy>', "a member of wheel may not call set_config_dir"),
    ('<policy context="mandatory"><deny own="*"/></policy>', "root may not own inputremapper.Control"),
    ('<policy context="other"/>', "cannot read the bus's configuration"),
])
def test_dbus_check_reads_every_file_of_the_bus(tmp_path, etc, finding):
    found = dc.check(bus_root(tmp_path, None, **{"zz-local": etc}))
    assert any(f.startswith(finding) for f in found), found


@pytest.mark.parametrize("etc", [
    '<policy context="default"><allow send_destination="org.freedesktop.other" send_interface="inputremapper.Control"/></policy>',     # another destination
    '<policy context="default"><allow send_destination="inputremapper.Control" send_type="signal"/></policy>',                        # signals only
    '<policy context="default"><allow send_destination="inputremapper.Control" send_requested_reply="true"/></policy>',               # replies only
    '<policy group="wheel"><allow own="org.freedesktop.other"/></policy>',
    '<policy context="default"><allow receive_sender="inputremapper.Control"/></policy>',
])
def test_dbus_check_lets_other_rules_be(tmp_path, etc):
    assert dc.check(bus_root(tmp_path, None, **{"zz-local": etc})) == []


def test_dbus_check_needs_the_whole_configuration(tmp_path):
    root = bus_root(tmp_path)
    (root / "etc/dbus-1/system.d").mkdir(parents=True)
    (root / "etc/dbus-1/system.d/broken.conf").write_text("<busconfig><policy")
    assert dc.check(root)[0].startswith("cannot read the bus's configuration: /etc/dbus-1/system.d/broken.conf")
    (root / "usr/share/dbus-1/system.conf").unlink()
    assert dc.check(root) == ["cannot read the bus's configuration: /usr/share/dbus-1/system.conf is missing"]
