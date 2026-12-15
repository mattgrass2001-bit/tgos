#!/usr/bin/python3 -I
"""Plant one fault at a time in a copy of the worktree and run the tests of KI-107 and KI-108 on it (E-154). A fault counts as caught when at least one test fails.
The faults after "b0cfa60 code" were added with the fixes for the independent review (RI-1 to RI-5, the Keypad usage that the review saw missed). Two older faults
("helper always says none", "helper says none for a truncated descriptor") were rewritten for the helper's new main() and declares(); they plant the same fault.

Usage:  planted-faults.py REPO [PYTHON]
  REPO    the TGOS worktree with the fix (it is copied; nothing in it changes)
  PYTHON  the Python with pytest (default: this one)
"""
import concurrent.futures
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

RULE = "image/files/usr/lib/udev/rules.d/72-tgos-input-access.rules"
HELPER = "image/files/usr/libexec/tgos/tgos-hid-keyboard"
POLICY = "image/files/usr/share/dbus-1/system.d/inputremapper.Control.conf"
UDEV_CHECK, DBUS_CHECK, BUILD = "image/build/udev-check.py", "image/build/dbus-check.py", "image/build/build.sh"
TESTS = ["tests/test_input_access.py", "tests/test_base_checks.py", "tests/test_gpu_runtime_pm.py"]
UPSTREAM_POLICY = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-BUS Bus Configuration 1.0//EN"
"http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd">
<busconfig>
  <policy context="default">
    <allow own="inputremapper.Control"/>
    <allow send_destination="inputremapper.Control"/>
  </policy>
</busconfig>
"""


def edit(path, old, new, count=1):
    def apply(root: Path):
        f = root / path
        text = f.read_text()
        assert text.count(old) >= count, (path, old)
        f.write_text(text.replace(old, new))
    return apply


def old_code(root: Path):
    """The code before the fix: no rule, input-remapper's own policy file, and udev-check.py and build.sh of dev 5ad8a12. The helper and dbus-check.py stay: the tests load them."""
    (root / RULE).unlink()
    (root / POLICY).write_text(UPSTREAM_POLICY)
    for f in (UDEV_CHECK, BUILD):
        (root / f).write_text(subprocess.run(["git", "-C", str(REPO), "show", f"5ad8a12:{f}"], capture_output=True, text=True, check=True).stdout)


def b0cfa60_code(root: Path):
    """The code of b0cfa60, before the fixes for the review: its rule, helper and udev-check.py."""
    for f in (RULE, HELPER, UDEV_CHECK):
        (root / f).write_text(subprocess.run(["git", "-C", str(REPO), "show", f"b0cfa60:{f}"], capture_output=True, text=True, check=True).stdout)


def drop_line(prop):
    return edit(RULE, f'SUBSYSTEM=="input", KERNEL=="event*|mouse*", ENV{{ID_INPUT_JOYSTICK}}!="1", ENV{{{prop}}}=="1", TAG-="uaccess", TAG-="xaccess-debug-appliance"\n', "")


def fail_open(root: Path):
    f = root / RULE
    text = f.read_text()
    lines = [line for line in text.splitlines() if not line.startswith("#") and ("tgos-hid-keyboard" in line or line.startswith('SUBSYSTEM=="hidraw|usbmisc"'))]
    assert len(lines) == 3
    text = text.replace(lines[2] + "\n", "")
    for line in lines[:2]:
        text = text.replace(line, re.sub(r'RESULT=="[^"]*", GOTO="tgos_input_access_end"', 'RESULT=="keyboard", TAG-="uaccess"', line))
    f.write_text(text)


def rename(root: Path):
    (root / RULE).rename(root / RULE.replace("72-", "74-"))


