#!/usr/bin/python3
"""A made-up NTFS volume as Windows leaves it: shut down, or asleep (Fast Startup, hibernation). For tests that nothing writes on it. LAB ONLY: it needs mkntfs, ntfscp and ntfsinfo (ntfs-3g).

    python3 -I lab/sleeping_windows.py FILE NAME [system | data | old] [MIB]

"system": the partition with Windows itself (hiberfil.sys that begins with `hibr`, and an open journal); "data": another partition, or a card, that was in the PC when Windows went to sleep (the open
journal alone, version 2.0, which Windows 8 and later write); "old": not closed by an older Windows (version 1.1). Without one of them the volume is sound. FILE is made anew.
"""
import re
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

MIB = 1 << 20


def journal(size: int, major: int, minor: int) -> bytes:
    """$LogFile with its one client, `NTFS`, still open."""
    client = struct.pack("<QQHHH6xI", 0, 0, 0xFFFF, 0xFFFF, 0, 8) + "NTFS".encode("utf-16-le").ljust(128, b"\0")
    area = struct.pack("<QHHHHIHHQIHHII", 0x1000, 1, 0xFFFF, 0, 0, 67 - size.bit_length(), 0x30 + len(client), 0x30, size, 0, 0x30, 0x40, 1, 0) + client
    page = bytearray((struct.pack("<4sHHQIIHHHH", b"RSTR", 30, 9, 0, 4096, 4096, 0x30, minor, major, 1).ljust(0x30, b"\0") + area).ljust(4096, b"\0"))
    for n in range(8):                                                          # the update sequence: the last two bytes of each sector
        page[(n + 1) * 512 - 2:(n + 1) * 512] = b"\1\0"
    return bytes(page) * 2 + b"\xff" * (size - 8192)


def volume(path: Path, name: str, asleep: str = "", mib: int = 60) -> None:
    def sh(*command) -> str:
        return subprocess.run([str(c) for c in command], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True).stdout
    with path.open("wb") as f:
        f.truncate(mib * MIB)
    sh("mkntfs", "-q", "-F", "-Q", "-L", name, path)
    with tempfile.TemporaryDirectory() as d:
        (words := Path(d) / "words").write_text("a file of the person\n")
        (hiberfile := Path(d) / "hiberfil.sys").write_bytes(b"hibr".ljust(8192, b"\7"))
        sh("ntfscp", path, words, "/person.txt")
        if asleep == "system":
            sh("ntfscp", path, hiberfile, "/hiberfil.sys")
    if asleep:                                                                  # by hand: the programs of ntfs-3g do not open a volume that is asleep
        size = int(re.search(r"Allocated size:\s+(\d+)", sh("ntfsinfo", "-f", "-i", "2", path).split("DATA")[-1])[1])
        image = bytearray(path.read_bytes())
        at = image.index(b"\xff" * size)                                        # mkntfs leaves the journal empty, which is all ones
        image[at:at + size] = journal(size, *((1, 1) if asleep == "old" else (2, 0)))
        path.write_bytes(image)


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4, 5) or sys.argv[3:4] not in ([], ["system"], ["data"], ["old"]):
        sys.exit(__doc__)
    volume(Path(sys.argv[1]), sys.argv[2], *sys.argv[3:4], **({"mib": int(sys.argv[4])} if len(sys.argv) > 4 else {}))
