"""KI-68: check the two AMD fTPM roots stored under data/tpm-roots/physical/amd (record: ki68.md).

For each stored root that has its own `source` in data/tpm-roots/index.json: the SHA-256 against the index, the
self-signature, BasicConstraints and keyUsage, the validity, the key id (SHA-1 of the public key bits, as the
SubjectKeyIdentifier extension), and how many stored intermediates it verifies with an exact issuer-name match.
Also counts the stored intermediates that name the same issuer, and how many of them no stored root verifies.
Usage, from the repository's root: python3 evidence/audit-2026-12-15/fixes/ki68_verify_roots.py
Prints no path outside the repository.
"""
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "src"))
sys.dont_write_bytecode = True
from cryptography import x509  # noqa: E402

from tgos.tpm import ekcert  # noqa: E402

ROOTS = REPO / "data" / "tpm-roots"
index = json.loads((ROOTS / "index.json").read_text())
inter = []
for e in index["files"]:
    if e["kind"] == "intermediates" and "source" not in e:
        try:
            inter.append((e["file"], ekcert.load_certificate((ROOTS / e["file"]).read_bytes())))
        except ValueError:
            pass                                   # a non-strict intermediate: not used for this check
roots = []
for e in index["files"]:
    if "source" not in e:
        continue
    raw = (ROOTS / e["file"]).read_bytes()
    c = ekcert.load_certificate(raw)
    ski = c.extensions.get_extension_for_class(x509.SubjectKeyIdentifier).value.digest.hex()
    bc = c.extensions.get_extension_for_class(x509.BasicConstraints)
    ku = c.extensions.get_extension_for_class(x509.KeyUsage)
    ok = [f for f, i in inter if i.issuer == c.subject and ekcert._signed_by(i, c.public_key())]
    roots.append(c)
    print(f"{e['file']}\n  sha256 {hashlib.sha256(raw).hexdigest()} matches index: {hashlib.sha256(raw).hexdigest() == e['sha256']}"
          f"\n  self-signed: subject == issuer {c.subject == c.issuer}, signature verifies "
          f"{ekcert._signed_by(c, c.public_key())}"
          f"\n  BasicConstraints cA={bc.value.ca} (critical {bc.critical}); keyCertSign={ku.value.key_cert_sign} (critical {ku.critical})"
          f"\n  valid {c.not_valid_before_utc.date()} to {c.not_valid_after_utc.date()}; key id {ski}"
          f"\n  stored intermediates it verifies (exact issuer name + signature): {len(ok)}; "
          f"listed in the index entry: {len(e['source']['verifies'])}; lists agree: {sorted(ok) == e['source']['verifies']}")
named = [(f, i) for f, i in inter if i.issuer == roots[0].subject]
unreached = [f for f, i in named if not any(i.issuer == r.subject and ekcert._signed_by(i, r.public_key()) for r in roots)]
print(f"stored package intermediates naming that issuer: {len(named)}; verified by neither root: {len(unreached)}")
