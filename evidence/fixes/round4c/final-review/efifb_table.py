#!/usr/bin/env python3
"""Reads efifb_dmi_list[] out of the TGOS kernel's vmlinux (symbol address from System.map): the option names that
efifb_setup_from_dmi() accepts in video=efifb:<name>, and the physical frame buffer base each one sets."""
import struct, sys
K = "/srv/tgos-lab/r4b-verdict/kernel/"
sym = {}
for ln in open(K + "System.map"):
    a, t, n = ln.split()[:3]
    sym[n] = int(a, 16)
d = open(K + "vmlinux", "rb").read()
shoff, = struct.unpack_from("<Q", d, 0x28); shentsize, shnum = struct.unpack_from("<HH", d, 0x3A)
phoff, = struct.unpack_from("<Q", d, 0x20); phes, phn = struct.unpack_from("<HH", d, 0x36)
seg = [struct.unpack_from("<IIQQQQQQ", d, phoff + i * phes) for i in range(phn)]
def off(v):
    for t, f, o, va, pa, fs, ms, al in seg:
        if t == 1 and va <= v < va + fs: return o + v - va
    raise KeyError(hex(v))
def cstr(v):
    o = off(v); return d[o:d.index(b"\0", o)].decode()
t = sym["efifb_dmi_list"]; print("efifb_dmi_list", hex(t), "efifb_setup_from_dmi", hex(sym["efifb_setup_from_dmi"]))
o = off(t)
for i in range(35):                # struct efifb_dmi_info { char *optname; unsigned long base; int stride, width, height, flags; }
    name, base, stride, w, h, fl = struct.unpack_from("<QQiiii", d, o + i * 32)
    if name < 1 << 63 or not 0 < base < 1 << 32: continue
    print(f"video=efifb:{cstr(name):10s} base={base:#x} stride={stride} {w}x{h}")
