"""KI-06 and KI-118 (E-270, E-272, D-114): the installer ISO gets Fedora's graphics firmware and MediaTek's Wi-Fi firmware.

Three parts: image/installer/bib-defs (image-builder v89.0.0's own definitions plus four marked lines), lab/image-iso.sh (which hands
the folder to the ISO builds only and stops when it was not read or the firmware is missing), and tools/installer-firmware-check.py (which
reads an ISO and says whether its initrd and install.img have the firmware). The published 0.1.8 ISO is the real case without firmware
(evidence/fixes/installer-firmware/); here everything is built in the test.
"""
import gzip
import hashlib
import importlib.util
import lzma
import os
import re
import shutil
import sqlite3
import struct
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
DEFS = REPO / "image/installer/bib-defs"
TOOL = REPO / "tools/installer-firmware-check.py"
SCRIPT = REPO / "lab/image-iso.sh"
spec = importlib.util.spec_from_file_location("installer_firmware_check", TOOL)
fw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fw)

MARK = "# TGOS"
YAMLS = ("eln.yaml", "fedora.yaml", "rhel.yaml", "rhivos.yaml", "bootc-generic/imagetypes.yaml", "fedora/imagetypes.yaml")


# --- image/installer/bib-defs --------------------------------------------------------------------------------------------------------
def upstream_sums():
    out = {}
    for line in (DEFS / "UPSTREAM.sha256").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            digest, name = line.split("  ", 1)
            out[name] = digest
    return out


def test_bib_defs_holds_only_the_known_files():
    # image-builder reads every *.yaml of the folder's root and [^_]*.yaml of fedora/ and bootc-generic/: nothing unknown may lie there.
    found = sorted(str(p.relative_to(DEFS)) for p in DEFS.rglob("*") if p.is_file())
    assert found == sorted(YAMLS + ("README.md", "UPSTREAM.sha256"))


@pytest.mark.parametrize("name", YAMLS)
def test_each_file_is_upstreams_without_the_marked_lines(name):
    data = (DEFS / name).read_bytes()
    kept = b"".join(line for line in data.splitlines(keepends=True) if MARK.encode() not in line)
    assert hashlib.sha256(kept).hexdigest() == upstream_sums()[name]


def test_the_folder_belongs_to_the_pinned_bootc_image_builder():
    # A new BIB= in lab/image-iso.sh with these v89.0.0 files would drop the new version's own changes without a word (review M3).
    pin = re.search(r"^BIB=(quay\.io/centos-bootc/bootc-image-builder@sha256:[0-9a-f]{64})$", SCRIPT.read_text(encoding="utf-8"), re.M)
    header = [line for line in (DEFS / "UPSTREAM.sha256").read_text(encoding="utf-8").splitlines() if line.startswith("# pinned: ")]
    assert pin and len(header) == 1 and header[0].split()[2] == pin[1]


def test_upstream_sums_cover_every_definition_file():
    assert sorted(upstream_sums()) == sorted(YAMLS)
    # The values themselves were checked against the pinned binary (E-270): one is the file of image-builder v89.0.0 known from there.
    assert upstream_sums()["fedora/imagetypes.yaml"].startswith("d186dcc6e7afb06f")


def marked():
    return [(name, i, line) for name in YAMLS
            for i, line in enumerate((DEFS / name).read_text(encoding="utf-8").splitlines()) if MARK in line]


def test_exactly_the_four_firmware_packages_are_added_to_the_installer_list():
    lines = (DEFS / "fedora/imagetypes.yaml").read_text(encoding="utf-8").splitlines()
    start = lines.index('  "bootc-rpm-installer":')
    end = next(i for i in range(start + 1, len(lines)) if re.match(r'^  "?[a-z]', lines[i]))
    got = marked()
    assert [n for n, _, _ in got] == ["fedora/imagetypes.yaml"] * 4
    pkgs = []
    for _, i, line in got:
        assert start < i < end, "a TGOS line outside bootc-rpm-installer"
        m = re.fullmatch(r"            - ([a-z0-9-]+)  # TGOS \((KI-06|KI-118)\): .+", line)
        assert m, line
        pkgs.append(m[1])
    assert tuple(pkgs) == fw.PACKAGES
    # The list stays sorted, as upstream keeps it, and every added package is in the installer list exactly once.
    include = [ln.strip()[2:].split("  #")[0] for ln in lines[start:end] if re.match(r"^            - ", ln)]
    assert include == sorted(include)
    assert all(include.count(p) == 1 for p in pkgs)


