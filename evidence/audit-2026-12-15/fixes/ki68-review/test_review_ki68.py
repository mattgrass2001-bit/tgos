"""Independent review of KI-68 / D-044 (branch local/ki68, 88e995e). Throw-away keys only.

Run against a tree with:  REVIEW_REPO=<tree> PYTHONPATH=<tree>/src:<tree>/tests python3 -m pytest -q -p no:cacheprovider \
    <this file>

test_rk_* tests that FAIL on 88e995e show a fault. test_gap_* tests PASS on 88e995e and exist to catch planted faults
that the branch's own tests miss. test_demo_* tests PASS and document a behaviour that the records do not state.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import importlib.util
import json
import os
import shutil
import types
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID

REPO = Path(os.environ["REVIEW_REPO"])
ROOTS = REPO / "data" / "tpm-roots"
DER = serialization.Encoding.DER

_spec = importlib.util.spec_from_file_location("tpm_roots_tool_review", REPO / "tools" / "tpm_roots.py")
tool = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)
from tgos.tpm import ekcert  # noqa: E402

NOW = dt.datetime.now(dt.timezone.utc)


def _name(cn):
    return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])


def _cert(subject, issuer, pub, signer, *, ca=True, eku=None, ku=None, san=False):
    b = (x509.CertificateBuilder().subject_name(subject).issuer_name(issuer).public_key(pub)
         .serial_number(x509.random_serial_number()).not_valid_before(NOW - dt.timedelta(days=1))
         .not_valid_after(NOW + dt.timedelta(days=365))
         .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True))
    if ku is not None:
        b = b.add_extension(ku, critical=True)
    if eku:
        b = b.add_extension(x509.ExtendedKeyUsage(eku), critical=False)
    if san:
        b = b.add_extension(x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
            x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "id:414D4400"),
            x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.2"), "sim"),
            x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.3"), "id:00010000")]))]), critical=True)
    return b.sign(signer, hashes.SHA256())


def _index(root):
    return json.loads((root / "index.json").read_text())


def _write_index(root, idx):
    (root / "index.json").write_text(json.dumps(idx, indent=1) + "\n")


def _copy(tmp, *, keep_amd_roots):
    dst = tmp / "tpm-roots"
    shutil.copytree(ROOTS, dst)
    if not keep_amd_roots:
        idx = _index(dst)
        for e in [e for e in idx["files"] if "source" in e]:
            (dst / e["file"]).unlink()
        idx["files"] = [e for e in idx["files"] if "source" not in e]
        _write_index(dst, idx)
    return dst


def _add_package_intermediate(root, cert, name):
    p = root / "intermediates" / "test" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(cert.public_bytes(DER))
    idx = _index(root)
    idx["files"].append({"file": f"intermediates/test/{name}", "vendor": "test", "kind": "intermediates",
                         "sha256": hashlib.sha256(p.read_bytes()).hexdigest(), "subject": cert.subject.rfc4514_string(),
                         "lenient": False, "not_after": None})
    _write_index(root, idx)


# --- RK-2: a self-signed package "intermediate" is promoted to an anchor by itself ------------------------------------
def test_rk2_a_self_signed_package_intermediate_is_not_promoted_to_an_anchor(tmp_path):
    """The package's IntermediateCA folder is not where Microsoft puts anchors. A self-signed CA there 'verifies a package
    intermediate' (itself), so add-anchor turns it into an anchor: the tie to the package is vacuous."""
    root = _copy(tmp_path, keep_amd_roots=False)
    k = ec.generate_private_key(ec.SECP256R1())
    selfsigned = _cert(_name("Self CA"), _name("Self CA"), k.public_key(), k)
    _add_package_intermediate(root, selfsigned, "self-ca.crt")
    with pytest.raises(tool.Refused):
        tool.add_anchor(root, selfsigned.public_bytes(DER), "test", "http://example.invalid/x", "2026-12-15",
                        name="self-ca.crt")


# --- gap: import-trustedtpm's wiring (save before rmtree, restore after the new index) is never run ------------------
def _fake_cab(tmp_path, data):
    """A fake extraction of the package rebuilt from `data` (entries without their own source), and a CAB file."""
    pkg = tmp_path / "pkg"
    (pkg).mkdir()
    (pkg / "version.txt").write_text("TrustedTpm\n17-November-2026\n")
    for e in _index(data)["files"]:
        if "source" in e:
            continue
        kind = "RootCA" if e["kind"] == "physical" else "IntermediateCA"
        dst = pkg / e["vendor"].upper() / kind / Path(e["file"]).name
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(data / e["file"], dst)
    cab = tmp_path / "TrustedTpm.cab"
    cab.write_bytes(b"fake cab")

    def run(cmd, check):
        assert cmd[:3] == ["cabextract", "-q", "-d"]
        shutil.copytree(pkg, cmd[3], dirs_exist_ok=True)
        return types.SimpleNamespace(returncode=0)
    return cab, run


