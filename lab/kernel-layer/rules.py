#!/usr/bin/env python3
"""Which changes of its own code may a running kernel make? Read out of the signed kernel file itself, for the layer's mode "check" (E-574, seal.c). LAB ONLY.

  lab/kernel-layer/rules.py KERNEL_DIR [-o FILE] [--explain AUDIT.json]

KERNEL_DIR is a Bazzite base's usr/lib/modules/VERSION: vmlinuz (packed) and System.map. A Linux kernel turns switches in its own code while it runs. The file lists every place where it may do so,
with what may stand there; the kernel uses the same lists itself:

  __jump_table        a "static key": a jump to one fixed address, or the same number of bytes that do nothing. No other finished instruction can be right there, so both are written out.
  .static_call_sites  a "static call", and its trampoline (__SCT__...): a call or jump to a function, or bytes that do nothing, or a few fixed ones. Which function is right the file does not
                      say; the rule here is that it is a named place in this kernel's code: a function, a trampoline, or a label in the entry code. That is weaker.

Some switches must not turn after the start. The kernel keeps a part of them in memory that it makes read-only then (between __start_ro_after_init and __end_ro_after_init). The switches and calls of the
security modules' hooks (security_hook_active_..., lsm_static_call_...) are set once at the start too, but the kernel leaves them in ordinary memory: they are named here. A layer refuses both kinds.
Not in the rules, so refused as well: the function tracer, kprobes, and programs of BPF that hang on a function. Their target is code that the kernel makes while it runs.

One line for each place, offsets from the kernel's first byte of code, hexadecimal, in rising order:
  J OFFSET LENGTH NOTHING JUMP NAME      N OFFSET LENGTH NAME (never)      C OFFSET NAME (static call)      T OFFSET NAME (static call at a function's end, or a trampoline)      F OFFSET (a function begins)
"""
from __future__ import annotations

import argparse
import bisect
import json
import re
import struct
import sys
from pathlib import Path

NOTHING = {2: bytes.fromhex("6690"), 5: bytes.fromhex("0f1f440000")}                       # x86_nops[] of the kernel (arch/x86/kernel/alternative.c)
NEVER = re.compile(r"security_hook_active_|__SC[KT]__lsm_static_call_")
FORMS = {b"\x1f\x8b\x08": "gzip", b"\xfd7zXZ\x00": "xz", b"\x28\xb5\x2f\xfd": "zstd"}


class Bad(Exception):
    pass


def unpacked(vmlinuz: bytes) -> bytes:
    """The ELF file inside a bzImage: setup header's payload_offset and payload_length (Documentation/arch/x86/boot.rst)."""
    if vmlinuz[:4] == b"\x7fELF":
        return vmlinuz
    if vmlinuz[0x202:0x206] != b"HdrS":
        raise Bad("no Linux kernel")
    start = ((vmlinuz[0x1f1] or 4) + 1) * 512 + struct.unpack_from("<I", vmlinuz, 0x248)[0]
    packed = vmlinuz[start:start + struct.unpack_from("<I", vmlinuz, 0x24c)[0]]
    form = next((f for magic, f in FORMS.items() if packed.startswith(magic)), None)
    if form == "gzip":
        import zlib
        out = zlib.decompressobj(31).decompress(packed)
    elif form == "xz":
        import lzma
        out = lzma.LZMADecompressor().decompress(packed)
    elif form == "zstd":
        import shutil
        import subprocess
        if not shutil.which("zstd"):
            raise Bad("the program zstd is not here")
        out = subprocess.run(["zstd", "-dcq"], input=packed[:-4], stdout=subprocess.PIPE, check=True).stdout      # the last four bytes are the length that the build adds
    else:
        raise Bad(f"packed in a way that is not known here: {packed[:6].hex()}")
    if out[:4] != b"\x7fELF":
        raise Bad("no ELF file came out")
    return out


class Kernel:
    def __init__(self, elf: bytes, system_map: str):
        self.elf = elf
        at, n = struct.unpack_from("<Q", elf, 0x28)[0], struct.unpack_from("<H", elf, 0x3c)[0]
        heads = [struct.unpack_from("<IIQQQQ", elf, at + 64 * i) for i in range(n)]
        self.parts = [(address, offset, size) for _, kind, _, address, offset, size in heads if address and kind != 8]                      # 8: NOBITS, nothing in the file
        rows = [line.split() for line in system_map.splitlines()]
        self.names = sorted((int(a, 16), name) for a, kind, name in rows)
        self.where = {name: address for address, name in reversed(self.names)}
        self.functions = {int(a, 16) for a, kind, name in rows if kind in "tTwW" and not name.startswith("__pfx_") and ".cold" not in name}     # without the padding before a function, and its split-off part
        self.text, self.end = self.where["_stext"], self.where["_etext"]

    def read(self, address: int, n: int) -> bytes:
        for start, offset, size in self.parts:
            if start <= address and address + n <= start + size:
                return self.elf[offset + address - start:offset + address - start + n]
        raise Bad(f"{address:#x} is not in the file")

    def table(self, name: str, form: str):
        """(address of the entry, its fields) of the list between __start_NAME and __stop_NAME."""
        start, stop, size = self.where["__start_" + name], self.where["__stop_" + name], struct.calcsize(form)
        if stop <= start or (stop - start) % size:
            raise Bad(f"the list {name} has {stop - start} bytes")
        yield from ((start + i, struct.unpack_from(form, data, i)) for data in [self.read(start, stop - start)] for i in range(0, stop - start, size))

    def name(self, address: int) -> str:
        i = bisect.bisect_right(self.names, (address, "\x7f")) - 1
        return self.names[i][1] + (f"+{address - self.names[i][0]:#x}" if address != self.names[i][0] else "")

    def is_code(self, address: int) -> bool:
        return self.text <= address < self.end


