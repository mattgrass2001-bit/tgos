"""Archives must not carry personal data (E-157).

Part 1 tests the checker, tools/archive_privacy.py, and tools/redact.py's use of it, with small archives made here. Part 2 reads
every archive that is in the repository. Every personal-looking string is built from pieces or made up (alice, example.org):
the diff grep of CONTRIBUTING.md rule 4 must stay empty. `git ls-files` is not used: CI runs as root where git refuses the checkout.
"""
import bz2
import gzip
import importlib.util
import io
import lzma
import os
import pathlib
import re
import subprocess
import sys
import struct
import tarfile
import time
import zipfile
import zlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("archive_privacy", ROOT / "tools" / "archive_privacy.py")
ap = importlib.util.module_from_spec(_spec)
sys.modules["archive_privacy"] = ap
_spec.loader.exec_module(ap)

NAME = "alice"
HOME = "/ho" + "me/" + NAME + "/game"
MAIL = "bob" + "@" + "mail.test"          # made up, not an example.org address, so the e-mail rule sees it
MAC = ":".join(["02", "11", "22", "33", "44", "55"])
DISK = "a" + "ta-" + "FAKEDISK_123"
CERT = "-----BEGIN " + "CERTIFICATE-----"
GENERIC = ap.Rules(generic=True)
NAMES = ap.Rules(names=[re.compile(re.escape(NAME.encode()), re.I)])


def make_tar(path, members, mode="w:xz", uname="", gname="", uid=0, gid=0, pax=None):
    """members: list of (name, bytes or ('link', target))."""
    with tarfile.open(path, mode, format=tarfile.PAX_FORMAT) as tf:
        for name, data in members:
            ti = tarfile.TarInfo(name)
            ti.uname, ti.gname, ti.uid, ti.gid = uname, gname, uid, gid
            if pax:
                ti.pax_headers = dict(pax)
            if isinstance(data, tuple):
                ti.type, ti.linkname = tarfile.SYMTYPE, data[1]
                tf.addfile(ti)
            else:
                ti.size = len(data)
                tf.addfile(ti, io.BytesIO(data))
    return path


def kinds(res):
    return sorted(k for _, k in res.hits)


# ---- the checker -----------------------------------------------------------------------------------------------------

def test_clean_tar_passes(tmp_path):
    p = make_tar(tmp_path / "a.tar.xz", [("log.txt", b"nothing here\n"), ("/home/user/x", b"/home/user/ok\n")],
                 uname="root", gname="root")
    assert ap.scan_archive(p, GENERIC) == ap.Result()
    assert ap.scan_archive(p, NAMES) == ap.Result()


@pytest.mark.parametrize("comp", ["w:", "w:gz", "w:bz2", "w:xz"])
def test_tar_in_every_compression_is_read(tmp_path, comp):
    p = make_tar(tmp_path / "a.tar", [("f", b"x")], mode=comp, uname=NAME, gname="root")
    assert any("tar uname" in k for k in kinds(ap.scan_archive(p, GENERIC)))


def test_tar_uname_alice(tmp_path):
    p = make_tar(tmp_path / "a.tar.xz", [("f", b"x")], uname=NAME, gname="root")
    res = ap.scan_archive(p, GENERIC)
    assert len(res.hits) == 1 and res.hits[0][1].startswith("tar uname: not one of")
    assert any("tar uname: listed name" == k for k in kinds(ap.scan_archive(p, NAMES)))


def test_tar_gname_and_nobody(tmp_path):
    p = make_tar(tmp_path / "a.tar.gz", [("f", b"x")], mode="w:gz", uname="root", gname="nobody")
    assert kinds(ap.scan_archive(p, GENERIC)) and "gname" in kinds(ap.scan_archive(p, GENERIC))[0]


@pytest.mark.parametrize("uid,gid,ok", [(0, 0, True), (1000, 1000, True), (1234, 0, False), (0, 4242, False)])
def test_nameless_numeric_owner(tmp_path, uid, gid, ok):
    p = make_tar(tmp_path / "a.tar.xz", [("f", b"x")], uid=uid, gid=gid)
    assert (not ap.scan_archive(p, GENERIC).hits) is ok


