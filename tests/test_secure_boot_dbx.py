"""dbx, the firmware's list of revoked boot programs, compared with Microsoft's own list (src/tgos/status/sbcerts.py and dbxlist.py, D-081):
shown by `tgos status`, the dashboard and the Windows pre-check, never counted. tests/fixtures/secureboot-dbx/ holds copies of two files of
microsoft/secureboot_objects at commit 81b51ff: its list (dbx_info_msft_latest.json) and its signed dbx update for 64-bit x86 PCs under the
2023 KEK (dbx_x64.efiauth2). The lab VMs' dbx (tests/vectors/*/mok/dbx) and the lab's log hold all of the list, the optional ones too."""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import platform
import struct
import sys
from pathlib import Path

import pytest

from tgos.dashboard import model as M
from tgos.eventlog import tcg, uefi
from tgos.status import dbxlist
from tgos.status import sbcerts as S

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/fixtures/secureboot-dbx/dbx_info_msft_latest.json"
DER = {c.id: (ROOT / "tests/fixtures/secureboot-certs" / f"{c.id}.der").read_bytes() for c in S.CERTS}
LAB_DBX = sorted(ROOT.glob("tests/vectors/*/mok/dbx"))
X509 = uefi.guid_bytes(uefi.EFI_CERT_X509_GUID)
SHA256 = uefi.guid_bytes(uefi.EFI_CERT_SHA256_GUID)
MS = uefi.guid_bytes(uefi.MICROSOFT_OWNER_GUID)
OEM = uefi.guid_bytes("11111111-2222-3333-4444-555555555555")
ALL = [h for d in sorted(dbxlist.X64) for h in dbxlist.X64[d]]
OPTIONAL = [h for d in sorted(dbxlist.X64_OPTIONAL) for h in dbxlist.X64_OPTIONAL[d]]
LINE_ALL = "dbx: all 291 of Microsoft's revocations for 64-bit x86 PCs (its list as of 2026-12-01)"
ALL_DB = ("windows-2011", "windows-2023", "uefi-2011", "uefi-2023", "option-rom-2023")


@pytest.fixture(autouse=True)
def _x86_64(monkeypatch):
    monkeypatch.setattr(platform, "machine", lambda: "x86_64")


def hashes(*digests, owner: bytes = MS, size: int = 48) -> bytes:
    """One EFI_CERT_SHA256 list; `digests` as hex or bytes; `size` the SignatureSize (48 for a SHA-256)."""
    body = b"".join(owner + (bytes.fromhex(d) if isinstance(d, str) else d).ljust(size - 16, b"\0") for d in digests)
    return SHA256 + struct.pack("<III", 28 + len(body), 0, size) + body if digests else b""


def certs(*items) -> bytes:
    out = b""
    for item in items:
        data = DER[item] if isinstance(item, str) else item
        out += X509 + struct.pack("<III", 28 + 16 + len(data), 0, 16 + len(data)) + MS + data
    return out


def esl_db(*ids) -> bytes:
    return certs(*ids)


def pc(dbx, db=ALL_DB, kek=("kek-2011", "kek-2023"), sb="on", virt="none", machine="x86_64") -> S.SecureBootCerts:
    return S.describe({"PK": certs(b"\x30\x03\x02\x01\x01"), "KEK": certs(*kek), "db": esl_db(*db), "dbx": dbx}, sb, virt, machine=machine)


def ids(info) -> list[str]:
    return [n.id for n in info.notes]


def without(*dates) -> list[str]:
    return [h for d in sorted(dbxlist.X64) if d not in dates for h in dbxlist.X64[d]]


