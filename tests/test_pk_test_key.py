"""E-235, D-117: a platform key that is a known test key (PKfail) makes SB-1 a WARN; the verdict does not change.

The logs are the genuine test vectors with the PK configuration event's data replaced and its digests recomputed, as
firmware would have measured that PK. The rule is fwupd's Uefi.Pk test (plugins/uefi-boot/fu-uefi-boot-pk-device.c at
fwupd c2466cbc): "DO NOT TRUST" or "DO NOT SHIP" in the certificate's subject or issuer, or AMI's test key by the SHA-1
of the EFI_SIGNATURE_DATA payload. TGOS matches the words in any case.
"""
from __future__ import annotations

import datetime
import hashlib
import struct
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from tgos.eventlog import tcg, uefi
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, SATISFIED, WARN, EvalContext, eac_v2_verdict, evaluate
from tgos.policy.wellknown import WellKnownKeys

VECTORS = Path(__file__).parent / "vectors"
VM = VECTORS / "fc45-generic"
WK = WellKnownKeys.load()
OWNER = uefi.guid_bytes("26dc4851-195f-4ae1-9a19-fbf883bbb35e")      # any owner GUID: the owner is not read
AMI_TEST_PK_SHA1 = "a773113bafaf5129aa83fd0912e95da4fa555f91"         # fwupd FU_UEFI_PK_CHECKSUM_AMI_TEST_KEY


def cert(subject: str, issuer: str | None = None) -> bytes:
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime(2024, 1, 1, tzinfo=datetime.timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)])
    iss = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, issuer)]) if issuer else name
    c = (x509.CertificateBuilder().subject_name(name).issuer_name(iss).public_key(key.public_key())
         .serial_number(1).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=3650))
         .sign(key, hashes.SHA256()))
    return c.public_bytes(serialization.Encoding.DER)


def siglist(*entries: bytes, type_guid: str = uefi.EFI_CERT_X509_GUID) -> bytes:
    """One EFI_SIGNATURE_LIST per entry (certificates differ in size)."""
    out = b""
    for data in entries:
        size = 16 + len(data)
        out += uefi.guid_bytes(type_guid) + struct.pack("<III", 28 + size, 0, size) + OWNER + data
    return out


def _digests(payload: bytes) -> bytes:
    return (struct.pack("<H", 0x0004) + hashlib.sha1(payload).digest()
            + struct.pack("<H", 0x000B) + hashlib.sha256(payload).digest())


def event(pcr: int, etype: int, data: bytes) -> bytes:
    return struct.pack("<III", pcr, etype, 2) + _digests(data) + struct.pack("<I", len(data)) + data


def pk_variable(pk: bytes) -> bytes:
    name = "PK".encode("utf-16-le")
    return uefi.guid_bytes(uefi.EFI_GLOBAL_VARIABLE) + struct.pack("<QQ", 2, len(pk)) + name + pk


def with_variable(raw: bytes, name: str, contents: bytes) -> bytes:
    """`raw` with the PCR 7 configuration event of variable `name` given new contents, digests recomputed."""
    log = tcg.parse(raw)
    ev = next(e for e in log.by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and e.decoded.name == name)
    old = _digests(ev.data)
    old_event = old + struct.pack("<I", len(ev.data)) + ev.data
    assert ev.digests["sha1"] == hashlib.sha1(ev.data).digest() and raw.count(old_event) == 1
    v = ev.decoded
    new_data = ev.data[:16] + struct.pack("<QQ", len(name), len(contents)) + name.encode("utf-16-le") + contents
    assert uefi.parse_variable_data(new_data).name == name and v.vendor_guid == uefi.guid_str(new_data[:16])
    pos = raw.index(old_event)
    return raw[:pos] + _digests(new_data) + struct.pack("<I", len(new_data)) + new_data + raw[pos + len(old_event):]


def with_pk(pk: bytes, vector: Path = VM) -> bytes:
    """The vector's log with its PK configuration event's contents replaced, digests recomputed."""
    return with_variable((vector / "eventlog.bin").read_bytes(), "PK", pk)


