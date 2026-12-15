"""Worst-case CPU of one validate_ek_certificate call with an attacker-made ek_chain (16 certificates, the verifier's
limit, service.py:544), old code vs new code. Usage (run from the review tree):
    python3 -I evidence/audit-2026-12-15/review/ekcert/measure_walk_cpu.py <src dir>
All 16 chain certificates share one subject S (= issuer S) and carry RSA-3072 keys whose public exponent is ~3070
bits (the largest OpenSSL accepts for n <= 3072 bits). Certificate 0 is self-signed; the EK leaf names S and is signed
by certificate 0's key. So every walk step has a candidate that verifies (certificate 0 itself) and the walk runs its
6 steps; at each step every certificate named S is tried."""
import datetime as dt, hashlib, math, secrets, sys, time
from pathlib import Path
src = Path(sys.argv[1]).resolve()
sys.path.insert(0, str(src)); sys.path.insert(0, "tests")
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, ec
from cryptography.x509.oid import NameOID
from tgos.tpm import ekcert, structures as s
import test_ima_seal as S

def tlv(tag, c):
    n = len(c)
    if n < 0x80: return bytes([tag, n]) + c
    b = n.to_bytes((n.bit_length() + 7) // 8, "big"); return bytes([tag, 0x80 | len(b)]) + b + c

def gen_prime(bits):
    from cryptography.hazmat.primitives.asymmetric import rsa as _r
    k = _r.generate_private_key(65537, bits * 2)
    return k.private_numbers().p, k.private_numbers().q

def big_e_key():
    p, q = gen_prime(1536)
    n, phi = p * q, (p - 1) * (q - 1)
    while True:
        d = secrets.randbits(512) | 1
        if math.gcd(d, phi) == 1: break
    e = pow(d, -1, phi)
    return n, e, d

SHA256_RSA = bytes.fromhex("300d06092a864886f70d01010b0500")
DI = bytes.fromhex("3031300d060960864801650304020105000420")

def sign_raw(tbs, n, d):
    k = (n.bit_length() + 7) // 8
    t = DI + hashlib.sha256(tbs).digest()
    em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    return pow(int.from_bytes(em, "big"), d, n).to_bytes(k, "big")

NOW = dt.datetime.now(dt.timezone.utc)
dummy = rsa.generate_private_key(65537, 2048)
def name(cn): return x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])

def cert(subject, issuer, pub, signer_n, signer_d, ca=True, extra=()):
    b = (x509.CertificateBuilder().subject_name(name(subject) if subject else x509.Name([])).issuer_name(name(issuer))
         .public_key(pub).serial_number(x509.random_serial_number())
         .not_valid_before(NOW - dt.timedelta(days=1)).not_valid_after(NOW + dt.timedelta(days=100)))
    b = b.add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
    for e_, c in extra: b = b.add_extension(e_, critical=c)
    tbs = b.sign(dummy, hashes.SHA256()).tbs_certificate_bytes
    return tlv(0x30, tbs + SHA256_RSA + tlv(0x03, b"\x00" + sign_raw(tbs, signer_n, signer_d)))

keys = [big_e_key() for _ in range(16)]
pubs = [rsa.RSAPublicNumbers(e, n).public_key() for n, e, d in keys]
chain = [cert("S", "S", pubs[i], keys[0][0], keys[0][2]) for i in range(16)]   # all signed by key 0: only #0 self-verifies
ekkey = rsa.generate_private_key(65537, 2048)
ek = s.parse_public(S._public_area(ekkey, True))
san = x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "id:494E5443")]))])
leaf = cert("", "S", ekkey.public_key(), keys[0][0], keys[0][2], ca=False,
            extra=((x509.ExtendedKeyUsage([x509.ObjectIdentifier("2.23.133.8.1")]), False), (san, True)))
print("e bits:", keys[0][1].bit_length(), "cert sizes:", max(len(c) for c in chain))
store = ekcert.TrustStore()
roots = Path("data/tpm-roots")
store.add_dir(roots / "physical", "physical"); store.add_dir(roots / "intermediates", "physical", as_intermediate=True)
getattr(store, "verify_lenient", lambda: None)()
for label, extra in (("no chain", []), ("16 big-e certs", chain), ("16 big-e certs, reversed", chain[::-1])):
    t = time.process_time()
    try:
        r = ekcert.validate_ek_certificate(leaf, ek, store, extra_intermediates=extra)
        out = (r.ok, r.trust, r.problems[:2])
    except Exception as exc:
        out = ("raised", type(exc).__name__, str(exc)[:100])
    print(f"{label:28s} cpu={time.process_time() - t:6.2f}s  {out}")
