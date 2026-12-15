"""Run the development PC's chain shape through one ekcert.py: the old one (ae04419) refuses it, the new one accepts it
under an anchor marked as Intel's On-Die CA and refuses it under another. Synthetic keys; the real chain is only in the TPM."""
import importlib.util, sys, hashlib
from pathlib import Path
sys.path.insert(0, "tests"); sys.path.insert(0, "src")
import test_audit_ekcert as T
from cryptography.hazmat.primitives import serialization
from tgos.tpm import ekcert as new
spec = importlib.util.spec_from_file_location("tgos.tpm.ekcert_old", sys.argv[1]); old = importlib.util.module_from_spec(spec)
sys.modules["tgos.tpm.ekcert_old"] = old; spec.loader.exec_module(old)
import tempfile

from cryptography.hazmat.primitives.asymmetric import rsa
from tgos.tpm import structures as s
import test_ima_seal as S
k = rsa.generate_private_key(65537, 2048); area = s.parse_public(S._public_area(k, True))
_, rootc, chain, pk = T.on_die_chain()
leaf = T.ek_leaf("PTT CA", k, pk)
tmp = Path(tempfile.mkdtemp())
for name, mod in (("ae04419", old), ("KI-90", new)):
    for intel in (False, True):
        p = tmp / "root.pem"; p.write_bytes(rootc.public_bytes(T.PEM))
        st = mod.TrustStore(); st.add_file(p, "physical", "test/root.pem")
        if intel and hasattr(mod, "INTEL_ON_DIE_ANCHOR_KEYS"):
            spki = rootc.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
            mod.INTEL_ON_DIE_ANCHOR_KEYS[hashlib.sha256(spki).hexdigest()] = "test root"
        res = mod.validate_ek_certificate(leaf.public_bytes(T.DER), area, st, [c.public_bytes(T.DER) for c in chain])
        print(f"{name:8} anchor {'marked as Intel On-Die' if intel else 'other physical':24} ok={res.ok} trust={res.trust}")
        for pr in res.problems:
            print(f"         problem: {pr}")
