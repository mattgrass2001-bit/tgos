#!/bin/bash
# Check 4: the kernel configuration, old -> new. The config FILE of each base, and the configuration the kernel BINARY carries
# (CONFIG_IKCONFIG), so that the file is not taken on trust. Needs 3-keys.sh first (it extracts vmlinux into $W/kernel).
source "$(dirname "$0")/common.sh"
mount_all; trap umount_all EXIT
legend
K="$W/kernel"
ikconfig() {  # ikconfig DIR: the gzip blob between IKCFG_ST and IKCFG_ED in vmlinux, else in configs.ko
  python3 -B -I - "$1" <<'PY'
import gzip, sys, lzma
from pathlib import Path
d = Path(sys.argv[1])
b = (d / "vmlinux").read_bytes()
i = b.find(b"IKCFG_ST")
if i < 0:
    print("NO IKCFG_ST in vmlinux", file=sys.stderr); sys.exit(2)
j = b.find(b"IKCFG_ED", i)
(d / "ikconfig").write_bytes(gzip.decompress(b[i + 8:j]))
print(f"IKCFG_ST at {i}, {j - i - 8} bytes gzip -> {len((d / 'ikconfig').read_bytes())} bytes", file=sys.stderr)
PY
}
for n in old-desktop new-desktop; do
  echo "--- $n: config file vs. the configuration inside the kernel binary"
  grep -E '^CONFIG_IKCONFIG(_PROC)?=' "$K/$n/config" | sed 's/^/  /'
  if ikconfig "$K/$n" 2>&1 | sed 's/^/  /'; then
    rc=0; diff "$K/$n/config" "$K/$n/ikconfig" > "$K/$n/ikconfig.diff" || rc=$?
    echo "  diff config-file ikconfig: exit status $rc ($(wc -l < "$K/$n/ikconfig.diff") lines)"; head -10 "$K/$n/ikconfig.diff" | sed 's/^/    /'
  fi
done
echo
echo "=== config files: cmp desktop/NVIDIA (same kernel), then diff old -> new"
for p in "old-desktop old-nvidia" "new-desktop new-nvidia"; do set -- $p
  rc=0; cmp -s "${MNT[$1]}/usr/lib/modules/$(kver "$1")/config" "${MNT[$2]}/usr/lib/modules/$(kver "$2")/config" || rc=$?; echo "  cmp config <$1> <$2>: exit status $rc"; done
echo "  options set (=): old $(grep -c '^CONFIG_' "$K/old-desktop/config"), new $(grep -c '^CONFIG_' "$K/new-desktop/config")"
show diff "<old-desktop>/config" "<new-desktop>/config"
diff "$K/old-desktop/config" "$K/new-desktop/config" | sed 's/^/  /' || true
echo
echo "=== the options TGOS relies on (old | new); '<<' marks a difference"
RX='^(# )?CONFIG_(LSM|SECURITY|DEFAULT_SECURITY|LOCK_DOWN|MODULE_SIG|MODULES|MODULE_FORCE|MODULE_UNLOAD|IMA|EVM|INTEGRITY|IPE|BPF|INTEL_IOMMU|AMD_IOMMU|IOMMU|IRQ_REMAP|KEXEC|CRASH|CMDLINE|BOOT_CONFIG|SYSTEM_|SECONDARY_TRUSTED|LOAD_|MODULE_SIG_KEY|KGDB|KDB|DEVMEM|STRICT|IO_STRICT|RANDOMIZE|INIT_ON|DEBUG_FS|TCG|EFI|MICROCODE|HARDENED|STACKPROTECTOR|FORTIFY|PROC_KCORE|HIBERNATION|ACPI_TABLE_UPGRADE|ACPI_CUSTOM|X86_MSR|KPROBES|USERFAULTFD|IKCONFIG|LEGACY_VSYSCALL|PAGE_TABLE_ISOLATION|MITIGATION|CPU_MITIGATIONS|SPECULATION|DMA_API_DEBUG|PANIC|MAGIC_SYSRQ|X86_INTEL_TSX|X86_KERNEL_IBT|X86_USER_SHADOW|INTEGRITY|ENCRYPTED_KEYS|TRUSTED_KEYS|KEYS|DEBUG_KERNEL|FTRACE|FUNCTION_TRACER|DYNAMIC_FTRACE|PERF_EVENTS|HW_BREAKPOINT|SECURITY_YAMA|SECURITY_LANDLOCK|SECURITY_SELINUX|LIVEPATCH|HAVE_KERNEL|KERNEL_ZSTD|DRM_AMD_DC|VFIO|THUNDERBOLT|USB4|FIREWIRE|PROVIDE_OHCI1394_DMA_INIT)'
join -t'|' -a1 -a2 -e '(absent)' -o 0,1.2,2.2 \
  <(grep -E "$RX" "$K/old-desktop/config" | sed -E 's/^# (CONFIG_[A-Za-z0-9_]+) is not set/\1=n/' | sed -E 's/=/|/' | sort -t'|' -k1,1) \
  <(grep -E "$RX" "$K/new-desktop/config" | sed -E 's/^# (CONFIG_[A-Za-z0-9_]+) is not set/\1=n/' | sed -E 's/=/|/' | sort -t'|' -k1,1) \
  | awk -F'|' '{ printf "  %-48s %-34s %-34s %s\n", $1, $2, $3, ($2 != $3 ? "<<" : "") }' > "$K/kconfig-table.txt"
