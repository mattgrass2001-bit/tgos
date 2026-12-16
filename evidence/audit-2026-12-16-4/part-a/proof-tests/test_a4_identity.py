"""Audit 4, part A: is D-123's "one TPM, one key the verifier takes" a property of the TPM or of the bytes the client
sends? UNIT: the real Verifier; the TPM's key operations are simulated (tests/test_tpm_identity.py's Ek, whose
ActivateCredential uses only the EK's private key, nameAlg and symmetric key size, as TPM 2.0 Part 1 section 24 and
Part 3 TPM2_ActivateCredential describe it: THEORETICAL for a real TPM).

A4-3: `check_endorsement_key` compares the public area the client sends. Only the AK's qualifiedSigner (the EK's Name in
      the AK's Qualified Name) ties those bytes to a key in the TPM, and the verifier checks it only in `enforce` mode.
      The high-range RSA 2048 EK H-1 has L-1's nameAlg (SHA-256) and symmetric definition (AES-128-CFB), so a credential
      made for an L-1-shaped area that carries H-1's modulus is activated by the TPM's H-1 key. In `report` mode (the
      `Verifier` class's default; `tgos verifier --qualified-signer-check report`) that gives `met`, physical trust and
      a second ek_pseudonym for one TPM. In `enforce` mode (the `tgos verifier` default) it fails.
"""
from __future__ import annotations

import base64
import json
import struct

import pytest
from cryptography.hazmat.primitives.asymmetric import rsa

import test_ima_seal as S
import test_tpm_identity as I
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce
from tgos.tpm import structures as s
from tgos.verifier.service import Verifier


def h1_area_as_the_tpm_has_it(modulus: bytes) -> s.PublicArea:
    """The TPM's own public area of the H-1 key (TCG EK Credential Profile 2.6 Table 4, as the repository's tests give
    it): userWithAuth set, PolicyB, otherwise L-1's fields; this is the area whose Name the TPM puts in an AK's QN."""
    body = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, I.H1_ATTRIBUTES) + I._tpm2b(I.H1_POLICY)
            + struct.pack(">HHH", s.ALG_AES, 128, s.ALG_CFB) + struct.pack(">H", s.ALG_NULL)
            + struct.pack(">HI", 2048, 0) + I._tpm2b(modulus))
    return s.parse_public(I._tpm2b(body))


def attest_presenting(v: Verifier, presented_public: bytes, tpm_key: I.Ek, tpm_parent: s.PublicArea) -> dict:
    """An honest sealed protected boot. The client presents `presented_public` as its EK; the TPM activates the credential
    with `tpm_key` (its private key) and quotes with an AK created under `tpm_parent` (the TPM's real key)."""
    ak_key = rsa.generate_private_key(65537, 2048)
    ak_public = S._public_area(ak_key, False)
    ak_area = s.parse_public(ak_public)
    sess = v.create_session({"ek_public": S._b64(presented_public), "ak_public": S._b64(ak_public),
                             "ek_certificate": S._b64(tpm_key.cert)}, client="198.51.100.7")
    assert sess["ek_certificate"]["ok"] and sess["ek_certificate"]["trust"] == "physical", sess["ek_certificate"]
    secret = tpm_key.activate(base64.b64decode(sess["credential"]), ak_area.name)
    log_bytes, ima_bytes, pcrs, body = S.protected_boot()
    msg, sig = I._quote(ak_key, ak_area, tpm_parent, derive_nonce(sess["session_id"], secret), pcrs)
    ev = Evidence(session_id=sess["session_id"], ek_public=presented_public, ek_certificate=tpm_key.cert,
                  ak_public=ak_public, quote_message=msg, quote_signature=sig,
                  quoted_pcrs={"sha256": {p: pcrs[p] for p in QUOTE_PCRS}}, event_log=log_bytes,
                  uefi_variables={n: (S.VEC / "fc45-generic" / "mok" / n).read_bytes() for n in S.MOK_NAMES},
                  runtime=dict(S.protected_runtime(body), virtualization="none"), ima_log=ima_bytes)
    return v.appraise(sess["session_id"], json.loads(ev.to_json()))["result"]


@pytest.fixture(scope="module")
def two_rsa_eks(tmp_path_factory):
    import datetime as dt
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from tgos.tpm import ekcert

    ca_key = ec.generate_private_key(ec.SECP384R1())
    ca_name = "Sim PTT EK Issuing CA"
    ca = (x509.CertificateBuilder().subject_name(I._name(ca_name)).issuer_name(I._name(ca_name))
          .public_key(ca_key.public_key()).serial_number(1).not_valid_before(I.NOW - dt.timedelta(days=1))
          .not_valid_after(I.NOW + dt.timedelta(days=3650))
          .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
          .sign(ca_key, hashes.SHA384()))
    anchor = tmp_path_factory.mktemp("anchor") / "physical-anchor.pem"
    anchor.write_bytes(ca.public_bytes(serialization.Encoding.PEM))

    def trust():
        st = ekcert.TrustStore()
        st.add_file(anchor, "physical", label="sim-ptt-root")
        return st
    l1, h1 = I.Ek("rsa2048", ca_key, ca_name), I.Ek("rsa2048", ca_key, ca_name)
    return trust, l1, h1, h1_area_as_the_tpm_has_it(h1.area.rsa_modulus)


def _summary(result: dict) -> tuple[str, str, str]:
    return (result["verdicts"]["eac_linux_v2_platform_requirements"]["state"], result["verdicts"]["hardware_trust"],
            result["subject"]["ek_pseudonym"])


def test_a4_3_setting_the_h1_area_itself_is_refused_and_the_presented_area_is_l1(two_rsa_eks):
    """Setting (PASSES): the TPM's own H-1 area is refused by D-123; the L-1-shaped area with H-1's modulus is not."""
    _, _, h1, h1_tpm = two_rsa_eks
    assert s.check_endorsement_key(h1_tpm)
    assert s.check_endorsement_key(h1.area) == []
    assert h1.area.rsa_modulus == h1_tpm.rsa_modulus and h1.area.name != h1_tpm.name


@pytest.mark.parametrize("mode", ["report", "enforce"])
def test_a4_3_one_tpm_gets_one_pseudonym_whatever_it_presents(two_rsa_eks, tmp_path, mode):
    """D-123 / protocol section 5.2: one TPM, one pseudonym. The TPM attests honestly with its L-1 EK, then presents
    its H-1 key's modulus in an L-1-shaped area. FAILS on 5d3df91 in `report` mode: `met`, physical trust and a second
    pseudonym. PASSES in `enforce` mode (the quote's qualifiedSigner names the H-1 area, not the presented one)."""
    trust, l1, h1, h1_tpm = two_rsa_eks
    v = Verifier(trust(), S.WK, tmp_path / "state", qualified_signer=mode)
    first = _summary(attest_presenting(v, l1.public, l1, l1.area))
    assert first[:2] == ("met", "physical")
    result = attest_presenting(v, h1.public, h1, h1_tpm)
    second = _summary(result)
    print(f"mode {mode}: L-1 {first}; H-1 presented as L-1 {second}; quote qualified_signer "
          f"{json.dumps(result.get('quote', {}).get('qualified_signer'))[:160]}")
    assert not (second[:2] == ("met", "physical") and second[2] != first[2]), (
        f"mode {mode}: the L-1 key gave {first}, the same TPM's H-1 key presented as L-1 gave {second}")
