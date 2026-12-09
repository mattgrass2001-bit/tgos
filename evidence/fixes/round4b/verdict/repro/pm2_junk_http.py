#!/usr/bin/env python3
"""Prover (round 4): what a remote attester gets back over HTTP when its runtime.protected_enforcement carries a
holder whose pid/starttime is not hashable (attester-shaped JSON), on the genuine tgos-dev-protected vector.

The REAL HTTP handler (tgos.verifier.service.make_handler + VerifierHTTPServer) runs in-process on 127.0.0.1:8094
(prover port); only the TPM key handling is simulated (tests/test_ima_seal.SimTPM). Control: the same evidence with
an honest, hashable holder entry.
Run from the repo root in tgos-lab:  PYTHONPATH=src:tests python3 evidence/fixes/round4/prover/pm2_junk_http.py
"""
import copy
import dataclasses
import json
import sys
import tempfile
import threading
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import d008_end_to_end as D  # noqa: E402  (fake 0.1.2 root -> agent-shaped runtime)
import test_ima_seal as S  # noqa: E402
from tgos.status import collectors  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier, VerifierHTTPServer, make_handler  # noqa: E402

PORT = 8094
VM = "tgos-dev-protected"


def post(path: str, body: dict) -> tuple[int, dict]:
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}{path}", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def main() -> int:
    work = Path(tempfile.mkdtemp(prefix="pm2junk-"))
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="prover")
    v = Verifier(trust, S.WK, work / "state")
    httpd = VerifierHTTPServer(("127.0.0.1", PORT), make_handler(v), max_threads=4)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory() as d:
            rt = dataclasses.asdict(collectors.collect_runtime(root=str(D.build_root(Path(d), "honest"))))
        rt["virtualization"] = "kvm"
        cases = {"control: a live holder with integer pid/starttime": [{"pid": 400, "comm": "plymouthd", "starttime": 77}],
                 "junk: holder pid is a JSON array": [{"pid": [400], "comm": "plymouthd", "starttime": 77}],
                 "junk: holder starttime is a JSON object": [{"pid": 400, "comm": "x", "starttime": {"a": 1}}]}
        for label, holders in cases.items():
            r = copy.deepcopy(rt)
            r["protected_enforcement"]["rawio_holders"] = holders
            r["protected_enforcement"]["rawio_holders_total"] = 1
            r["protected_enforcement"]["hardening"]["rawio_holders"] = holders
            sid, body = S.evidence_body((tpm, v), VM, S.raw_log(VM), S.quoted_pcrs(VM), S.raw_ima(VM), runtime=r)
            code, ans = post(f"/v1/sessions/{sid}/evidence", body)
            if code == 200:
                res = ans["result"]
                pm2 = next(c for c in res["checks"] if c["id"] == "PM-2")
                print(f"--- {label}\n    HTTP {code}: signed result, verdict "
                      f"{res['verdicts']['eac_linux_v2_platform_requirements']['state']}, PM-2 {pm2['status']}")
            else:
                print(f"--- {label}\n    HTTP {code}: {json.dumps(ans)[:300]}  (no signed result)")
    finally:
        httpd.shutdown()
    return 0


if __name__ == "__main__":
    sys.exit(main())
