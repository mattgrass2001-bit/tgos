#!/usr/bin/python3 -I
"""order_standin.py FOLDER FILES PORTION_MIB: what a disk has to write when files get their Merkle trees in the order of their names, of
their inodes inside each folder, or of their inodes (E-487).

As root, on a kernel with btrfs. It makes a btrfs file system of 6 GiB in a file in FOLDER (which must be empty), once for each order, and
writes FILES files with names like the repository's: hashes, in no relation to the order of writing. Then each file is read, and gets
attributes as large as its Merkle tree and fs-verity's descriptor would be, because this kernel may lack fs-verity; btrfs keeps both kinds
beside the file's inode. As the walk does, it looks every 64 files and syncs once it has dirtied PORTION_MIB."""
import ctypes
import os
import random
import subprocess
import sys
import time

folder, files, portion = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]) << 20
if os.listdir(folder):
    sys.exit(f"{folder} is not empty")
os.chdir(folder)
libc = ctypes.CDLL(None, use_errno=True)


def sh(*command: str) -> str:
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()


def dirtied() -> int:
    with open("/proc/self/io") as f:
        return next(int(line.split()[1]) for line in f if line.startswith("write_bytes:"))


def tree(size: int) -> int:
    """Bytes of the Merkle tree: 32 for each block of 4096, level by level, down to one block."""
    blocks, total = -(-size // 4096), 0
    while blocks > 1:
        blocks = -(-blocks // 128)
        total += blocks * 4096
    return total


dice = random.Random(1)
sizes = [min(int(dice.lognormvariate(8.5, 1.6)) + 1, 1 << 20) for _ in range(files)]
content = os.urandom(1 << 20)
ORDERS = {"name": lambda o: o[2], "inode inside each folder": lambda o: (o[1], o[0]), "inode": lambda o: o[0]}
for order, key in ORDERS.items():
    sh("truncate", "-s", "6G", "image")
    sh("mkfs.btrfs", "-q", "-m", "single", "image")
    os.mkdir("mnt")
    device = sh("losetup", "-f", "--show", "image")
    try:
        sh("mount", "-o", "compress=zstd:1", device, "mnt")
        try:
            for i in range(256):
                os.makedirs(f"mnt/objects/{i:02x}")
            for size in sizes:
                name = dice.randbytes(32).hex()
                with open(f"mnt/objects/{name[:2]}/{name[2:]}.file", "xb") as f:
                    f.write(content[:size])
            os.sync()
            with open("/proc/sys/vm/drop_caches", "w") as f:
                f.write("3")

            def written() -> int:
                with open(f"/sys/block/{os.path.basename(device)}/stat") as f:
                    return int(f.read().split()[6]) * 512
            top = os.open("mnt/objects", os.O_RDONLY)
            began, device_had, had = time.monotonic(), written(), dirtied()
            last, syncs = had, 0
            objects = sorted(((e.inode(), d, e.path) for d in os.listdir("mnt/objects") for e in os.scandir(f"mnt/objects/{d}")), key=key)
            for i, (_, _, path) in enumerate(objects, 1):
                fd = os.open(path, os.O_RDONLY)
                size = os.fstat(fd).st_size
                while os.read(fd, 1 << 20):
                    pass
                for k in range(0, tree(size), 2048):
                    os.setxattr(fd, f"user.tree{k}", os.urandom(2048))
                os.setxattr(fd, "user.descriptor", bytes(256))
                os.close(fd)
                if i % 64 == 0 and dirtied() - last >= portion:
                    libc.syncfs(top)
                    last, syncs = dirtied(), syncs + 1
            libc.syncfs(top)
            print(f"in the order of {order}: {files} files, portions of {portion >> 20} MiB: {syncs + 1} syncs, the program dirtied {(dirtied() - had) >> 20} MiB, "
                  f"the device wrote {(written() - device_had) >> 20} MiB, {time.monotonic() - began:.1f} s", flush=True)
            os.close(top)
        finally:
            sh("umount", "mnt")
    finally:
        sh("losetup", "-d", device)
        os.rmdir("mnt")
        os.unlink("image")
