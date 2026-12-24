"""E-232: TPM issuing CAs stored from outside the TrustedTpm package, and tools/tpm_roots.py add-intermediate.

The package lacks newer issuing CAs of Infineon (OPTIGA TPM 2.0 CAs 059 to 087, ECC Manufacturing CA 021) and ST
(STSAFE CAs 20 and 21, an ECC384 CA). A TPM rarely stores its issuing CA in its NV indices, so an EK certificate from
such a TPM found no path: a false `not_met`. The 30 certificates were fetched from the makers' own addresses and match
the fingerprints a second source lists (loicsikidi/tpm-ca-certificates v0.11.2). They add no trust: each is issued by
an anchor that is already stored.

UNIT level: no real EK certificate of such a TPM is checked. Record: evidence/fixes/tpm-intermediates/README.md.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import shutil
import sys
import types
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
FETCHED = "2026-12-16"
# The tool judges a CA on its fetch date, and the verifier on the day of the run: throw-away certificates start before
# the fixed fetch date, so they are valid on both, whatever day the tests run (they failed from 2026-12-18 on).
FETCHED_AT = dt.datetime(2026, 12, 16, tzinfo=dt.timezone.utc)
DER = serialization.Encoding.DER
NOW = dt.datetime.now(dt.timezone.utc)
EK_EKU = x509.ObjectIdentifier("2.23.133.8.1")

_spec = importlib.util.spec_from_file_location("tpm_roots_tool_e232", REPO / "tools" / "tpm_roots.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

# The 30 issuing CAs of E-232: file -> (subject CN, issuing anchor file).
INFINEON = [f"OptigaEccMfrCA{n}.crt" for n in ("021", "059", "066", "071", "074", "075", "077", "078", "081", "084",
                                                "085", "086", "087")] + \
           [f"OptigaRsaMfrCA{n}.crt" for n in ("059", "066", "071", "074", "075", "077", "078", "081", "084", "085",
                                                "086", "087")]
STMICRO = ["stmtpmecc384int03.crt", "stsafetpmeccint20.crt", "stsafetpmeccint21.crt", "stsafetpmrsaint20.crt",
           "stsafetpmrsaint21.crt"]
E232_FILES = sorted([f"intermediates/infineon/{f}" for f in INFINEON] + [f"intermediates/stmicro/{f}" for f in STMICRO])
# The issuing CAs of E-915, from the address that AMD's EK certificates name (KI-548; tests/test_ek_not_strict_der.py uses them).
E915_FILES = sorted(f"intermediates/amd/{f}" for f in (
    "AMD-fTPM-RSA-ICA-CZFamily-01F7DE3D30F15BE252C0AFCC1A0A562C.crt", "AMD-fTPM-RSA-ICA-RVFamily-7ABAE76EBBA151415337F49A77CB1C3E.crt", "AMD-fTPM-RSA-ICA-SSPFamily-8F557BF02FBA534642DF289FF945CD40.crt",
    "AMD-fTPM-RSA-ICA-STFamily-1EEA5C967B0557D56AC61D4EE4DB235C.crt", "AMD-fTPM-RSA-ICA-ZPFamily-2BDEA5B81C045B536EE60CA3653E4B1B.crt", "AMD-fTPM-RSA-TPMINTRM-83F3AC1A6FBB594759712561229ACFB6.crt"))
E915_FETCHED = "2026-12-24"
FROM_OUTSIDE = sorted(E232_FILES + E915_FILES)


def _index(root: Path = ROOTS) -> dict:
    return json.loads((root / "index.json").read_text())


def _write_index(root: Path, idx: dict) -> None:
    (root / "index.json").write_text(json.dumps(idx, indent=1) + "\n")


def _verifier_store(root: Path) -> ekcert.TrustStore:
    """The trust set as the verifier loads it (`--trust-physical-dir` and `--physical-intermediates-dir`)."""
    st = ekcert.TrustStore()
    st.add_dir(root / "physical", "physical")
    st.add_dir(root / "intermediates", "physical", as_intermediate=True)
    st.verify_lenient()
    return st


def _spki(cert: x509.Certificate) -> bytes:
    return cert.public_key().public_bytes(DER, serialization.PublicFormat.SubjectPublicKeyInfo)


def _without_e232(tmp_path: Path) -> Path:
    """A copy of data/tpm-roots without the 30 E-232 intermediates, as origin/dev had it."""
    dst = tmp_path / "tpm-roots"
    shutil.copytree(ROOTS, dst)
    idx = _index(dst)
    for e in [e for e in idx["files"] if "source" in e and e["kind"] == "intermediates"]:
        (dst / e["file"]).unlink()
    idx["files"] = [e for e in idx["files"] if not ("source" in e and e["kind"] == "intermediates")]
    _write_index(dst, idx)
    return dst


# --- a. the stored certificates ---------------------------------------------------------------------------------------
def test_all_from_outside_the_package_are_stored_and_pinned():
    entries = {e["file"]: e for e in _index()["files"] if "source" in e and e["kind"] == "intermediates"}
    assert sorted(entries) == FROM_OUTSIDE
    for f, e in entries.items():
        raw = (ROOTS / f).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == e["sha256"], f
        if f in E915_FILES:                                     # AMD's certificates name them over http; the anchor's signature decides
            assert e["source"]["fetched"] == E915_FETCHED and e["source"]["url"].startswith("http://"), f
            assert e["source"].get("listed_sha256") in (e["sha256"], None), f         # no second source lists two of them
        else:
            assert e["source"]["fetched"] == FETCHED and e["source"]["url"].startswith("https://"), f
            assert e["source"]["listed_sha256"] == e["sha256"], f   # stored as fetched: DER, the listed fingerprint
        assert e["vendor"] == f.split("/")[1]


def test_the_urls_are_the_makers_own():
    """Infineon's and ST's own servers; ST's ECC384 CA comes from GlobalSign, which runs ST's TPM ECC root (the package
    stores GlobalSign's TPM roots under stmicro/ too)."""
    hosts = {"infineon": {"pki.infineon.com"}, "stmicro": {"sw-center.st.com", "secure.globalsign.com"}, "amd": {"ftpm.amd.com"}}
    for e in _index()["files"]:
        if "source" in e and e["kind"] == "intermediates":
            assert e["source"]["url"].split("/")[2] in hosts[e["vendor"]], e["file"]


@pytest.mark.parametrize("f", E232_FILES)
def test_each_is_issued_by_the_stored_anchor_it_names(f):
    e = next(e for e in _index()["files"] if e["file"] == f)
    anchor_entry = next(a for a in _index()["files"] if a["file"] == e["source"]["issued_by"])
    assert anchor_entry["kind"] == "physical" and "source" not in anchor_entry   # an anchor of the signed package
    st = ekcert.TrustStore()
    st.add_file(ROOTS / anchor_entry["file"], "physical", label=anchor_entry["file"])
    cert = ekcert.load_certificate((ROOTS / f).read_bytes())
    assert st.anchors[0].issues(cert)
    problems, _ = ekcert._strict_issuer_problems(cert, 0, NOW, child_not_before=NOW)
    assert problems == [], problems
    assert not ekcert._strict_dice(cert)


def test_no_key_is_stored_twice():
    keys = {}
    for e in _index()["files"]:
        try:
            cert = ekcert.load_certificate((ROOTS / e["file"]).read_bytes())
        except ValueError:
            continue
        keys.setdefault(_spki(cert), []).append(e["file"])
    for f in E232_FILES:
        cert = ekcert.load_certificate((ROOTS / f).read_bytes())
        assert keys[_spki(cert)] == [f]


def test_the_verifier_loads_them_as_strict_intermediates():
    subjects = {c.subject.rfc4514_string() for c in _verifier_store(ROOTS).intermediates}
    for f in E232_FILES:
        assert ekcert.load_certificate((ROOTS / f).read_bytes()).subject.rfc4514_string() in subjects, f


def test_no_anchor_is_added(tmp_path):
    """They change the paths the verifier can find, not what it trusts."""
    assert len(_verifier_store(ROOTS).anchors) == len(_verifier_store(_without_e232(tmp_path)).anchors)


def test_each_goes_in_again_through_the_tool(tmp_path):
    """A copy without them takes each one back through add-intermediate, with the same entry."""
    root = _without_e232(tmp_path)
    stored = {e["file"]: e for e in _index()["files"] if e["file"] in E232_FILES}
    for f in E232_FILES:
        e = stored[f]
        got = tool.add_intermediate(root, (ROOTS / f).read_bytes(), e["vendor"], e["source"]["url"], FETCHED,
                                    e["source"]["listed_sha256"], e["source"]["note"], Path(f).name)
        assert got == e


# --- b. what they change, end to end with throw-away keys -------------------------------------------------------------
def _name(cn: str) -> x509.Name:
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)]) if cn else x509.Name([])


