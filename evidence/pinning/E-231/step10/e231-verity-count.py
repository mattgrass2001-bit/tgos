#!/usr/bin/python3 -I
"""E-231 step 10: the fs-verity of an ostree repository's objects and of each deployment's .ostree.cfs, asked of the kernel
(FS_IOC_MEASURE_VERITY: read-only). Usage: e231-verity-count.py OSTREE_DIR [--sample N]   (N: a random sample, seed 10)."""
import fcntl, hashlib, os, random, struct, sys

R = sys.argv[1]
N = int(sys.argv[3]) if len(sys.argv) > 3 and sys.argv[2] == "--sample" else 0
FS_IOC_MEASURE_VERITY = 0xC0046686          # _IOWR('f', 134, struct fsverity_digest of 4 bytes)


def m(p):
    try:
        fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as e:
        return "open:" + e.strerror
    try:
        b = bytearray(struct.pack("<HH", 0, 64) + bytes(64))
        fcntl.ioctl(fd, FS_IOC_MEASURE_VERITY, b, True)
        return "fs-verity"
    except OSError as e:
        return "ENODATA" if e.errno == 61 else f"errno {e.errno}"
    finally:
        os.close(fd)


files, links = [], 0
for top in sorted(os.scandir(f"{R}/repo/objects"), key=lambda e: e.name):
    if not top.is_dir(follow_symlinks=False):
        continue
    for e in os.scandir(top.path):
        if e.is_symlink():
            links += 1
        elif e.is_file(follow_symlinks=False):
            files.append(e.path)
files.sort()
pick = random.Random(10).sample(files, min(N, len(files))) if N else files
by, total = {}, {}
for p in pick:
    k, r = os.path.splitext(p)[1], m(p)
    by.setdefault(k, {})[r] = by.get(k, {}).get(r, 0) + 1
    total[r] = total.get(r, 0) + 1
what = f"a random sample (seed 10) of {len(pick)} of the" if N else "every one of the"
print(f"{what} {len(files)} regular objects: {total}; by kind: {by}; symlinks: {links}")
print("repo/config:", m(f"{R}/repo/config"))
base = f"{R}/deploy/default/deploy"
for dep in sorted(os.listdir(base)):
    c = f"{base}/{dep}/.ostree.cfs"
    if os.path.isdir(f"{base}/{dep}") and os.path.exists(c):
        with open(c, "rb") as f:
            h = hashlib.sha256(f.read()).hexdigest()
        print(f"deploy/{dep}/.ostree.cfs: {m(c)}, sha256 {h}, {os.path.getsize(c)} bytes")