FAULTS = {
    "old code (dev 5ad8a12)": old_code,
    "the rule ordered after 73-seat-late.rules (74-)": rename,
    "wrong property: ID_INPUT_KEYBOARDS": edit(RULE, 'ENV{ID_INPUT_KEYBOARD}=="1"', 'ENV{ID_INPUT_KEYBOARDS}=="1"'),
    "no exception for game controllers": edit(RULE, 'ENV{ID_INPUT_JOYSTICK}!="1", ', "", 3),
    "TAG+= instead of TAG-=": edit(RULE, 'TAG-="uaccess"', 'TAG+="uaccess"', 5),
    "mouse nodes left out (KERNEL==\"event*\")": edit(RULE, 'KERNEL=="event*|mouse*"', 'KERNEL=="event*"', 3),
    "no USB line": edit(RULE, 'SUBSYSTEM=="usb", ENV{DEVTYPE}=="usb_device", ENV{ID_USB_INTERFACES}=="*:030101:*|*:030102:*", ATTR{idVendor}!="28de", TAG-="uaccess"', ""),
    "no exception for Valve": edit(RULE, ', ATTR{idVendor}!="28de"', ""),
    "helper runs for untagged nodes too": edit(RULE, 'TAG!="uaccess|xaccess-debug-appliance", GOTO="tgos_input_access_end"\n', ""),
    "the rule leaves systemd's xaccess-debug-appliance": edit(RULE, ', TAG-="xaccess-debug-appliance"', "", 5),
    "the rule skips a node that has only xaccess-debug-appliance": edit(RULE, 'TAG!="uaccess|xaccess-debug-appliance"', 'TAG!="uaccess"'),
    "hidraw and hiddev nodes taken only when the helper says keyboard (open when it fails)": fail_open,
    "helper always says none": edit(HELPER, "if not any(keyboard for keyboard, _ in found):", "if True:"),
    "helper ignores the page in force at the main item": edit(HELPER, "{at_usage, page}", "{at_usage}"),
    "helper ignores Output and Feature items": edit(HELPER, "(MAIN_INPUT, MAIN_OUTPUT, MAIN_FEATURE)", "(MAIN_INPUT,)"),
    "helper reads the first HID device of a hiddev node only": edit(HELPER, "if HID_DEVICE.fullmatch(d.name))", "if HID_DEVICE.fullmatch(d.name))[:1]"),
    "helper says none for a truncated descriptor": edit(HELPER, 'raise Unreadable(f"item at {i} runs past the end")', "return False, False"),
    "udev-check without the rule's checks": edit(UDEV_CHECK, "    out.update(undoes_taker(root, all_rules, hwdb, wide))\n", ""),
    "udev-check lets the helper start before the rule": edit(UDEV_CHECK, "(f.name < TAKER or not any(", "(not any("),
    "udev-check misses xaccess tags": edit(UDEV_CHECK, 're.fullmatch(r"xaccess-.*", v)', 'v == "xaccess"'),
    "udev-check accepts every xaccess tag before the rule": edit(UDEV_CHECK, "(f.name < TAKER and v in taken)", "(f.name < TAKER)"),
    "udev-check accepts the rule's xaccess tag after the rule too": edit(UDEV_CHECK, "(f.name < TAKER and v in taken)", "(v in taken)"),
    "build accepts udev 255": edit(BUILD, "-ge 261 ]", "-ge 255 ]"),
    "build does not run dbus-check": edit(BUILD, 'python3 "$CTX/image/build/dbus-check.py"\n', ""),
    "bus: default context allows calls again": edit(POLICY, '<deny send_destination="inputremapper.Control"/>', '<allow send_destination="inputremapper.Control"/>'),
    "bus: everybody instead of wheel": edit(POLICY, '<policy group="wheel">', '<policy context="default">'),
    "bus: wheel may own the name": edit(POLICY, '<policy group="wheel">\n', '<policy group="wheel">\n    <allow own="inputremapper.Control"/>\n'),
    "bus: no rule for wheel (the GUI would break)": edit(POLICY, '<allow send_destination="inputremapper.Control"/>\n  </policy>\n</busconfig>', "</policy>\n</busconfig>"),
    "dbus-check ignores the console": edit(DBUS_CHECK, '           Caller("a user at the console", ["tgos-check-user", "60001"], ["tgos-check-user", "60001"], console=True)]',
                                           "           ]"),
    "dbus-check ignores the mandatory context": edit(DBUS_CHECK, 'out += [r for attrs, rules in pols if attrs.get("context") == "mandatory" for r in rules]', "pass"),
    "dbus-check ignores send_destination_prefix": edit(DBUS_CHECK, '"send_destination_prefix": lambda v, m: NAME == v or NAME.startswith(v + "."),',
                                                       '"send_destination_prefix": lambda v, m: False,'),
    # the fixes for the independent review
    "b0cfa60 code (before the review's fixes)": b0cfa60_code,
    "RI-1: the rule does not accept valve-controller": edit(RULE, 'RESULT=="none|valve-controller"', 'RESULT=="none"'),
    "RI-1: the Valve exception for every vendor": edit(HELPER, 'VALVE = re.compile(r"[0-9A-F]{4}:28DE:', 'VALVE = re.compile(r"[0-9A-F]{4}:[0-9A-F]{4}:'),
    "RI-1: the Valve exception without a vendor collection": edit(HELPER, "elif valve and len(found) == 1 and found[0][1]:", "elif valve:"),
    "RI-1: the Valve exception by any parent's name": edit(HELPER, 'VALVE.fullmatch((node / "device").resolve(strict=True).name)', 'VALVE.search(str(node))'),
    "RI-1: the vendor collection read loosely (either page)": edit(HELPER, "all(p in VENDOR_PAGES for p in pages)", "any(p in VENDOR_PAGES for p in pages)"),
    "RI-1: the Valve exception case-blind": edit(HELPER, 'VALVE.fullmatch((node / "device").resolve(strict=True).name)', 'VALVE.fullmatch((node / "device").resolve(strict=True).name.upper())'),
    "RI-3: USB nodes not among what udev-check guards": edit(UDEV_CHECK, '"/dev/input/mouse*", "/dev/bus/usb/*")', '"/dev/input/mouse*")'),
    "RI-3: a USB node's own attributes unknown to udev-check": edit(UDEV_CHECK, ' or "*" in dev.attrs', ""),
    "RI-4: udev-check does not look at what the rule reads": edit(UDEV_CHECK, "    out.update(changes_what_taker_reads(root, all_rules, hwdb, wide))\n", ""),
    "RI-4: udev-check skips the hardware database": edit(UDEV_CHECK, "    for f, n, matches, prop, value in hwdb_settings(root):", "    for f, n, matches, prop, value in []:"),
    "RI-4: udev-check accepts ID_INPUT_JOYSTICK=1": edit(UDEV_CHECK, 'return op == "+=" or value not in ("", "0")', 'return op == "+="'),
    "RI-4: udev-check accepts keys taken away": edit(UDEV_CHECK, 'return op == "+=" or value != "1"', 'return op == "+="'),
    "RI-4: udev-check does not follow imports": edit(UDEV_CHECK, 'or key == "IMPORT" and (', "or False and ("),
    "RI-4: udev-check also counts rules after the file": edit(UDEV_CHECK, "            if f.name >= TAKER:\n                continue\n", ""),
    "RI-4: udev-check skips ID_USB_INTERFACES": edit(UDEV_CHECK, '    return prop == "ID_USB_INTERFACES"', "    return False"),
    "RI-5: no line for touchpads": drop_line("ID_INPUT_TOUCHPAD"),
    "RI-5: no line for touchscreens": drop_line("ID_INPUT_TOUCHSCREEN"),
    "RI-5: no line for tablets": drop_line("ID_INPUT_TABLET"),
    "RI-5: no line for tablet pads": drop_line("ID_INPUT_TABLET_PAD"),
    "RI-5: no line for pointing sticks": drop_line("ID_INPUT_POINTINGSTICK"),
    "the Keypad usage not counted (missed in the review)": edit(HELPER, "KEYBOARD_USAGES = (0x06, 0x07)", "KEYBOARD_USAGES = (0x06,)"),
}
REPO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None


