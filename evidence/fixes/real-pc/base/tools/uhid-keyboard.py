"""Lab VM only: can a normal program make a keyboard with /dev/uhid and type? Makes a HID keyboard called "Lab Keyboard", presses and releases the key A, and goes away.
Says what it could do; exit 0 if it typed, 3 if /dev/uhid did not open."""
import os
import struct
import sys
import time

CREATE2, INPUT2, DESTROY = 11, 12, 1                                                         # include/uapi/linux/uhid.h
KEYBOARD = bytes.fromhex("05010906a101050719e029e71500250175019508810295017508810195067508150025650507190029658100c0")     # the plain boot keyboard
try:
    fd = os.open("/dev/uhid", os.O_RDWR)
except OSError as e:
    print(f"uid {os.getuid()}: /dev/uhid does not open: {e.strerror}")
    sys.exit(3)
req = struct.pack("<128s64s64sHHIIII4096s", b"Lab Keyboard", b"", b"", len(KEYBOARD), 3, 0x046D, 0xC31C, 1, 0, KEYBOARD)
os.write(fd, struct.pack("<I", CREATE2) + req)
time.sleep(2)                                                                                # the kernel and udev make the input device
for keys in (bytes([0, 0, 4, 0, 0, 0, 0, 0]), bytes(8)):                                     # A down, A up
    os.write(fd, struct.pack("<IH4096s", INPUT2, len(keys), keys))
    time.sleep(0.2)
print(f"uid {os.getuid()}: made a keyboard \"Lab Keyboard\" 046d:c31c on the USB bus and pressed A")
time.sleep(1)
os.write(fd, struct.pack("<I", DESTROY) + bytes(4376))
