#!/usr/bin/env python3
"""TGOS 0.1.8 base move, plan step 3: the configuration of the old and the new kernel.

  python3 -B -I kconfig.py OLD_CONFIG NEW_CONFIG

1. every option that changed, appeared or went away ("n" = "# CONFIG_X is not set" or absent);
2. the options that matter for TGOS (WATCH below: the list of the plan and of the task, the config facts that
   image/build/gen-kargs.py and src/tgos/policy/measured.py rely on), old and new, changed ones marked "<<".
"""
import re
import sys
from pathlib import Path

WATCH = re.compile(r"^(LSM|DEFAULT_SECURITY_.*|SECURITY.*|LOCK_DOWN.*|MODULE_SIG.*|MODULE_UNLOAD|MODULE_FORCE_LOAD|MODULE_FORCE_UNLOAD|IMA.*|EVM.*"
                   r"|IPE.*|INTEGRITY.*|BPF_LSM|BPF_SYSCALL|BPF_JIT.*|BPF_UNPRIV_DEFAULT_OFF|KEXEC.*|CRASH_DUMP|CRASH_HOTPLUG|INTEL_IOMMU.*"
                   r"|AMD_IOMMU.*|IOMMU_DEFAULT_.*|IOMMU_SUPPORT|IOMMU_DMA|IOMMUFD|IRQ_REMAP|CMDLINE.*|BOOT_CONFIG.*|RANDOMIZE_.*|STRICT_.*"
                   r"|IO_STRICT_DEVMEM|INIT_ON_.*|DEBUG_FS.*|DEVMEM|DEVPORT|DEVKMEM|PROC_KCORE|KALLSYMS.*|TCG_.*|TCG_TPM.*|HW_RANDOM_TPM|TRUSTED_KEYS.*"
                   r"|EFI|EFI_.*|EFIVAR_FS|KGDB.*|KDB.*|MICROCODE.*|SYSTEM_TRUSTED_KEY.*|SYSTEM_BLACKLIST.*|SYSTEM_EXTRA_CERTIFICATE.*"
                   r"|SYSTEM_REVOCATION.*|SECONDARY_TRUSTED_KEYRING.*|LOAD_UEFI_KEYS|LOAD_IPL_KEYS|INTEGRITY_PLATFORM_KEYRING|INTEGRITY_MACHINE_KEYRING"
                   r"|HIBERNATION|HARDENED_USERCOPY.*|STACKPROTECTOR.*|FORTIFY_SOURCE|SLAB_FREELIST.*|SHUFFLE_PAGE_ALLOCATOR|PAGE_TABLE_ISOLATION"
                   r"|MITIGATION_.*|CPU_MITIGATIONS|X86_KERNEL_IBT|LIST_HARDENED|BUG_ON_DATA_CORRUPTION|DEFAULT_MMAP_MIN_ADDR|LOCALVERSION.*"
                   r"|USERFAULTFD|KPROBES|LIVEPATCH|FTRACE|DYNAMIC_FTRACE|PERF_EVENTS|LDISC_AUTOLOAD|SECCOMP.*|LEGACY_TIOCSTI|X86_MSR|X86_CPUID"
                   r"|ACPI_CUSTOM_METHOD|ACPI_TABLE_UPGRADE|ACPI_CONFIGFS|HAVE_ARCH_.*RANDOMIZE.*|VMAP_STACK|UBSAN_BOUNDS|KFENCE|PANIC_ON_OOPS"
                   r"|IA32_EMULATION.*|X86_X32_ABI|MODIFY_LDT_SYSCALL|LEGACY_VSYSCALL_.*|COMPAT_BRK|PROC_VMCORE|HAVE_KVM|KVM|KVM_.*"
                   r"|RELOCATABLE|MODULES|BINFMT_MISC|DRM_AMDGPU|DRM_I915|NOUVEAU.*|DRM_NOUVEAU|VFIO.*|THUNDERBOLT|USB4|PCIEPORTBUS|PCI_IOV)$")


def load(path: Path) -> dict[str, str]:
    out = {}
    for line in path.read_text().splitlines():
        if m := re.match(r"^CONFIG_(\w+)=(.*)$", line):
            out[m.group(1)] = m.group(2)
        elif m := re.match(r"^# CONFIG_(\w+) is not set$", line):
            out[m.group(1)] = "n"
    return out


def main() -> int:
    old, new = load(Path(sys.argv[1])), load(Path(sys.argv[2]))
    keys = sorted(set(old) | set(new))
    changed = [k for k in keys if old.get(k, "n") != new.get(k, "n")]
    print(f"options: old {len(old)}, new {len(new)}; with another value now (absent = n): {len(changed)}")
    print("\n1. every option whose value changed (old -> new; 'absent' = not in that file)")
    for k in changed:
        print(f"  CONFIG_{k}: {old.get(k, 'absent')} -> {new.get(k, 'absent')}")
    print("\n2. the options that matter for TGOS (WATCH in kconfig.py), old | new; '<<' = changed")
    for k in keys:
        if WATCH.match(k):
            o, n = old.get(k, "absent"), new.get(k, "absent")
            print(f"  CONFIG_{k:44} {o:24} | {n:24}{'  <<' if o != n else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
