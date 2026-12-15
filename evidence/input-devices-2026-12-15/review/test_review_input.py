"""Reviewer's tests for branch local/fix-input (b0cfa60), KI-107/KI-108. Each test FAILS on the branch; the failure is the finding.
(Copied into the TGOS repository from the independent review of E-154; only the paths were changed: the worktree's root and the folder of the kernel source.)

Run from the repository's root (the tests reuse the branch's own udev model and helper):
  TGOS_REVIEW_SRC=<folder with the kernel file below> PYTHONPATH=src:tests python3 -m pytest -q -p no:cacheprovider evidence/input-devices-2026-12-15/review/test_review_input.py

Inputs (data only, never executed):
  * $TGOS_REVIEW_SRC/drivers_hid_hid-logitech-dj.c   Linux master, raw.githubusercontent.com/torvalds/linux/master/drivers/hid/hid-logitech-dj.c (sha256 9f972112...)
  * G502_X_IF1 below: /sys/class/hidraw/hidraw2/device/report_descriptor of a Logitech G502 X (046d:c099), interface 1, published in
    gist.github.com/patte/34f0d73f30aa0d2f78d67c594f464259 (lsusb there: interface 0 = 03/01/02 boot mouse, interface 1 = 03/00/00, 151 bytes).
"""
from __future__ import annotations

import base64
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import test_input_access as t                                   # the branch's own model of udev 262 and its helper

SRC = Path(os.environ.get("TGOS_REVIEW_SRC", Path(__file__).parent / "src"))
G502_X_IF1 = base64.b64decode(
    "BQEJBqEBhQEFBxngKecVACUBdQGVCIECgQOVBnUIFQAm/wAZACr/AIEAwAUMCQGhAYUDdRCVAhUB"
    "JowCGQEqjAKBAMAFAQmAoQGFBHUClQEVASUDCYIJgQmDgWB1BoEDwAYA/wkBoQGFEHUIlQYVACb/"
    "AAkBgQAJAZEAwAYA/wkCoQGFEXUIlRMVACb/AAkCgQAJApEAwA==")


def kernel_array(name: str) -> bytes:
    text = (SRC / "drivers_hid_hid-logitech-dj.c").read_text()
    body = re.search(r"static const char %s\[\] = \{(.*?)\};" % re.escape(name), text, re.S).group(1)
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)
    return bytes(int(x, 16) for x in re.findall(r"0x([0-9A-Fa-f]{2})", body))


def hidraw_node(tmp_path: Path, hid_name: str, descriptor: bytes) -> Path:
    d = tmp_path / "sys/devices/x" / hid_name
    d.mkdir(parents=True)
    (d / "report_descriptor").write_bytes(descriptor)
    node = d / "hidraw/hidraw0"
    node.mkdir(parents=True)
    (node / "device").symlink_to("../..")
    return node


# --- RI-1: a Valve controller over Bluetooth: one HID device with lizard-mode keyboard + mouse + Valve's vendor reports ------------------------------------------------------
# SDL_hidapi_steam.c (main) reads the BLE Steam Controller from that single hidraw node ("We may get keyboard/mouse input events until controller stops sending them") and
# accepts any interface when device->is_bluetooth. steam-devices' 60-steam-input.rules gives it: KERNEL=="hidraw*", KERNELS=="*28DE:*", MODE="0660", TAG+="uaccess".
STEAM_BT = 'KERNEL=="hidraw*", KERNELS=="*28DE:*", MODE="0660", TAG+="uaccess"\n'


def test_ri1_a_valve_controller_over_bluetooth_keeps_its_hidraw_node(tmp_path):
    descriptor = t.BOOT_KEYBOARD + t.BOOT_MOUSE + t.VENDOR                     # stand-in for lizard mode's keyboard and mouse plus the controller's vendor reports
    path = hidraw_node(tmp_path, "0005:28DE:1106.0001", descriptor)
    node = t.Node("hidraw", "hidraw0", {}, {}, [("hid", "0005:28DE:1106.0001", {}), ("bluetooth", "hci0:1", {})], path)
    old = t.rules_root(tmp_path / "old", with_tgos=False, **{"60-steam-input.rules": t.STEAM + STEAM_BT})
    assert t.apply_rules(old, node)[2] is True                                  # Steam had it before
    new = t.rules_root(tmp_path / "new", **{"60-steam-input.rules": t.STEAM + STEAM_BT})
    assert t.apply_rules(new, node)[2] is True, "Steam/SDL lose a Valve controller over Bluetooth: its only hidraw node declares lizard mode's keyboard"


# --- RI-2: Logitech G mice: the HID++ interface that OpenRGB and Solaar use also declares a keyboard collection ---------------------------------------------------------------
def test_ri2_a_wired_logitech_g_mouse_keeps_its_hidpp_interface(tmp_path):
    """OpenRGB 74cbdcc: REGISTER_HID_DETECTOR_IPU(... LOGITECH_G502_HERO_PID, 1, 0xFF00, 2) and the same (interface 1, page FF00) for G403/G703/G903 wired: the HID++
    collection lives on interface 1, beside a Keyboard collection (report 1), as the G502 X's real descriptor shows."""
    assert t.hk.declares_keyboard(G502_X_IF1) is True                           # what the branch's helper says
    path = hidraw_node(tmp_path, "0003:046D:C099.0002", G502_X_IF1)
    node = t.Node("hidraw", "hidraw0", {}, {}, [("hid", "0003:046D:C099.0002", {}), ("usb", "1-1:1.1", {}), t.usb("046d", "c099")], path)
    assert t.apply_rules(t.rules_root(tmp_path / "old", with_tgos=False), node)[2] is True
    assert t.apply_rules(t.rules_root(tmp_path / "new"), node)[2] is True, "OpenRGB/Solaar lose the mouse's HID++ (lighting, DPI) interface"


