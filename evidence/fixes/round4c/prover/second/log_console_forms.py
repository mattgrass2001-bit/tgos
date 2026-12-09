#!/usr/bin/env python3
"""Prover (round 4c, second proof): RESIDUAL 1 - does K-6 read earlyprintk=/earlycon=/console= as the TGOS kernel does?

kernel_maps() is my own port of the kernel's parsers, written from the machine code of the TGOS kernel (kdis.py output in
kdis_log_console.txt), not from the engineer's text: the command-line address the kernel maps as memory, or None.
  earlyprintk=      setup_early_printk(): compares 'mmio32' at EVERY CHARACTER of the value (inc %rbx; jmp), so the word need not
                    start at a comma; early_mmio_serial_init() skips one ',' and maps the number if it starts with '0x'.
  earlycon=, console= (alias)   setup_earlycon(): a table name, then ',', then uart_parse_earlycon(): mmio, mmio16, mmio32,
                    mmio32be, mmio32native + ',' or a bare '0x' = memory; 'io,' = port; anything else = no address.
The same word is then appended to the genuine TGOS 0.1.1 protected line and appraised by the REAL Verifier (honest sealed boot,
VIRTUAL TPM; harness of the round-4b reviewer, evidence/fixes/round4b/review/diff4b-policy/h.py).
usage (tgos-lab): PYTHONPATH=<tree>/src python3 -B log_console_forms.py"""
import re
import sys
from pathlib import Path

sys.path.insert(0, "/srv/tgos-lab/repo/evidence/fixes/round4b/review/diff4b-policy")
import h  # noqa: E402

NAMES = ("xenboot", "uart", "ns16550a", "ns16550", "uart8250", "palmchip", "efifb")     # earlycon_table.py: the TGOS kernel's table


def number(s: str, base: int) -> int:
    """lib/vsprintf.c simple_strtoull(): base 0 = 0x hex / 0 octal / decimal, stops at the first other character."""
    if base in (0, 16) and re.match("0[xX][0-9a-fA-F]", s):
        s, base = s[2:], 16
    elif base == 0:
        base = 8 if s[:1] == "0" else 10
    m = re.match({8: "[0-7]*", 10: "[0-9]*", 16: "[0-9a-fA-F]*"}[base], s).group()
    return int(m, base) & 0xFFFFFFFFFFFFFFFF if m else 0


def kernel_maps(key: str, v: str) -> int | None:
    if key == "earlyprintk":
        i = 0
        while i < len(v):
            if v.startswith("mmio32", i):
                i += 6
                j = i + 1 if v[i:i + 1] == "," else i
                if v.startswith("0x", j):
                    return number(v[j:], 16)
            if v.startswith("serial", i):
                i += 11 if v.startswith(",ttyS", i + 6) else 6
            if v.startswith("pciserial", i):
                i += 9
            i += 1
        return None
    for name in NAMES:
        if not v.startswith(name):
            continue
        rest = v[len(name):]
        if rest[:1] != ",":
            continue
        rest = rest[1:]
        for kw in ("mmio,", "mmio16,", "mmio32,", "mmio32be,", "mmio32native,"):
            if rest.startswith(kw):
                return number(rest[len(kw):], 0)
        if rest.startswith("0x"):
            return number(rest, 0)
        return None
    return None


FORMS = ["earlyprintk=mmio32,0x10000000", "earlyprintk=mmio32,0x10000000,nocfg,keep",
         # the kernel's loop finds 'mmio32' anywhere in the value
         "earlyprintk=xmmio32,0x10000000,nocfg,keep", "earlyprintk=.mmio32,0x10000000,nocfg,keep",
         "earlyprintk=keepmmio32,0x10000000", "earlyprintk=x=mmio320x10000000", "earlyprintk=keep:mmio320x10000000",
         "earlyprintk=serial,0x3f8", "earlyprintk=serial,ttyS0,115200", "earlyprintk=vga", "earlyprintk=efi,keep",
         "earlycon=uart8250,0x10000000", "console=uart8250,0x10000000", "console=uart,0x10000000", "earlycon=ns16550a,0x10000000",
         "earlycon=uart8250,mmio,0x10000000", "console=uart,mmio32be,0x10000000", "earlycon=uart,mmio16,268435456",
         "earlycon=uart8250,0X10000000", "earlycon=uart8250,io,0x3f8", "console=uart8250,io,0x3f8", "earlycon=0x10000000",
         "console=ttyS0,115200n8", "console=tty0", "earlycon", "earlycon=efifb"]

if __name__ == "__main__":
    print(f"# cmdline.py: {Path(h.kcmd.__file__).resolve()}")
    print(f"{'word':48} {'kernel maps':>12}  {'verdict (REAL Verifier)':24} K-6")
    bad = 0
    for w in FORMS:
        k, _, v = w.partition("=")
        addr = kernel_maps(k, v) if v else None
        res = h.remote((), [w])
        st, k6 = h.verdict(res)["state"], h.S.by_id(res)["K-6"]["status"]
        wrong = (addr is not None) != (k6 == "fail")
        bad += wrong
        print(f"{w:48} {hex(addr) if addr is not None else '-':>12}  {st:24} {k6}{'   <-- K-6 and the kernel disagree' if wrong else ''}")
    print(f"disagreements: {bad} of {len(FORMS)}")
