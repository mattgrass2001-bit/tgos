#!/usr/bin/python3 -I
"""A made-up game controller for the check on a real PC (D-057, E-127): it appears for about a minute, then goes away.

Needs write access to /dev/uinput (Bazzite gives it to the person at the screen for Steam Input). It makes a virtual device named
"TGOS test gamepad" (bus virtual, vendor and product 0), with two buttons, a stick, a trigger and a d-pad, and plays a script:
jitter, a button press, a press within 5 s, a stick moved by 10 % and back, a d-pad press, small stick movements. It prints each
step with the time, so the times can be compared with `busctl --user monitor org.freedesktop.ScreenSaver` and with the helper's journal. It never touches a real device.
Usage: virtual-pad.py [seconds to wait before the script, default 5]
"""
import fcntl
import os
import struct
import sys
import time

EV_SYN, EV_KEY, EV_ABS = 0, 1, 3
BTN_SOUTH, BTN_EAST = 0x130, 0x131
ABS_X, ABS_Y, ABS_Z, ABS_HAT0X, ABS_HAT0Y = 0x00, 0x01, 0x02, 0x10, 0x11
BUS_VIRTUAL = 0x06


def ioc(direction, nr, size):
    return (direction << 30) | (size << 16) | (ord("U") << 8) | nr


UI_SET_EVBIT, UI_SET_KEYBIT, UI_SET_ABSBIT = ioc(1, 100, 4), ioc(1, 101, 4), ioc(1, 103, 4)
SETUP = struct.Struct("@4H80sI")            # struct uinput_setup: input_id, name, ff_effects_max
ABS_SETUP = struct.Struct("@H2x6i")         # struct uinput_abs_setup: code, input_absinfo
UI_DEV_SETUP, UI_ABS_SETUP = ioc(1, 3, SETUP.size), ioc(1, 4, ABS_SETUP.size)
UI_DEV_CREATE, UI_DEV_DESTROY = ioc(0, 1, 0), ioc(0, 2, 0)
EVENT = struct.Struct("@llHHi")


def emit(fd, *events):
    os.write(fd, b"".join(EVENT.pack(0, 0, t, c, v) for t, c, v in events) + EVENT.pack(0, 0, EV_SYN, 0, 0))


def say(text):
    print(f"{time.strftime('%H:%M:%S')} {text}", flush=True)


def main() -> int:
    wait = float(sys.argv[1]) if len(sys.argv) > 1 else 5.0
    fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
    try:
        fcntl.ioctl(fd, UI_SET_EVBIT, EV_KEY)
        fcntl.ioctl(fd, UI_SET_EVBIT, EV_ABS)
        for key in (BTN_SOUTH, BTN_EAST):
            fcntl.ioctl(fd, UI_SET_KEYBIT, key)
        for code, lo, hi in ((ABS_X, -32768, 32767), (ABS_Y, -32768, 32767), (ABS_Z, 0, 1023), (ABS_HAT0X, -1, 1), (ABS_HAT0Y, -1, 1)):
            fcntl.ioctl(fd, UI_SET_ABSBIT, code)
            fcntl.ioctl(fd, UI_ABS_SETUP, ABS_SETUP.pack(code, 0, lo, hi, 0, 0, 0))
        fcntl.ioctl(fd, UI_DEV_SETUP, SETUP.pack(BUS_VIRTUAL, 0, 0, 1, b"TGOS test gamepad", 0))
        fcntl.ioctl(fd, UI_DEV_CREATE)
        say("created TGOS test gamepad")
        time.sleep(wait)
        say("jitter: stick 2 %, trigger 4 % (expect no call)")
        for v in (0, 600, -600, 1300, 0):
            emit(fd, (EV_ABS, ABS_X, v), (EV_ABS, ABS_Z, abs(v) // 32))
            time.sleep(0.2)
        time.sleep(4)
        say("button press (expect one call)")
        emit(fd, (EV_KEY, BTN_SOUTH, 1)); emit(fd, (EV_KEY, BTN_SOUTH, 0))
        time.sleep(2)
        say("button press 2 s later (expect no call now, one at the end of the 5 s)")
        emit(fd, (EV_KEY, BTN_EAST, 1)); emit(fd, (EV_KEY, BTN_EAST, 0))
        time.sleep(11)
        say("stick moved by 10 % and back at once (expect one call)")
        emit(fd, (EV_ABS, ABS_X, 6600)); emit(fd, (EV_ABS, ABS_X, 0))
        time.sleep(10)
        say("d-pad press (expect one call)")
        emit(fd, (EV_ABS, ABS_HAT0X, 1)); emit(fd, (EV_ABS, ABS_HAT0X, 0))
        time.sleep(10)
        say("stick moved by 3 % only (expect no call)")
        for v in (1900, 0, -1900, 0):
            emit(fd, (EV_ABS, ABS_X, v))
            time.sleep(0.3)
        time.sleep(4)
    finally:
        try:
            fcntl.ioctl(fd, UI_DEV_DESTROY)
        finally:
            os.close(fd)
    say("destroyed TGOS test gamepad")
    return 0


if __name__ == "__main__":
    sys.exit(main())