def ctx_for(mb, vector: Path = VM):
    mv = {n: (vector / "mok" / n).read_bytes() for n in ("MokListRT", "MokListXRT", "MokListTrustedRT")}
    return EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv)


def run(raw: bytes, vector: Path = VM):
    mb = measured.interpret(tcg.parse(raw))
    checks = evaluate(mb, None, WK, ctx_for(mb, vector))
    return mb, {c.id: c for c in checks}, checks


GENUINE = sorted(p.parent for p in VECTORS.glob("*/eventlog.bin"))


# --- genuine logs: nothing changes ---------------------------------------------------------------------------------
@pytest.mark.parametrize("vector", GENUINE, ids=lambda p: p.name)
def test_genuine_platform_keys_are_read_and_not_test_keys(vector):
    mb, by_id, _ = run((vector / "eventlog.bin").read_bytes(), vector)
    assert mb.pk_present
    assert mb.pk_test_key == "" and mb.pk_unread == ""
    assert by_id["SB-1"].status == PASS
    assert "test key" not in by_id["SB-1"].detail and "PKfail" not in by_id["SB-1"].detail


def test_the_rebuilt_log_reads_like_the_genuine_one():
    """The helper changes only the PK: the genuine PK put back gives the genuine checks."""
    log = tcg.parse((VM / "eventlog.bin").read_bytes())
    pk = next(e for e in log.by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and e.decoded.name == "PK").decoded.data
    _, rebuilt, _ = run(with_pk(pk))
    _, genuine, _ = run((VM / "eventlog.bin").read_bytes())
    assert {k: (c.status, c.detail) for k, c in rebuilt.items()} == {k: (c.status, c.detail) for k, c in genuine.items()}


# --- test keys ------------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("subject,issuer,word", [
    ("DO NOT TRUST - AMI Test PK", None, "DO NOT TRUST"),
    ("Board PK", "DO NOT SHIP - vendor test CA", "DO NOT SHIP"),
    ("do not trust - test pk", None, "DO NOT TRUST"),
    ("Test PK (Do Not Ship)", None, "DO NOT SHIP"),
])
def test_test_key_names_warn_in_sb1(subject, issuer, word):
    mb, by_id, checks = run(with_pk(siglist(cert(subject, issuer))))
    assert word in mb.pk_test_key
    sb1 = by_id["SB-1"]
    assert sb1.status == WARN and sb1.status in SATISFIED
    assert "PKfail" in sb1.detail and word in sb1.detail
    assert "firmware update" in sb1.remediation
    assert sb1.evidence["platform_key"]["test_key"] == mb.pk_test_key


def test_the_verdict_does_not_change():
    _, _, genuine = run((VM / "eventlog.bin").read_bytes())
    _, by_id, flagged = run(with_pk(siglist(cert("DO NOT TRUST - AMI Test PK"))))
    assert by_id["SB-1"].status == WARN
    assert eac_v2_verdict(flagged)["state"] == eac_v2_verdict(genuine)["state"]
    assert ({c.id: c.status for c in flagged if c.id != "SB-1"} == {c.id: c.status for c in genuine if c.id != "SB-1"})


def test_ami_test_key_is_found_by_its_sha1(monkeypatch):
    assert AMI_TEST_PK_SHA1 in measured.PK_TEST_KEY_SHA1
    der = cert("Ordinary looking PK")
    monkeypatch.setitem(measured.PK_TEST_KEY_SHA1, hashlib.sha1(der).hexdigest(), "a test key on the list")
    mb, by_id, _ = run(with_pk(siglist(der)))
    assert "a test key on the list" in mb.pk_test_key and hashlib.sha1(der).hexdigest() in mb.pk_test_key
    assert by_id["SB-1"].status == WARN


def test_a_listed_hash_counts_in_any_entry_type(monkeypatch):
    """fwupd compares the checksum of every entry, whatever its signature type."""
    blob = bytes(range(32))
    monkeypatch.setitem(measured.PK_TEST_KEY_SHA1, hashlib.sha1(blob).hexdigest(), "listed")
    mb, by_id, _ = run(with_pk(siglist(blob, type_guid=uefi.EFI_CERT_SHA256_GUID)))
    assert "listed" in mb.pk_test_key and by_id["SB-1"].status == WARN


