#!/bin/sh
# run-tpm.sh KERNEL "extra cmdline": as run.sh, with a software TPM 2.0 (swtpm) on tpm-tis
K=$1; X=$2; D=$(mktemp -d)
swtpm socket --tpm2 --tpmstate dir=$D --ctrl type=unixio,path=$D/sock --flags startup-clear --daemon
sleep 1
timeout 600 qemu-system-x86_64 -machine q35 -m 1024 -smp 2 -cpu max -device intel-iommu,intremap=off \
  -chardev socket,id=chrtpm,path=$D/sock -tpmdev emulator,id=tpm0,chardev=chrtpm -device tpm-tis,tpmdev=tpm0 \
  -netdev user,id=n0 -device e1000e,netdev=n0 \
  -kernel "$K" -initrd /tmp/kb/initramfs.cpio.gz \
  -append "console=ttyS0 panic=-1 $X" -nographic -no-reboot 2>&1 | tr -d '\r'
rm -rf $D