def _ku(cert_sign: bool, key_encipherment: bool = False) -> x509.KeyUsage:
    return x509.KeyUsage(False, False, key_encipherment, False, False, cert_sign, cert_sign, False, False)


def _cert(subject, issuer, pub, signer, *, ca=True, key_usage=None, eku=None, pathlen=None, extra=(),
          not_before=None, not_after=None, san=False):
    b = (x509.CertificateBuilder().subject_name(_name(subject)).issuer_name(_name(issuer)).public_key(pub)
         .serial_number(x509.random_serial_number())
         .not_valid_before(not_before or FETCHED_AT - dt.timedelta(days=1))
         .not_valid_after(not_after or NOW + dt.timedelta(days=3650)))
    if ca is not None:
        b = b.add_extension(x509.BasicConstraints(ca=ca, path_length=pathlen), critical=True)
    if key_usage is not None:
        b = b.add_extension(key_usage, critical=True)
    if eku:
        b = b.add_extension(x509.ExtendedKeyUsage(eku), critical=False)
    if san:
        b = b.add_extension(x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
            x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "id:49465800"),
            x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.2"), "tgos-sim"),
            x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.3"), "id:00010000")]))]), critical=True)
    for ext, critical in extra:
        b = b.add_extension(ext, critical=critical)
    return b.sign(signer, hashes.SHA256())


