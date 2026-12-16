#!/usr/bin/env bash
# E-270 and E-272: tools/installer-firmware-check.py on real data, both ways.
#
#   evidence/fixes/installer-firmware/control.sh WORKDIR     (WORKDIR: about 8 GB free; parts already there are checked, not fetched again)
#
# 1. FAIL case: the published 0.1.8 ISO, read through its three release parts, which are first checked against the release's SHA256SUMS.
# 2. PASS case: what the fix should give, made from real files. The initrd is 0.1.8's own (taken out of the ISO), with one more xz-compressed
#    cpio archive behind it, as dracut can write them; that archive has every regular firmware file of Fedora 45's amd-gpu-firmware,
#    intel-gpu-firmware and nvidia-gpu-firmware, by name and empty (mt7xxx-firmware's are left out: the initrd needs no Wi-Fi).
#    install.img is a squashfs with the names of all four packages (links as links), the graphics drivers' names, and an rpm
#    database with the four packages' real headers (mt7xxx-firmware since E-272, KI-118). So the names and headers are Fedora's, the
#    contents are not, and nothing was built by bootc-image-builder: the ISO of the fix itself is the lab's to check.
# 3. The same PASS case with one package taken out of the rpm database (intel-gpu-firmware; mt7xxx-firmware with its files), and
#    with the extra archive left off: all must fail.
# Nothing here is run from the downloads; the RPMs are only read as data.
set -euo pipefail
W="${1:?WORKDIR}"; mkdir -p "$W"; W=$(cd "$W" && pwd)
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
CHECK=(python3 -I "$REPO/tools/installer-firmware-check.py")
REL=https://github.com/mattgrass2001-bit/tgos/releases/download/v0.1.8
ISO=tgos-45.20261207-tgos.0.1.8-x86_64-installer.iso
FED=https://dl.fedoraproject.org/pub/fedora/linux/updates/45/Everything/x86_64/Packages
RPMS=(a/amd-gpu-firmware-20261124-1.fc45.noarch.rpm i/intel-gpu-firmware-20261124-1.fc45.noarch.rpm m/mt7xxx-firmware-20261124-1.fc45.noarch.rpm
      n/nvidia-gpu-firmware-20261124-1.fc45.noarch.rpm)
export TMPDIR="$W/tmp"; mkdir -p "$TMPDIR"
cd "$W"

echo "# 1. the published 0.1.8 ISO"
curl -sfL --retry 4 -o SHA256SUMS "$REL/SHA256SUMS"
for i in 1 2 3; do [[ -f "$ISO.part$i" ]] || curl -sfL --retry 4 -o "$ISO.part$i" "$REL/$ISO.part$i"; done
grep -E "  $ISO\.part[123]\$" SHA256SUMS | sha256sum -c -
set +e; "${CHECK[@]}" "$ISO.part1" "$ISO.part2" "$ISO.part3"; rc=$?; set -e
echo "exit code $rc (1 expected)"; [[ $rc == 1 ]]

