"""How much the development verifier writes to its state directory under a flood (E-217).

Runs in-process with the simulated TPM of tests/test_ima_seal.py: N honest attestations of the genuine fc45-generic
vector, each evidence body padded with an attester-reported runtime field of PAD bytes (the verifier keeps the body as
it was sent), then N_REFUSED refused requests through the real HTTP front end. Prints the bytes in <state>/results/ and
in audit.jsonl*. Works on the code before E-217 too (the limits are then simply not there).

    PYTHONPATH=src python3 evidence/fixes/verifier-disk/disk-use.py [store_limit_mib] [audit_limit_kib] | grep -v '^.verifier'

(the HTTP front end logs every request on standard output; the grep drops those lines)
"""
import json
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tests"))
import test_ima_seal as S  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier import service  # noqa: E402

N, PAD, N_REFUSED = 40, 2 * 1024 * 1024, 3000
VM = "fc45-generic"
if len(sys.argv) > 1:
    service.STORE_LIMIT = int(sys.argv[1]) * 1024 * 1024
if len(sys.argv) > 2:
    service.AUDIT_LIMIT = int(sys.argv[2]) * 1024


def size(paths) -> int:
    return sum(p.stat().st_size for p in paths if p.is_file())


with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    tpm = S.SimTPM(tmp)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    v = service.Verifier(trust, S.WK, tmp / "state")
    t0 = time.monotonic()
    for i in range(N):
        sid, body = S.evidence_body((tpm, v), VM, S.raw_log(VM), S.quoted_pcrs(VM), S.raw_ima(VM),
                                    runtime={"pad": "x" * PAD})
        assert v.appraise(sid, body)["result"]["quote"]["ok"]
    t1 = time.monotonic()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.make_handler(v))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}/v1/sessions"
    for _ in range(N_REFUSED):
        req = urllib.request.Request(url, data=b'{"not": "a session request"}', method="POST",
                                     headers={"Content-Type": "application/json"})
        try:
            urllib.request.urlopen(req, timeout=10)
        except urllib.error.HTTPError:
            pass
    httpd.shutdown()
    httpd.server_close()
    results = list((v.state / "results").iterdir())
    audit = sorted(p for p in v.state.iterdir() if p.name.startswith("audit.jsonl"))
    store = getattr(v, "store", None)        # the code before E-217 has no store and no audit limit
    print(json.dumps({
        "attestations": N, "evidence_padding_bytes": PAD, "seconds_for_attestations": round(t1 - t0, 1),
        "store_limit": store.limit if store else None, "results_files": len(results), "results_bytes": size(results),
        "refused_requests": N_REFUSED, "audit_limit": getattr(v, "audit_limit", None),
        "audit_files": [p.name for p in audit], "audit_bytes": size(audit),
    }, indent=1))
