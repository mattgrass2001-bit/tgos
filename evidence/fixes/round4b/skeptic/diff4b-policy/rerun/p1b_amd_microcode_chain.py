#!/usr/bin/env python3
"""The whole chain of microcode.amd_sha_check=off: a DIFFERENT initrd (where the kernel takes CPU microcode from) plus the one word.

GRUB measures the initrd's bytes into PCR 9 and nothing compares them with a reference, so root can prepend an early cpio with
kernel/x86/microcode/AuthenticAMD.bin. The kernel's SHA-256 allowlist of AMD patches (phashes[], p1_kernel_proof.txt) is what keeps
a patch that AMD did not publish from being loaded; the word switches it off. Here the genuine protected boot is re-measured with a
changed initrd digest and the word: REAL Verifier, honest sealed boot, honest agent, VIRTUAL TPM."""
import hashlib
import h
S, tcg, ima = h.S, h.tcg, h.ima


def boot(append, initrd_payload=None, remove=()):
    log_bytes, body = h.line(remove, append)
    if initrd_payload is not None:
        evs = [e for e in tcg.parse(log_bytes).by_pcr(9) if "initramfs" in e.text()]
        assert len(evs) == 1, [e.text() for e in evs]
        log_bytes = S.rewrite(log_bytes, {evs[0].index: S.tcg_event(9, tcg.EV_IPL, evs[0].data, initrd_payload)})
    ima_bytes = S.ima_with_boot_aggregate(S.raw_ima(h.VM), S.aggregate(log_bytes))
    pcrs = S.quoted_pcrs(h.VM)
    pcrs.update({p: v for p, v in tcg.parse(log_bytes).replay("sha256").items() if p in h.REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return S.appraise(h.harness(), h.VM, log_bytes, pcrs, ima_bytes, runtime=h.honest_runtime(body, h.MARK in body))


EVIL = b"early cpio: kernel/x86/microcode/AuthenticAMD.bin (a patch AMD never published) + the genuine initramfs"
for label, args in (("control: genuine initrd, genuine line", ([],)),
                    ("changed initrd, genuine line", ([], EVIL)),
                    ("changed initrd + microcode.amd_sha_check=off", (["microcode.amd_sha_check=off"], EVIL)),
                    ("the same without tgos.mode=protected", (["microcode.amd_sha_check=off"], EVIL, (h.MARK,))),
                    ("changed initrd + microcode.amd_sha_check=offline (prefix)", (["microcode.amd_sha_check=offline"], EVIL)),
                    ("changed initrd + clearcpuid=smep (counted: the same kernel taint)", (["clearcpuid=smep"], EVIL))):
    h.show(label, boot(*args), ("K-1", "K-2", "K-3", "K-6", "MB-2"))