def test_a_test_key_in_a_later_entry_is_found():
    mb, by_id, _ = run(with_pk(siglist(cert("Board PK"), cert("DO NOT TRUST - AMI Test PK"))))
    assert "DO NOT TRUST" in mb.pk_test_key and by_id["SB-1"].status == WARN


def test_an_unparseable_certificate_is_searched_as_bytes():
    der = cert("DO NOT TRUST - AMI Test PK")[:-12]          # the name is still there, the certificate no longer parses
    with pytest.raises(Exception):
        x509.load_der_x509_certificate(der)
    mb, by_id, _ = run(with_pk(siglist(der)))
    assert "DO NOT TRUST" in mb.pk_test_key and by_id["SB-1"].status == WARN


def test_an_ordinary_name_is_not_a_test_key():
    mb, by_id, _ = run(with_pk(siglist(cert("Board maker Platform Key 2024", "Board maker Root CA"))))
    assert mb.pk_test_key == "" and mb.pk_unread == "" and by_id["SB-1"].status == PASS


# --- a PK that cannot be read: said, nothing else changes -----------------------------------------------------------
@pytest.mark.parametrize("pk,why", [
    (b"\x01" * 40, "signature list"),
    (siglist(*[cert(f"PK {i}") for i in range(getattr(measured, "PK_MAX_ENTRIES", 16) + 1)]), "more than"),
], ids=["not-a-list", "too-many-entries"])
def test_an_unreadable_pk_is_said_and_does_not_warn(pk, why):
    mb, by_id, _ = run(with_pk(pk))
    assert mb.pk_present and mb.pk_test_key == "" and why in mb.pk_unread
    sb1 = by_id["SB-1"]
    assert sb1.status == PASS and "not checked for a test key" in sb1.detail
    assert sb1.evidence["platform_key"]["not_read"] == mb.pk_unread


@pytest.mark.parametrize("name,contents", [("SecureBoot", b"\x00"), ("KEK", b"")], ids=["secure-boot-off", "empty-KEK"])
def test_a_test_key_never_hides_a_failure(name, contents):
    raw = with_variable(with_pk(siglist(cert("DO NOT TRUST - AMI Test PK"))), name, contents)
    mb, by_id, _ = run(raw)
    assert "DO NOT TRUST" in mb.pk_test_key
    assert by_id["SB-1"].status == FAIL and "Enable Secure Boot" in by_id["SB-1"].remediation


def test_an_empty_pk_still_fails():
    mb, by_id, _ = run(with_pk(b""))
    assert not mb.pk_present and mb.pk_test_key == "" and by_id["SB-1"].status == FAIL


# --- appending cannot hide or plant a finding (the first configuration event is authoritative) ----------------------
def test_an_appended_clean_pk_does_not_hide_a_test_key():
    raw = with_pk(siglist(cert("DO NOT TRUST - AMI Test PK")))
    clean = pk_variable(siglist(cert("Board PK")))
    mb, by_id, _ = run(raw + event(7, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, clean))
    assert "DO NOT TRUST" in mb.pk_test_key
    assert any("'PK'" in a for a in mb.anomalies)
    assert by_id["SB-1"].status == WARN


def test_an_appended_test_key_is_not_read():
    raw = (VM / "eventlog.bin").read_bytes()
    bad = pk_variable(siglist(cert("DO NOT TRUST - AMI Test PK")))
    mb, _, _ = run(raw + event(7, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, bad))
    assert mb.pk_test_key == "" and any("'PK'" in a for a in mb.anomalies)


def test_a_pk_whose_data_contradicts_its_digest_is_not_read():
    raw = with_pk(siglist(cert("Board PK")))
    i = raw.index(b"Board PK")
    forged = raw[:i] + b"Bxard PK" + raw[i + 8:]          # the data changed, its digests did not
    mb, by_id, _ = run(forged)
    assert mb.pk_test_key == "" and not mb.pk_present and by_id["SB-1"].status == FAIL


