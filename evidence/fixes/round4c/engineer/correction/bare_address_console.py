#!/usr/bin/env python3
"""COVER residual 1 (round 4c correction): a bare 0x<addr> after an earlycon/console UART name is an MMIO log console.

Adapted from the prover's repro/bare_address_console-current.txt. For each form: the real-Verifier verdict of the genuine
protected line with the word appended (honest, sealed boot, VIRTUAL TPM). Before the correction the bare-0x forms are
met_on_virtual_tpm (K-6 pass) - the same /dev/kmsg -> kernel-memory write primitive the 'mmio' spelling is gated for;
after, they are not_met (K-6 fail), while an 'io,' port, a named tty and a bare earlycon stay honest.
usage (tgos-lab, run against each tree's src): python3 -B bare_address_console.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))     # engineer/ holds the shared harness h.py
import h  # noqa: E402  shared harness (real Verifier on the genuine tgos-dev-protected line)

GROUPS = {
    "COUNTED after the fix (bare 0x = UPIO_MEM / mmio)": [
        "earlycon=uart8250,0x10000000", "console=uart8250,0x10000000", "console=uart,0x10000000",
        "earlycon=uart,0xfedc9000,115200"],
    "COUNTED already (mmio keyword)": [
        "earlycon=uart8250,mmio32,0x10000000", "console=uart,mmio32,0x10000000"],
    "honest / I-O port (must stay met)": [
        "earlycon=uart8250,io,0x3f8", "console=ttyS0,115200n8", "earlyprintk=serial,0x3f8", "earlycon=0x10000000"],
}
print(f"# tree src: {Path(h.kcmd.__file__).resolve()}")
for title, words in GROUPS.items():
    print(f"== {title}")
    for w in words:
        res = h.remote((), [w])                                  # append to the genuine protected line
        v, c = h.verdict(res), h.S.by_id(res)
        print(f"  {w:42} {v['state']:20} failing={v['failing']} K-6={c['K-6']['status']}")