def test_numeric_id_with_allowed_name_is_not_judged(tmp_path):
    p = make_tar(tmp_path / "a.tar.xz", [("f", b"x")], uname="user", gname="user", uid=1234, gid=1234)
    assert not ap.scan_archive(p, GENERIC).hits


def test_home_path_in_member_name(tmp_path):
    p = make_tar(tmp_path / "a.tar.xz", [(HOME.lstrip("/") + "/f", b"x")], uname="root", gname="root")
    assert kinds(ap.scan_archive(p, GENERIC)) == ["member name: home path of someone else"]


def test_link_target(tmp_path):
    p = make_tar(tmp_path / "a.tar.xz", [("l", ("link", HOME))], uname="root", gname="root")
    assert kinds(ap.scan_archive(p, GENERIC)) == ["link target: home path of someone else"]


def test_pax_header_value_and_key(tmp_path):
    p = make_tar(tmp_path / "a.tar.xz", [("f", b"x")], uname="root", gname="root", pax={"comment": HOME, "SCHILY." + NAME: "1"})
    assert kinds(ap.scan_archive(p, GENERIC)) == ["pax header value: home path of someone else"]
    assert kinds(ap.scan_archive(p, NAMES)) == ["pax header key: listed name", "pax header value: listed name"]


@pytest.mark.parametrize("text", [MAIL, MAC, DISK, CERT, HOME, "usb-Some_Thing_1234-0:0"])
def test_text_member_content(tmp_path, text):
    p = make_tar(tmp_path / "a.tar.xz", [("f.txt", f"line {text} end\n".encode())], uname="root", gname="root")
    assert len(ap.scan_archive(p, GENERIC).hits) == 1


def test_made_up_addresses_and_placeholders_pass(tmp_path):
    body = b"bob@example.org /home/user/x /var/home/user/y C:\\Users\\user\\z 12:34 ab:cd:ef\n"
    p = make_tar(tmp_path / "a.tar.xz", [("f.txt", body)], uname="root", gname="root")
    assert not ap.scan_archive(p, GENERIC).hits


def test_binary_member_strings_are_text_checked_and_names_are(tmp_path):
    body = b"\0\1" + MAIL.encode() + b"\0"
    p = make_tar(tmp_path / "a.tar.xz", [("f.bin", body)], uname="root", gname="root")
    assert kinds(ap.scan_archive(p, GENERIC)) == ["member content: e-mail address"]  # AP-6: before, binary members were not
    p2 = make_tar(tmp_path / "b.tar.xz", [("f.bin", b"\0" + NAME.encode())], uname="root", gname="root")
    assert kinds(ap.scan_archive(p2, NAMES)) == ["member content: listed name"]


# Windows tools write UTF-16: Windows PowerShell 5.1's `>`, .reg exports, event logs, UEFI variable names. Read byte by byte, a
# zero byte stands between the letters, so before E-157's second round none of these was found.
WIN_HOME = "C:" + "\\Users\\" + NAME + "\\AppData\\log.txt"


def _u16(text, enc, bom=False):
    b = text.encode(enc)
    return ({"utf-16-le": b"\xff\xfe", "utf-16-be": b"\xfe\xff"}[enc] + b) if bom else b


U16_BODIES = {
    "le": lambda t: _u16(t, "utf-16-le"),
    "le-bom": lambda t: _u16(t, "utf-16-le", bom=True),
    "be": lambda t: _u16(t, "utf-16-be"),
    "be-bom": lambda t: _u16(t, "utf-16-be", bom=True),
    "in-binary": lambda t: b"\x01\x02\x03" + _u16(t, "utf-16-le") + b"\x00\x00\x07",
}


@pytest.mark.parametrize("form", sorted(U16_BODIES))
@pytest.mark.parametrize("text", [WIN_HOME, HOME, "mail " + MAIL, "mac " + MAC, "disk " + DISK], ids=["win", "home", "mail", "mac", "disk"])
def test_utf16_member_content_is_read(tmp_path, form, text):
    p = make_tar(tmp_path / "a.tar.xz", [("f.txt", U16_BODIES[form](text))], uname="root", gname="root")
    assert [k for k in kinds(ap.scan_archive(p, GENERIC)) if "read as UTF-16" in k], form
    if NAME in text:
        assert "member content read as UTF-16: listed name" in kinds(ap.scan_archive(p, NAMES))


