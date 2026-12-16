#!/bin/sh
# The kernel configurations of E-109. Run in a v7.4-rc7 tree.
# Main configuration (runs A to H, J, the K runs of the unpatched kernel and of patch 1 alone):
# x86_64 defconfig of v7.4-rc7, then these changes.
make defconfig
./scripts/config -e IOMMU_SUPPORT -e INTEL_IOMMU -d INTEL_IOMMU_DEFAULT_ON -e SECURITY -e SECURITYFS \
  -e SECURITY_LOCKDOWN_LSM -e SECURITY_LOCKDOWN_LSM_EARLY -e LOCK_DOWN_KERNEL_FORCE_NONE -e INTEGRITY -e IMA \
  -e TCG_TPM -e TCG_TIS -e E1000E -e DEVTMPFS -e DEVTMPFS_MOUNT -d DEBUG_INFO -e DEBUG_INFO_NONE \
  -e PROVE_LOCKING -e DEBUG_ATOMIC_SLEEP
./scripts/config --set-str LSM "lockdown,capability,landlock,yama,ima"
make olddefconfig
make -j5 bzImage
# Second configuration (runs I, L and the K runs of the whole series): the main one plus VFIO with its no-IOMMU mode
# and the hung-task detector. The resulting difference of .config is in config-vfio-delta.txt.
#   ./scripts/config -e VFIO -e VFIO_PCI -e VFIO_NOIOMMU -e IOMMUFD -e DETECT_HUNG_TASK --set-val DEFAULT_HUNG_TASK_TIMEOUT 8
#   make olddefconfig && make -j5 bzImage
# Run I uses this configuration with test-only-sleep.diff applied on top of the series.
