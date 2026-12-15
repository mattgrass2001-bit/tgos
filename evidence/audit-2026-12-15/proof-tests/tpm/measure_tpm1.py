"""Wall-clock of one real Verifier.appraise with a 300,000-entry IMA list: genuine-shaped selection vs TPM-1 selection."""
import base64, hashlib, json, struct, sys, time, tempfile
from pathlib import Path
import tgos
REPO = Path(tgos.__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "tests"))
import test_protocol_hardening as ph
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding
from tgos.evidence import Evidence, derive_nonce
from tgos.tpm import structures as s
from tgos.verifier import service

def tpm2b(b): return struct.pack(">H", len(b)) + b
ima = (struct.pack("<I", 10) + bytes(20) + struct.pack("<I", 1) + b"x" + struct.pack("<I", 0)) * service.MAX_IMA_ENTRIES
print("IMA list bytes:", len(ima), "base64:", len(base64.b64encode(ima)))
work = Path(tempfile.mkdtemp())
tpm = ph.QNTPM(work / "tpm")
v = ph.verifier_for(tpm, work / "state", qualified_signer="enforce")
for label, sel in (("genuine-shaped (sha256 PCR 0-15)", [s.PCRSelection(s.ALG_SHA256, tuple(range(16)))]),
                   ("TPM-1 (16 x sha256 PCR 0-63)", [s.PCRSelection(s.ALG_SHA256, tuple(range(64)))] * 16)):
    sess = v.create_session({"ek_public": base64.b64encode(tpm.ek_public).decode(),
                             "ak_public": base64.b64encode(tpm.ak_public).decode(),
                             "ek_certificate": base64.b64encode(b"junk").decode()})
    sid = sess["session_id"]
    nonce = derive_nonce(sid, tpm.activate_credential(base64.b64decode(sess["credential"])))
    att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + tpm2b(tpm.qualified_name) + tpm2b(nonce)
           + struct.pack(">QIIB", 1, 0, 0, 1) + struct.pack(">Q", 0) + s.marshal_pcr_selection_list(sel)
           + tpm2b(hashlib.sha256(b"x").digest()))
    sig = struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + tpm2b(tpm.ak.sign(att, padding.PKCS1v15(), hashes.SHA256()))
    ev = Evidence(session_id=sid, ek_public=tpm.ek_public, ak_public=tpm.ak_public, quote_message=att, quote_signature=sig,
                  quoted_pcrs={"sha256": {p: bytes(32) for p in range(64)}}, event_log=b"", ima_log=ima)
    raw = ev.to_json().encode()
    body = service.parse_request_json(raw, service.EVIDENCE_LIMITS)   # the real pre-scan accepts it
    t = time.perf_counter()
    r = v.appraise(sid, body)["result"]
    print(f"{label}: request {len(raw)} bytes, appraise {time.perf_counter() - t:.1f} s, verdict "
          f"{r['verdicts']['eac_linux_v2_platform_requirements']['state']}", flush=True)
