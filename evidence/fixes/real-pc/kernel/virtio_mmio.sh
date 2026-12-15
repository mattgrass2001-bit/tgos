#!/bin/bash
# What does the word virtio_mmio.device=<size>@<physical address>:<irq> do? Boots the kernel AND the initramfs of a base image (its systemd, its modules)
# with TGOS's real protected line plus the words given (VIRTUAL: QEMU/KVM, no disk, so the boot ends at the missing root file system).
# The VM has an ivshmem card: 1 MiB of memory behind a PCI address, filled from a file on the host and readable there afterwards. It stands for any
# memory behind a physical address that something other than the kernel can write, e.g. the memory of a graphics card.
# usage (lab, root): bash virtio_mmio.sh IMAGE_ROOT OUT.log SECONDS CARD_FILE "WORDS" [qemu arguments]
set -eu
M=$1; OUT=$2; SEC=$3; CARD=$4; WORDS=$5; shift 5
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); REPO=$(cd "$HERE/../../../.." && pwd)
K=$(ls -d "$M"/usr/lib/modules/*)
LINE=$(python3 -B - "$REPO" "$K" <<'PY'
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1] + "/evidence/fixes/real-pc/kernel")
import param_sweep
old = param_sweep.old_sweep()
old.KDIR = Path(sys.argv[2])
print(old.gen_kargs()[0])
PY
)
timeout "$SEC" nice -n 10 qemu-system-x86_64 -name "kern-vmmio" -machine q35,accel=kvm,kernel-irqchip=split -cpu host -smp 2 -m "${MEM:-2048}" -kernel "$K/vmlinuz" -initrd "$K/initramfs.img" \
  -append "console=ttyS0,115200 loglevel=7 log_buf_len=1M $LINE $WORDS" -display none -monitor none -nic none -no-reboot -serial "file:$OUT" \
  -device intel-iommu,intremap=on,caching-mode=on -object "memory-backend-file,id=card,share=on,mem-path=$CARD,size=1M" -device ivshmem-plain,memdev=card,addr=0x10 "$@" || true
