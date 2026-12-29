"""E-237, D-119: the TPM trust set's revocation list (data/tpm-roots/revoked.json) and tools/tpm_roots.py add-crl.

Before E-237 the verifier checked no revocation, and the stated defense against a leaked CA key was to take that CA out
of data/tpm-roots. That does not stop a copy of the CA that the TPM sends in its own chain: the anchor still issues it.
The revocation list is made from the makers' CRLs (each checked with a stored CA's key) and is read by the verifier
from the trust set it loads, without a flag. A certificate on an EK path counts as revoked only if an entry has its
serial number and the revoking key verifies its signature. A list that cannot be read refuses every EK certificate.

UNIT level: throw-away keys for the behavior; the real list was made from 122 CRLs fetched on 2026-12-22
(evidence/fetched/tpm-crls-2026-12-22/, for 0.1.9; first on 2026-12-16). Record: evidence/fixes/tpm-revocation/README.md.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import importlib.util
import json
import re
import shutil
import sys
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "tests"))
import test_ima_seal as S  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.tpm import structures as s  # noqa: E402

ROOTS = REPO / "data" / "tpm-roots"
EVIDENCE = REPO / "evidence" / "fetched" / "tpm-crls-2026-12-22"
FETCHED = "2026-12-22"
DER = serialization.Encoding.DER
SPKI = serialization.PublicFormat.SubjectPublicKeyInfo
NOW = dt.datetime.now(dt.timezone.utc)
EK_EKU = x509.ObjectIdentifier("2.23.133.8.1")
LIST = "revoked.json"

_spec = importlib.util.spec_from_file_location("tpm_roots_tool_e237", REPO / "tools" / "tpm_roots.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)


# --- helpers: a throw-away hierarchy inside a copy of the trust set ---------------------------------------------------
def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]) if cn else x509.Name([])


def _ku(cert_sign: bool, key_encipherment: bool = False) -> x509.KeyUsage:
    return x509.KeyUsage(False, False, key_encipherment, False, False, cert_sign, cert_sign, False, False)


def _cert(subject, issuer, pub, signer, *, ca=True, serial=None, leaf=False):
    b = (x509.CertificateBuilder().subject_name(_name(subject)).issuer_name(_name(issuer)).public_key(pub)
         .serial_number(serial or x509.random_serial_number())
         .not_valid_before(NOW - dt.timedelta(days=1)).not_valid_after(NOW + dt.timedelta(days=3650))
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
         .add_extension(_ku(not leaf, leaf), critical=True))
    if leaf:
        b = b.add_extension(x509.ExtendedKeyUsage([EK_EKU]), critical=False)
        b = b.add_extension(x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
            x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "id:49465800"),
            x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.2"), "tgos-sim"),
            x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.3"), "id:00010000")]))]), critical=True)
    return b.sign(signer, hashes.SHA256())


def _index(root: Path) -> dict:
    return json.loads((root / "index.json").read_text())


def _write_index(root: Path, idx: dict) -> None:
    (root / "index.json").write_text(json.dumps(idx, indent=1) + "\n")


def _store_file(root: Path, rel: str, cert: x509.Certificate) -> None:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(cert.public_bytes(DER))
    idx = _index(root)
    idx["files"].append({"file": rel, "vendor": "test", "kind": rel.split("/")[0],
                         "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "subject": cert.subject.rfc4514_string(),
                         "lenient": False, "not_after": None})
    _write_index(root, idx)


def _verifier_store(root: Path) -> ekcert.TrustStore:
    """The trust set as `tgos verifier --trust-physical-dir R/physical --physical-intermediates-dir R/intermediates`
    loads it."""
    st = ekcert.TrustStore()
    st.add_dir(root / "physical", "physical")
    st.add_dir(root / "intermediates", "physical", as_intermediate=True)
    st.verify_lenient()
    return st


def _key_sha(key) -> str:
    return hashlib.sha256(key.public_bytes(DER, SPKI)).hexdigest()


def _write_list(root: Path, revoked: list[tuple], *, url="http://example.invalid/test.crl") -> None:
    """A revocation list in the stored format, written directly (independent of the tool): (issuer key, serial) or
    (issuer key, serial, issuer name CN), the latter bound to that name."""
    issuers, names, entries = {}, {}, []
    for key, serial, *cn in revoked:
        h = _key_sha(key)
        issuers[h] = {"name": "CN=Test Vendor Root", "spki": base64.b64encode(key.public_bytes(DER, SPKI)).decode()}
        n = None
        if cn:
            der = _name(cn[0]).public_bytes()
            n = hashlib.sha256(der).hexdigest()
            names[n] = {"text": _name(cn[0]).rfc4514_string(), "der": base64.b64encode(der).decode()}
        entries.append({"issuer_key_sha256": h, "issuer_name_sha256": n, "serial": hex(serial),
                        "date": "2026-12-01T00:00:00Z", "reason": "keyCompromise", "crl": url})
    (root / LIST).write_text(json.dumps({"format": "tgos-tpm-revocations/1", "issuers": issuers, "names": names,
                                         "crls": [], "revoked": entries}, indent=1))


@pytest.fixture(scope="module")
def ek():
    key = rsa.generate_private_key(65537, 2048)
    return key, s.parse_public(S._public_area(key, True))


@pytest.fixture
def world(tmp_path):
    """A copy of the trust set without its revocation list, plus a throw-away package anchor `Test Vendor Root` (key
    `k`), an issuing CA under it (key `ik`, serial 0x5001, stored) and an EK certificate under that CA."""
    root = tmp_path / "tpm-roots"
    shutil.copytree(ROOTS, root)
    (root / LIST).unlink(missing_ok=True)
    k = ec.generate_private_key(ec.SECP256R1())
    _store_file(root, "physical/test/test-root.crt", _cert("Test Vendor Root", "Test Vendor Root", k.public_key(), k))
    ik = ec.generate_private_key(ec.SECP256R1())
    ica = _cert("Test Issuing CA", "Test Vendor Root", ik.public_key(), k, serial=0x5001)
    _store_file(root, "intermediates/test/test-ica.crt", ica)
    return root, k, ik, ica


def _leaf(ek, ik, serial=None):
    return _cert("", "Test Issuing CA", ek[0].public_key(), ik, ca=False, serial=serial, leaf=True).public_bytes(DER)


def _check(root, ek, leaf, extra=None):
    return ekcert.validate_ek_certificate(leaf, ek[1], _verifier_store(root), extra_intermediates=extra)


# --- a. the verifier --------------------------------------------------------------------------------------------------
def test_without_a_list_the_path_is_accepted(world, ek):
    root, _k, ik, _ica = world
    r = _check(root, ek, _leaf(ek, ik))
    assert r.ok and r.trust == "physical" and not r.problems, r.problems


def test_a_revoked_issuing_ca_refuses_the_ek_certificate(world, ek):
    root, k, ik, _ica = world
    _write_list(root, [(k.public_key(), 0x5001)])
    r = _check(root, ek, _leaf(ek, ik))
    assert not r.ok and r.trust == "untrusted"
    assert any("CN=Test Issuing CA was revoked by its issuer" in p and "keyCompromise" in p for p in r.problems), \
        r.problems


def test_a_revoked_ca_the_tpm_sends_is_refused_too(world, ek):
    """The case that taking the CA out of the trust set does not cover: the TPM sends the CA in its own chain."""
    root, k, ik, ica = world
    (root / "intermediates" / "test" / "test-ica.crt").unlink()
    leaf = _leaf(ek, ik)
    sent = [ica.public_bytes(DER)]
    without_list = _check(root, ek, leaf, sent)
    assert without_list.ok and without_list.trust == "physical", without_list.problems   # the old defense fails here
    _write_list(root, [(k.public_key(), 0x5001)])
    with_list = _check(root, ek, leaf, sent)
    assert not with_list.ok and with_list.trust == "untrusted"
    assert any("was revoked by its issuer" in p for p in with_list.problems), with_list.problems


def test_a_renewed_copy_under_the_same_key_is_used_instead(world, ek):
    """Nationz revoked its first certificates of three CAs and re-issued them under the same keys: the path then runs
    through the copy that is not revoked."""
    root, k, ik, _ica = world
    renewed = _cert("Test Issuing CA", "Test Vendor Root", ik.public_key(), k, serial=0x5004)
    _store_file(root, "intermediates/test/test-ica_2.crt", renewed)
    _write_list(root, [(k.public_key(), 0x5001)])
    r = _check(root, ek, _leaf(ek, ik))
    assert r.ok and r.trust == "physical" and not r.problems, r.problems


def test_a_revoked_ek_certificate_is_refused(world, ek):
    root, _k, ik, _ica = world
    _write_list(root, [(ik.public_key(), 0x7777)])
    r = _check(root, ek, _leaf(ek, ik, serial=0x7777))
    assert not r.ok and r.trust == "untrusted"
    assert any(p.startswith("EK certificate was revoked by its issuer") for p in r.problems), r.problems


def test_a_serial_revoked_by_another_key_does_not_count(world, ek):
    """The entry names the serial and the revoking key: the same serial under another issuer is another certificate."""
    root, _k, ik, _ica = world
    other = ec.generate_private_key(ec.SECP256R1())
    _write_list(root, [(other.public_key(), 0x5001), (other.public_key(), 0x7777)])
    r = _check(root, ek, _leaf(ek, ik, serial=0x7777))
    assert r.ok and r.trust == "physical" and not r.problems, r.problems


def test_a_revoked_pinned_non_strict_intermediate_is_refused(world, ek):
    """A hash-pinned non-strict intermediate (FF3-2) carries its serial number from its signed TBS bytes."""
    root, k, ik, ica = world
    (root / "intermediates" / "test" / "test-ica.crt").unlink()
    st = _verifier_store(root)
    li = ekcert.parse_lenient_intermediate(ica.public_bytes(DER), "test/test-ica.crt")
    assert li.serial == 0x5001
    li.verified_by = next(a for a in st.anchors if a.label == "test/test-root.crt")
    st.lenient_intermediates.append(li)
    leaf = _leaf(ek, ik)
    assert ekcert.validate_ek_certificate(leaf, ek[1], st).ok
    _write_list(root, [(k.public_key(), 0x5001)])
    st.add_revocations(root / LIST)
    r = ekcert.validate_ek_certificate(leaf, ek[1], st)
    assert not r.ok and any("was revoked by its issuer" in p for p in r.problems), r.problems


def test_an_entry_bound_to_one_name_spares_a_ca_that_shares_the_key_under_another(world, ek):
    """AMD stores CAs of two names under one key, each with its own serial numbers and CRL (review RV37-1)."""
    root, k, ik, ica = world
    sibling = _cert("Test Issuing CA B", "Test Vendor Root", ik.public_key(), k, serial=0x5002)
    _store_file(root, "intermediates/test/test-ica-b.crt", sibling)
    leaf_a = _leaf(ek, ik, serial=0x77)
    leaf_b = _cert("", "Test Issuing CA B", ek[0].public_key(), ik, ca=False, serial=0x77, leaf=True).public_bytes(DER)
    _write_list(root, [(ik.public_key(), 0x77, "Test Issuing CA")])
    a, b = _check(root, ek, leaf_a), _check(root, ek, leaf_b)
    assert not a.ok and any(p.startswith("EK certificate was revoked") for p in a.problems), a.problems
    assert b.ok and not b.problems, b.problems
    _write_list(root, [(ik.public_key(), 0x77)])            # bound to the key alone: both are refused (fails closed)
    assert not _check(root, ek, leaf_a).ok and not _check(root, ek, leaf_b).ok


def test_a_name_bound_entry_matches_the_same_name_in_another_string_type(world, ek):
    """The CRL may encode its issuer name in another ASN.1 string type than the certificates do: the name read as text
    decides then, so the entry is not missed."""
    root, _k, ik, _ica = world
    printable = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Test Issuing CA",
                                              _type=x509.name._ASN1Type.PrintableString)])
    assert printable.public_bytes() != _name("Test Issuing CA").public_bytes()
    _write_list(root, [(ik.public_key(), 0x77, "Test Issuing CA")])
    doc = json.loads((root / LIST).read_text())
    n = hashlib.sha256(printable.public_bytes()).hexdigest()
    doc["names"] = {n: {"text": printable.rfc4514_string(), "der": base64.b64encode(printable.public_bytes()).decode()}}
    doc["revoked"][0]["issuer_name_sha256"] = n
    (root / LIST).write_text(json.dumps(doc))
    r = _check(root, ek, _leaf(ek, ik, serial=0x77))
    assert not r.ok and any(p.startswith("EK certificate was revoked") for p in r.problems), r.problems


def test_a_revoked_pinned_copy_does_not_hide_a_renewed_pinned_copy(world, ek):
    """Every pinned non-strict CA that issues the certificate is a candidate, not only the first (review RV37-6)."""
    root, k, ik, ica = world
    (root / "intermediates" / "test" / "test-ica.crt").unlink()
    renewed = _cert("Test Issuing CA", "Test Vendor Root", ik.public_key(), k, serial=0x5004)
    _write_list(root, [(k.public_key(), 0x5001)])
    st = _verifier_store(root)
    anchor = next(a for a in st.anchors if a.label == "test/test-root.crt")
    for n, c in enumerate((ica, renewed)):
        li = ekcert.parse_lenient_intermediate(c.public_bytes(DER), f"test/copy-{n}.crt")
        li.verified_by = anchor
        st.lenient_intermediates.append(li)
    r = ekcert.validate_ek_certificate(_leaf(ek, ik), ek[1], st)
    assert r.ok and not r.problems, r.problems


def test_a_stored_anchor_that_its_issuer_revoked_is_not_used(world, ek):
    """Microsoft's package stores some issuing CAs among the roots (Intel's ODCA CA2 ones): if the CA above revokes
    one, it is no anchor (review RV37-7)."""
    root, k, ik, ica = world
    (root / "intermediates" / "test" / "test-ica.crt").unlink()
    _store_file(root, "physical/test/test-ica-as-root.crt", ica)
    assert _check(root, ek, _leaf(ek, ik)).ok
    _write_list(root, [(k.public_key(), 0x5001, "Test Vendor Root")])
    st = _verifier_store(root)
    assert any("test/test-ica-as-root.crt" in d and "was revoked" in d for d in st.dropped_anchors), st.dropped_anchors
    r = _check(root, ek, _leaf(ek, ik))
    assert not r.ok, r


@pytest.fixture
def two_folders(world, tmp_path):
    """An operator's own folder that stores the issuing CA as a root, and the trust set whose list revokes that CA."""
    root, k, ik, ica = world
    own = tmp_path / "own"
    own.mkdir()
    (own / "ica.crt").write_bytes(ica.public_bytes(DER))
    (root / "intermediates" / "test" / "test-ica.crt").unlink()
    return own, root


