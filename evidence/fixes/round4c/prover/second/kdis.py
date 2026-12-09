#!/usr/bin/env python3
"""Prover (round 4c, second proof): annotated disassembly of functions of the TGOS kernel (vmlinux + System.map of
7.3.5-ogc3.1.fc45, extracted from localhost/tgos:dev2 in round 4b; read only).
usage (tgos-lab): python3 -I kdis.py FUNCTION[:MAXLINES] ...   (strings and symbols an instruction names are shown after ';')"""
import re
import struct
import subprocess
import sys

K = "/srv/tgos-lab/r4b-verdict/kernel/"
img = open(K + "vmlinux", "rb").read()
shoff = struct.unpack_from("<Q", img, 0x28)[0]
es, n, _ = struct.unpack_from("<HHH", img, 0x3A)
secs = [struct.unpack_from("<IIQQQQIIQQ", img, shoff + i * es) for i in range(n)]


def data(va: int, size: int) -> bytes | None:
    for x in secs:
        if x[1] != 8 and x[3] and x[3] <= va < x[3] + x[5]:
            p = x[4] + va - x[3]
            return img[p:p + size]
    return None


def cstr(va: int) -> str | None:
    b = data(va, 200)
    b = b.split(b"\0")[0] if b else b""
    return b.decode("latin-1") if b and all(32 <= c < 127 or c in (1, 9, 10) for c in b) else None


syms: dict[int, str] = {}
byname: dict[str, int] = {}
text: set[int] = set()
for line in open(K + "System.map"):
    a, t, name = line.split(None, 2)
    syms.setdefault(int(a, 16), name.strip())
    byname.setdefault(name.strip(), int(a, 16))
    if t in "tTwW":
        text.add(int(a, 16))
order = sorted(text)


def dis(fn: str, limit: int) -> None:
    a = byname[fn]
    b = next(x for x in order if x > a)
    out = subprocess.run(["objdump", "-d", "--no-show-raw-insn", f"--start-address={a}", f"--stop-address={b}", K + "vmlinux"],
                         capture_output=True, text=True, check=True).stdout
    print(f"== {fn} ({a:x}, {b - a} bytes)")
    k = 0
    for line in out.splitlines():
        m = re.match(r"(ffffffff[0-9a-f]{8}):\s+(.*)", line)
        if not m:
            continue
        ins, note = m.group(2).split("#")[0].strip(), ""
        for h in re.findall(r"(?:0x|\b)(ffffffff[0-9a-f]{8})\b", m.group(2)):
            v = int(h, 16)
            if v in syms:
                note = f"  ; <{syms[v]}>"
            elif cstr(v):
                note = f'  ; "{cstr(v)}"'
            elif a <= v < b:
                note = ""
        print("  ", m.group(1)[8:], re.sub(r"ffffffff", "", ins)[:64], note)
        k += 1
        if k >= limit:
            print("   ...")
            break


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        fn, _, lim = arg.partition(":")
        dis(fn, int(lim or 400))
