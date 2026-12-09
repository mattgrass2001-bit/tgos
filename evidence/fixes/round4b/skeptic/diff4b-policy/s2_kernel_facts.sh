#!/bin/bash
# Skeptic D4BP-2: is the 7.4 behaviour (the iGPU always in an identity domain) in the kernel TGOS ships, and how does TGOS get another kernel?
K=/srv/tgos-lab/r4b-verdict/kernel; S=/srv/tgos-lab/r4b-verdict/src; R=/srv/tgos-lab/repo
echo "== TGOS kernel: $(strings -a $K/vmlinux | grep -m1 -o 'Linux version [^ ]*'); vmlinuz $(sha256sum $K/vmlinuz | cut -c1-16) = the image's: $(podman run --rm --pull=never --network=none localhost/tgos:dev2 bash -c 'sha256sum /usr/lib/modules/*/vmlinuz' | cut -c1-16)"
a=$(awk '$3=="amd_iommu_def_domain_type"{print $1}' $K/System.map); b=$(awk -v a="$a" '$1>a && $2 ~ /[tT]/ {print $1; exit}' $K/System.map)
echo "== amd_iommu_def_domain_type in its machine code: compares with the AMD/ATI vendor id 0x1002 (7.4: quirks_force_identity_mapping): $(objdump -d --no-show-raw-insn --start-address=0x$a --stop-address=0x$b $K/vmlinux | grep -cE '\$0x1002') (0 = the 7.3 logic: PASID-capable devices, not with force_isolation)"
echo "== source: quirks_force_identity_mapping in v7.3.5: $(grep -c quirks_force_identity_mapping $S/linux-v7.3.5_drivers_iommu_amd_iommu.c), linux-7.3.y: $(grep -c quirks_force_identity_mapping $S/linux-7.3.y_drivers_iommu_amd_iommu.c), v7.4-rc1: $(grep -c quirks_force_identity_mapping $S/linux-v7.4-rc1_drivers_iommu_amd_iommu.c), v7.4-rc6: $(grep -c quirks_force_identity_mapping $S/linux-v7.4-rc6_drivers_iommu_amd_iommu.c)"
echo "== TGOS's base (and with it the kernel) is pinned by digest; a new kernel needs a deliberate new TGOS build:"
grep -nE '^ARG BASE_(IMAGE|VERSION)' $R/image/Containerfile | cut -c1-140
echo "== the rule in the hardening script, unchanged by round 4b: $(cmp -s /srv/tgos-lab/snap/pre-r4b-20261204/image/files/usr/libexec/tgos/tgos-protected-hardening $R/image/files/usr/libexec/tgos/tgos-protected-hardening && echo 'script identical to the pre-round-4b snapshot')"
grep -n 'identity' $R/image/files/usr/libexec/tgos/tgos-protected-hardening | sed -n '1,12p' | cut -c1-170
