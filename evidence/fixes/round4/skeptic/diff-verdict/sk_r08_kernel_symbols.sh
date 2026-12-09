#!/usr/bin/bash
# Skeptic (diff-verdict DV-R08): does the TGOS 0.1.1 kernel (7.3.5-ogc3.1, OGC patches included) contain the function
# checks.py's AMD-APU-iGPU exemption cites (quirks_force_identity_mapping)? Read-only podman run on localhost/tgos:dev2.
set -uo pipefail
IMG=localhost/tgos:dev2
W=$(mktemp -d /tmp/sk-r08.XXXXXX); trap 'rm -rf "$W"' EXIT
run() { timeout 300 podman run --rm --pull=never --network=none "$IMG" "$@"; }
KV=$(run ls /usr/lib/modules | head -1)
echo "image: $IMG ($(podman image inspect --format '{{.Id}}' $IMG | cut -c1-12)); kernel $KV"
run cat /usr/lib/modules/$KV/System.map > "$W/System.map"
run cat /usr/lib/modules/$KV/vmlinuz > "$W/vmlinuz"
off=$(python3 -c 'import sys; print(open(sys.argv[1], "rb").read().index(bytes.fromhex("28b52ffd")))' "$W/vmlinuz")
tail -c +$((off + 1)) "$W/vmlinuz" | zstd -dc -q > "$W/vmlinux" 2>/dev/null
echo "System.map: $(wc -l < "$W/System.map") symbols; vmlinux $(stat -c %s "$W/vmlinux") bytes"
for s in quirks_force_identity_mapping amd_iommu_def_domain_type pdev_get_caps pdev_pasid_supported \
         iommu_init_device amd_iommu_gt_ppr_supported; do
  printf '  %-34s System.map: %s\n' "$s" "$(grep -c -E " $s(\.[a-z0-9.]+)?\$" "$W/System.map")"
done
echo "  string 'quirks_force_identity' anywhere in vmlinux (kallsyms names are compressed, so 0 here is not proof;"
echo "  System.map lists every non-inlined static function): $(grep -a -c 'quirks_force_identity' "$W/vmlinux")"
grep -E ' (amd_iommu_def_domain_type|quirks_force_identity_mapping)' "$W/System.map"