# =============================================================================================================================================
# Microsoft's list
# =============================================================================================================================================
def test_the_module_is_microsofts_list_and_the_generator_makes_it():
    spec = importlib.util.spec_from_file_location("gen_dbx_list", ROOT / "tools/gen-dbx-list.py")
    gen = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gen)
    raw = FIXTURE.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == gen.JSON_SHA256
    assert gen.render(raw) == (ROOT / "src/tgos/status/dbxlist.py").read_text(encoding="utf-8")
    with pytest.raises(SystemExit):
        gen.render(raw + b" ")                                  # another list needs a new commit and hash in the generator, on purpose
    entries = json.loads(raw)["images"]["x64"]
    assert {e["authenticodeHash"].lower(): e["dateOfAddition"] for e in entries} == S.DBX_X64 | S.DBX_OPTIONAL
    assert {e["authenticodeHash"].lower() for e in entries if e.get("isOptional") == "true"} == set(S.DBX_OPTIONAL)
    assert gen.COMMIT in dbxlist.SOURCE and dbxlist.LIST_DATE == gen.COMMIT_DATE
    changed = json.loads(raw)
    changed["images"]["x64"][0]["isOptional"] = "false"                     # an unknown value of the flag stops the generator
    gen.JSON_SHA256 = hashlib.sha256(json.dumps(changed).encode()).hexdigest()
    with pytest.raises(SystemExit, match="unexpected entry"):
        gen.render(json.dumps(changed).encode())


def _auth2_payload(raw: bytes) -> bytes:
    """The EFI_SIGNATURE_LISTs of an EFI_VARIABLE_AUTHENTICATION_2 file: after its EFI_TIME and its WIN_CERTIFICATE (dwLength)."""
    return raw[16 + struct.unpack_from("<I", raw, 16)[0]:]


def test_microsofts_signed_update_carries_exactly_the_ones_that_are_not_optional():
    raw = (ROOT / "tests/fixtures/secureboot-dbx/dbx_x64.efiauth2").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == "524c796ade42db0048b656f6cf3863832174ae7f58cad6986d1ccae1e3d3ecd1"
    lists = uefi.parse_signature_lists(_auth2_payload(raw))
    assert {e.data.hex() for sl in lists for e in sl.entries if sl.type == "sha256"} == set(S.DBX_X64)
    i = pc(_auth2_payload(raw))                     # a PC with Microsoft's standard update and nothing else: no warning
    assert i.dbx_missing == {} and i.dbx_optional == 0 and ids(i) == [] and S.store_lines(i)[2] == LINE_ALL


def test_the_module_is_sorted_unique_and_complete():
    assert S.DBX_KNOWN == len(ALL) == len(set(ALL)) == 291 and S.DBX_OPTIONAL_KNOWN == len(OPTIONAL) == len(set(OPTIONAL)) == 154
    assert not set(ALL) & set(OPTIONAL)
    for table in (dbxlist.X64, dbxlist.X64_OPTIONAL):
        assert list(table) == sorted(table)
        for d, hs in table.items():
            assert list(hs) == sorted(hs) and all(len(h) == 64 and h == h.lower() and bytes.fromhex(h) for h in hs)
    assert {d: len(h) for d, h in dbxlist.X64.items()} == {
        "2018-04-01": 27, "2018-06-01": 6, "2020-07-01": 148, "2021-04-01": 31, "2022-08-01": 7, "2023-03-01": 2,
        "2024-03-01": 40, "2024-11-01": 1, "2025-05-07": 14, "2025-09-02": 1, "2026-04-02": 1, "2026-04-09": 11, "2026-07-07": 2}
    assert {d: len(h) for d, h in dbxlist.X64_OPTIONAL.items()} == {"2020-07-01": 3, "2023-05-01": 151}


def test_microsofts_revoked_certificate_is_the_windows_pca_2011_of_the_table():
    """The list's one revoked certificate, by its SHA-1 thumbprint, is the file that sbcerts knows as windows-2011."""
    listed = json.loads(FIXTURE.read_bytes())["certificates"]
    assert [c["thumbprint"] for c in listed] == [hashlib.sha1(DER["windows-2011"]).hexdigest()]


def test_no_shim_that_tgos_allows_is_on_microsofts_list():
    """data/reference/shim-allowlist.json: the shims and MokManagers that the verifier knows. None of them is revoked by Microsoft's list;
    a new list that revokes one fails here, so that the allowlist is looked at."""
    doc = json.loads((ROOT / "data/reference/shim-allowlist.json").read_text())
    digests = [e["authenticode_sha256"].lower() for e in doc["entries"]]
    digests += [m["authenticode_sha256"].lower() for e in doc["entries"] for m in e.get("mokmanager", [])]
    assert len(digests) >= 10 and not set(digests) & set(S.DBX_X64)


