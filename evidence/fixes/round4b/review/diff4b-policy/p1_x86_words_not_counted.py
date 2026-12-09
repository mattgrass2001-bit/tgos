#!/usr/bin/env python3
"""Words the TGOS kernel reads with the x86 word parser and K-6 does not know (x86_words_in_vmlinux.txt)."""
import h
CONTROL = [[], ["clearcpuid=smep"], ["mitigations=off"], ["spec_rstack_overflow=microcode"]]
WORDS = [["microcode.amd_sha_check=off"], ["dis_ucode_ldr"], ["microcode=dis_ucode_ldr"], ["microcode=force_minrev,dis_ucode_ldr"]]
for where, remove in (("protected line", ()), ("without tgos.mode=protected", (h.MARK,))):
    print(f"== {where}: the REAL Verifier, honest sealed boot, VIRTUAL TPM")
    for append in CONTROL + WORDS:
        v, c = h.show("  + " + (" ".join(append) or "(nothing: control)"), h.remote(remove, append), ("K-6", "K-3", "MB-2", "PM-2"))
        if append in WORDS:
            print("      K-6 detail:", c["K-6"]["detail"][:150])