@pytest.fixture(scope="module")
def ek():
    key = rsa.generate_private_key(65537, 2048)
    return key, s.parse_public(S._public_area(key, True))


@pytest.fixture
def world(tmp_path):
    """A copy of the trust set plus one synthetic package anchor `Test Vendor Root` (no own source), its key `k`."""
    root = _without_e232(tmp_path)
    k = ec.generate_private_key(ec.SECP256R1())
    anchor = _cert("Test Vendor Root", "Test Vendor Root", k.public_key(), k, key_usage=_ku(True))
    p = root / "physical" / "test" / "test-root.crt"
    p.parent.mkdir(parents=True)
    p.write_bytes(anchor.public_bytes(DER))
    idx = _index(root)
    idx["files"].append({"file": "physical/test/test-root.crt", "vendor": "test", "kind": "physical",
                         "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "subject": "CN=Test Vendor Root",
                         "lenient": False, "not_after": None})
    _write_index(root, idx)
    return root, k


def _ica(k, *, subject="Test Issuing CA 087", issuer="Test Vendor Root", **kw):
    ik = ec.generate_private_key(ec.SECP256R1())
    args = {"key_usage": _ku(True)}
    args.update(kw)
    return ik, _cert(subject, issuer, ik.public_key(), k, **args)


def _add(root, cert_or_raw, name="test-ica.crt", **kw):
    raw = cert_or_raw if isinstance(cert_or_raw, bytes) else cert_or_raw.public_bytes(DER)
    return tool.add_intermediate(root, raw, "test", "https://example.invalid/ica.crt", FETCHED, name=name, **kw)


def test_an_ek_certificate_finds_its_path_only_once_its_issuing_ca_is_stored(world, ek):
    root, k = world
    ik, ica = _ica(k)
    leaf = _cert("", "Test Issuing CA 087", ek[0].public_key(), ik, ca=False, key_usage=_ku(False, True),
                 eku=[EK_EKU], san=True)
    before = ekcert.validate_ek_certificate(leaf.public_bytes(DER), ek[1], _verifier_store(root))
    assert not before.ok and before.trust == "untrusted"            # the false not_met of a TPM that sends no chain
    e = _add(root, ica)
    assert e["source"]["issued_by"] == "physical/test/test-root.crt" and e["kind"] == "intermediates"
    after = ekcert.validate_ek_certificate(leaf.public_bytes(DER), ek[1], _verifier_store(root))
    assert after.ok and after.trust == "physical" and not after.problems, after.problems


