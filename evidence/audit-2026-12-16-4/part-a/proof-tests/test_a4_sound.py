"""Audit 4, part A: controls for "checked and sound" (PASS on 5d3df91). The A-2 walk change (a certificate already on the
path is no candidate) must not refuse genuine CA shapes that reuse a name: a key-rollover self-issued CA and a root that
is both self-signed and cross-signed. UNIT: the real ekcert walk; throw-away keys.
"""
from __future__ import annotations

import datetime as dt

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec

import test_tpm_identity as I
from tgos.tpm import ekcert

NOW = dt.datetime.now(dt.timezone.utc)
DER, PEM = serialization.Encoding.DER, serialization.Encoding.PEM


def _ca(subject: str, issuer: str, public_key, signer, serial: int) -> x509.Certificate:
    return (x509.CertificateBuilder().subject_name(I._name(subject)).issuer_name(I._name(issuer)).public_key(public_key)
            .serial_number(serial).not_valid_before(NOW - dt.timedelta(days=1))
            .not_valid_after(NOW + dt.timedelta(days=3650))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(signer, hashes.SHA384()))


def _store(tmp_path, anchor: x509.Certificate) -> ekcert.TrustStore:
    p = tmp_path / "anchor.pem"
    p.write_bytes(anchor.public_bytes(PEM))
    st = ekcert.TrustStore()
    st.add_file(p, "physical", label="test-root")
    return st


def test_sound_a_key_rollover_self_issued_ca_still_chains(tmp_path):
    """Root (old key) is the anchor; the TPM sends NewWithOld (subject = issuer = Root, new key, signed by the old key)
    and the issuing CA signed by the new key."""
    old, new, iss = (ec.generate_private_key(ec.SECP384R1()) for _ in range(3))
    root = _ca("Root", "Root", old.public_key(), old, 1)
    new_with_old = _ca("Root", "Root", new.public_key(), old, 2)
    issuing = _ca("Issuing", "Root", iss.public_key(), new, 3)
    ek = I.Ek("rsa2048", iss, "Issuing")
    res = ekcert.validate_ek_certificate(ek.cert, ek.area, _store(tmp_path, root),
                                         extra_intermediates=[new_with_old.public_bytes(DER), issuing.public_bytes(DER)])
    assert res.ok and res.trust == "physical", res.problems


def test_sound_a_self_signed_and_cross_signed_root_chains_whatever_comes_first(tmp_path):
    """A is the anchor; B exists self-signed and cross-signed by A; the TPM sends the self-signed copy first. The walk
    takes B (self-signed), then may not take it again, and goes on with the cross-signed copy to A."""
    a, b, iss = (ec.generate_private_key(ec.SECP384R1()) for _ in range(3))
    anchor = _ca("A", "A", a.public_key(), a, 1)
    b_self = _ca("B", "B", b.public_key(), b, 2)
    b_cross = _ca("B", "A", b.public_key(), a, 3)
    issuing = _ca("Issuing", "B", iss.public_key(), b, 4)
    ek = I.Ek("rsa2048", iss, "Issuing")
    res = ekcert.validate_ek_certificate(ek.cert, ek.area, _store(tmp_path, anchor),
                                         extra_intermediates=[c.public_bytes(DER) for c in (b_self, b_cross, issuing)])
    assert res.ok and res.trust == "physical", res.problems
