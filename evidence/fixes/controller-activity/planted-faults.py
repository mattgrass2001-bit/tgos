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
    ("the scan codes of its keys are not kept out", "return only(fd, EV_SYN, 8, (EV_KEY, EV_ABS), ioctl) and only(", "return only("),
    ("letter keys of the opened file not looked at", "also_types = also_types or types({}, caps[0])", "pass"),
    ("the keys of a controller that types are not kept out", ' or also_types and not only_controller_buttons(fd, self.ioctl):', ':'),
    ("a mask that fails is ignored", '    except OSError:\n        return False\n    return True', '    except OSError:\n        return True\n    return True'),
    ("the mask lets letters through", 'KEY_CNT // 8, CONTROLLER_BUTTONS, ioctl)', 'KEY_CNT // 8, CONTROLLER_BUTTONS | LETTER_KEYS, ioctl)'),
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
    ("a late loop gives a negative timeout", 'else max(0.0, self.last_poke + POKE_SECONDS - self.clock())', 'else self.last_poke + POKE_SECONDS - self.clock()'),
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
    ("every hat code is a d-pad", 'return ABS_HAT0X <= code <= ABS_HAT3Y and axis[:2] == [-1, 1]', 'return ABS_HAT0X <= code <= ABS_HAT3Y'),
    ("only HAT0 is a d-pad", 'ABS_HAT0X, ABS_HAT3Y = 0x10, 0x17', 'ABS_HAT0X, ABS_HAT3Y = 0x10, 0x11'),
    ("a hat's return counts", 'return value != 0                       # a d-pad', 'return True                             # a d-pad'),
    ("no rate limit", 'if rest := self.rest():\n', 'if rest := 0:\n'),
    ("rate limit of 20 s", 'POKE_SECONDS = 5.0', 'POKE_SECONDS = 20.0'),
    ("it sleeps past the end of the 5 s", 'self.sleep(min(timeout, rest), select_fn)', 'self.sleep(timeout, select_fn)'),
    ("a press during the 5 s is forgotten", '        moved = self.read(node)                         # first', '        self.read(node); moved = False                  # first'),
    ("every report of a stick wakes it", '                self.pause(node)', '                pass'),
    ("the sticks push the buttons out of the kernel's memory", '            self.hush(node, self.last_poke + POKE_SECONDS)', '            pass'),
    ("the d-pad is not listened to either", '[code for code, axis in axes.items() if is_dpad(code, axis)]', '[]'),
    ("sticks are not listened to again", '        only(fd, EV_ABS, ABS_CNT // 8, range(ABS_CNT), self.ioctl)', '        pass'),
    ("where the sticks are is not asked", 'moved = counts(EV_ABS, code, value, axes) or moved', 'pass'),
    ("a d-pad that is held counts again and again", '            if is_dpad(code, axis) or code in ABS_MT:', '            if code in ABS_MT:'),
    ("Linux's 0 of a new controller is a position", 'if value or axis[2] is not None:', 'if True:'),
    ("the sticks are left out for a second", 'HUSH_SECONDS = 0.25', 'HUSH_SECONDS = 1.0'),
    ("it doesn't wake to listen again", '*(until - now for until in self.hushed.values())', '*()'),
    ("a controller that left is still listened to", '        self.hushed.pop(node, None)\n', ''),
    ("the first pause is as long as the last", 'else HUSH_SECONDS / 16', 'else HUSH_SECONDS'),
    ("the pause doesn't grow", 'min(HUSH_SECONDS, 2 * long) if', 'long if'),
    ("the pause grows without end", 'min(HUSH_SECONDS, 2 * long) if', '2 * long if'),
    ("the pause stays long for a stick that lay still", 'if long and now - end < HUSH_SECONDS else', 'if long else'),
    ("a touchpad's axes are asked", ' or code in ABS_MT:', ':'),
    ("a button that is let go or repeats puts off the look at the sticks", ' and node not in self.hushed:', ':'),
    ("a stick that rests at 0 counts once", 'if value or axis[2] is not None:', 'if value:'),
    ("only the first controller's sticks are left out after a call", 'for node in list(self.devices):                 # the kernel', 'for node in list(self.devices)[:1]:             # the kernel'),
    ("axes after the d-pad are not asked", '                continue                                # its presses', '                break                                   # its presses'),
    ("a controller that leaves while it is asked ends the program", '                break                                   # unplugged', '                raise                                   # unplugged'),
    ("what was pressed in the 5 s waits for the next report", 'timeout = 0.0 if active else min(', 'timeout = min('),
    ("one controller at a time is listened to again", 'for node, until in self.hushed.items() if until <= now]:', 'for node, until in self.hushed.items() if until <= now][:1]:'),
    ("a slow movement never counts", '            if value or axis[2] is not None:            # not 0 of an axis that has not reported yet (KI-413)\n                moved = counts(EV_ABS, code, value, axes) or moved',
     '            if value or axis[2] is not None:\n                moved, axis[2] = counts(EV_ABS, code, value, axes) or moved, value'),
    ("a trigger with a code of the d-pad's wakes it", 'only(fd, EV_ABS, ABS_CNT // 8, [code for code, axis in axes.items() if is_dpad(code, axis)]', 'only(fd, EV_ABS, ABS_CNT // 8, [code for code in axes if ABS_HAT0X <= code <= ABS_HAT3Y]'),
    ("the first half of the axes is listened to again", 'ABS_CNT // 8, range(ABS_CNT), self.ioctl)', 'ABS_CNT // 8, range(0x20), self.ioctl)'),
    ("the search for controllers waits for the end of the 5 s", 'self.sleep(min(timeout, rest), select_fn)', 'self.sleep(rest, select_fn)'),
    ("a press in the 5 s is fetched at their end", 'by_fd = {} if self.pressed else {', 'by_fd = {} if True else {'),
    ("each press in the 5 s wakes it", 'by_fd = {} if self.pressed else {', 'by_fd = {} if False else {'),
    ("a press in the 5 s is forgotten", 'self.pressed = self.read(by_fd[fd]) or self.pressed', 'self.read(by_fd[fd])'),
    ("the second controller makes the first one's press undone", 'self.pressed = self.read(by_fd[fd]) or self.pressed', 'self.pressed = self.read(by_fd[fd])'),
    ("one that comes back in the 5 s isn't hushed", '        if rest := self.rest(): ', '        if rest := 0: '),
    ("whatever comes in the 5 s counts", 'self.pressed = self.read(by_fd[fd]) or self.pressed', 'self.pressed = self.read(by_fd[fd]) or True'),
    ("a button that repeats wakes it each time in the 5 s", '        if readable and not self.pressed: ', '        if False: '),
    ("a press is told again after each 5 s", 'self.clock(), self.pressed, False', 'self.clock(), self.pressed, self.pressed'),
    ("a look that ended early is waited out twice", 'max(0.0, end - self.clock())))', '10.0))'),
    ("one that is unplugged at the end of the 5 s stops the program", '        if node not in self.devices:\n            return moved\n', ''),
    ("rate limit only after success", '        self.poke_failed = not ok', '        self.poke_failed, self.last_poke = not ok, self.last_poke if ok else None'),
    ("busy loop: scan every step", '                next_scan = now + SCAN_SECONDS', '                next_scan = now'),
    ("busy loop: select never waits", '            self.step(max(0.0, next_scan - self.clock()), select_fn)', '            self.step(0.0, select_fn)'),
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
