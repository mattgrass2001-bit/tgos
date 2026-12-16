#!/usr/bin/env bash
# TGOS's own initramfs (D-115, research/deployment-pinning.md), run by build.sh section 7c. The base's procedure (Bazzite
# build_files/build-initramfs.sh at 5273b5e, read 2026-12-16: DRACUT_NO_XATTR=1, --no-hostonly, --reproducible, --add fido2,
# os-release without its version lines, mode 0600) plus TGOS's dracut module tgos-pin, written over the base's file in place.
# Two lab builds gave the same file (E-231, VIRTUAL). The last line on stdout is the file's SHA-256, as sha256sum prints it.
set -euo pipefail
mapfile -t kvers < <(find /usr/lib/modules -mindepth 1 -maxdepth 1 -type d -printf '%f\n')
[[ ${#kvers[@]} -eq 1 ]] || { echo "build-initramfs: expected one kernel, found ${#kvers[@]}" >&2; exit 1; }
KVER=${kvers[0]}
out=/usr/lib/modules/$KVER/initramfs.img
OS_RELEASE=/usr/lib/os-release
saved=$(mktemp)
cp "$OS_RELEASE" "$saved"
trap 'cp "$saved" "$OS_RELEASE"; rm -f "$saved"' EXIT
sed -Ei -e '/^((OSTREE_)?(IMAGE_)?VERSION|PRETTY_NAME|BUILD_ID|BOOTLOADER_NAME|IMAGE_ID)=/d' "$OS_RELEASE"
DRACUT_NO_XATTR=1 /usr/bin/dracut --no-hostonly --kver "$KVER" --reproducible -v --add "fido2 tgos-pin" -f "$out" >&2
chmod 0600 "$out"
sha256sum "$out"
