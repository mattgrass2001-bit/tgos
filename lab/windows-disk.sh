#!/usr/bin/env bash
# A disk with the partitions that the setup of Windows 11 makes (EFI, reserved, C:, recovery) and a few files of ours in them: for tests of the installer, which must leave such a disk alone
# or show what is on it. There is no Microsoft software in it, and nothing starts from it.
#
#   lab/windows-disk.sh OUT.raw [MIB]     (default 32768; the file is sparse). Also writes OUT.raw.sha256
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need sfdisk losetup mkfs.vfat mkfs.ntfs mmd mcopy ntfscp sha256sum
OUT="${1:?usage: windows-disk.sh OUT.raw [MIB]}"; MIB="${2:-32768}"
[[ ! -e "$OUT" ]] || die "$OUT exists"
T=$(mktemp -d); LOOP=""
trap '[[ -z "$LOOP" ]] || losetup -d "$LOOP"; rm -rf "$T"' EXIT
truncate -s "${MIB}M" "$OUT"
sfdisk -q "$OUT" <<EOF
label: gpt
size=100MiB, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name="EFI system partition"
size=16MiB, type=E3C9E316-0B5C-4DB8-817D-F92DF00215AE, name="Microsoft reserved partition"
size=$((MIB - 100 - 16 - 700 - 4))MiB, type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7, name="Basic data partition"
size=700MiB, type=DE94BBA4-06D1-4D40-A16A-BFD50179D6AC, name="Basic data partition", attrs="RequiredPartition GUID:63"
EOF
LOOP=$(losetup -fP --show "$OUT")
for _ in $(seq 50); do [[ -b "${LOOP}p4" ]] && break; sleep 0.1; done
[[ -b "${LOOP}p4" ]] || die "no partition devices for $LOOP"
mkfs.vfat -F 32 -n SYSTEM "${LOOP}p1" >/dev/null
echo "a test file of the TGOS lab, not Windows" >"$T/bootmgfw.efi"
mmd -i "${LOOP}p1" ::/EFI ::/EFI/Microsoft ::/EFI/Microsoft/Boot
mcopy -i "${LOOP}p1" "$T/bootmgfw.efi" ::/EFI/Microsoft/Boot/bootmgfw.efi
mkfs.ntfs -q -Q -L Windows "${LOOP}p3"
head -c 100M /dev/urandom >"$T/my-photos.bin"
ntfscp -q "${LOOP}p3" "$T/my-photos.bin" /my-photos.bin
mkfs.ntfs -q -Q -L Recovery "${LOOP}p4"
sync; losetup -d "$LOOP"; LOOP=""
sfdisk -l "$OUT" | tail -5
( cd "$(dirname "$OUT")" && sha256sum "$(basename "$OUT")" | tee "$(basename "$OUT").sha256" )
