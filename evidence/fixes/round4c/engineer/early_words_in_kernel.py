#!/usr/bin/env python3
"""COVER (round 4c): every command-line word the TGOS kernel looks up OUTSIDE its __setup and kernel_param tables, read from its machine code.

Those tables are what round 4b's parameter review read, so a word that is in neither (microcode.amd_sha_check=) could not be seen there. This
extends the reviewer's evidence/fixes/round4b/review/diff4b-policy/x86_words_in_vmlinux.py, whose list is part 1, by the code that runs before vmlinux:

  1. vmlinux: every call of the x86 word parser cmdline_find_option() / cmdline_find_option_bool() (arch/x86/lib/cmdline.c).
  2. the uncompressed part of vmlinuz (no symbols; the functions are found by a word each must know):
       decompressor   its copy of the same parser (arch/x86/boot/compressed) and the KASLR code, which splits the line with next_arg()
       EFI stub       efi_parse_options() (next_arg()), the elements of its values (parse_option_str()) and the words that switch physical KASLR off
     The 16-bit setup code is not read: firmware never runs it on a UEFI boot, and only UEFI boots are measured as TGOS needs them.

Every call site must be resolved to its word; otherwise the script stops.
usage (tgos-lab): python3 early_words_in_kernel.py DIR [FIXTURE]     DIR has vmlinux, vmlinuz and System.map of one kernel"""
import bisect
import hashlib
import re
import struct
import sys
from pathlib import Path

K = Path(sys.argv[1])
rows: set[tuple[str, str, str, str]] = set()            # (part, lookup, word, where)

# --- 1. vmlinux ------------------------------------------------------------------------------------------------------------------------
img = (K / "vmlinux").read_bytes()
shoff = struct.unpack_from("<Q", img, 0x28)[0]
shentsize, shnum, shstrndx = struct.unpack_from("<HHH", img, 0x3A)
secs = [struct.unpack_from("<IIQQQQIIQQ", img, shoff + i * shentsize) for i in range(shnum)]
stroff = secs[shstrndx][4]
sections = [(img[stroff + s[0]:img.index(b"\0", stroff + s[0])].decode(), s[3], s[4], s[5], s[1]) for s in secs]
syms, names, sm = [], [], {}
for line in open(K / "System.map"):
    a, t, n = line.split(None, 2)
    if t in "tTwW":
        syms.append(int(a, 16))
        names.append(n.strip())
    sm.setdefault(n.strip(), int(a, 16))


def vmlinux_str(va: int) -> str | None:
    for _, addr, off, size, typ in sections:
        if typ != 8 and addr and addr <= va < addr + size:
            p = off + va - addr
            return img[p:img.index(b"\0", p)].decode("latin-1")
    return None


targets = {sm["cmdline_find_option"]: "cmdline_find_option", sm["cmdline_find_option_bool"]: "cmdline_find_option_bool"}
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
        caller = names[bisect.bisect_right(syms, addr + i) - 1]
        found = list(re.finditer(rb"\x48\xc7\xc6(.{4})", blob[max(0, i - 80):i], re.S))          # the last mov $imm32,%rsi before the call
        word = vmlinux_str(struct.unpack("<i", found[-1].group(1))[0] & 0xFFFFFFFFFFFFFFFF) if found else None
        if not word:
            sys.exit(f"unresolved call of {targets[dst]} in {caller}")
        rows.add(("vmlinux", targets[dst], word, caller))

# --- 2. the uncompressed part of vmlinuz ---------------------------------------------------------------------------------------------------
b = (K / "vmlinuz").read_bytes()
assert b[0x202:0x206] and b[0x1FE:0x200] == b"\x55\xaa", "not a bzImage"
start = ((b[0x1F1] or 4) + 1) * 512
end = start + struct.unpack_from("<I", b, 0x248)[0] + struct.unpack_from("<I", b, 0x24C)[0]                  # the compressed vmlinux ends here
code = b[end:]