@pytest.mark.parametrize("form", sorted(U16_BODIES))
def test_utf16_placeholders_pass(tmp_path, form):
    body = "C:\\Users\\user\\x /home/user/y bob@example.org 12:34"
    p = make_tar(tmp_path / "a.tar.xz", [("f.txt", U16_BODIES[form](body))], uname="root", gname="root")
    assert not ap.scan_archive(p, GENERIC).hits
    assert not ap.scan_archive(p, NAMES).hits


def test_utf16_text_outside_ascii_with_a_mark_is_whole():
    name = "j\u00fcrgen"
    assert ("C:\\Users\\" + name).encode("utf-8") in ap.utf16_text(_u16("C:\\Users\\" + name, "utf-16-le", bom=True))
    assert ap.utf16_text(b"plain text") == b""
    assert ap.utf16_text(b"\0\1\2 a\0b\0") == b""  # two letters are not a run


def test_utf16_runs_keep_spaces_so_a_short_name_between_words_is_found():
    rules = ap.Rules(names=[re.compile(b"joe", re.I)])  # redact.py accepts names of three letters
    data = b"\x01\x02" + "owner joe here".encode("utf-16-le") + b"\x00\x00\x07"
    assert rules.hits(ap.utf16_text(data)) == ["listed name"]


def test_utf16_in_a_zip_and_a_single_gz(tmp_path):
    body = _u16(WIN_HOME, "utf-16-le", bom=True)
    with zipfile.ZipFile(tmp_path / "a.zip", "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("out.txt", body)
    (tmp_path / "b.gz").write_bytes(gzip.compress(body))
    assert kinds(ap.scan_archive(tmp_path / "a.zip", GENERIC)) == ["member content read as UTF-16: home path of someone else"]
    assert kinds(ap.scan_archive(tmp_path / "b.gz", GENERIC)) == [
        "content of the decompressed file read as UTF-16: home path of someone else"]


def test_report_never_contains_the_name(tmp_path):
    p = make_tar(tmp_path / "a.tar.xz", [(HOME.lstrip("/"), MAIL.encode())], uname=NAME, gname=NAME)
    for rules in (GENERIC, NAMES):
        res = ap.scan_archive(p, rules)
        assert res.hits and NAME not in repr(res)


def test_zip(tmp_path):
    p = tmp_path / "a.zip"
    with zipfile.ZipFile(p, "w") as zf:
        zf.comment = HOME.encode()
        zf.writestr(zipfile.ZipInfo(HOME.lstrip("/") + "/n.txt"), MAIL)
        zi = zipfile.ZipInfo("ok.txt")
        zi.comment = MAIL.encode()
        zf.writestr(zi, "fine")
    assert kinds(ap.scan_archive(p, GENERIC)) == sorted([
        "zip comment: home path of someone else", "member name: home path of someone else",
        "member content: e-mail address", "member comment: e-mail address"])


def test_single_gz_content_and_header_name(tmp_path):
    p = tmp_path / "log.txt.gz"
    body = ("hello " + MAIL + "\n").encode()
    co = zlib.compressobj(wbits=-15)
    p.write_bytes(b"\x1f\x8b\x08\x08\0\0\0\0\0\x03" + HOME.encode() + b"\0" + co.compress(body) + co.flush()
                  + struct.pack("<II", zlib.crc32(body), len(body)))  # GzipFile itself would cut the name to its last part
    assert kinds(ap.scan_archive(p, GENERIC)) == ["content of the decompressed file: e-mail address",
                                                   "gzip header name: home path of someone else"]


@pytest.mark.parametrize("mod", [lzma, bz2])
def test_single_xz_and_bz2(tmp_path, mod):
    p = tmp_path / "log.x"
    p.write_bytes(mod.compress(("see " + HOME + "\n").encode()))
    assert kinds(ap.scan_archive(p, GENERIC)) == ["content of the decompressed file: home path of someone else"]


def test_bomb_is_reported_not_read(tmp_path):
    p = tmp_path / "bomb.xz"
    p.write_bytes(lzma.compress(b"\0" * (8 * 1024 * 1024)))
    t0 = time.time()
    res = ap.scan_archive(p, GENERIC, max_bytes=1024 * 1024)
    assert res.not_read and "too large, not read" in res.not_read[0][1] and time.time() - t0 < 10


def test_bomb_tar_with_small_member_limit_and_many_members(tmp_path):
    p = make_tar(tmp_path / "m.tar.gz", [(f"f{i}", b"x") for i in range(30)], mode="w:gz", uname="root", gname="root")
    res = ap.scan_archive(p, GENERIC, max_members=10)
    assert res.not_read and "too large, not read" in res.not_read[0][1]
    big = make_tar(tmp_path / "b.tar.xz", [("big", b"\0" * (4 * 1024 * 1024))], uname="root", gname="root")
    assert "too large" in ap.scan_archive(big, GENERIC, max_bytes=1024 * 1024).not_read[0][1]


def test_zip_bomb_header_lie_and_size(tmp_path):
    p = tmp_path / "b.zip"
    with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("z", b"\0" * (4 * 1024 * 1024))
    assert "too large" in ap.scan_archive(p, GENERIC, max_bytes=1024 * 1024).not_read[0][1]


def test_damaged_archive_is_not_read(tmp_path):
    p = make_tar(tmp_path / "a.tar.xz", [("f", b"x" * 5000)], uname="root", gname="root")
    p.write_bytes(p.read_bytes()[:-40])
    res = ap.scan_archive(p, GENERIC)
    assert res.not_read and "damaged" in res.not_read[0][1]


def test_nested_one_level_read_two_levels_not(tmp_path):
    inner = make_tar(tmp_path / "in.tar.gz", [("f.txt", MAIL.encode())], mode="w:gz", uname="root", gname="root").read_bytes()
    outer = make_tar(tmp_path / "o.tar.xz", [("in.tar.gz", inner)], uname="root", gname="root")
    res = ap.scan_archive(outer, GENERIC)
    assert kinds(res) == ["member content: e-mail address"] and "nested archive" in res.hits[0][0]
    outer2 = make_tar(tmp_path / "o2.tar.xz", [("o.tar.xz", outer.read_bytes())], uname="root", gname="root")
    res2 = ap.scan_archive(outer2, GENERIC)
    assert not res2.hits and "nested deeper than one level" in res2.not_read[0][1]


def test_plain_files_are_not_archives(tmp_path):
    (tmp_path / "t.txt").write_text("hello " + MAIL)
    assert ap.kind_of_file(tmp_path / "t.txt") is None



# ---- the review of round 2 (AP-1 to AP-12, evidence/fixes/archive-privacy-2026-12-15/README.md) ---------------------------

def _tar_bytes(members, uname="root"):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w", format=tarfile.GNU_FORMAT) as tf:
        for name, data in members:
            ti = tarfile.TarInfo(name)
            ti.uname = ti.gname = uname
            ti.size = len(data)
            tf.addfile(ti, io.BytesIO(data))
    return buf.getvalue()


@pytest.mark.parametrize("comp", ["", "xz", "gz"])
def test_ap1_a_second_tar_after_the_first_ones_end_is_read(tmp_path, comp):
    data = _tar_bytes([("a", b"fine")]) + _tar_bytes([("b", ("x " + HOME).encode())])  # `cat a.tar b.tar`
    data = {"": lambda d: d, "xz": lzma.compress, "gz": gzip.compress}[comp](data)
    (tmp_path / "x").write_bytes(data)
    assert kinds(ap.scan_archive(tmp_path / "x", GENERIC)) == ["member content: home path of someone else"]


def test_ap2_a_zip_behind_a_stub_is_read(tmp_path):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("n.txt", HOME)
    p = tmp_path / "self-extracting"
    p.write_bytes(b"#!/bin/sh\nexit 0\n" + buf.getvalue())
    assert ap.kind_of_file(p) == "zip"
    assert kinds(ap.scan_archive(p, GENERIC)) == ["member content: home path of someone else"]


@pytest.mark.parametrize("magic", [b"7z\xbc\xaf\x27\x1c", b"Rar!\x1a\x07\x00", b"070701", b"!<arch>\n", b"\x04\x22\x4d\x18",
                                   b"MSCF\0\0\0\0"], ids=["7z", "rar", "cpio", "ar", "lz4", "cab"])
def test_ap2_an_archive_kind_that_is_not_read_is_reported(tmp_path, magic):
    p = tmp_path / "f"
    p.write_bytes(magic + b"\0" * 600)
    assert ap.kind_of_file(p) is not None
    res = ap.scan_archive(p, GENERIC)
    assert not res.hits and res.not_read and "not read" in res.not_read[0][1] or "cannot be read" in res.not_read[0][1]
    r = _redact(tmp_path)
    assert r.returncode == 3 and "ARCHIVE, not read:" in r.stdout


@pytest.mark.parametrize("bad", [b"PK\x03\x04garbage", b"BZhgarbage", b"\x1f\x8bgarbage"])
def test_ap3_a_damaged_inner_archive_does_not_hide_the_next_member(tmp_path, bad):
    p = make_tar(tmp_path / "a.tar.xz", [("a", bad + b" " + NAME.encode()), ("b", ("x " + HOME).encode())],
                 uname="root", gname="root")
    res = ap.scan_archive(p, GENERIC)
    assert ("a.tar.xz: member 2", "member content: home path of someone else") in res.hits
    assert [w for w, _ in res.not_read] == ["a.tar.xz: member 1 > nested archive"]
    assert "member content: listed name" in kinds(ap.scan_archive(p, NAMES))  # its own bytes are still read


@pytest.mark.parametrize("data", [b"a" * 300_000, b"usb-" + b"a" * 300_000, b"a." * 150_000, b"@" + b"a" * 300_000],
                         ids=["letters", "usb", "dots", "at"])
def test_ap4_long_runs_take_linear_time(data):
    t = time.monotonic()
    GENERIC.hits(data)
    assert time.monotonic() - t < 3.0


def test_ap4_a_long_local_part_is_still_an_address():
    assert GENERIC.hits(b"x" * 100 + MAIL.encode()) == ["e-mail address"]


HOMES_SEEN = [
    "C:" + "\\\\Users\\\\" + NAME + "\\\\x",             # JSON-escaped
    "c:" + "\\users\\" + NAME,                         # lower case
    "C:/Users/" + NAME + "/x",
    "\\Device\\HarddiskVolume3\\Users\\" + NAME + "\\x",   # event logs, Sysmon
    "/run/media/" + NAME + "/disk",
    HOME.replace(NAME, "\u00fcnal"),                     # a name that starts outside ASCII
]


@pytest.mark.parametrize("text", HOMES_SEEN, ids=["json", "lower", "slash", "device", "run-media", "non-ascii"])
def test_ap5_more_spellings_of_a_home_folder(text):
    assert GENERIC.hits(text.encode("utf-8")) == ["home path of someone else"]


@pytest.mark.parametrize("text", ["C:\\Users\\Public\\x", "C:\\Users\\Default\\x", "C:\\Users\\%USERNAME%\\x",
                                  HOME.replace(NAME, "$USER"), HOME.replace(NAME, "${USER}"), HOME.replace(NAME, "<user>"),
                                  "/Users/Shared/x", "C:\\Users\\user\\x", "/run/media/user/x"])
def test_ap5_built_in_folders_and_placeholders_pass(text):
    assert GENERIC.hits(text.encode()) == []


@pytest.mark.parametrize("text", ["nvme-Samsung_SSD_980_PRO_1TB_S5GXNX0T" + "123456", "scsi-0ATA_ST2000DM008" + "-2FR1_ZFL0ABCD",
                                  "scsi-SATA_WDC_WD10EZEX" + "-08W_WD-WCC6Y0ABCDEF"])
def test_ap5_disk_ids_with_serial_numbers(text):
    assert GENERIC.hits(("by-id/" + text).encode()) == ["disk id"]


def test_ap5_a_qemu_disk_id_passes():
    assert GENERIC.hits(b"by-id/scsi-0QEMU_QEMU_HARDDISK_drive-scsi0 nvme-eui is only a number") == []


def test_kernel_modules_and_a_package_are_no_disk_ids():
    assert GENERIC.hits(b"kernel/drivers/nvme/host/nvme-fabrics.ko nvme-fc.ko nvme-rdma.ko nvme-tcp.ko target/nvme-fcloop.ko "
                        b"nvme-loop.ko\nnvme-cli 0:2.16-6.fc45 x86_64\n") == []


@pytest.mark.parametrize("text", ["nvme-fc_SSD_1TB_S5GX0", "nvme-fcXYZ_1TB_S5GX0", "nvme-tcp.ko_1TB_S5GX0", "nvme-tcp.ko-S5GX0",
                                  "nvme-cli_SSD_S5GX0", "nvme-client_SSD_S5GX0", "nvme-cli.ko0 nvme-loops_S5GX0"])
def test_a_disk_whose_name_begins_like_a_module_is_found(text):
    assert GENERIC.hits(text.encode()) == ["disk id"], text


def test_homebrews_place_is_nobodys_home_but_a_longer_name_is():
    assert GENERIC.hits(b"/home/linuxbrew/.linuxbrew/bin/brew") == []
    assert GENERIC.hits(b"/home/linuxbrewer/x") == ["home path of someone else"]
    assert GENERIC.hits(b"/home/linuxbrew/.linuxbrew /home/" + NAME.encode() + b"/x") == ["home path of someone else"]


@pytest.mark.parametrize("marker", ["PRIVATE KEY", "RSA PRIVATE KEY", "EC PRIVATE KEY", "OPENSSH PRIVATE KEY",
                                    "ENCRYPTED PRIVATE KEY", "PGP PRIVATE KEY BLOCK", "PGP MESSAGE"])
def test_ap5_private_keys_and_pgp_blocks(marker):
    assert GENERIC.hits(("-----BEGIN " + marker + "-----").encode()) == ["private key or PGP block"]


def test_ap10_every_gzip_members_header_is_read(tmp_path):
    def member(fname, data, extra=b""):
        flags = 4 * bool(extra) | 8 * bool(fname)
        head = b"\x1f\x8b\x08" + bytes([flags]) + b"\0\0\0\0\0\xff"
        if extra:
            head += len(extra).to_bytes(2, "little") + extra
        if fname:
            head += fname + b"\0"
        c = zlib.compressobj(9, zlib.DEFLATED, -15)
        return head + c.compress(data) + c.flush() + struct.pack("<II", zlib.crc32(data), len(data))
    (tmp_path / "two.gz").write_bytes(member(b"", b"hi\n") + member((NAME + "-notes.txt").encode(), b"ho\n"))
    (tmp_path / "big.gz").write_bytes(member((NAME + "-notes.txt").encode(), b"hi\n", extra=b"x" * 5000))
    for f in ("two.gz", "big.gz"):
        assert kinds(ap.scan_archive(tmp_path / f, NAMES)) == ["gzip header name: listed name"], f


def test_ap11_zip_extra_fields_are_read(tmp_path):
    p = tmp_path / "a.zip"
    with zipfile.ZipFile(p, "w") as zf:
        zi = zipfile.ZipInfo("n.txt")
        name = NAME.encode()  # Info-ZIP's Unicode comment field (0x6375), which zipfile does not interpret
        zi.extra = struct.pack("<HHB", 0x6375, 5 + len(name), 1) + struct.pack("<I", 0) + name
        zf.writestr(zi, "fine")
    assert kinds(ap.scan_archive(p, NAMES)) == ["zip extra field: listed name"]

# ---- tools/redact.py -------------------------------------------------------------------------------------------------

def _redact(root, *extra):
    return subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "redact.py"), str(root), "lab-pc-name", "--user", NAME,
                           "--names-file", str(root / "no-such-names-file"), *extra], capture_output=True, text=True)


