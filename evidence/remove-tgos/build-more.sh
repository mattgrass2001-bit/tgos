#!/bin/sh
# Extra disk variants for this research. Run after build.sh, inside this folder.
set -eu
BASE=${BASE:-/tmp/base/root}
export MTOOLS_SKIP_CHECK=1
esp() { echo "$1@@1048576"; }
CFG=$BASE/usr/lib/bootupd/grub2-static

# fallback path holds Windows' boot manager (stand-in); TGOS whole
cp --sparse=always disks/before.img disks/winfb.img
mcopy -o -i "$(esp disks/winfb.img)" work/bootmgfw.efi ::/EFI/BOOT/BOOTX64.EFI

# ... then the disk's own EFI/fedora/shimx64.efi is copied back over it
cp --sparse=always disks/winfb.img disks/copyback.img
mcopy -i "$(esp disks/copyback.img)" ::/EFI/fedora/shimx64.efi work/own-shim.efi
mcopy -o -i "$(esp disks/copyback.img)" work/own-shim.efi ::/EFI/BOOT/BOOTX64.EFI

start() { sgdisk -i "$1" disks/before.img | awk '/First sector/ {print $3}'; }
P4=$(start 4)
bootfs() {  # NAME DIR: a disk like before.img whose /boot partition is made from DIR
    truncate -s 200M work/$1.ext4
    mke2fs -q -F -t ext4 -L boot -U 22222222-2222-4222-8222-222222222222 -d "$2" work/$1.ext4
    cp --sparse=always disks/before.img disks/$1.img
    dd if=/dev/zero of=disks/$1.img bs=512 seek="$P4" count=409600 conv=notrunc status=none
    dd if=work/$1.ext4 of=disks/$1.img bs=512 seek="$P4" conv=notrunc,sparse status=none
}
# /boot mounts, grub2/grub.cfg is gone
rm -rf work/nocfg && mkdir -p work/nocfg/grub2 && bootfs nocfg work/nocfg
# /boot mounts, grub2/grub.cfg is empty (0 bytes)
rm -rf work/emptycfg && mkdir -p work/emptycfg/grub2 && : >work/emptycfg/grub2/grub.cfg && bootfs emptycfg work/emptycfg
# /boot's file system is damaged: the first 64 KiB of the partition overwritten
cp --sparse=always disks/before.img disks/badfs.img
dd if=/dev/urandom of=disks/badfs.img bs=512 seek="$P4" count=128 conv=notrunc status=none
# the ESP's own EFI/fedora/grub.cfg is gone (TGOS's partitions whole)
cp --sparse=always disks/before.img disks/noespcfg.img
mdel -i "$(esp disks/noespcfg.img)" ::/EFI/fedora/grub.cfg
# bootupd's static menu as /boot/grub2/grub.cfg (joined in the order of its files), no boot entries under loader/entries
rm -rf work/noentries && mkdir -p work/noentries/grub2 work/noentries/loader/entries
cat $CFG/grub-static-pre.cfg $CFG/configs.d/*.cfg >work/noentries/grub2/grub.cfg
bootfs noentries work/noentries
# the same with one boot entry whose kernel and initramfs are gone
rm -rf work/nokernel && cp -r work/noentries work/nokernel
printf 'title TGOS stand-in entry\nversion 1\nlinux /gone/vmlinuz\ninitrd /gone/initramfs.img\noptions root=UUID=x\n' >work/nokernel/loader/entries/ostree-1.conf
bootfs nokernel work/nokernel
echo built-mine