def _disk_files(data):
    return sorted(p.relative_to(data).as_posix() for sub in ("physical", "intermediates")
                  for p in (data / sub).rglob("*") if p.is_file())


def test_gap_import_trustedtpm_keeps_the_two_amd_roots_end_to_end(tmp_path, monkeypatch, capsys):
    data = _copy(tmp_path, keep_amd_roots=True)
    cab, run = _fake_cab(tmp_path, data)
    monkeypatch.setattr(tool, "DATA", data)
    monkeypatch.setattr(tool.subprocess, "run", run)
    args = types.SimpleNamespace(cab=str(cab), sha256=hashlib.sha256(cab.read_bytes()).hexdigest(),
                                 signature_note="test", include_microsoft_intermediates=False)
    tool.cmd_import(args)
    out = capsys.readouterr().out
    idx = _index(data)
    own = sorted(e["file"] for e in idx["files"] if "source" in e)
    assert own == sorted(["physical/amd/AMDTPM_ECC_Root_23452201D41C5AB064032BD23F158FEF.crt",
                          "physical/amd/AMDTPM_RSA_Root_264D39A23CEB5D5B49D610044EEBD121.crt"]), out
    assert "DROPPED" not in out
    # the index and the directory agree, and the verifier loads 54 anchors
    assert _disk_files(data) == sorted(e["file"] for e in idx["files"])
    st = ekcert.TrustStore()
    st.add_dir(data / "physical", "physical")
    assert len(st.anchors) == 54


def test_gap_import_trustedtpm_drops_and_prints_a_tampered_anchor(tmp_path, monkeypatch, capsys):
    data = _copy(tmp_path, keep_amd_roots=True)
    cab, run = _fake_cab(tmp_path, data)
    f = data / "physical/amd/AMDTPM_ECC_Root_23452201D41C5AB064032BD23F158FEF.crt"
    f.write_bytes(f.read_bytes() + b"\0")
    monkeypatch.setattr(tool, "DATA", data)
    monkeypatch.setattr(tool.subprocess, "run", run)
    args = types.SimpleNamespace(cab=str(cab), sha256=hashlib.sha256(cab.read_bytes()).hexdigest(),
                                 signature_note="test", include_microsoft_intermediates=False)
    tool.cmd_import(args)
    out = capsys.readouterr().out
    assert "DROPPED anchor from outside the package: physical/amd/AMDTPM_ECC" in out
    assert not f.exists()
    assert _disk_files(data) == sorted(e["file"] for e in _index(data)["files"])


# --- gap: a PEM copy of a stored DER root is a duplicate (by key) ---------------------------------------------------
def test_gap_a_pem_copy_of_a_stored_root_is_refused(tmp_path):
    data = _copy(tmp_path, keep_amd_roots=True)
    der = (ROOTS / "physical/amd/AMDTPM_RSA_Root_264D39A23CEB5D5B49D610044EEBD121.crt").read_bytes()
    pem = x509.load_der_x509_certificate(der).public_bytes(serialization.Encoding.PEM)
    with pytest.raises(tool.Refused, match="same public key"):
        tool.add_anchor(data, pem, "amd", "http://example.invalid/x", "2026-12-15", name="copy.pem")