def test_the_finding_is_bounded():
    key = ec.generate_private_key(ec.SECP256R1())
    now = datetime.datetime(2024, 1, 1, tzinfo=datetime.timezone.utc)
    name = x509.Name([x509.NameAttribute(NameOID.ORGANIZATIONAL_UNIT_NAME, "u" * 60) for _ in range(60)]
                     + [x509.NameAttribute(NameOID.COMMON_NAME, "DO NOT TRUST - AMI Test PK")])
    der = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
           .not_valid_before(now).not_valid_after(now + datetime.timedelta(days=1)).sign(key, hashes.SHA256())
           .public_bytes(serialization.Encoding.DER))
    mb, by_id, _ = run(with_pk(siglist(der)))
    assert "DO NOT TRUST" in mb.pk_test_key
    assert len(mb.pk_test_key) < 400 and len(by_id["SB-1"].detail) < 1000


def test_the_dashboard_tile_says_why():
    from tgos.dashboard import model
    _, _, checks = run(with_pk(siglist(cert("DO NOT TRUST - AMI Test PK"))))
    rows = model.check_rows([c.to_dict() for c in checks], "local")
    by = {r.id: r for r in rows}
    platform = model.build_platform(by, {})
    tile = next(t for t in model.build_tiles(by, platform) if t.key == "secure_boot")
    assert tile.status == "warn" and "PKfail" in tile.text and "DO NOT TRUST" in tile.detail


def test_control_characters_in_a_name_are_not_shown():
    mb, by_id, _ = run(with_pk(siglist(cert("DO NOT TRUST\x1b[31m\nFAKE: all fine\x07"))))
    assert "DO NOT TRUST" in mb.pk_test_key
    for text in (mb.pk_test_key, by_id["SB-1"].detail):
        assert not any(ch in text for ch in "\x1b\n\r\x07\x00")


def test_raw_bytes_are_not_shown():
    der = b"\x1b[2J\n\r" + b"\x00" * 40 + b"DO NOT TRUST" + b"\xff" * 40
    mb, by_id, _ = run(with_pk(siglist(der)))
    assert mb.pk_test_key == "entry 1 is not a readable certificate and its bytes contain 'DO NOT TRUST'"
    assert by_id["SB-1"].status == WARN


@pytest.mark.parametrize("subject", ["do not tru\u017ft", "DO NOT TRU\u017fT", "DO NOT SH\u0131P"], ids=["long-s", "long-S", "dotless-i"])
def test_unicode_case_rules_do_not_make_a_match(subject):
    """'\u017f' (long s) and '\u0131' (dotless i) upper-case to ASCII S and I; only ASCII letters are compared."""
    assert subject.upper() != subject and any(w in subject.upper() for w in ("DO NOT TRUST", "DO NOT SHIP"))
    mb, by_id, _ = run(with_pk(siglist(cert(subject))))
    assert mb.pk_test_key == "" and by_id["SB-1"].status == PASS


def test_the_first_pk_event_only_is_read_even_before_the_separator():
    """Two PK events before the separator: the second is a duplicate, never read."""
    raw = (VM / "eventlog.bin").read_bytes()
    log = tcg.parse(raw)
    sep = next(e for e in log.by_pcr(7) if e.type == tcg.EV_SEPARATOR)
    pk = next(e for e in log.by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_DRIVER_CONFIG and e.decoded.name == "PK")
    sep_event = _digests(sep.data) + struct.pack("<I", len(sep.data)) + sep.data
    pos = raw.index(sep_event) - 12                                  # the separator event starts with its header
    assert struct.unpack_from("<II", raw, pos) == (7, tcg.EV_SEPARATOR)
    dup = event(7, tcg.EV_EFI_VARIABLE_DRIVER_CONFIG, pk_variable(siglist(cert("DO NOT TRUST - AMI Test PK"))))
    mb, _, _ = run(raw[:pos] + dup + raw[pos:])
    assert mb.pk_test_key == "" and any("duplicate PCR 7 configuration event 'PK'" in a for a in mb.anomalies)

