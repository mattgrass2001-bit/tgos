#!/usr/bin/python3 -I
"""A made-up controller for a VM. LAB ONLY. Reads words from its input: a button (A B X Y center), hold for the center button held down, hold:3 for the center button held for three seconds, a direction (l r u d), or a number of seconds to wait."""
import fcntl
import os
import struct
import sys
import time

BUTTONS = {"A": 0x130, "B": 0x131, "X": 0x133, "Y": 0x134, "L1": 0x136, "R1": 0x137, "start": 0x13B, "center": 0x13C}      # an Xbox controller's: X and Y have each other's names there
WAYS = {"l": (0x10, -1), "r": (0x10, 1), "u": (0x11, -1), "d": (0x11, 1)}
fd = os.open("/dev/uinput", os.O_WRONLY)
for bit, codes in ((0x40045564, (1, 3)), (0x40045565, BUTTONS.values()), (0x40045567, (0, 1, 0x10, 0x11))):
    for c in codes:
        fcntl.ioctl(fd, bit, c)
for axis, low, high in ((0, -32768, 32767), (1, -32768, 32767), (0x10, -1, 1), (0x11, -1, 1)):
    fcntl.ioctl(fd, 0x401C5504, struct.pack("<Hxx6i", axis, 0, low, high, 0, 0, 0))
fcntl.ioctl(fd, 0x405C5503, struct.pack("<4H80sI", 3, 0x45E, 0x28E, 0x114, b"Lab controller", 0))
fcntl.ioctl(fd, 0x5501)


def tell(kind: int, code: int, value: int) -> None:
    os.write(fd, struct.pack("<qqHHi", 0, 0, kind, code, value) + struct.pack("<qqHHi", 0, 0, 0, 0, 0))


for line in sys.stdin:
    for word in line.split():
        name, _, seconds = word.partition(":")
        if name in BUTTONS or name == "hold":
            code, long = BUTTONS.get(name, BUTTONS["center"]), float(seconds or (0.08 if name in BUTTONS else 0.8))
            tell(1, code, 1)
            time.sleep(long)
            tell(1, code, 0)
        elif word in WAYS:
            tell(3, *WAYS[word])
            time.sleep(0.08)
            tell(3, WAYS[word][0], 0)
        else:
            time.sleep(float(word))
        time.sleep(0.12)
