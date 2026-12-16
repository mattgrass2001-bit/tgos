#!/bin/sh
# E-229: which graphics drivers and firmware the 0.1.8 installer has, read from the published ISO: the initrd that its kernel
# starts with (images/pxeboot/initrd.img) and the installer's own system (images/install.img).
# Usage, from the repository's root: sh evidence/fixes/installer-gpu-firmware/run.sh WORKDIR > evidence/fixes/installer-gpu-firmware/gpu-firmware.txt
# Needs curl, python3, xz, cpio and unsquashfs (squashfs-tools with zstd). Downloads parts 1 and 3 of the release (2 GB each) and
# checks them against the release's SHA256SUMS; part 1 holds the ISO's directory, part 3 both files. Nothing is run from them.
set -eu
W=${1:?a work folder}
H=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$W"
cd "$W"
R=https://github.com/mattgrass2001-bit/tgos/releases/download/v0.1.8
N=tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso.part
curl -sfL --retry 4 -o SHA256SUMS "$R/SHA256SUMS"
echo "# parts 1 and 3 against the release's SHA256SUMS:"
for i in 1 3; do
  [ -f "$N$i" ] || curl -sfL --retry 4 -o "$N$i" "$R/$N$i"
  grep " $N$i\$" SHA256SUMS | sha256sum -c
done
export ISOREAD_DIR="$W" PYTHONPATH="$H"
take() {    # take FILE-IN-THE-ISO OUT: copy it out of part 3 at the place the ISO's directory names
  set -- "$1" "$2" $(python3 "$H/isoread.py" where "$1")
  echo "# $1 in the ISO: offset $3, $4 bytes (in part 3)"
  python3 - "$N"3 "$3" "$4" "$2" <<'PY'
import sys
part, off, size, out = sys.argv[1], int(sys.argv[2]) - 2 * 2071461888, int(sys.argv[3]), sys.argv[4]
assert 0 <= off and off + size <= 2071461888, "not inside part 3"
with open(part, "rb") as f, open(out, "wb") as o:
    f.seek(off)
    o.write(f.read(size))
PY
  echo "# sha256 $(sha256sum "$2" | cut -d' ' -f1)"
}
drivers='/kernel/drivers/gpu/drm/(amd/amdgpu/amdgpu|i915/i915|xe/xe|nouveau/nouveau|radeon/radeon)\.ko'
report() {  # report LISTING: kernel, graphics drivers and firmware in a listing of paths that start with /
  echo "kernel: $(grep -E '^/usr/lib/modules/[0-9][^/]*$' "$1" | sed 's#.*/##')"
  echo "graphics drivers (kernel modules):"
  grep -E "$drivers" "$1" | sed 's#^/usr/lib/modules/[^/]*/#  #'
  echo "entries (files and folders) under /usr/lib/firmware: $(grep -c '^/usr/lib/firmware/' "$1")"
  echo "entries below its graphics folders: $(for d in amdgpu radeon i915 xe nvidia; do printf '%s %s; ' $d "$(grep -c "^/usr/lib/firmware/$d/" "$1")"; done)"
  echo "folders under nvidia/: $(grep -E '^/usr/lib/firmware/nvidia/[^/]+$' "$1" | sed 's#.*/##' | tr '\n' ' ')"
}
echo
take images/pxeboot/initrd.img initrd.img
echo "# format: $(head -c 6 initrd.img | od -An -tx1 | tr -d ' ') (xz), one cpio archive"
xz -dc initrd.img | cpio -it --quiet | sed 's#^#/#' > initrd-listing.txt
report initrd-listing.txt
echo
take images/install.img install.img
unsquashfs -s install.img | sed -n '2,4p'
unsquashfs -l -no-xattrs install.img 2>/dev/null | sed -n 's#^squashfs-root##p' > install-listing.txt
report install-listing.txt
rm -rf rpm && unsquashfs -q -no-xattrs -d rpm install.img usr/lib/sysimage/rpm > /dev/null
python3 -I "$H/rpmnames.py" rpm/usr/lib/sysimage/rpm/rpmdb.sqlite > packages.txt
echo "packages in its rpm database: $(wc -l < packages.txt)"
echo "firmware packages among them: $(grep -- '-firmware' packages.txt | tr '\n' ' ')"
for p in amd-gpu-firmware intel-gpu-firmware nvidia-gpu-firmware; do echo "$p: $(grep -cx -- "$p" packages.txt)"; done
