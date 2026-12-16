"""For each certificate of another TPM CA bundle whose key TGOS does not store, say whether it parses strictly, whether it
is a CA, and whether a stored TGOS anchor or intermediate issues it (name match and signature)."""
import base64, hashlib, re, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1] + "/src")
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from tgos.tpm import ekcert

data = Path(sys.argv[1]) / "data" / "tpm-roots"
st = ekcert.TrustStore()
st.add_dir(data / "physical", "physical")
st.add_dir(data / "intermediates", "physical", as_intermediate=True)
st.verify_lenient()
have = set()
for p in data.rglob("*"):
    if p.is_file() and p.suffix.lower() in (".crt", ".cer", ".pem", ".der"):
        b = p.read_bytes()
        ders = [base64.b64decode(b"".join(x.split())) for x in re.findall(rb"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----", b, re.S)] if b"-----BEGIN" in b else [b]
        for d in ders:
            try:
                c = x509.load_der_x509_certificate(d)
                have.add(hashlib.sha256(c.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest())
            except Exception:
                pass
bundle = Path(sys.argv[2]).read_bytes()
seen = set()
for m in re.findall(rb"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----", bundle, re.S):
    der = base64.b64decode(b"".join(m.split()))
    try:
        c = x509.load_der_x509_certificate(der)
    except Exception as e:
        print(f"NOT STRICT  sha256 {hashlib.sha256(der).hexdigest()[:16]}  {str(e)[:60]}")
        continue
    k = hashlib.sha256(c.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)).hexdigest()
    if k in have or k in seen:
        continue
    seen.add(k)
    try:
        bc = c.extensions.get_extension_for_class(x509.BasicConstraints).value.ca
    except x509.ExtensionNotFound:
        bc = None
    by = [a.display for a in st.anchors if a.issues(c)]
    by += ["(intermediate) " + i.subject.rfc4514_string() for i in st.intermediates
           if i.subject == c.issuer and ekcert._signed_by(c, i.public_key())]
    print(f"{c.subject.rfc4514_string()[:70]:70} CA={bc} until {c.not_valid_after_utc.date()} issued_by={by[:1] or 'NONE'}")
