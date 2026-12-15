# List every certificate file in the given tree whose serial number is not positive (or that does not load).
import sys, os, warnings
from cryptography import x509
warnings.simplefilter("ignore")
root = sys.argv[1]
n = bad = 0
for dp, dn, fn in os.walk(root):
    for f in fn:
        p = os.path.join(dp, f)
        if not f.lower().endswith((".pem", ".crt", ".cer", ".der")):
            continue
        data = open(p, "rb").read()
        try:
            certs = x509.load_pem_x509_certificates(data) if b"-----BEGIN CERT" in data else [x509.load_der_x509_certificate(data)]
        except Exception as e:
            print("NOLOAD", os.path.relpath(p, root), type(e).__name__, str(e)[:80]); continue
        for c in certs:
            n += 1
            if c.serial_number <= 0:
                bad += 1
                print("NONPOS", os.path.relpath(p, root), c.serial_number)
print("certificates:", n, "non-positive:", bad)
