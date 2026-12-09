#!/bin/bash
# Round 4b bootpath: fetch the upstream sources cited by M1 (shim MokPolicy in PCR 14) and DV-R02 support (initcalls
# that register a measured sysctl or that EAC-5/6/7/8 depend on), with a provenance log (HTTP code, size, SHA-256, URL).
# Text files only, never executed. Output dir: /srv/tgos-lab/r4b-bootpath/src (lab-local, not the repo).
set -u
OUT=/srv/tgos-lab/r4b-bootpath/src
mkdir -p "$OUT"
LOG=/srv/tgos-lab/repo/evidence/fixes/round4b/bootpath/fetch_sources.log
: > "$LOG"
echo "fetched $(date -u +%FT%TZ)" >> "$LOG"
get() {  # name url
  local name="$1" url="$2" code
  code=$(curl -sS -L --max-time 90 -o "$OUT/$name" -w '%{http_code}' "$url")
  printf '%s %s %s %s %s\n' "$code" "$(stat -c %s "$OUT/$name" 2>/dev/null)" "$(sha256sum "$OUT/$name" | cut -c1-64)" \
    "$name" "$url" >> "$LOG"
}
# shim: 16.1 (the allowlisted Fedora/Bazzite/Alma/Rocky/Debian/openSUSE builds), 16.0 and 15.8 (Ubuntu, Leap 15.6)
for tag in 16.1 16.0 15.8; do
  for f in mok.c include/mok.h globals.c shim.c MokVars.txt; do
    get "shim-${tag}_$(echo $f | tr / _)" "https://raw.githubusercontent.com/rhboot/shim/${tag}/$f"
  done
done
get shim-16.1_tpm.c https://raw.githubusercontent.com/rhboot/shim/16.1/tpm.c
get shim-16.1_pe.c https://raw.githubusercontent.com/rhboot/shim/16.1/pe.c
# Linux v7.3.5 (the TGOS kernel is 7.3.5-ogc3.1.fc45)
K='https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/plain'
for f in init/main.c fs/proc/proc_sysctl.c include/linux/init.h include/linux/lsm_hooks.h \
         kernel/kexec_core.c kernel/kexec_handover.c kernel/printk/printk.c kernel/printk/sysctl.c kernel/bpf/syscall.c \
         kernel/events/core.c kernel/events/callchain.c kernel/seccomp.c kernel/module/main.c \
         security/lsm_init.c security/security.c security/min_addr.c security/yama/yama_lsm.c security/lockdown/lockdown.c \
         security/landlock/setup.c security/landlock/syscalls.c security/ipe/ipe.c security/ipe/fs.c \
         security/bpf/hooks.c security/selinux/hooks.c security/apparmor/lsm.c security/loadpin/loadpin.c \
         security/integrity/iint.c security/integrity/evm/evm_main.c security/integrity/ima/ima_main.c \
         security/integrity/platform_certs/load_uefi.c security/integrity/platform_certs/platform_keyring.c \
         security/integrity/platform_certs/machine_keyring.c security/keys/sysctl.c \
         certs/system_keyring.c certs/blacklist.c \
         arch/x86/kernel/pci-dma.c drivers/iommu/iommu.c drivers/iommu/iommu-sysfs.c drivers/iommu/dma-iommu.c \
         drivers/iommu/intel/dmar.c drivers/iommu/intel/iommu.c drivers/iommu/amd/init.c drivers/iommu/virtio-iommu.c \
         arch/x86/events/amd/iommu.c drivers/char/tpm/tpm-interface.c drivers/char/tpm/tpm_tis.c drivers/char/tpm/tpm_crb.c; do
  get "linux-v7.3.5_$(echo $f | tr / _)" "$K/$f?h=v7.3.5"
done
cat "$LOG"
