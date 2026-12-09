#!/usr/bin/env bash
# Lab only: give a bench VM a RAM-backed scratch disk for the storage tests (run as root inside tgos-lab).
#
# Why: the VM's system disk is a qcow2 file on the lab's shared virtual disk (host write-back cache). Other lab
# users' I/O makes guest storage numbers bimodal (lab finding M7: 4k random read ~8,000 or ~150 IOPS in the SAME
# boot mode from one boot to the next). A raw image in /dev/shm removes the host disk from the path, so what is
# left is the guest's own block/DMA path - including the emulated VT-d that Protected Gaming Mode turns on - which is
# what the protected-vs-general comparison is about. Still VIRTUAL: QEMU emulates the IOMMU in user space (through
# nested virtualization here), far slower than real VT-d/AMD-Vi hardware.
#
#   lab-scratch-disk.sh VM attach [--size MIB]   stop VM, create /dev/shm image, start VM with it (behind the vIOMMU
#                                               like the system disk), format + mount it at /var/tmp/tgos-bench-scratch
#                                               (fstab, nofail) in the guest
#   lab-scratch-disk.sh VM detach               remove the fstab line, stop the VM, delete the image (VM left stopped)
# Then: python3 bench/run.py --target vm:VM --areas sysinfo,perf --perf-tests io,net \
#         --io-dir /var/tmp/tgos-bench-scratch --io-size 512M ...   (warm reboots only: a cold boot restarts QEMU
#         without the scratch disk, so do not combine with --cold-boots)
set -euo pipefail
BENCH="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$BENCH/../lab/lib.sh"
VM="${1:?usage: lab-scratch-disk.sh VM attach|detach [--size MIB]}"; ACTION="${2:?attach|detach}"; shift 2
SIZE=1024
while [[ $# -gt 0 ]]; do
  case "$1" in
    --size) SIZE="$2"; shift 2 ;;
    *) die "unknown option $1" ;;
  esac
done
load_vm "$VM"
IMG="/dev/shm/tgos-bench-$VM-scratch.raw"
LABEL=tgosbenchio
MNT=/var/tmp/tgos-bench-scratch
vssh() { "$REPO/lab/vm-ssh.sh" "$VM" "$@"; }

case "$ACTION" in
  attach)
    [[ "$SIZE" -le 2048 ]] || die "lab policy: keep the RAM-backed scratch disk small (<= 2048 MiB)"
    vm_running && "$REPO/lab/vm-stop.sh" "$VM"
    rm -f "$IMG"
    truncate -s "${SIZE}M" "$IMG"
    # behind the vIOMMU exactly like the system disk (vm-start.sh --iommu on adds the same options to its devices)
    extra="-drive file=$IMG,if=none,id=scratch0,format=raw,cache=writeback"
    extra+=" -device virtio-blk-pci,drive=scratch0,serial=$LABEL,disable-legacy=on,iommu_platform=on,ats=on"
    "$REPO/lab/vm-start.sh" "$VM" --sb on --tpm on --iommu on --wait-ssh 240 --extra "$extra"
    vssh "sudo bash -s" <<EOF
set -euo pipefail
dev=/dev/disk/by-id/virtio-$LABEL
for _ in \$(seq 30); do [[ -e \$dev ]] && break; sleep 1; done
[[ -e \$dev ]] || { echo "scratch disk \$dev not visible in the guest" >&2; exit 1; }
blkid -L $LABEL >/dev/null 2>&1 || mkfs.ext4 -q -F -L $LABEL -E lazy_itable_init=0,lazy_journal_init=0 \$dev
mkdir -p $MNT
grep -q "LABEL=$LABEL" /etc/fstab || echo "LABEL=$LABEL $MNT ext4 defaults,nofail,x-systemd.device-timeout=10s 0 0" >>/etc/fstab
systemctl daemon-reload
mountpoint -q $MNT || mount $MNT
findmnt $MNT
EOF
    log "$VM: scratch disk $IMG (${SIZE} MiB, RAM) mounted at $MNT"
    ;;
  detach)
    if vm_running; then
      vssh "sudo sed -i '/LABEL=$LABEL /d' /etc/fstab; sudo umount $MNT 2>/dev/null || true" || true
      "$REPO/lab/vm-stop.sh" "$VM"
    fi
    rm -f "$IMG"
    log "$VM: scratch disk removed; VM stopped"
    ;;
  *) die "unknown action $ACTION (attach|detach)" ;;
esac
