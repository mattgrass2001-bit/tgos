#!/usr/bin/env python3
"""Words with exactly the effect of a word K-6 counts (kernel machine code and source: p1_kernel_proof.txt), not counted themselves."""
import h
PAIRS = [("nointremap", ["noapic", "nosmp", "maxcpus=0"], "enable_IR_x2apic(): 'Not enabling interrupt remapping due to skipped IO-APIC setup'"),
         ("init_on_alloc=0", ["page_poison=1", "page_poison=on"], "mem_debugging_and_hardening_init(): page poisoning clears init_on_alloc"),
         ("spec_rstack_overflow=microcode", ["dis_ucode_ldr", "microcode=dis_ucode_ldr"], "no microcode update: SRSO, GDS, TSA, RFDS, SRBDS 'Vulnerable: No microcode'")]
for counted, words, why in PAIRS:
    print(f"== counted: {counted}; {why}")
    for w in [counted] + words:
        for remove in ((), (h.MARK,)):
            h.show(f"  {w} ({'general' if remove else 'protected'} line)", h.remote(remove, [w]), ("K-6", "IO-1"))