def _case_tar_uname(d):
    return make_tar(d / "c.tar.xz", [("f", b"x")], uname=NAME, gname="root")


def _case_member_name(d):
    return make_tar(d / "c.tar.gz", [(NAME + "/f", b"x")], mode="w:gz", uname="root", gname="root")


def _case_link(d):
    return make_tar(d / "c.tar.bz2", [("l", ("link", "/x/" + NAME))], mode="w:bz2", uname="root", gname="root")


def _case_content(d):
    return make_tar(d / "c.tar.xz", [("f.txt", ("hi " + NAME).encode())], uname="root", gname="root")


def _case_zip(d):
    with zipfile.ZipFile(d / "c.zip", "w") as zf:
        zf.writestr("f.txt", "hi " + NAME)
    return d / "c.zip"


def _case_gz(d):
    (d / "c.log.gz").write_bytes(gzip.compress(("hi " + NAME).encode()))
    return d / "c.log.gz"


def _case_gz_header(d):
    with open(d / "c.gz", "wb") as raw, gzip.GzipFile(filename=NAME + ".txt", mode="wb", fileobj=raw) as g:
        g.write(b"clean")
    return d / "c.gz"


CASES = [_case_tar_uname, _case_member_name, _case_link, _case_content, _case_zip, _case_gz, _case_gz_header]


