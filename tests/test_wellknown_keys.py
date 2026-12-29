"""Well-known key list (data/wellknown-keys) and its maintenance tool (tools/wellknown_keys.py).

The expected fingerprints below are deliberately duplicated from the provenance record (evidence/keys/provenance.md):
any change to the data must be made on purpose, with new evidence, in both places.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import shutil
import struct
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import serialization

from tgos.eventlog import uefi
from tgos.policy.wellknown import DEFAULT_DIR, WellKnownKeys, spki_sha256

ROOT = Path(__file__).resolve().parents[1]
INDEX = json.loads((DEFAULT_DIR / "index.json").read_text(encoding="utf-8"))

_spec = importlib.util.spec_from_file_location("wellknown_keys_tool", ROOT / "tools" / "wellknown_keys.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

# The nine owners named in Epic's announcement (2026-10-14; unchanged when re-checked 2026-12-01, research/R1 section 4.8).
EPIC_OWNERS = {
    "Canonical Ltd. Master Certificate Authority", "Fedora Secure Boot CA", "Universal Blue", "Debian Secure Boot CA",
    "openSUSE Secure Boot CA", "SUSE Linux Enterprise Secure Boot CA", "Rocky Linux Secure Boot Root CA",
    "Microsoft UEFI CA", "AlmaLinux Secure Boot CA",
}

# id -> (owner or None, SPKI SHA-256 pin, certificate SHA-256)
EXPECTED = {
    "canonical-master-ca": ("Canonical Ltd. Master Certificate Authority",
                            "ae85a459a6090d55e292890604de2a7e7c9e5e8e08e313e1a726d170aa74b62a",
                            "ed1fe72cb9ca31c9af5b757afcd733323d675825032e6ced7fe1ae9eb767998c"),
    "fedora-secure-boot-ca-20200709": ("Fedora Secure Boot CA",
                                       "a4dd15ca4435f5d222d4e0aa149561b71aaa6ee5b09b810613914900508a176c",
                                       "a3b384810d48f1666d5df01c0684c5f5325b57ef5dee5223d9bf66aeefef332e"),
    "universal-blue-ksign-20240711": ("Universal Blue",
                                      "d4a2d02f646009ad6e2ea837db17c54f7d5923146922752380896122314459f9",
                                      "4e5c68474cb133fd8984d9599762cece9100c3e6cd8a9709aeaabd85dd9e70d1"),
    "debian-secure-boot-ca": ("Debian Secure Boot CA",
                              "767a4e815968c891a89c8b761e03fd39945c17109a419780cee63572c251a823",
                              "079646974bce09b1f04da67bd722d1fb0947ae4c4010bccdbba52d5b23cbf1a2"),
    "opensuse-secure-boot-ca": ("openSUSE Secure Boot CA",
                                "f1b76bcfe078f730afc8d874dc37fcd8fb58b31dba576a91e2bbd122a8e18368",
                                "207c5da802269733f7e69bfb38dddc35dc139747dc751dc9bb04c69d5befbb7d"),
    "suse-sle-secure-boot-ca": ("SUSE Linux Enterprise Secure Boot CA",
                                "5b464a77c657209071742b518ad46b23bcb820666a1fc523b455e8756ac0dcfb",
                                "c315e37690d6847d6603db8c6f7b4c20aae7c89af3bf5e8e41c48416ea1da5b4"),
    "rocky-secure-boot-root-ca": ("Rocky Linux Secure Boot Root CA",
                                  "e82cbfa3e0c9174e2dcc5c12ad82b85ff60d6a1693c61cbe17f7b6fc4ad2a421",
                                  "bbeba8b37ab5d2289ff1e820527c852c5e9ee713ab8d14fc899ee60dd7464227"),
    "microsoft-uefi-ca-2011": ("Microsoft UEFI CA",
                               "2c627ccbb690409550ad6e2d46a03eb10aa6d62d272a5dc3c86a8863ae19b2bb",
                               "48e99b991f57fc52f76149599bff0a58c47154229b9f8d603ac40d3500248507"),
    "microsoft-uefi-ca-2023": ("Microsoft UEFI CA",
                               "f0f6d23f74457473749a72d5aa55b9efe491dd0bc3068905b019940abe8b5cc3",
                               "f6124e34125bee3fe6d79a574eaa7b91c0e7bd9d929c1a321178efd611dad901"),
    "almalinux-secure-boot-ca": ("AlmaLinux Secure Boot CA",
                                 "2063cf7f237f20693651ff2e4f7670f6a124d49f0f7874444b33f235b1494546",
                                 "3d5c198dc5849ce40d55d6a88fcac398327d84d6aa25e0b91e89757b727e6dea"),
    "microsoft-option-rom-uefi-ca-2023": (None,
                                          "70b05022adf8de3061983894f3be9140205f84aaa49a860734337a45d9d93d4a",
                                          "e5be3e64c6e66a281457ecdece0d6d0787577aad2a3a0144262c10c14ba8d8f1"),
    # AlmaLinux shim vendor_db leaves (review policy-7): recognized with role shim-vendor-db, never counted as well-known.
    "almalinux-ev-codesign-sectigo-2022": (None,
                                           "0415f734007f78aa32ffda0676a264c9dfe1e7029ec770921dc1411e27d64f3f",
                                           "ce56973eebadbc4cee8313064d471026c636b66ea7995f26eb5b47eda8780f38"),
    "almalinux-ev-codesign-sslcom-2022": (None,
                                          "2b849573620f9204dee0c0c5b1342828f7ce9ac393f9941f9b08c5b86273128b",
                                          "819ec84d74b8a0814ec5fdf20eabf5db484e6180b229418299e21504acb003d9"),
}
SHIM_VENDOR_DB_LEAVES = {"almalinux-ev-codesign-sectigo-2022", "almalinux-ev-codesign-sslcom-2022"}

# Universal Blue certificate shipped in the pinned Bazzite image (D-002): /etc/pki/akmods/certs/akmods-ublue.der
BAZZITE_UBLUE_SPKI = "d4a2d02f646009ad6e2ea837db17c54f7d5923146922752380896122314459f9"

# Examined and deliberately excluded (evidence/keys/provenance.md): must never count as well-known.
EXCLUDED_SPKI = {
    "b64c6b5505be86fe76ac5fc8d61b14950f8baf96a2ca667bd08caec8c6440cb3",  # Fedora Secure Boot CA (2012, expired)
    "f661b5ac6f3c759633d8f098a50663ea0bc0431cdeaca03bf5fd5dafa44a30db",  # Universal Blue 'ublue akmods' (2023, replaced)
    "782c50bf4089203b6e02dbfc9c23308f4f07ecde5e58d72eed0ffde386e73b10",  # Universal Blue first akmods key (2023-03, replaced)
}


@pytest.fixture(scope="module")
def wk() -> WellKnownKeys:
    return WellKnownKeys.load()


def _pem(entry: dict) -> x509.Certificate:
    return x509.load_pem_x509_certificate((DEFAULT_DIR / entry["file"]).read_bytes())


# --- the index -----------------------------------------------------------------------------------------------------

def test_index_loads_and_has_exactly_the_expected_keys(wk):
    assert INDEX["format"] == "tgos-wellknown-keys/1"
    assert {k.id for k in wk.keys} == set(EXPECTED)


@pytest.mark.parametrize("key_id", sorted(EXPECTED))
def test_every_pin_matches_the_certificate_and_the_evidence(key_id):
    entry = next(e for e in INDEX["keys"] if e["id"] == key_id)
    cert = _pem(entry)
    owner, spki, cert_hash = EXPECTED[key_id]
    assert spki_sha256(cert) == entry["spki_sha256"] == spki
    assert hashlib.sha256(cert.public_bytes(serialization.Encoding.DER)).hexdigest() == entry["cert_sha256"] == cert_hash
    assert entry["subject"] == cert.subject.rfc4514_string()
    assert entry["owner"] == owner
    assert entry["epic_listed"] is (owner is not None)


def test_every_epic_listed_owner_is_covered():
    assert set(INDEX["epic_list"]["owners"]) == EPIC_OWNERS
    covered = {e["owner"] for e in INDEX["keys"] if e["epic_listed"]}
    assert covered == EPIC_OWNERS


def test_universal_blue_key_is_the_bazzite_image_certificate(wk):
    ub = [k for k in wk.keys if k.epic_list_entry == "Universal Blue"]
    assert [k.spki_sha256 for k in ub] == [BAZZITE_UBLUE_SPKI]
    assert wk.is_well_known(BAZZITE_UBLUE_SPKI)
    cert = _pem(next(e for e in INDEX["keys"] if e["spki_sha256"] == BAZZITE_UBLUE_SPKI))
    assert "CN=ublue kernel" in cert.subject.rfc4514_string() and "O=Universal Blue" in cert.subject.rfc4514_string()


def test_microsoft_2023_is_counted_but_flagged_pending_epic_confirmation(wk):
    e = {x["id"]: x for x in INDEX["keys"]}
    assert e["microsoft-uefi-ca-2023"]["pending_epic_confirmation"] is True
    assert "pending Epic confirmation" in e["microsoft-uefi-ca-2023"]["epic_list_entry"]
    assert wk.is_well_known(EXPECTED["microsoft-uefi-ca-2023"][1])
    assert e["microsoft-uefi-ca-2011"]["pending_epic_confirmation"] is False
    assert [x["id"] for x in INDEX["keys"] if x["pending_epic_confirmation"]] == ["microsoft-uefi-ca-2023"]


def test_option_rom_ca_is_named_but_not_counted(wk):
    spki = EXPECTED["microsoft-option-rom-uefi-ca-2023"][1]
    assert wk.match(spki).name == "Microsoft Option ROM UEFI CA 2023"
    assert not wk.is_well_known(spki)
    assert wk.is_well_known(spki, require_epic_listed=False)


def test_excluded_certificates_are_documented_and_never_well_known(wk):
    documented = {x["spki_sha256"] for x in INDEX["excluded"] if x.get("spki_sha256")}
    assert EXCLUDED_SPKI <= documented
    for spki in documented:
        assert wk.match(spki) is None and not wk.is_well_known(spki, require_epic_listed=False)
    assert all(x.get("reason") for x in INDEX["excluded"])


def test_only_cas_unless_a_leaf_is_justified():
    for e in INDEX["keys"]:
        cert = _pem(e)
        try:
            ca = cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
        except x509.ExtensionNotFound:
            ca = False
        assert e["ca"] is ca
        # Leaves: Universal Blue's self-signed MOK, and the shim vendor_db leaves that are recognized but never counted
        # (review policy-7). Each must say why it is kept.
        if not ca:
            assert e["id"] == "universal-blue-ksign-20240711" or (
                e["id"] in SHIM_VENDOR_DB_LEAVES and e["roles"] == ["shim-vendor-db"] and not e["epic_listed"])
            assert any(n.startswith("Leaf (non-CA) certificate kept on purpose") for n in e["notes"])


def test_every_key_records_provenance_and_a_second_source():
    for e in INDEX["keys"]:
        assert e["source"] and e["second_source"] and e["provenance"], e["id"]
        assert e["retrieved"] == "2026-12-02"
        assert all(u.startswith("https://") for u in e["source_urls"]), e["id"]


def test_directory_is_consistent_and_portable():
    assert not tool.verify_index(DEFAULT_DIR)
    raw = (DEFAULT_DIR / "index.json").read_bytes()
    raw.decode("ascii")  # ASCII-only JSON: identical decoding under every locale
    assert {p.name for p in DEFAULT_DIR.glob("*.pem")} == {e["file"] for e in INDEX["keys"]}


def test_loader_rejects_a_pem_that_does_not_match_its_pin(tmp_path):
    d = tmp_path / "wk"
    shutil.copytree(DEFAULT_DIR, d)
    idx = json.loads((d / "index.json").read_text())
    deb = next(e for e in idx["keys"] if e["id"] == "debian-secure-boot-ca")
    shutil.copyfile(d / "canonical-master-ca.pem", d / deb["file"])  # wrong certificate under a pinned name
    with pytest.raises(ValueError, match="does not match pinned"):
        WellKnownKeys.load(d)


@pytest.mark.parametrize("damage", ["a key twice", "cut off", "a list", "keys is none", "an entry is none", "no file", "a number as id", "no text", "a PEM file cut off", "an empty PEM file"])
def test_what_cannot_be_read_is_named_with_its_file(tmp_path, damage):
    """`tgos verifier` ends with this text, and its keeper has to find the file by it."""
    d = _scratch(tmp_path)
    bad, idx = d / "index.json", json.loads((d / "index.json").read_text())
    text = json.dumps(idx)
    if "PEM" in damage:
        bad = d / idx["keys"][2]["file"]
        bad.write_bytes(b"" if damage.startswith("an empty") else bad.read_bytes()[:200])
    elif damage in ("no file", "a number as id"):
        idx["keys"][3].update(id=7) if damage == "a number as id" else idx["keys"][3].pop("file")
        bad.write_text(json.dumps(idx))
    else:
        bad.write_bytes({"a key twice": text[:-1] + ', "keys": []}', "cut off": text[:-9], "a list": "[]", "keys is none": json.dumps({**idx, "keys": None}),
                         "an entry is none": json.dumps({**idx, "keys": [None]}), "no text": "\udcff"}[damage].encode("utf-8", "surrogateescape"))
    with pytest.raises(ValueError) as said:
        WellKnownKeys.load(d)
    assert str(bad) in str(said.value)


# --- tool: add_entry guards --------------------------------------------------------------------------------------

def _scratch(tmp_path) -> Path:
    d = tmp_path / "wk"
    shutil.copytree(DEFAULT_DIR, d)
    return d


def test_add_refuses_leaf_without_reason_unknown_owner_and_duplicate_key(tmp_path):
    d = _scratch(tmp_path)
    ub = _pem(next(e for e in INDEX["keys"] if e["id"] == "universal-blue-ksign-20240711"))
    deb = _pem(next(e for e in INDEX["keys"] if e["id"] == "debian-secure-boot-ca"))
    with pytest.raises(tool.AddError, match="not a CA"):
        tool.add_entry(d, ub, id="x-leaf", name="x", source="test", owner="Universal Blue")
    with pytest.raises(tool.AddError, match="not one of the Epic list owners"):
        tool.add_entry(d, deb, id="x-owner", name="x", source="test", owner="Some Other Distro")
    with pytest.raises(tool.AddError, match="already listed as debian-secure-boot-ca"):
        tool.add_entry(d, deb, id="x-dup", name="x", source="test", owner="Debian Secure Boot CA")
    with pytest.raises(tool.AddError, match="pending_epic_confirmation"):
        tool.add_entry(d, deb, id="debian-secure-boot-ca", name="x", source="test", epic_listed=False,
                       pending_epic_confirmation=True)
    assert json.loads((d / "index.json").read_text()) == INDEX  # nothing was written


def test_add_replaces_by_id_and_keeps_the_index_valid(tmp_path):
    d = _scratch(tmp_path)
    deb = _pem(next(e for e in INDEX["keys"] if e["id"] == "debian-secure-boot-ca"))
    e = tool.add_entry(d, deb, id="debian-secure-boot-ca", name="Debian Secure Boot CA", source="re-added in a test",
                       owner="Debian Secure Boot CA", second_source=["test"], notes=["n"])
    assert e["epic_list_entry"] == "Debian Secure Boot CA" and e["spki_sha256"] == EXPECTED["debian-secure-boot-ca"][1]
    idx = json.loads((d / "index.json").read_text())
    assert [k["id"] for k in idx["keys"]].count("debian-secure-boot-ca") == 1
    assert idx["epic_list"] == INDEX["epic_list"] and idx["excluded"] == INDEX["excluded"]
    assert not tool.verify_index(d)


def test_verify_reports_an_uncovered_owner(tmp_path):
    d = _scratch(tmp_path)
    idx = json.loads((d / "index.json").read_text())
    idx["keys"] = [k for k in idx["keys"] if k["owner"] != "Rocky Linux Secure Boot Root CA"]
    (d / "index.json").write_text(json.dumps(idx))
    assert "Epic list owner not covered: Rocky Linux Secure Boot Root CA" in tool.verify_index(d)


# --- tool: shim .vendor_cert parser ----------------------------------------------------------------------------------

def _esl(entries: list[tuple[str, bytes]], type_guid: str) -> bytes:
    """One EFI_SIGNATURE_LIST; all entries must have the same size (as in real signature databases)."""
    assert len({len(d) for _, d in entries}) == 1
    size = 16 + len(entries[0][1])
    body = b"".join(uefi.guid_bytes(owner) + d for owner, d in entries)
    return uefi.guid_bytes(type_guid) + struct.pack("<III", 28 + len(body), 0, size) + body


def _pe_with_sections(sections: list[tuple[str, bytes]]) -> bytes:
    """Minimal PE/COFF image like objcopy output: long section names live in the COFF string table ('/4')."""
    pe_off, nsec = 0x40, len(sections)
    strtab, names = b"", []
    for name, _ in sections:
        if len(name) > 8:
            names.append(f"/{4 + len(strtab)}".encode())
            strtab += name.encode() + b"\0"
        else:
            names.append(name.encode())
    strtab = struct.pack("<I", 4 + len(strtab)) + strtab
    table_off = pe_off + 24
    data_off = table_off + 40 * nsec
    blobs, headers, pos = b"", b"", data_off
    for (name, data), raw_name in zip(sections, names):
        headers += struct.pack("<8sIIII", raw_name.ljust(8, b"\0"), len(data), 0x1000 + pos, len(data), pos) + b"\0" * 16
        blobs += data
        pos += len(data)
    symptr = pos  # string table directly after the section data (zero symbols)
    dos = b"MZ" + b"\0" * 0x3A + struct.pack("<I", pe_off)
    coff = b"PE\0\0" + struct.pack("<HHIIIHH", 0x8664, nsec, 0, symptr, 0, 0, 0x22)
    return dos + coff + headers + blobs + strtab


def _cert_table(authorized: bytes, deauthorized: bytes) -> bytes:
    return struct.pack("<IIII", len(authorized), len(deauthorized), 16, 16 + len(authorized)) + authorized + deauthorized


def _der(key_id: str) -> bytes:
    return _pem(next(e for e in INDEX["keys"] if e["id"] == key_id)).public_bytes(serialization.Encoding.DER)


def test_from_shim_reads_a_single_vendor_cert_and_a_vendor_dbx():
    dbx = _esl([(uefi.SHIM_LOCK_GUID, _der("canonical-master-ca"))], uefi.EFI_CERT_X509_GUID) + \
        _esl([(uefi.SHIM_LOCK_GUID, bytes(32)), (uefi.SHIM_LOCK_GUID, b"\1" * 32)], uefi.EFI_CERT_SHA256_GUID)
    image = _pe_with_sections([(".text", b"\x90" * 64), (".vendor_cert", _cert_table(_der("debian-secure-boot-ca"), dbx)),
                               (".sbat", b"sbat,1,SBAT Version,sbat,1,x\nshim.debian,1,Debian,shim,16.1,x\n")])
    info = tool.shim_vendor_certs(image)
    assert info["form"] == "vendor_cert"
    assert [c["der"] for c in info["certs"]] == [_der("debian-secure-boot-ca")]
    assert [c["der"] for c in info["dbx_certs"]] == [_der("canonical-master-ca")] and info["dbx_hashes"] == 2
    assert "shim.debian" in info["sbat"]


def test_from_shim_reads_a_vendor_db_like_almalinux():
    # AlmaLinux's shim carries one EFI_SIGNATURE_LIST per certificate, each with its own owner GUID
    db = _esl([("9dd8a2ac-0977-4aef-99a0-e794fd2a31fe", _der("rocky-secure-boot-root-ca"))], uefi.EFI_CERT_X509_GUID) + \
        _esl([("50413300-1ac7-49da-b755-bb0d93e634b6", _der("almalinux-secure-boot-ca"))], uefi.EFI_CERT_X509_GUID)
    info = tool.shim_vendor_certs(_pe_with_sections([(".vendor_cert", _cert_table(db, b""))]))
    assert info["form"] == "vendor_db"
    assert [c["der"] for c in info["certs"]] == [_der("rocky-secure-boot-root-ca"), _der("almalinux-secure-boot-ca")]
    assert [c["owner"] for c in info["certs"]] == ["9dd8a2ac-0977-4aef-99a0-e794fd2a31fe", "50413300-1ac7-49da-b755-bb0d93e634b6"]
    assert info["dbx_certs"] == [] and info["dbx_hashes"] == 0


def test_from_shim_rejects_non_shims_and_corrupt_tables():
    with pytest.raises(ValueError, match="not a PE image"):
        tool.shim_vendor_certs(b"\x7fELF" + b"\0" * 100)
    with pytest.raises(ValueError, match="no .vendor_cert section"):
        tool.shim_vendor_certs(_pe_with_sections([(".text", b"\x90" * 16)]))
    bad = struct.pack("<IIII", 4096, 0, 16, 16) + b"\x30\x82"
    with pytest.raises(ValueError, match="exceed"):
        tool.shim_vendor_certs(_pe_with_sections([(".vendor_cert", bad)]))