@pytest.mark.parametrize("order", ["own folder first", "trust set first", "list beside the intermediates", "list by hand"])
@pytest.mark.parametrize("which", ["this one", "another"])
def test_a_revoked_anchor_is_dropped_whichever_was_read_first(world, two_folders, ek, order, which):
    """The list counts for each stored root, also for one that was read before it."""
    root, k, ik, _ica = world
    own, _root = two_folders
    _write_list(root, [(k.public_key(), 0x5001 if which == "this one" else 0x5002)])
    st = ekcert.TrustStore()
    if order == "own folder first":
        st.add_dir(own, "physical")
        assert ekcert.validate_ek_certificate(_leaf(ek, ik), ek[1], st).ok, "control: no list was read yet"
        st.add_dir(root / "physical", "physical")
    elif order == "trust set first":
        st.add_dir(root / "physical", "physical")
        st.add_dir(own, "physical")
    else:
        st.add_dir(own, "physical")
        st.add_dir(root / "intermediates", "physical", as_intermediate=True) if order != "list by hand" else st.add_revocations(root / LIST)
    r = ekcert.validate_ek_certificate(_leaf(ek, ik), ek[1], st)
    assert r.ok is (which == "another"), r.problems
    assert [d.startswith("own/ica.crt was revoked by its issuer") for d in st.dropped_anchors] == [True] * (which == "this one")
    assert ("own/ica.crt" in [a.label for a in st.anchors]) is (which == "another")
    assert r.ok or any("no trusted issuer found" in p for p in r.problems), r.problems


SHA256, SHA1, MD5 = "2a8648ce3d040302", "2a8648ce3d0401", "2a864886f70d010104"