# =============================================================================================================================================
# what dbx says
# =============================================================================================================================================
@pytest.mark.parametrize("path", LAB_DBX, ids=lambda p: p.parent.parent.name)
def test_the_lab_vms_dbx_holds_all_of_microsofts_list(path):
    raw = path.read_bytes()
    assert S.read_dbx(raw) == ({}, 154, [], 0, "")
    i = pc(raw)
    assert i.dbx_checked and i.dbx_missing == {} and i.dbx_known == 291 and i.dbx_list_date == dbxlist.LIST_DATE and ids(i) == []
    assert i.dbx_optional == i.dbx_optional_known == 154
    assert S.store_lines(i)[2] == LINE_ALL + "; all of its 154 optional ones"
    assert i.text == "the firmware holds Microsoft's 2023 certificates" and i.status == "info"


def test_eight_lab_dbx_files():
    """fc45-generic, -mokmanager, -mokpolicy, -uki, tgos-dev-general, -protected (0.1.1) and tgos-0.1.8-general, -protected."""
    assert len(LAB_DBX) == 8


def test_the_newest_revocations_missing():
    i = pc(hashes(*without("2026-07-07")))
    assert i.dbx_missing == {"2026-07-07": 2} and ids(i) == ["DBX-OLD"] and i.status == "warn"
    assert i.text == "the firmware holds Microsoft's 2023 certificates; its dbx lacks 2 of Microsoft's 291 revocations"
    line = S.store_lines(i)[2]
    assert line == ("dbx: 289 of Microsoft's 291 revocations for 64-bit x86 PCs (its list as of 2026-12-01); missing: 2 added 2026-07-07")
    n = i.notes[0]
    assert "lacks 2 of the 291 revocations that Microsoft's signed dbx updates for 64-bit x86 PCs carry (its list as of 2026-12-01)" in n.text
    assert "Microsoft added them on 2026-07-07." in n.text and "fwupdmgr update" in n.text and n.text.endswith(S.BITLOCKER_NOTE)
    assert n.sources == [dbxlist.SOURCE, S.FWUPD_DB]


def test_revocations_of_three_and_of_four_dates_missing():
    i = pc(hashes(*without("2018-04-01", "2024-11-01", "2026-04-09")))
    assert i.dbx_missing == {"2018-04-01": 27, "2024-11-01": 1, "2026-04-09": 11}
    assert S.store_lines(i)[2].endswith("; missing: 27 added 2018-04-01, 1 added 2024-11-01, 11 added 2026-04-09")
    assert "Microsoft added the oldest of them on 2018-04-01, the newest on 2026-04-09." in i.notes[0].text
    i = pc(hashes(*without("2018-04-01", "2020-07-01", "2024-11-01", "2026-04-09")))
    assert S.store_lines(i)[2] == ("dbx: 104 of Microsoft's 291 revocations for 64-bit x86 PCs (its list as of 2026-12-01); missing: 187 added "
                                   "between 2018-04-01 and 2026-04-09")


def test_the_optional_ones_are_counted_apart_and_never_warned_about():
    i = pc(hashes(*ALL, *OPTIONAL[:10]))
    assert i.dbx_missing == {} and i.dbx_optional == 10 and ids(i) == [] and i.status == "info"
    assert S.store_lines(i)[2] == LINE_ALL + "; 10 of its 154 optional ones" and i.dbx_other == 0
    i = pc(hashes(*OPTIONAL))                                   # only the optional ones: the ones Microsoft's updates carry are missing
    assert sum(i.dbx_missing.values()) == 291 and i.dbx_optional == 154 and ids(i) == ["DBX-OLD"]
    assert "holds none of the 291" in i.notes[0].text and "is empty" not in i.notes[0].text + i.text


def test_one_hash_missing_in_an_old_batch_counts():
    """Not "the newest date present": a single gap anywhere is missing."""
    hs = ALL[:]
    hs.remove(dbxlist.X64["2020-07-01"][5])
    assert pc(hashes(*hs)).dbx_missing == {"2020-07-01": 1}


