#!/usr/bin/env bash
# TGOS's own initramfs (D-115, research/deployment-pinning.md), run by build.sh section 7c. The base's procedure (Bazzite
# build_files/build-initramfs.sh at 5273b5e, read 2026-12-16: DRACUT_NO_XATTR=1, --no-hostonly, --reproducible, --add fido2,
# os-release without its version lines, mode 0600) plus TGOS's dracut module tgos-pin, written over the base's file in place.
# With packaging/look in the image dracut also takes the module tgos-look by itself: the pictures of the start and their letters (D-525).
# Two lab builds gave the same file (E-231, VIRTUAL). The last line on stdout is the file's SHA-256, as sha256sum prints it.
set -euo pipefail
mapfile -t kvers < <(find /usr/lib/modules -mindepth 1 -maxdepth 1 -type d -printf '%f\n')
[[ ${#kvers[@]} -eq 1 ]] || { echo "build-initramfs: expected one kernel, found ${#kvers[@]}" >&2; exit 1; }
KVER=${kvers[0]}
out=/usr/lib/modules/$KVER/initramfs.img
OS_RELEASE=/usr/lib/os-release
saved=$(mktemp)
cp "$OS_RELEASE" "$saved"
work=$(mktemp -d)
trap 'cp "$saved" "$OS_RELEASE"; rm -rf "$saved" "$work"' EXIT
# The memory guard, for this kernel and no other (KI-385, D-345): its instructions, and the program that the initramfs runs.
here=$(dirname "$(readlink -f "$0")")
python3 -I -B "$here/memory-guard.py" "/usr/lib/modules/$KVER/vmlinuz" /usr/libexec/tgos/tgos-kernel-guards > "$work/memory-guard.h"
gcc -O2 -fuse-ld=bfd -Wall -Wextra -Werror -I "$work" -o /usr/libexec/tgos/tgos-memory-guard "$here/memory-guard.c"
chmod 0755 /usr/libexec/tgos/tgos-memory-guard
sed -Ei -e '/^((OSTREE_)?(IMAGE_)?VERSION|PRETTY_NAME|BUILD_ID|BOOTLOADER_NAME|IMAGE_ID)=/d' "$OS_RELEASE"
DRACUT_NO_XATTR=1 /usr/bin/dracut --no-hostonly --kver "$KVER" --reproducible -v --add "fido2 tgos-pin" -f "$out" >&2
chmod 0600 "$out"
sha256sum "$out"
