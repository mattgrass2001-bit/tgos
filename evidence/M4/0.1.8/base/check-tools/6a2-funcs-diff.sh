#!/bin/bash
# Check 6a2: where funcs_compare.py (6a) saw a change, show the instructions (needs 3-keys.sh first).
source "$(dirname "$0")/common.sh"
legend
show python3 -B -I funcs_diff.py "$W/kernel/old-desktop" "$W/kernel/new-desktop" NAMES...
python3 -B -I "$HERE/funcs_diff.py" "$W/kernel/old-desktop" "$W/kernel/new-desktop" lockdown_is_locked_down next_arg unknown_bootoption \
  initcall_blacklist initcall_blacklisted do_one_initcall ima_add_boot_aggregate ima_parse_add_rule security_init efi_call_rts \
  pkcs7_parse_message x509_get_sig_params ima_restore_measurement_list
echo "=== done $(date -u +%H:%M:%SZ)"