@pytest.mark.parametrize("case", CASES, ids=lambda c: c.__name__)
def test_redact_reports_archive_hit_and_leaves_it(tmp_path, case):
    arch = case(tmp_path)
    before = arch.read_bytes()
    for extra in ((), ("--write",)):
        r = _redact(tmp_path, *extra)
        assert "ARCHIVE, not changed:" in r.stdout and arch.name in r.stdout
        assert "--owner=0 --group=0 --numeric-owner" in r.stdout
        assert NAME not in r.stdout.replace("\n", " ") and r.returncode == 1
        assert arch.read_bytes() == before


def test_redact_clean_archive_exit_zero_and_bomb_exit_three(tmp_path):
    make_tar(tmp_path / "c.tar.xz", [("f", b"x")], uname="root", gname="root")
    r = _redact(tmp_path)
    assert r.returncode == 0 and "1 archives looked into" in r.stdout and "ARCHIVE" not in r.stdout.replace("archives", "")
    (tmp_path / "bad.tar.xz").write_bytes((tmp_path / "c.tar.xz").read_bytes()[:-20])
    r = _redact(tmp_path)
    assert r.returncode == 3 and "ARCHIVE, not read:" in r.stdout


@pytest.mark.parametrize("form", sorted(U16_BODIES))
def test_redact_reports_a_name_in_utf16_text_and_leaves_it(tmp_path, form):
    f = tmp_path / "out.txt"
    f.write_bytes(U16_BODIES[form]("PS> whoami\r\npc\\" + NAME + "\r\n"))
    before = f.read_bytes()
    for extra in ((), ("--write",)):
        r = _redact(tmp_path, *extra)
        assert "UTF-16 TEXT, not changed: out.txt" in r.stdout and r.returncode == 1, r.stdout
        assert NAME not in r.stdout.replace("\n", " ") and f.read_bytes() == before