def rules(k: Kernel) -> list[tuple]:
    """(offset, letter, rest of the line) for every place in the code that lasts (.text; the code of the start is thrown away)."""
    out, seen = [], {}
    once = range(k.where["__start_ro_after_init"], k.where["__end_ro_after_init"])

    def add(address: int, letter: str, *rest) -> None:
        if seen.setdefault(address, (letter, rest)) == (letter, rest) and (address - k.text, letter, *rest) not in out[-1:]:
            out.append((address - k.text, letter, *rest))
        elif seen[address] != (letter, rest):
            raise Bad(f"two rules for {k.name(address)}: {seen[address]}, {(letter, rest)}")

    for at, (code, target, key) in k.table("__jump_table", "<iiq"):
        code, target, key = at + code, at + 4 + target, at + 8 + (key & ~3)
        if not k.is_code(code):
            continue
        there = k.read(code, 5)
        length = 2 if there[:1] == b"\xeb" or there[:2] == NOTHING[2] else 5 if there[:1] == b"\xe9" or there == NOTHING[5] else 0
        if not length:
            raise Bad(f"what is this at {k.name(code)}? {there.hex()}")
        jump = b"\xeb" + struct.pack("<b", target - code - 2) if length == 2 else b"\xe9" + struct.pack("<i", target - code - 5)
        if there[:length] not in (jump, NOTHING[length]):
            raise Bad(f"another jump than the list says at {k.name(code)}: {there.hex()}")
        name = k.name(key)
        if key in once or NEVER.match(name):
            add(code, "N", length, name)
        else:
            add(code, "J", length, NOTHING[length].hex(), jump.hex(), name)
    for at, (code, key) in k.table("static_call_sites", "<ii"):
        code, tail, name = at + code, key & 1, k.name(at + 4 + (key & ~3))
        if k.is_code(code):
            if k.read(code, 1) not in ((b"\xe9", b"\xc3") if tail else (b"\xe8",)):                                                      # "jcc" at a function's end would be six bytes long: none is in this kernel
                raise Bad(f"what is this at {k.name(code)}? {k.read(code, 5).hex()}")
            add(code, *(("N", 5, name) if NEVER.match(name) or at + 4 + (key & ~3) in once else ("T" if tail else "C", name)))
    for address, name in k.names:
        if name.startswith("__SCT__") and k.is_code(address):
            add(address, *(("N", 5, name) if NEVER.match(name) else ("T", name)))
    return sorted(out)


def lines(k: Kernel) -> list[str]:
    places = [f"{letter} {offset:x} {' '.join(str(x) for x in rest)}" for offset, letter, *rest in rules(k)]
    return places + [f"F {a - k.text:x}" for a in sorted(k.functions) if k.is_code(a)]


def explain(k: Kernel, audit: dict) -> dict:
    """For each thing of whole.py's audit: how many of the changed functions hold a switch or static call, and the fewest names that explain all of those."""
    holds: dict[str, set[str]] = {}
    for offset, letter, *rest in rules(k):
        holds.setdefault(k.name(k.text + offset).split("+")[0], set()).add(f"{rest[-1]}{' (never)' if letter == 'N' else ''}")
    out = {}
    for thing, r in audit.items():
        changed = {f.split(" ", 1)[1] for f in r["functions"] if " " in f and not f.startswith("(")}
        left, names = {f for f in changed if f in holds}, []
        while left:
            best = max({n for f in left for n in holds[f]}, key=lambda n: (sum(n in holds[f] for f in left), n)); names.append(best)
            left = {f for f in left if best not in holds[f]}
        out[thing] = {"functions": len(changed), "without a rule": sorted(f for f in changed if f not in holds), "explained by": names}
    return out


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("kernel", type=Path); p.add_argument("-o", "--out", type=Path); p.add_argument("--explain", type=Path)
    a = p.parse_args()
    try:
        k = Kernel(unpacked((a.kernel / "vmlinuz").read_bytes()), (a.kernel / "System.map").read_text())
        if a.explain:
            print(json.dumps(explain(k, json.loads(a.explain.read_text())), indent=1)); return 0
        said = lines(k)
    except Bad as e:
        sys.exit(f"rules: {e}")
    (a.out.write_text if a.out else sys.stdout.write)("\n".join(said) + "\n")
    count = {letter: sum(x[0] == letter for x in said) for letter in "JNCTF"}
    print(f"rules: {count['J']} switches, {count['N']} that never turn after the start, {count['C'] + count['T']} static calls, {count['F']} places that one may lead to", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
