import sys, os
from pathlib import Path
sys.path.insert(0, "/tmp/rv-a4/src")
from cryptography import x509
from tgos.tpm import ekcert
import collections
roots = [Path("/tmp/rv-a4") / d for d in ("data", "tests", "evidence", "lab")]
cnt = collections.Counter(); bad = []
for root in roots:
    for p in root.rglob("*"):
        if not p.is_file() or p.stat().st_size > 200_000:
            continue
        b = p.read_bytes()
        certs = []
        if b"-----BEGIN CERTIFICATE-----" in b:
            try:
                certs = x509.load_pem_x509_certificates(b)
            except Exception:
                continue
        elif p.suffix.lower() in (".cer", ".crt", ".der"):
            try:
                certs = [x509.load_der_x509_certificate(b)]
            except Exception:
                continue
        for c in certs:
            try:
                why = ekcert._slow_key(c)
            except Exception as e:
                why = f"EXC {e}"
            try:
                pk = c.public_key(); kind = type(pk).__name__
            except Exception as e:
                kind = f"unreadable {type(e).__name__}"
            cnt[(str(root.name), kind, why == "")] += 1
            if why:
                bad.append((str(p.relative_to('/tmp/rv-a4')), why))
for k, v in sorted(cnt.items()): print(k, v)
for b in bad[:40]: print("REFUSED", b)
print(len(bad), "refused")
