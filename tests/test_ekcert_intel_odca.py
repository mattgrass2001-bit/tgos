"""Physical TPM PKI: Intel On-Die CA (ODCA) chain, as used by Intel PTT on recent CPUs.

Only Intel's shared, off-chip PKI certificates are stored in the repo (data/tpm-roots). The device-unique on-die
certificates (ROM CA, Kernel CA, PTT CA, EK) of the development host were validated once with the same code and
are deliberately not stored (they identify one machine) - see evidence/physical/intel-ptt-ek-chain.md.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from cryptography import x509

from tgos.tpm import ekcert

D = Path(__file__).resolve().parents[1] / "data" / "tpm-roots"
ROOT = D / "physical" / "intel" / "OnDie_CA_RootCA_Certificate.cer"
INTER = D / "physical" / "intel" / "ODCA_CA2_CSME_Intermediate.cer"  # Microsoft's package files it as a root too
ISSUING = D / "intermediates" / "intel" / "MTP_00003145_ODCA_CA2.cer"
# Byte-identical from two independent sources: tsci.intel.com (AIA chain of a real Intel PTT) and Microsoft's
# Authenticode-signed TrustedTpm.cab (sha256 df1693d8..., updated 2026-11-17).
PINS = {ROOT: "beb40bb7507b33967226aa80e084749fbb6593893c642e818d682e9a8d07fc24",
        INTER: "c001df02b31a60a2b37130365956400a2afcfd147e8552fd7ea3f17f2ab0d457",
        ISSUING: "28556f26645b156f41aa1e38905a0dd52ce9c70653f3c271eeb23bcab6570634"}


def test_pins_match_two_sources():
    for path, digest in PINS.items():
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, path.name


def test_non_strict_root_loads_as_anchor():
    st = ekcert.TrustStore()
    st.add_file(ROOT, "physical", "intel/OnDie_CA_RootCA")
    (a,) = st.anchors
    assert a.lenient and a.klass == "physical"
    assert a.not_after.year == 2049


def test_intel_chain_signatures_verify():
    st = ekcert.TrustStore()
    st.add_file(ROOT, "physical", "intel/OnDie_CA_RootCA")
    anchor = st.anchors[0]
    inter = x509.load_der_x509_certificate(INTER.read_bytes())
    issuing = x509.load_der_x509_certificate(ISSUING.read_bytes())
    assert inter.issuer.public_bytes() == anchor.subject_der
    assert ekcert._signed_by(inter, anchor.public_key)
    issuing.verify_directly_issued_by(inter)


def test_tampered_intermediate_rejected():
    st = ekcert.TrustStore()
    st.add_file(ROOT, "physical", "intel/OnDie_CA_RootCA")
    der = bytearray(INTER.read_bytes())
    der[-5] ^= 0x01  # corrupt the signature value
    try:
        tampered = x509.load_der_x509_certificate(bytes(der))
    except ValueError:
        return  # corrupted encoding rejected outright: also acceptable
    assert not ekcert._signed_by(tampered, st.anchors[0].public_key)


def test_unparsable_files_are_skipped_not_trusted(tmp_path):
    (tmp_path / "junk.cer").write_bytes(b"\x30\x03\x02\x01\x00 not a certificate")
    st = ekcert.TrustStore()
    skipped = st.add_dir(tmp_path, "physical", as_intermediate=True)
    assert skipped and not st.intermediates and not st.anchors
