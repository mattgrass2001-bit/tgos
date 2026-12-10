#!/usr/bin/env python3
"""Independent cross-check of the comparison's funcdiff.py on a chosen list of functions: disassemble each function of the old and
the new vmlinux (objdump, address range from System.map), replace every address by the symbol it points into, and compare.
  exact  = same instructions with symbol+offset for every address
  shape  = same instructions with the symbol only (offsets inside other objects may move when unrelated code changes)
usage: funcs_compare.py OLD_DIR NEW_DIR NAME...   (DIR holds vmlinux and System.map)"""
import bisect
import re
import subprocess
import sys
from pathlib import Path


def load_map(d: Path):
    syms = []
    for line in (d / "System.map").read_text().splitlines():
        a, t, n = line.split()[:3]
        syms.append((int(a, 16), t, n))
    syms.sort()
    return syms


def ranges(syms, name):
    out = []
    addrs = [a for a, _, _ in syms]
    for i, (a, t, n) in enumerate(syms):
        if n == name and t in "tT":
            j = bisect.bisect_right(addrs, a)
            while j < len(syms) and syms[j][0] == a:
                j += 1
            out.append((a, syms[j][0] if j < len(syms) else a + 0x1000))
    return out


def symname(syms, addrs, va, with_off):
    i = bisect.bisect_right(addrs, va) - 1
    if i < 0:
        return hex(va)
    a, _, n = syms[i]
    if n.startswith("__pfx_") and i + 1 < len(syms):
        n = syms[i + 1][2]
    return f"<{n}+{va - a:#x}>" if with_off and va != a else f"<{n}>"


def disasm(d: Path, syms, start, end, with_off):
    addrs = [a for a, _, _ in syms]
    r = subprocess.run(["objdump", "-d", "--no-show-raw-insn", "-M", "att", f"--start-address={start:#x}", f"--stop-address={end:#x}",
                        str(d / "vmlinux")], capture_output=True, text=True, check=True)
    out = []
    for line in r.stdout.splitlines():
        m = re.match(r"\s*([0-9a-f]+):\s+(.*)$", line)
        if not m:
            continue
        ins = m.group(2).split("#")[0].rstrip() if "#" in m.group(2) else m.group(2).rstrip()
        comment = m.group(2).split("#", 1)[1] if "#" in m.group(2) else ""
        ins = re.sub(r"\b(?:0x)?(ffffffff[0-9a-f]{8})\b", lambda x: symname(syms, addrs, int(x.group(1), 16), with_off), ins)
        tgt = re.search(r"0x(ffffffff[0-9a-f]{8})", comment)
        if tgt:                                   # rip-relative operand: the displacement changes, the target is what counts
            ins = re.sub(r"-?0x[0-9a-f]+\(%rip\)", symname(syms, addrs, int(tgt.group(1), 16), with_off) + "(%rip)", ins)
        ins = re.sub(r"\s+", " ", ins)
        if ins in ("int3", "nop") or ins.startswith(("nopl", "nopw", "cs nopw", "xchg %ax,%ax", "data16")):
            continue
        out.append(ins)
    return out


def main():
    old, new = Path(sys.argv[1]), Path(sys.argv[2])
    so, sn = load_map(old), load_map(new)
    for name in sys.argv[3:]:
        ro, rn = ranges(so, name), ranges(sn, name)
        if not ro or not rn:
            print(f"{name:42s} old {len(ro)} copies, new {len(rn)} copies: {'ONLY NEW' if rn else 'ONLY OLD' if ro else 'in neither'}")
            continue
        res = []
        for k, ((a0, e0), (a1, e1)) in enumerate(zip(ro, rn)):
            x0, x1 = disasm(old, so, a0, e0, True), disasm(new, sn, a1, e1, True)
            s0, s1 = disasm(old, so, a0, e0, False), disasm(new, sn, a1, e1, False)
            res.append("exact same" if x0 == x1 else "same shape" if s0 == s1 else "CHANGED")
            res[-1] += f" ({len(s0)}->{len(s1)} instr)"
        extra = "" if len(ro) == len(rn) else f" [copies old {len(ro)} new {len(rn)}]"
        print(f"{name:42s} " + "; ".join(res) + extra)


main()
