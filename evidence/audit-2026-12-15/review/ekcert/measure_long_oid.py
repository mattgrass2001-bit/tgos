"""CPU of one EK certificate whose extKeyUsage holds ONE OBJECT IDENTIFIER with a sub-identifier of N continuation
bytes. The leaf is read before any signature is checked; the leaf has no size limit except the 1 MiB session body.
Usage (from the review tree): python3 -I evidence/audit-2026-12-15/review/ekcert/measure_long_oid.py <src dir> N [N ...] [--session]"""
import base64, datetime as dt, sys, time
from pathlib import Path
if __name__ == "__main__":
    sys.path.insert(0, str(Path(sys.argv[1]).resolve()))
sys.path.insert(0, "tests")
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, rsa
from cryptography.x509.oid import NameOID
from tgos.tpm import ekcert, structures as s
import test_ima_seal as S

def tlv(tag, c):
    n = len(c)
    if n < 0x80: return bytes([tag, n]) + c
    b = n.to_bytes((n.bit_length() + 7) // 8, "big"); return bytes([tag, 0x80 | len(b)]) + b + c

def leaf(pub, n):
    k = ec.generate_private_key(ec.SECP256R1())
    oid = tlv(0x06, b"\x2b" + b"\x81" * n + b"\x01")
    now = dt.datetime.now(dt.timezone.utc)
    return (x509.CertificateBuilder().subject_name(x509.Name([])).issuer_name(
        x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "x")])).public_key(pub).serial_number(1)
        .not_valid_before(now).not_valid_after(now + dt.timedelta(days=1))
        .add_extension(x509.UnrecognizedExtension(x509.ObjectIdentifier("2.5.29.37"), tlv(0x30, oid)), critical=False)
        .sign(k, hashes.SHA256()).public_bytes(serialization.Encoding.DER))

if __name__ == "__main__":
    args = [a for a in sys.argv[2:] if not a.startswith("--")]
    if "--session" in sys.argv:
        from tgos.verifier.service import Verifier, VerifierError
        import tempfile
        tpm = S.SimTPM(Path(tempfile.mkdtemp()))
        for n in map(int, args):
            der = leaf(tpm.ek.public_key(), n)
            body = {"ek_public": S._b64(tpm.ek_public), "ak_public": S._b64(tpm.ak_public), "ek_certificate": S._b64(der)}
            import json
            size = len(json.dumps(body))
            v = Verifier(ekcert.TrustStore(), S.WK, Path(tempfile.mkdtemp()))
            t = time.process_time()
            try:
                out = v.create_session(body)["ek_certificate"]["problems"][:1]
            except Exception as exc:
                out = f"{type(exc).__name__}: {str(exc)[:80]}"
            print(f"create_session: N={n} body={size} bytes cpu={time.process_time() - t:.1f}s -> {out}", flush=True)
    else:
        key = rsa.generate_private_key(65537, 2048)
        ek = s.parse_public(S._public_area(key, True))
        for n in map(int, args):
            der = leaf(key.public_key(), n)
            t = time.process_time()
            try:
                out = ekcert.validate_ek_certificate(der, ek, ekcert.TrustStore()).problems[:1]
            except Exception as exc:
                out = f"raised {type(exc).__name__}: {str(exc)[:80]}"
            print(f"validate_ek_certificate: N={n} cert={len(der)} bytes cpu={time.process_time() - t:.1f}s -> {out}", flush=True)