# --- c. refusals: nothing is written ----------------------------------------------------------------------------------
def _refused(root, raw_or_cert, text, **kw):
    before = _index(root)
    with pytest.raises(tool.Refused, match=text):
        _add(root, raw_or_cert, **kw)
    assert _index(root) == before and not (root / "intermediates" / "test").exists()


def test_refuses_a_ca_no_stored_anchor_issues(world):
    root, _k = world
    _ik, ica = _ica(ec.generate_private_key(ec.SECP256R1()))            # right issuer name, another key
    _refused(root, ica, "no stored physical anchor issues it")


def test_refuses_a_ca_issued_by_a_stored_intermediate_not_by_an_anchor(world):
    """The tool ties a CA only to an anchor: one issued by a stored intermediate is refused (the tool's own limit)."""
    root, k = world
    pk, pkg_ica = _ica(k, subject="Test Package CA")
    p = root / "intermediates" / "test2" / "package-ca.crt"
    p.parent.mkdir(parents=True)
    p.write_bytes(pkg_ica.public_bytes(DER))
    idx = _index(root)
    idx["files"].append({"file": "intermediates/test2/package-ca.crt", "vendor": "test2", "kind": "intermediates",
                         "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "subject": "CN=Test Package CA",
                         "lenient": False, "not_after": None})
    _write_index(root, idx)
    _refused(root, _ica(pk, issuer="Test Package CA")[1], "no stored physical anchor issues it")


def test_refuses_an_anchor_whose_bytes_differ_from_the_index(world):
    root, k = world
    p = root / "physical" / "test" / "test-root.crt"
    idx = _index(root)
    next(e for e in idx["files"] if e["file"] == "physical/test/test-root.crt")["sha256"] = "0" * 64
    _write_index(root, idx)
    assert p.exists()
    _refused(root, _ica(k)[1], "no stored physical anchor issues it")


def test_refuses_a_self_issued_certificate(world):
    root, k = world
    _refused(root, _cert("Test Vendor Root", "Test Vendor Root", k.public_key(), k, key_usage=_ku(True)),
             "self-issued")


def test_refuses_a_certificate_that_is_not_a_ca(world):
    root, k = world
    _refused(root, _ica(k, ca=False)[1], "is not a CA")
    _refused(root, _ica(k, ca=None)[1], "lacks BasicConstraints")


def test_refuses_a_ca_without_keycertsign(world):
    root, k = world
    _refused(root, _ica(k, key_usage=_ku(False))[1], "keyCertSign")


def test_refuses_a_ca_whose_eku_does_not_allow_ek_certificates(world):
    root, k = world
    _refused(root, _ica(k, eku=[x509.oid.ExtendedKeyUsageOID.SERVER_AUTH])[1], "extended key usage")


def test_refuses_a_ca_with_an_unknown_critical_extension(world):
    root, k = world
    ext = x509.UnrecognizedExtension(x509.ObjectIdentifier("1.3.6.1.4.1.99999.1"), b"\x05\x00")
    _refused(root, _ica(k, extra=((ext, True),))[1], "unknown critical extension")


def test_refuses_a_ca_with_dice_evidence(world):
    root, k = world
    ext = x509.UnrecognizedExtension(x509.ObjectIdentifier("2.23.133.5.4.1"), b"\x30\x00")
    _refused(root, _ica(k, extra=((ext, False),))[1], "DICE")


def test_refuses_a_ca_outside_its_dates_on_the_fetch_date(world):
    root, k = world
    _refused(root, _ica(k, not_before=FETCHED_AT - dt.timedelta(days=900), not_after=FETCHED_AT - dt.timedelta(days=400))[1],
             "not currently valid")
    _refused(root, _ica(k, not_before=FETCHED_AT + dt.timedelta(days=30))[1], "not currently valid")


