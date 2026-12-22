#!/usr/bin/python3 -I
"""Lab helper (E-273 step 2): switch fs-verity on for one file, with ostree's parameters (version 1, SHA-256, 4096-byte blocks, no
salt), so that a copied .ostree.cfs carries the V flag that tgos-pin-config looks for. Usage: enable-verity.py FILE"""
import fcntl, os, struct, sys
FS_IOC_ENABLE_VERITY = (1 << 30) | (128 << 16) | (ord("f") << 8) | 133
arg = struct.pack("<IIIIQIIQ88x", 1, 1, 4096, 0, 0, 0, 0, 0)
assert len(arg) == 128
fd = os.open(sys.argv[1], os.O_RDONLY | os.O_CLOEXEC)
try:
    fcntl.ioctl(fd, FS_IOC_ENABLE_VERITY, arg)
    print(f"fs-verity switched on for {sys.argv[1]}")
finally:
    os.close(fd)
