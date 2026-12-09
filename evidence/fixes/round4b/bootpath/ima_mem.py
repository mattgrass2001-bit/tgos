"""IMA mem (round 4b, optional): memory the parser keeps per IMA list entry, before and after.

Run with PYTHONPATH=<tree>/src; every measurement is a fresh process (python3 -B ima_mem.py CASE N).
  genuine : the real entries of tests/vectors/tgos-dev-protected/ima.bin, repeated (parse() checks each
            entry's own template digest, not the chain, so repetition is a valid list)
  short   : genuine-format ima-ng SHA-256 entries with a 1-character path (the 88-byte minimum service.py's
            MAX_IMA_ENTRIES comment uses)
tracemalloc gives the live bytes of the parsed log (exact, allocator-independent); VmHWM the process's peak RSS increase.
"""
from __future__ import annotations

import hashlib
import struct
import subprocess
import sys
from pathlib import Path

REPO = Path("/srv/tgos-lab/repo")
VEC = REPO / "tests" / "vectors" / "tgos-dev-protected" / "ima.bin"


def hwm() -> int:
    return next(int(line.split()[1]) for line in open("/proc/self/status") if line.startswith("VmHWM"))


def short_entry(i: int) -> bytes:
    name = b"/" + bytes([97 + i % 26]) + b"\0"
    data = (struct.pack("<I", 40) + b"sha256:\0" + hashlib.sha256(struct.pack("<I", i)).digest()
            + struct.pack("<I", len(name)) + name)
    return struct.pack("<I", 10) + hashlib.sha1(data).digest() + struct.pack("<I", 6) + b"ima-ng" + struct.pack("<I", len(data)) + data


def build(case: str, n: int) -> bytes:
    if case == "short":
        return b"".join(short_entry(i) for i in range(n))
    from tgos.eventlog import ima
    raw = VEC.read_bytes()
    count = len(ima.parse(raw).entries)
    return raw * max(1, n // count)


def one(case: str, n: int) -> None:
    import time
    import tracemalloc

    from tgos.eventlog import ima
    raw = build(case, n)
    before = hwm()
    t = time.perf_counter()
    log = ima.parse(raw)
    dt = time.perf_counter() - t
    rss = hwm() - before
    entries = len(log.entries)
    final = log.replay_prefixes()[-1].hex()[:16]
    e = log.entries[0]
    facts = (e.name, e.event_digest()[0], len(e.fields))
    del log
    tracemalloc.start()
    log = ima.parse(raw)
    live, _peak = tracemalloc.get_traced_memory()
    print(f"{case} {entries} {len(raw) / entries:.0f} {live / entries:.0f} {rss / 1024:.0f} {dt:.2f} {final} {facts}")


def main() -> None:
    if len(sys.argv) == 3:
        return one(sys.argv[1], int(sys.argv[2]))
    print(f"python {sys.version.split()[0]}")
    trees = {"pre-r4b": "/srv/tgos-lab/snap/pre-r4b-20261204/src", "now": str(REPO / "src")}
    rows = {}
    print(f"{'tree':8} {'case':8} {'entries':>8} {'bytes/entry in list':>20} {'live bytes/entry':>17} {'peak RSS +MiB':>14} "
          f"{'parse s':>8}  PCR 10 replay / first entry")
    for case, n in (("genuine", 150_000), ("short", 286_000)):
        for tree, path in trees.items():
            out = subprocess.run([sys.executable, "-B", __file__, case, str(n)], capture_output=True, text=True, check=True,
                                 env={"PYTHONPATH": path, "PATH": "/usr/bin:/bin"}).stdout.split(None, 7)
            rows[(case, tree)] = out
            print(f"{tree:8} {out[0]:8} {out[1]:>8} {out[2]:>20} {out[3]:>17} {out[4]:>14} {out[5]:>8}  {out[6]} {out[7].strip()}")
    for case in ("genuine", "short"):
        a, b = rows[(case, "pre-r4b")], rows[(case, "now")]
        print(f"{case}: live bytes per entry {a[3]} -> {b[3]} ({100 * (int(a[3]) - int(b[3])) / int(a[3]):.0f} % less), peak RSS "
              f"increase {a[4]} -> {b[4]} MiB; same entry count, same PCR 10 replay and same first entry: "
              f"{a[1] == b[1] and a[6:] == b[6:]}")


if __name__ == "__main__":
    main()