def test_the_added_packages_are_those_of_fedoras_own_installer_platform():
    text = (DEFS / "fedora/imagetypes.yaml").read_text(encoding="utf-8")
    block = text[text.index("x86_64_installer_platform: &x86_64_installer_platform"):]
    block = block[block.index("firmware:"):block.index("build_packages:")]
    for p in fw.PACKAGES:
        assert f'- "{p}"' in block


# --- lab/image-iso.sh ----------------------------------------------------------------------------------------------------------------
def script_part(start, end):
    src = SCRIPT.read_text(encoding="utf-8")
    return src[src.index(start):src.index(end)]


def run_bash(body, tmp, env=None):
    setup = ('set -euo pipefail\ndie() { echo "error: $*" >&2; exit 1; }\n'
             f'REPO={REPO}; BUILD={tmp}/build; IMAGE=img; BIB=bib@sha256:x; BIB_DEFS={DEFS}; EVID={tmp}/ev; mkdir -p "$EVID"\n')
    return subprocess.run(["bash", "-c", setup + body], capture_output=True, text=True, env={**os.environ, **(env or {})})


def podman_args(tmp, kind):
    body = (script_part("bib() {", "BIB_DEFS_READ=") +
            f'podman() {{ printf "%s\\n" "$@" >{tmp}/args; }}\nbib {kind} {tmp}/out {tmp}/cfg.toml --force-repo R\n')
    r = run_bash(body, tmp)
    assert r.returncode == 0, r.stderr
    return (tmp / "args").read_text().splitlines()


def test_iso_builds_get_the_definitions_and_print_that_they_read_them(tmp_path):
    a = podman_args(tmp_path, "anaconda-iso")
    assert f"{DEFS}:/tgos-bib-defs:ro" in a and "IMAGE_BUILDER_EXPERIMENTAL=yamldir=/tgos-bib-defs" in a
    i = a.index("bib@sha256:x")
    assert a[i - 2:i] == ["-e", "IMAGE_BUILDER_EXPERIMENTAL=yamldir=/tgos-bib-defs"]   # podman's options, before the image
    assert a[i + 1:i + 4] == ["--log-level", "info", "build"]                                 # image-builder's, before the command
    assert a[-3:] == ["--force-repo", "R", "img"]


def test_the_disk_image_build_is_unchanged(tmp_path):
    a = podman_args(tmp_path, "qcow2")
    assert not any("bib-defs" in x or "IMAGE_BUILDER_EXPERIMENTAL" in x for x in a)
    assert "--log-level" not in a
    assert a[a.index("bib@sha256:x") + 1] == "build"


def check_firmware(tmp, log_text, checker_rc, checker_out="RESULT: x"):
    (tmp / "bib.log").write_text(log_text)
    iso = tmp / "t.iso"
    iso.write_text("iso")
    body = (script_part("BIB_DEFS_READ=", "\nrecord() {") +
            f'python3() {{ echo "$*" >{tmp}/checker-args; echo "{checker_out}"; return {checker_rc}; }}\n'
            f'check_installer_firmware iso-interactive {iso} {tmp}/bib.log\n')
    return run_bash(body, tmp), iso


READ = 'WARNING: using experimental override dir "/tgos-bib-defs"\n'


def test_a_build_that_did_not_read_the_definitions_stops(tmp_path):
    r, iso = check_firmware(tmp_path, "Build complete\n", 0)
    assert r.returncode == 1 and "did not say that it read" in r.stderr
    assert not (tmp_path / "checker-args").exists()
    assert not iso.exists() and Path(f"{iso}.FAILED-firmware-check").exists()          # no later step takes it (review L1)


def test_an_iso_without_the_firmware_stops_and_is_moved_aside(tmp_path):
    r, iso = check_firmware(tmp_path, "x\n" + READ, 1, "RESULT: FAIL")
    assert r.returncode == 1 and "lacks the graphics or Wi-Fi firmware" in r.stderr
    assert not iso.exists() and Path(f"{iso}.FAILED-firmware-check").exists()
    assert (tmp_path / "ev/installer-firmware-iso-interactive.txt").read_text() == "RESULT: FAIL\n"


def test_an_iso_that_could_not_be_checked_stops_too(tmp_path):
    r, iso = check_firmware(tmp_path, READ, 2)
    assert r.returncode == 1 and not iso.exists()


def test_a_good_iso_passes_and_the_definitions_are_recorded(tmp_path):
    r, iso = check_firmware(tmp_path, READ, 0, "RESULT: PASS")
    assert r.returncode == 0, r.stderr
    assert iso.exists()
    assert (tmp_path / "checker-args").read_text().split() == ["-I", str(REPO / "tools/installer-firmware-check.py"), str(iso)]
    sums = (tmp_path / "ev/bib-defs-iso-interactive.sha256").read_text().splitlines()
    files = {line.split("  ", 1)[1][2:]: line.split("  ", 1)[0] for line in sums if re.match(r"^[0-9a-f]{64}  ", line)}
    assert files == {n: hashlib.sha256((DEFS / n).read_bytes()).hexdigest() for n in YAMLS}
    listing = "\n".join(line for line in sums if re.match(r"^[0-9a-f]{64}  ", line))
    assert sums[-1] == "total " + hashlib.sha256((listing + "\n").encode()).hexdigest()