@pytest.mark.parametrize("value", [None, b"", bytearray()])
def test_an_empty_or_missing_dbx(value):
    i = pc(value)
    assert sum(i.dbx_missing.values()) == 291 and ids(i) == ["DBX-OLD"]
    assert S.store_lines(i)[2] == "dbx: empty"
    assert i.text.endswith("; its dbx (the list of revoked boot programs) is empty")
    assert "is empty, so it refuses none of the 291 revocations" in i.notes[0].text and "Microsoft added" not in i.notes[0].text


def test_a_dbx_with_only_other_entries():
    i = pc(hashes(bytes(32), b"\x01" * 32, b"\x02" * 32, owner=OEM))
    assert i.dbx_other == 3 and S.store_lines(i)[2] == (
        "dbx: none of Microsoft's 291 revocations for 64-bit x86 PCs (its list as of 2026-12-01); 3 other entries")
    assert i.text.endswith("; its dbx lacks 291 of Microsoft's 291 revocations")
    assert "holds none of the 291 revocations" in i.notes[0].text and "empty" not in i.notes[0].text
    i = pc(certs("windows-2011"))
    assert "holds none of the 291" in next(n for n in i.notes if n.id == "DBX-OLD").text and "empty" not in i.text


def test_owner_duplicates_and_list_types():
    """A hash counts whoever its owner is; a second copy is not another entry; a hash in an x509 list or in a list of another
    SignatureSize is not a revocation of Microsoft's list."""
    i = pc(hashes(*ALL[:100], owner=OEM) + hashes(*ALL[100:]) + hashes(*ALL[:3]) + hashes(b"\x05" * 32))
    assert i.dbx_missing == {} and i.dbx_other == 1
    assert S.store_lines(i)[2] == LINE_ALL + "; 1 other entry"
    i = pc(hashes(*ALL[1:]) + certs(bytes.fromhex(ALL[0])))
    assert i.dbx_missing and i.dbx_other == 1
    i = pc(hashes(*ALL[1:]) + hashes(ALL[0], size=64))
    assert sum(i.dbx_missing.values()) == 1 and i.dbx_other == 1


def test_a_dbx_larger_than_the_limit_for_attesters_is_read():
    """dbx is bounded by the variable's size (MAX_VARIABLE), not by the 4096 entries that the parser allows an attester's lists."""
    extra = [hashlib.sha256(str(n).encode()).digest() for n in range(5000)]
    raw = hashes(*ALL, *extra)
    assert len(raw) <= S.MAX_VARIABLE
    i = pc(raw)
    assert i.dbx_error == "" and i.dbx_missing == {} and i.dbx_other == 5000


@pytest.mark.parametrize("value, error", [
    ("not in the measurement log of this start", "not in the measurement log of this start"),
    ("", "not read"),
    (b"\x01\x02", "its signature lists cannot be read"),
    (5, "an unexpected value (int)"),
    ([b"x"], "an unexpected value (list)"),
])
def test_a_dbx_that_cannot_be_read(value, error):
    i = pc(value)
    assert i.dbx_checked and i.dbx_error.startswith(error) and i.dbx_known == 0 and i.dbx_list_date == "" and ids(i) == []
    assert S.store_lines(i)[2].startswith(f"dbx: not read: {error}") and i.text == "the firmware holds Microsoft's 2023 certificates"


@pytest.mark.parametrize("machine, ok", [("x86_64", True), ("AMD64", True), ("x64", True), ("aarch64", False), ("ARM64", False),
                                         ("i686", False), ("ia32", False), ("x86", False), ("", False), (None, False), (7, False),
                                         ("i686\n" * 20, False)])
def test_only_on_64_bit_x86(machine, ok):
    i = pc(hashes(*without("2026-07-07")), machine=machine)
    assert (ids(i) == ["DBX-OLD"]) is ok and bool(i.dbx_error) is not ok
    if not ok:
        assert i.dbx_error.startswith("not compared: TGOS has Microsoft's list only for 64-bit x86 firmware (this one: ")
        assert "\n" not in i.dbx_error and len(i.dbx_error) < 120 and S.store_lines(i)[2] == "dbx: " + i.dbx_error


