"""An owner GUID that the attacker chose must not change the certificate TGOS reads (status tester F1, 2026-12-15:
evidence/fixes/real-pc/status/prover/PROVER.md; the fix: evidence/fixes/real-pc/status/FIXES.md).

A db, vendor_db, devdb or MokList authority is an EFI_SIGNATURE_DATA: a 16-byte owner GUID, then the certificate C that the
firmware or shim used. Up to the fix, measured._cert_authority() parsed the WHOLE payload first when it began with 0x30, and
MokListRT entries were read the same way. Whoever enrolls an entry chooses its owner GUID. With a DER header there, the whole
payload parses as a version-1 certificate that shows the Universal Blue kernel key: its serial number swallows the start of C,
and its subject, issuer and key sit in a private extension of C. C itself is a normal certificate of the attacker's own key.
The real verifier then said `met_on_virtual_tpm` for a kernel signed with that key, in 0.1.7 and in 0.1.8.

These tests build such an entry as the tester's scripts/spoof.py did. On the genuine TGOS vectors (VIRTUAL: OVMF + swtpm; the
dev build's protected boot and, since review RV18-5 of E-214, 0.1.8's) they
show that the entry reads as the attacker's key, through evaluate() as `tgos status` runs it and through the real Verifier.
They fail on the code before the fix. Not shown here: that a real shim measures such an entry and that MokManager keeps an
owner GUID that root wrote into MokNew by hand (a VM must show that).
"""
from __future__ import annotations

import datetime
import functools
import hashlib
import shutil
import struct
import sys
from pathlib import Path

import pytest
import test_bootpath_r4 as B
import test_ima_seal as S
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID, ObjectIdentifier

from tgos.eventlog import tcg, uefi
from tgos.policy import measured
from tgos.policy.checks import FAIL, PASS, EvalContext, RuntimeState, eac_v2_verdict, evaluate
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier

ROOT = Path(__file__).resolve().parents[1]
UBLUE = ROOT / "data" / "wellknown-keys" / "universal-blue-ksign-20240711.pem"
PROT = "tgos-dev-protected"
VECTOR = ROOT / "tests" / "vectors" / PROT                 # the genuine files, never changed here
ATTACKER = "CN=Attacker kernel signing key"
SHIM_OWNER = uefi.guid_bytes(uefi.SHIM_LOCK_GUID)          # what mokutil --import writes
CHECKS = ("SB-2", "SB-3", "K-1")


@pytest.fixture(autouse=True, params=[PROT, "tgos-0.1.8-protected"])
def protected_boot(request, monkeypatch):
    """Every test runs on each genuine protected boot: PROT and VECTOR name it while the test runs (review RV18-5)."""
    monkeypatch.setattr(sys.modules[__name__], "PROT", request.param)
    monkeypatch.setattr(sys.modules[__name__], "VECTOR", ROOT / "tests" / "vectors" / request.param)
    return request.param


# --- the crafted entry (the tester's scripts/spoof.py) -----------------------------------------------------------------
def _elements(body: bytes) -> list[bytes]:
    """The DER elements in `body`, each with its tag and length."""
    out, i = [], 0
    while i < len(body):
        n = body[i + 1]
        head, size = (2, n) if n < 0x80 else (2 + (n & 0x7F), int.from_bytes(body[i + 2:i + 2 + (n & 0x7F)], "big"))
        out.append(body[i:i + head + size])
        i += head + size
    return out


def _body(element: bytes) -> bytes:
    n = element[1]
    return element[2:] if n < 0x80 else element[2 + (n & 0x7F):]


