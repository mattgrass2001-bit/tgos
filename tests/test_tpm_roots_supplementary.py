"""KI-68 / D-044: the two AMD fTPM roots stored outside the TrustedTpm package, and tools/tpm_roots.py add-anchor.

UNIT level: throw-away keys only; no real AMD fTPM EK certificate is checked. Record:
evidence/audit-2026-12-15/fixes/ki68.md.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from tgos.tpm import ekcert  # noqa: E402

ROOTS = REPO / "data" / "tpm-roots"
RSA_FILE = "physical/amd/AMDTPM_RSA_Root_264D39A23CEB5D5B49D610044EEBD121.crt"
ECC_FILE = "physical/amd/AMDTPM_ECC_Root_23452201D41C5AB064032BD23F158FEF.crt"
RSA_SHA = "67bd2472a546751caca5f358a78f80727531671338960a9bcfdfbe6a34d0c6a1"
ECC_SHA = "14aac9fd58471a612afd75d8c0955daf99f091b1863702f9e0d4113faf234f9d"
AMD_URL = "http://ftpm.amd.com/pki/aia/"
AMD_ISSUER = "CN=AMDTPM,O=Advanced Micro Devices,ST=CA,L=Sunnyvale,C=US,OU=Engineering"
FETCHED = "2026-12-15"

_spec = importlib.util.spec_from_file_location("tpm_roots_tool", REPO / "tools" / "tpm_roots.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


def _index(root: Path = ROOTS) -> dict:
    return json.loads((root / "index.json").read_text())


def _der(cert: x509.Certificate) -> bytes:
    return cert.public_bytes(serialization.Encoding.DER)


def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def _cert(subject, issuer, pub, signer, *, ca=True, key_cert_sign=None):
    now = dt.datetime.now(dt.timezone.utc)
    b = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(pub)
         .serial_number(x509.random_serial_number()).not_valid_before(now - dt.timedelta(days=1))
         .not_valid_after(now + dt.timedelta(days=365))
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True))
    if key_cert_sign is not None:
        b = b.add_extension(x509.KeyUsage(False, False, False, False, False, key_cert_sign, False, False, False),
                            critical=True)
    return b.sign(signer, hashes.SHA256())


def _copy_roots(tmp: Path, *, without_amd_roots: bool) -> Path:
    dst = tmp / "tpm-roots"
    shutil.copytree(ROOTS, dst)
    if without_amd_roots:
        idx = _index(dst)
        for e in [e for e in idx["files"] if "source" in e]:
            (dst / e["file"]).unlink()
        idx["files"] = [e for e in idx["files"] if "source" not in e]
        (dst / "index.json").write_text(json.dumps(idx, indent=1) + "\n")
    return dst


@pytest.fixture
def lacking(tmp_path):
    """A copy of data/tpm-roots without the two stored AMD roots, as origin/dev has it."""
    return _copy_roots(tmp_path, without_amd_roots=True)


@pytest.fixture
def world(tmp_path):
    """A copy without the AMD roots plus one synthetic package intermediate `CN=Test Root CA -> CN=Test Leaf CA`, its
    key `k` being the one a root must have to be accepted."""
    dst = _copy_roots(tmp_path, without_amd_roots=True)
    k = ec.generate_private_key(ec.SECP256R1())
    inter = _cert(_name("Test Issuing CA"), _name("Test Root CA"), ec.generate_private_key(ec.SECP256R1()).public_key(), k)
    path = dst / "intermediates" / "test" / "test-issuing-ca.crt"
    path.parent.mkdir(parents=True)
    path.write_bytes(_der(inter))
    idx = _index(dst)
    idx["files"].append({"file": "intermediates/test/test-issuing-ca.crt", "vendor": "test", "kind": "intermediates",
                         "sha256": hashlib.sha256(path.read_bytes()).hexdigest(), "subject": "CN=Test Issuing CA",
                         "lenient": False, "not_after": None})
    (dst / "index.json").write_text(json.dumps(idx, indent=1) + "\n")
    return dst, k


def _root(k, *, ca=True, key_cert_sign=None, signer=None, issuer="Test Root CA"):
    return _der(_cert(_name("Test Root CA"), _name(issuer), k.public_key(), signer or k, ca=ca,
                      key_cert_sign=key_cert_sign))


def _add(root: Path, raw: bytes, name="test-root.crt"):
    return tool.add_anchor(root, raw, "test", "http://example.invalid/root", FETCHED, name=name)


# --- a. the stored roots ------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("file, sha, aia", [(RSA_FILE, RSA_SHA, "264D39A23CEB5D5B49D610044EEBD121"),
                                            (ECC_FILE, ECC_SHA, "23452201D41C5AB064032BD23F158FEF")])
def test_stored_root_is_present_pinned_and_self_signed(file, sha, aia):
    raw = (ROOTS / file).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == sha
    entry = next(e for e in _index()["files"] if e["file"] == file)
    assert entry["sha256"] == sha and entry["kind"] == "physical" and entry["vendor"] == "amd"
    assert entry["source"]["url"] == AMD_URL + aia and entry["source"]["fetched"] == FETCHED
    assert len(entry["source"]["verifies"]) == 18
    cert = ekcert.load_certificate(raw)
    assert cert.subject == cert.issuer and cert.subject.rfc4514_string() == AMD_ISSUER
    assert ekcert._signed_by(cert, cert.public_key())


def test_stored_roots_are_the_fetched_bytes():
    fetched = REPO / "evidence" / "fetched" / "amd-ftpm-aia-2026-12-15"
    assert (ROOTS / RSA_FILE).read_bytes() == (fetched / "264D39A23CEB5D5B49D610044EEBD121.body").read_bytes()
    assert (ROOTS / ECC_FILE).read_bytes() == (fetched / "23452201D41C5AB064032BD23F158FEF.body").read_bytes()


# --- b. as the verifier loads them --------------------------------------------------------------------------------------
def _amd_intermediates_reaching_an_anchor(root: Path) -> tuple[int, int]:
    store = ekcert.TrustStore()
    store.add_dir(root / "physical", "physical")
    store.add_dir(root / "intermediates", "physical", as_intermediate=True)
    now = dt.datetime.now(dt.timezone.utc)
    valid = [a for a in store.anchors if a.not_before and a.not_after and a.not_before <= now <= a.not_after]
    amd = [i for i in store.intermediates if i.issuer.rfc4514_string() == AMD_ISSUER]
    return len(amd), sum(1 for i in amd if any(a.issues(i) for a in valid))


def test_every_amd_intermediate_is_issued_by_a_valid_anchor():
    total, reached = _amd_intermediates_reaching_an_anchor(ROOTS)
    assert total == 36 and reached == 36


def test_the_same_check_fails_without_the_two_roots(lacking):
    """The old data (KI-68): no anchor issues any of the 36."""
    assert _amd_intermediates_reaching_an_anchor(lacking) == (36, 0)


# --- c. add-anchor ------------------------------------------------------------------------------------------------------
def test_add_anchor_accepts_the_real_rsa_root(lacking):
    raw = (ROOTS / RSA_FILE).read_bytes()
    e = tool.add_anchor(lacking, raw, "amd", AMD_URL + "264D39A23CEB5D5B49D610044EEBD121", FETCHED, "n",
                        "AMDTPM_RSA_Root_264D39A23CEB5D5B49D610044EEBD121.crt")
    assert e["file"] == RSA_FILE and e["sha256"] == RSA_SHA and len(e["source"]["verifies"]) == 18
    assert (lacking / RSA_FILE).read_bytes() == raw
    assert _index(lacking)["files"][-1] == e
    assert _amd_intermediates_reaching_an_anchor(lacking) == (36, 18)


def test_add_anchor_accepts_a_synthetic_root_that_verifies_a_package_intermediate(world):
    root, k = world
    e = _add(root, _root(k))
    assert e["source"]["verifies"] == ["intermediates/test/test-issuing-ca.crt"]


def _refused(root, raw, text):
    before = _index(root)
    with pytest.raises(tool.Refused, match=text):
        _add(root, raw)
    assert _index(root) == before and not (root / "physical" / "test").exists()


def test_refuses_same_name_but_its_own_key(world):
    root, _k = world
    _refused(root, _root(ec.generate_private_key(ec.SECP256R1())), "verifies no stored intermediate")


def test_refuses_the_real_amd_name_with_a_throw_away_key(lacking):
    k = ec.generate_private_key(ec.SECP256R1())
    subject = ekcert.load_certificate((ROOTS / RSA_FILE).read_bytes()).subject
    raw = _der(_cert(subject, subject, k.public_key(), k))
    with pytest.raises(tool.Refused, match="verifies no stored intermediate"):
        tool.add_anchor(lacking, raw, "amd", "http://example.invalid/x", FETCHED, name="x.crt")
    assert not (lacking / "physical" / "amd" / "x.crt").exists()


def test_refuses_a_certificate_that_is_not_self_signed(world):
    root, k = world
    _refused(root, _root(k, issuer="Another CA", signer=ec.generate_private_key(ec.SECP256R1())), "not self-signed")


def test_refuses_a_bad_self_signature(world):
    root, k = world
    _refused(root, _root(k, signer=ec.generate_private_key(ec.SECP256R1())), "self-signature")


def test_refuses_a_non_ca_self_signed_certificate(world):
    root, k = world
    _refused(root, _root(k, ca=False), "cA=TRUE")


def test_refuses_a_ca_without_keycertsign(world):
    root, k = world
    _refused(root, _root(k, key_cert_sign=False), "keyCertSign")


def test_refuses_garbage_and_two_certificates(world):
    root, k = world
    _refused(root, b"not a certificate", "strictly")
    pem = _root(k)
    pem = x509.load_der_x509_certificate(pem).public_bytes(serialization.Encoding.PEM)
    _refused(root, pem + pem, "exactly one")


def test_refuses_a_duplicate_by_hash(lacking):
    raw = (ROOTS / RSA_FILE).read_bytes()
    tool.add_anchor(lacking, raw, "amd", "http://example.invalid/x", FETCHED, name="a.crt")
    with pytest.raises(tool.Refused, match="same SHA-256"):
        tool.add_anchor(lacking, raw, "amd", "http://example.invalid/x", FETCHED, name="b.crt")


def test_refuses_a_duplicate_key_with_a_valid_self_signature(world):
    root, k = world
    _add(root, _root(k))
    with pytest.raises(tool.Refused, match="same public key"):
        _add(root, _root(k), name="second.crt")


def test_a_root_that_verifies_only_an_intermediate_with_its_own_source_is_refused(world):
    root, k = world
    idx = _index(root)
    next(e for e in idx["files"] if e["file"].startswith("intermediates/test/"))["source"] = {"url": "x"}
    (root / "index.json").write_text(json.dumps(idx, indent=1) + "\n")
    _refused(root, _root(k), "verifies no stored intermediate")


# --- d. keep and re-check on refresh ------------------------------------------------------------------------------------
def _simulate_package_rewrite(root: Path, *, drop_intermediates_of: str | None = None) -> None:
    """What import-trustedtpm leaves behind: no `physical/amd` roots with a source and (optionally) fewer intermediates."""
    idx = _index(root)
    for e in [e for e in idx["files"] if "source" in e]:
        (root / e["file"]).unlink()
    idx["files"] = [e for e in idx["files"] if "source" not in e]
    if drop_intermediates_of:
        gone = [e for e in idx["files"] if e["file"].startswith(f"intermediates/amd/AMD-fTPM-{drop_intermediates_of}-")]
        for e in gone:
            (root / e["file"]).unlink()
        idx["files"] = [e for e in idx["files"] if e not in gone]
    (root / "index.json").write_text(json.dumps(idx, indent=1) + "\n")


def test_a_kept_anchor_survives_a_refresh(tmp_path):
    root = _copy_roots(tmp_path, without_amd_roots=False)
    saved, lost = tool.save_anchors(root)
    assert len(saved) == 2 and lost == []
    _simulate_package_rewrite(root)
    kept, dropped = tool.restore_anchors(root, saved)
    assert sorted(kept) == sorted([RSA_FILE, ECC_FILE]) and dropped == []
    assert (root / RSA_FILE).read_bytes() == (ROOTS / RSA_FILE).read_bytes()
    entries = {e["file"]: e for e in _index(root)["files"] if "source" in e}
    assert entries[RSA_FILE]["sha256"] == RSA_SHA and entries[RSA_FILE]["source"]["fetched"] == FETCHED
    assert entries[RSA_FILE]["source"]["url"].endswith("264D39A23CEB5D5B49D610044EEBD121")
    assert _amd_intermediates_reaching_an_anchor(root) == (36, 36)


def test_an_anchor_whose_bytes_changed_is_dropped(tmp_path):
    root = _copy_roots(tmp_path, without_amd_roots=False)
    (root / ECC_FILE).write_bytes((root / ECC_FILE).read_bytes() + b"\0")
    saved, lost = tool.save_anchors(root)
    assert [e["file"] for e, _ in saved] == [RSA_FILE]
    assert len(lost) == 1 and ECC_FILE in lost[0] and "SHA-256" in lost[0]
    _simulate_package_rewrite(root)
    kept, dropped = tool.restore_anchors(root, saved)
    assert kept == [RSA_FILE] and dropped == []
    assert not (root / ECC_FILE).exists()


def test_an_anchor_that_verifies_no_new_package_intermediate_is_dropped(tmp_path):
    root = _copy_roots(tmp_path, without_amd_roots=False)
    saved, _ = tool.save_anchors(root)
    _simulate_package_rewrite(root, drop_intermediates_of="RSA")      # the new package no longer has the RSA ones
    kept, dropped = tool.restore_anchors(root, saved)
    assert kept == [ECC_FILE]
    assert len(dropped) == 1 and RSA_FILE in dropped[0] and "verifies no stored intermediate" in dropped[0]
    assert not (root / RSA_FILE).exists()
    assert [e["file"] for e in _index(root)["files"] if "source" in e] == [ECC_FILE]