def test_build_one_checks_every_iso_build_after_the_finish_and_before_the_record():
    body = script_part("build_one() {", "\nFORCE=(")
    check = body.index('[[ "$type" != anaconda-iso ]] || check_installer_firmware "$name" "$OUT/$final" "$logf"')
    assert body.index("iso-interactive-finish.sh") < check < body.index('record "$name" "$OUT/$final"')
    assert body.count("check_installer_firmware") == 1
    src = SCRIPT.read_text(encoding="utf-8")
    assert src.count("build_one iso-") == 2 and all("anaconda-iso" in line for line in src.splitlines() if "build_one iso-" in line)


# --- tools/installer-firmware-check.py: the pieces ---------------------------------------------------------------------------------
def cpio(entries, pad=512):
    """A newc cpio archive of (name, kind, data); kind f, d or l."""
    modes = {"f": 0o100644, "d": 0o040755, "l": 0o120777}
    out = b""
    for ino, (name, kind, data) in enumerate(list(entries) + [("TRAILER!!!", "f", b"")], 1):
        nm = name.encode() + b"\0"
        mode = modes[kind] if name != "TRAILER!!!" else 0
        hdr = b"070701" + b"".join(b"%08X" % v for v in (ino, mode, 0, 0, 1, 0, len(data), 0, 0, 0, 0, len(nm), 0))
        out += hdr + nm
        out += b"\0" * (-len(out) % 4) + data
        out += b"\0" * (-len(out) % 4)
    return out + b"\0" * (-len(out) % pad)


GOOD = [("usr/lib/firmware/amdgpu/gc_12_0_1_me.bin.xz", "f", b"a"), ("usr/lib/firmware/radeon/bonaire_ce.bin.xz", "f", b"r"),
        ("usr/lib/firmware/i915/mtl_guc_70.bin.xz", "f", b"i"), ("usr/lib/firmware/xe/bmg_guc_70.bin.xz", "f", b"x"),
        ("usr/lib/firmware/nvidia/ad102/gsp/gsp-570.144.bin.xz", "f", b"n"),
        ("usr/lib/firmware/mediatek/WIFI_RAM_CODE_MT7922_1.bin.xz", "f", b"w"),
        ("usr/lib/modules/7.3.8-300.fc45.x86_64/kernel/drivers/gpu/drm/amd/amdgpu/amdgpu.ko.xz", "f", b"k")]


def test_cpio_names_and_kinds():
    data = cpio([("usr", "d", b""), ("./usr/lib/firmware/amdgpu/a.bin", "f", b"123456"), ("lib", "l", b"usr/lib")])
    assert fw.initrd_names(data) == [("usr", "d"), ("usr/lib/firmware/amdgpu/a.bin", "f"), ("lib", "l")]


def test_initrd_of_several_archives_each_packed_its_own_way():
    early = cpio([("kernel/x86/microcode/AuthenticAMD.bin", "f", b"m" * 5)])
    xz = lzma.compress(cpio(GOOD[:2]), format=lzma.FORMAT_XZ)
    gz = gzip.compress(cpio(GOOD[2:4]))
    names = fw.initrd_names(early + b"\0" * 100 + xz + b"\0" * 7 + gz)
    assert [n for n, _ in names] == ["kernel/x86/microcode/AuthenticAMD.bin"] + [n for n, _, _ in GOOD[:4]]


@pytest.mark.parametrize("blob, words", [
    (b"", "empty"), (b"\0" * 64, "empty"), (b"PK\3\4rest", "neither cpio"),
    (cpio(GOOD)[:300], "ends early"), (b"070701" + b"Z" * 104, "damaged"),
    (lzma.compress(b"not a cpio archive at all" * 10, format=lzma.FORMAT_XZ), "no cpio header"),
], ids=["empty", "zeros", "zip", "cut", "bad-hex", "xz-of-junk"])
def test_unreadable_initrds(blob, words):
    with pytest.raises(fw.Unreadable, match=words):
        fw.initrd_names(blob)


