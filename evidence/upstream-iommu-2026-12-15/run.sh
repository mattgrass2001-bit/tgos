#!/bin/sh
# run.sh KERNEL "extra cmdline" [iommu=on|off]  -> runs the test initramfs in QEMU (TCG), q35 with an emulated Intel IOMMU
K=$1; X=$2; IOMMU=${3:-on}
DEV="-device intel-iommu,intremap=off"
[ "$IOMMU" = off ] && DEV=""
timeout 600 qemu-system-x86_64 -machine q35 -m 1024 -smp 2 -cpu max $DEV \
  -netdev user,id=n0 -device e1000e,netdev=n0 \
  -kernel "$K" -initrd /tmp/kb/initramfs.cpio.gz \
  -append "console=ttyS0 panic=-1 $X" -nographic -no-reboot 2>&1 | tr -d '\r'