echo "  $(wc -l < "$K/kconfig-table.txt") options in the table, $(grep -c '<<$' "$K/kconfig-table.txt" || true) differ:"
grep '<<$' "$K/kconfig-table.txt" || echo "  (none)"
echo "  selected rows:"
grep -E ' CONFIG_(LSM|SECURITY_LOCKDOWN_LSM|SECURITY_LOCKDOWN_LSM_EARLY|LOCK_DOWN_[A-Z_]+|MODULE_SIG|MODULE_SIG_FORCE|MODULE_SIG_ALL|MODULE_SIG_SHA512|MODULE_SIG_KEY_TYPE_[A-Z0-9_]+|IMA|IMA_APPRAISE|IMA_ARCH_POLICY|IMA_DEFAULT_HASH|IMA_INIT_LATE_SYNC|IMA_KEXEC|IMA_SECURE_AND_OR_TRUSTED_BOOT|EVM|SECURITY_IPE|IPE_[A-Z_]+|BPF_LSM|BPF_SYSCALL|BPF_UNPRIV_DEFAULT_OFF|INTEL_IOMMU|INTEL_IOMMU_DEFAULT_ON|INTEL_IOMMU_SCALABLE_MODE_DEFAULT_ON|AMD_IOMMU|IOMMU_DEFAULT_[A-Z_]+|IRQ_REMAP|KEXEC|KEXEC_FILE|KEXEC_SIG|KEXEC_SIG_FORCE|KEXEC_BZIMAGE_VERIFY_SIG|CRASH_DUMP|CMDLINE_BOOL|CMDLINE|CMDLINE_OVERRIDE|BOOT_CONFIG|BOOT_CONFIG_EMBED|BOOT_CONFIG_FORCE|SYSTEM_TRUSTED_KEYS|SYSTEM_EXTRA_CERTIFICATE|SYSTEM_BLACKLIST_KEYRING|SYSTEM_BLACKLIST_HASH_LIST|SYSTEM_REVOCATION_LIST|SECONDARY_TRUSTED_KEYRING|INTEGRITY_PLATFORM_KEYRING|INTEGRITY_MACHINE_KEYRING|LOAD_UEFI_KEYS|KGDB|DEVMEM|STRICT_DEVMEM|IO_STRICT_DEVMEM|PROC_KCORE|HIBERNATION|ACPI_TABLE_UPGRADE|TCG_TPM|TCG_TIS|TCG_CRB|EFI_STUB|RANDOMIZE_BASE|DEBUG_FS_ALLOW_ALL|INIT_ON_ALLOC_DEFAULT_ON|LEGACY_VSYSCALL_NONE|MITIGATION_PAGE_TABLE_ISOLATION|CPU_MITIGATIONS|IKCONFIG)  ' "$K/kconfig-table.txt" || true
echo "=== done $(date -u +%H:%M:%SZ)"
