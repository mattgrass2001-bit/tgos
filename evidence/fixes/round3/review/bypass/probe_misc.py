"""Misc probes: (A) kernel binary not pinned (BYOVK) - change the 3rd PCR4 app digest; (B) attester-field downgrade
airtightness - claim everything good in runtime, ensure runtime-basis checks still cannot PASS remotely; (C) K-5 with
a bare attester 'bpf active' claim (verifier-5 residual); (D) all protections present but tgos.mode absent."""
import hbuild as H
from tgos.eventlog import tcg

header, recs0 = H.load("tgos-dev-protected")


def copy_recs():
    return [dict(x, digests=dict(x["digests"]), data=x["data"]) for x in recs0]


# (A) BYOVK: replace the 3rd PCR4 application's Authenticode digest (a different, still-signed kernel GRUB loaded).
r = copy_recs()
pcr4 = [(i, x) for i, x in enumerate(r) if x["pcr"] == 4
        and x["type"] in (tcg.EV_EFI_BOOT_SERVICES_APPLICATION,)]
# third boot-services app = kernel (after shim, grub)
ki = pcr4[2][0]
r[ki] = dict(r[ki], digests={"sha1": bytes.fromhex("11" * 20), "sha256": bytes.fromhex("22" * 32)})
log = H.emit(header, r)
res = H.appraise(log, H.boot_aggregate_list(log))
vd, by = H.show(res, "(A) BYOVK: arbitrary (unpinned) kernel Authenticode digest in PCR4 #3")
print("    K-1 detail:", by["K-1"]["detail"][:200])

# (B) attester airtightness: a weak GENERAL boot, but attester claims every runtime fact is perfect.
hgen, rgen = H.load("tgos-dev-general")
good_rt = {"kernel_release": "7.3.5-ogc3.1.fc45.x86_64", "proc_cmdline": "", "lockdown": "integrity",
           "lsm": ["lockdown", "yama", "integrity", "selinux", "bpf", "landlock", "ipe"], "sig_enforce": True,
           "kexec_load_disabled": 1, "tainted": 0, "iommu_groups": 8, "iommu_domain_types": ["DMA-FQ"] * 8,
           "dmar_or_ivrs_present": True, "selinux": "enforcing", "virtualization": "kvm", "cpu_vendor": "GenuineIntel",
           "secure_boot_efivar": 1, "setup_mode_efivar": 0, "tpm_present": True, "tpm_version": 2}
genlog = H.emit(hgen, rgen)
res = H.appraise(genlog, H.boot_aggregate_list(genlog), mok_from="tgos-dev-general", runtime=good_rt)
vd, by = H.show(res, "(B) weak GENERAL boot + attester claims everything perfect")

# (C) K-5: protected cmdline WITH lsm=...,bpf, attester merely claims bpf active (no CONFIG proof).
li, ci, image, base = H.find_cmdline_idx(copy_recs())
r = copy_recs()
res = H.appraise(H.emit(header, r), H.boot_aggregate_list(H.emit(header, r)),
                 runtime={"lsm": ["bpf"], "kernel_release": "x", "virtualization": "kvm"})
vd, by = H.show(res, "(C) protected + attester claims lsm bpf active")
print("    K-5:", by["K-5"]["status"], by["K-5"]["basis"], "|", by["K-5"]["detail"][:140])

# (D) all protections, but drop tgos.mode=protected (general marker). Does verdict still meet?
r = copy_recs()
a = base.replace(" tgos.mode=protected", "").replace("tgos.mode=protected ", "")
r[li] = H.grub_ipl(8, b"grub_cmd: ", f"linux {image} {a}".encode())
r[ci] = H.grub_ipl(8, b"kernel_cmdline: ", f"{image} {a}".encode())
log = H.emit(header, r)
res = H.appraise(log, H.boot_aggregate_list(log))
vd, by = H.show(res, "(D) all protections present, tgos.mode removed")