def test_refuses_a_fingerprint_that_does_not_match(world):
    root, k = world
    _refused(root, _ica(k)[1], "not the listed fingerprint", sha256="ab" * 32)
    _refused(root, _ica(k)[1], "64 hex digits", sha256="xyz")


def test_accepts_a_fingerprint_with_colons(world):
    root, k = world
    ica = _ica(k)[1]
    fp = hashlib.sha256(ica.public_bytes(DER)).hexdigest().upper()
    e = _add(root, ica, sha256=":".join(fp[i:i + 2] for i in range(0, 64, 2)))
    assert e["source"]["listed_sha256"] == fp.lower()


def _day(t: dt.datetime) -> dt.datetime:
    return t.replace(hour=0, minute=0, second=0, microsecond=0)


def test_refuses_a_duplicate_by_hash_and_by_key(world):
    root, k = world
    nb, na = _day(FETCHED_AT - dt.timedelta(days=1)), _day(NOW + dt.timedelta(days=3650))
    ik, _ = _ica(k)
    ica = _cert("Test Issuing CA 087", "Test Vendor Root", ik.public_key(), k, key_usage=_ku(True), not_before=nb,
                not_after=na)
    _add(root, ica)
    with pytest.raises(tool.Refused, match="same SHA-256"):
        _add(root, ica, name="again.crt")
    with pytest.raises(tool.Refused, match="same SHA-256"):                   # a PEM copy of the same certificate
        _add(root, ica.public_bytes(serialization.Encoding.PEM), name="again.pem")
    reissued = _cert("Test Issuing CA 087", "Test Vendor Root", ik.public_key(), k, key_usage=_ku(True), not_before=nb,
                     not_after=na)                                            # new serial and signature, same content
    with pytest.raises(tool.Refused, match="same public key, subject, issuer and dates"):
        _add(root, reissued, name="reissued.crt")


def test_accepts_a_renewed_copy_with_the_same_key(world):
    """Review RI-3: a CA renewed under its old key is one more candidate for the verifier, not a duplicate."""
    root, k = world
    ik, ica = _ica(k)
    _add(root, ica)
    renewed = _cert("Test Issuing CA 087", "Test Vendor Root", ik.public_key(), k, key_usage=_ku(True),
                    not_after=NOW + dt.timedelta(days=4000))
    e = _add(root, renewed, name="renewed.crt")
    assert e["file"] == "intermediates/test/renewed.crt"


def test_refuses_a_ca_whose_key_is_a_stored_anchor(world):
    root, k = world
    cross = _cert("Test Vendor Root", "Test Vendor Root Old", k.public_key(), k, key_usage=_ku(True))
    with pytest.raises(tool.Refused):
        _add(root, cross)
    cross2 = _cert("Test Cross CA", "Test Vendor Root", k.public_key(), k, key_usage=_ku(True))
    _refused(root, cross2, "its key is the stored anchor")


def test_accepts_a_ca_with_path_length_zero(world):
    """The CA sits directly above the EK certificate: pathLenConstraint 0 is enough (below=0)."""
    root, k = world
    _add(root, _ica(k, pathlen=0)[1])


def test_refuses_a_ca_under_an_anchor_that_is_not_valid_on_the_fetch_date(tmp_path):
    """Review RI-4: the verifier refuses every path through an expired anchor, so a CA under it is useless."""
    root = _without_e232(tmp_path)
    k = ec.generate_private_key(ec.SECP256R1())
    anchor = _cert("Old Vendor Root", "Old Vendor Root", k.public_key(), k, key_usage=_ku(True),
                   not_before=FETCHED_AT - dt.timedelta(days=4000), not_after=FETCHED_AT - dt.timedelta(days=10))
    p = root / "physical" / "test" / "old-root.crt"
    p.parent.mkdir(parents=True)
    p.write_bytes(anchor.public_bytes(DER))
    idx = _index(root)
    idx["files"].append({"file": "physical/test/old-root.crt", "vendor": "test", "kind": "physical",
                         "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "subject": "CN=Old Vendor Root",
                         "lenient": False, "not_after": None})
    _write_index(root, idx)
    _refused(root, _ica(k, issuer="Old Vendor Root")[1], "not valid on the fetch date")


