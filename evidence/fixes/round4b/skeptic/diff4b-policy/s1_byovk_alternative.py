#!/usr/bin/env python3
"""Skeptic D4BP-1: does the attacker need the word at all?  The threat model's [OPEN] row "old, vulnerable signed kernel (BYOVK)" (docs/threat-model.md:154)
admits any kernel a well-known key signed.  Linux up to v6.13 has no SHA-256 check of AMD microcode patches at all (fetched amd.c: 0 hits in v6.12 and v6.13,
7 in v6.14), so the same forged patch loads there with NO word on the line.  Here: the genuine protected boot, its kernel replaced by "another signed
kernel" (a different Authenticode digest in PCR 4 and a different file digest in PCR 9) and a changed initrd, the genuine line unchanged.
REAL Verifier, sealed boot, simulated (VIRTUAL) TPM."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / "rerun"))
import h
S, tcg, ima = h.S, h.tcg, h.ima


def boot(append, swap_kernel, swap_initrd, remove=(), runtime=None):
    log_bytes, body = h.line(remove, append)
    log = tcg.parse(log_bytes)
    edits = {}
    if swap_kernel:
        k4 = [e for e in log.by_pcr(4) if e.type == tcg.EV_EFI_BOOT_SERVICES_APPLICATION][-1]
        edits[k4.index] = S.tcg_event(4, k4.type, k4.data, b"Authenticode image of another well-known-signed kernel, e.g. 6.11.4-301.fc41")
        k9 = [e for e in log.by_pcr(9) if "vmlinuz" in e.text()]
        print(f"   PCR 4 #{k4.index} (kernel) and PCR 9 {[e.index for e in k9]} re-measured")
        for e in k9:
            edits[e.index] = S.tcg_event(9, e.type, e.data, b"vmlinuz file of that kernel")
    if swap_initrd:
        for e in [e for e in log.by_pcr(9) if "initramfs" in e.text()]:
            edits[e.index] = S.tcg_event(9, e.type, e.data, b"initrd with an early cpio: forged AuthenticAMD.bin")
    log_bytes = S.rewrite(log_bytes, edits) if edits else log_bytes
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(h.VM), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(h.VM)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in h.REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    rt = h.honest_runtime(body, h.MARK in body); rt.update(runtime or {})
    return S.appraise(h.harness(), h.VM, log_bytes, pcrs, ima_bytes, runtime=rt)


old = {"kernel_release": "6.11.4-301.fc41.x86_64"}
taint = {"tainted": 4}                                   # TAINT_CPU_OUT_OF_SPEC, what an honest agent on that boot would report
for label, args, kw in (("control: genuine boot", ([], False, False), {}),
                        ("other signed kernel (BYOVK) + changed initrd, genuine line", ([], True, True), {"runtime": old}),
                        ("genuine kernel + changed initrd + microcode.amd_sha_check=off", (["microcode.amd_sha_check=off"], False, True), {}),
                        ("  the same, honest agent reports tainted=4 (CPU_OUT_OF_SPEC)", (["microcode.amd_sha_check=off"], False, True), {"runtime": taint})):
    h.show(label, boot(*args, **kw), ("K-1", "K-2", "K-3", "K-6", "MB-2", "PM-2"))