def test_redact_binary_file_with_a_name_exits_one(tmp_path):
    (tmp_path / "x.bin").write_bytes(b"\0\1" + NAME.encode() + b"\0")
    r = _redact(tmp_path)
    assert "BINARY, not changed: x.bin" in r.stdout and r.returncode == 1


def test_redact_utf16_without_a_name_and_ascii_text_exit_zero(tmp_path):
    (tmp_path / "out.txt").write_bytes(_u16("C:\\Users\\user\\x nothing here", "utf-16-le", bom=True))
    (tmp_path / "t.txt").write_text("hello " + NAME + "\n")
    r = _redact(tmp_path, "--write")
    assert r.returncode == 0 and "UTF-16" not in r.stdout and "1 with 1 places changed" in r.stdout, r.stdout
    assert (tmp_path / "t.txt").read_text() == "hello user\n"


# ---- the archives in the repository ----------------------------------------------------------------------------------

def _repo_archives():
    skip = {".git", "release", ".pytest_cache", "__pycache__"}
    out = []
    for d, sub, names in os.walk(ROOT):
        sub[:] = sorted(s for s in sub if s not in skip)
        for n in sorted(names):
            p = pathlib.Path(d, n)
            if p.is_file() and not p.is_symlink() and ap.kind_of_file(p):
                out.append(p.relative_to(ROOT))
    return out