def test_zstd_initrd_without_any_zstd_is_unreadable(monkeypatch):
    real_import = __builtins__["__import__"] if isinstance(__builtins__, dict) else __builtins__.__import__

    def no_zstd(name, *a, **k):
        if name == "compression":
            raise ImportError(name)
        return real_import(name, *a, **k)
    monkeypatch.setattr("builtins.__import__", no_zstd)
    monkeypatch.setattr(fw.shutil, "which", lambda _: None)
    with pytest.raises(fw.Unreadable, match="zstd"):
        fw.initrd_names(b"\x28\xb5\x2f\xfd" + b"\0" * 20)


def test_zstd_initrd_through_the_program(monkeypatch):
    if shutil.which("zstd") is None:
        pytest.skip("no zstd program here")
    data = subprocess.run(["zstd", "-c"], input=cpio(GOOD), capture_output=True, check=True).stdout
    assert [n for n, _ in fw.initrd_names(data)] == [n for n, _, _ in GOOD]


def test_squashfs_listing_kinds_links_and_spaces():
    text = ("Parallel unsquashfs: Using 8 processors\n3 inodes (3 blocks) to write\n\n"
            "drwxr-xr-x root/root  123 2026-12-15 11:06 R\n"
            "drwxr-xr-x root/root  123 2026-12-15 11:06 R/usr/lib/firmware/nvidia/ad102\n"
            "-rw-r--r-- root/root 31376 2026-11-24 00:00 R/usr/lib/firmware/amdgpu/a b.bin.xz\n"
            "lrwxrwxrwx root/root   18 2026-11-24 00:00 R/usr/lib/firmware/nvidia/ad103 -> ad102\n")
    assert fw.squashfs_listing(text, "x") == [("usr/lib/firmware/nvidia/ad102", "d"), ("usr/lib/firmware/amdgpu/a b.bin.xz", "f"),
                                              ("usr/lib/firmware/nvidia/ad103", "l")]
    with pytest.raises(fw.Unreadable, match="no usr/"):
        fw.squashfs_listing("-rw-r--r-- root/root 1 2026-11-24 00:00 R/LiveOS/rootfs.img\n", "install.img")


@pytest.mark.parametrize("path, family", [
    ("usr/lib/firmware/amdgpu/gc_12_0_1_mec.bin.xz", "amdgpu"), ("lib/firmware/amdgpu/x.bin", "amdgpu"),
    ("usr/lib/firmware/radeon/R600_rlc.bin.xz", "radeon"), ("usr/lib/firmware/i915/dg2_dmc_ver2_08.bin.xz", "i915"),
    ("usr/lib/firmware/xe/lnl_gsc_1.bin.xz", "xe"), ("usr/lib/firmware/nvidia/tu102/gsp/booter_load-570.bin.xz", "nvidia (discrete)"),
    ("usr/lib/firmware/nvidia/ga102/acr/ucode_ahesasc.bin.xz", "nvidia (discrete)"), ("usr/lib/firmware/nvidia/gb202/gsp/x.bin.xz", "nvidia (discrete)"),
    ("usr/lib/firmware/nvidia/gm204/gr/sw_ctx.bin.xz", "nvidia (discrete)"), ("usr/lib/firmware/nvidia/gp102/sec2/desc.bin.xz", "nvidia (discrete)"),
    ("usr/lib/firmware/nvidia/gv100/nvdec/scrubber.bin.xz", "nvidia (discrete)"), ("usr/lib/firmware/nvidia/tu10x/typec/ccg_primary.bin.xz", None),
    ("usr/lib/firmware/nvidia/tegra194/xusb.bin.xz", None), ("usr/lib/firmware/nvidia/gk20a/fecs_data.bin.xz", None),
    ("usr/lib/firmware/nvidia/gm20b/gr/sw_ctx.bin.xz", None), ("usr/lib/firmware/nvidia/gp10b/gr/fecs_bl.bin.xz", None),
    ("usr/lib/firmware/nvidia/ad102", None), ("usr/lib/firmware/amdgpu", None), ("usr/share/firmware/amdgpu/x.bin", None),
    ("usr/lib/firmware/amdgpu/sub/x.bin", None), ("usr/lib/firmware/i915.bin", None),
])
def test_firmware_families(path, family):
    counts, _ = fw.firmware_counts([(path, "f")])
    assert {f for f, n in counts.items() if n} == ({family} if family else set())


def test_links_and_folders_do_not_count_as_firmware():
    names = [("usr/lib/firmware/amdgpu/a.bin.xz", "l"), ("usr/lib/firmware/nvidia/ad102/gsp", "d"), ("usr/lib/firmware/i915/x.bin", "o")]
    counts, dirs = fw.firmware_counts(names)
    assert set(counts.values()) == {0} and dirs == []