echo; echo "# 2. made from 0.1.8's initrd and Fedora's four packages"
for r in "${RPMS[@]}"; do [[ -f "${r#*/}" ]] || curl -sfL --retry 4 -o "${r#*/}" "$FED/$r"; echo "$(sha256sum "${r#*/}")  ($FED/$r)"; done
ISOREAD_DIR="$W" python3 -I "$REPO/evidence/fixes/installer-gpu-firmware/isoread.py" get /images/pxeboot/initrd.img initrd-0.1.8.img >/dev/null \
  || { echo "cannot take the initrd out" >&2; exit 1; }
python3 -I - "$W" "${RPMS[@]##*/}" <<'PY'
import lzma, os, sqlite3, struct, sys
from pathlib import Path
w = Path(sys.argv[1])
def header(b, off):
    assert b[off:off + 3] == b"\x8e\xad\xe8"
    il, dl = struct.unpack(">II", b[off + 8:off + 16])
    return b[off + 8:off + 16 + 16 * il + dl], off + 16 + 16 * il + dl
def tags(blob):
    il, dl = struct.unpack(">II", blob[:8]); data = blob[8 + 16 * il:]
    return {t: (ty, o, c) for t, ty, o, c in (struct.unpack(">IIiI", blob[8 + 16 * k:24 + 16 * k]) for k in range(il))}, data
def strs(data, o, c):
    out = []
    for _ in range(c):
        e = data.index(b"\0", o); out.append(data[o:e].decode()); o = e + 1
    return out
files, links, blobs = [], {}, []
for rpm in sys.argv[2:]:
    b = (w / rpm).read_bytes()
    _, end = header(b, 96)                                 # the signature header, then the main header at the next 8-byte boundary
    blob, _ = header(b, (end + 7) // 8 * 8)
    blobs.append(blob)
    t, data = tags(blob)
    names, dirs = strs(data, t[1117][1], t[1117][2]), strs(data, t[1118][1], t[1118][2])
    idx = struct.unpack(f">{t[1116][2]}i", data[t[1116][1]:t[1116][1] + 4 * t[1116][2]])
    modes = struct.unpack(f">{t[1030][2]}H", data[t[1030][1]:t[1030][1] + 2 * t[1030][2]])
    targets = strs(data, t[1036][1], t[1036][2])
    for n, d, m, tg in zip(names, idx, modes, targets):
        p = (dirs[d] + n).lstrip("/")
        if (m & 0o170000) == 0o100000: files.append(p)
        elif (m & 0o170000) == 0o120000: links[p] = tg
print(f"{len(files)} regular files and {len(links)} links from the four packages")
def cpio(entries):
    out = b""
    for ino, (name, mode, data) in enumerate(entries + [("TRAILER!!!", 0, b"")], 1):
        nm = name.encode() + b"\0"
        out += b"070701" + b"".join(b"%08X" % v for v in (ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(nm), 0)) + nm
        out += b"\0" * (-len(out) % 4) + data
        out += b"\0" * (-len(out) % 4)
    return out + b"\0" * (-len(out) % 512)
fw = [(f, 0o100644, b"") for f in sorted(files) if f.startswith("usr/lib/firmware/") and "/mediatek/" not in f]
base = (w / "initrd-0.1.8.img").read_bytes()
(w / "initrd-fixed.img").write_bytes(base + lzma.compress(cpio(fw), format=lzma.FORMAT_XZ))
root = w / "root"
for f in files:
    (root / f).parent.mkdir(parents=True, exist_ok=True); (root / f).touch()
for p, tg in links.items():
    (root / p).parent.mkdir(parents=True, exist_ok=True)
    if not (root / p).is_symlink(): (root / p).symlink_to(tg)
for d in ("amd/amdgpu/amdgpu", "radeon/radeon", "i915/i915", "xe/xe", "nouveau/nouveau"):
    m = root / f"usr/lib/modules/7.3.8-300.fc45.x86_64/kernel/drivers/gpu/drm/{d}.ko.xz"
    m.parent.mkdir(parents=True, exist_ok=True); m.touch()
for name, keep in (("rpmdb-all", blobs), ("rpmdb-no-intel", [b for b in blobs if b"intel-gpu-firmware\0" not in b]),
                   ("rpmdb-no-mt7xxx", [b for b in blobs if b"mt7xxx-firmware\0" not in b])):
    db = w / f"{name}.sqlite"
    if db.exists(): db.unlink()
    c = sqlite3.connect(db); c.execute("CREATE TABLE Packages (hnum INTEGER PRIMARY KEY AUTOINCREMENT, blob BLOB NOT NULL)")
    for bl in keep: c.execute("INSERT INTO Packages (blob) VALUES (?)", (bl,))
    c.commit(); c.close()
PY
mkimg() {  # mkimg OUT RPMDB
  mkdir -p root/usr/lib/sysimage/rpm; cp "$2" root/usr/lib/sysimage/rpm/rpmdb.sqlite
  rm -f "$1"; mksquashfs root "$1" -quiet -noappend -comp xz >/dev/null
}
mkimg install-fixed.img rpmdb-all.sqlite
"${CHECK[@]}" --initrd initrd-fixed.img --install-img install-fixed.img; echo "exit code $? (0 expected)"

echo; echo "# 3a. the same without intel-gpu-firmware in the rpm database"
mkimg install-no-intel.img rpmdb-no-intel.sqlite
set +e; "${CHECK[@]}" --initrd initrd-fixed.img --install-img install-no-intel.img | grep -E "FAIL|RESULT"; rc=${PIPESTATUS[0]}; set -e
echo "exit code $rc (1 expected)"; [[ $rc == 1 ]]
echo; echo "# 3b. the same without mt7xxx-firmware: neither in the rpm database nor its files"
mv root/usr/lib/firmware/mediatek mediatek.aside
mkimg install-no-mt7xxx.img rpmdb-no-mt7xxx.sqlite
mv mediatek.aside root/usr/lib/firmware/mediatek
set +e; "${CHECK[@]}" --initrd initrd-fixed.img --install-img install-no-mt7xxx.img | grep -E "FAIL|RESULT"; rc=${PIPESTATUS[0]}; set -e
echo "exit code $rc (1 expected)"; [[ $rc == 1 ]]
echo; echo "# 3c. 0.1.8's initrd as it is, with the fixed install.img"
set +e; "${CHECK[@]}" --initrd initrd-0.1.8.img --install-img install-fixed.img | grep -E "FAIL|RESULT"; rc=${PIPESTATUS[0]}; set -e
echo "exit code $rc (1 expected)"; [[ $rc == 1 ]]
