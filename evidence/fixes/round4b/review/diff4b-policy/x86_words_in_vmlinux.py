#!/usr/bin/env python3
"""Which command-line words does the TGOS kernel look up with the x86 word parser (arch/x86/lib/cmdline.c)?

Those words are in NO __setup/kernel_param table, so a review of the tables (evidence/fixes/round4b/verdict/kernel_params.txt)
cannot see them. This scans the TGOS kernel (vmlinux extracted from localhost/tgos:dev2, System.map beside it) for every
call to cmdline_find_option() / cmdline_find_option_bool() and prints the option name each call passes (%rsi)."""
import bisect, re, struct, sys
from pathlib import Path

K = Path(sys.argv[1] if len(sys.argv) > 1 else "/srv/tgos-lab/r4b-verdict/kernel")
img = (K / "vmlinux").read_bytes()
shoff = struct.unpack_from("<Q", img, 0x28)[0]
shentsize, shnum, shstrndx = struct.unpack_from("<HHH", img, 0x3A)
secs = [struct.unpack_from("<IIQQQQIIQQ", img, shoff + i * shentsize) for i in range(shnum)]
stroff = secs[shstrndx][4]
sections = [(img[stroff + s[0]:img.index(b"\0", stroff + s[0])].decode(), s[3], s[4], s[5], s[1]) for s in secs]
syms, names = [], []
sm = {}
for line in open(K / "System.map"):
    a, t, n = line.split(None, 2)
    if t in "tTwW":
        syms.append(int(a, 16)); names.append(n.strip())
    sm.setdefault(n.strip(), int(a, 16))


def read_str(va):
    for name, addr, off, size, typ in sections:
        if typ != 8 and addr and addr <= va < addr + size:
            p = off + va - addr
            return img[p:img.index(b"\0", p)].decode("latin-1")
    return None


targets = {sm["cmdline_find_option"]: "cmdline_find_option", sm["cmdline_find_option_bool"]: "cmdline_find_option_bool"}
seen = []
for name, addr, off, size, typ in sections:
    if not name.startswith((".text", ".init.text", ".noinstr", ".head.text", ".ref")) or typ == 8:
        continue
    blob = img[off:off + size]
    for m in re.finditer(rb"\xe8", blob):
        i = m.start()
        if i + 5 > len(blob):
            continue
        dst = (addr + i + 5 + struct.unpack_from("<i", blob, i + 1)[0]) & 0xFFFFFFFFFFFFFFFF
        if dst not in targets:
            continue
        va = addr + i
        j = bisect.bisect_right(syms, va) - 1
        # the last `mov $imm32,%rsi` (48 c7 c6 imm32) within 80 bytes before the call
        win = blob[max(0, i - 80):i]
        ms = list(re.finditer(rb"\x48\xc7\xc6(.{4})", win, re.S))
        s = read_str(struct.unpack("<i", ms[-1].group(1))[0] & 0xFFFFFFFFFFFFFFFF) if ms else None
        seen.append((targets[dst], s, names[j]))
for fn, s, caller in sorted(set(seen), key=lambda x: (x[1] or "", x[2])):
    print(f"{s!r:22} {fn:26} called from {caller}")