def _odd_ca(k, ik, algorithm: str = SHA256, usage: str = "", after: bytes = b"") -> bytes:
    """The issuing CA with a critical flag that is not DER, signed with this algorithm (MD5: not one that the reader of such certificates knows)."""
    tbs = ekcert.parse_lenient_intermediate(_cert("Test Issuing CA", "Test Vendor Root", ik.public_key(), k, serial=0x5001).public_bytes(DER), "x").tbs
    at = tbs.index(bytes.fromhex("0603551d0f0101ff"))                           # keyUsage: critical written as 01 01 01
    tbs = tbs[:at + 7] + b"\x01" + tbs[at + 8:]
    if usage:
        assert tbs.count(bytes.fromhex("0404" + "03020106")) == 1
        tbs = tbs.replace(bytes.fromhex("0404" + "03020106"), bytes.fromhex("0404" + usage))
    name = _tlv(0x30, _tlv(0x06, bytes.fromhex(algorithm)))
    parts = [_tlv(t, tbs[a:b]) for t, a, b in ekcert._children(tbs, *ekcert._der_element(tbs, 0)[1:3])]
    parts[2] = name
    tbs = _tlv(0x30, b"".join(parts))
    odd = _tlv(0x30, tbs + name + _tlv(0x03, b"\0" + k.sign(tbs, ec.ECDSA(hashes.SHA1() if algorithm == SHA1 else hashes.SHA256()))))
    with pytest.raises(ValueError):
        ekcert.load_certificate(odd)
    return odd + after


@pytest.mark.parametrize("algorithm", [SHA256, SHA1, MD5])
def test_a_root_that_is_not_strict_der_is_looked_up_too(tmp_path, ek, algorithm):
    """Fourteen of the stored roots are not strict DER, eight of them signed with SHA-1. A CA like them that its issuer revoked is no anchor either. Where its
    signature cannot be checked, its serial number and its issuer's name decide, and an entry without a name does not count: another maker's CA can have the number."""
    k, ik, other = (ec.generate_private_key(ec.SECP256R1()) for _ in range(3))
    (tmp_path / "ica.crt").write_bytes(der := _odd_ca(k, ik, algorithm))
    assert ekcert.parse_lenient_intermediate(der, "x").signed_by(k.public_key()) is (algorithm == SHA256), "an old hash shows a revocation, never trust"
    unknown = algorithm == MD5
    for by, serial, name, ok in ((k, 0x5002, "Test Vendor Root", True), (k, 0x5001, "Test Vendor Root", False), (k, 0x5001, "Another Root", True),
                                 (other, 0x5001, "Test Vendor Root", not unknown), (k, 0x5001, None, unknown), (other, 0x5001, None, True)):
        _write_list(tmp_path, [(by.public_key(), serial, name) if name else (by.public_key(), serial)])
        for first in (True, False):
            st = ekcert.TrustStore()
            if not first:
                st.add_revocations(tmp_path / LIST)
            st.add_file(tmp_path / "ica.crt", "physical", "ica")
            st.add_revocations(tmp_path / LIST)
            assert ekcert.validate_ek_certificate(_leaf(ek, ik), ek[1], st).ok is ok and len(st.dropped_anchors) == (not ok), (serial, name, first)


@pytest.mark.parametrize("after, usage", [(b"\n", ""), (b"\r\n", ""), (bytes(16), ""), (b"", "03020107")])
def test_a_root_is_read_as_before_whatever_else_its_file_holds(tmp_path, ek, after, usage):
    """An anchor is a name and a key. Bytes after its certificate, and an extension that nothing reads, kept no root out, and a list still finds it."""
    k, ik = (ec.generate_private_key(ec.SECP256R1()) for _ in range(2))
    (tmp_path / "ica.crt").write_bytes(_odd_ca(k, ik, usage=usage, after=after))
    st = ekcert.TrustStore()
    assert st.add_dir(tmp_path, "physical") == [] and ekcert.validate_ek_certificate(_leaf(ek, ik), ek[1], st).ok
    _write_list(tmp_path, [(k.public_key(), 0x5001)])
    st.add_revocations(tmp_path / LIST)
    assert len(st.dropped_anchors) == 1 and st.anchors == []


@pytest.mark.parametrize("strict", [True, False])
def test_a_revoked_root_is_dropped_where_the_library_refuses_its_hash(tmp_path, ek, strict, monkeypatch):
    """A system's settings can keep its library from checking a signature over SHA-1. Then the serial number and the issuer's name decide."""
    from cryptography.exceptions import UnsupportedAlgorithm
    k, ik = (ec.generate_private_key(ec.SECP256R1()) for _ in range(2))
    der = _odd_ca(k, ik, SHA1) if not strict else _with_sha1(_cert("Test Issuing CA", "Test Vendor Root", ik.public_key(), k, serial=0x5001), k)
    (tmp_path / "ica.crt").write_bytes(der)
    if strict:
        assert isinstance(ekcert.load_certificate(der).signature_hash_algorithm, hashes.SHA1)
    real = ec.ECDSA

    def refusing(algorithm):
        if isinstance(algorithm, hashes.SHA1):
            raise UnsupportedAlgorithm("sha1 is not supported by this backend")
        return real(algorithm)
    monkeypatch.setattr(ekcert.ec, "ECDSA", refusing)
    for serial, name, ok in ((0x5002, "Test Vendor Root", True), (0x5001, "Another Root", True), (0x5001, "Test Vendor Root", False), (0x5001, None, True)):
        _write_list(tmp_path, [(k.public_key(), serial, name) if name else (k.public_key(), serial)])
        st = ekcert.TrustStore()
        st.add_dir(tmp_path, "physical")
        assert ekcert.validate_ek_certificate(_leaf(ek, ik), ek[1], st).ok is ok and len(st.dropped_anchors) == (not ok), (serial, name)


def _with_sha1(cert, signer) -> bytes:
    """The certificate signed again, with SHA-1, which the library's builder does not do."""
    name = _tlv(0x30, _tlv(0x06, bytes.fromhex(SHA1)))
    tbs = cert.tbs_certificate_bytes
    parts = [_tlv(t, tbs[a:b]) for t, a, b in ekcert._children(tbs, *ekcert._der_element(tbs, 0)[1:3])]
    parts[2] = name
    tbs = _tlv(0x30, b"".join(parts))
    from cryptography.hazmat.primitives.asymmetric import utils
    digest = hashes.Hash(hashes.SHA1())
    digest.update(tbs)
    return _tlv(0x30, tbs + name + _tlv(0x03, b"\0" + signer.sign(digest.finalize(), ec.ECDSA(utils.Prehashed(hashes.SHA1())))))


def test_every_stored_root_stays_where_the_library_refuses_sha1(monkeypatch):
    """Whether a signature can be checked or not: the stored list revokes none of them."""
    labels = [a.label for a in _verifier_store(ROOTS).anchors]
    monkeypatch.setattr(ekcert, "_signed_by", lambda child, key, unsure=False: unsure)
    monkeypatch.setattr(ekcert.LenientIntermediate, "signed_by", lambda self, key, unsure=None: bool(unsure))
    st = ekcert.TrustStore()
    st.add_dir(ROOTS / "physical", "physical")
    assert [a.label for a in st.anchors] == labels and len(labels) > 50 and st.dropped_anchors == [] and st.revocations.count() > 100


@pytest.mark.parametrize("serial", [0x5001, 0x5002])
def test_a_root_whose_issuers_name_the_library_cannot_read(world, ek, tmp_path, monkeypatch, capsys, serial):
    """Such a CA loads, because its own name is plain. The lists are asked with the bytes of its issuer's name, in either order of the folders."""
    root, k, ik, _ica = world
    (root / "intermediates" / "test" / "test-ica.crt").unlink()
    name = _tlv(0x30, _tlv(0x31, _tlv(0x30, bytes.fromhex("0603550403") + _tlv(0x14, b"Soci\xe9t\xe9"))))
    tbs = _cert("Test Issuing CA", "Test Vendor Root", ik.public_key(), k, serial=0x5001).tbs_certificate_bytes
    parts = [_tlv(t, tbs[a:b]) for t, a, b in ekcert._children(tbs, *ekcert._der_element(tbs, 0)[1:3])]
    parts[3] = name
    tbs = _tlv(0x30, b"".join(parts))
    der = _tlv(0x30, tbs + _tlv(0x30, _tlv(0x06, bytes.fromhex(SHA256))) + _tlv(0x03, b"\0" + k.sign(tbs, ec.ECDSA(hashes.SHA256()))))
    with pytest.raises(ValueError):
        ekcert.load_certificate(der).issuer                                    # noqa: B018 - it is read here
    own = tmp_path / "own"
    own.mkdir()
    (own / "ica.crt").write_bytes(der)
    _write_list(root, [(k.public_key(), serial)])
    from tgos import cli
    from tgos.verifier import service
    seen = []
    monkeypatch.setattr(service, "serve", lambda v, *a: seen.append(v))
    for order in ((own, root / "physical"), (root / "physical", own)):
        assert cli.main(["verifier", *(x for d in order for x in ("--trust-physical-dir", str(d))), "--state", str(tmp_path / "s")]) == 0
        assert ekcert.validate_ek_certificate(_leaf(ek, ik), ek[1], seen.pop().trust).ok is (serial != 0x5001), order
        assert ("NOT used: own/ica.crt was revoked" in capsys.readouterr().out) is (serial == 0x5001)


