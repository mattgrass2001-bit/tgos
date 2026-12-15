import sys, time, hashlib, struct
sys.path.insert(0, "src"); sys.path.insert(0, "tests")
from tgos.tpm import structures as s, quote
from tgos.verifier import service
from tgos.eventlog import ima
sels = [s.PCRSelection(s.ALG_SHA256, tuple(range(64))) for _ in range(16)]
att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + struct.pack(">H",0) + struct.pack(">H",32)+bytes(32)
       + struct.pack(">QIIB", 1, 7, 0, 1) + struct.pack(">Q", 1) + s.marshal_pcr_selection_list(sels) + struct.pack(">H",32)+bytes(32))
a = s.parse_attest(att)
print(len(a.pcr_selections), [len(x.pcrs) for x in a.pcr_selections][:2])
pcr = {"sha256": {i: bytes(32) for i in range(64)}}
t=time.time()
for _ in range(200):
    quote.expected_pcr_digest(a, pcr, s.ALG_SHA256)
print("per call ms", (time.time()-t)/200*1000)