@functools.cache
def crafted() -> tuple[bytes, bytes, str]:
    """(owner GUID, C, SHA-256 of C's key). GUID + C parses as a whole as a version-1 certificate with the issuer, subject
    and key of the Universal Blue kernel key; C is a complete, self-signed certificate of the attacker's own RSA key."""
    wk = x509.load_pem_x509_certificate(UBLUE.read_bytes()).public_bytes(serialization.Encoding.DER)
    tbs = _elements(_body(_elements(_body(wk))[0]))
    first = 1 if tbs[0][0] == 0xA0 else 0                           # [0] version
    _serial, sigalg, issuer, validity, subject, spki = tbs[first:first + 6]
    tail = sigalg + issuer + validity + subject + spki + sigalg    # the outer TBS after its serial, then its signatureAlgorithm
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, ATTACKER.removeprefix("CN="))])

    def build(inner: bytes) -> bytes:
        since = datetime.datetime(2025, 1, 1)
        return (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
                .serial_number(0x1234567).not_valid_before(since).not_valid_after(since + datetime.timedelta(days=3650))
                .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
                .add_extension(x509.UnrecognizedExtension(ObjectIdentifier("1.3.6.1.4.1.55555.1"), inner), critical=False)
                .sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.DER))
    # Where the extension sits in C and how much of C follows it; the outer BIT STRING then covers exactly that rest.
    c = build(tail + b"\x03\x82\x00\x00\x00")
    at = c.index(tail)
    rest = len(c) - (at + len(tail) + 5)
    inner = tail + b"\x03\x82" + (1 + rest).to_bytes(2, "big") + b"\x00"
    c = build(inner)
    assert c.index(inner) == at and len(c) - (at + len(inner)) == rest
    serial = 4 + at                                                 # 01 02 03 04, then C up to the extension's value
    tbs_len = 4 + serial + len(tail) - len(sigalg)
    outer = 4 + tbs_len + len(sigalg) + 4 + 1 + rest
    guid = (b"\x30\x82" + outer.to_bytes(2, "big") + b"\x30\x82" + tbs_len.to_bytes(2, "big") + b"\x02\x82"
            + serial.to_bytes(2, "big") + b"\x01\x02\x03\x04")
    assert len(guid) == 16 and 4 + outer == len(guid + c)
    spki_c = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return guid, c, hashlib.sha256(spki_c).hexdigest()


def esl(owner: bytes, der: bytes) -> bytes:
    """One EFI_SIGNATURE_LIST of type X.509 with one entry, as MokListRT holds it."""
    return (uefi.guid_bytes(uefi.EFI_CERT_X509_GUID) + struct.pack("<III", 28 + 16 + len(der), 0, 16 + len(der))
            + owner + der)


def variable(guid: str, name: str, data: bytes) -> bytes:
    return uefi.guid_bytes(guid) + struct.pack("<QQ", len(name), len(data)) + name.encode("utf-16-le") + data


