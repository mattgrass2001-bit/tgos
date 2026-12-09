#!/bin/bash
# Skeptic D4BP-1 / D4BP-5: independent kernel facts (sources fetched by fetch_sources.sh, config and System.map of the TGOS 0.1.1 kernel).
S=/srv/tgos-lab/r4b-skeptic-policy/src; K=/srv/tgos-lab/r4b-verdict/kernel; A=$S/linux-v7.3.5_arch_x86_kernel_cpu_microcode_amd.c; C=$S/linux-v7.3.5_arch_x86_kernel_cpu_microcode_core.c
echo "== why the check exists (commit 50cef76d5cb0, January 2025)"; sed -n '4,11p' $S/linux-commit-50cef76d5cb0.patch
echo "== the only switch (v7.3.5 load_ucode_amd_bsp): buffer of 4 bytes, strncmp 3: 'off' is a prefix"
grep -n -A7 'cmdline_find_option(boot_command_line, "microcode.amd_sha_check"' $A
echo "== what it switches off (verify_sha256_digest)"; grep -n -A14 '^static bool verify_sha256_digest' $A | sed -n '6,15p'
echo "== which CPUs: cpu_has_entrysign() and a running revision not newer than the cutoff"; sed -n '/^static bool cpu_has_entrysign/,/^}/p' $A; sed -n '/^static bool need_sha_check/,/return cur_rev/p' $A
echo "cutoff table: $(sed -n '/^static u32 get_cutoff_revision/,/^}/p' $A | grep -c 'case 0x') CPU signatures (Zen 1 to Zen 5)"
echo "== where the TGOS kernel takes microcode from: built-in firmware or the initrd only"
grep -E '^(# )?CONFIG_(MICROCODE|EXTRA_FIRMWARE|MICROCODE_LATE_LOADING)[ =]' $K/config; sed -n '/^static bool __init find_blobs_in_containers/,/^}/p' $A | grep -E 'builtin|initrd'
echo "early cpio of the image's initramfs: $(podman run --rm --pull=never --network=none localhost/tgos:dev2 bash -c 'head -c 400000 /usr/lib/modules/*/initramfs.img | cpio -it 2>/dev/null' | grep -E 'bin$' | tr '\n' ' ')"
echo "== why this cannot be shown in the lab (microcode_loader_disabled): the loader is off under a hypervisor, and hiding the hypervisor is not allowed here"
grep -n -A3 'x86_hypervisor_present && ' $C | head -4
echo "== kernels without the check at all: $(for v in v6.12 v6.13 v6.14; do echo -n "$v: $(grep -c 'sha_check\|phashes' $S/linux-${v}_arch_x86_kernel_cpu_microcode_amd.c) hits; "; done)"
echo "== D4BP-5: dis_ucode_ldr and microcode=...,dis_ucode_ldr (early_parse_cmdline)"; grep -n 'dis_ucode_ldr' $C | head -8