# --- demo for RK-1: an anchor admits CAs that are not in the package (the TPM can send them) ------------------------
def test_demo_rk1_an_added_anchor_admits_a_ca_outside_the_package(tmp_path):
    """Anchor semantics: once a root is an anchor, ANY CA it signed that the TPM sends (extra_intermediates) reaches
    trust=physical. For the AMDTPM roots this means every CA the AMDTPM keys ever signed, not only the 36 that Microsoft's
    curated package lists, and no revocation is checked. This passes on the branch; the records do not say it."""
    data = _copy(tmp_path, keep_amd_roots=False)
    k = ec.generate_private_key(ec.SECP256R1())
    in_pkg = _cert(_name("Pkg ICA"), _name("Vendor Root"), ec.generate_private_key(ec.SECP256R1()).public_key(), k)
    _add_package_intermediate(data, in_pkg, "pkg-ica.crt")
    rootc = _cert(_name("Vendor Root"), _name("Vendor Root"), k.public_key(), k)
    tool.add_anchor(data, rootc.public_bytes(DER), "test", "http://example.invalid/r", "2026-12-15", name="root.crt")
    # a CA the package never listed, signed by the same root key, sent by the "TPM"
    ok = ec.generate_private_key(ec.SECP256R1())
    other = _cert(_name("Not In Package ICA"), _name("Vendor Root"), ok.public_key(), k)
    ekkey = rsa.generate_private_key(65537, 2048)
    leaf = _cert(x509.Name([]), _name("Not In Package ICA"), ekkey.public_key(), ok, ca=False,
                 eku=[x509.ObjectIdentifier("2.23.133.8.1")],
                 ku=x509.KeyUsage(False, False, True, False, False, False, False, False, False), san=True)
    import test_ima_seal as S
    from tgos.tpm import structures as s
    ek = s.parse_public(S._public_area(ekkey, True))
    st = ekcert.TrustStore()
    st.add_dir(data / "physical", "physical")
    st.add_dir(data / "intermediates", "physical", as_intermediate=True)
    res = ekcert.validate_ek_certificate(leaf.public_bytes(DER), ek, st, extra_intermediates=[other.public_bytes(DER)])
    assert res.ok and res.trust == "physical", res.problems


# --- gaps: planted faults that the branch's 20 tests do not catch ----------------------------------------------------
@pytest.fixture
def world(tmp_path):
    data = _copy(tmp_path, keep_amd_roots=False)
    k = ec.generate_private_key(ec.SECP256R1())
    inter = _cert(_name("Test ICA"), _name("Test Root CA"), ec.generate_private_key(ec.SECP256R1()).public_key(), k)
    _add_package_intermediate(data, inter, "test-ica.crt")
    return data, k


def _root_der(k, *, name="Test Root CA", bc=True):
    b = (x509.CertificateBuilder().subject_name(_name(name)).issuer_name(_name(name)).public_key(k.public_key())
         .serial_number(x509.random_serial_number()).not_valid_before(NOW - dt.timedelta(days=1))
         .not_valid_after(NOW + dt.timedelta(days=365)))
    if bc:
        b = b.add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
    return b.sign(k, hashes.SHA256()).public_bytes(DER)


def _add(data, raw, vendor="test", name="root.crt"):
    return tool.add_anchor(data, raw, vendor, "http://example.invalid/r", "2026-12-15", name=name)


def test_gap_no_basic_constraints_is_refused(world):
    data, k = world
    with pytest.raises(tool.Refused, match="cA=TRUE"):
        _add(data, _root_der(k, bc=False))


def test_gap_a_root_whose_name_differs_from_the_intermediates_issuer_is_refused(world):
    data, k = world
    with pytest.raises(tool.Refused, match="verifies no stored intermediate"):
        _add(data, _root_der(k, name="Some Other Root"))


def test_gap_an_intermediate_whose_bytes_differ_from_the_index_does_not_count(world):
    data, k = world
    idx = _index(data)
    next(e for e in idx["files"] if e["file"] == "intermediates/test/test-ica.crt")["sha256"] = "0" * 64
    _write_index(data, idx)
    with pytest.raises(tool.Refused, match="verifies no stored intermediate"):
        _add(data, _root_der(k))


@pytest.mark.parametrize("vendor", ["../amd", "a/b", ".", "..", "AMD", ""])
def test_gap_bad_vendor_is_refused(world, vendor):
    data, k = world
    with pytest.raises(tool.Refused, match="bad vendor"):
        _add(data, _root_der(k), vendor=vendor)


@pytest.mark.parametrize("name", ["../../evil.crt", "/etc/evil.crt", "..\\x.crt", "a/../../b.crt"])
def test_gap_name_cannot_leave_the_vendor_directory(world, name):
    data, k = world
    e = _add(data, _root_der(k), name=name)
    p = (data / e["file"]).resolve()
    assert p.parent == (data / "physical" / "test").resolve() and p.is_file()


def test_gap_an_existing_file_is_never_overwritten(world):
    data, k = world
    victim = data / "physical" / "amd" / "AMD-Root-CA.crt"
    before = victim.read_bytes()
    with pytest.raises(tool.Refused, match="exists"):
        _add(data, _root_der(k), vendor="amd", name="AMD-Root-CA.crt")
    assert victim.read_bytes() == before


@pytest.mark.parametrize("name", ["root.body", "root", "root.txt", ".crt"])
def test_gap_the_stored_name_is_one_the_verifier_loads(world, name):
    data, k = world
    e = _add(data, _root_der(k), name=name)
    st = ekcert.TrustStore()
    st.add_dir(data / "physical", "physical")
    assert any(a.label == f"test/{Path(e['file']).name}" for a in st.anchors), e["file"]
