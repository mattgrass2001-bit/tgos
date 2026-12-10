#!/usr/bin/env bash
# How the stick image of 2026-12-10 was built (run as root in the lab; usb-stick-0.1.7.txt has its output and the write):
# the TGOS 0.1.7 installer ISO, plus a third GPT partition TGOS-DATA (FAT32) with the hand-off files.
#
#   usb-stick-0.1.7-build.sh INSTALLER.iso DATA-FOLDER WORK-FOLDER [DATA-SIZE-GiB, default 2]
#
# Why the media check's checksum is implanted again: implantisomd5's checksum covers the ISO's system area, where the partition tables live
# (sectors 0-63). With a third partition the untouched installer fails "Test this media" ("It is not recommended to use this media"), so
# implantisomd5 --force writes the checksum for the new table. Then only the partition tables and the checksum field differ from the ISO;
# the script counts the differing bytes by area. Needs sgdisk, losetup, mkfs.vfat, fsck.vfat, checkisomd5 and implantisomd5 (isomd5sum).
set -euo pipefail
ISO="${1:?installer ISO}"; DATA="${2:?folder with the hand-off files and their SHA256SUMS}"; W="${3:?work folder}"; GIB="${4:-2}"
IMG=$W/stick.img; MNT=$W/mnt
mountpoint -q "$MNT" 2>/dev/null && umount "$MNT"
for l in $(losetup -j "$IMG" 2>/dev/null | cut -d: -f1); do losetup -d "$l"; done
rm -rf "$W"; mkdir -p "$W" "$MNT"
cp "$ISO" "$IMG"
isosize=$(stat -c %s "$ISO")
echo "--- ISO: $isosize bytes, sha256 $(sha256sum < "$ISO" | cut -c1-64)"
truncate -s $((isosize + GIB*1024*1024*1024)) "$IMG"
sgdisk -e "$IMG" >/dev/null
last=$(sgdisk -p "$ISO" 2>/dev/null | awk '$1 ~ /^[0-9]+$/ {e=$3} END {print e}')   # end of the ISO's last partition (the ESP)
START=$(( ( (last + 64) / 2048 + 1 ) * 2048 ))                                      # 1 MiB aligned, after the ISO's old backup GPT
sgdisk -n 3:$START:0 -t 3:0700 -c 3:TGOS-DATA "$IMG" >/dev/null
sgdisk -p "$IMG" | tail -4; sgdisk -v "$IMG" | grep -E "No problems|problem" | head -2
END=$(sgdisk -i 3 "$IMG" | sed -n 's/^Last sector: \([0-9]*\).*/\1/p')
LOOP=$(losetup -f --show -o $((START*512)) --sizelimit $(((END-START+1)*512)) "$IMG")
mkfs.vfat -F 32 -n TGOS-DATA "$LOOP" >/dev/null
mount "$LOOP" "$MNT"
cp -r "$DATA"/. "$MNT"/
( cd "$MNT" && sha256sum -c --quiet SHA256SUMS && echo "--- files on the data partition: $(find . -type f | wc -l), SHA256SUMS all OK" )
df -h "$MNT" | tail -1
umount "$MNT"; fsck.vfat -n "$LOOP" | tail -1; losetup -d "$LOOP"
echo "--- media check before implanting again:"; (checkisomd5 "$IMG" 2>&1 || true) | tail -1
implantisomd5 --force "$IMG" | tail -2
echo "--- media check after:"; checkisomd5 --verbose "$IMG" 2>&1 | tail -2
echo "--- boot code (bytes 0-439) unchanged: $(cmp -n 440 "$ISO" "$IMG" >/dev/null && echo yes || echo NO)"
echo "--- bytes of the ISO region that differ, by area:"
cmp -l -n "$isosize" "$ISO" "$IMG" | awk '{o=$1-1; if (o < 32768) a["system area (partition tables, sectors 0-63)"]++; else if (o >= 32768 && o < 34816) a["primary volume descriptor (sector 16: the implanted checksum)"]++; else a["OTHER: " o]++} END {for (k in a) print "   " a[k] " bytes in " k}'
echo "--- image: $(stat -c %s "$IMG") bytes, sha256 $(sha256sum < "$IMG" | cut -c1-64)"