def test_a_fetch_date_after_today_is_refused(world):
    """Review RI-2: the fetch date is the clock of the checks; it cannot lie in the future."""
    root, k = world
    tomorrow = (dt.datetime.now(dt.timezone.utc) + dt.timedelta(days=1)).strftime("%Y-%m-%d")
    before = _index(root)
    with pytest.raises(tool.Refused, match="after today"):
        tool.add_intermediate(root, _ica(k)[1].public_bytes(DER), "test", "https://example.invalid/", tomorrow)
    assert _index(root) == before


@pytest.mark.parametrize("bad", ["2026-13-45", "2026-02-30", "0000-01-01", "16.12.2026", "2999-01-01", None])
def test_a_bad_or_future_fetch_date_is_refused_not_a_crash(world, bad):
    """Review RI-1 and RI-2, for both commands."""
    root, k = world
    with pytest.raises(tool.Refused):
        tool.add_intermediate(root, _ica(k)[1].public_bytes(DER), "test", "https://example.invalid/", bad)
    with pytest.raises(tool.Refused):
        tool.add_anchor(root, _cert("Test Vendor Root", "Test Vendor Root", k.public_key(), k,
                                    key_usage=_ku(True)).public_bytes(DER), "test", "https://example.invalid/", bad)


def test_refuses_a_stored_e232_certificate_again(tmp_path):
    root = tmp_path / "tpm-roots"
    shutil.copytree(ROOTS, root)
    with pytest.raises(tool.Refused, match="same SHA-256"):
        tool.add_intermediate(root, (ROOTS / E232_FILES[0]).read_bytes(), "infineon", "https://example.invalid/x",
                              FETCHED, name="copy.crt")


def test_refuses_garbage_two_certificates_bad_vendor_and_bad_date(world):
    root, k = world
    _refused(root, b"not a certificate", "strictly")
    pem = _ica(k)[1].public_bytes(serialization.Encoding.PEM)
    _refused(root, pem + pem, "exactly one")
    with pytest.raises(tool.Refused, match="vendor"):
        tool.add_intermediate(root, _ica(k)[1].public_bytes(DER), "../x", "https://example.invalid/", FETCHED)
    with pytest.raises(tool.Refused, match="YYYY-MM-DD"):
        tool.add_intermediate(root, _ica(k)[1].public_bytes(DER), "test", "https://example.invalid/", "16.12.2026")


@pytest.mark.parametrize("name", ["../../physical/test/x.crt", "/etc/x.crt"])
def test_the_name_cannot_leave_the_vendor_directory(world, name):
    root, k = world
    e = _add(root, _ica(k)[1], name=name)
    assert e["file"].startswith("intermediates/test/") and "/" not in e["file"][len("intermediates/test/"):]


def test_an_existing_file_is_never_overwritten(world):
    root, k = world
    p = root / "intermediates" / "test" / "taken.crt"
    p.parent.mkdir(parents=True)
    p.write_bytes(b"keep")
    with pytest.raises(tool.Refused, match="exists"):
        _add(root, _ica(k)[1], name="taken.crt")
    assert p.read_bytes() == b"keep"


def test_a_new_anchor_cannot_tie_itself_to_an_e232_intermediate(world):
    """add-anchor ties a root to the package only through intermediates WITHOUT their own source (D-044)."""
    root, k = world
    _add(root, _ica(k)[1])
    idx = _index(root)
    idx["files"] = [e for e in idx["files"] if e["file"] != "physical/test/test-root.crt"]
    _write_index(root, idx)
    (root / "physical" / "test" / "test-root.crt").unlink()
    raw = _cert("Test Vendor Root", "Test Vendor Root", k.public_key(), k, key_usage=_ku(True)).public_bytes(DER)
    with pytest.raises(tool.Refused, match="verifies no stored intermediate"):
        tool.add_anchor(root, raw, "test", "https://example.invalid/root", FETCHED, name="test-root2.crt")


