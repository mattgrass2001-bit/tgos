#!/usr/bin/env bash
# vm-disk.sh DISK OUT.raw: a soft PC's disk (a raw file, or a folder with disk.raw; the PC is off) made ready for a whole PC (lab/vm-create.sh --base). LAB ONLY, as root.
# So an update can be loaded in two minutes on a soft PC, and its starts be seen with the real firmware, GRUB, kernel and SELinux. The soft PC runs without SELinux,
# so what it wrote has no label: setfiles, from the version on the disk, writes them. The EFI partition gets its line in /etc/fstab and the kernel's
# key, as the installer leaves them.
set -euo pipefail
SRC=$1 OUT=$2; [[ -d $SRC ]] && SRC=$SRC/disk.raw
cp --reflink=auto --sparse=always "$SRC" "$OUT"
L=$(losetup -f --show "$OUT"); M=$(mktemp -d)
trap 'umount -R "$M" 2>/dev/null || true; for i in 1 2 3; do delpart "$L" $i 2>/dev/null || true; done; losetup -d "$L"; rmdir "$M"' EXIT
for i in 1 2 3; do read -r a b < <(sgdisk -i$i "$OUT" | awk '/First sector/{a=$3}/Last sector/{b=$3}END{print a, b-a+1}'); addpart "$L" $i "$a" "$b"; done
mount -o subvol=root,compress=zstd:1,noatime "${L}p3" "$M"; mount "${L}p2" "$M/boot"
EFI=$(blkid -s UUID -o value "${L}p1")
for D in "$M"/ostree/deploy/default/deploy/*.*; do
	[[ -d $D ]] || continue
	grep -q /boot/efi "$D/etc/fstab" || echo "UUID=$EFI /boot/efi vfat umask=0077,shortname=winnt 0 2" >>"$D/etc/fstab"
	unshare -m --propagation private bash -euc '
		mount --bind "$1" "$1"; mount --bind "$2/ostree/deploy/default/var" "$1/var"; mount --bind "$2/boot" "$1/boot"; mount -t proc proc "$1/proc"; mount -t tmpfs tmpfs "$1/tmp"
		C=etc/selinux/targeted/contexts/files/file_contexts; chroot "$1" setfiles -F /$C /etc /var /boot' x "$D" "$M" 2>&1 | tail -3
done
D=$(ls -d "$M"/ostree/deploy/default/deploy/*.*/ | head -1)
mcopy -o -i "${L}p1" "$D/etc/pki/akmods/certs/akmods-ublue.der" ::/TGOS-KERNEL-KEY.cer                # not by mount: a cloud kernel may not know vfat
sync
echo "$OUT: $(ls "$M/boot/loader/entries" | tr '\n' ' ')"