def test_a_pinned_non_strict_ca_may_write_its_roots_name_in_another_text_type(ek):
    """D-465, point 3, for a pinned CA too: the root's key has to verify it, whatever type holds the same characters."""
    k, ik, other = (ec.generate_private_key(ec.SECP256R1()) for _ in range(3))
    der = _cert("Test Issuing CA", "Test Vendor Root", ik.public_key(), k).public_bytes(DER)
    printable = _tlv(0x30, _tlv(0x31, _tlv(0x30, bytes.fromhex("0603550403") + _tlv(0x13, b"Test Vendor Root"))))
    for name, key, ok in ((printable, k, True), (_name("Test Vendor Root").public_bytes(), k, True), (printable, other, False), (_name("Another Root").public_bytes(), k, False)):
        st = ekcert.TrustStore([ekcert.TrustAnchor(name, key.public_key(), "physical", "root", "root")])
        st.lenient_intermediates.append(ekcert.parse_lenient_intermediate(der, "test/ica.crt"))
        assert bool(st.verify_lenient()) is ok and ekcert.validate_ek_certificate(_leaf(ek, ik), ek[1], st).ok is ok


@pytest.mark.parametrize("another_root", [False, True])
def test_a_pinned_non_strict_ca_below_a_dropped_root_needs_another(world, two_folders, ek, another_root):
    """It is used only below an anchor that verified it, so it goes with that anchor, unless another one of its issuer's key and name is there."""
    root, k, ik, ica = world
    own, _root = two_folders
    low_key = ec.generate_private_key(ec.SECP256R1())
    low = _cert("Test Lower CA", "Test Issuing CA", low_key.public_key(), ik, serial=0x6001)
    st = ekcert.TrustStore()
    st.add_dir(own, "physical")
    if another_root:                                                            # the CA renewed under its key: only the old certificate is revoked
        (own / "renewed.crt").write_bytes(_cert("Test Issuing CA", "Test Vendor Root", ik.public_key(), k, serial=0x5009).public_bytes(DER))
        st.add_file(own / "renewed.crt", "physical", "own/renewed.crt")
    st.lenient_intermediates.append(ekcert.parse_lenient_intermediate(low.public_bytes(DER), "test/lower.crt"))
    assert [li.verified_by.label for li in st.verify_lenient()] == ["own/ica.crt"]
    leaf = _cert("", "Test Lower CA", ek[0].public_key(), low_key, ca=False, leaf=True).public_bytes(DER)
    assert ekcert.validate_ek_certificate(leaf, ek[1], st).ok
    _write_list(root, [(k.public_key(), 0x5001)])
    st.add_revocations(root / LIST)
    assert [li.verified_by.label for li in st.usable_lenient()] == ["own/renewed.crt"] * another_root
    r = ekcert.validate_ek_certificate(leaf, ek[1], st)
    assert r.ok is another_root and (another_root or not r.anchor), r


def test_the_verifiers_start_names_a_root_that_a_list_read_later_revokes(world, two_folders, monkeypatch, capsys, tmp_path):
    from tgos import cli
    from tgos.verifier import service
    root, k, _ik, _ica = world
    own, _root = two_folders
    _write_list(root, [(k.public_key(), 0x5001)])
    seen = []
    monkeypatch.setattr(service, "serve", lambda v, *a: seen.append(v))
    assert cli.main(["verifier", "--trust-physical-dir", str(own), "--trust-physical-dir", str(root / "physical"), "--state", str(tmp_path / "s")]) == 0
    assert "trust anchor NOT used: own/ica.crt was revoked by its issuer" in capsys.readouterr().out
    assert "own/ica.crt" not in [a.label for a in seen[0].trust.anchors]


@pytest.mark.parametrize("twice", ["revoked", "serial"])
def test_a_list_with_a_key_twice_is_not_read(world, ek, twice):
    """Of two values the last would win without a word (D-466)."""
    root, k, ik, _ica = world
    _write_list(root, [(k.public_key(), 0x5001)])
    assert not _check(root, ek, _leaf(ek, ik)).ok, "control: the issuing CA is revoked"
    text = (root / LIST).read_text()
    (root / LIST).write_text(text.rstrip()[:-1] + ', "revoked": []}' if twice == "revoked" else re.sub(r'("serial": *"0x5001")', r'\1, "serial": "0x9999"', text))
    r = _check(root, ek, _leaf(ek, ik))
    assert not r.ok and any("could not be read" in p for p in r.problems), r.problems


@pytest.mark.parametrize("index", ["damaged", "missing", "a link to nothing"])
def test_the_list_counts_whatever_state_the_index_beside_it_is_in(world, ek, index):
    root, k, ik, _ica = world

    def damage():
        (root / "index.json").unlink()
        if index == "damaged":
            (root / "index.json").write_text('{"format": ')
        elif index == "a link to nothing":
            (root / "index.json").symlink_to("nothing.json")
    damage()
    assert _check(root, ek, _leaf(ek, ik)).ok, "control: without a list of revocations"
    said = _verifier_store(root).remarks
    assert bool(said) == (index != "missing"), said
    _write_list(root, [(k.public_key(), 0x5001)])
    r = _check(root, ek, _leaf(ek, ik))
    assert not r.ok and any("revoked" in p for p in r.problems), r.problems


def test_a_list_that_is_a_link_to_nothing_refuses_every_ek_certificate(world, ek):
    """The PC reads the name of the list, not where the verifier keeps it: that can hold an account name (RB-6)."""
    root, _k, ik, _ica = world
    (root / LIST).symlink_to("nothing.json")
    r = _check(root, ek, _leaf(ek, ik))
    said = [p for p in r.problems if "could not be read" in p]
    assert not r.ok and len(said) == 1 and LIST in said[0] and "No such file" in said[0] and str(root) not in said[0], r.problems


@pytest.mark.parametrize("where", ["beside the folder", "one above it", "beside a link", "beside the target of a link", "damaged there"])
def test_each_list_that_covers_the_folder_counts(world, ek, tmp_path, where):
    """An operator's own list and the one of the package, in either place: the nearest one alone counted, and what only the other revokes passed."""
    root, k, ik, _ica = world
    _write_list(root, [(k.public_key(), 0x5001)])
    revoking = (root / LIST).read_bytes()
    _write_list(root, [(k.public_key(), 0x9999)])
    harmless = (root / LIST).read_bytes()
    folders = [p for p in root.iterdir() if p.is_dir()]
    if where in ("beside the folder", "one above it"):
        inner = root / "own"
        inner.mkdir()
        for p in folders:
            shutil.move(p, inner / p.name)
        shutil.copy(root / "index.json", inner)
        (inner / LIST).write_bytes(revoking if where == "beside the folder" else harmless)
        (root / LIST).write_bytes(harmless if where == "beside the folder" else revoking)
        used = inner
    else:
        used = tmp_path / "keeper"
        used.mkdir()
        for p in folders:
            (used / p.name).symlink_to(p)
        (used / LIST).write_bytes(harmless)
        assert _check(used, ek, _leaf(ek, ik)).ok, "control"
        if where == "beside a link":
            (used / LIST).write_bytes(revoking)
        else:
            (root / LIST).write_bytes(revoking if where == "beside the target of a link" else b"{")
    r = _check(used, ek, _leaf(ek, ik))
    assert not r.ok and any("revoked" in p or "could not be read" in p for p in r.problems), r.problems


@pytest.mark.parametrize("place", ["below the folder", "beside a link in the middle", "beside a link above the folder", "above a link's target, named", "above a link's target, by a link", "beside a link, before a folder and ..",
                                   "beside the target of a certificate's link"])
