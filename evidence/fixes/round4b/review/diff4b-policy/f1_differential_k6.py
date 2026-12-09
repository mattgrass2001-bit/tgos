#!/usr/bin/env python3
"""Differential fuzz of K-6/K-4/IO-1 inputs: lines that the pre-round-4b tree failed and the current tree passes (regressions).
Usage: f1_differential_k6.py gen|judge <file>   (judge runs with either tree on PYTHONPATH and writes one JSON verdict per line)"""
import json, random, sys

NAMES = ("selinux enforcing nokaslr init rdinit rd.break systemd.debug_shell rd.systemd.debug_shell systemd.break rd.systemd.break "
         "rd.shell kgdboc kgdbwait kgdbcon kdb.x ekgdboc kgdbts ima_appraise nosmep nosmap nosmapx rodata memmap mem vfio_pci.ids "
         "vfio.enable_unsafe_noiommu_mode vfio_pci.disable_denylist proc_mem.force_override mitigations clearcpuid nousershstk "
         "hardened_usercopy init_on_alloc debugfs efi iommu intel_iommu amd_iommu iommu.passthrough iommu.strict initcall_blacklist "
         "driver_async_probe ima ima_hash ima_template ima_template_fmt evm elfcorehdr lockdown module.sig_enforce "
         "sysctl.kernel.kexec_load_disabled sysctl/kernel/kexec_load_disabled sysctl..kernel.kexec_load_disabled lsm bootconfig "
         "systemd.unit systemd.mask emergency s 1 -b -s single SYSTEMD_X LD_PRELOAD mount.usr rd.cmdline systemd.setenv "
         "tgos.mode foo").split()
VALUES = ["", "0", "1", "off", "on", "OFF", "Off", "no", "n", "N", "y", "never", "always", "auto", "x", "off,", "auto,nosmt", "off,x",
          "noruntime", "no_disable_early_pci_dma", "disable_early_pci_dma", "disable_early_pci_dma,no_disable_early_pci_dma",
          "no_disable_early_pci_dma,disable_early_pci_dma", "pt", "nopt", "force_isolation", "init_ima", "pci_iommu_init",
          "kexec_core_sysctl_init", "acpi_cpufreq_init", "acpi_cpufreq_init,tpm_init", "foo_init", "integrity", "confidentiality",
          "sha1", "sha256", "SHA256", "ima", "d|n", "d-ng|n-ng", "fix", "log", "00", "0x0", "0x1", "protected", "true", "false", "4G",
          "/bin/sh", "ttyS0", "*", "lockdown,yama,bpf", "yama"]
BASE = ("(hd0,gpt3)/boot/vmlinuz root=UUID=1 ro lockdown=integrity module.sig_enforce=1 sysctl.kernel.kexec_load_disabled=1 "
        "intel_iommu=on amd_iommu=force_isolation iommu.passthrough=0 iommu.strict=1 lsm=lockdown,yama,integrity,selinux,bpf")


def gen(n, seed=4242):
    r = random.Random(seed)
    for _ in range(n):
        toks = []
        for _ in range(r.randint(1, 3)):
            k = r.choice(NAMES)
            if r.random() < .2:
                k = k.replace("_", "-", r.randint(1, 2))
            if r.random() < .05:
                k = k.upper()
            t = k if r.random() < .25 else k + "=" + r.choice(VALUES)
            toks += [t] if r.random() < .8 else [k + "=" + r.choice(VALUES), t]
        if r.random() < .1:
            toks.insert(r.randint(0, len(toks)), "--")
        if r.random() < .06:
            toks[-1] = '"' + toks[-1] + '"'
        base = BASE.split()
        if r.random() < .5:
            base.append("tgos.mode=protected")
        if r.random() < .2:
            base.insert(1, toks.pop(0))
        yield " ".join(base + toks)


if sys.argv[1] == "gen":
    json.dump(list(gen(int(sys.argv[3]))), open(sys.argv[2], "w"))
else:
    from tgos.policy import checks, measured, cmdline as kcmd
    from tgos.policy.checks import EvalContext, RuntimeState, evaluate
    from tgos.policy.measured import MeasuredBoot
    from tgos.policy.wellknown import WellKnownKeys
    wk = WellKnownKeys.load()
    allow = measured.grub_allowlist_for(wk)
    measured.grub_allowlist_for = lambda w: allow
    out = []
    for ln in json.load(open(sys.argv[2])):
        cmd = kcmd.parse(ln)
        mb = MeasuredBoot(bootloader="grub", kernel_loads=1, kernel_cmdline=cmd, secure_boot=True)
        ctx = EvalContext(mode="remote", tpm_trust="physical", ek_ok=True, ak_bound=True, quote_ok=True, log_bound=True, boot_seal="ok")
        rt = RuntimeState(kernel_release="7.3.5", lockdown="integrity", lsm=["lockdown", "bpf"], iommu_groups=4,
                          iommu_domain_types=["DMA"] * 4, dmar_or_ivrs_present=True)
        c = {x.id: x.status for x in evaluate(mb, rt, wk, ctx)}
        # MB-2 as far as the line decides it (the rest of the log is absent here)
        seal = measured.ima_seal_params(cmd)
        mb2 = bool(kcmd.integrity_problems(cmd) or seal.disables or (cmd.protected and (seal.weakens or seal.protected_only)))
        out.append({i: c[i] for i in ("K-2", "K-3", "K-4", "K-5", "K-6", "IO-1")} | {"MB-2line": "fail" if mb2 else "pass"})
    json.dump(out, open(sys.argv[3], "w"))
