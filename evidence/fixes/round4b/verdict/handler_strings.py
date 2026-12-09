#!/usr/bin/env python3
"""Round 4b verdict engineer: what each boot-parameter handler of the TGOS 0.1.1 kernel (7.3.5-ogc3.1.fc45, read-only
from localhost/tgos:dev2) compares its value with - the calls it makes (strcmp = exact, strncmp = prefix, kstrtobool,
match_token, strsep ...) and the string constants it loads, in code order - from the kernel's own machine code
(objdump of the decompressed vmlinux, symbols from System.map). Used to read each K-6 switch with its own parser
(review DV-R04b) without relying on upstream source.

usage: python3 handler_strings.py <dir with vmlinux and System.map> <handler symbol> ...
"""
from __future__ import annotations

import bisect
import re
import struct
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from kernel_params import cstr, load, off, sym_at  # noqa: E402

IMM = re.compile(r"\$0x(ffffffff[0-9a-f]{8})")
RIP = re.compile(r"# 0x(ffffffff[0-9a-f]{8})")
CALL = re.compile(r"\b(?:call|jmp)\s+0x(ffffffff[0-9a-f]{8})")


def printable(s: str) -> bool:
    return 0 < len(s) < 80 and all(32 <= ord(c) < 127 for c in s)


def main():
    d = Path(sys.argv[1])
    elf, segs, syms, by_name = load(d)
    addrs = [a for a, _ in syms]
    for name in sys.argv[2:]:
        if name not in by_name:
            print(f"=== {name}: not in System.map")
            continue
        start = by_name[name]
        i = bisect.bisect_right(addrs, start)
        end = next(a for a in addrs[i:] if a > start)
        dis = subprocess.run(["objdump", "-d", "--no-show-raw-insn", f"--start-address={start:#x}",
                              f"--stop-address={end:#x}", str(d / "vmlinux")], capture_output=True, text=True).stdout
        items = []
        for line in dis.splitlines():
            m = CALL.search(line)
            if m:
                tgt = sym_at(syms, int(m.group(1), 16))
                if not tgt.startswith(("__fentry__", "__x86_return_thunk", "__x86_indirect_thunk")) and \
                        not tgt.startswith(name):
                    items.append(f"call {tgt}")
                continue
            for rx in (IMM, RIP):
                m = rx.search(line)
                if m:
                    va = int(m.group(1), 16)
                    o = off(segs, va)
                    if o is not None:
                        s = cstr(elf, segs, va)
                        if printable(s):
                            items.append(repr(s))
                        else:
                            items.append(f"&{sym_at(syms, va)}")
        print(f"=== {name} ({start:#x}..{end:#x}, {end - start} bytes): " + " | ".join(items))


if __name__ == "__main__":
    main()