def test_a_list_counts_wherever_the_certificates_are_read_from(world, ek, tmp_path, place):
    root, k, ik, _ica = world
    way = tmp_path / "a" / "b" / "c" / "d"
    way.mkdir(parents=True)
    if place == "below the folder":
        shutil.move(root, way / "set")
        used, beside = way, way / "set"
    elif place == "beside a link in the middle":                                # used -> middle -> root/physical
        other = tmp_path / "e" / "f" / "g"
        other.mkdir(parents=True)
        (other / "middle").symlink_to(root)
        (way / "used").symlink_to("../../../../e/f/g/middle")
        used, beside = way / "used", other
    elif place.startswith("above a link's target"):                             # a/b/c/d/up -> e/f/g, and up/../middle is e/f/middle -> root
        (tmp_path / "e" / "f" / "g").mkdir(parents=True)
        beside = tmp_path / "e" / "f"
        (beside / "middle").symlink_to(root)
        (way / "up").symlink_to(beside / "g")
        (way / "used").symlink_to("up/../middle")
        used = way / "used" if place.endswith("by a link") else Path(f"{way}/up/../middle")
    elif place == "beside a link, before a folder and ..":                      # a/b/c/d/up -> root: up/physical/.. is up
        (way / "up").symlink_to(root)
        used, beside = Path(f"{way}/up/physical/.."), way
    elif place == "beside the target of a certificate's link":
        used, beside = way / "used", root / "physical" / "test"
        used.mkdir()
        (used / "root.crt").symlink_to(beside / "test-root.crt")
        (used / "ica.crt").symlink_to(root / "intermediates" / "test" / "test-ica.crt")
    else:                                                                       # a/b/c/d/up -> e/f/g, and the folder is up/set -> root
        other = tmp_path / "e" / "f" / "g"
        other.mkdir(parents=True)
        (way / "up").symlink_to(other)
        (other / "set").symlink_to(root)
        used, beside = way / "up" / "set", other
    st = ekcert.TrustStore()
    st.add_dir(used, "physical")
    assert ekcert.validate_ek_certificate(_leaf(ek, ik), ek[1], st).ok and st.revocations is None, "control: no list anywhere"
    _write_list(beside, [(k.public_key(), 0x5001)])
    st = ekcert.TrustStore()
    st.add_dir(used, "physical")
    r = ekcert.validate_ek_certificate(_leaf(ek, ik), ek[1], st)
    assert not r.ok and len(st.revocations.sources) == 1 and any("was revoked by its issuer" in d for d in st.dropped_anchors), (r.problems, st.revocations)
    (beside / LIST).write_text("{")
    st = ekcert.TrustStore()
    st.add_dir(used, "physical")
    assert any("could not be read" in p for p in ekcert.validate_ek_certificate(_leaf(ek, ik), ek[1], st).problems)


def test_a_list_beside_a_link_that_the_way_leaves_again_does_not_count(world, ek, tmp_path):
    """here/up leads to there/deep, so here/up/../set is there/set: a list in `here` belongs to other certificates."""
    root, k, ik, _ica = world
    here, there = tmp_path / "here", tmp_path / "there"
    here.mkdir()
    (there / "deep").mkdir(parents=True)
    (here / "up").symlink_to(there / "deep")
    (there / "set").symlink_to(root)
    for place, counts in ((here, False), (there, True)):
        _write_list(place, [(k.public_key(), 0x5001)])
        st = ekcert.TrustStore()
        st.add_dir(Path(f"{here}/up/../set"), "physical")
        r = ekcert.validate_ek_certificate(_leaf(ek, ik), ek[1], st)
        assert r.ok is not counts and (st.revocations is not None) is counts, (place, r.problems)


def test_a_folder_named_in_full_is_read_where_the_working_folder_is_gone(world, monkeypatch, tmp_path):
    root, *_ = world
    (tmp_path / "gone").mkdir()
    monkeypatch.chdir(tmp_path / "gone")
    (tmp_path / "gone").rmdir()
    st = ekcert.TrustStore()
    assert st.add_dir(root / "physical", "physical") == [] and len(st.anchors) > 50


def test_each_damaged_index_is_named(world, tmp_path):
    root, *_ = world
    other = tmp_path / "other"
    shutil.copytree(root, other)
    st = ekcert.TrustStore()
    for folder in (root, other):
        (folder / "index.json").write_text("{")
        for part in ("physical", "intermediates"):
            st.add_dir(folder / part, "physical", as_intermediate=part == "intermediates")
    assert [r.split(": ")[0] for r in st.remarks] == [str(root / "index.json"), str(other / "index.json")]
    assert all("so it pins no intermediate CA. One that is not strict DER is used only where another index pins it" in r for r in st.remarks), "a stored root that is not strict DER needs no index"


def test_a_list_named_in_two_ways_is_read_once(world, monkeypatch):
    root, k, _ik, _ica = world
    _write_list(root, [(k.public_key(), 0x9999)])
    (root / "physical" / "again.json").symlink_to(root / LIST)
    monkeypatch.chdir(root.parent)
    st = ekcert.TrustStore()
    st.add_dir(Path(root.name), "physical")
    st.add_dir(Path(root.name) / "intermediates", "physical", as_intermediate=True)
    st.add_revocations(root / "physical" / "again.json")
    assert st.revocations.count() == len(st.revocations.sources) == 1, st.revocations.sources


@pytest.mark.parametrize("key, where", [("Revoked", "top"), ("withdrawn", "top"), ("entries", "top"), ("note", "top"), ("serials", "entry"), ("revoked", "issuers"), ("revoked", "names"),
                                        ("revoked", "crls")])
def test_a_key_that_nothing_reads_makes_the_list_unreadable(world, ek, key, where):
    """What stands under it could be a revocation. The stored list has none: test_the_stored_list_revokes_exactly_the_three_nationz_first_issues."""
    root, k, ik, _ica = world
    _write_list(root, [(k.public_key(), 0x9999, "Test Vendor Root")])
    doc = json.loads((root / LIST).read_text())
    doc["crls"] = json.loads((ROOTS / LIST).read_text())["crls"]
    (root / LIST).write_text(json.dumps(doc))
    assert _check(root, ek, _leaf(ek, ik)).ok, "control"
    if where == "top":
        doc[key] = [{**doc["revoked"][0], "serial": "0x5001"}]
    elif where in ("issuers", "names"):
        next(iter(doc[where].values()))[key] = ["0x5001"]
    elif where == "crls":
        doc["crls"][-1][key] = ["0x5001"]
    else:
        doc["revoked"][0][key] = ["0x5001"]
    (root / LIST).write_text(json.dumps(doc))
    r = _check(root, ek, _leaf(ek, ik))
    assert not r.ok and any("could not be read" in p and repr(key) in p for p in r.problems), r.problems


@pytest.mark.parametrize("where, named", [("a file", "intermediates/test/test-ica.crt"), ("the top", "the list itself"), ("an entry without a hash", "intermediates/test/other.crt")])
def test_a_withdrawal_in_the_index_is_said_to_withdraw_nothing(world, ek, monkeypatch, capsys, tmp_path, where, named):
    """The index pins the stored files. The verifier's start says it once, whole, and does not call it a certificate that is not usable."""
    root, k, ik, _ica = world
    assert _verifier_store(root).remarks == [], "control"
    idx = _index(root)
    if where == "a file":
        idx["files"][-1]["withdrawn"] = "stolen"
    elif where == "the top":
        idx["withdrawn"] = ["intermediates/test/test-ica.crt"]
    else:
        idx["files"].append({"file": "intermediates/test/other.crt", "withdrawn": "stolen"})
    _write_index(root, idx)
    said = _verifier_store(root).remarks
    assert len(said) == 1 and f"nothing reads the key 'withdrawn' of {named}" in said[0] and LIST in said[0], said
    from tgos import cli
    from tgos.verifier import service
    monkeypatch.setattr(service, "serve", lambda *a: None)
    folders = ["--trust-physical-dir", str(root / "physical"), "--physical-intermediates-dir", str(root / "intermediates")]
    assert cli.main(["verifier", *folders, "--state", str(tmp_path / "s")]) == 0
    out = capsys.readouterr().out
    assert out.count("nothing reads the key 'withdrawn'") == out.count(said[0]) == 1 and "not usable" not in out, out


