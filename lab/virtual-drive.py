#!/usr/bin/python3 -I
"""Lab only (KI-263, E-484): show the kernel an image file as a removable disk through /dev/vhba_ctl, the driver of CDEmu's virtual drives, as any program of the person at the screen
can do where the driver is loaded.

    virtual-drive.py IMAGE [SECONDS]       IMAGE: a file system in a file, made by the caller. The disk is there for SECONDS (60), then goes away.

Prints the name of the block device. It answers the few SCSI commands that Linux sends to a disk and refuses every write. The two structures are those of vhba.c (vhba-module 20260313).
"""
import fcntl
import os
import select
import struct
import sys
import time
from pathlib import Path

REQUEST, RESPONSE = struct.Struct("=II16sB3xI"), struct.Struct("=III")          # tag, LUN, command, its length, length of the data; tag, status, length of the answer
SECTOR, GOOD, CHECK = 512, 0, 2
GET_DEVICE = 0xBEEF001                                                          # -> host, channel, id, LUN


def answer(command: bytes, disk: bytes) -> tuple[int, bytes]:
    """(status, data) for one command; with CHECK the data are the sense bytes: this disk does not know the command."""
    refused = CHECK, bytes([0x70, 0, 5, 0, 0, 0, 0, 10, 0, 0, 0, 0, 0x20, 0, 0, 0, 0, 0])
    op, last = command[0], len(disk) // SECTOR - 1
    if op in (0x00, 0x1B, 0x1E, 0x35):                                          # is it ready, start or stop, lock the door, write the cache
        return GOOD, b""
    if op == 0x12:                                                              # who are you? A removable disk
        return refused if command[1] & 1 else (GOOD, bytes([0, 0x80, 5, 2, 31, 0, 0, 0]) + b"TGOS    " + b"Lab disk        " + b"1   ")
    if op == 0x25:
        return GOOD, struct.pack(">II", last, SECTOR)
    if op == 0x9E and command[1] & 31 == 0x10:
        return GOOD, struct.pack(">QI20x", last, SECTOR)
    if op == 0x1A:                                                              # its settings: write protected
        return GOOD, bytes([3, 0, 0x80, 0])
    if op == 0x5A:
        return GOOD, bytes([0, 6, 0, 0x80, 0, 0, 0, 0])
    if op in (0x28, 0x88):
        start, count = struct.unpack(">I", command[2:6])[0] if op == 0x28 else struct.unpack(">Q", command[2:10])[0], struct.unpack(">H", command[7:9])[0] if op == 0x28 else \
            struct.unpack(">I", command[10:14])[0]
        return (GOOD, disk[start * SECTOR:(start + count) * SECTOR]) if start + count <= last + 1 else refused
    return refused


def main() -> int:
    disk = Path(sys.argv[1]).read_bytes()
    until = time.monotonic() + float(sys.argv[2] if len(sys.argv) > 2 else 60)
    fd, shown = os.open("/dev/vhba_ctl", os.O_RDWR), False
    while time.monotonic() < until:
        if select.select([fd], [], [], 0.5)[0]:
            tag, _, command, _, room = REQUEST.unpack_from(os.read(fd, 1 << 20))
            status, data = answer(command, disk)
            data = data if status == CHECK else data[:room]
            os.write(fd, RESPONSE.pack(tag, status, len(data)) + data)
        elif not shown:
            where = struct.unpack("4I", fcntl.ioctl(fd, GET_DEVICE, bytes(16)))
            names = [p.name for p in Path(f"/sys/bus/scsi/devices/{':'.join(map(str, where))}/block").glob("*")]
            if names:
                print("/dev/" + names[0], flush=True)
                shown = True
    return 0


if __name__ == "__main__":
    sys.exit(main())
