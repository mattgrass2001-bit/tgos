#!/usr/bin/bash
# Skeptic live check (guest side, root): N-11 / threat-model R2 - root gives an unbound device's IOMMU group an identity
# (passthrough) domain. Same steps as lab/image-hardening-experiment.sh. Arg: attack | restore
set -u
dev=""; for d in /sys/bus/pci/devices/*; do [ "$(cat $d/vendor)" = 0x1af4 ] && [ "$(cat $d/device)" = 0x1044 ] && dev=${d##*/}; done
[ -n "$dev" ] || { echo "no virtio-rng"; exit 0; }
grp=$(basename "$(readlink /sys/bus/pci/devices/$dev/iommu_group)")
case "${1:-attack}" in
attack)
  drv=$(basename "$(readlink /sys/bus/pci/devices/$dev/driver)")
  echo "device=$dev (virtio-rng) group=$grp driver=$drv type_before=$(cat /sys/kernel/iommu_groups/$grp/type)"
  echo "$dev" > /sys/bus/pci/devices/$dev/driver/unbind; echo "unbind rc=$?"
  echo identity > /sys/kernel/iommu_groups/$grp/type; echo "write identity (root shell) rc=$?"
  echo "type_after=$(cat /sys/kernel/iommu_groups/$grp/type)"
  ;;
restore)
  echo DMA > /sys/kernel/iommu_groups/$grp/type 2>/dev/null
  echo "$dev" > /sys/bus/pci/drivers/virtio-pci/bind 2>/dev/null
  echo "restored: type=$(cat /sys/kernel/iommu_groups/$grp/type) driver=$(basename "$(readlink /sys/bus/pci/devices/$dev/driver 2>/dev/null)" 2>/dev/null)"
  ;;
esac
