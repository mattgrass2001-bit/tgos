#!/bin/bash
# Skeptic (bypass F1/F2): read-only kernel facts from the TGOS 0.1.1 image (localhost/tgos:dev2), no network.
# Prints the kernel build options and System.map initcall entries that decide what each K-6 parameter really does.
set -u
img=${1:-localhost/tgos:dev2}
echo "image: $img  ($(podman image inspect --format '{{.Id}}' "$img" | cut -c1-12))"
podman run --rm --pull=never --network=none "$img" bash -c '
v=$(ls /usr/lib/modules | head -1); echo "kernel: $v"
cfg=/usr/lib/modules/$v/config; map=/usr/lib/modules/$v/System.map
echo "--- config (selected)"
grep -E "^(# )?CONFIG_(KGDB|KGDB_SERIAL_CONSOLE|KGDB_KDB|KDB_DEFAULT_ENABLE|KDB_KEYBOARD|ARCH_HAS_EARLY_DEBUG|KGDB_HONOUR_BLOCKLIST|SERIAL_EARLYCON|SERIAL_8250|SERIAL_8250_CONSOLE|EFI_DISABLE_PCI_DMA|PROC_MEM_ALWAYS_FORCE|PROC_MEM_FORCE_PTRACE|PROC_MEM_NO_FORCE|IMA_APPRAISE|IMA_APPRAISE_BOOTPARAM|IMA_ARCH_POLICY|DEBUG_FS|DEBUG_FS_ALLOW_ALL|DEBUG_FS_DISALLOW_MOUNT|DEBUG_FS_ALLOW_NONE|KEXEC|KEXEC_FILE|KEXEC_SIG|KEXEC_SIG_FORCE|KEXEC_BZIMAGE_VERIFY_SIG|INTEGRITY_PLATFORM_KEYRING|INTEGRITY_MACHINE_KEYRING|KALLSYMS|KALLSYMS_ALL|RANDOMIZE_BASE|STRICT_KERNEL_RWX|SECURITY_LOCKDOWN_LSM|SECURITY_LOCKDOWN_LSM_EARLY|LOCK_DOWN_KERNEL_FORCE_NONE|LOCK_DOWN_IN_EFI_SECURE_BOOT|MODULE_SIG|MODULE_SIG_FORCE|VFIO|VFIO_PCI|VFIO_NOIOMMU|CMDLINE_BOOL|CMDLINE_OVERRIDE|BOOT_CONFIG|BOOT_CONFIG_FORCE|BOOT_CONFIG_EMBED|EFI_SBAT_FILE)[= ]" $cfg | sort
echo "--- System.map: initcall entries / handlers (level suffix: 1 core .. 6 device, 7 late, rootfs)"
grep -E "__initcall__.*(kexec_core_sysctl_init|pci_iommu_init|kgdboc_earlycon|init_kgdboc|kgdboc_init)|__setup_(opt_kgdb_wait|lockdown_param|kgdboc_earlycon_init|kgdboc_option_setup|initcall_blacklist)|[ ](kexec_core_sysctl_init|pci_iommu_init|kgdboc_earlycon_init|opt_kgdb_wait|lockdown_param|kgdb_initial_breakpoint|kdb_check_for_lockdown|initcall_blacklist|do_sysctl_args|kgdb_register_io_module)$" $map
echo "--- SBAT section in the shipped vmlinuz (EFI_SBAT_FILE)"
python3 - "/usr/lib/modules/$v/vmlinuz" <<PY 2>/dev/null || echo "(python3 not available in image)"
import struct,sys
d=open(sys.argv[1],"rb").read(); pe=struct.unpack_from("<I",d,0x3c)[0]
n=struct.unpack_from("<H",d,pe+6)[0]; opt=struct.unpack_from("<H",d,pe+20)[0]; s=pe+24+opt
for i in range(n):
    name=d[s+40*i:s+40*i+8].rstrip(b"\0").decode(); vs,va,rs,ro=struct.unpack_from("<IIII",d,s+40*i+8)
    print("section",name, "size",rs) if True else None
    if name==".sbat": print(d[ro:ro+rs].rstrip(b"\0").decode(errors="replace"))
PY
'