def test_a_ca_is_withdrawn_by_the_list_and_not_by_removing_its_file(world, ek):
    """What the verifier's start and data/tpm-roots/README.md say: a TPM can send the CA's certificate, and the root signed it. Only a root that
    signed itself goes with its file."""
    root, k, ik, ica = world
    (root / "intermediates" / "test" / "test-ica.crt").unlink()
    leaf, sent = _leaf(ek, ik), [ica.public_bytes(DER)]
    assert not _check(root, ek, leaf).ok and _check(root, ek, leaf, extra=sent).ok
    _write_list(root, [(k.public_key(), 0x5001)])
    assert not _check(root, ek, leaf, extra=sent).ok
    (root / LIST).unlink()
    (root / "physical" / "test" / "test-ica.crt").write_bytes(sent[0])          # seven stored roots are such CAs, which another stored root signed
    assert _check(root, ek, leaf).ok
    (root / "physical" / "test" / "test-ica.crt").unlink()
    assert not _check(root, ek, leaf).ok and _check(root, ek, leaf, extra=sent).ok
    (root / "physical" / "test" / "test-root.crt").unlink()
    assert not _check(root, ek, leaf, extra=sent).ok


@pytest.mark.parametrize("damage", ["not json", "format", "hash", "key swapped", "serial", "missing issuer",
                                    "too large", "deeply nested", "ed25519 key", "missing name"])
def test_a_list_that_cannot_be_read_refuses_every_ek_certificate(world, ek, damage):
    root, k, ik, _ica = world
    _write_list(root, [(k.public_key(), 0x9999)])
    doc = json.loads((root / LIST).read_text())
    h = next(iter(doc["issuers"]))
    if damage == "not json":
        (root / LIST).write_text("{")
    elif damage == "deeply nested":     # RecursionError in json.loads (review RV37-2): a problem, not a crash
        (root / LIST).write_text('{"format": "tgos-tpm-revocations/1", "x": ' + "[" * 100000 + "]" * 100000 + "}")
    else:
        if damage == "format":
            doc["format"] = "tgos-tpm-revocations/0"
        elif damage == "hash":
            doc["issuers"]["00" * 32] = doc["issuers"].pop(h)
        elif damage == "key swapped":       # the entry's hash names one key, the stored key is another
            other = ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(DER, SPKI)
            doc["issuers"][h]["spki"] = base64.b64encode(other).decode()
        elif damage == "serial":
            doc["revoked"][0]["serial"] = "9999"
        elif damage == "missing issuer":
            doc["issuers"] = {}
        elif damage == "too large":
            doc["padding"] = "x" * ekcert.REVOCATIONS_MAX_BYTES
        elif damage == "ed25519 key":       # a key type the signature check cannot use (review RV37-3)
            from cryptography.hazmat.primitives.asymmetric import ed25519
            spki = ed25519.Ed25519PrivateKey.generate().public_key().public_bytes(DER, SPKI)
            h2 = hashlib.sha256(spki).hexdigest()
            doc["issuers"][h2] = {"name": "CN=Ed", "spki": base64.b64encode(spki).decode()}
        elif damage == "missing name":
            doc["revoked"][0]["issuer_name_sha256"] = "11" * 32
        (root / LIST).write_text(json.dumps(doc))
    r = _check(root, ek, _leaf(ek, ik))
    assert not r.ok and r.trust == "untrusted"
    assert any("revocation list" in p and "could not be read" in p for p in r.problems), r.problems


def test_the_list_is_read_once_from_the_trust_set_that_covers_the_directories(world):
    root, k, _ik, _ica = world
    _write_list(root, [(k.public_key(), 0x5001)])
    st = _verifier_store(root)
    assert st.revocations is not None and st.revocations.sources == [str(root / LIST)]
    assert st.revocations.count() == 1
    plain = ekcert.TrustStore()
    plain.add_file(root / "physical" / "test" / "test-root.crt", "physical")
    assert plain.revocations is None                       # a single file is not a trust set: nothing is read


def test_the_verifier_says_at_start_whether_it_has_a_list(world, monkeypatch, capsys, tmp_path):
    from tgos import cli
    from tgos.verifier import service

    root, k, _ik, _ica = world
    monkeypatch.setattr(service, "serve", lambda *a, **kw: None)
    args = ["verifier", "--state", str(tmp_path / "st"), "--trust-physical-dir", str(root / "physical"),
            "--physical-intermediates-dir", str(root / "intermediates")]
    assert cli.main(args) == 0
    assert "no revocation list found" in capsys.readouterr().out
    _write_list(root, [(k.public_key(), 0x5001)])
    assert cli.main(args) == 0
    assert "1 revoked certificates" in capsys.readouterr().out


# --- b. the stored list -----------------------------------------------------------------------------------------------
def test_the_stored_list_revokes_exactly_the_three_nationz_first_issues():
    """Of 371 stored issuing CAs, the CRLs revoke only Nationz's first certificates of its CAs 001 to 003 (serials
    0x1000 to 0x1002, revoked 2022-05-04, no reason given); their re-issues under the same keys (0x1003 to 0x1005) are
    not revoked, so EK certificates under those keys still find a path."""
    st = _verifier_store(ROOTS)
    assert st.revocations is not None and not st.revocations.problems
    assert (st.revocations.crls, st.revocations.count()) == (96, 182)
    hit = sorted((c.subject.rfc4514_string().split(",")[0], c.serial_number) for c in st.intermediates if st.revoked(c))
    assert hit == [(f"CN=Nationz TPM Manufacturing CA 00{n}", 0x0FFF + n) for n in (1, 2, 3)]
    assert not any(st.revoked(li) for li in st.lenient_intermediates)
    assert st.dropped_anchors == []
    renewed = [c for c in st.intermediates if c.subject.rfc4514_string().startswith("CN=Nationz TPM Manufacturing CA")
               and c.serial_number in (0x1003, 0x1004, 0x1005)]
    assert len(renewed) == 3 and not any(st.revoked(c) for c in renewed)


def test_the_stored_list_is_rebuilt_byte_for_byte_from_the_fetched_crls(tmp_path):
    """Every CRL in the evidence goes through add-crl again, in the manifest's order, on a copy without the list."""
    root = tmp_path / "tpm-roots"
    shutil.copytree(ROOTS, root)
    (root / LIST).unlink()
    manifest = json.loads((EVIDENCE / "manifest.json").read_text())
    refused = {}
    for m in manifest["files"]:
        raw = (EVIDENCE / m["file"]).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == m["sha256"], m["file"]
        try:
            tool.add_crl(root, raw, m["url"], manifest["fetched"])
        except tool.Refused as exc:
            refused[m["url"]] = str(exc)
    assert (root / LIST).read_bytes() == (ROOTS / LIST).read_bytes()
    empty_ian = sorted(u for u in refused if u.startswith(("http://pki.nationstech.com/", "http://pki.nsing.com.sg/")))
    assert len(empty_ian) == 24 and all("issuer alternative name extension is an empty list" in refused[u]
                                        for u in empty_ian)
    assert sorted(set(refused) - set(empty_ian)) == [
        "https://trustedservices.intel.com/content/CRL/ekcert/EK_Platform.crl",
        "https://upgrades.intel.com/content/CRL/ekcert/EK_Platform.crl"]


# --- c. tools/tpm_roots.py add-crl ------------------------------------------------------------------------------------
def _crl(signer, issuer="Test Vendor Root", revoked=((0x5001, None),), *, extensions=(), entry_extensions=(),
         last=None, number=1):
    b = (x509.CertificateRevocationListBuilder().issuer_name(_name(issuer))
         .last_update(last or NOW - dt.timedelta(days=2)).next_update(NOW + dt.timedelta(days=300))
         .add_extension(x509.CRLNumber(number), critical=False))
    for ext, critical in extensions:
        b = b.add_extension(ext, critical=critical)
    for serial, reason in revoked:
        rb = x509.RevokedCertificateBuilder().serial_number(serial).revocation_date(NOW - dt.timedelta(days=3))
        if reason:
            rb = rb.add_extension(x509.CRLReason(reason), critical=False)
        for ext, critical in entry_extensions:
            rb = rb.add_extension(ext, critical=critical)
        b = b.add_revoked_certificate(rb.build())
    return b.sign(signer, hashes.SHA256())


