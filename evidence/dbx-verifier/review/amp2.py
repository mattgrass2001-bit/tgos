import sys, json
sys.path[:0] = ["src", "tests"]
import test_dbx_verdict as T, test_ima_seal as S
from tgos.eventlog import tcg
N = int(sys.argv[1])
raw = T.protected_log() + b"".join(S.tcg_event(4, tcg.EV_EFI_ACTION, b"Returning from EFI Application from Boot Option") for _ in range(N))
c, v = T.appraise(raw)
print(f"pre-existing markers N={N} log={len(raw)} checks_json={len(json.dumps({k: x.to_dict() for k, x in c.items()}))}")
