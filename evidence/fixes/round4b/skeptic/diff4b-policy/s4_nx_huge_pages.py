#!/usr/bin/env python3
"""Skeptic D4BP-4: K-6 against the kernel's own reading of kvm.nx_huge_pages=.
kernel_reads() is a port of set_nx_huge_pages() (Linux v7.3.5 arch/x86/kvm/mmu/mmu.c, /srv/tgos-lab/r4b-verdict/src): sysfs_streq() is an exact,
case-sensitive comparison (one trailing newline tolerated), in the order off, force, auto, never, and only then kstrtobool()."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / "rerun"))
import h


def kernel_reads(v):
    if v == "off": return "off"
    if v == "force": return "ON"
    if v == "auto": return "ON if the CPU needs it"
    if v == "never": return "off (permanently)"
    b = h.kcmd.kstrtobool(v)
    return {True: "ON", False: "off", None: "rejected (default auto stays)"}[b]


BASE = "/vmlinuz root=UUID=x rw "
wrong = []
print(f"{'kvm.nx_huge_pages=':22}{'kernel (7.3.5)':32}K-6")
for v in ("force", "auto", "on", "1", "y", "true", "enabled", "x", "off", "never", "0", "n", "no", "false", "disabled", "FORCE", "Force", "OFF", "Never"):
    g = h.kcmd.k6_findings(h.kcmd.parse(BASE + f"kvm.nx_huge_pages={v}")).gating
    k = kernel_reads(v)
    bad = bool(g) != k.startswith("off")
    if bad:
        wrong.append(v)
    print(f"  {v:20}{k:32}{'COUNTED' if g else '-'}{'   <-- K-6 says the opposite of the kernel' if bad and k.startswith('ON') else '   (not counted although it switches the mitigation off)' if bad else ''}")
print("values where K-6 and the kernel disagree:", wrong)
print("\nREAL Verifier (VIRTUAL TPM), the madaidan/Kicksecure hardening block on the genuine lines:")
block = ["spectre_v2=on", "spec_store_bypass_disable=on", "tsx=off", "tsx_async_abort=full,nosmt", "mds=full,nosmt", "l1tf=full,force", "nosmt=force",
         "kvm.nx_huge_pages=force"]
for label, words in (("the block without kvm.nx_huge_pages=force", block[:-1]), ("the whole block", block)):
    for remove in ((), (h.MARK,)):
        v, c = h.show(f"  {label} ({'other' if remove else 'protected'} line)", h.remote(remove, words), ("K-6",))
print("  K-6 detail:", c["K-6"]["detail"][:200])
print("  remediation:", c["K-6"]["remediation"][:200])
