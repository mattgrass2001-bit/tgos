#!/bin/bash
# What the base's systemd-gpt-auto-generator makes of the partitions behind the root file system. No VM: the base's own program runs in a chroot, on a disk that is a file. As root.
#   generator.sh ROOT    ROOT: the unpacked files of the base (tools/unpack-base.py). They are only read.
set -euo pipefail
W=$(mktemp -d); L=""
end() { umount -R -l "$W/m" 2>/dev/null || true; if [[ -n "$L" ]]; then partx -d "$L" || true; losetup -d "$L"; rm -f "$L"p*; fi; rm -rf --one-file-system "$W"; }
trap end EXIT
truncate -s 700M "$W/disk"
sfdisk -q "$W/disk" <<P
label: gpt
size=100M, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B
size=100M, type=0FC63DAF-8483-4772-8E79-3D69D8477DE4
size=100M, type=0657FD6D-A4AB-43C4-84E5-0933C84B4F4F
size=100M, type=933AC7E1-2EB4-4F13-B844-0E14E2AEF915
size=50M, type=3B8F8425-20E0-4F3B-907F-1A25A76F98E8
P
L=$(losetup -f --show "$W/disk"); l=${L##*/}; partx -a "$L"
for n in 1 2 3 4 5; do at=$(cat "/sys/block/$l/${l}p$n/dev"); [[ -b "${L}p$n" ]] || mknod "${L}p$n" b "${at%:*}" "${at#*:}"; ln -sfn "../${l}p$n" "/dev/block/$at"; done
mkfs.vfat "${L}p1" >/dev/null; for n in 2 4 5; do mkfs.ext4 -q "${L}p$n"; done
mkswap -q "${L}p3"; printf 'S1SUSPEND\0' | dd of="${L}p3" bs=1 seek=4086 conv=notrunc status=none
mkdir "$W"/{u,w,m}; mount -t overlay o -o "lowerdir=$1,upperdir=$W/u,workdir=$W/w" "$W/m"
mount --rbind /dev "$W/m/dev"; mount --make-rslave "$W/m/dev"; mount -t proc p "$W/m/proc"; mount --rbind /sys "$W/m/sys"; mount --make-rslave "$W/m/sys"; mount -t tmpfs t "$W/m/run"
mkdir -p "$W/m/run/systemd" "$W/m/run/units"; ln -s "/dev/block/$(cat "/sys/block/$l/${l}p2/dev")" "$W/m/run/systemd/volatile-root"          # as ostree-prepare-root says where / is
echo "the disk: 1 EFI, 2 the root file system of TGOS, 3 swap ($(blkid -p -o value -s TYPE "${L}p3")), 4 Linux home, 5 Linux server data"
G=/usr/lib/systemd/system-generators/systemd-gpt-auto-generator
chroot "$W/m" env SYSTEMD_LOG_LEVEL=info $G /run/units /run/units /run/units
cd "$W/m/run/units"
for unit in *; do
  [[ -f "$unit" ]] || continue
  echo "--- $unit"; grep -E '^(What|Where|Options)=' "$unit"
done | sed -E 's/diskseq([-/]|\\x2d)[0-9]+/diskseq\1N/g'
echo "--- wanted or needed by"; find . -type l | sed -E 's/diskseq([-/]|\\x2d)[0-9]+/diskseq\1N/g' | sort