def test_without_a_dbx_key_nothing_about_dbx():
    """Callers that give KEK and db only (and SecureBootCerts of older tgos) show no dbx line and no dbx note."""
    i = S.describe({"PK": certs(b"\x30\x03\x02\x01\x01"), "KEK": certs("kek-2023"), "db": certs(*ALL_DB)}, "on")
    assert not i.dbx_checked and len(S.store_lines(i)) == 2 and not any(n.id.startswith("DBX") for n in i.notes)


# =============================================================================================================================================
# certificates in dbx
# =============================================================================================================================================
@pytest.mark.parametrize("ca", ["uefi-2011", "uefi-2023"])
def test_a_revoked_uefi_ca_stops_tgoss_shim(ca):
    i = pc(hashes(*ALL) + certs(ca))
    assert i.dbx_revoked == [ca] and ids(i) == ["DBX-UEFI-CA"] and i.status == "warn" and i.dbx_other == 0
    name = S.BY_ID[ca].name
    assert i.text == f"the firmware holds Microsoft's 2023 certificates; its dbx revokes {name}"
    assert S.store_lines(i)[2] == f"{LINE_ALL}; revokes {name}"
    n = i.notes[0]
    assert "refuses it while Secure Boot is on (read in the source; TGOS has not tried it)" in n.text and S.EDK2_DBX in n.sources
    assert "Microsoft's own list revokes neither." in n.text
    assert "Windows may then not start" in n.text and "firmware setup" in n.text and n.text.endswith(S.BITLOCKER_NOTE)


def test_the_edk2_source_is_pinned():
    assert "/blob/873230250d05237f97054ceed30b45845c8eef0f/SecurityPkg/Library/DxeImageVerificationLib/" in S.EDK2_DBX


def _pca(i):
    return next(n for n in i.notes if n.id == "DBX-PCA-2011")


def test_the_windows_pca_2011_revoked_as_microsoft_does():
    i = pc(hashes(*ALL, *OPTIONAL) + certs("windows-2011"))
    assert ids(i) == ["DBX-PCA-2011"] and i.notes[0].level == "info" and i.status == "info"
    assert "TGOS is not affected" in i.notes[0].text and "The firmware's db holds Windows UEFI CA 2023" in i.notes[0].text
    i = pc(hashes(*ALL) + certs("windows-2011"), db=("windows-2011", "uefi-2011", "uefi-2023", "option-rom-2023"))
    assert _pca(i).level == "warn" and "Windows' boot manager is likely refused here as well" in _pca(i).text
    for db in ((), "db: not in the measurement log of this start"):    # db empty or unread: nothing known of it, so no claim either way
        stores = {"PK": certs(b"\x30\x03\x02\x01\x01"), "KEK": certs("kek-2023"), "db": esl_db() if db == () else db,
                  "dbx": hashes(*ALL) + certs("windows-2011")}
        n = _pca(S.describe(stores, "on"))
        assert n.level == "info" and "Windows then needs a boot manager signed under Windows UEFI CA 2023, in db." in n.text
        assert "holds" not in n.text and "lacks" not in n.text


def test_another_revoked_certificate_of_microsofts():
    i = pc(hashes(*ALL) + certs("option-rom-2023", "kek-2023"))
    assert i.dbx_revoked == ["kek-2023", "option-rom-2023"] and ids(i) == ["DBX-REVOKED"] and i.notes[0].level == "info"
    assert "Microsoft Corporation KEK 2K CA 2023, Microsoft Option ROM UEFI CA 2023" in i.notes[0].text
    assert "refuses what carries a signature under it" in i.notes[0].text


def test_padded_certificate_in_dbx_is_still_microsofts():
    i = pc(hashes(*ALL) + certs(DER["uefi-2011"] + bytes(7)))
    assert i.dbx_revoked == ["uefi-2011"]


# =============================================================================================================================================
# with the other states
# =============================================================================================================================================
def test_inside_a_virtual_machine_the_line_without_notes():
    i = pc(None, virt="kvm")
    assert ids(i) == [] and S.store_lines(i)[2] == "dbx: empty" and "inside a virtual machine" in i.text


