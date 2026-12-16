#!/bin/sh
# E-229: which graphics drivers and firmware the 0.1.8 installer's own system (images/install.img) has, read from the published ISO.
# Usage, from the repository's root: sh evidence/fixes/installer-gpu-firmware/run.sh WORKDIR > evidence/fixes/installer-gpu-firmware/gpu-firmware.txt
# Needs curl, python3 and unsquashfs (squashfs-tools with zstd). Downloads part 3 of the release (2 GB) to check it against the
# release's SHA256SUMS, takes install.img out of it at the place that the ISO's directory names, and lists it. Nothing is run from it.
set -eu
W=${1:?a work folder}
H=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$W"
cd "$W"
R=https://github.com/mattgrass2001-bit/tgos/releases/download/v0.1.8
P=tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.part3
curl -sfL --retry 4 -o SHA256SUMS "$R/SHA256SUMS"
[ -f "$P" ] || curl -sfL --retry 4 -o "$P" "$R/$P"
echo "# part 3 against the release's SHA256SUMS:"
grep " $P\$" SHA256SUMS | sha256sum -c
set -- $(PYTHONPATH="$H" python3 "$H/isoread.py" where images/install.img)
echo "# images/install.img in the ISO: offset $1, $2 bytes (ISO 9660 directory read from part 1)"
python3 - "$P" "$1" "$2" <<'PY'
import sys
part, off, size = sys.argv[1], int(sys.argv[2]) - 2 * 2071461888, int(sys.argv[3])
assert 0 <= off and off + size <= 2071461888, "install.img is not inside part 3"
with open(part, "rb") as f, open("install.img", "wb") as o:
    f.seek(off)
    o.write(f.read(size))
PY
echo "# install.img: $(sha256sum install.img | cut -d' ' -f1)"
unsquashfs -s install.img | sed -n '1,4p'
unsquashfs -l -no-xattrs install.img 2>/dev/null | sed 's#^squashfs-root##' > listing.txt
echo "# kernel: $(grep -E '^/usr/lib/modules/[^/]+$' listing.txt | sed 's#.*/##')"
echo "# graphics drivers (kernel modules):"
grep -E '/kernel/drivers/gpu/drm/(amd/amdgpu/amdgpu|i915/i915|xe/xe|nouveau/nouveau|radeon/radeon)\.ko' listing.txt | sed 's#^/usr/lib/modules/[^/]*/##'
echo "# entries (files and folders) under /usr/lib/firmware: $(grep -c '^/usr/lib/firmware/' listing.txt)"
echo "# entries below its graphics folders:"
for d in amdgpu radeon i915 xe nvidia; do echo "$d: $(grep -c "^/usr/lib/firmware/$d/" listing.txt)"; done
echo "# what is under nvidia/ (folders):"
grep -E '^/usr/lib/firmware/nvidia/[^/]+$' listing.txt || true
echo "# firmware packages (their folders in /usr/share/licenses):"
grep -E '^/usr/share/licenses/[^/]*firmware[^/]*$' listing.txt | sed 's#.*/##'
