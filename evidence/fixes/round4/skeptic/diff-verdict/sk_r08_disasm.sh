#!/usr/bin/bash
# Skeptic (diff-verdict DV-R08): disassemble amd_iommu_def_domain_type() of the TGOS 0.1.1 kernel (7.3.5-ogc3.1) to see
# whether it tests a PCI vendor ID 0x1002 / display class (the cited 'quirks_force_identity_mapping') or only the PASID
# flag + untrusted + memory encryption (mainline v7.3.5). Read-only podman run on localhost/tgos:dev2.
set -uo pipefail
IMG=localhost/tgos:dev2
W=$(mktemp -d /tmp/sk-r08d.XXXXXX); trap 'rm -rf "$W"' EXIT
run() { timeout 300 podman run --rm --pull=never --network=none "$IMG" "$@"; }
KV=$(run ls /usr/lib/modules | head -1)
run cat /usr/lib/modules/$KV/System.map > "$W/System.map"
run cat /usr/lib/modules/$KV/vmlinuz > "$W/vmlinuz"
off=$(python3 -c 'import sys; print(open(sys.argv[1], "rb").read().index(bytes.fromhex("28b52ffd")))' "$W/vmlinuz")
tail -c +$((off + 1)) "$W/vmlinuz" | zstd -dc -q > "$W/vmlinux" 2>/dev/null
file "$W/vmlinux" | sed "s#$W/##"
start=$(awk '$3=="amd_iommu_def_domain_type"{print $1}' "$W/System.map")
stop=$(sort "$W/System.map" | awk -v s="$start" '$1>s{print $1; exit}')
echo "amd_iommu_def_domain_type: 0x$start .. 0x$stop (next symbol: $(awk -v a="$stop" '$1==a{print $3; exit}' "$W/System.map"))"
objdump -d --no-show-raw-insn --start-address=0x$start --stop-address=0x$stop "$W/vmlinux" | sed -n '/>:/,$p' | sed "s#$W/##" | head -60
echo "--- immediates 0x1002 (ATI vendor) / 0x300 / 0x380 (display class) in the function:"
objdump -d --no-show-raw-insn --start-address=0x$start --stop-address=0x$stop "$W/vmlinux" | grep -c -E '\$0x(1002|300|380|30000|38000)\b' || true
