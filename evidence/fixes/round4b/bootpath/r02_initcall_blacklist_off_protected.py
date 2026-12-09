"""R02: off TGOS protected lines (a user only has to delete tgos.mode=protected), a measured initcall_blacklist= that
switches off a GATING property is counted nowhere: K-6, IO-1, K-4 and MB-2 pass, the verdict is met.

  initcall_blacklist=kexec_core_sysctl_init  the late initcall that REGISTERS /proc/sys/kernel/kexec_load_disabled
      (kernel/kexec_core.c; System.map of the TGOS kernel: __initcall__kmod_kexec_core__..._kexec_core_sysctl_init7).
      do_sysctl_args() runs after the initcalls, so the measured sysctl.kernel.kexec_load_disabled=1 then fails with
      "Failed to set sysctl parameter ... parameter not found" (string in the TGOS kernel) and kexec stays ENABLED
      (CONFIG_KEXEC_FILE=y + CONFIG_KEXEC_SIG=y: kexec_file_load of any signed kernel, also under lockdown=integrity).
      K-4 passes: measured value "1", and the runtime value is None (the file does not exist), which K-4 accepts.
  initcall_blacklist=pci_iommu_init  the rootfs initcall that calls x86_init.iommu.iommu_init (intel_iommu_init /
      amd_iommu_init are not initcalls): no DMA remapping at all. IO-1 remote passes on the measured request
      (intel_iommu=on iommu.passthrough=0) unless the attester admits 0 IOMMU groups.

measured.ima_seal_params() classifies both as `protected_only` (security-relevant initcall), and K-6/MB-2 count
protected_only findings only when the line carries tgos.mode=protected. D-008 judges every other line "like any
distribution" with Epic's 12 + K-6, so this is the K-6 rule a distribution (or a TGOS user who left the marker out) is
judged by.

Run inside tgos-lab: python3 r02_initcall_blacklist_off_protected.py
"""
from __future__ import annotations

import dv_common as D
from dv_common import R, S

MARK = "tgos.mode=protected"


def show(tag, res):
    v = D.verdict_of(res)
    print(f"\n[{tag}] verdict={v['state']} failing={v['failing']} unverified={v['unverified']}")
    print(D.rows(res, ("K-4", "IO-1", "K-6", "MB-2", "PM-1", "PM-2")))


def main():
    h = D.make_harness()
    print("REMOTE: real Verifier, genuine tgos-dev-protected vector re-measured with the edited linux line")
    for tag, remove, append, rt_extra in (
        ("A: genuine line without tgos.mode=protected (D-008: judged like any distribution)", [MARK], [], {}),
        ("B: A + initcall_blacklist=kexec_core_sysctl_init; HONEST agent (kexec_load_disabled file absent: not "
         "reported)", [MARK], ["initcall_blacklist=kexec_core_sysctl_init"], {}),
        ("C1: A + initcall_blacklist=pci_iommu_init; HONEST agent reports 0 IOMMU groups", [MARK],
         ["initcall_blacklist=pci_iommu_init"], {"iommu_groups": 0, "iommu_domain_types": []}),
        ("C2: same line; attester (root) reports the usual 6 DMA groups", [MARK],
         ["initcall_blacklist=pci_iommu_init"], {"iommu_groups": 6, "iommu_domain_types": ["DMA"] * 6,
                                                 "dmar_or_ivrs_present": True}),
        ("D: control - the same words on the PROTECTED line", [],
         ["initcall_blacklist=kexec_core_sysctl_init,pci_iommu_init"], None),
    ):
        tf = D.edit_line(remove=remove, append=append)
        body = D.remeasure_tf(tf)[3]
        runtime = D.plain_runtime(body, **rt_extra) if rt_extra is not None else D.honest_remote_runtime(
            " ".join(append))
        show(tag, D.appraise_tf(h, tf, runtime))

    print("\nLOCAL (`tgos status`): K-4 with the kexec sysctl absent (collector: _int(missing file) -> None)")
    import test_cmdline_semantics as cs
    argv = [a for a in D.PROTECTED_ARGV if a != MARK] + ["initcall_blacklist=kexec_core_sysctl_init"]
    _, c, v = cs.appraise(argv, "local", kexec_load_disabled=None)
    print(f"verdict={v['state']} failing={v['failing']}")
    print(D.rows(c, ("K-4", "K-6", "MB-2", "PM-2")))


if __name__ == "__main__":
    main()
