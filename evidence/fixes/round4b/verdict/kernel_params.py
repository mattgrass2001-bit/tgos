#!/usr/bin/env python3
"""Round 4b verdict engineer: every boot parameter the TGOS 0.1.1 kernel (7.3.5-ogc3.1.fc45, from localhost/tgos:dev2,
read-only) registers, read from the kernel's own tables - not from upstream source:

  __setup_start..__setup_end        struct obs_kernel_param {const char *str; int (*setup_func)(char *); int early;}
                                    (include/linux/init.h): __setup() and early_param() entries. init/main.c
                                    obsolete_checksetup() matches a non-early entry as a PREFIX of "name=value"
                                    (parameqn(line, p->str, strlen(p->str))); do_early_param() matches early ones by the
                                    exact name (parameq). '-' equals '_' in both.
  __start___param..__stop___param   struct kernel_param {const char *name; struct module *mod; ops; u16 perm; s8 level;
                                    u8 flags; union {void *arg;...}} (include/linux/moduleparam.h): built-in core/module
                                    parameters, matched by parse_one() with parameq().

The handler of each entry is named from System.map (nearest symbol at or below the address). The vmlinux is the
decompressed payload of the image's vmlinuz (stripped ELF; System.map gives the symbols).

usage: python3 kernel_params.py <dir with vmlinux and System.map>   (inside tgos-lab)
"""
from __future__ import annotations

import bisect
import struct
import sys
from pathlib import Path


def load(d: Path):
    elf = (d / "vmlinux").read_bytes()
    phoff, = struct.unpack_from("<Q", elf, 0x20)
    phentsize, phnum = struct.unpack_from("<HH", elf, 0x36)
    segs = []
    for i in range(phnum):
        p_type, _flags, p_offset, p_vaddr, _paddr, p_filesz, _memsz, _align = struct.unpack_from(
            "<IIQQQQQQ", elf, phoff + i * phentsize)
        if p_type == 1:
            segs.append((p_vaddr, p_offset, p_filesz))
    syms = []
    for line in (d / "System.map").read_text().splitlines():
        a, _t, name = line.split()[:3]
        syms.append((int(a, 16), name))
    syms.sort()
    by_name = {n: a for a, n in syms}
    return elf, segs, syms, by_name


def off(segs, va: int) -> int | None:
    for v, o, sz in segs:
        if v <= va < v + sz:
            return o + (va - v)
    return None


def cstr(elf, segs, va: int) -> str:
    o = off(segs, va)
    if o is None:
        return f"<unmapped {va:#x}>"
    end = elf.index(b"\x00", o)
    return elf[o:end].decode("latin-1")


def sym_at(syms, va: int) -> str:
    i = bisect.bisect_right(syms, (va, "￿")) - 1
    if i < 0:
        return f"{va:#x}"
    a, n = syms[i]
    return n if a == va else f"{n}+{va - a:#x}"


def main():
    d = Path(sys.argv[1])
    elf, segs, syms, by_name = load(d)
    start, end = by_name["__setup_start"], by_name["__setup_end"]
    print(f"# __setup table: {(end - start) // 24} entries ({start:#x}..{end:#x}); 'early' = early_param()")
    for va in range(start, end, 24):
        o = off(segs, va)
        s, fn, early = struct.unpack_from("<QQi", elf, o)
        print(f"setup\t{'early' if early else 'setup'}\t{cstr(elf, segs, s)}\t{sym_at(syms, fn) if fn else '(obsolete)'}")
    start, end = by_name["__start___param"], by_name["__stop___param"]
    print(f"# kernel_param table: {(end - start) // 40} entries ({start:#x}..{end:#x})")
    for va in range(start, end, 40):
        o = off(segs, va)
        name, _mod, ops, perm, level, flags = struct.unpack_from("<QQQHbB", elf, o)
        print(f"param\t{level}\t{cstr(elf, segs, name)}\t{sym_at(syms, ops)}")


if __name__ == "__main__":
    main()
