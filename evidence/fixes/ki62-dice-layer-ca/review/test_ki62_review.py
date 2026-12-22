"""Independent review of commit af9327a (KI-62 residual, E-210, D-105): proof tests.

Run from the repository's root:
    PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider /tmp/ki62-review/test_ki62_review.py

test_rk1_*  show a gap in the rule: they FAIL on af9327a.
test_gap_*  pass on af9327a; each one fails under a planted fault that tests/test_audit_ekcert.py lets through.
test_note_* pass on af9327a; they pin down behaviour the report describes (no bug).
"""
import sys
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.x509.oid import ExtendedKeyUsageOID

REPO = Path.cwd()
sys.path.insert(0, str(REPO / "tests"))

import test_audit_ekcert as T  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402

ek = T.ek
as_intel_on_die = T.as_intel_on_die
as_intel_dice = T.as_intel_dice

ROOTS = T.ROOTS
INTEL_ODIE = T.INTEL_ODIE


def _real_store_with(tmp_path, rootc, label):
    """The whole stored trust set (as the verifier loads it) plus one test root as a physical anchor."""
    st = ekcert.TrustStore()
    st.add_dir(ROOTS / "physical", "physical")
    st.add_dir(ROOTS / "intermediates", "physical", as_intermediate=True)
    p = tmp_path / "extra-root.pem"
    p.write_bytes(rootc.public_bytes(T.PEM))
    st.add_file(p, "physical", label)
    return st


def _stored_anchors():
    st = ekcert.TrustStore()
    st.add_dir(ROOTS / "physical", "physical")
    return st.anchors


# ---------------------------------------------------------------------------------------------------------------------
# RK-1: DICE key purposes in the EKU are DICE evidence too. A CA whose EKU names tcg-dice-kp-eca (and other DICE
# purposes) next to anyExtendedKeyUsage, with no DICE extension, passes RE-1 (anyEKU) and the KI-62 rule (no extension).
# ---------------------------------------------------------------------------------------------------------------------
DICE_KP_ECA = x509.ObjectIdentifier("2.23.133.5.4.100.12")
DICE_KP_ATTEST_INIT = x509.ObjectIdentifier("2.23.133.5.4.100.8")


@pytest.mark.parametrize("purposes", [[DICE_KP_ECA, ExtendedKeyUsageOID.ANY_EXTENDED_KEY_USAGE],
                                      [DICE_KP_ATTEST_INIT, DICE_KP_ECA, ExtendedKeyUsageOID.ANY_EXTENDED_KEY_USAGE]],
                         ids=["eca+any", "attestinit+eca+any"])
def test_rk1_a_ca_whose_eku_names_a_dice_purpose_and_any_eku_cannot_issue(tmp_path, ek, purposes):
    _, rootc, chain, lk = T.dice_layer_chain(layer_eku=purposes)
    res = T.validate(T.ek_leaf("Layer1 CA", ek[0], lk), ek, T.physical_store(tmp_path, rootc), chain)
    assert T.refused(res, "CN=Layer1 CA"), (res.ok, res.trust, res.problems, res.warnings)


# ---------------------------------------------------------------------------------------------------------------------
# Test gaps: each test passes on af9327a and fails under one planted fault that the change's own suite misses.
# ---------------------------------------------------------------------------------------------------------------------
def test_gap_the_rule_holds_with_the_whole_stored_trust_set_loaded(tmp_path, ek):
    """The verifier always loads Intel's anchors. A rule that asks "is there an Intel anchor in the store?" instead of
    "does this chain end at one?" passes every test of the change, which use a store with the test root only.
    Fault F20."""
    _, rootc, chain, lk = T.dice_layer_chain(T.DICE_TCB_INFO)
    st = _real_store_with(tmp_path, rootc, "vendor-root")
    assert any(ekcert._intel_firmware_anchor(a) for a in st.anchors)
    res = T.validate(T.ek_leaf("Layer1 CA", ek[0], lk), ek, st, chain)
    assert T.refused(res, "CN=Layer1 CA", "DICE layer CA", "vendor-root"), res.problems


@pytest.mark.parametrize("anchor_file", sorted(p.name for p in INTEL_ODIE.glob("*.cer")))
def test_gap_through_the_walk_only_intels_firmware_keys_exempt(tmp_path, ek, monkeypatch, anchor_file):
    """The walk itself, with each stored Intel anchor's real key hash and label: exempt for the three On-Die keys and the
    DICE SubCA, refused for the DCP DICE Global Root and the EPID EK root. The change tests the DCP root only through the
    helper _intel_firmware_anchor(), so an exemption added in the walk (fault F11b) or one by label (fault F10) passes."""
    stored = {a.label: a for a in _stored_anchors()}["intel/" + anchor_file]
    real_hash = ekcert._anchor_key_hash(stored)
    _, rootc, chain, lk = T.dice_layer_chain(T.DICE_TCB_INFO)
    test_hash = T._spki_sha256(rootc.public_key())
    original = ekcert._anchor_key_hash
    monkeypatch.setattr(ekcert, "_anchor_key_hash",
                        lambda a: real_hash if original(a) == test_hash else original(a))
    f = tmp_path / "test-root.pem"
    f.write_bytes(rootc.public_bytes(T.PEM))
    st = ekcert.TrustStore()
    st.add_file(f, "physical", "intel/" + anchor_file)
    res = T.validate(T.ek_leaf("Layer1 CA", ek[0], lk), ek, st, chain)
    exempt = real_hash in ekcert.INTEL_ON_DIE_ANCHOR_KEYS or real_hash in ekcert.INTEL_DICE_ANCHOR_KEYS
    assert exempt == (anchor_file not in ("DCP_DICE_Global_RootCA.cer", "EKRootPublicKey.cer"))
    if exempt:
        assert T.accepted(res) and any("DICE layer CA" in w for w in res.warnings), (res.problems, res.warnings)
    else:
        assert T.refused(res, "DICE layer CA", anchor_file), res.problems


