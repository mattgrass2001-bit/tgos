#!/usr/bin/env bash
# disk.sh OUT.qcow2 stale|clean|living: a disk like the one of the project lead's PC before TGOS (VIRTUAL): EFI partition with a fake Windows folder and, with "stale", what an older Linux
# left there (EFI/fedora/grub.cfg that names a file system that does not exist any more, E-062); Microsoft's reserved partition, NTFS "Windows", 100 GB of free space, recovery partition.
# "living": the file system that EFI/fedora/grub.cfg names exists, so another Linux on this disk starts from that folder. No Microsoft software is in it.
set -euo pipefail
OUT="${1:?OUT.qcow2}"; KIND="${2:?stale, clean or living}"; RAW="$OUT.raw"; T=$(mktemp -d); LOOPS=()
trap 'for l in "${LOOPS[@]}"; do losetup -d "$l" 2>/dev/null || true; done; rm -r "$T"' EXIT
truncate -s 112G "$RAW"
sgdisk -o -n1:2048:+100M -t1:EF00 -n2:0:+16M -t2:0C01 -n3:0:+8G -t3:0700 -n4:-949M:0 -t4:2700 "$RAW" >/dev/null
[[ "$KIND" != living ]] || sgdisk -n5:0:+1G -t5:8300 "$RAW" >/dev/null
part() { local a; read -r -a a < <(sfdisk -J "$RAW" | python3 -I -c 'import json, sys; x = json.load(sys.stdin)["partitiontable"]["partitions"][int(sys.argv[1]) - 1]; print(x["start"] * 512, x["size"] * 512)' "$1")
  P=$(losetup -f --show -o "${a[0]}" --sizelimit "${a[1]}" "$RAW"); LOOPS+=("$P"); }
part 1; ESP=$P; part 3; WIN=$P; part 4; REC=$P
mkfs.vfat -F 32 -n SYSTEM "$ESP" >/dev/null
echo "a test file of the TGOS lab, not Windows" >"$T/bootmgfw.efi"
cat >"$T/grub.cfg" <<'G'
search --no-floppy --root-dev-only --fs-uuid --set=dev 1b4e28ba-2fa1-41d2-883f-0016d3cca427
set prefix=($dev)/grub2
export $prefix
configfile $prefix/grub.cfg
G
mmd -i "$ESP" ::/EFI ::/EFI/Boot ::/EFI/Microsoft ::/EFI/Microsoft/Boot
mcopy -i "$ESP" "$T/bootmgfw.efi" ::/EFI/Microsoft/Boot/bootmgfw.efi
mcopy -i "$ESP" "$T/bootmgfw.efi" ::/EFI/Boot/bootx64.efi
if [[ "$KIND" == living ]]; then part 5; mkfs.ext4 -q -L boot -U 1b4e28ba-2fa1-41d2-883f-0016d3cca427 "$P"; fi
if [[ "$KIND" != clean ]]; then mmd -i "$ESP" ::/EFI/fedora; mcopy -i "$ESP" "$T/grub.cfg" ::/EFI/fedora/grub.cfg; fi
mkfs.ntfs -q -Q -L Windows "$WIN"; mkfs.ntfs -q -Q -L Recovery "$REC"
head -c 16M /dev/urandom >"$T/my-photos.bin"; ntfscp -q "$WIN" "$T/my-photos.bin" /my-photos.bin
sync
mdir -i "$ESP" -/ -b ::/
for p in "$WIN" "$REC"; do sha256sum <"$p" | cut -c1-16; done | tee "$OUT.windows-partitions"
sgdisk -p "$RAW" | tail -5
for l in "${LOOPS[@]}"; do losetup -d "$l"; done; LOOPS=()
qemu-img convert -f raw -O qcow2 "$RAW" "$OUT"; rm "$RAW"; chmod a-w "$OUT"; ls -la "$OUT"
