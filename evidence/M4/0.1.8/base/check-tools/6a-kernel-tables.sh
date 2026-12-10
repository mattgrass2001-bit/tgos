#!/bin/bash
# Check 6a (differences the comparison may have missed): the kernel's own tables that TGOS's reject lists were made from - its
# __setup/early_param and kernel_param tables (round 4b kernel_params.py), the words it looks up outside them (round 4c
# early_words_in_kernel.py, also in the EFI stub and decompressor, which are not in vmlinux), its initcalls by name - and a
# function-level cross-check of the comparison's "same machine code" list. Needs 3-keys.sh first ($W/kernel/*).
source "$(dirname "$0")/common.sh"
legend
K="$W/kernel"; O="$K/old-desktop"; N="$K/new-desktop"
echo
echo "=== 1. __setup / early_param and kernel_param tables (evidence/fixes/round4b/verdict/kernel_params.py, read-only)"
for d in old-desktop new-desktop; do python3 -B -I "$REPO/evidence/fixes/round4b/verdict/kernel_params.py" "$K/$d" > "$K/params-$d.txt"; done
head -1 "$K/params-old-desktop.txt" | sed 's/^/  old: /'; grep '^# kernel_param' "$K/params-old-desktop.txt" | sed 's/^/  old: /'
head -1 "$K/params-new-desktop.txt" | sed 's/^/  new: /'; grep '^# kernel_param' "$K/params-new-desktop.txt" | sed 's/^/  new: /'
show cmp "$REPO/evidence/fixes/round4b/verdict/kernel_params.txt" "params-old-desktop.txt"
rc=0; cmp -s <(grep -v '^#' "$REPO/evidence/fixes/round4b/verdict/kernel_params.txt") <(grep -v '^#' "$K/params-old-desktop.txt") || rc=$?
echo "  the old kernel's table equals the committed round 4b table (rows, without '#' lines): exit status $rc"
echo "  rows (kind, early/level, name) old -> new, handler names ignored:"
diff <(grep -v '^#' "$K/params-old-desktop.txt" | cut -f1-3 | sort) <(grep -v '^#' "$K/params-new-desktop.txt" | cut -f1-3 | sort) | sed 's/^/    /' || true
echo "  rows whose handler changed:"
diff <(grep -v '^#' "$K/params-old-desktop.txt" | sort) <(grep -v '^#' "$K/params-new-desktop.txt" | sort) | grep -E '^[<>]' | sed 's/^/    /' | head -40 || true
echo
echo "=== 2. words looked up outside those tables (evidence/fixes/round4c/engineer/early_words_in_kernel.py, read-only)"
for d in old-desktop new-desktop; do python3 -B -I "$REPO/evidence/fixes/round4c/engineer/early_words_in_kernel.py" "$K/$d" > "$K/early-$d.txt" 2>&1 || echo "  exit status $? for $d"; done
F=$(ls "$REPO"/tests/fixtures/kernel/early-words-7.3.5-*.tsv)
echo "  rows: old $(grep -vc '^#' "$K/early-old-desktop.txt"), new $(grep -vc '^#' "$K/early-new-desktop.txt"), committed fixture $(grep -vc '^#' "$F") (${F##*/})"
rc=0; cmp -s <(grep -v '^#' "$F") <(grep -v '^#' "$K/early-old-desktop.txt") || rc=$?; echo "  old kernel = committed fixture (rows): exit status $rc"
echo "  old -> new (rows):"; diff <(grep -v '^#' "$K/early-old-desktop.txt") <(grep -v '^#' "$K/early-new-desktop.txt") | sed 's/^/    /' || echo "    (no difference)"
echo
echo "=== 3. initcalls by name, and the names in TGOS's tables (initcalls_check.py)"
python3 -B -I "$HERE/initcalls_check.py" "$O" "$N" "$REPO" | sed 's/^/  /'
echo
echo "=== 4. functions TGOS's verdict leans on: old -> new machine code (funcs_compare.py, objdump $(objdump --version | head -1 | awk '{print $NF}'))"
python3 -B -I "$HERE/funcs_compare.py" "$O" "$N" \
  amd_iommu_def_domain_type iommu_init_device quirks_force_identity_mapping iommu_get_def_domain_type iommu_setup_default_domain \
  iommu_set_def_domain_type iommu_dma_setup device_def_domain_type intel_iommu_init amd_iommu_init pci_iommu_init \
  lockdown_param lock_kernel_down security_locked_down lockdown_is_locked_down lockdown_lsm_init \
  module_sig_check mod_verify_sig verify_pkcs7_signature pkcs7_parse_message x509_get_sig_params public_key_verify_signature \
  kexec_load_permitted __do_sys_kexec_load __do_sys_kexec_file_load kexec_core_sysctl_init \
  process_sysctl_arg do_sysctl_args parse_args next_arg unknown_bootoption obsolete_checksetup do_early_param \
  initcall_blacklist initcall_blacklisted do_one_initcall set_init_arg \
  ima_init ima_add_boot_aggregate ima_calc_boot_aggregate ima_restore_measurement_list ima_parse_add_rule \
  bpf_lsm_init security_init lsm_order_parse yama_ptrace_access_check yama_init \
  load_uefi_certs load_moklist_certs load_system_certificate_list \
  tpm_read_log_efi tpm_bios_log_setup efi_tpm_eventlog_init tpm2_bios_measurements_start tpm2_calc_event_log_size \
  efi_get_secureboot_mode efi_call_rts \
  | sed 's/^/  /'
echo "=== done $(date -u +%H:%M:%SZ)"