REPO_ARCHIVES = _repo_archives()


def test_the_walk_finds_the_known_archives():
    names = {p.name for p in REPO_ARCHIVES}
    assert "raw-logs.tar.xz" in names and len(REPO_ARCHIVES) >= 5


@pytest.mark.parametrize("rel", REPO_ARCHIVES, ids=str)
def test_repository_archive_has_no_personal_data(rel):
    res = ap.scan_archive(ROOT / rel, GENERIC, name=str(rel))
    msg = "\n".join(f"{w}: {k}" for w, k in res.hits) + "\n" + ap.FIX_HINT
    assert not res.hits, msg
    zst_unsupported = [x for x in res.not_read if "cannot read .zst" in x[1]]
    assert not [x for x in res.not_read if x not in zst_unsupported], res.not_read


def test_ap7_redact_skips_links_and_never_writes_through_them(tmp_path):
    outside = tmp_path / "outside.txt"
    outside.write_text("hello " + NAME + "\n")
    root = tmp_path / "root"
    root.mkdir()
    (root / "to-outside.txt").symlink_to(outside)
    (root / "dangling").symlink_to(tmp_path / "no-such-file")
    os.mkfifo(root / "pipe")
    r = _redact(root, "--write")
    assert r.returncode == 0 and "Traceback" not in r.stderr, r.stderr
    assert "LINK, not followed: to-outside.txt" in r.stdout and "LINK, not followed: dangling" in r.stdout
    assert "NOT A FILE, not read: pipe" in r.stdout
    assert outside.read_text() == "hello " + NAME + "\n"


