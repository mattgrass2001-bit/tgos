import sys, time, hashlib, struct, base64, json, tempfile
from pathlib import Path
sys.path.insert(0, "src"); sys.path.insert(0, "tests")
import test_protocol_hardening as ph
import test_ima_seal as seal
from tgos.tpm import structures as s
from tgos.evidence import Evidence, derive_nonce
from tgos.verifier import service
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding

N = int(sys.argv[1]); wide = sys.argv[2] == "wide"
tmp = Path(tempfile.mkdtemp())
tpm = ph.QNTPM(tmp / "t")
v = ph.verifier_for(tpm, tmp / "state", qualified_signer="enforce")
sid, secret, _ = ph.session(v, tpm)
nonce = derive_nonce(sid, secret)
if wide:
    sels = [s.PCRSelection(s.ALG_SHA256, tuple(range(64))) for _ in range(16)]
    pcrs = {i: bytes(32) for i in range(64)}
else:
    sels = [s.PCRSelection(s.ALG_SHA256, tuple(range(16)))]
    pcrs = {i: bytes(32) for i in range(16)}
att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + ph._tpm2b(tpm.qualified_name) + ph._tpm2b(nonce)
       + struct.pack(">QIIB", 1, 7, 0, 1) + struct.pack(">Q", 1) + s.marshal_pcr_selection_list(sels) + ph._tpm2b(bytes(32)))
sig = struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + ph._tpm2b(tpm.ak.sign(att, padding.PKCS1v15(), hashes.SHA256()))
minimal = struct.pack("<I", 10) + hashlib.sha1(b"").digest() + struct.pack("<I", 1) + b"a" + struct.pack("<I", 0)
ima_bytes = minimal * N
ev = Evidence(session_id=sid, ek_public=tpm.ek_public, ek_certificate=None, ak_public=tpm.ak_public,
              quote_message=att, quote_signature=sig, quoted_pcrs={"sha256": pcrs},
              event_log=seal.raw_log("fc45-generic"), uefi_variables={}, runtime={}, ima_log=ima_bytes)
raw = ev.to_json().encode()
print("body MiB", len(raw)/2**20)
t = time.process_time(); w = time.time()
body = service.parse_request_json(raw, service.EVIDENCE_LIMITS)
res = v.appraise(sid, body)["result"]
print("cpu s", time.process_time()-t, "wall", time.time()-w, res["boot"]["boot_seal"]["state"], res["verdicts"]["eac_linux_v2_platform_requirements"]["state"])
