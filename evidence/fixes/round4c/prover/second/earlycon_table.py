#!/usr/bin/env python3
"""Prover (round 4c, second proof): the earlycon table of the TGOS kernel (struct earlycon_id: name[15] + term, compatible[128],
setup; 0x98 bytes), i.e. the UART names that earlycon= and its alias console= accept, with the setup function of each.
usage (tgos-lab): python3 -I earlycon_table.py"""
import struct
import sys
sys.path.insert(0, "/srv/tgos-lab/repo/evidence/fixes/round4c/prover/second")
from kdis import byname, data, syms  # noqa: E402

a, end = byname["__earlycon_table"], byname["__earlycon_table_end"]
print(f"{(end - a) // 0x98} entries")
for p in range(a, end, 0x98):
    e = data(p, 0x98)
    name, compat, setup = e[:16].split(b"\0")[0].decode(), e[16:144].split(b"\0")[0].decode(), struct.unpack_from("<Q", e, 144)[0]
    print(f"  {name:12} compatible={compat!r:28} setup=<{syms.get(setup, hex(setup))}>")