def test_kernel_and_drivers():
    names = [(n, k) for n, k, _ in GOOD] + [("usr/lib/modules/7.3.8-300.fc45.x86_64/kernel/drivers/gpu/drm/xe/xe.ko.zst", "f"),
                                            ("usr/lib/modules/7.3.8-300.fc45.x86_64/kernel/drivers/gpu/drm/i915/i915.ko.xz", "l")]
    assert fw.kernel_and_drivers(names) == (["7.3.8-300.fc45.x86_64"], ["amdgpu", "xe"])


def rpm_header(fields):
    """An rpm header blob as rpmdb.sqlite keeps it: index count, data length, (tag, type, offset, count) entries, data."""
    entries, data = b"", b""
    for tag, typ, value in fields:
        entries += struct.pack(">IIiI", tag, typ, len(data), 1)
        data += value
    return struct.pack(">II", len(fields), len(data)) + entries + data


def rpmdb(path, packages):
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE Packages (hnum INTEGER PRIMARY KEY AUTOINCREMENT, blob BLOB NOT NULL)")
    for blob in packages:
        db.execute("INSERT INTO Packages (blob) VALUES (?)", (blob,))
    db.commit()
    db.close()
    return path


def pkg(name, version="20261124", release="1.fc45"):
    return rpm_header([(1000, 6, name.encode() + b"\0"), (1001, 6, version.encode() + b"\0"), (1002, 6, release.encode() + b"\0")])


def test_rpm_packages(tmp_path):
    db = rpmdb(tmp_path / "rpmdb.sqlite", [pkg("amd-gpu-firmware"), pkg("kernel", "7.3.8", "300.fc45"),
                                          rpm_header([(1000, 4, b"\0\0\0\1")]),                  # a name that is no string: skipped
                                          rpm_header([(1001, 6, b"1\0")])])                       # no name: skipped
    assert fw.rpm_packages(db) == {"amd-gpu-firmware": "20261124-1.fc45", "kernel": "7.3.8-300.fc45"}


@pytest.mark.parametrize("make", ["junk", "missing", "empty", "cut-header"])
def test_a_broken_rpm_database_is_unreadable(tmp_path, make):
    db = tmp_path / "rpmdb.sqlite"
    if make == "junk":
        db.write_bytes(b"not sqlite" * 100)
    elif make == "empty":
        rpmdb(db, [])                                                       # an empty database looks like "no firmware" otherwise
    elif make == "cut-header":
        rpmdb(db, [pkg("kernel")[:30]])
    with pytest.raises(fw.Unreadable, match="rpm database"):
        fw.rpm_packages(db)


def test_unsquashfs_is_told_to_leave_extended_attributes(tmp_path, monkeypatch):
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        out = "-rw-r--r-- root/root 1 2026-11-24 00:00 R/usr/x\n"
        (tmp_path / "o" / "squashfs-out" / "usr").mkdir(parents=True, exist_ok=True)
        (tmp_path / "o" / "squashfs-out/usr/x").write_text("x")
        return subprocess.CompletedProcess(argv, 0, out, "")
    monkeypatch.setattr(fw.subprocess, "run", run)
    monkeypatch.setattr(fw.shutil, "which", lambda _: "/usr/bin/unsquashfs")
    fw.squashfs_names(Path("i.img"))
    fw.squashfs_file(Path("i.img"), "usr/x", tmp_path / "o")
    assert [c[:2] for c in calls] == [["unsquashfs", "-no-xattrs"]] * 2                    # xattr errors would end the check (review L5)


def test_judge_counts_every_missing_thing():
    lines, missing = fw.judge("install.img", [(n, k) for n, k, _ in GOOD], {"amd-gpu-firmware": "1-1", "mt7xxx-firmware": "1-1", "nvidia-gpu-firmware": "1-1"})
    assert missing == 1 and "FAIL  install.img: package intel-gpu-firmware: not in the rpm database" in lines
    lines, missing = fw.judge("initrd", [(n, k) for n, k, _ in GOOD if "/xe/" not in n])
    assert missing == 1 and "FAIL  initrd: firmware files for xe: 0" in lines
    assert fw.judge("initrd", [])[1] == len(fw.FAMILIES) - len(fw.INSTALL_IMG_ONLY)      # no Wi-Fi firmware is needed in the initrd
    assert fw.judge("install.img", [], {})[1] == len(fw.FAMILIES) + len(fw.PACKAGES)


def test_the_report_names_the_mediatek_wifi_drivers():
    # Which of the two files loads the PCIe cards' drivers shows whether the initrd would need the Wi-Fi firmware (E-272).
    mods = "usr/lib/modules/7.3.8-300.fc45.x86_64/kernel/drivers/net/wireless/mediatek/mt76"
    lines, _ = fw.judge("initrd", [(f"{mods}/mt7921/mt7921s.ko.xz", "f"), (f"{mods}/mt7925/mt7925e.ko.xz", "f"), (f"{mods}/mt7921", "d"),
                                   (f"{mods}/mt7921/mt7921e.ko.xz", "l")])                       # a link is not a driver file
    assert "      MediaTek Wi-Fi drivers: mt7921s mt7925e" in lines
    assert "      MediaTek Wi-Fi drivers: none" in fw.judge("initrd", [])[0]


