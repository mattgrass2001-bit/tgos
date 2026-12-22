"""E-269: does /proc/self/io write_bytes count metadata a task dirties on btrfs, as the Merkle tree of FS_IOC_ENABLE_VERITY
is? Writes N MiB of 3000-byte extended attributes (btrfs metadata items, like Merkle tree blocks) on a fresh btrfs loop
file system, and prints the task's write_bytes and the system's Dirty before and after (no sync in between).
Root only; makes and removes its own loop file system under WORKDIR. Usage: python3 -I write_bytes_check.py WORKDIR [MIB]"""
import os
import subprocess
import sys
from pathlib import Path

work = Path(sys.argv[1])
mib = int(sys.argv[2]) if len(sys.argv) > 2 else 82
ATTR = os.urandom(3000)


def write_bytes() -> int:
    for line in Path("/proc/self/io").read_text().splitlines():
        if line.startswith("write_bytes:"):
            return int(line.split()[1])
    raise SystemExit("no write_bytes")


def dirty() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("Dirty:"):
            return int(line.split()[1]) * 1024
    raise SystemExit("no Dirty")


img, mnt = work / "wb.img", work / "wb-mnt"
subprocess.run(["truncate", "-s", "4G", str(img)], check=True)
subprocess.run(["mkfs.btrfs", "-q", "-f", str(img)], check=True)
mnt.mkdir(exist_ok=True)
subprocess.run(["mount", "-o", "loop", str(img), str(mnt)], check=True)
try:
    n = (mib << 20) // len(ATTR)
    for i in range(n):
        (mnt / f"{i:08d}").write_bytes(b"")
    os.sync()
    w0, d0 = write_bytes(), dirty()
    for i in range(n):
        os.setxattr(mnt / f"{i:08d}", "user.tgos-merkle-stand-in", ATTR)
    w1, d1 = write_bytes(), dirty()
    print(f"kernel {os.uname().release}: {n} xattrs of {len(ATTR)} bytes = {n * len(ATTR) >> 20} MiB; "
          f"write_bytes +{(w1 - w0) >> 20} MiB, Dirty +{(d1 - d0) >> 20} MiB")
finally:
    subprocess.run(["umount", str(mnt)], check=True)
    img.unlink()