def test_setup_mode_without_keys_says_nothing_of_dbx():
    i = S.describe({"PK": None, "KEK": None, "db": None, "dbx": None}, "off", "none", True)
    assert ids(i) == ["NO-KEYS"] and i.text == "the firmware has no Secure Boot keys (setup mode)"


def test_secure_boot_off_adds_its_note_after_dbx():
    i = pc(hashes(*without("2026-07-07")), sb="off")
    assert ids(i) == ["DBX-OLD", "SECURE-BOOT-OFF"]
    assert i.text.endswith("; its dbx lacks 2 of Microsoft's 291 revocations (Secure Boot is off)")


def test_notes_come_after_the_certificate_notes():
    i = pc(None, db=("windows-2011", "uefi-2011"), kek=("kek-2011",))
    assert ids(i) == ["UEFI-CA-2023", "WINDOWS-CA-2023", "OPTION-ROM-CA-2023", "KEK-2023", "DBX-OLD"]


def test_every_note_fits_the_dashboards_800_characters():
    """The dashboard cuts a note at 800 characters: the longest wordings must keep their last sentence (the BitLocker advice)."""
    cases = [pc(None), pc(hashes(*OPTIONAL)), pc(hashes(*ALL[:10])), pc(hashes(*ALL[:-1])), pc(hashes(*without("2018-04-01", "2026-07-07"))),
             pc(certs("uefi-2011", "uefi-2023", "windows-2011", "kek-2011", "kek-2023", "option-rom-2023", "windows-2023"), sb="off"),
             pc(certs("windows-2011"), db=("uefi-2011",))]
    longest = max(len(n.text) for i in cases for n in i.notes)
    assert 600 < longest <= 760


def test_describe_never_raises_on_odd_dbx_values():
    for value in (object(), 1.5, {"a": 1}, "\x00", b"\x00" * 28, b"\xff" * 100):
        i = pc(value)
        assert i.read and i.dbx_checked and (i.dbx_error or i.dbx_missing)


# =============================================================================================================================================
# reading it on Linux
# =============================================================================================================================================
def efivars(tmp_path, **variables) -> str:
    root = tmp_path / "efivars"
    root.mkdir()
    for name, data in variables.items():
        guid = uefi.EFI_IMAGE_SECURITY_DATABASE if name in ("db", "dbx") else uefi.EFI_GLOBAL_VARIABLE
        (root / f"{name}-{guid}").write_bytes(b"\x27\x00\x00\x00" + data)
    return str(root)


def test_read_linux_reads_dbx(tmp_path):
    root = efivars(tmp_path, PK=certs(b"\x30\x03\x02\x01\x01"), KEK=certs("kek-2023"), db=certs(*ALL_DB), SecureBoot=b"\x01",
                   dbx=LAB_DBX[0].read_bytes())
    i = S.read_linux("none", root)
    assert i.dbx_checked and i.dbx_missing == {} and ids(i) == []
    i = S.read_linux("none", root, machine="aarch64")
    assert i.dbx_error.startswith("not compared: TGOS has Microsoft's list only for 64-bit x86 firmware")


def test_read_linux_on_32_bit_firmware(tmp_path):
    """A 64-bit kernel on 32-bit UEFI: the firmware's dbx holds the revocations for 32-bit PCs, so it is not compared with the x64 list."""
    root = efivars(tmp_path, PK=certs(b"\x30\x03\x02\x01\x01"), KEK=certs("kek-2023"), db=certs(*ALL_DB), SecureBoot=b"\x01")
    (tmp_path / "fw_platform_size").write_text("32\n")
    assert S.read_linux("none", root).dbx_error.endswith("(this one: ia32)")
    (tmp_path / "fw_platform_size").write_text("64\n")
    assert S.read_linux("none", root).dbx_error == ""


def test_read_linux_without_a_dbx_variable(tmp_path):
    root = efivars(tmp_path, PK=certs(b"\x30\x03\x02\x01\x01"), KEK=certs("kek-2023"), db=certs(*ALL_DB), SecureBoot=b"\x01")
    i = S.read_linux("none", root)
    assert i.dbx_checked and sum(i.dbx_missing.values()) == 291 and ids(i) == ["DBX-OLD"]