@pytest.mark.parametrize("name, wifi", [
    ("mediatek/WIFI_RAM_CODE_MT7961_1.bin.xz", True), ("mediatek/WIFI_RAM_CODE_MT7922_1.bin.xz", True),
    ("mediatek/mt7925/WIFI_RAM_CODE_MT7925_1_1.bin.xz", True), ("mediatek/WIFI_RAM_CODE_MT7902_1.bin.xz", False),
    ("mediatek/BT_RAM_CODE_MT7922_1_1_hdr.bin.xz", False), ("mediatek/mt7601u.bin.xz", False), ("mediatek/mt7925", False),
    ("mediatek/WIFI_RAM_CODE_MT7922_1.bin", True),                      # not compressed, as the kernel also takes it
    ("mediatek/mt7925/WIFI_RAM_CODE_MT7922_1.bin.xz", True),            # one folder deeper, the same chip's name
    ("mediatek/mt7996/WIFI_RAM_CODE_MT7922_1.bin.xz", False),           # another chip's folder
    ("other/mediatek/WIFI_RAM_CODE_MT7922_1.bin.xz", False),
])
def test_which_files_are_mediatek_wifi_firmware(name, wifi):
    # MT7921 (its firmware is named MT7961), MT7922 and MT7925 (KI-118); Bluetooth and older chips do not count.
    counts, _ = fw.firmware_counts([(f"usr/lib/firmware/{name}", "f")])
    assert counts["mediatek Wi-Fi"] == int(wifi)


# --- an ISO, made here -------------------------------------------------------------------------------------------------------------
def dirrec(name: bytes, extent: int, size: int, flags: int) -> bytes:
    rec = struct.pack("<BB", 0, 0) + struct.pack("<I", extent) + struct.pack(">I", extent) + struct.pack("<I", size) + \
        struct.pack(">I", size) + bytes(7) + bytes([flags, 0, 0]) + struct.pack("<H", 1) + struct.pack(">H", 1) + bytes([len(name)]) + name
    rec += b"\0" * (len(rec) % 2)
    return bytes([len(rec)]) + rec[1:]


