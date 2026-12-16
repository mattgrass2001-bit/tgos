import time, random
from cryptography.hazmat.primitives.asymmetric import dsa
from cryptography.hazmat.primitives import hashes, serialization
from cryptography import x509
# Construct a DSA public key with a big odd p (not prime) by hand: SPKI DER
def der_len(n):
    if n < 128: return bytes([n])
    b = n.to_bytes((n.bit_length()+7)//8, 'big'); return bytes([0x80|len(b)]) + b
def der(tag, body): return bytes([tag]) + der_len(len(body)) + body
def dint(v):
    b = v.to_bytes(v.bit_length()//8 + 1, 'big'); return der(0x02, b)
def spki(p, q, g, y):
    alg = der(0x30, der(0x06, bytes.fromhex("2a8648ce380401")) + der(0x30, dint(p)+dint(q)+dint(g)))
    return der(0x30, alg + der(0x03, b"\x00" + dint(y)))
from cryptography.hazmat.primitives.serialization import load_der_public_key
for bits in (3072, 4096, 8192, 10000, 10001):
    rng = random.Random(bits)
    p = (1 << (bits-1)) | rng.getrandbits(bits-1) | 1
    q = (1 << 255) | rng.getrandbits(255) | 1
    g = rng.getrandbits(bits-2) | 2
    y = rng.getrandbits(bits-2) | 3
    try:
        k = load_der_public_key(spki(p, q, g, y))
    except Exception as e:
        print(bits, "load refused:", e); continue
    sig_key = dsa.generate_private_key(2048)
    msg = b"tbs"*100
    sig = sig_key.sign(msg, hashes.SHA256())
    t = time.perf_counter(); n = 20; ok=0
    for _ in range(n):
        try: k.verify(sig, msg, hashes.SHA256())
        except Exception as e: err = e
    print(bits, f"{(time.perf_counter()-t)/n*1000:.2f} ms per failing verify", type(err).__name__)