def test_ri2_a_lightspeed_mouse_keeps_its_hidraw_node(tmp_path):
    """hid-logitech-dj.c: a mouse of type "eQUAD Lightspeed 1/1.1/1.2" or "eQUAD step 4 Gaming" gets reports_supported |= STD_KEYBOARD, so the child HID device that the
    kernel builds (logi_dj_ll_parse) starts with kbd_descriptor; OpenRGB's DetectLogitechWireless opens that child's hidraw (virtual PIDs 0x407F etc., page FF00)."""
    child = kernel_array("kbd_descriptor") + kernel_array("mse_high_res_descriptor") + kernel_array("hidpp_descriptor")
    path = hidraw_node(tmp_path, "0003:046D:407F.0004", child)
    parents = [("hid", "0003:046D:407F.0004", {}), ("hid", "0003:046D:C539.0003", {}), ("usb", "1-1:1.2", {}), t.usb("046d", "c539")]
    node = t.Node("hidraw", "hidraw0", {}, {}, parents, path)
    assert t.apply_rules(t.rules_root(tmp_path / "new"), node)[2] is True, "OpenRGB loses every Lightspeed G mouse"


# --- RI-3: udev-check passes a rule that gives a keyboard's USB node back --------------------------------------------------------------------------------------------------
USB_BACK = 'SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ATTRS{idVendor}=="1a2b", TAG+="uaccess"\n'


def test_ri3_udev_check_stops_a_rule_that_gives_a_keyboards_usb_node_back(tmp_path):
    keyboard_usb = t.Node("usb", "1-1", {"DEVTYPE": "usb_device", "ID_USB_INTERFACES": ":030101:030000:"}, {"idVendor": "1a2b", "idProduct": "3c4d"}, [("usb", "usb1", {})])
    assert t.apply_rules(t.rules_root(tmp_path / "m", **{"72-zz-usb.rules": USB_BACK}), keyboard_usb)[2] is True   # the access is back (usbfs: detach usbhid, read keys)
    found = t.uc.check(t.image_root(tmp_path / "c", **{"72-zz-usb.rules": USB_BACK}))
    assert any("72-zz-usb.rules" in f for f in found), found


# --- RI-4: udev-check passes a rule before the file that makes a keyboard a "joystick" for udev --------------------------------------------------------------------------------
JOY = 'SUBSYSTEM=="input", ATTRS{idVendor}=="1a2b", ENV{ID_INPUT_JOYSTICK}="1"\n'


def test_ri4_udev_check_stops_a_rule_that_calls_a_keyboard_a_joystick(tmp_path):
    kbd = t.Node("input", "event5", dict(t.KEYBOARD), {}, t.RGB_KEYBOARD)
    assert t.apply_rules(t.rules_root(tmp_path / "m", **{"71-joy.rules": JOY}), kbd)[2] is True                     # the keyboard's event node is given again
    found = t.uc.check(t.image_root(tmp_path / "c", **{"71-joy.rules": JOY}))
    assert any("71-joy.rules" in f for f in found), found


# --- RI-5: pointer nodes that are not ID_INPUT_MOUSE keep the access (touchpad, tablet, touchscreen) ---------------------------------------------------------------------------
# OpenRGB 74cbdcc names the DualSense (SonyGamepadControllerDetect.cpp: REGISTER_HID_DETECTOR("Sony DualSense", ..., 0x054C, 0x0CE6)), so its rule tags every node below
# the controller's USB device. hid-playstation's touchpad node is a touchpad for input_id (ID_INPUT_TOUCHPAD=1, no ID_INPUT_MOUSE/KEY/JOYSTICK), and libinput drives the
# desktop's pointer with it unless ds-inhibit stops it. Any program of the person can then write pointer motion and clicks into it.
OPENRGB_DS = 'SUBSYSTEMS=="usb|hidraw", ATTRS{idVendor}=="054c", ATTRS{idProduct}=="0ce6", TAG+="uaccess", TAG+="Sony_DualSense"\n'


def test_ri5_a_touchpad_node_under_a_tagged_device_loses_the_access(tmp_path):
    touchpad = t.Node("input", "event20", {"ID_INPUT": "1", "ID_INPUT_TOUCHPAD": "1"}, {},
                      [("input", "input20", {}), ("hid", "0003:054C:0CE6.0005", {}), ("usb", "1-4:1.3", {}), t.usb("054c", "0ce6")])
    d = t.rules_root(tmp_path, **{"60-openrgb.rules": t.OPENRGB + OPENRGB_DS})
    assert t.apply_rules(d, touchpad)[2] is False, "the DualSense touchpad (a pointer for libinput) stays writable by every program of the person"
