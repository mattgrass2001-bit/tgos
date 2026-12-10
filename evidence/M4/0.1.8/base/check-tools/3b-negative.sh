#!/bin/bash
# Check 3b: negative controls for the module signature verification of 3-keys.sh (needs 3-keys.sh first).
source "$(dirname "$0")/common.sh"
legend
N=$(podman image mount "$NEW_NVIDIA"); trap 'podman image unmount "$NEW_NVIDIA" >/dev/null 2>&1 || true' EXIT
v=$(ls "$N/usr/lib/modules")
IT="usr/lib/modules/$v/kernel/drivers/iommu/iommufd/iommufd.ko"
UB="usr/lib/modules/$v/extra/nvidia/nvidia.ko.xz"
echo "in-tree module: $IT ($(stat -c %s "$N/$IT") bytes); Universal Blue module: $UB"
show python3 -B -I modsig_negative.py "<new-nvidia>/$IT" "<new-nvidia>/$UB" "$W/kernel/new-desktop/builtin-0.pem" "$W/kernel/old-desktop/builtin-0.pem" data/wellknown-keys/universal-blue-ksign-20240711.pem
python3 -B -I "$HERE/modsig_negative.py" "$N/$IT" "$N/$UB" "$W/kernel/new-desktop/builtin-0.pem" "$W/kernel/old-desktop/builtin-0.pem" \
  "$REPO/data/wellknown-keys/universal-blue-ksign-20240711.pem"
echo "=== done $(date -u +%H:%M:%SZ)"
