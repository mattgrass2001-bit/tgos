#!/bin/sh
# boot.sh BZIMAGE INITRD: runs the test in QEMU without KVM; needs no Bluetooth hardware
exec timeout 170 qemu-system-x86_64 -M q35 -cpu max -m 512 -smp 1 -nographic -no-reboot -kernel "$1" -initrd "$2" \
  -append "console=ttyS0 loglevel=4 panic=1 rdinit=/init"
