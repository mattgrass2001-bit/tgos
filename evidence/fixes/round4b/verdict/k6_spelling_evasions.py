"""Round 4b verdict (DV-R04b class, found while reading each switch with its own parser): measured words whose EFFECT K-6 counts
but that the 'last value decides' reading of K-6 let through. Genuine tgos-dev-protected vector re-measured with the words
appended, REAL Verifier, honest TGOS 0.1.2 agent (dv_common.py of the round-4 review). Kernel semantics: the v7.3.5 sources in
fetch_sources*.log, quoted per case.

usage (tgos-lab): [TGOS_SRC=<tree>/src] python3 -B k6_spelling_evasions.py
"""
from __future__ import annotations

import sys

sys.path.insert(0, "/srv/tgos-lab/repo/evidence/fixes/round4/review/diff-verdict")
import dv_common as D                  # noqa: E402  (honours TGOS_SRC)
from dv_common import R                # noqa: E402

CASES = [
    ("rodata=off", "control: counted since round 4"),
    ("rodata=off rodata=x", "init/main.c set_debug_rodata(): an invalid value only warns, rodata_enabled stays false"),
    ("hardened_usercopy=off hardened_usercopy=x", "mm/usercopy.c parse_hardened_usercopy(): kstrtobool() fails, stays off"),
    ("init_on_alloc=0 init_on_alloc=x", "mm/mm_init.c early_init_on_alloc(): kstrtobool() fails, stays off"),
    ("debugfs=on debugfs=x", "fs/debugfs/inode.c debugfs_kernel(): an unknown value changes nothing"),
    ("proc_mem.force_override=always proc_mem.force_override=x", "fs/proc/base.c: lookup_constant() keeps the previous value"),
    ("efi=no_disable_early_pci_dma", "control: counted since round 4"),
    ("efi=no_disable_early_pci_dma,disable_early_pci_dma", "efi-stub-helper.c efi_parse_options(): within one value 'no_...' is "
     "tested last and wins, wherever it stands"),
    ("mitigations=off mitigations=auto", "kernel/cpu.c: 'off' cleared every attack vector; a later 'auto' does not restore them"),
    ("mitigations=off,", "kernel/cpu.c: 'off' is matched as a prefix"),
    ("mitigations=,no_user_kernel", "attack_vector_controls.rst: the global option may be empty"),
    ("acpi=off", "arch/x86/kernel/acpi/boot.c parse_acpi(): no ACPI tables, so no DMAR/IVRS and no IOMMU at all"),
    ("ohci1394_dma=early", "drivers/firewire/init_ohci1394_dma.c: FireWire peers may DMA to all memory from early boot on"),
    ("nointremap", "drivers/iommu/irq_remapping.c setup_nointremap(): no interrupt remapping"),
    ("setcpuid=ibrs_enhanced", "arch/x86/kernel/cpu/common.c parse_set_clear_cpuid(): clearcpuid='s counterpart"),
    ("noxsaves", "cpuid-deps.c: SHSTK depends on XSAVES, i.e. nousershstk"),
    ("container=x", "systemd virt.c detect_container(): PID 1's $container; ConditionKernelCommandLine= then reads PID 1's argv"),
    ("CREDENTIALS_DIRECTORY=/x", "systemd import-creds.c: PID 1's system credentials, i.e. systemd.set_credential="),
]


def main():
    h = D.make_harness()
    print(f"src under test: {D.SRC}")
    print(f"{'verdict':20} {'K-6':5} {'IO-1':5} words")
    for extra, why in CASES:
        res = R.appraise_vector(h, extra, runtime=D.honest_remote_runtime(extra))
        c = {x["id"]: x for x in res["checks"]}
        print(f"{D.verdict_of(res)['state']:20} {c['K-6']['status']:5} {c['IO-1']['status']:5} {extra}\n{'':33}{why}")


if __name__ == "__main__":
    main()