def _add(root, crl, url="http://example.invalid/root.crl", fetched=None):
    raw = crl if isinstance(crl, bytes) else crl.public_bytes(DER)
    return tool.add_crl(root, raw, url, fetched or NOW.date().isoformat())


def test_add_crl_stores_what_the_verifier_then_refuses(world, ek):
    root, k, ik, _ica = world
    r = _add(root, _crl(k, revoked=[(0x5001, x509.ReasonFlags.key_compromise)]))
    assert r["entries"] == 1 and r["verified_with"] == ["physical/test/test-root.crt"]
    assert r["issuer_key_sha256"] == _key_sha(k.public_key())
    res = _check(root, ek, _leaf(ek, ik))
    assert not res.ok and any("reason: key_compromise" in p for p in res.problems), res.problems


def test_a_newer_crl_from_the_same_address_replaces_the_old_one(world, ek):
    """A CA that lifts a hold publishes a CRL without the entry: the new CRL's entries replace the old ones."""
    root, k, ik, _ica = world
    _add(root, _crl(k, revoked=[(0x5001, x509.ReasonFlags.certificate_hold)], last=NOW - dt.timedelta(days=5)))
    assert not _check(root, ek, _leaf(ek, ik)).ok
    _add(root, _crl(k, revoked=[], last=NOW - dt.timedelta(days=1), number=2))
    doc = json.loads((root / LIST).read_text())
    assert doc["revoked"] == [] and doc["issuers"] == {} and len(doc["crls"]) == 1
    assert _check(root, ek, _leaf(ek, ik)).ok


def test_add_crl_binds_entries_to_the_issuer_name_when_a_stored_ca_has_it(world, ek):
    root, _k, ik, _ica = world
    sibling_key_ca = _cert("Test Issuing CA B", "Test Vendor Root", ik.public_key(), _k, serial=0x5002)
    _store_file(root, "intermediates/test/test-ica-b.crt", sibling_key_ca)
    r = _add(root, _crl(ik, issuer="Test Issuing CA", revoked=[(0x77, None)]))
    assert r["issuer_name_bound"] is True and sorted(r["verified_with"]) == ["intermediates/test/test-ica.crt"]
    doc = json.loads((root / LIST).read_text())
    assert [e["issuer_name_sha256"] for e in doc["revoked"]] == [hashlib.sha256(_name("Test Issuing CA").public_bytes())
                                                                 .hexdigest()]
    leaf_b = _cert("", "Test Issuing CA B", ek[0].public_key(), ik, ca=False, serial=0x77, leaf=True).public_bytes(DER)
    assert _check(root, ek, leaf_b).ok
    assert not _check(root, ek, _leaf(ek, ik, serial=0x77)).ok


def test_add_crl_binds_entries_to_the_key_when_no_stored_ca_has_its_issuer_name(world, ek):
    """AMD's per-product CRLs name their issuer without the `OU=IT` that the CA certificates carry: the key decides."""
    root, _k, ik, _ica = world
    r = _add(root, _crl(ik, issuer="Test Issuing CA (other spelling)", revoked=[(0x77, None)]))
    assert r["issuer_name_bound"] is False and r["verified_with"] == ["intermediates/test/test-ica.crt"]
    doc = json.loads((root / LIST).read_text())
    assert doc["revoked"][0]["issuer_name_sha256"] is None and doc["names"] == {}
    r = _check(root, ek, _leaf(ek, ik, serial=0x77))
    assert not r.ok and any("was revoked by its issuer" in p for p in r.problems), r.problems
    assert _check(root, ek, _leaf(ek, ik, serial=0x78)).ok, "the list can be read, so any other certificate passes"


