#!/bin/sh
# Read-only state of the PC: TPM handles and lockout counter (reads through /dev/tpmrm0), boot entries, grubenv, EFI boot order
tpm2_getcap -T device:/dev/tpmrm0 handles-persistent; echo ---
tpm2_getcap -T device:/dev/tpmrm0 handles-transient; echo ---
tpm2_getcap -T device:/dev/tpmrm0 handles-loaded-session; echo ---
tpm2_getcap -T device:/dev/tpmrm0 properties-variable | grep -A2 -E "TPM2_PT_LOCKOUT_COUNTER|TPM2_PT_PERMANENT|TPM2_PT_STARTUP_CLEAR"; echo ---
sha256sum /boot/loader/entries/* /boot/grub2/grubenv /boot/grub2/grub.cfg /boot/efi/EFI/*/grubenv 2>/dev/null; echo ---
efibootmgr 2>/dev/null | sha256sum
