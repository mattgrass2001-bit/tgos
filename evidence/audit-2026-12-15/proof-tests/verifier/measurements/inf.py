import sys, json, base64, tempfile
from pathlib import Path
sys.path.insert(0, "src"); sys.path.insert(0, "tests")
import test_protocol_hardening as ph
from tgos.evidence import derive_nonce
from tgos.verifier import service
tmp = Path(tempfile.mkdtemp())
tpm = ph.QNTPM(tmp / "t"); v = ph.verifier_for(tpm, tmp / "s", qualified_signer="enforce")
sid, secret, _ = ph.session(v, tpm)
b = ph.body(tpm, sid, derive_nonce(sid, secret))
raw = json.dumps(b).replace('"runtime": {}', '"runtime": {"virtualization": 1e999, "kernel_release": 1e999}').encode()
body = service.parse_request_json(raw, service.EVIDENCE_LIMITS)
out = json.dumps(v.appraise(sid, body))
print("Infinity" in out, out[out.find('"virtualization"'):out.find('"virtualization"')+30])
try:
    json.loads(out, parse_constant=lambda c: (_ for _ in ()).throw(ValueError(c)))
except ValueError as e: print("strict parser refuses the signed result:", e)
