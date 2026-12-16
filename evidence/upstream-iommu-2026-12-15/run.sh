#!/bin/sh
# run.sh KERNEL INITRAMFS "extra cmdline" [iommu=on|off]: QEMU (TCG), q35 with an emulated Intel IOMMU
K=$1; I=$2; X=$3; IOMMU=${4:-on}
DEV="-device intel-iommu,intremap=off"
[ "$IOMMU" = off ] && DEV=""
timeout ${TIMEOUT:-600} qemu-system-x86_64 -machine q35 -m 1024 -smp 2 -cpu max $DEV \
  -netdev user,id=n0 -device e1000e,netdev=n0 \
  -kernel "$K" -initrd "$I" \
  -append "console=ttyS0 panic=-1 $X" -nographic -no-reboot 2>&1 | tr -d '\r'
