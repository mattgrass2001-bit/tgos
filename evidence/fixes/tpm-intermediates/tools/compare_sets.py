"""Compare two sets of X.509 certificates by DER digest and by SubjectPublicKeyInfo digest, with a minimal DER walker
(no strict parsing: some vendor certificates are not strict DER)."""
import base64, hashlib, re, sys
from pathlib import Path

def tlv(b, i):
    tag = b[i]; l = b[i + 1]; j = i + 2
    if l & 0x80:
        n = l & 0x7F; l = int.from_bytes(b[j:j + n], "big"); j += n
    return tag, j, j + l          # tag, content start, end

def fields(der):
    _, s, _ = tlv(der, 0)                      # Certificate
    _, ts, te = tlv(der, s)                    # tbsCertificate
    out, i = [], ts
    while i < te:
        tag, cs, ce = tlv(der, i); out.append((tag, i, ce)); i = ce
    if out[0][0] == 0xA0: out = out[1:]        # version
    serial, sigalg, issuer, validity, subject, spki = out[:6]
    return der[subject[1]:subject[2]], der[spki[1]:spki[2]], der[validity[1]:validity[2]]

def cn(name):
    m = re.findall(rb"\x06\x03\x55\x04\x03[\x0c\x13\x14\x16\x1e](.)(.*)", name, re.S)
    if not m: return "?"
    n = m[-1][0][0]; return m[-1][1][:n].decode(errors="replace")

def certs_in(p):
    data = p.read_bytes()
    if b"-----BEGIN CERTIFICATE-----" in data:
        return [base64.b64decode(b"".join(x.split())) for x in re.findall(rb"-----BEGIN CERTIFICATE-----(.*?)-----END CERTIFICATE-----", data, re.S)]
    return [data]

def collect(paths):
    out = {}
    for p in paths:
        for der in certs_in(p):
            subj, spki, val = fields(der)
            out[hashlib.sha256(der).hexdigest()] = (hashlib.sha256(spki).hexdigest(), cn(subj), str(p))
    return out

tg = collect([p for p in Path(sys.argv[1]).rglob("*") if p.is_file() and p.suffix.lower() in (".crt", ".cer", ".pem", ".der")])
tt = collect([Path(a) for a in sys.argv[2:]])
tg_keys = {v[0] for v in tg.values()}
print(f"TGOS: {len(tg)} certificates; other set: {len(tt)} certificates")
print(f"identical certificates: {len(set(tg) & set(tt))}; other-set certificates whose key TGOS has: {sum(v[0] in tg_keys for v in tt.values())}")
missing = sorted({(v[1], v[0][:16]) for v in tt.values() if v[0] not in tg_keys})
print(f"other-set keys TGOS lacks: {len(missing)}")
for name, k in missing: print(f"  {name}  spki {k}...")
tt_keys = {v[0] for v in tt.values()}
only_tg = sorted({(v[1], v[2].split('/tpm-roots/')[-1]) for v in tg.values() if v[0] not in tt_keys})
print(f"TGOS keys the other set lacks: {len(only_tg)}")
for name, path in only_tg: print(f"  {name}  ({path})")
