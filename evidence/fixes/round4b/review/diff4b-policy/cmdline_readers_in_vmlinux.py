#!/usr/bin/env python3
"""Every function of the TGOS kernel that references boot_command_line / saved_command_line / static_command_line etc."""
import bisect, re, struct, sys
from pathlib import Path
K = Path(sys.argv[1] if len(sys.argv) > 1 else "/srv/tgos-lab/r4b-verdict/kernel")
img = (K / "vmlinux").read_bytes()
shoff = struct.unpack_from("<Q", img, 0x28)[0]
es, n, sx = struct.unpack_from("<HHH", img, 0x3A)
secs = [struct.unpack_from("<IIQQQQIIQQ", img, shoff + i * es) for i in range(n)]
so = secs[sx][4]
sections = [(img[so + s[0]:img.index(b"\0", so + s[0])].decode(), s[3], s[4], s[5], s[1]) for s in secs]
syms, names, sm = [], [], {}
for line in open(K / "System.map"):
    a, t, nme = line.split(None, 2)
    if t in "tTwW":
        syms.append(int(a, 16)); names.append(nme.strip())
    sm.setdefault(nme.strip(), int(a, 16))
want = {sm[x]: x for x in ("boot_command_line", "saved_command_line", "command_line", "static_command_line", "extra_command_line",
                          "initcall_command_line", "builtin_cmdline") if x in sm}
print({k: hex(v) for v, k in want.items()})
hits = {}
for name, addr, off, size, typ in sections:
    if typ == 8 or not name.startswith((".text", ".init.text", ".head.text", ".noinstr", ".ref")):
        continue
    blob = img[off:off + size]
    for va, sym in want.items():
        imm = struct.pack("<I", va & 0xFFFFFFFF)
        for m in re.finditer(re.escape(imm), blob):
            at = addr + m.start()
            hits.setdefault(sym, set()).add(names[bisect.bisect_right(syms, at) - 1])
for name, addr, off, size, typ in sections:
    if typ == 8 or not name.startswith((".text", ".init.text", ".head.text", ".noinstr", ".ref")):
        continue
    blob = img[off:off + size]
    # 48 8b xx disp32 (mov disp(%rip),%reg), 48 8d, 4c 8b, 4c 8d, 48 89, 48 39 ... : modrm mod=00 rm=101
    for m in re.finditer(rb"[\x48\x4c][\x8b\x8d\x89\x83\x39\x3b\xc7][\x05\x0d\x15\x1d\x25\x2d\x35\x3d]", blob):
        i = m.start()
        if i + 7 > len(blob):
            continue
        for tail in (0, 1, 4):
            dst = (addr + i + 7 + tail + struct.unpack_from("<i", blob, i + 3)[0]) & 0xFFFFFFFFFFFFFFFF
            if dst in want:
                hits.setdefault(want[dst], set()).add(names[bisect.bisect_right(syms, addr + i) - 1])
for k, v in hits.items():
    print(k, sorted(v))
