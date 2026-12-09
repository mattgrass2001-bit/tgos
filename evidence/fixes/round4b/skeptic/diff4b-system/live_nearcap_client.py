"""Skeptic (diff4b-system), S4B-1 step 8: ONE evidence body from a client without any TPM against a real `tgos verifier` process with the lab unit's
memory limit (lab/verifier-start.sh: MemoryMax=2G, MemorySwapMax=0). Waits for the answer at most LIMIT seconds.
WORD is repeated N times ('{i}' in it = the index); '1:name=element' is ONE parameter whose value is N comma-separated elements.
usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B live_nearcap_client.py PORT WORKDIR VM WORD N LIMIT"""
import base64
import http.client
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
from s4b1_common import R4, derive_nonce, expand, ph  # noqa: E402

port, work, vm, word, n, limit = int(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], sys.argv[4], int(sys.argv[5]), float(sys.argv[6])


def call(method: str, path: str, body: bytes | None, timeout: float):
    t = time.monotonic()
    try:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
        c.request(method, path, body, {"Content-Type": "application/json"} if body else {})
        r = c.getresponse()
        return r.status, r.read(), time.monotonic() - t
    except (OSError, http.client.HTTPException) as exc:
        return type(exc).__name__, str(exc).encode(), time.monotonic() - t


for _ in range(100):
    if call("GET", "/healthz", None, 5)[0] == 200:
        break
    time.sleep(0.1)
tpm = ph.QNTPM(work / "notpm")                              # software keys in memory, an EK certificate from an unknown CA
b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731
code, ans, _ = call("POST", "/v1/sessions", json.dumps({"ek_public": b64(tpm.ek_public), "ek_chain": [], "ek_certificate": b64(tpm.ek_cert_der),
                                                        "ak_public": b64(tpm.ak_public)}).encode(), 60)
assert code == 200, ans
sess = json.loads(ans)
sid, secret = sess["session_id"], tpm.activate_credential(base64.b64decode(sess["credential"]))
raw = R4.with_kargs(vm, expand(word, n))
wire = json.dumps(ph.body(tpm, sid, derive_nonce(sid, secret), vm, log_bytes=raw, include_ima=False)).encode()
code, ans, dt = call("POST", f"/v1/sessions/{sid}/evidence", wire, limit)
alive = call("GET", "/healthz", None, 5)[0] == 200
what = (f"HTTP {code}, signed result of {len(ans) / 1048576:.1f} MiB, verdict {json.loads(ans)['result']['verdicts']['eac_linux_v2_platform_requirements']['state']}"
        if code == 200 else f"HTTP {code}: {ans[:80]!r}" if isinstance(code, int) else f"no answer ({code})")
print(f"{n:>9,} x {word:17} on {vm:18} body {len(wire) / 1048576:5.2f} MiB: {what} after {dt:5.1f} s; verifier {'alive' if alive else 'GONE'}", flush=True)
