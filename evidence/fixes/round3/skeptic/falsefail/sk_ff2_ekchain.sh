#!/bin/bash
# Skeptic (falsefail FF3-2): independent check, with OpenSSL instead of the reviewer's DER splitter, that the Intel
# first-generation On-Die CA path root -> 'OnDie CA CSME Intermediate CA' -> 'On Die CSME P_TGL 00002004 Issuing CA' is
# genuine and that only TGOS's strict parser rejects it; then what TGOS does with it (store, chain walk, TPM-1).
# Only the hash-pinned certificates in data/tpm-roots are read. No network.
# Run as root inside tgos-lab:  cd <repo> && bash evidence/fixes/round3/skeptic/falsefail/sk_ff2_ekchain.sh
set -u
cd "$(dirname "$0")/../../../../.." || exit 1
T=$(mktemp -d)
I=data/tpm-roots/intermediates/intel; P=data/tpm-roots/physical/intel
echo "== $(date -u)  $(openssl version)"
echo "== pinned hashes (data/tpm-roots/index.json) vs files"
python3 - <<'PY'
import hashlib, json
idx = json.load(open("data/tpm-roots/index.json"))
files = idx.get("files", idx) if isinstance(idx, dict) else idx
want = ("OnDie_CA_CSME_Intermediate.cer", "TGL_PROD_00002004_OnDie_CA.cer", "OnDie_CA_RootCA_Certificate.cer")
def walk(o):
    if isinstance(o, dict):
        yield o
        for v in o.values(): yield from walk(v)
    elif isinstance(o, list):
        for v in o: yield from walk(v)
for e in walk(idx):
    path = str(e.get("path") or e.get("file") or "")
    if path.endswith(want):
        real = hashlib.sha256(open("data/tpm-roots/" + path, "rb").read()).hexdigest() if not path.startswith("data/") else hashlib.sha256(open(path, "rb").read()).hexdigest()
        print(f"  {path}: pinned {str(e.get('sha256'))[:16]} actual {real[:16]} {'OK' if real == e.get('sha256') else 'MISMATCH'}  note={e.get('encoding_note') or e.get('note') or ''}")
PY
for f in $P/OnDie_CA_RootCA_Certificate.cer $I/OnDie_CA_CSME_Intermediate.cer $I/TGL_PROD_00002004_OnDie_CA.cer; do
  b=$(basename "$f" .cer); openssl x509 -inform DER -in "$f" -out "$T/$b.pem" 2>/dev/null || echo "openssl cannot read $f"
  echo "--- $b: $(openssl x509 -in "$T/$b.pem" -noout -subject -issuer -dates 2>&1 | tr '\n' ' ')"
done
echo "== outer signatureAlgorithm of the CSME intermediate (RFC 5758: parameters MUST be absent for ecdsa-with-SHA384)"
openssl asn1parse -inform DER -in $I/OnDie_CA_CSME_Intermediate.cer 2>&1 | grep -n -A1 "ecdsa-with-SHA384" | head -6
echo "== OpenSSL chain verification, root as the only trust anchor (no -partial_chain):"
echo -n "  TGL issuing CA via the CSME intermediate: "
openssl verify -CAfile "$T/OnDie_CA_RootCA_Certificate.pem" -untrusted "$T/OnDie_CA_CSME_Intermediate.pem" "$T/TGL_PROD_00002004_OnDie_CA.pem" 2>&1 | tr '\n' ' '; echo
echo -n "  control, CSME intermediate withheld: "
openssl verify -CAfile "$T/OnDie_CA_RootCA_Certificate.pem" "$T/TGL_PROD_00002004_OnDie_CA.pem" 2>&1 | tr '\n' ' '; echo
echo -n "  same with -x509_strict: "
openssl verify -x509_strict -CAfile "$T/OnDie_CA_RootCA_Certificate.pem" -untrusted "$T/OnDie_CA_CSME_Intermediate.pem" "$T/TGL_PROD_00002004_OnDie_CA.pem" 2>&1 | tr '\n' ' '; echo
echo "== TGOS (PYTHONPATH=src): strict parse, documented verifier store, and a TPM that supplies the intermediate itself"
PYTHONPATH=src python3 - <<'PY'
from pathlib import Path
from cryptography import x509
from tgos.tpm import ekcert
I = Path("data/tpm-roots/intermediates/intel")
try:
    x509.load_der_x509_certificate((I / "OnDie_CA_CSME_Intermediate.cer").read_bytes()); print("  strict parse: OK")
except Exception as exc:
    print(f"  strict parse of the CSME intermediate: {type(exc).__name__}: {str(exc)[:110]}")
store = ekcert.TrustStore()
store.add_dir(Path("data/tpm-roots/physical"), "physical")
skipped = store.add_dir(Path("data/tpm-roots/intermediates"), "physical", as_intermediate=True)
print(f"  store as cli.py builds it: {len(store.anchors)} anchors, {len(store.intermediates)} intermediates, skipped: "
      f"{[s.split(':')[0] for s in skipped]}")
tgl = x509.load_der_x509_certificate((I / "TGL_PROD_00002004_OnDie_CA.cer").read_bytes())
issuers = [c for c in store.intermediates if c.subject == tgl.issuer] + [a for a in store.anchors if a.subject_der == tgl.issuer.public_bytes()]
print(f"  issuers of the TGL issuing CA available to the walk: {len(issuers)}")
# A real TPM sends its on-die certificates as ek_chain. If it also sent the CSME intermediate, the walk parses it strictly:
from tgos.tpm.structures import parse_public
ek = parse_public(Path("tests/vectors/tgos-dev-protected/ek.pub").read_bytes())
try:
    r = ekcert.validate_ek_certificate((I / "TGL_PROD_00002004_OnDie_CA.cer").read_bytes(), ek, store,
                                       extra_intermediates=[(I / "OnDie_CA_CSME_Intermediate.cer").read_bytes()])
    print(f"  walk with the intermediate supplied as ek_chain: anchor={r.anchor or '-'} problems={r.problems}")
except Exception as exc:
    print(f"  walk with the intermediate supplied as ek_chain: raises {type(exc).__name__}: {str(exc)[:100]}")
PY
rm -rf "$T"
