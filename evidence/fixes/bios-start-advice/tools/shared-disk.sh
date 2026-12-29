#!/usr/bin/env bash
# shared-disk.sh BASE WORK     as root, inside `unshare -m --pid --fork --kill-child`
#   What the boot program of a system that is installed the old BIOS way does to a Windows on the same disk. BASE: Bazzite's image, unpacked (never written: an overlay lies above it).
#   The disk is a file in WORK with an MBR, Windows' two partitions (empty, only their kind) and two of Linux. Words stand in for Windows' start code. The installation is bootupd's, which Anaconda calls the same way.
set -u
BASE=$1 W=$2; R=$W/root; rm -rf "$W"; mkdir -p "$W"/{up,wk,root}
truncate -s 4G "$W/disk"; printf 'label: dos\n2048,100M,7,*\n,1G,7\n,1G,83\n,,83\n' | sfdisk -q "$W/disk"
printf 'START-CODE-OF-WINDOWS' | dd of="$W/disk" conv=notrunc bs=1 seek=128 status=none     # behind the first 90 bytes, which GRUB keeps
L=$(losetup -Pf --show "$W/disk"); trap 'umount -R "$R/target" 2>/dev/null; losetup -d "$L"' EXIT
partx -a "$L" 2>/dev/null; sleep 1; mkfs.ext4 -q "${L}p3"; mkfs.ext4 -q "${L}p4"
mount -t overlay overlay -o "lowerdir=$BASE,upperdir=$W/up,workdir=$W/wk" "$R" || exit 1
mount --bind /proc "$R/proc"; mount --rbind /dev "$R/dev"; mount --rbind /sys "$R/sys"; mkdir -p "$R/target"; mount "${L}p4" "$R/target"; mkdir "$R/target/boot"; mount "${L}p3" "$R/target/boot"
first() { dd if="$L" bs=440 count=1 status=none | strings -n 4 | paste -sd' '; }
echo "the disk: $(sfdisk -l -o Boot,Size,Id,Type "$L" | tail -4 | tr -s ' ' | paste -sd'|')"
echo "words in the start code (the first 440 bytes of the disk), before: $(first)"
chroot "$R" env PATH=/usr/bin:/usr/sbin bootupctl backend install --auto --write-uuid --device "$L" /target | tail -1; echo "bootupctl backend install ended with ${PIPESTATUS[0]}"
echo "words in the start code, after: $(first)"
echo "bytes of GRUB in the sectors 1 to 33, which a GPT needs: $(dd if="$L" bs=512 skip=1 count=33 status=none | tr -d '\0' | wc -c)"
echo "entries in the boot menu that it wrote ($(find "$R/target/boot" -name '*.cfg' | sed "s#$R/target##" | sort | paste -sd' ')):"; grep -nE '^ *(menuentry|blscfg|source)' "$R/target/boot/grub2/grub.cfg"
echo "lines there that name Windows or can start another system: $(grep -riE 'windows|chainloader|ntldr|os-prober' "$R/target/boot" --include='*.cfg' | wc -l)"
