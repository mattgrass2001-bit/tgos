"""[Round 4 copy of evidence/fixes/round3/skeptic/falsefail/sk_ff2_session_status.py, adapted minimally: REPO path (one level up) and port 8093.]
Skeptic (falsefail FF3-2): what the REAL verifier HTTP endpoint answers when a TPM's ek_chain (agent.read_ek_chain,
NV 0x01C00100-0x01C001FF) contains Intel's hash-pinned 'OnDie CA CSME Intermediate CA'.

Server: tgos.verifier.service.make_handler + VerifierHTTPServer, in-process on 127.0.0.1:8091 (skeptic port), trust store
built exactly as `tgos verifier --trust-physical-dir data/tpm-roots/physical --physical-intermediates-dir
data/tpm-roots/intermediates` builds it (cli.py), plus a throwaway test EK anchor (class virtual) for the simulated TPM.
The simulated TPM's own EK certificate chains to that test anchor; only the ek_chain list differs between requests.
Run inside tgos-lab:  cd <repo> && PYTHONPATH=src python3 evidence/fixes/round3/skeptic/falsefail/sk_ff2_session_status.py
"""
from __future__ import annotations

import base64
import http.client
import json
import os
import sys
import tempfile
import threading
from pathlib import Path

REPO = Path(os.environ.get("TGOS_TREE") or Path(__file__).resolve().parents[4])   # round 4: tree to test (default: this repo)
sys.path.insert(0, str(REPO / "src"))
sys.path.append(str(REPO / "tests"))
import test_ima_seal as S  # noqa: E402
from tgos.policy.wellknown import WellKnownKeys  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier, VerifierHTTPServer, make_handler  # noqa: E402

PORT = int(os.environ.get("TGOS_PORT", "8094"))   # round 4: a free port of the 8091-8095 range (8091/8093 may be in use)
I = REPO / "data/tpm-roots/intermediates/intel"


def post(body: dict) -> tuple[int, dict]:
    c = http.client.HTTPConnection("127.0.0.1", PORT, timeout=30)
    data = json.dumps(body).encode()
    c.request("POST", "/v1/sessions", body=data, headers={"Content-Type": "application/json"})
    r = c.getresponse()
    out = r.status, json.loads(r.read() or b"{}")
    c.close()
    return out


def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="sk-ff2-"))
    tpm = S.SimTPM(work)
    store = ekcert.TrustStore()
    store.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    store.add_dir(REPO / "data/tpm-roots/physical", "physical")
    skipped = store.add_dir(REPO / "data/tpm-roots/intermediates", "physical", as_intermediate=True)
    print(f"store: {len(store.anchors)} anchors, {len(store.intermediates)} intermediates, {len(skipped)} skipped")
    v = Verifier(store, WellKnownKeys.load(), work / "state")
    httpd = VerifierHTTPServer(("127.0.0.1", PORT), make_handler(v), max_threads=8)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        b64 = lambda d: base64.b64encode(d).decode()  # noqa: E731
        base = {"ek_public": b64(tpm.ek_public), "ak_public": b64(tpm.ak_public), "ek_certificate": b64(tpm.ek_cert_der)}
        cases = {
            "control: ek_chain empty": [],
            "ek_chain = [P_TGL 00002004 issuing CA] (parses strictly)": [(I / "TGL_PROD_00002004_OnDie_CA.cer").read_bytes()],
            "ek_chain = [OnDie CA CSME Intermediate CA] (hash-pinned genuine Intel cert)": [(I / "OnDie_CA_CSME_Intermediate.cer").read_bytes()],
        }
        for label, chain in cases.items():
            code, resp = post(dict(base, ek_chain=[b64(c) for c in chain]))
            short = {k: resp[k] for k in ("error",) if k in resp}
            if "ek_certificate" in resp:
                short["ek_certificate.ok"] = resp["ek_certificate"].get("ok")
            print(f"--- {label}\n    HTTP {code} {json.dumps(short)[:260]}")
    finally:
        httpd.shutdown()
        httpd.server_close()


if __name__ == "__main__":
    main()
