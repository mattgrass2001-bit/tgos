#!/usr/bin/env python3
"""Round 4b verdict (DV-R04b): which boot parameters of the TGOS 0.1.1 kernel (7.3.5-ogc3.1.fc45) K-6 and IO-1 count, checked
against the kernel's own tables instead of a hand-copied list.

  1. Every early_param() of arch/x86/kernel/cpu/bugs.c, arch/x86/mm/pti.c and kernel/cpu.c's mitigations= (v7.3.5 source) is in
     the kernel's __setup table, and every value its handler compares (string constants of the handler's machine code) is run
     through kcmd.k6_findings(): COUNTED or not. A switch the code does not know would show up here.
  2. The other words that switch off or bypass what a counted word protects.
  3. Security-relevant parameters reviewed and deliberately not counted, with the reason.

usage (tgos-lab): PYTHONPATH=/srv/tgos-lab/repo/src python3 -B k6_param_review.py /srv/tgos-lab/r4b-verdict/kernel \
                      /srv/tgos-lab/r4b-verdict/src
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from tgos.policy import cmdline as kcmd  # noqa: E402

BASE = "root=UUID=x rw lockdown=integrity"


def counted(word: str, protected: bool = False) -> bool:
    cmd = kcmd.parse(f"/vmlinuz {BASE} {word}" + (" tgos.mode=protected" if protected else ""))
    return bool(kcmd.k6_findings(cmd).gating)


def main():
    kdir, src = Path(sys.argv[1]), Path(sys.argv[2])
    table = {}
    for line in (HERE / "kernel_params.txt").read_text().splitlines():
        f = line.split("\t")
        if f[0] in ("setup", "param"):
            table.setdefault(f[2].rstrip("="), (f[0] + ("/" + f[1] if f[0] == "setup" else ""), f[3]))
    print(f"kernel tables: {len(table)} distinct names; K-6 module: {kcmd.__file__}")

    print("\n== 1. CPU-vulnerability switches (bugs.c, pti.c): every value the handler compares ==")
    missing = []
    for f in ("arch_x86_kernel_cpu_bugs.c", "arch_x86_mm_pti.c"):
        text = (src / f"linux-v7.3.5_{f}").read_text()
        for name, handler in re.findall(r'early_param\("([^"]+)",\s*(\w+)\)', text):
            kind, sym = table.get(name, ("NOT IN THE TGOS KERNEL", "?"))
            out = subprocess.run([sys.executable, "-B", str(HERE / "handler_strings.py"), str(kdir), handler],
                                 capture_output=True, text=True).stdout
            values = [v for v in re.findall(r"'([^']*)'", out) if v]
            row = [f"{name}{'' if counted(name) else ' (bare)'}: "
                   + ("COUNTED whatever the value" if counted(name) and counted(name + "=1") else "bare word not counted")]
            row += [f"{name}={v}: {'COUNTED' if counted(f'{name}={v}') else '-'}" for v in values]
            print(f"  [{kind} {sym}] " + "; ".join(row[0:1] if not values else row[1:]))
            if not (counted(name) or any(counted(f"{name}={v}") for v in values)):
                missing.append(name)
    print(f"  switches without any counted value: {missing} (l1d_flush=on only opts in to an extra flush)")
    print("  mitigations= (kernel/cpu.c): " + "; ".join(
        f"{v or '(empty)'}: {'COUNTED' if counted('mitigations=' + v) else '-'}" for v in
        ("off", "off,", "offline", "off,no_cross_thread", "auto", "auto,nosmt", "", "auto,no_user_kernel", "auto,no_user_user",
         "auto,no_guest_host", "auto,no_guest_guest", "auto,no_cross_thread", ",no_cross_thread")))

    print("\n== 2. Other words with the effect of a counted one ==")
    for word, why in (
            ("noefi", "efi.c setup_noefi(): disable_runtime, i.e. efi=noruntime"),
            ("norandmaps", "mm/memory.c disable_randmaps(): randomize_va_space = 0"),
            ("sysctl.kernel.randomize_va_space=0", "the same as a measured sysctl"),
            ("sysctl.kernel.randomize_va_space=1", "brk not randomised"),
            ("ibt=off", "cet.c ibt_setup(): setup_clear_cpu_cap(X86_FEATURE_IBT), i.e. clearcpuid=ibt"),
            ("ibt=warn", "ibt_fatal = false: a violation only warns"),
            ("setcpuid=ibrs_enhanced", "common.c parse_set_clear_cpuid(): clearcpuid='s counterpart"),
            ("noxsave", "cpuid-deps.c: XSAVES, SHSTK depend on it, i.e. nousershstk"), ("noxsaves", "SHSTK depends on it"),
            ("ohci1394_dma=early", "init_ohci1394_dma.c (CONFIG_PROVIDE_OHCI1394_DMA_INIT=y): early FireWire DMA"),
            ("nointremap", "irq_remapping.c: no interrupt remapping"), ("intremap=off", "same"),
            ("intremap=nosid", "no source-id check"),
            ("acpi=off", "acpi/boot.c parse_acpi(): no DMAR/IVRS, no IOMMU (IO-1 fails as well)"),
            ("debug_core.kgdb_use_con=1", "kgdbcon as a module parameter"),
            ("kvm.nx_huge_pages=off", "kvm/mmu/mmu.c set_nx_huge_pages() (module kvm, read from /proc/cmdline by modprobe)"),
            ("kvm_intel.vmentry_l1d_flush=never", "kvm/vmx/vmx.c vmentry_l1d_flush_parse()")):
        name = word.split("=")[0]
        where = table.get(name) or table.get(name.replace("kvm_intel", "kvm-intel")) or ("x86 word / module / sysctl", "")
        print(f"  {'COUNTED' if counted(word) else 'NOT COUNTED'}  {word:38} [{where[0]} {where[1]}] {why}")
    for word, why in (("--unit x", "init/main.c unknown_bootoption(): argv of PID 1"), ("--confirm", "unique prefix"),
                      ("container=x", "environment of PID 1: detect_container()"),
                      ("CREDENTIALS_DIRECTORY=/x", "environment of PID 1: import_credentials()")):
        print(f"  {'COUNTED' if counted(word, True) else 'NOT COUNTED'}  {word:38} [protected lines only] {why}")

    print("\n== 3. Reviewed and not counted ==")
    for names, why in (
            ("lockdown module.sig_enforce lsm security", "judged by K-3, K-2 and K-5"),
            ("iommu intel_iommu amd_iommu amd_iommu_intr amd_iommu_dump iommu.strict iommu.passthrough iommu.forcedac",
             "IO-1 accepts only listed spellings; K-6 also counts the weakening ones"),
            ("ima ima_hash ima_template ima_template_fmt ima_policy ima_tcb ima_appraise_tcb evm initcall_blacklist "
             "driver_async_probe elfcorehdr", "measured.ima_seal_params() (K-6, MB-2)"),
            ("l1d_flush nosmt", "switch a protection on"),
            ("tsx", "tsx=on only enables the TSX feature (emulators use it); its mitigation is tsx_async_abort="),
            ("intel_idle.ibrs_off", "IBRS off while a CPU idles; not a mitigation switch"),
            ("msr.allow_writes", "/dev/cpu/*/msr writes are closed by lockdown=integrity (K-3)"),
            ("iomem", "/dev/mem is closed by lockdown=integrity (K-3)"),
            ("acpi_rsdp efivar_ssdt", "ignored under lockdown=integrity (LOCKDOWN_ACPI_TABLES)"),
            ("crashkernel kho kho_scratch liveupdate", "need kexec, which K-4 requires to be disabled"),
            ("trace_event kprobe_event ftrace trace_options tp_printk", "tracing that root can start at run time as well"),
            ("pci", "pci=disable_acs_redir=/config_acs= affect device-to-device traffic, not host memory; noaer, realloc, "
                    "nomsi ... are hardware workarounds"),
            ("ivrs_ioapic ivrs_hpet ivrs_acpihid", "corrections for broken IVRS tables"),
            ("randomize_kstack_offset slab_merge slub_merge page_alloc.shuffle stack_guard_gap no_hash_pointers hash_pointers "
             "vsyscall noexec32 init_pkru nopku kfence.sample_interval", "general hardening switches: no counted word has their "
             "effect and no counted check rests on them (candidates if the lead wants K-6 to be a full hardening profile)"),
            ("split_lock_detect preempt", "performance words in honest configurations"),
            ("usbcore.authorized_default firmware_class.path", "userspace policy; root can change it at run time")):
        known = [n for n in names.split() if n in table]
        absent = [n for n in names.split() if n not in table]
        print(f"  {', '.join(known)}{' (not in this kernel: ' + ', '.join(absent) + ')' if absent else ''}\n      {why}")


if __name__ == "__main__":
    main()
