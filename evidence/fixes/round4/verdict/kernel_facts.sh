#!/usr/bin/bash
# Round 4 (verdict engineer): facts about the TGOS 0.1.1 kernel that the K-6 gating review and IO-1 (FF3-7) rely on,
# read from the BUILT image (read-only podman run, no network) - not assumed. Re-derived in the restarted round 4
# (the stopped run's copy of this script was reference only).
# Run inside tgos-lab:  bash evidence/fixes/round4/verdict/kernel_facts.sh > evidence/fixes/round4/verdict/kernel_facts.txt
set -uo pipefail
IMG=${IMG:-localhost/tgos:dev2}
W=$(mktemp -d /tmp/r4-verdict-kfacts.XXXXXX)
trap 'rm -rf "$W"' EXIT
run() { timeout 300 podman run --rm --pull=never --network=none "$IMG" "$@"; }
KV=$(run ls /usr/lib/modules | head -1)
echo "image: $IMG ($(podman image inspect --format '{{.Id}}' "$IMG" | cut -c1-12)); kernel $KV"
run cat /usr/lib/modules/$KV/vmlinuz >"$W/vmlinuz"
run cat /usr/lib/modules/$KV/modules.builtin.modinfo >"$W/builtin.modinfo"
run cat /usr/lib/modules/$KV/config >"$W/config"
echo "vmlinuz sha256 $(sha256sum "$W/vmlinuz" | cut -c1-16)"
off=$(python3 -c 'import sys; print(open(sys.argv[1], "rb").read().index(bytes.fromhex("28b52ffd")))' "$W/vmlinuz")
tail -c +$((off + 1)) "$W/vmlinuz" | zstd -dc -q >"$W/vmlinux" 2>/dev/null
echo "payload: zstd frame at offset $off; vmlinux $(stat -c %s "$W/vmlinux") bytes, ELF magic: $(head -c 4 "$W/vmlinux" | od -An -c | tr -d ' ')"
strings -n 3 "$W/vmlinux" >"$W/strings"
q() { echo "--- strings matching: $1"; grep -n -E -- "$1" "$W/strings" | head -"${2:-8}"; }
echo "=== FF3-7: amd_iommu=on is not an option (parse_amd_iommu_options logs 'Unknown option')"
q "Unknown option - "
q '^(fullflush|force_enable|force_isolation|off|pgtbl_v1|pgtbl_v2|irtcachedis|nohugepages|v2_pgsizes_only)$' 20
echo "=== ima_appraise= under Secure Boot (K-6 review)"
q 'ignoring ima_appraise'
grep -E '^CONFIG_IMA_APPRAISE_BOOTPARAM=|^CONFIG_IMA_ARCH_POLICY=|^CONFIG_IMA_APPRAISE=' "$W/config"
echo "=== kgdb / kdb (K-6 review): lockdown reason order (entries before 'integrity' are blocked by lockdown=integrity)"
grep -n -E -x 'none|unsigned module loading|/dev/mem,kmem,port|debugfs access|use of kgdb/kdb to write kernel RAM|integrity|use of kgdb/kdb to read kernel RAM|confidentiality' "$W/strings" | head -20
grep -E '^CONFIG_KGDB=|^CONFIG_KGDB_SERIAL_CONSOLE=|^CONFIG_KGDB_KDB=|^CONFIG_KDB_DEFAULT_ENABLE=|^CONFIG_KGDB_TESTS=|^CONFIG_KGDB_LOW_LEVEL_TRAP=|^CONFIG_KGDB_HONOUR_BLOCKLIST=' "$W/config"
echo "kgdb boot parameter names present as strings in vmlinux (exact-line count):"
for p in kgdboc kgdbwait kgdbdbgp kgdboc_earlycon ekgdboc kgdbcon kgdbts kdb cmd_enable; do printf '  %-18s %s\n' "$p" "$(grep -c -x -F -e "$p" -e "$p=" "$W/strings")"; done
echo "built-in module parameters (modules.builtin.modinfo) of kgdb/kdb:"
tr '\0' '\n' <"$W/builtin.modinfo" | grep -E '^(kgdboc|kgdbts|kdb|kgdb)\.' | head
echo "=== VFIO (K-6 review: vfio_pci.ids with the IOMMU translating)"
grep -E '^CONFIG_VFIO=|^CONFIG_VFIO_NOIOMMU=|^CONFIG_VFIO_PCI=|^CONFIG_VFIO_IOMMU_TYPE1=|^CONFIG_IOMMUFD=|^CONFIG_IOMMUFD_VFIO_CONTAINER=' "$W/config"
for m in vfio vfio_pci vfio_iommu_type1 iommufd; do
  echo "modinfo -p $m:"; run modinfo -k "$KV" -p "$m" 2>&1 | grep -E 'ids|unsafe|noiommu|allow' | head -5
done
echo "=== x86 early words / other K-6 entries present in this kernel (exact-line count)"
for p in nokaslr nousershstk clearcpuid mitigations rodata proc_mem.force_override hardened_usercopy init_on_alloc debugfs memmap mem efi nosmep nosmap; do
  printf '  %-26s %s\n' "$p" "$(grep -c -x -F -e "$p" -e "$p=" "$W/strings")"
done
grep -E '^CONFIG_HARDENED_USERCOPY=|^CONFIG_INIT_ON_ALLOC_DEFAULT_ON=|^CONFIG_DEBUG_FS_ALLOW_ALL=|^CONFIG_DEBUG_FS_ALLOW_NONE=|^CONFIG_DEBUG_FS_DISALLOW_MOUNT=|^CONFIG_PROC_MEM_|^CONFIG_RANDOMIZE_BASE=|^CONFIG_X86_USER_SHADOW_STACK=' "$W/config"
echo "=== sysctl: dmesg_restrict and ldisc_autoload exist (IMG-2)"
q '^dmesg_restrict$' 3
q '^ldisc_autoload$' 3
grep -E '^CONFIG_LDISC_AUTOLOAD=|^CONFIG_SECURITY_DMESG_RESTRICT=' "$W/config"
echo "=== process_sysctl_arg: messages for sysctl words the kernel could not apply (IMG-3)"
q 'set sysctl parameter' 6
