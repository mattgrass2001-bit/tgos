import time, datetime as dt
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, ec, dsa, ed448
from cryptography.x509.oid import NameOID
NOW = dt.datetime.now(dt.timezone.utc)
X = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "X")])
def cert(pub, signer, h=hashes.SHA256()):
    return x509.load_der_x509_certificate((x509.CertificateBuilder().subject_name(X).issuer_name(X).public_key(pub)
        .serial_number(1).not_valid_before(NOW).not_valid_after(NOW+dt.timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .sign(signer, h)).public_bytes(serialization.Encoding.DER))
def bench(name, key, h=hashes.SHA256()):
    try:
        c = cert(key.public_key(), key, h if not isinstance(key, ed448.Ed448PrivateKey) else None)
    except Exception as e:
        print(name, "cannot build:", e); return
    t = time.perf_counter(); n=50
    for _ in range(n): c.verify_directly_issued_by(c)
    print(f"{name}: {(time.perf_counter()-t)/n*1000:.3f} ms per check")
bench("rsa2048", rsa.generate_private_key(65537, 2048))
bench("rsa4096", rsa.generate_private_key(65537, 4096))
for curve in (ec.SECP256R1(), ec.SECP521R1(), ec.BrainpoolP512R1(), ):
    try:
        bench(curve.name, ec.generate_private_key(curve))
    except Exception as e: print(curve.name, "error", e)
bench("ed448", ed448.Ed448PrivateKey.generate())
try:
    t=time.perf_counter(); k = dsa.generate_private_key(3072); print("dsa3072 gen", time.perf_counter()-t)
    bench("dsa3072", k)
except Exception as e: print("dsa", e)
