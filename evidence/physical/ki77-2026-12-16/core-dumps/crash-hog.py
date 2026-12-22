#!/usr/bin/python3 -I
"""A program that holds a given amount of memory and then crashes with SIGABRT, so that systemd-coredump dumps it (KI-77 a, E-117).

usage: crash-hog.py GIB [CORE_LIMIT_BYTES|unlimited]
The memory is anonymous and written, so all of it is in the core. Each 4 KiB page holds 800 random bytes and zeros, so a core
compresses about 5:1 with zstd; a game's core on the development PC compressed 4.9:1 (1.86 GiB to 389 MiB). The random part of
one 64 MiB block is new, and the block is copied, which zstd's window of a few MiB cannot see. The second argument sets this
process's own core size limit (RLIMIT_CORE): systemd-coredump copies at most that much, as it would at TGOS's 2 GiB limit (D-052).
It opens nothing and writes nothing itself, but its crash makes systemd-coredump write a core, and systemd-coredump keeps at most
4 GiB of cores: new ones push the oldest out, also other people's (E-117). run-crash-test.sh checks for that first.
"""
import mmap
import os
import resource
import sys
import time

gib = float(sys.argv[1])
limit = sys.argv[2] if len(sys.argv) > 2 else "unlimited"
size = int(gib * 1024**3)
size -= size % (64 << 20)
page, keep = 4096, 800
block = bytearray(64 << 20)
for off in range(0, len(block), page):
    block[off:off + keep] = os.urandom(keep)
t0 = time.monotonic()
mem = mmap.mmap(-1, size, flags=mmap.MAP_PRIVATE | mmap.MAP_ANONYMOUS)
for off in range(0, size, len(block)):
    mem[off:off + len(block)] = block
if limit != "unlimited":
    resource.setrlimit(resource.RLIMIT_CORE, (int(limit), resource.getrlimit(resource.RLIMIT_CORE)[1]))
print(f"crash-hog pid {os.getpid()}: {size / 1024**3:.2f} GiB written in {time.monotonic() - t0:.1f} s, core limit {limit}; aborting",
      flush=True)
os.abort()