def spki_sha256(cert: x509.Certificate) -> str:
    return hashlib.sha256(cert.public_key().public_bytes(serialization.Encoding.DER,
                                                         serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()


def test_the_crafted_entry_is_a_trap():
    """The premise, on old and new code alike: the whole entry parses as a certificate with a well-known key, while the
    certificate after the owner GUID is a normal one of the attacker's own key."""
    guid, c, key = crafted()
    whole = x509.load_der_x509_certificate(guid + c)
    match = S.WK.match(spki_sha256(whole))
    assert match is not None and "Universal Blue kernel" in match.name and whole.version == x509.Version.v1
    cert = x509.load_der_x509_certificate(c)
    assert cert.subject.rfc4514_string() == ATTACKER and spki_sha256(cert) == key and not S.WK.is_well_known(key)
    cert.verify_directly_issued_by(cert)                    # a complete certificate: its own signature verifies


# --- the shape follows the variable's name ------------------------------------------------------------------------------
@pytest.mark.parametrize("name", ["db", "MokListRT", "vendor_db", uefi.EFI_DEVICE_SECURITY_DATABASE])
def test_an_efi_signature_data_is_read_after_its_owner_guid(name):
    guid, c, key = crafted()
    a = measured._cert_authority(name, guid + c)
    assert (a.kind, a.subject, a.spki_sha256) == ("x509", ATTACKER, key)
    assert a.raw_data == guid + c and a.cert_sha256 == hashlib.sha256(c).hexdigest()


def test_an_enrolled_mok_is_read_after_its_owner_guid():
    guid, c, key = crafted()
    found = measured.mok_certificates(esl(SHIM_OWNER, c) + esl(guid, c))
    assert [(a.variable, a.kind, a.subject, a.spki_sha256) for a in found] == [("MokListRT", "x509", ATTACKER, key)] * 2


def test_only_shims_own_certificate_is_bare():
    """shim measures its built-in vendor certificate as a bare certificate under "Shim" (shim 16.1 verify.c); everything
    else carries an owner GUID, and a payload in the other shape stays unparsed, so SB-2, SB-3 and K-1 fail."""
    guid, c, key = crafted()
    assert measured._cert_authority("Shim", c).spki_sha256 == key
    assert measured._cert_authority("Shim", SHIM_OWNER + c).kind == "unparsed"
    assert measured._cert_authority("MokListRT", c).kind == "unparsed"


# --- the verdict: local (`tgos status`) and remote (the real Verifier) ---------------------------------------------------
def kernel_authority(raw: bytes) -> tcg.Event:
    """PCR 7: the MokListRT authority that verified the kernel (the Universal Blue kernel key)."""
    return next(e for e in tcg.parse(raw).by_pcr(7) if e.type == tcg.EV_EFI_VARIABLE_AUTHORITY
                and e.decoded.name == "MokListRT" and b"ublue kernel" in e.decoded.data)


def boot_with(entry: bytes) -> tuple[bytes, bytes]:
    """The genuine protected boot, but the kernel was verified by `entry`, a MOK that its owner enrolled next to the two of
    the vector: (log, MokListRT). shim measured the entry into PCR 7 and the new MokListRT into PCR 14."""
    raw = (VECTOR / "eventlog.bin").read_bytes()
    auth = kernel_authority(raw)
    mok = next(e for e in tcg.parse(raw).by_pcr(14) if e.data == b"MokList\x00")
    moklist = (VECTOR / "mok" / "MokListRT").read_bytes() + esl(entry[:16], entry[16:])
    log = S.rewrite(raw, replace={
        auth.index: S.tcg_event(7, auth.type, variable(auth.decoded.vendor_guid, "MokListRT", entry)),
        mok.index: S.tcg_event(14, mok.type, mok.data, moklist)})
    assert tcg.check_all(tcg.parse(log)) == []                  # self-consistent, as shim would have logged it
    return log, moklist


def local(log: bytes, moklist: bytes) -> tuple[dict, str]:
    """evaluate() as `tgos status` runs it: the log bound to the TPM, the MOK lists bound to PCR 14, the seal ok."""
    mb = B.interp(log)
    mv = {n: (VECTOR / "mok" / n).read_bytes() for n in S.MOK_NAMES} | {"MokListRT": moklist}
    ctx = EvalContext(mode="local", log_bound=True, mok_binding=measured.bind_mok_variables(mb, mv), mok_variables=mv,
                      boot_seal="ok")
    checks = evaluate(mb, RuntimeState(), S.WK, ctx)
    return {c.id: (c.status, c.detail) for c in checks if c.id in CHECKS}, eac_v2_verdict(checks)["state"]


def test_local_status_names_the_attackers_key():
    guid, c, _key = crafted()
    genuine, _ = local((VECTOR / "eventlog.bin").read_bytes(), (VECTOR / "mok" / "MokListRT").read_bytes())
    assert [genuine[i][0] for i in CHECKS] == [PASS] * 3, genuine
    control, control_state = local(*boot_with(SHIM_OWNER + c))
    attack, attack_state = local(*boot_with(guid + c))
    assert [control[i][0] for i in CHECKS] == [FAIL] * 3 and control_state == "not_met", control
    assert attack == control and attack_state == "not_met", attack
    assert ATTACKER in attack["SB-2"][1] and ATTACKER in attack["SB-3"][1]


@pytest.fixture
def vfy(tmp_path, monkeypatch):
    """The real Verifier, and a copy of the vectors whose MokListRT a test may change (test_ima_seal reads its VEC)."""
    shutil.copytree(VECTOR, tmp_path / "vectors" / PROT)
    monkeypatch.setattr(S, "VEC", tmp_path / "vectors")
    tpm = S.SimTPM(tmp_path)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return tpm, Verifier(trust, S.WK, tmp_path / "state")


def remote(vfy, entry: bytes | None) -> tuple[dict, str]:
    log, moklist = boot_with(entry) if entry else ((VECTOR / "eventlog.bin").read_bytes(), None)
    (S.VEC / PROT / "mok" / "MokListRT").write_bytes(moklist or (VECTOR / "mok" / "MokListRT").read_bytes())
    res = B.honest(vfy, PROT, log)                             # quote ok, IMA sealed this log at boot
    return {i: (c["status"], c["detail"]) for i, c in S.by_id(res).items() if i in CHECKS}, S.state(res)


def test_the_real_verifier_names_the_attackers_key(vfy):
    guid, c, _key = crafted()
    genuine, genuine_state = remote(vfy, None)
    assert genuine_state == "met_on_virtual_tpm" and [genuine[i][0] for i in CHECKS] == [PASS] * 3
    control, control_state = remote(vfy, SHIM_OWNER + c)
    attack, attack_state = remote(vfy, guid + c)
    assert control_state == "not_met" and [control[i][0] for i in CHECKS] == [FAIL] * 3, control
    assert attack_state == "not_met" and attack == control, attack
    assert ATTACKER in attack["SB-2"][1] and ATTACKER in attack["SB-3"][1]
