"""Can a program have this USB device for itself? (VM case KI-320.) The kernel has no driver for a card reader or a reader for fingerprints: a program talks to it through /dev/bus/usb, after it has claimed it.

usage: python3 -I usb-reader.py "THE DEVICE'S OWN NAME" """
import fcntl
import os
import sys
from pathlib import Path

CLAIM = 0x8004550F                                                              # USBDEVFS_CLAIMINTERFACE

said = "it is not there"
for product in Path("/sys/bus/usb/devices").glob("*/product"):
    if product.read_text().strip() == sys.argv[1]:
        bus, number = (int((product.parent / n).read_text()) for n in ("busnum", "devnum"))
        fd = os.open(f"/dev/bus/usb/{bus:03d}/{number:03d}", os.O_RDWR)
        try:
            fcntl.ioctl(fd, CLAIM, bytes(4))                                    # its first part
            said = "a program can have it"
        except OSError as e:
            said = f"no program can have it: {os.strerror(e.errno)}"
        os.close(fd)
print(said)