def make_iso(files, extra=None):
    """A small ISO 9660 image: one sector per folder, files after them. extra: {folder: [records]} added as they are."""
    dirs = {""}
    for path in files:
        parts = path.split("/")
        dirs.update("/".join(parts[:i]) for i in range(1, len(parts)))
    dirs = sorted(dirs, key=lambda d: (d.count("/"), d))
    dsec = {d: 18 + i for i, d in enumerate(dirs)}
    sector = 18 + len(dirs)
    fsec = {}
    for path, data in files.items():
        fsec[path] = sector
        sector += max(1, -(-len(data) // 2048))
    img = bytearray(sector * 2048)
    for d in dirs:
        parent = d.rsplit("/", 1)[0] if "/" in d else ""
        recs = dirrec(b"\0", dsec[d], 2048, 2) + dirrec(b"\1", dsec[parent], 2048, 2)
        for sub in dirs:
            if sub and (sub.rsplit("/", 1)[0] if "/" in sub else "") == d:
                recs += dirrec(sub.rsplit("/", 1)[-1].upper().encode(), dsec[sub], 2048, 2)
        for path, data in files.items():
            if (path.rsplit("/", 1)[0] if "/" in path else "") == d:
                recs += dirrec(path.rsplit("/", 1)[-1].upper().encode() + b";1", fsec[path], len(data), 0)
        for rec in (extra or {}).get(d, []):
            recs += rec
        img[dsec[d] * 2048:dsec[d] * 2048 + len(recs)] = recs
    for path, data in files.items():
        img[fsec[path] * 2048:fsec[path] * 2048 + len(data)] = data
    pvd = bytearray(2048)
    pvd[0:6] = b"\1CD001"
    pvd[156:156 + 34] = dirrec(b"\0", dsec[""], 2048, 2)
    img[16 * 2048:17 * 2048] = pvd
    img[17 * 2048:17 * 2048 + 6] = b"\xffCD001"
    return bytes(img)


def write_parts(tmp, data, cuts):
    paths, prev = [], 0
    for i, cut in enumerate(list(cuts) + [len(data)]):
        p = tmp / f"t.iso.part{i + 1}"
        p.write_bytes(data[prev:cut])
        paths.append(p)
        prev = cut
    return paths


def test_iso_files_are_found_through_parts_cut_anywhere(tmp_path):
    initrd, img = b"I" * 5000, b"S" * 3000
    iso = make_iso({"images/pxeboot/initrd.img": initrd, "images/install.img": img, "images/efiboot.img": b"e"})
    one = fw.Joined([write_parts(tmp_path, iso, [])[0]])
    for cuts in ([], [1], [16 * 2048 + 7], [19 * 2048 + 100, 21 * 2048 + 1], [len(iso) - 1]):
        d = tmp_path / str(len(cuts)) / "_".join(map(str, cuts))
        d.mkdir(parents=True)
        joined = fw.Joined(write_parts(d, iso, cuts))
        assert joined.size == one.size == len(iso)
        assert fw.iso_copy(joined, fw.INITRD, d / "i").read_bytes() == initrd
        assert fw.iso_copy(joined, fw.INSTALL_IMG, d / "s").read_bytes() == img


@pytest.mark.parametrize("path, words", [
    ("images/missing.img", "not on the ISO"), ("images/pxeboot", "is a folder"), ("images/install.img/x", "not a folder"),
], ids=["missing", "folder", "below-a-file"])
def test_iso_paths_that_are_not_files(tmp_path, path, words):
    (tmp_path / "t.iso").write_bytes(make_iso({"images/pxeboot/initrd.img": b"i", "images/install.img": b"s"}))
    with pytest.raises(fw.Unreadable, match=words):
        fw.iso_find(fw.Joined([tmp_path / "t.iso"]), path)


def test_a_file_in_several_extents_is_not_read(tmp_path):
    iso = make_iso({"images/install.img": b"s" * 10}, extra={"images": [dirrec(b"INSTALL.IMG;1", 40, 10, 0x80)]})
    (tmp_path / "t.iso").write_bytes(iso)
    with pytest.raises(fw.Unreadable, match="several extents"):
        fw.iso_find(fw.Joined([tmp_path / "t.iso"]), "images/install.img")


def test_not_an_iso_and_reads_past_the_end(tmp_path):
    (tmp_path / "t.iso").write_bytes(b"\0" * 40000)
    with pytest.raises(fw.Unreadable, match="primary volume descriptor"):
        fw.iso_find(fw.Joined([tmp_path / "t.iso"]), "images/install.img")
    with pytest.raises(fw.Unreadable, match="outside the ISO"):
        fw.Joined([tmp_path / "t.iso"]).read(39999, 2)


# --- the whole check -------------------------------------------------------------------------------------------------------------------
def fake_squashfs(monkeypatch, tmp, names, packages):
    """install.img stands in as a list and an rpm database: unsquashfs is not needed for the logic."""
    db = rpmdb(tmp / "fake-rpmdb.sqlite", [pkg(p) for p in packages])
    monkeypatch.setattr(fw, "squashfs_names", lambda img: names + [(fw.RPMDB, "f")])
    monkeypatch.setattr(fw, "squashfs_file", lambda img, inner, dest: db)


def iso_with(tmp, initrd_entries):
    iso = make_iso({"images/pxeboot/initrd.img": lzma.compress(cpio(initrd_entries), format=lzma.FORMAT_XZ),
                    "images/install.img": b"hsqs" + b"\0" * 100})
    return write_parts(tmp, iso, [30000])


def run_main(capsys, args):
    rc = fw.main([str(a) for a in args])
    out = capsys.readouterr()
    return rc, out.out, out.err


@pytest.fixture(autouse=True)
def private_tmpdir(tmp_path, monkeypatch):
    monkeypatch.setenv("TMPDIR", str(tmp_path))


def test_an_iso_with_the_firmware_passes(tmp_path, monkeypatch, capsys):
    fake_squashfs(monkeypatch, tmp_path, [(n, k) for n, k, _ in GOOD], fw.PACKAGES + ("kernel",))
    rc, out, _ = run_main(capsys, iso_with(tmp_path, GOOD))
    assert rc == 0, out
    assert out.count("PASS  ") == 2 * len(fw.FAMILIES) - len(fw.INSTALL_IMG_ONLY) + len(fw.PACKAGES) and "FAIL" not in out
    assert out.splitlines()[-1].startswith("RESULT: PASS")
    assert not [p for p in tmp_path.iterdir() if p.name.startswith("tgos-fwcheck-")]          # the temporary folder is gone


@pytest.mark.parametrize("drop", ["initrd-amdgpu", "initrd-nvidia", "img-xe", "pkg-intel", "img-mediatek", "pkg-mt7xxx"])
def test_one_thing_missing_fails(tmp_path, monkeypatch, capsys, drop):
    initrd = [e for e in GOOD if not (drop == "initrd-amdgpu" and "/amdgpu/" in e[0]) and not (drop == "initrd-nvidia" and "/nvidia/" in e[0])]
    img = [(n, k) for n, k, _ in GOOD if not (drop == "img-xe" and "/xe/" in n) and not (drop == "img-mediatek" and "/mediatek/" in n)]
    pkgs = [p for p in fw.PACKAGES if not (drop == "pkg-intel" and p.startswith("intel")) and not (drop == "pkg-mt7xxx" and p.startswith("mt7"))]
    fake_squashfs(monkeypatch, tmp_path, img, pkgs)
    rc, out, _ = run_main(capsys, iso_with(tmp_path, initrd))
    assert rc == 1 and out.count("FAIL  ") == 1 and out.splitlines()[-1].startswith("RESULT: FAIL, 1 missing")


def test_an_initrd_without_wifi_firmware_passes(tmp_path, monkeypatch, capsys):
    fake_squashfs(monkeypatch, tmp_path, [(n, k) for n, k, _ in GOOD], fw.PACKAGES)
    rc, out, _ = run_main(capsys, iso_with(tmp_path, [e for e in GOOD if "/mediatek/" not in e[0]]))
    assert rc == 0 and "initrd: firmware files for mediatek" not in out and "PASS  install.img: firmware files for mediatek Wi-Fi: 1" in out


def test_tegra_firmware_alone_is_not_nvidia_firmware(tmp_path, monkeypatch, capsys):
    tegra = [("usr/lib/firmware/nvidia/tegra234/xusb.bin.xz", "f", b"t")]
    fake_squashfs(monkeypatch, tmp_path, [(n, k) for n, k, _ in GOOD if "/nvidia/" not in n] + [(tegra[0][0], "f")], fw.PACKAGES)
    rc, out, _ = run_main(capsys, iso_with(tmp_path, [e for e in GOOD if "/nvidia/" not in e[0]] + tegra))
    assert rc == 1 and out.count("FAIL  ") == 2 and "folders under nvidia/: tegra234" in out


def test_install_img_without_an_rpm_database_cannot_be_checked(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(fw, "squashfs_names", lambda img: [(n, k) for n, k, _ in GOOD])
    rc, out, err = run_main(capsys, iso_with(tmp_path, GOOD))
    assert rc == 2 and "has no usr/lib/sysimage/rpm/rpmdb.sqlite" in err and out.splitlines()[-1] == "RESULT: could not be checked"


def test_any_other_error_means_not_checked(tmp_path, monkeypatch, capsys):
    def boom(*a):
        raise ZeroDivisionError("x")
    monkeypatch.setattr(fw, "check", boom)
    rc, out, err = run_main(capsys, iso_with(tmp_path, GOOD))
    assert rc == 2 and "ZeroDivisionError" in err and out.splitlines()[-1] == "RESULT: could not be checked"


def test_a_missing_part_cannot_be_checked(tmp_path, monkeypatch, capsys):
    fake_squashfs(monkeypatch, tmp_path, [(n, k) for n, k, _ in GOOD], fw.PACKAGES)
    parts = iso_with(tmp_path, GOOD)
    rc, _, err = run_main(capsys, parts[:1])
    assert rc == 2 and "ERROR" in err


@pytest.mark.parametrize("args", [[], ["--initrd", "a"], ["--initrd", "a", "--install", "b"], ["-x", "iso"], ["--help"]])
def test_usage(capsys, args):
    rc, _, err = run_main(capsys, args)
    assert rc == 2 and "usage:" in err


def test_separate_files_and_a_real_squashfs(tmp_path, capsys):
    if shutil.which("mksquashfs") is None or shutil.which("unsquashfs") is None:
        pytest.skip("squashfs-tools are not here")
    root = tmp_path / "root"
    for name, kind, data in GOOD:
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_bytes(data)
    (root / "usr/lib/firmware/nvidia/ad103").symlink_to("ad102")
    (root / fw.RPMDB).parent.mkdir(parents=True)
    rpmdb(root / fw.RPMDB, [pkg(p) for p in fw.PACKAGES])
    subprocess.run(["mksquashfs", str(root), str(tmp_path / "install.img"), "-quiet", "-noappend"], check=True, capture_output=True)
    (tmp_path / "initrd.img").write_bytes(cpio(GOOD))
    rc, out, err = run_main(capsys, ["--initrd", tmp_path / "initrd.img", "--install-img", tmp_path / "install.img"])
    assert rc == 0, out + err
    assert "PASS  install.img: package nvidia-gpu-firmware: 20261124-1.fc45" in out
    assert "folders under nvidia/: ad102" in out                                              # the link ad103 is not a folder of files