@pytest.mark.parametrize("oid", [T.DICE_TCB_INFO, T.DICE_UEID, T.OPEN_DICE], ids=["tcbinfo", "ueid", "open-dice"])
def test_gap_an_ek_certificate_that_carries_dice_evidence_is_still_accepted(tmp_path, ek, oid):
    """The rule judges the CAs, not the EK certificate. A DICE-based TPM's EK certificate may carry a UEID or TcbInfo; a
    rule that also counted the leaf (fault F9) would refuse it, and no test of the change notices."""
    rk, rootc = T.root("Vendor TPM Root")
    ik = T.ca_key()
    issuing = T.make_cert("Issuing CA", "Vendor TPM Root", ik.public_key(), rk, ca=True, key_usage=T.CA_KU)
    leaf = T.ek_leaf("Issuing CA", ek[0], ik, extra=((T._opaque(oid), False),))
    res = T.validate(leaf, ek, T.physical_store(tmp_path, rootc), [issuing])
    assert T.accepted(res), res.problems


def test_gap_the_problem_names_every_dice_layer_ca_of_the_path(tmp_path, ek):
    """Two DICE layer CAs in one path: the problem names both (fault F15 keeps only the last one)."""
    _, rootc, chain, lk = T.dice_layer_chain(T.DICE_TCB_INFO, devid_oids=(T.DICE_UEID,))
    res = T.validate(T.ek_leaf("Layer1 CA", ek[0], lk), ek, T.physical_store(tmp_path, rootc), chain)
    assert T.refused(res, "CN=Layer1 CA (DICE extension 2.23.133.5.4.1)", "CN=DeviceID (DICE extension 2.23.133.5.4.4)",
                     "vendor-root"), res.problems


def test_gap_a_dice_layer_ca_whose_eku_names_the_ek_purpose_among_others_issues(tmp_path, ek):
    """The EK purpose next to DICE purposes is enough (fault F18 wanted the EK purpose alone)."""
    _, rootc, chain, lk = T.dice_layer_chain(T.DICE_TCB_INFO, layer_eku=[T.EK_EKU, DICE_KP_ECA])
    res = T.validate(T.ek_leaf("Layer1 CA", ek[0], lk), ek, T.physical_store(tmp_path, rootc), chain)
    assert T.accepted(res), res.problems
    assert not any("DICE" in w for w in res.warnings), res.warnings


# ---------------------------------------------------------------------------------------------------------------------
# Notes: behaviour the report describes; these pass on af9327a.
# ---------------------------------------------------------------------------------------------------------------------
def test_note_the_intel_exemption_does_not_cover_a_critical_tcbinfo(tmp_path, ek, as_intel_dice):
    """The repository's own tests say DICE certificates mark TcbInfo critical. Such a layer CA is refused by EK-5 under
    Intel's DICE SubCA too, so the exemption helps only layer CAs that mark their DICE extensions non-critical."""
    rk, rootc = T.root("Vendor DICE Root CA")
    dk, lk = T.ca_key(), T.ca_key()
    devid = T.make_cert("DeviceID", "Vendor DICE Root CA", dk.public_key(), rk, ca=True, key_usage=T.CA_KU)
    layer = T.make_cert("Layer1 CA", "DeviceID", lk.public_key(), dk, ca=True, key_usage=T.CA_KU,
                        extra=((T._opaque(T.DICE_TCB_INFO), True),))
    as_intel_dice(rootc)
    res = T.validate(T.ek_leaf("Layer1 CA", ek[0], lk), ek, T.physical_store(tmp_path, rootc), [layer, devid])
    assert T.refused(res, "unknown critical extension 2.23.133.5.4.1"), res.problems


def test_note_a_dice_free_twin_of_a_dice_layer_ca_needs_the_parents_key(tmp_path, ek):
    """Walk-selection attack: the firmware that holds the layer key also sends a self-signed copy of its CA certificate
    without the DICE extension, first in the chain. The walk loops on the copy and never reaches an anchor."""
    _, rootc, chain, lk = T.dice_layer_chain(T.DICE_TCB_INFO)
    twin = T.make_cert("Layer1 CA", "Layer1 CA", lk.public_key(), lk, ca=True, key_usage=T.CA_KU)
    res = T.validate(T.ek_leaf("Layer1 CA", ek[0], lk), ek, T.physical_store(tmp_path, rootc), [twin] + chain)
    assert not res.ok and res.trust == "untrusted", res.problems
    twin2 = T.make_cert("Layer1 CA", "DeviceID", lk.public_key(), lk, ca=True, key_usage=T.CA_KU)
    res = T.validate(T.ek_leaf("Layer1 CA", ek[0], lk), ek, T.physical_store(tmp_path, rootc), [twin2] + chain)
    assert not res.ok and res.trust == "untrusted", res.problems


def test_note_a_layer_below_a_dice_free_deviceid_is_the_stated_residual(tmp_path, ek):
    """Whoever holds the DeviceID key (layer 0) signs the next layer's certificate and may leave out the DICE evidence.
    If the manufacturer's DeviceID certificate carries none either, nothing in the path is marked: accepted. This is
    the residual the change states (a CA with neither an EKU nor a DICE extension)."""
    _, rootc, chain, lk = T.dice_layer_chain()
    res = T.validate(T.ek_leaf("Layer1 CA", ek[0], lk), ek, T.physical_store(tmp_path, rootc), chain)
    assert T.accepted(res), res.problems