@pytest.mark.parametrize("kind", ["UTF8String", "PrintableString", "BMPString"])
@pytest.mark.parametrize("serial", [0x77, 0x78])
def test_a_name_of_several_parts_in_one_set_is_the_same_in_each_text_type(world, ek, kind, serial):
    """The text type changes DER's order inside the SET, and with it the name read as RFC 4514 text."""
    root, k, _ik, _ica = world
    key = ec.generate_private_key(ec.SECP256R1())

    def name(kind) -> x509.Name:
        return x509.Name([x509.RelativeDistinguishedName([x509.NameAttribute(NameOID.COMMON_NAME, "CA", _type=x509.name._ASN1Type[kind]),
                                                          x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Vendor"), x509.NameAttribute(NameOID.LOCALITY_NAME, "X")])])

    def cert(subject, issuer, pub, signer, **kw):
        c = _cert("CA", "CA", pub, signer, **kw)
        b = x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(pub).serial_number(c.serial_number)
        b = b.not_valid_before(c.not_valid_before_utc).not_valid_after(c.not_valid_after_utc)
        for e in c.extensions:
            b = b.add_extension(e.value, critical=e.critical)
        return b.sign(signer, hashes.SHA256())
    _store_file(root, "physical/test/one-set.crt", cert(name("UTF8String"), name("UTF8String"), key.public_key(), key))
    entry = x509.RevokedCertificateBuilder().serial_number(0x77).revocation_date(NOW - dt.timedelta(days=2)).build()
    crl = (x509.CertificateRevocationListBuilder().issuer_name(name("UTF8String")).last_update(NOW - dt.timedelta(days=1))
           .next_update(NOW + dt.timedelta(days=30)).add_revoked_certificate(entry).sign(key, hashes.SHA256()))
    assert _add(root, crl)["issuer_name_bound"] is True
    r = _check(root, ek, cert(x509.Name([]), name(kind), ek[0].public_key(), key, ca=False, leaf=True, serial=serial).public_bytes(DER))
    assert r.ok is (serial == 0x78) and (r.ok or any(p.startswith("EK certificate was revoked") for p in r.problems)), r.problems


def test_add_crl_refuses_an_issuer_key_the_verifier_cannot_use(world):
    from cryptography.hazmat.primitives.asymmetric import ed25519

    root, *_ = world
    ed = ed25519.Ed25519PrivateKey.generate()
    edca = (x509.CertificateBuilder().subject_name(_name("Ed CA")).issuer_name(_name("Ed CA"))
            .public_key(ed.public_key()).serial_number(9).not_valid_before(NOW - dt.timedelta(days=1))
            .not_valid_after(NOW + dt.timedelta(days=99))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True).sign(ed, None))
    _store_file(root, "physical/test/ed-root.crt", edca)
    crl = (x509.CertificateRevocationListBuilder().issuer_name(_name("Ed CA")).last_update(NOW - dt.timedelta(days=2))
           .next_update(NOW + dt.timedelta(days=9)).sign(ed, None))
    _refused(root, crl, "the verifier reads only RSA and EC issuer keys")


def test_a_pem_crl_under_another_label_is_read(world):
    """ST serves its CRLs as PEM labeled `root.crl`."""
    root, k, _ik, _ica = world
    pem = _crl(k).public_bytes(serialization.Encoding.PEM).replace(b"X509 CRL", b"root.crl")
    assert _add(root, pem)["entries"] == 1


def _refused(root, crl, text, **kw):
    before = (root / LIST).read_bytes() if (root / LIST).exists() else None
    with pytest.raises(tool.Refused, match=text):
        _add(root, crl, **kw)
    assert ((root / LIST).read_bytes() if (root / LIST).exists() else None) == before


def test_add_crl_refuses_a_crl_no_stored_key_signed(world):
    root, *_ = world
    _refused(root, _crl(ec.generate_private_key(ec.SECP256R1())), "no stored CA verifies its signature")


@pytest.mark.parametrize("oid", ["2.5.29.18", "2.5.29.46", "1.3.6.1.5.5.7.1.1"])
def test_add_crl_refuses_an_empty_list_rfc_5280_forbids_with_every_cryptography_release(world, oid):
    """Nations Technologies' and NSING's CRLs carry an issuer alternative name `30 00` (no name, RFC 5280 asks for at
    least one): cryptography 51 refuses their extensions and 50 reads them, so the stored list depended on the release
    (CI's 51 against the 50 it was made with). The tool now refuses them itself."""
    root, k, *_ = world
    empty = x509.UnrecognizedExtension(x509.ObjectIdentifier(oid), b"\x30\x00")
    _refused(root, _crl(k, extensions=[(empty, False)]), "extension is an empty list")


def test_control_a_crl_with_an_issuer_alternative_name_is_read(world):
    root, k, *_ = world
    ian = x509.IssuerAlternativeName([x509.UniformResourceIdentifier("http://example.invalid/")])
    assert _add(root, _crl(k, extensions=[(ian, False)]))["entries"] == 1


# --- E-239: NULL parameters of an ECDSA algorithm (Intel's OnDie root CRL) ------------------------------------------
_ECDSA_SHA256 = bytes.fromhex("06082a8648ce3d040302")
_ECDSA_SHA384 = bytes.fromhex("06082a8648ce3d040303")


def _tlv(tag: int, content: bytes) -> bytes:
    n = len(content)
    if n < 0x80:
        return bytes([tag, n]) + content
    size = n.to_bytes((n.bit_length() + 7) // 8, "big")
    return bytes([tag, 0x80 | len(size)]) + size + content


def _with_null_parameters(crl, signer, *, inner=True, outer=True, resign=True, outer_oid=_ECDSA_SHA256,
                          parameters=b"\x05\x00", issuer_header=None, outer_header=None, unused=0):
    """The CRL re-encoded as Intel's OnDie root CRL is: ecdsa-with-SHA256 followed by NULL parameters in the TBS's
    signature field (`inner`) and/or in the CRL's signatureAlgorithm (`outer`), the TBS signed again unless `resign` is
    False (then the signature is the one made over the strict TBS). Built here, not with the tool's own encoder."""
    der = crl.public_bytes(DER)
    _, c0, _c1, _ = ekcert._der_element(der, 0)
    _, t0, t1, tbs_end = ekcert._der_element(der, c0)
    _, _, _, alg_end = ekcert._der_element(der, tbs_end)
    _, b0, b1, _ = ekcert._der_element(der, alg_end)
    fields, pos = [], t0
    while pos < t1:
        nxt = ekcert._der_element(der, pos)[3]
        fields.append(der[pos:nxt])
        pos = nxt
    assert fields[1] == _tlv(0x30, _ECDSA_SHA256)
    if inner:
        fields[1] = _tlv(0x30, _ECDSA_SHA256 + parameters)
    if issuer_header is not None:                        # a longer header than DER allows, inside a field
        fields[2] = issuer_header(len(fields[2]) - 2) + fields[2][2:]
    tbs = _tlv(0x30, b"".join(fields))
    sig = signer.sign(tbs, ec.ECDSA(hashes.SHA256())) if resign else der[b0 + 1:b1]
    alg = _tlv(0x30, outer_oid + (parameters if outer else b""))
    body = tbs + alg + _tlv(0x03, bytes([unused]) + sig)
    return outer_header(len(body)) + body if outer_header else _tlv(0x30, body)


@pytest.mark.parametrize("inner, outer", [(True, True), (True, False), (False, True)])
def test_a_crl_whose_one_defect_is_null_ecdsa_parameters_is_read(world, ek, inner, outer):
    """Intel's OnDie root CRL carries NULL after ecdsa-with-SHA384 (RFC 5758 forbids it): strict parsers refuse it, so
    the CRL of the root above Intel's PTT chains was not read (KI-145 (1)). It is read now, its signature checked over
    its own bytes, and its entries count like any other."""
    root, k, ik, _ica = world
    crl = _crl(k, revoked=[(0x5001, x509.ReasonFlags.key_compromise)])
    raw = _with_null_parameters(crl, k, inner=inner, outer=outer)
    with pytest.raises(ValueError):
        x509.load_der_x509_crl(raw)                      # strict parsers refuse it
    r = _add(root, raw)
    assert r["entries"] == 1 and r["encoding"] == tool.NULL_PARAMETERS_NOTE
    assert r["sha256"] == hashlib.sha256(raw).hexdigest()    # the fetched bytes, not the copy
    res = _check(root, ek, _leaf(ek, ik))
    assert not res.ok and any("reason: key_compromise" in p for p in res.problems), res.problems


def test_a_null_parameter_crl_is_checked_over_its_own_bytes_not_over_the_copy(world):
    """A signature made over the strict TBS (the copy the tool parses) does not verify the CRL that was fetched."""
    root, k, *_ = world
    _refused(root, _with_null_parameters(_crl(k), k, resign=False), "no stored CA verifies its signature")


def test_a_null_parameter_crl_whose_two_algorithms_differ_is_refused(world):
    root, k, *_ = world
    _refused(root, _with_null_parameters(_crl(k), k, outer_oid=_ECDSA_SHA384), "does not parse strictly")


def test_a_null_parameter_crl_with_another_defect_is_refused(world):
    root, k, *_ = world
    raw = _with_null_parameters(_crl(k), k)
    _refused(root, raw + b"\x00", "does not parse strictly")


@pytest.mark.parametrize("damage, why", [
    ({"parameters": b"\x02\x01\x00"}, "other parameters than NULL"),
    ({"unused": 1}, "a BIT STRING signature with unused bits"),
    ({"outer_header": lambda n: b"\x30\x83" + n.to_bytes(3, "big")}, "a longer outer header than DER allows (RV39-1)"),
    ({"issuer_header": lambda n: b"\x30\x81" + bytes([n])}, "a longer header inside a field: the copy fails too"),
])
def test_a_null_parameter_crl_with_one_more_defect_is_refused(world, damage, why):
    """Review RV39-4: only the NULL parameters are undone; any other defect, also one the hand walk lets through and
    the strict parser then finds in the copy, refuses the CRL."""
    root, k, *_ = world
    _refused(root, _with_null_parameters(_crl(k), k, **damage), "does not parse strictly")


def test_the_real_on_die_root_crl_is_read_and_verified_with_the_on_die_root():
    doc = json.loads((ROOTS / LIST).read_text())
    rec = [c for c in doc["crls"] if c["url"] == "https://tsci.intel.com/content/OnDieCA/crls/OnDie_CA.crl"]
    assert len(rec) == 1 and rec[0]["verified_with"] == ["physical/intel/OnDie_CA_RootCA_Certificate.cer"]
    assert (rec[0]["entries"], rec[0]["crl_number"], rec[0]["encoding"]) == (0, "2", tool.NULL_PARAMETERS_NOTE)
    assert [c["url"] for c in doc["crls"] if "encoding" in c] == [rec[0]["url"]]


def test_add_crl_refuses_a_delta_crl(world):
    root, k, *_ = world
    _refused(root, _crl(k, extensions=[(x509.DeltaCRLIndicator(1), True)]), "delta CRL")


def test_add_crl_refuses_an_indirect_or_partial_crl(world):
    root, k, *_ = world
    idp = x509.IssuingDistributionPoint(None, None, False, False, None, True, False)
    _refused(root, _crl(k, extensions=[(idp, True)]), "indirect")
    some = x509.IssuingDistributionPoint(None, None, False, False, frozenset({x509.ReasonFlags.key_compromise}), False,
                                         False)
    _refused(root, _crl(k, extensions=[(some, True)]), "partial by reason")
    other = x509.CertificateIssuer([x509.DirectoryName(_name("Someone Else"))])
    _refused(root, _crl(k, entry_extensions=[(other, True)]), "names another certificate issuer")


def test_add_crl_refuses_an_unknown_critical_extension(world):
    root, k, *_ = world
    unknown = x509.UnrecognizedExtension(x509.ObjectIdentifier("1.3.6.1.4.1.99999.1"), b"\x05\x00")
    _refused(root, _crl(k, extensions=[(unknown, True)]), "unknown critical extension")
    _refused(root, _crl(k, entry_extensions=[(unknown, True)]), "entry carries an unknown critical extension")


def test_add_crl_refuses_a_crl_dated_after_its_fetch_date(world):
    root, k, *_ = world
    _refused(root, _crl(k, last=NOW - dt.timedelta(days=2)), "after the fetch date",
             fetched=(NOW - dt.timedelta(days=10)).date().isoformat())


def test_add_crl_refuses_an_older_crl_or_the_same_crl_again(world):
    root, k, *_ = world
    new = _crl(k, last=NOW - dt.timedelta(days=1), number=2)
    _add(root, new)
    _refused(root, _crl(k, last=NOW - dt.timedelta(days=9)), "older than the stored CRL")
    _refused(root, new, "already stored", url="http://example.invalid/mirror.crl")


def test_add_crl_refuses_what_is_not_one_crl(world):
    root, k, ik, ica = world
    _refused(root, ica.public_bytes(DER), "does not parse strictly")
    two = _crl(k).public_bytes(serialization.Encoding.PEM) * 2
    _refused(root, two, "exactly one PEM block")
