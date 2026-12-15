# Make DER certificates with chosen serial numbers (0, negative, positive) for the tests.
import sys, datetime
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa, ec
from cryptography.hazmat.primitives.serialization import Encoding

def make(serial, cn="Test CA"):
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    now = datetime.datetime(2020, 1, 1)
    b = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
         .serial_number(1).not_valid_before(now).not_valid_after(now + datetime.timedelta(days=3650)))
    cert = b.sign(key, hashes.SHA256())
    der = cert.public_bytes(Encoding.DER)
    if serial == 1:
        return der
    # patch the serial INTEGER (02 01 01) in the TBS to 02 01 00 (zero) or 02 01 ff (-1); signature becomes invalid, fine
    i = der.index(b"\x02\x01\x01", 0, 40)
    new = {0: b"\x02\x01\x00", -1: b"\x02\x01\xff"}[serial]
    return der[:i] + new + der[i+3:]

if __name__ == "__main__":
    for s in (1, 0, -1):
        open(f"{sys.argv[1]}/serial{s}.der", "wb").write(make(s))
