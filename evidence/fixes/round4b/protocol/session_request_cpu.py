"""Round 4b protocol engineer: is there another unauthenticated request that costs the verifier much more CPU than it should?
(The DS-1 class: one request, no TPM, the GIL held.) POST /v1/sessions verifies the EK certificate chain: at most 6 steps,
each trying every certificate of the request's ek_chain (at most 16) whose subject is the current issuer. The worst case an
attacker can build: 16 chain certificates with the SAME subject and issuer name, RSA keys with a huge public exponent
(slowest verification OpenSSL allows), so that every step tries all of them. This times create_session() for such a
request and for an honest one, and the longest stall of a second thread (the GIL).
usage (tgos-lab): PYTHONPATH=<tree>/src:<tree>/tests python3 -B session_request_cpu.py
"""
import base64
import datetime as dt
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

import test_protocol_hardening as ph
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

from tgos.verifier import service

NAME = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "same name")])
now = dt.datetime.now(dt.timezone.utc)


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def big_exponent_key(bits: int) -> rsa.RSAPrivateKey:
    """An RSA key whose PUBLIC exponent is as long as the modulus (the private and public exponents of a normal key,
    swapped): signing is cheap, verifying costs a full-length modular exponentiation."""
    k = rsa.generate_private_key(65537, bits).private_numbers()
    n, e, d = k.public_numbers.n, k.public_numbers.e, k.d
    return rsa.RSAPrivateNumbers(p=k.p, q=k.q, d=e, dmp1=rsa.rsa_crt_dmp1(e, k.p), dmq1=rsa.rsa_crt_dmq1(e, k.q),
                                 iqmp=k.iqmp, public_numbers=rsa.RSAPublicNumbers(d, n)).private_key()


def cert(subject_key, issuer_key, serial: int) -> bytes:
    return (x509.CertificateBuilder().subject_name(NAME).issuer_name(NAME).public_key(subject_key)
            .serial_number(serial).not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=30))
            .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
            .sign(issuer_key, hashes.SHA256())).public_bytes(serialization.Encoding.DER)


class Probe:
    def __enter__(self):
        self.gap, self.stop = 0.0, False
        self.t = threading.Thread(target=self.run, daemon=True)
        self.t.start()
        time.sleep(0.02)
        self.gap = 0.0
        return self

    def run(self):
        while not self.stop:
            t = time.perf_counter()
            time.sleep(0.001)
            self.gap = max(self.gap, time.perf_counter() - t)

    def __exit__(self, *a):
        self.stop = True
        self.t.join()


def timed(v, req, label):
    raw = json.dumps(req).encode()
    with Probe() as p:
        t = time.perf_counter()
        body = service.parse_request_json(raw, service.SESSION_LIMITS)
        try:
            r = v.create_session(body)
            out = f"session created, EK ok={r['ek_certificate']['ok']} {r['ek_certificate']['problems']}"
        except service.VerifierError as exc:
            out = f"refused: {exc}"
        d = time.perf_counter() - t
    print(f"   {label:58} {len(raw) // 1024:4} KiB  {d * 1000:8.1f} ms  (second thread stalled {p.gap * 1000:6.1f} ms)  {out[:110]}",
          flush=True)


work = Path(tempfile.mkdtemp(prefix="sesscpu-"))
tpm = ph.QNTPM(work / "t")
v = ph.verifier_for(tpm, work / "state")
honest = {"ek_public": b64(tpm.ek_public), "ak_public": b64(tpm.ak_public), "ek_certificate": b64(tpm.ek_cert_der)}
print(f"# {service.__file__}; python {sys.version.split()[0]}")
timed(v, honest, "honest request (EK certificate only)")
timed(v, honest, "honest request again")
for bits, big in ((2048, False), (4096, False), (2048, True), (3072, True)):
    label = f"16 same-name chain certificates, RSA-{bits}" + (", public exponent as long as the modulus" if big else "")
    try:
        make = big_exponent_key if big else lambda n: rsa.generate_private_key(65537, n)
        # the leaf is signed by keys[0], keys[0]'s certificate by keys[1], ...: the walk takes every one of its 6 steps,
        # and at each step the matching certificate stands behind the decoys, so all of them are tried first
        keys = [make(bits) for _ in range(7)]
        decoys = [cert(make(bits).public_key(), keys[0], 200 + i) for i in range(10)]
        chain = [cert(keys[i].public_key(), keys[i + 1], 100 + i) for i in range(6)]
        leaf = (x509.CertificateBuilder().subject_name(x509.Name([])).issuer_name(NAME).public_key(tpm.ek.public_key())
                .serial_number(3).not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=30))
                .sign(keys[0], hashes.SHA256())).public_bytes(serialization.Encoding.DER)
        timed(v, {**honest, "ek_certificate": b64(leaf), "ek_chain": [b64(c) for c in decoys + chain[::-1]]}, label)
    except Exception as exc:  # noqa: BLE001 - what OpenSSL/cryptography refuses is part of the answer
        print(f"   {label}: cannot be built: {type(exc).__name__}: {str(exc)[:120]}")
