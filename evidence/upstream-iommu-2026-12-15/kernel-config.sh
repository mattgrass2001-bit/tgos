#!/bin/sh
# The kernel configuration of every run (E-109): x86_64 defconfig of v7.4-rc7, then these changes. Run in the kernel tree.
make defconfig
./scripts/config -e IOMMU_SUPPORT -e INTEL_IOMMU -d INTEL_IOMMU_DEFAULT_ON -e SECURITY -e SECURITYFS \
  -e SECURITY_LOCKDOWN_LSM -e SECURITY_LOCKDOWN_LSM_EARLY -e LOCK_DOWN_KERNEL_FORCE_NONE -e INTEGRITY -e IMA \
  -e TCG_TPM -e TCG_TIS -e E1000E -e DEVTMPFS -e DEVTMPFS_MOUNT -d DEBUG_INFO -e DEBUG_INFO_NONE \
  -e PROVE_LOCKING -e DEBUG_ATOMIC_SLEEP
./scripts/config --set-str LSM "lockdown,capability,landlock,yama,ima"
make olddefconfig
make -j5 bzImage
