#!/bin/sh
# Read-only state of the PC before and after the report: TPM handles (persistent, transient, loaded sessions, NV indices), the variable
# properties that the dictionary-attack logic and the hierarchies use, the boot entries, grubenv and grub.cfg, and the EFI boot order.
tpm2_getcap -T device:/dev/tpmrm0 handles-persistent; echo ---
tpm2_getcap -T device:/dev/tpmrm0 handles-transient; echo ---
tpm2_getcap -T device:/dev/tpmrm0 handles-loaded-session; echo ---
tpm2_getcap -T device:/dev/tpmrm0 handles-nv-index; echo ---
tpm2_getcap -T device:/dev/tpmrm0 properties-variable | grep -A8 -E "TPM2_PT_PERMANENT|TPM2_PT_STARTUP_CLEAR"; echo ---
tpm2_getcap -T device:/dev/tpmrm0 properties-variable | grep -A1 -E "TPM2_PT_LOCKOUT_COUNTER|TPM2_PT_MAX_AUTH_FAIL|TPM2_PT_LOCKOUT_INTERVAL|TPM2_PT_LOCKOUT_RECOVERY"; echo ---
sha256sum /boot/loader/entries/* /boot/grub2/grubenv /boot/grub2/grub.cfg 2>/dev/null; echo ---
efibootmgr 2>/dev/null | sha256sum
