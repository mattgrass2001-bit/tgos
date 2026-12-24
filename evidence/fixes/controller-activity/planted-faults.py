#!/usr/bin/python3 -I
"""Plant one fault at a time in tgos-controller-activity and check that tests/test_controller_activity.py catches each (D-057, E-127).

Run from the repository's root: python3 -I evidence/fixes/controller-activity/planted-faults.py [path to a python with pytest]
Each fault is a text replacement in a copy of image/files; the copy is passed to the tests through TGOS_TEST_IMAGE_FILES.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

REPO = Path.cwd()
HELPER = "usr/libexec/tgos/tgos-controller-activity"
FAULTS = [
    ("a keyboard is not told from a controller", 'return props.get(TYPES) == "1" or bool(keys & LETTER_KEYS)', 'return False'),
    ("udev's word about a keyboard is not asked", 'return props.get(TYPES) == "1" or bool(keys & LETTER_KEYS)', 'return bool(keys & LETTER_KEYS)'),
    ("a device that types needs one button only", 'return GAMEPAD_BUTTONS <= keys and STICK <= axes', 'return bool(keys & CONTROLLER_BUTTONS) and STICK <= axes'),
    ("a device that types needs no stick", 'return GAMEPAD_BUTTONS <= keys and STICK <= axes', 'return GAMEPAD_BUTTONS <= keys'),
    ("the scan codes of its keys are not kept out", "for event_type, size, codes in ((EV_SYN, 8, (EV_KEY, EV_ABS)), (EV_KEY, KEY_CNT // 8, CONTROLLER_BUTTONS)):", "for event_type, size, codes in ((EV_KEY, KEY_CNT // 8, CONTROLLER_BUTTONS),):"),
    ("letter keys of the opened file not looked at", "also_types = also_types or types({}, caps[0])", "pass"),
    ("the keys of a controller that types are not kept out", ' or also_types and not only_controller_buttons(fd, self.ioctl):', ':'),
    ("a mask that fails is ignored", '        except OSError:\n            return False\n    return True', '        except OSError:\n            return True\n    return True'),
    ("the mask lets letters through", '(EV_KEY, KEY_CNT // 8, CONTROLLER_BUTTONS))', '(EV_KEY, KEY_CNT // 8, CONTROLLER_BUTTONS | LETTER_KEYS))'),
    ("a typed key counts", 'return value == 1 and (not also_types or code in CONTROLLER_BUTTONS)', 'return value == 1'),
    ("a controller that is left out is not named", 'self.note(node, ident, "udev calls it', 'str("udev calls it'),
    ("accelerometers are read", ', "ID_INPUT_ACCELEROMETER")', ')'),
    ("touchpads are read", '"ID_INPUT_TOUCHPAD", ', ''),
    ("any device is a controller", 'return props.get(CONTROLLER) == "1" and', 'return'),
    ("letter keys allowed", 'if also_types or keys & LETTER_KEYS:', 'if False:'),
    ("pointer motion allowed", 'if rel & {REL_X, REL_Y}:', 'if False:'),
    ("sensor nodes allowed", 'return bool(keys & CONTROLLER_BUTTONS or axes & MAIN_AXES)', 'return True'),
    ("sysfs capabilities not checked", 'if not is_controller(props) or not has_controller_capabilities(*caps, also_types):', 'if not is_controller(props):'),
    ("drivers that change devices are opened", 'if drv in DRIVERS_NOT_OPENED:', 'if False:'),
    ("Steam Controller opened", 'DRIVERS_NOT_OPENED = {"hid-steam", ', 'DRIVERS_NOT_OPENED = {'),
    ("wrong name for hid-steam", 'DRIVERS_NOT_OPENED = {"hid-steam", ', 'DRIVERS_NOT_OPENED = {"steam", '),
    ("Thrustmaster's wheels opened", '"tmff2", "hid-t150", ', ''),
    ("HORI's wheel opened", ', "hid-hori-control-systems"}', '}'),
    ("joystick buttons not counted", 'CONTROLLER_BUTTONS = set(range(0x120, 0x140))', 'CONTROLLER_BUTTONS = set(range(0x130, 0x140))'),
    ("wheel, pedal and rudder axes not counted", 'MAIN_AXES = {0x00, 0x01, 0x02, 0x06, 0x07, 0x08, 0x09, 0x0a}', 'MAIN_AXES = {0x00, 0x01, 0x02, 0x09}'),
    ("a late loop gives a negative timeout", 'return max(0.0, self.last_poke + POKE_SECONDS - self.clock())', 'return self.last_poke + POKE_SECONDS - self.clock()'),
    ("garbage in sysfs crashes the scan", 'except (OSError, ValueError):', 'except OSError:'),
    ("the open file's pointer motion not asked", '            out.append(set())\n    return tuple(out)', '            out.append(set())\n    return (out[0], out[1], set())'),
    ("open file not checked", 'if not same or not has_controller_capabilities(*caps, also_types) or', 'if not same or'),
    ("opened node not compared", 'if not same or not has_controller_capabilities', 'if not has_controller_capabilities'),
    ("a release counts", 'return value == 1 and', 'return value != 2 and'),
    ("autorepeat counts", 'return value == 1 and', 'return value >= 1 and'),
    ("every axis movement counts", 'AXIS_SHARE = 0.05', 'AXIS_SHARE = 0.0'),
    ("threshold of a quarter", 'AXIS_SHARE = 0.05', 'AXIS_SHARE = 0.25'),
    ("fuzz ignored", 'step = max(1, 2 * abs(fuzz), abs(flat),', 'step = max(1, abs(flat),'),
    ("the reference position is not moved", '        axis[2] = value\n        return True', '        return True'),
    ("every hat code is a d-pad", 'if ABS_HAT0X <= code <= ABS_HAT3Y and minimum == -1 and maximum == 1:', 'if ABS_HAT0X <= code <= ABS_HAT3Y:'),
    ("only HAT0 is a d-pad", 'ABS_HAT0X, ABS_HAT3Y = 0x10, 0x17', 'ABS_HAT0X, ABS_HAT3Y = 0x10, 0x11'),
    ("a hat's return counts", 'return value != 0                       # a d-pad', 'return True                             # a d-pad'),
    ("no rate limit", 'if self.last_poke is not None and self.clock() - self.last_poke < POKE_SECONDS:', 'if False:'),
    ("rate limit of 20 s", 'POKE_SECONDS = 5.0', 'POKE_SECONDS = 20.0'),
    ("no call at the end of the 5 s", '        if wait is not None and wait <= 0:\n            self.call()', '        pass'),
    ("the loop does not wake for an owed call", '                timeout = min(timeout, wait)', '                pass'),
    ("rate limit only after success", '        self.last_poke = self.clock()\n        ok, detail = self.poke()', '        ok, detail = self.poke()\n        self.last_poke = self.clock() if ok else None'),
    ("busy loop: scan every step", '                next_scan = now + SCAN_SECONDS', '                next_scan = now'),
    ("busy loop: select never waits", '            self.step(timeout, select_fn)', '            self.step(0.0, select_fn)'),
    ("every failure is logged", 'elif not ok and not self.poke_failed:', 'elif not ok:'),
    ("error text not cleaned", 'f"could not report controller activity to the desktop: {one_line(detail)}"', 'f"could not report controller activity to the desktop: {detail}"'),
    ("devices opened read-write", 'os.O_RDONLY | os.O_NONBLOCK', 'os.O_RDWR | os.O_NONBLOCK'),
    ("lost access is ignored", '                if not self.access(node):', '                if False:'),
    ("unplugged nodes are kept", '            if node not in present:', '            if False:'),
    ("a changed node is not reopened", '            if known and known[1] == ident:', '            if known:'),
    ("a replaced node's file is not closed", '            if known:\n                self.close(str(node))\n            self.consider', '            if known:\n                self.devices.pop(str(node))\n            self.consider'),
    ("end of file keeps the device", '            if not data:\n                self.close(node)', '            if not data:\n                pass'),
    ("EAGAIN closes the device", '            except BlockingIOError:\n                break', '            except BlockingIOError:\n                self.close(node)\n                break'),
    ("only the first read", '            if len(data) < EVENT.size * READ_EVENTS:\n                break', '            break'),
    ("no bound on reads", 'for _ in range(READS_PER_STEP):', 'while True:'),
    ("wrong D-Bus method", '"SimulateUserActivity"]', '"GetActive"]'),
    ("system bus", '[BUSCTL, "--user",', '[BUSCTL, "--system",'),
    ("busctl from PATH", 'BUSCTL = "/usr/bin/busctl"', 'BUSCTL = "busctl"'),
    ("EVIOCGABS number", "| 0x40  # _IOR('E', 0x40 + abs", "| 0x41  # _IOR('E', 0x40 + abs"),
    ("arguments accepted", 'if len(argv) > 1:', 'if len(argv) > 2:'),
]


def plant(fault, python: str, source: str) -> tuple[bool, str]:
    name, old, new = fault
    with tempfile.TemporaryDirectory() as tmp:
        files = Path(tmp) / "files"
        shutil.copytree(REPO / "image/files", files, symlinks=True)
        (files / HELPER).write_text(source.replace(old, new))
        env = dict(os.environ, TGOS_TEST_IMAGE_FILES=str(files), PYTHONPATH="src", PYTHONDONTWRITEBYTECODE="1")
        try:
            done = subprocess.run([python, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", "tests/test_controller_activity.py"],
                                  env=env, capture_output=True, text=True, timeout=120)
            return done.returncode != 0, ""
        except subprocess.TimeoutExpired:
            return False, " (the tests hung)"


def main() -> int:
    python = sys.argv[1] if len(sys.argv) > 1 else sys.executable
    source = (REPO / "image/files" / HELPER).read_text()
    for name, old, _ in FAULTS:
        assert source.count(old) == 1, f"fault '{name}' does not apply exactly once"
    caught = 0
    with ThreadPoolExecutor(4) as pool:
        for (name, _, _), (ok, how) in zip(FAULTS, pool.map(lambda f: plant(f, python, source), FAULTS)):
            caught += ok
            print(f"{'caught' if ok else 'MISSED'}: {name}{how}", flush=True)
    print(f"{caught} of {len(FAULTS)} planted faults caught")
    return 0 if caught == len(FAULTS) else 1


if __name__ == "__main__":
    sys.exit(main())