# =============================================================================================================================================
# tgos status, the dashboard, the Windows pre-check
# =============================================================================================================================================
def _status(i: S.SecureBootCerts) -> dict:
    return {"secure_boot_certs": json.loads(json.dumps(i.to_dict()))}


def test_the_json_and_the_dashboard_line():
    i = pc(hashes(*without("2026-04-09", "2026-07-07")) + certs("windows-2011") + hashes(b"\x09" * 32))
    block = _status(i)["secure_boot_certs"]
    assert block["dbx_missing"] == {"2026-04-09": 11, "2026-07-07": 2} and block["dbx_revoked"] == ["windows-2011"]
    assert block["dbx_known"] == 291 and block["dbx_list_date"] == "2026-12-01" and block["dbx_other"] == 1
    assert block["dbx_optional"] == 0 and block["dbx_optional_known"] == 154
    v = M.build_secure_boot_certs(_status(i))
    assert v.lines == S.store_lines(i) and v.lines[2].startswith("dbx: 278 of Microsoft's 291") and v.status == "warn"
    i = pc(hashes(*ALL, *OPTIONAL[:7]))
    assert M.build_secure_boot_certs(_status(i)).lines == S.store_lines(i)
    assert [n["id"] for n in v.notes] == ["DBX-PCA-2011", "DBX-OLD"] and "dbx" in v.note


@pytest.mark.parametrize("change", [
    {"dbx_missing": {"2026-07-08": 1}}, {"dbx_missing": {"2026-07-07": 3}}, {"dbx_missing": {"2026-07-07": 0}},
    {"dbx_missing": {"2026-07-07": -1}}, {"dbx_missing": {"2026-07-07": True}}, {"dbx_missing": {"2026-07-07": 1.0}},
    {"dbx_missing": {"2023-05-01": 1}}, {"dbx_missing": ["2026-07-07"]}, {"dbx_missing": None},
    {"dbx_optional": 155}, {"dbx_optional": -1}, {"dbx_optional": True}, {"dbx_optional": None},
])
def test_the_dashboard_refuses_odd_counts(change):
    block = _status(pc(hashes(*ALL)))["secure_boot_certs"] | change
    v = M.build_secure_boot_certs({"secure_boot_certs": block})
    assert v.lines[2] == "dbx: not shown: the status has odd counts of revocations"


@pytest.mark.parametrize("change", [{"dbx_list_date": "2027-01-01"}, {"dbx_known": 292}, {"dbx_list_date": None}, {"dbx_known": "291"}])
def test_the_dashboard_refuses_a_status_of_another_list(change):
    block = _status(pc(hashes(*ALL)))["secure_boot_certs"] | change
    assert M.build_secure_boot_certs({"secure_boot_certs": block}).lines[2] == (
        "dbx: not shown: the status was compared with another list of Microsoft's than this dashboard has")


def test_the_dashboard_checks_the_other_fields():
    block = _status(pc(hashes(*ALL)))["secure_boot_certs"]
    v = M.build_secure_boot_certs({"secure_boot_certs": block | {"dbx_revoked": ["uefi-2011", "x" * 999, 5, None], "dbx_other": -4}})
    assert v.lines[2] == LINE_ALL + "; revokes Microsoft Corporation UEFI CA 2011"
    v = M.build_secure_boot_certs({"secure_boot_certs": block | {"dbx_error": "e\x1b[31m" + "y" * 900}})
    assert v.lines[2].startswith("dbx: not read: e[31m") and len(v.lines[2]) <= 5 + 300 and "\x1b" not in v.lines[2]
    for checked in (False, None, 1, "true"):
        assert len(M.build_secure_boot_certs({"secure_boot_certs": block | {"dbx_checked": checked}}).lines) == 2


