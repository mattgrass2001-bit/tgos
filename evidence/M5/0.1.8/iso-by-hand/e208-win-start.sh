#!/usr/bin/bash
# E-208, second run: a disk like a Windows PC's (evidence/fixes/real-pc/installer/tools/disk.sh clean: EFI partition with a test file where
# Windows' boot loader would be, Microsoft's reserved partition, NTFS "Windows" with a 16 MB file, 100 GB free, NTFS "Recovery"), as the base
# of a new VM `iso-hand-win`, started from the released 0.1.8 installer ISO as in the first run.
set -euo pipefail; export HOME=/root; cd /srv/tgos-lab/work/dev-checkout; source lab/lib.sh
VM=iso-hand-win; ISO=/srv/tgos-lab/images/tgos/tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso; W=/srv/tgos-lab/work/iso-hand
lab/vm-stop.sh iso-hand 2>&1 | tail -1 || true
echo "##### $(date -u +%T) ISO sha256 $(sha256sum $ISO | cut -d' ' -f1)"
[[ ! -d "$(vm_dir $VM)" ]] || { echo "!! VM $VM exists already"; exit 1; }
rm -f $W/win-disk.qcow2 $W/win-disk.qcow2.windows-partitions
bash evidence/fixes/real-pc/installer/tools/disk.sh $W/win-disk.qcow2 clean
lab/vm-create.sh $VM --base $W/win-disk.qcow2 --size 112G --mem 4096 --cpus 4
lab/vm-start.sh $VM --sb on --tpm on --iommu on --cdrom "$ISO" --extra "-device qemu-xhci -device usb-tablet"
echo "##### $(date -u +%T) started"
