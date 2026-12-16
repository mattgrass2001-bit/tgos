#!/usr/bin/env bash
# TGOS's own initramfs (D-115, PROTOTYPE on wip/pinning-prototype; research/deployment-pinning.md).
# The base's procedure (Bazzite build_files/build-initramfs.sh at 5273b5e, read 2026-12-16: DRACUT_NO_XATTR=1, --no-hostonly,
# --reproducible, --add fido2, os-release without its version lines, mode 0600) plus TGOS's dracut module tgos-pin.
#   build-initramfs.sh rebuild-base OUT   the base's own command into OUT, to see whether it reproduces the base's file (Q1)
#   build-initramfs.sh tgos               the image's initramfs with tgos-pin, in place
set -euo pipefail
mode=${1:?rebuild-base OUT | tgos}
mapfile -t kvers < <(find /usr/lib/modules -mindepth 1 -maxdepth 1 -type d -printf '%f\n')
[[ ${#kvers[@]} -eq 1 ]] || { echo "build-initramfs: expected one kernel, found ${#kvers[@]}" >&2; exit 1; }
KVER=${kvers[0]}
case "$mode" in
  rebuild-base) out=${2:?OUT}; add=(--add fido2) ;;
  tgos) out=/usr/lib/modules/$KVER/initramfs.img; add=(--add "fido2 tgos-pin") ;;
  *) echo "build-initramfs: unknown mode $mode" >&2; exit 2 ;;
esac
OS_RELEASE=/usr/lib/os-release
saved=$(mktemp)
cp "$OS_RELEASE" "$saved"
trap 'cp "$saved" "$OS_RELEASE"; rm -f "$saved"' EXIT
sed -Ei -e '/^((OSTREE_)?(IMAGE_)?VERSION|PRETTY_NAME|BUILD_ID|BOOTLOADER_NAME|IMAGE_ID)=/d' "$OS_RELEASE"
DRACUT_NO_XATTR=1 /usr/bin/dracut --no-hostonly --kver "$KVER" --reproducible -v "${add[@]}" -f "$out"
chmod 0600 "$out"
sha256sum "$out"