# --- d. a package refresh keeps and re-checks them --------------------------------------------------------------------
def _simulate_package_rewrite(root: Path, *, drop_anchor: str | None = None) -> None:
    idx = _index(root)
    for e in [e for e in idx["files"] if "source" in e]:
        (root / e["file"]).unlink()
    idx["files"] = [e for e in idx["files"] if "source" not in e]
    if drop_anchor:
        (root / drop_anchor).unlink()
        idx["files"] = [e for e in idx["files"] if e["file"] != drop_anchor]
    _write_index(root, idx)


def test_save_anchors_still_saves_only_anchors(tmp_path):
    root = tmp_path / "tpm-roots"
    shutil.copytree(ROOTS, root)
    saved, lost = tool.save_anchors(root)
    assert [e["kind"] for e, _ in saved] == ["physical", "physical"] and lost == []
    saved, lost = tool.save_supplementary(root)
    assert sorted(e["file"] for e, _ in saved if e["kind"] == "intermediates") == FROM_OUTSIDE and lost == []


def test_all_survive_a_refresh(tmp_path):
    root = tmp_path / "tpm-roots"
    shutil.copytree(ROOTS, root)
    before = {e["file"]: e for e in _index(root)["files"] if "source" in e}
    saved, _ = tool.save_supplementary(root)
    _simulate_package_rewrite(root)
    kept, dropped = tool.restore_anchors(root, saved)
    assert dropped == [] and sorted(kept) == sorted(before)
    after = {e["file"]: e for e in _index(root)["files"] if "source" in e}
    assert after == before


@pytest.mark.parametrize("damage", [lambda src: src.pop("url"), lambda src: src.pop("fetched"),
                                    lambda src: src.update(fetched="2026-02-30"), lambda src: src.update(url=None)],
                         ids=["no-url", "no-fetched", "bad-date", "url-none"])
def test_a_malformed_saved_entry_is_dropped_not_a_crash(tmp_path, damage):
    """Review RI-1: restore runs after the package rewrite deleted the trust set; it must not raise."""
    root = tmp_path / "tpm-roots"
    shutil.copytree(ROOTS, root)
    saved, _ = tool.save_supplementary(root)
    victim = next(e for e, _ in saved if e["file"] == E232_FILES[0])
    damage(victim["source"])
    _simulate_package_rewrite(root)
    kept, dropped = tool.restore_anchors(root, saved)
    assert [d.split(":")[0] for d in dropped] == [E232_FILES[0]] and len(kept) == len(FROM_OUTSIDE) + 2 - 1


def test_an_import_that_fails_puts_the_trust_set_back(tmp_path, monkeypatch):
    data = tmp_path / "tpm-roots"
    shutil.copytree(ROOTS, data)
    before = {p.relative_to(data).as_posix(): p.read_bytes() for p in data.rglob("*") if p.is_file()}
    cab = tmp_path / "TrustedTpm.cab"
    cab.write_bytes(b"fake cab")

    def run(cmd, check):
        (Path(cmd[3]) / "version.txt").write_text("TrustedTpm\n17-November-2026\n")
        return types.SimpleNamespace(returncode=0)

    def boom(*_a, **_k):
        raise RuntimeError("restore failed")
    monkeypatch.setattr(tool, "DATA", data)
    monkeypatch.setattr(tool.subprocess, "run", run)
    monkeypatch.setattr(tool, "restore_anchors", boom)
    with pytest.raises(RuntimeError):
        tool.cmd_import(types.SimpleNamespace(cab=str(cab), sha256=hashlib.sha256(cab.read_bytes()).hexdigest(),
                                              signature_note="test", include_microsoft_intermediates=False))
    after = {p.relative_to(data).as_posix(): p.read_bytes() for p in data.rglob("*") if p.is_file()}
    assert after == before


def test_one_whose_anchor_left_the_package_is_dropped(tmp_path):
    root = tmp_path / "tpm-roots"
    shutil.copytree(ROOTS, root)
    saved, _ = tool.save_supplementary(root)
    _simulate_package_rewrite(root, drop_anchor="physical/stmicro/STSAFE_ECC_Root_CA_02.cer")
    kept, dropped = tool.restore_anchors(root, saved)
    gone = ["intermediates/stmicro/stsafetpmeccint20.crt", "intermediates/stmicro/stsafetpmeccint21.crt"]
    assert sorted(d.split(":")[0] for d in dropped) == gone
    assert all("no stored physical anchor issues it" in d for d in dropped)
    assert not any((root / f).exists() for f in gone)
    assert len(kept) == len(FROM_OUTSIDE) + 2 - 2


