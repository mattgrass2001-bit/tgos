#!/usr/bin/python3
"""Does an installer ISO carry the graphics and MediaTek Wi-Fi firmware that its drivers load? (KI-06, KI-118, E-270, E-272, D-114)

usage: python3 -I tools/installer-firmware-check.py ISO [ISO.part2 ...]
       python3 -I tools/installer-firmware-check.py --initrd FILE --install-img FILE

An ISO can be given as one file or as its release parts in order (part1 part2 ...): they are read as one file, never joined on
disk. The installer starts from two files of the ISO, and both are checked:

  initrd       images/pxeboot/initrd.img, the initrd that the installer's kernel starts with (cpio archives, uncompressed or
               compressed with xz, gzip or zstd, one after the other)
  install.img  images/install.img, the installer's own system that the initrd switches into (a squashfs; listed with
               unsquashfs)

Each must have firmware files under amdgpu/ and radeon/ (Fedora's amd-gpu-firmware), i915/ and xe/ (intel-gpu-firmware) and in a
folder of a discrete NVIDIA chip under nvidia/ (nvidia-gpu-firmware; the Tegra folders that linux-firmware has do not count).
install.img must also have the Wi-Fi firmware of MediaTek's MT7921, MT7922 or MT7925 under mediatek/ (mt7xxx-firmware, KI-118),
and its rpm database those four packages. The report also names the kernel and the graphics drivers.

Exit codes: 0 everything is there, 1 something is missing (the report says what), 2 a file could not be read. It only reads: the
two files are copied out of the ISO into a temporary folder ($TMPDIR, else /var/tmp), which is deleted at the end.
"""
import gzip
import hashlib
import lzma
import os
import re
import shutil
import sqlite3
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

INITRD = "images/pxeboot/initrd.img"
INSTALL_IMG = "images/install.img"
RPMDB = "usr/lib/sysimage/rpm/rpmdb.sqlite"
PACKAGES = ("amd-gpu-firmware", "intel-gpu-firmware", "mt7xxx-firmware", "nvidia-gpu-firmware")
DRIVERS = ("amdgpu", "radeon", "i915", "xe", "nouveau")
WIFI_DRIVERS = ("mt7921e", "mt7921s", "mt7921u", "mt7925e", "mt7925u")  # reported only: which file loads them (KI-118)
# Folders of firmware below /usr/lib/firmware and the package that has them. NVIDIA's discrete chips: Kepler gk1xx to Blackwell
# gb2xx; the Tegra chips (tegra*, gk20a, gm20b, gp10b, ...) end in a letter or are named tegra, and do not match, and neither does
# tu10x, which holds the firmware of the USB-C controller on some Turing cards (ucsi_ccg), not nouveau's.
FAMILIES = (
    ("amdgpu", re.compile(r"amdgpu/[^/]+$")),
    ("radeon", re.compile(r"radeon/[^/]+$")),
    ("i915", re.compile(r"i915/[^/]+$")),
    ("xe", re.compile(r"xe/[^/]+$")),
    ("nvidia (discrete)", re.compile(r"nvidia/(?:g[kmpvh]1\d\d|gm2\d\d|tu1\d\d|ga1\d\d|ad1\d\d|gb[12]\d\d)/.+[^/]$")),
    # MediaTek's Wi-Fi cards of AMD boards (KI-118): MT7921 (its firmware says MT7961), MT7922 and MT7925 (mt7xxx-firmware).
    ("mediatek Wi-Fi", re.compile(r"mediatek/(?:mt7925/)?WIFI_RAM_CODE_MT79(?:61|22|25)[^/]*$")),
)
# Needed in install.img only: the network comes up in the installer's own system, not in the initrd.
INSTALL_IMG_ONLY = {"mediatek Wi-Fi"}
FIRMWARE_ROOT = re.compile(r"^(?:usr/)?lib/firmware/(.+)$")
CHUNK = 64 << 20


class Unreadable(Exception):
    """The input is not what this check can read: exit code 2."""


# --- the ISO, read through its parts -------------------------------------------------------------------------------------------------
class Joined:
    """Files read as one, in order (the release parts of an ISO)."""

    def __init__(self, paths):
        self.files = [(Path(p), os.path.getsize(p)) for p in paths]
        self.size = sum(s for _, s in self.files)

    def read(self, off: int, n: int) -> bytes:
        if off < 0 or n < 0 or off + n > self.size:
            raise Unreadable(f"read of {n} bytes at {off} is outside the ISO ({self.size} bytes)")
        out = bytearray()
        for path, size in self.files:
            if n == 0:
                break
            if off >= size:
                off -= size
                continue
            k = min(n, size - off)
            with open(path, "rb") as f:
                f.seek(off)
                got = f.read(k)
            if len(got) != k:
                raise Unreadable(f"short read in {path.name}")
            out += got
            n -= k
            off = 0
        return bytes(out)


