#!/usr/bin/env python3
"""Every parameter of every loadable module of an image, with the kernel's own flags, read from the .ko files (VIRTUAL lab, nothing is loaded).

kmod hands 'module.parameter=value' words of the kernel command line to a module when something loads it, so these words are command-line words as
well, but neither the kernel's built-in tables nor the sweep can show them. Flags (include/linux/moduleparam.h): HW = the value names a hardware
address, port or interrupt (module_param_hw): lockdown=integrity refuses it (LOCKDOWN_MODULE_PARAMETERS); UNSAFE = taints the kernel.

usage: module_params.py MODULES_DIR OUT.tsv        MODULES_DIR = <image>/usr/lib/modules/<kernel>
       module_params.py --compare OLD.tsv NEW.tsv  new and gone parameters, changed flags
       module_params.py --addresses FILE.tsv       parameters that sound like a hardware address but do not carry the HW flag
"""
import lzma
import re
import struct
import sys
from pathlib import Path

FLAGS = {1: "UNSAFE", 2: "HW"}


def sections(b: bytes):
    shoff, = struct.unpack_from("<Q", b, 0x28)
    shentsize, shnum, shstrndx = struct.unpack_from("<HHH", b, 0x3A)
    sh = [struct.unpack_from("<IIQQQQIIQQ", b, shoff + i * shentsize) for i in range(shnum)]
    names = sh[shstrndx][4]
    return [(b[names + s[0]:b.index(b"\0", names + s[0])].decode(), s) for s in sh]


def parameters(ko: Path):
    """(name, type, flags, description) of one module."""
    b = ko.read_bytes()
    if b[:6] == b"\xfd7zXZ\0":
        b = lzma.decompress(b)
    sec = sections(b)
    info = next((b[s[4]:s[4] + s[5]].split(b"\0") for n, s in sec if n == ".modinfo"), [])
    info = [x.decode("utf-8", "replace") for x in info if x]
    types = dict(x[9:].rsplit(":", 1) for x in info if x.startswith("parmtype=") and ":" in x)
    descr = dict(x[5:].split(":", 1) for x in info if x.startswith("parm=") and ":" in x)
    flags = {}
    at = next((i for i, (n, _) in enumerate(sec) if n == "__param"), None)
    if at is not None:
        data = sec[at][1]
        _, tab = next((n, s) for n, s in sec if s[1] == 2)                                  # .symtab
        strs = sec[tab[6]][1][4]
        for o in range(tab[4], tab[4] + tab[5], 24):
            name, _info, _other, shndx, value, _size = struct.unpack_from("<IBBHQQ", b, o)
            if shndx == at:
                sym = b[strs + name:b.index(b"\0", strs + name)].decode()
                if sym.startswith("__param_"):
                    flags[sym[8:]] = b[data[4] + value + 27]                               # struct kernel_param: name, mod, ops, u16 perm, s8 level, u8 flags
    for name in sorted({*types, *descr, *flags}):
        f = flags.get(name)
        yield name, types.get(name, "?"), "?" if f is None else "+".join(v for k, v in FLAGS.items() if f & k) or "-", re.sub(r"\s+", " ", descr.get(name, "")).strip()[:160]


def rows(f: str):
    return {(x[0], x[1]): x[2:] for x in (ln.split("\t") for ln in Path(f).read_text().splitlines() if ln and not ln.startswith("#"))}


def main(a: list[str]) -> int:
    if a[:1] == ["--compare"]:
        old, new = rows(a[1]), rows(a[2])
        mo, mn = {k[0] for k in old}, {k[0] for k in new}
        print(f"modules with parameters: {len(mo)} before, {len(mn)} now; gone: {sorted(mo - mn) or 'none'}; new: {sorted(mn - mo) or 'none'}")
        print(f"parameters: {len(old)} before, {len(new)} now")
        for k in sorted(old.keys() - new.keys()):
            print("  gone", ".".join(k), *old[k], sep="\t")
        for k in sorted(new.keys() - old.keys()):
            print("  new", ".".join(k), *new[k], sep="\t")
        for k in sorted(old.keys() & new.keys()):
            if old[k][:2] != new[k][:2]:
                print("  changed", ".".join(k), old[k][:2], "->", new[k][:2], sep="\t")
        return 0
    if a[:1] == ["--addresses"]:
        word = re.compile(r"phys|addr|\bmem(ory)? ?base|\bbase\b|iomem|mmio|\bport\b|\birq\b|@", re.I)
        n = 0
        for (m, p), (typ, flag, text) in sorted(rows(a[1]).items()):
            if "HW" not in flag and word.search(f"{p.replace('_', ' ')} {text}"):
                n += 1
                print(f"{m}.{p}\t{typ}\t{flag}\t{text}")
        print(f"# {n} of {len(rows(a[1]))}; with the HW flag: {sum('HW' in r[1] for r in rows(a[1]).values())}")
        return 0
    if len(a) != 2:
        sys.exit(__doc__)
    out = []
    files = sorted({f.name.split(".ko")[0].replace("-", "_"): f for f in Path(a[0]).rglob("*.ko*")}.items())
    for mod, f in files:
        out += ["\t".join((mod, *p)) for p in parameters(f)]
    Path(a[1]).write_text(f"# Parameters of the {len(files)} loadable modules of {Path(a[0]).name} (module_params.py)\n# module<TAB>parameter<TAB>type<TAB>flags<TAB>description\n"
                          + "\n".join(out) + "\n")
    print(f"{Path(a[0]).name}: {len(files)} modules, {len(out)} parameters")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
