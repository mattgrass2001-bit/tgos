# What was read, and where (E-373)

Linux **v7.3** from `https://raw.githubusercontent.com/torvalds/linux/v7.3/<path>`, fetched 2026-12-22. TGOS 0.1.8 runs
7.3.6-ogc4.1; these files were not compared with the OGC patches **[UNTESTED]**. Line numbers are v7.3's.

| Fact | Where |
|---|---|
| Secure Boot arch rules: `measure func=KEXEC_KERNEL_CHECK` (l. 14), then under `CONFIG_INTEGRITY_MACHINE_KEYRING` and `CONFIG_IMA_KEYRINGS_PERMIT_SIGNED_BY_BUILTIN_OR_SECONDARY` `appraise func=POLICY_CHECK appraise_type=imasig` (l. 18-19), else `measure func=CRITICAL_DATA label=ima_policy` (l. 21); `measure func=MODULE_CHECK` (l. 23). `arch_get_ima_policy()` also calls `set_module_sig_enforced()` | `security/integrity/ima/ima_efi.c` |
| The arch rules join the boot policy and every later policy (`IMA_DEFAULT_POLICY \| IMA_CUSTOM_POLICY`, l. 1004, 1027); `ima_policy=critical_data` adds `critical_data_rules` (unlabelled `MEASURE func=CRITICAL_DATA`) to the boot policy only (`IMA_DEFAULT_POLICY`, l. 1036); `ima_policy=tcb` first adds `dont_measure_rules` (l. 974), whose tmpfs rule is for `FILE_CHECK` only; `policy_setup` reads `tcb`, `appraise_tcb`, `secure_boot`, `critical_data`, `fail_securely` (l. 290-315) | `security/integrity/ima/ima_policy.c` |
| A written policy must be a signed file when the policy itself is appraised (l. 595); after `ima_update_policy()` (l. 757) `ima_measure_loaded_policy()` (l. 760) records it under the new rules | `security/integrity/ima/ima_fs.c`, `ima_policy.c` |
| `init_module()`: `ima_post_load_data()` measures the buffer as critical data `modules` / `init_module`, its SHA-256 (l. 1072); file reads map `READING_MODULE` and `READING_MODULE_COMPRESSED` to `MODULE_CHECK`; for the compressed read the measurement is collected and deferred (l. 430), and the decompressed read finds it collected (`IMA_COLLECTED`, `ima_api.c` l. 268), so the file's digest is recorded | `security/integrity/ima/ima_main.c`, `ima_api.c` |
| `finit_module(MODULE_INIT_COMPRESSED_FILE)` reads the file as `READING_MODULE_COMPRESSED`, unpacks it and calls the post-read hook with `READING_MODULE` (l. 3766-3783) | `kernel/module/main.c` |
| `boot_aggregate` is the first entry; with a critical-data rule `kernel_version` follows (l. 155, 169) | `security/integrity/ima/ima_init.c` |
| User-mode helpers are enabled in `populate_rootfs` (l. 793), a `rootfs_initcall` (l. 798); IMA starts as a late initcall (`.initcall_late = init_ima`, `ima_main.c` l. 1402) | `init/initramfs.c`, `security/integrity/ima/ima_main.c` |

The 0.1.8 kernel's options, read from `usr/lib/modules/7.3.6-ogc4.1.fc45.x86_64/config` of the published image (the same
file that E-371 showed to be the kernel's own): `CONFIG_IMA_ARCH_POLICY=y`, `CONFIG_INTEGRITY_MACHINE_KEYRING=y`,
`CONFIG_IMA_KEYRINGS_PERMIT_SIGNED_BY_BUILTIN_OR_SECONDARY=y`, `CONFIG_IMA_DEFAULT_TEMPLATE="ima-ng"`,
`CONFIG_IMA_WRITE_POLICY=y`, `CONFIG_MODULE_SIG=y` (not `_FORCE`), `CONFIG_MODULE_COMPRESS_XZ=y`,
`CONFIG_MODULE_DECOMPRESS=y`, `CONFIG_MODPROBE_PATH="/usr/bin/modprobe"`, `# CONFIG_SECURITY_LOADPIN is not set`,
`CONFIG_SECURITY_IPE=y` with `CONFIG_IPE_BOOT_POLICY=""`, `CONFIG_IPE_POLICY_SIG_SECONDARY_KEYRING=y`,
`CONFIG_IPE_POLICY_SIG_PLATFORM_KEYRING=y`, `CONFIG_LSM="yama,integrity,selinux,bpf,landlock,ipe"`.