def records(data: bytes):
    """The records of an ISO 9660 directory: (name, extent, size, flags)."""
    p = 0
    while p < len(data):
        ln = data[p]
        if ln == 0:                                             # the rest of this 2048-byte sector is empty
            p = (p // 2048 + 1) * 2048
            continue
        rec = data[p:p + ln]
        if ln < 34 or len(rec) < ln:
            raise Unreadable("a damaged directory record")
        nl = rec[32]
        yield rec[33:33 + nl], struct.unpack("<I", rec[2:6])[0], struct.unpack("<I", rec[10:14])[0], rec[25]
        p += ln


def iso_find(iso: Joined, path: str):
    """(offset, size) of a file of the ISO, by its ISO 9660 name (case and the version ";1" ignored)."""
    pvd = iso.read(16 * 2048, 2048)
    if pvd[0] != 1 or pvd[1:6] != b"CD001":
        raise Unreadable("no ISO 9660 primary volume descriptor at sector 16")
    root = pvd[156:156 + 34]
    loc, size, flags = struct.unpack("<I", root[2:6])[0], struct.unpack("<I", root[10:14])[0], 2
    parts = path.strip("/").split("/")
    for i, part in enumerate(parts):
        if not flags & 2:
            raise Unreadable(f"{'/'.join(parts[:i])} is not a folder")
        hits = [(l, s, f) for name, l, s, f in records(iso.read(loc * 2048, size))
                if name not in (b"\0", b"\1") and name.split(b";")[0].decode("latin-1").lower() == part.lower()]
        if not hits:
            raise Unreadable(f"/{path} is not on the ISO")
        if len(hits) > 1 or hits[0][2] & 0x80:                   # a file in several extents: not needed here, so not read
            raise Unreadable(f"/{'/'.join(parts[:i + 1])} has several extents")
        loc, size, flags = hits[0]
    if flags & 2:
        raise Unreadable(f"/{path} is a folder")
    return loc * 2048, size


def iso_copy(iso: Joined, path: str, dest: Path) -> Path:
    off, size = iso_find(iso, path)
    with open(dest, "wb") as out:
        for p in range(0, size, CHUNK):
            out.write(iso.read(off + p, min(CHUNK, size - p)))
    return dest


# --- the initrd --------------------------------------------------------------------------------------------------------------------
def _zstd_decompress(data: bytes) -> bytes:
    try:
        from compression import zstd                            # Python 3.14
        return zstd.decompress(data)
    except ImportError:
        pass
    if shutil.which("zstd") is None:
        raise Unreadable("the initrd is compressed with zstd, and neither Python's compression.zstd nor the program zstd is there")
    run = subprocess.run(["zstd", "-dc"], input=data, capture_output=True)
    if run.returncode != 0:
        raise Unreadable("zstd could not unpack the initrd")
    return run.stdout


KINDS = {0o100000: "f", 0o120000: "l", 0o040000: "d"}


def cpio_names(data: bytes, pos: int = 0):
    """(name, kind) of each entry of a cpio archive (newc or crc) from pos, kind f file, l link, d folder, o other; returns
    (entries, position after its trailer)."""
    names = []
    while True:
        hdr = data[pos:pos + 110]
        if len(hdr) < 110 or hdr[:6] not in (b"070701", b"070702"):
            raise Unreadable(f"no cpio header at {pos}")
        try:
            mode, fsize, nsize = int(hdr[14:22], 16), int(hdr[54:62], 16), int(hdr[94:102], 16)
        except ValueError:
            raise Unreadable(f"a damaged cpio header at {pos}") from None
        name = data[pos + 110:pos + 110 + nsize - 1].decode("utf-8", "replace")
        end = ((pos + 110 + nsize + 3) & ~3) + fsize
        if end > len(data):
            raise Unreadable("a cpio archive ends early")
        pos = (end + 3) & ~3
        if name == "TRAILER!!!":
            return names, pos
        names.append((name, KINDS.get(mode & 0o170000, "o")))


def initrd_names(blob: bytes):
    """Every name in an initrd: its cpio archives one after the other, each uncompressed or compressed, with zero padding between."""
    names, pos, archives = [], 0, 0
    while pos < len(blob):
        if blob[pos] == 0:
            pos += 1
            continue
        head = blob[pos:pos + 6]
        if head in (b"070701", b"070702"):
            got, pos = cpio_names(blob, pos)
        elif head == b"\xfd7zXZ\x00":
            d = lzma.LZMADecompressor(format=lzma.FORMAT_XZ)
            got, _ = cpio_names(d.decompress(blob[pos:]))
            pos = len(blob) - len(d.unused_data)
        elif head[:2] == b"\x1f\x8b":
            raw = gzip.decompress(blob[pos:])           # gzip reads every member to the end; an initrd's gzip part is its last
            got, _ = cpio_names(raw)
            pos = len(blob)
        elif head[:4] == b"\x28\xb5\x2f\xfd":
            got, _ = cpio_names(_zstd_decompress(blob[pos:]))
            pos = len(blob)
        else:
            raise Unreadable(f"the initrd has something that is neither cpio nor xz, gzip or zstd at {pos}: {head.hex()}")
        names += got
        archives += 1
    if not archives:
        raise Unreadable("the initrd is empty")
    return [(n[2:] if n.startswith("./") else n.lstrip("/"), kind) for n, kind in names]


# --- install.img --------------------------------------------------------------------------------------------------------------------
def squashfs_names(img: Path):
    if shutil.which("unsquashfs") is None:
        raise Unreadable("the program unsquashfs (squashfs-tools) is missing")
    run = subprocess.run(["unsquashfs", "-no-xattrs", "-d", "R", "-lls", str(img)], capture_output=True, text=True)
    if run.returncode != 0:
        raise Unreadable(f"unsquashfs could not list {img.name}: {run.stderr.strip()[-300:]}")
    return squashfs_listing(run.stdout, img.name)


def squashfs_listing(text: str, what: str):
    """(name, kind) from `unsquashfs -d R -lls`: "perms owner size date time R/path[ -> target]"."""
    names = []
    for line in text.splitlines():
        f = line.split(None, 5)
        if len(f) < 6 or not f[5].startswith("R/"):
            continue
        path = f[5][2:]
        if f[0].startswith("l"):
            path = path.split(" -> ", 1)[0]
        names.append((path, {"-": "f", "l": "l", "d": "d"}.get(f[0][:1], "o")))
    if not any(n.startswith("usr/") for n, _ in names):
        raise Unreadable(f"{what} has no usr/ folder: not an installer's system")
    return names


def squashfs_file(img: Path, inner: str, dest_dir: Path) -> Path:
    out = dest_dir / "squashfs-out"
    run = subprocess.run(["unsquashfs", "-no-xattrs", "-q", "-n", "-d", str(out), str(img), inner], capture_output=True, text=True)
    if run.returncode != 0 or not (out / inner).is_file():
        raise Unreadable(f"unsquashfs could not take {inner} out of {img.name}")
    return out / inner


def rpm_packages(rpmdb: Path):
    """{name: version-release} from rpm's sqlite database (header blobs: index count, data length, 16-byte entries, data)."""
    tags = {1000: "name", 1001: "version", 1002: "release"}
    out, db = {}, None
    try:
        db = sqlite3.connect(f"file:{rpmdb}?mode=ro&immutable=1", uri=True)
        for (blob,) in db.execute("SELECT blob FROM Packages"):
            il, dl = struct.unpack(">II", blob[:8])
            data = blob[8 + 16 * il:8 + 16 * il + dl]
            got = {}
            for k in range(il):
                tag, typ, off, cnt = struct.unpack(">IIiI", blob[8 + 16 * k:24 + 16 * k])
                if tag in tags and typ == 6:
                    got[tags[tag]] = data[off:data.index(b"\0", off)].decode("utf-8", "replace")
            if "name" in got:
                out[got["name"]] = f"{got.get('version', '?')}-{got.get('release', '?')}"
    except (sqlite3.Error, struct.error, ValueError) as e:
        raise Unreadable(f"the rpm database cannot be read: {e}") from None
    finally:
        if db is not None:
            db.close()
    if not out:
        raise Unreadable("the rpm database has no packages")
    return out


# --- the judgement ------------------------------------------------------------------------------------------------------------------
def firmware_counts(names):
    """Files (not links, not folders) per graphics family under (usr/)lib/firmware, and the folders under nvidia/."""
    counts = {fam: 0 for fam, _ in FAMILIES}
    nvidia_dirs = set()
    for n, kind in names:
        m = FIRMWARE_ROOT.match(n)
        if not m or kind != "f":
            continue
        rel = m.group(1)
        if rel.startswith("nvidia/") and rel.count("/") >= 2:
            nvidia_dirs.add(rel.split("/")[1])
        for fam, rx in FAMILIES:
            if rx.match(rel):
                counts[fam] += 1
    return counts, sorted(nvidia_dirs)


def kernel_and_drivers(names):
    files = [n for n, kind in names if kind == "f"]
    kernels = sorted({m.group(1) for n in files for m in [re.match(r"^(?:usr/)?lib/modules/([^/]+)/", n)] if m})
    drivers = sorted(d for d in DRIVERS if any(re.search(rf"/{d}\.ko(?:\.xz|\.zst|\.gz)?$", n) for n in files))
    return kernels, drivers


def wifi_drivers(names):
    files = [n for n, kind in names if kind == "f"]
    return sorted(d for d in WIFI_DRIVERS if any(re.search(rf"/{d}\.ko(?:\.xz|\.zst|\.gz)?$", n) for n in files))


def judge(label, names, packages=None):
    """Report lines and the number of missing things for one of the two files."""
    lines, missing = [], 0
    kernels, drivers = kernel_and_drivers(names)
    counts, nvidia_dirs = firmware_counts(names)
    lines.append(f"kernel: {' '.join(kernels) or 'none found'}; graphics drivers: {' '.join(drivers) or 'none'}")
    lines.append(f"      MediaTek Wi-Fi drivers: {' '.join(wifi_drivers(names)) or 'none'}")
    for fam, _ in FAMILIES:
        if fam in INSTALL_IMG_ONLY and label != "install.img":
            continue
        ok = counts[fam] > 0
        missing += not ok
        lines.append(f"{'PASS' if ok else 'FAIL'}  {label}: firmware files for {fam}: {counts[fam]}")
    lines.append(f"      folders under nvidia/: {' '.join(nvidia_dirs) or 'none'}")
    if packages is not None:
        lines.append(f"      packages in the rpm database: {len(packages)}")
        for p in PACKAGES:
            ok = p in packages
            missing += not ok
            lines.append(f"{'PASS' if ok else 'FAIL'}  {label}: package {p}: {packages[p] if ok else 'not in the rpm database'}")
    return lines, missing


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


def check(initrd: Path, install_img: Path, work: Path):
    lines, missing = [], 0
    lines.append(f"# {INITRD}: {initrd.stat().st_size} bytes, sha256 {sha256(initrd)}")
    got, n = judge("initrd", initrd_names(initrd.read_bytes()))
    lines += got
    missing += n
    lines.append(f"# {INSTALL_IMG}: {install_img.stat().st_size} bytes, sha256 {sha256(install_img)}")
    names = squashfs_names(install_img)
    if (RPMDB, "f") not in names:
        raise Unreadable(f"{install_img.name} has no {RPMDB}")
    got, n = judge("install.img", names, rpm_packages(squashfs_file(install_img, RPMDB, work)))
    lines += got
    missing += n
    return lines, missing


def main(argv) -> int:
    args = list(argv)
    try:
        if args[:1] == ["--initrd"] and len(args) == 4 and args[2] == "--install-img":
            initrd, install_img, iso = Path(args[1]), Path(args[3]), None
        elif args and not any(a.startswith("-") for a in args):
            iso = Joined(args)
        else:
            print(__doc__.split("\n\n")[1], file=sys.stderr)
            return 2
        with tempfile.TemporaryDirectory(prefix="tgos-fwcheck-", dir=os.environ.get("TMPDIR") or "/var/tmp") as tmp:
            work = Path(tmp)
            if iso is not None:
                print(f"# ISO: {' + '.join(p.name for p, _ in iso.files)} ({iso.size} bytes)")
                initrd = iso_copy(iso, INITRD, work / "initrd.img")
                install_img = iso_copy(iso, INSTALL_IMG, work / "install.img")
            lines, missing = check(initrd, install_img, work)
    except Exception as e:                                      # any failure to read means "not checked", never "missing"
        print(f"ERROR: {e if isinstance(e, Unreadable) else repr(e)}", file=sys.stderr)
        print("RESULT: could not be checked")
        return 2
    print("\n".join(lines))
    if missing:
        print(f"RESULT: FAIL, {missing} missing: the installer would start without some of its firmware (KI-06, KI-118)")
        return 1
    print("RESULT: PASS, the installer has the graphics firmware of AMD, Intel and NVIDIA cards and MediaTek's Wi-Fi firmware")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
