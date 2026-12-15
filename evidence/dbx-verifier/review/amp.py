import sys, json, time
sys.path[:0] = ["src", "tests"]
import test_dbx_verdict as T
from tgos.policy.checks import Check
N = int(sys.argv[1])
raw = T.protected_log() + b"".join(T.record(4, T.EV_APP, b"", T.X64_SHIM) for _ in range(N))
t = time.time()
c, v = T.appraise(raw)
size = len(json.dumps({k: x.to_dict() for k, x in c.items()}))
print(f"N={N} log={len(raw)} bytes checks_json={size} bytes K-1 detail={len(c['K-1'].detail)} state={v['state']} {time.time()-t:.1f}s")