def test_ap8_redact_prints_no_name_in_a_path(tmp_path):
    d = tmp_path / ("ev-" + NAME)
    d.mkdir()
    make_tar(d / (NAME + "-logs.tar.xz"), [("f", b"x")], uname=NAME, gname="root")
    (d / (NAME + ".bin")).write_bytes(b"\0\1" + NAME.encode() + b"\0")
    (d / (NAME + "-out.txt")).write_bytes(_u16("pc\\" + NAME, "utf-16-le", bom=True))
    (d / (NAME + ".txt")).write_text(NAME + "\n")
    r = _redact(tmp_path)
    out = r.stdout.lower()
    assert NAME not in out and r.returncode == 1, r.stdout
    assert out.count("ev-user/user") >= 3, r.stdout


@pytest.mark.parametrize("data", ["bob".encode("utf-16-le") + b"\0\0\7", b"\7" + "bob".encode("utf-16-be")], ids=["le", "be"])
def test_ap9_a_three_letter_name_alone_in_utf16_is_found(data):
    # at the very start (little endian) or end (big endian), so the other byte order's pattern cannot find it one byte off
    rules = ap.Rules(names=[re.compile(b"bob", re.I)])
    assert rules.hits(ap.utf16_text(data)) == ["listed name"]


def _repo_utf16_files():
    skip = {".git", "release", ".pytest_cache", "__pycache__"}
    out = []
    for d, sub, names in os.walk(ROOT):
        sub[:] = sorted(s for s in sub if s not in skip)
        for n in sorted(names):
            p = pathlib.Path(d, n)
            if p.is_file() and not p.is_symlink() and not ap.kind_of_file(p) and b"\0" in p.read_bytes()[:1 << 20]:
                out.append(p.relative_to(ROOT))
    return out


def test_repository_utf16_strings_have_no_personal_data():
    """Event logs, UEFI variables and pictures hold UTF-16 strings (a boot entry's name, a device path). None may name a
    person's home folder or hold an e-mail, MAC address, disk id or certificate."""
    files = _repo_utf16_files()
    assert len(files) >= 100  # the event logs of tests/vectors and evidence/M6
    found = [(str(rel), k) for rel in files for k in GENERIC.hits(ap.utf16_text((ROOT / rel).read_bytes()))]
    assert not found, found
