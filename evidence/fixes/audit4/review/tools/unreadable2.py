import sys, time, datetime as dt
sys.path.insert(0, "/tmp/rv-a4/src")
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID
from tgos.tpm import ekcert

def tlv(tag, body):
    n = len(body)
    L = bytes([n]) if n < 128 else (lambda b: bytes([0x80 | len(b)]) + b)(n.to_bytes((n.bit_length() + 7) // 8, "big"))
    return bytes([tag]) + L + body

def read(buf, pos):
    first = buf[pos + 1]
    if first < 0x80:
        return pos + 2, pos + 2 + first
    n = first & 0x7F
    return pos + 2 + n, pos + 2 + n + int.from_bytes(buf[pos + 2:pos + 2 + n], "big")

key = ec.generate_private_key(ec.SECP256R1())
X = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "X")])
now = dt.datetime.now(dt.timezone.utc)
base = (x509.CertificateBuilder().subject_name(X).issuer_name(X).public_key(key.public_key()).serial_number(1)
        .not_valid_before(now).not_valid_after(now + dt.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(key, hashes.SHA256()))
der = base.public_bytes(serialization.Encoding.DER)
spki = key.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
cs, ce = read(der, 0)
ts, te = read(der, cs)
tbs_body = der[ts:te]
rest = der[te:ce]
for label, new in [
    ("unknown OID, 12 KB key", tlv(0x30, tlv(0x30, tlv(0x06, bytes.fromhex("2b0601040182371501"))) + tlv(0x03, b"\x00" + b"\x01" * 12000))),
]:
    nb = tbs_body.replace(spki, new)
    cert_der = tlv(0x30, tlv(0x30, nb) + rest)
    c = x509.load_der_x509_certificate(cert_der)
    try:
        c.public_key(); r = "loads"
    except Exception as e:
        r = f"{type(e).__name__}: {str(e)[:70]}"
    print(label, "| public_key():", r, "| _slow_key:", repr(ekcert._slow_key(c)))
    t = time.perf_counter()
    for _ in range(1000):
        ekcert._issued_by(base, c)
    print(f"  _issued_by with this parent: {(time.perf_counter() - t):.4f} ms per check")
