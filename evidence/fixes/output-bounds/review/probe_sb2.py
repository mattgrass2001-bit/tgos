"""Reviewer probe: SB-2 with many distinct PCR 7 authority events. PYTHONPATH=src:tests python3 evidence/fixes/output-bounds/review/probe_sb2.py"""
import json, struct, sys
sys.path.insert(0, "tests")
import test_dbx_verdict as T, test_ima_seal as S
from tgos.eventlog import tcg
base = T.protected_log()
def varname(name, data=b"", guid=b"\x01" * 16):
    n = name.encode("utf-16-le"); return guid + struct.pack("<QQ", len(name), len(data)) + n + data
for n in (100, 1000, 5000, 20000):
    raw = base + b"".join(S.tcg_event(7, tcg.EV_EFI_VARIABLE_AUTHORITY, varname("Var%d" % i, b"zz")) for i in range(n))
    c, v = T.appraise(raw)
    d = c["SB-2"].to_dict()
    print(n, "SB-2 bytes", len(json.dumps(d)), "detail", len(d["detail"]), {k: len(json.dumps(x)) for k, x in d["evidence"].items() if len(json.dumps(x)) > 1000})
print(d["detail"][:300]); 