def run(name, fault, python):
    with tempfile.TemporaryDirectory(prefix="tgos-fault-") as tmp:
        root = Path(tmp) / "repo"
        shutil.copytree(REPO, root, ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"))
        fault(root)
        p = subprocess.run([python, "-m", "pytest", "-q", "-p", "no:cacheprovider", *TESTS], cwd=root, env=dict(os.environ, PYTHONPATH="src"),
                           capture_output=True, text=True, timeout=1800)
        failed = sorted(set(re.findall(r"^(?:FAILED|ERROR) (\S+)", p.stdout, re.M)), key=lambda t: (not t.startswith(TESTS[0]), t))       # this fix's own tests first
        last = (p.stdout.strip().splitlines() or ["(no output)"])[-1]
        return name, failed, last


def main():
    if REPO is None:
        print(__doc__, file=sys.stderr)
        return 2
    python = sys.argv[2] if len(sys.argv) > 2 else sys.executable
    caught = 0
    with concurrent.futures.ThreadPoolExecutor(min(8, os.cpu_count() or 4)) as pool:
        for name, failed, last in pool.map(lambda kv: run(*kv, python), FAULTS.items()):
            caught += bool(failed)
            print(f"{'CAUGHT' if failed else 'MISSED'}  {name}: {last}")
            for test in failed[:8]:
                print(f"          {test}")
            if len(failed) > 8:
                print(f"          ... and {len(failed) - 8} more")
    print(f"{caught} of {len(FAULTS)} planted faults caught")
    return 0 if caught == len(FAULTS) else 1


if __name__ == "__main__":
    raise SystemExit(main())