def boot_str(off: int) -> str | None:
    if not end <= off < len(b):
        return None
    s = b[off:b.index(b"\0", off)]
    return s.decode() if 0 < len(s) < 40 and all(32 <= c < 127 for c in s) else None


leas = []                                                # (file offset, register, string) of every lea disp32(%rip),%reg that names a string
for m in re.finditer(rb"[\x48\x4c]\x8d[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]", code):
    i = m.start()
    if i + 7 <= len(code):
        s = boot_str(end + i + 7 + struct.unpack_from("<i", code, i + 3)[0])
        if s:
            leas.append((end + i, ((code[i + 2] >> 3) & 7) | (8 if code[i] == 0x4C else 0), s))
RDI, RSI = 7, 6


def first_call(at: int) -> int | None:
    for j in range(at + 7 - end, min(at + 7 - end + 64, len(code) - 5)):
        if code[j] == 0xE8:
            t = end + j + 5 + struct.unpack_from("<i", code, j + 1)[0]
            if end <= t < len(b):
                return t
    return None


def callee(word: str, reg: int) -> int:
    """The function called with `word`, which only that kind of lookup knows, as its constant argument."""
    found = {first_call(at) for at, r, s in leas if s == word and r == reg} - {None}
    assert found, word
    return min(found) if len(found) == 1 else sys.exit(f"{word}: several callees {found}")


def words(fn: int, reg: int) -> list[tuple[int, str]]:
    return [(at, s) for at, r, s in leas if r == reg and first_call(at) == fn]


find_option, find_bool, strcmp_fn, option_str = (callee("earlyprintk", RDI), callee("no5lvl", RDI), callee("noinitrd", RSI), callee("novamap", RSI))
stub_at = next(at for at, _, s in leas if s == "noinitrd")
rows |= {("decompressor", "cmdline_find_option", w, "") for _, w in words(find_option, RDI)}
rows |= {("decompressor", "cmdline_find_option_bool", w, "") for _, w in words(find_bool, RDI)}
for at, w in words(strcmp_fn, RSI):
    if w != "--":                                         # the end marker of the kernel's parameters
        rows.add(("EFI stub", "next_arg", w, "efi_parse_options") if abs(at - stub_at) < 0x400 else ("decompressor", "next_arg", w, "KASLR memory options"))
params = sorted((at, w) for at, w in words(strcmp_fn, RSI) if abs(at - stub_at) < 0x400)
for at, w in words(option_str, RSI):                      # an element of the value of the parameter compared last before it
    rows.add(("EFI stub", "parse_option_str", f"{max(x for x in params if x[0] < at)[1]}={w}", "efi_parse_options"))
table = next(at for at, _, s in leas if s == "mem=")                                             # static const char opts[][14]
cell = table + 7 + struct.unpack_from("<i", b, table + 3)[0]
while (w := boot_str(cell)) and w.endswith("="):
    rows.add(("EFI stub", "strstr", w.rstrip("="), "parse_options (physical KASLR)"))
    cell += 14

out = ["# Command-line words the TGOS kernel looks up outside its __setup and kernel_param tables, read from its machine code by",
       "# evidence/fixes/round4c/engineer/early_words_in_kernel.py (COVER, round 4c). vmlinuz SHA-256 " + hashlib.sha256(b).hexdigest() + ",",
       "# System.map SHA-256 " + hashlib.sha256((K / "System.map").read_bytes()).hexdigest() + " (7.3.5-ogc3.1.fc45.x86_64, localhost/tgos:dev2).",
       "# part<TAB>lookup<TAB>word<TAB>where. cmdline_find_option*: the x86 word parser (whole words, no quoting, no '--' stop)."]
out += ["\t".join(r).rstrip("\t") for r in sorted(rows, key=lambda r: (r[0] != "vmlinux", r))]
text = "\n".join(out) + "\n"
if len(sys.argv) > 2:
    Path(sys.argv[2]).write_text(text)
print(text, end="")