def test_tgos_status_prints_the_dbx_line(monkeypatch, capsys):
    import types
    from tgos import cli
    from tgos.policy.checks import EvalContext
    from tgos.status import boardinfo as B, collectors, tpminfo as T
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(collectors, "collect_local_measured_boot",
                        lambda *a, **k: types.SimpleNamespace(measured=None, context=EvalContext(mode="local", log_bound=False)))
    monkeypatch.setattr(cli, "_load_last_attestation", lambda: (None, ""))
    monkeypatch.setattr(T, "read_linux", lambda virt: T.TpmInfo(error="no /dev/tpmrm0"))
    monkeypatch.setattr(B, "read_linux", lambda virt: B.BoardInfo(error="no board data"))
    monkeypatch.setattr(S, "read_linux", lambda virt: pc(hashes(*without("2026-07-07"))))
    rc = cli.main(["status"])
    out = capsys.readouterr().out
    assert "  dbx: 289 of Microsoft's 291 revocations for 64-bit x86 PCs (its list as of 2026-12-01); missing: 2 added 2026-07-07" in out
    assert "  [WARN] The firmware's dbx" in out
    cli.main(["status", "--json"])
    assert json.loads(capsys.readouterr().out)["secure_boot_certs"]["dbx_missing"] == {"2026-07-07": 2}
    monkeypatch.setattr(S, "read_linux", lambda virt: pc(hashes(*ALL)))
    assert cli.main(["status"]) == rc                                    # shown only: the exit code does not change
    capsys.readouterr()


def _precheck():
    sys.path.insert(0, str(ROOT / "tests"))
    from test_check_windows_pc import facts, pc as check
    return facts, check


def _with_dbx(dbx: bytes):
    from test_check_windows_pc import events, facts, with_data
    evs = []
    for e in events():
        if e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG:
            chars = struct.unpack_from("<Q", e.data, 16)[0]
            if e.data[32:32 + 2 * chars].decode("utf-16-le") == "dbx":
                e = with_data(e, e.data[:16] + struct.pack("<QQ", chars, len(dbx)) + e.data[32:32 + 2 * chars] + dbx)
        evs.append(e)
    return facts(evs)


def test_the_windows_precheck_reads_dbx_from_the_log():
    facts, check = _precheck()
    lab = [t for k, w, t in check.assess(facts()) if w == "Secure Boot certificates"]
    assert lab[3] == LINE_ALL + "; all of its 154 optional ones" and check.closing(facts()) == []
    old = _with_dbx(hashes(*without("2026-07-07")))
    lines = [(k, t) for k, w, t in check.assess(old) if w == "Secure Boot certificates"]
    assert all(k == check.INFO for k, _ in lines)
    assert lines[3][1].endswith("missing: 2 added 2026-07-07") and lines[4][1].startswith("The firmware's dbx, the list of boot programs")
    fixes = lambda f: [x for x in check.assess(f) if x[0] == check.FIX]  # noqa: E731
    assert fixes(old) == fixes(facts()) == []                                   # never a FIX: the exit status stays
    assert [s for s in check.closing(old) if "dbx" in s] == [next(s for s in check.closing(old) if "lacks some of Microsoft's revocations" in s)]


def test_the_windows_precheck_closing_for_a_revoked_uefi_ca():
    facts, check = _precheck()
    f = _with_dbx(hashes(*ALL) + certs("uefi-2011"))
    check.assess(f)
    closing = check.closing(f)
    assert len([s for s in closing if "dbx" in s]) == 1 and "this firmware likely refuses TGOS while Secure Boot is on" in closing[0]
    f = _with_dbx(hashes(*without("2026-07-07")) + certs("uefi-2023"))
    check.assess(f)
    assert len([s for s in check.closing(f) if "dbx" in s]) == 1                # the revoked CA is said; the missing ones are in the INFO lines


def test_the_windows_precheck_on_arm_and_without_dbx_in_the_log():
    facts, check = _precheck()
    arm = facts(machine="ARM64")
    lines = [t for k, w, t in check.assess(arm) if w == "Secure Boot certificates"]
    assert lines[3] == "dbx: not compared: TGOS has Microsoft's list only for 64-bit x86 firmware (this one: ARM64)" and check.closing(arm) == []
    from test_check_windows_pc import events
    evs = [e for e in events() if not (e.pcr == 7 and e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and b"d\x00b\x00x\x00" in e.data[32:40])]
    f = facts(evs)
    lines = [t for k, w, t in check.assess(f) if w == "Secure Boot certificates"]
    assert "dbx: not read: not in the measurement log of this start" in lines
