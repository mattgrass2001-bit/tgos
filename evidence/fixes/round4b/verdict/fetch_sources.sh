#!/bin/bash
# Round 4b verdict: fetch the upstream sources cited by DV-R02, DV-R04, DV-R04b and DV-R08, with a provenance log (HTTP
# code, size, SHA-256, URL). Text files only, never executed. Output dir: /srv/tgos-lab/r4b-verdict/src (lab-local).
set -u
OUT=/srv/tgos-lab/r4b-verdict/src
mkdir -p "$OUT"
LOG=/srv/tgos-lab/repo/evidence/fixes/round4b/verdict/fetch_sources.log
: > "$LOG"
echo "fetched $(date -u +%FT%TZ)" >> "$LOG"
get() {  # name url
  local name="$1" url="$2" code
  code=$(curl -sS -L --max-time 90 -o "$OUT/$name" -w '%{http_code}' "$url")
  printf '%s %s %s %s %s\n' "$code" "$(stat -c %s "$OUT/$name" 2>/dev/null)" "$(sha256sum "$OUT/$name" | cut -c1-64)" \
    "$name" "$url" >> "$LOG"
}
# Linux v7.3.5 (the TGOS kernel is 7.3.5-ogc3.1.fc45)
K='https://git.kernel.org/pub/scm/linux/kernel/git/stable/linux.git/plain'
for f in init/main.c kernel/cpu.c arch/x86/kernel/cpu/bugs.c arch/x86/mm/pti.c arch/x86/kernel/cet.c \
         arch/x86/kernel/cpu/common.c drivers/firmware/efi/efi.c mm/memory.c kernel/sysctl.c mm/util.c mm/mmap.c \
         drivers/firewire/init_ohci1394_dma.c drivers/iommu/irq_remapping.c drivers/iommu/amd/init.c drivers/iommu/amd/iommu.c \
         security/integrity/ima/ima_main.c security/integrity/ima/ima_init.c security/integrity/ima/ima_crypto.c \
         security/lsm_init.c crypto/sha256.c kernel/kexec_core.c kernel/kexec_file.c fs/proc/proc_sysctl.c lib/parser.c \
         Documentation/admin-guide/hw-vuln/attack_vector_controls.rst; do
  get "linux-v7.3.5_$(echo $f | tr / _)" "$K/$f?h=v7.3.5"
done
# older kernels: the separator of the attack-vector controls, and the x86 word parser bugs.c/pti.c used before v6.x
for t in v6.17 v6.6; do
  get "linux-${t}_kernel_cpu.c" "$K/kernel/cpu.c?h=$t"
  get "linux-${t}_arch_x86_kernel_cpu_bugs.c" "$K/arch/x86/kernel/cpu/bugs.c?h=$t"
  get "linux-${t}_arch_x86_mm_pti.c" "$K/arch/x86/mm/pti.c?h=$t"
done
cat "$LOG"
# second batch (appended 2026-12-07): DV-R08 on kernels after 7.3.5, CET/KVM switches, and what systemd's PID 1 reads from the
# environment the kernel hands it
LOG2=/srv/tgos-lab/repo/evidence/fixes/round4b/verdict/fetch_sources_2.log
LOG=$LOG2
: > "$LOG"
echo "fetched $(date -u +%FT%TZ)" >> "$LOG"
T='https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/plain'
get linux-v7.4-rc1_drivers_iommu_amd_iommu.c "$T/drivers/iommu/amd/iommu.c?h=v7.4-rc1"
get linux-v7.4-rc6_drivers_iommu_amd_iommu.c "$T/drivers/iommu/amd/iommu.c?h=v7.4-rc6"
get linux-7.3.y_drivers_iommu_amd_iommu.c "$K/drivers/iommu/amd/iommu.c?h=linux-7.3.y"
get linux-commit-bf5bdfd1f8d4.patch "https://git.kernel.org/pub/scm/linux/kernel/git/torvalds/linux.git/patch/?id=bf5bdfd1f8d4ad5c6020468d09b68b09c2adc5c2"
for f in arch/x86/kernel/cpu/cpuid-deps.c arch/x86/kvm/mmu/mmu.c arch/x86/kvm/vmx/vmx.c arch/x86/lib/cmdline.c \
         arch/x86/kernel/setup.c kernel/params.c; do
  get "linux-v7.3.5_$(echo $f | tr / _)" "$K/$f?h=v7.3.5"
done
Y='https://raw.githubusercontent.com/systemd/systemd/v262'
for f in src/basic/virt.c src/basic/proc-cmdline.c src/shared/condition.c src/core/import-creds.c src/core/main.c \
         src/shared/creds-util.c src/shared/options.c; do
  get "systemd-v262_$(echo $f | tr / _)" "$Y/$f"
done
cat "$LOG"
# third batch (2026-12-07): parsers of the DANGEROUS words (does a later value the parser rejects leave an earlier one in force?)
LOG=/srv/tgos-lab/repo/evidence/fixes/round4b/verdict/fetch_sources_3.log
: > "$LOG"
echo "fetched $(date -u +%FT%TZ)" >> "$LOG"
for f in mm/usercopy.c mm/mm_init.c mm/page_alloc.c fs/debugfs/inode.c fs/proc/base.c drivers/firmware/efi/libstub/efi-stub-helper.c \
         arch/x86/kernel/acpi/boot.c lib/cmdline.c lib/kstrtox.c drivers/iommu/intel/dmar.c drivers/iommu/amd/init.c \
         arch/x86/kernel/pci-dma.c; do
  get "linux-v7.3.5_$(echo $f | tr / _)" "$K/$f?h=v7.3.5"
done
cat "$LOG"
