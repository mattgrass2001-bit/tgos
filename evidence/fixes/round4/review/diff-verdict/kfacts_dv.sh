#!/usr/bin/bash
# diff-verdict review: facts about the TGOS 0.1.1 kernel (7.3.5-ogc3.1) read from the BUILT image, read-only
# (podman run --rm --pull=never --network=none; nothing is built, pulled or tagged).
# Run inside tgos-lab: bash kfacts_dv.sh > kfacts_dv.txt
set -uo pipefail
IMG=${IMG:-localhost/tgos:dev2}
W=$(mktemp -d /tmp/dv-kfacts.XXXXXX)
trap 'rm -rf "$W"' EXIT
run() { timeout 300 podman run --rm --pull=never --network=none "$IMG" "$@"; }
KV=$(run ls /usr/lib/modules | head -1)
echo "image: $IMG ($(podman image inspect --format '{{.Id}}' "$IMG" | cut -c1-12)); kernel $KV"
run cat /usr/lib/modules/$KV/vmlinuz >"$W/vmlinuz"
run cat /usr/lib/modules/$KV/System.map >"$W/System.map" 2>/dev/null
run cat /usr/lib/modules/$KV/config >"$W/config"
off=$(python3 -c 'import sys; print(open(sys.argv[1], "rb").read().index(bytes.fromhex("28b52ffd")))' "$W/vmlinuz")
tail -c +$((off + 1)) "$W/vmlinuz" | zstd -dc -q >"$W/vmlinux" 2>/dev/null
strings -n 3 "$W/vmlinux" >"$W/strings"
echo "System.map: $(wc -l <"$W/System.map") symbols"
echo
echo "=== initcalls that switch off a gating property (System.map: the function and its initcall entry)"
for f in pci_iommu_init kexec_core_sysctl_init iommu_subsys_init; do
  echo "--- $f"; grep -E " ($f|__initcall__kmod_[a-z0-9_]+__[0-9]+_[0-9]+_${f}[0-9a-z]*)\$" "$W/System.map" | head -4
done
echo "--- who sets x86_init.iommu.iommu_init (intel_iommu_init / amd_iommu_init are not initcalls themselves)"
grep -E " (intel_iommu_init|amd_iommu_init|detect_intel_iommu|amd_iommu_detect)\$" "$W/System.map"
grep -n -F -e 'blacklisting initcall' -e 'initcall %s blacklisted' -e 'initcall_blacklist' "$W/strings" | head -5
echo
echo "=== kexec (K-4 / EAC-7): what remains possible when the kexec_load_disabled sysctl is never registered"
grep -E '^CONFIG_KEXEC=|^CONFIG_KEXEC_FILE=|^CONFIG_KEXEC_SIG=|^CONFIG_KEXEC_SIG_FORCE=|^CONFIG_KEXEC_BZIMAGE_VERIFY_SIG=|^CONFIG_SECURITY_LOCKDOWN_LSM_EARLY=|^CONFIG_EFI_DISABLE_RUNTIME=' "$W/config"
grep -n -x -F -e 'kexec_load_disabled' -e 'kexec_load_limit_panic' -e 'kexec_load_limit_reboot' "$W/strings" | head -5
grep -n -F -e "Failed to set sysctl parameter" -e "parameter not found" "$W/strings" | head -4
echo
echo "=== K-6 equivalents: parameter names present in this kernel (exact string lines)"
for p in noefi efi nopti pti spectre_v2 nospectre_v1 nospectre_v2 spectre_v2_user spec_store_bypass_disable \
         nospec_store_bypass_disable mds tsx_async_abort mmio_stale_data l1tf retbleed srbds gather_data_sampling \
         reg_file_data_sampling spectre_bhi spec_rstack_overflow indirect_target_selection tsa vmscape \
         mitigations intremap ibt randomize_kstack_offset dis_ucode_ldr; do
  printf '  %-30s %s\n' "$p" "$(grep -c -x -F -e "$p" -e "$p=" "$W/strings")"
done
echo "--- runtime-disable messages (proof the switch is implemented)"
grep -n -F -e 'EFI runtime services' -e 'Kernel/User page tables isolation' -e 'Spectre V2 : ' "$W/strings" | head -8
echo "--- unsafe-interrupt module parameters (built-in modinfo / module)"
grep -E '^CONFIG_IRQ_REMAP=|^CONFIG_INTEL_IOMMU=|^CONFIG_AMD_IOMMU=' "$W/config"
grep -n -x -F -e 'intremap' -e 'nosid' -e 'no_x2apic_optout' "$W/strings" | head -5
