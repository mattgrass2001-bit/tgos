"""A self-signed test certificate with the serial number 0, like the one in the db of the first real PC (that one is not in the repository). usage: serial-zero.py OUT.der"""
import datetime
import sys
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

key = ec.generate_private_key(ec.SECP256R1())
name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "TGOS lab: serial number 0")])
since = datetime.datetime(2020, 1, 1)
der = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1).not_valid_before(since)
       .not_valid_after(since + datetime.timedelta(days=9999)).sign(key, hashes.SHA256()).public_bytes(serialization.Encoding.DER))
one, zero = bytes.fromhex("a003020102" "020101"), bytes.fromhex("a003020102" "020100")        # the builder refuses 0
assert der.count(one) == 1
Path(sys.argv[1]).write_bytes(der.replace(one, zero))
