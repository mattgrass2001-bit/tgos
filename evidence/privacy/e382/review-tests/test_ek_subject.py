"""Demonstration: platform.ek_chain copies the EK certificate's subject (and the TPM-supplied CAs' subjects) into every
signed result. Copy into tests/ of a throwaway worktree and run:
PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_ek_subject.py   (FAILS = the value is in both results)"""
from cryptography import x509
from cryptography.x509.oid import NameOID

import test_ima_seal as seal
from test_protocol_hardening import QNTPM
from tgos.tpm import ekcert
from tgos.verifier import service


def test_a_per_device_ek_subject_is_in_no_result(tmp_path, monkeypatch):
    real = x509.CertificateBuilder.subject_name
    unique = x509.Name([x509.NameAttribute(NameOID.SERIAL_NUMBER, "PC-SERIAL-0042")])
    monkeypatch.setattr(x509.CertificateBuilder, "subject_name",
                        lambda self, n: real(self, unique if not list(n) else n))
    tpm = QNTPM(tmp_path / "t")
    monkeypatch.undo()
    log_bytes, ima_bytes, pcrs, body = seal.protected_boot()
    chains = []
    for name in ("a", "b"):
        trust = ekcert.TrustStore(); trust.add_file(tpm.ca_path, "virtual", label="x")
        v = service.Verifier(trust, seal.WK, tmp_path / name)
        res = seal.appraise((tpm, v), "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=seal.protected_runtime(body))
        chains.append(res["platform"]["ek_chain"])
    assert "PC-SERIAL-0042" not in str(chains), chains