def test_import_trustedtpm_keeps_and_prints_them_end_to_end(tmp_path, monkeypatch, capsys):
    data = tmp_path / "tpm-roots"
    shutil.copytree(ROOTS, data)
    pkg = tmp_path / "pkg"
    pkg.mkdir()
    (pkg / "version.txt").write_text("TrustedTpm\n17-November-2026\n")
    for e in _index(data)["files"]:
        if "source" in e:
            continue
        kind = "RootCA" if e["kind"] == "physical" else "IntermediateCA"
        dst = pkg / e["vendor"].upper() / kind / Path(e["file"]).name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(data / e["file"], dst)
    tampered = data / E232_FILES[0]
    tampered.write_bytes(tampered.read_bytes() + b"\0")
    cab = tmp_path / "TrustedTpm.cab"
    cab.write_bytes(b"fake cab")

    def run(cmd, check):
        shutil.copytree(pkg, cmd[3], dirs_exist_ok=True)
        return types.SimpleNamespace(returncode=0)
    monkeypatch.setattr(tool, "DATA", data)
    monkeypatch.setattr(tool.subprocess, "run", run)
    tool.cmd_import(types.SimpleNamespace(cab=str(cab), sha256=hashlib.sha256(cab.read_bytes()).hexdigest(),
                                          signature_note="test", include_microsoft_intermediates=False))
    out = capsys.readouterr().out
    assert f"DROPPED intermediate from outside the package: {E232_FILES[0]}" in out
    kept = sorted(e["file"] for e in _index(data)["files"] if "source" in e and e["kind"] == "intermediates")
    assert kept == [f for f in FROM_OUTSIDE if f != E232_FILES[0]]
    assert out.count("kept intermediate from outside the package") == len(FROM_OUTSIDE) - 1
    assert out.count("kept anchor from outside the package") == 2
    disk = sorted(p.relative_to(data).as_posix() for sub in ("physical", "intermediates")
                  for p in (data / sub).rglob("*") if p.is_file())
    assert disk == sorted(e["file"] for e in _index(data)["files"])


def test_anchors_are_restored_before_the_intermediates_they_issue(world):
    """An intermediate from outside the package under an anchor from outside the package (D-044) comes back after a
    refresh even when the index lists it first."""
    root, k = world
    # make the synthetic anchor one with its own source: it must verify a package intermediate (no source)
    _pk, pkg_ica = _ica(k, subject="Test Package CA")
    p = root / "intermediates" / "test" / "package-ca.crt"
    p.parent.mkdir(parents=True)
    p.write_bytes(pkg_ica.public_bytes(DER))
    idx = _index(root)
    anchor = next(e for e in idx["files"] if e["file"] == "physical/test/test-root.crt")
    idx["files"].remove(anchor)
    (root / anchor["file"]).unlink()
    idx["files"].append({"file": "intermediates/test/package-ca.crt", "vendor": "test", "kind": "intermediates",
                         "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "subject": "CN=Test Package CA",
                         "lenient": False, "not_after": None})
    _write_index(root, idx)
    raw_anchor = _cert("Test Vendor Root", "Test Vendor Root", k.public_key(), k, key_usage=_ku(True)).public_bytes(DER)
    tool.add_anchor(root, raw_anchor, "test", "https://example.invalid/root", FETCHED, name="test-root.crt")
    _add(root, _ica(k)[1])
    idx = _index(root)
    own = [e for e in idx["files"] if "source" in e and e["vendor"] == "test"]
    assert [e["kind"] for e in own] == ["physical", "intermediates"]
    idx["files"] = [e for e in idx["files"] if e not in own] + own[::-1]          # the intermediate listed first
    _write_index(root, idx)
    saved, _ = tool.save_supplementary(root)
    _simulate_package_rewrite(root)
    kept, dropped = tool.restore_anchors(root, saved)
    assert dropped == [] and "physical/test/test-root.crt" in kept and "intermediates/test/test-ica.crt" in kept
