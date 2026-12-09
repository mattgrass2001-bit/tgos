"""Round 4b copy (protocol engineer) of evidence/fixes/round4/protocol/genuine_vectors.py, plus the fifth vector.
Round 4, protocol engineer: the genuine vectors through the REAL verifier (HTTP handler included) on a given tree, and
the genuine dashboard captures through the dashboard model. Run once per tree (pre-round-4 snapshot vs round-4).

Genuine: event log, IMA list, quoted PCRs, MOK variables and runtime.txt of tests/vectors/<vm> (real swtpm/OVMF boots,
VIRTUAL TPM); the dashboard captures in tests/fixtures. Simulated: the TPM key handling (test_protocol_hardening.QNTPM
quotes the genuine PCR values with its own AK, exactly as test_genuine_vectors_keep_their_verdicts_* does).

usage (tgos-lab): cd <tree> && PYTHONPATH=src python3 <this file> <tree>/tests
"""
from __future__ import annotations

import json
import sys
import tempfile
import urllib.request
from pathlib import Path

sys.path.insert(0, sys.argv[1])
import test_protocol_hardening as ph  # noqa: E402
from tgos.dashboard.model import AttestationConfig, Inputs, build_model  # noqa: E402
from tgos.evidence import derive_nonce  # noqa: E402
from tgos.verifier import service  # noqa: E402

EXPECTED = {"fc45-generic": "not_met", "fc45-uki": "not_met", "tgos-dev-general": "not_met",
            "tgos-dev-protected": "met_on_virtual_tpm", "fc45-mokmanager": "not_met"}      # round 4b: + fc45-mokmanager


def main() -> None:
    work = Path(tempfile.mkdtemp(prefix="r4-vectors-"))
    tpm = ph.QNTPM(work / "t")
    v = ph.verifier_for(tpm, work / "state", qualified_signer="enforce")
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=8)
    try:
        for vm, want in EXPECTED.items():
            sid, secret, _ = ph.session(v, tpm)
            body = ph.body(tpm, sid, derive_nonce(sid, secret), vm, runtime=ph._vector_runtime(vm))
            req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/sessions/{sid}/evidence",
                                         data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                r = json.loads(resp.read())["result"]
            got = r["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
            print(f"  {vm:20} verdict {got:20} expected {want:20} {'OK' if got == want else 'MISMATCH'}  "
                  f"(quote ok {r['quote']['ok']}, seal {r['boot']['boot_seal']['state']}, trust {r['verdicts']['hardware_trust']}"
                  f", lifetime {r.get('expires_at', 0) - r.get('issued_at', 0)} s)")
    finally:
        httpd.shutdown()
        httpd.server_close()
    fix = Path(sys.argv[1]) / "fixtures"
    for f in sorted(fix.glob("status-*.json")):
        st = json.loads(f.read_text())
        key = (st.get("last_attestation") or {}).get("verifier_public_key")
        m = build_model(Inputs(status=st, status_source="file", attestation=st.get("last_attestation"),
                               config=AttestationConfig(verifier_public_key=key), now=1796300000.0))
        a = m.attestation
        print(f"  dashboard {f.name:42} local verdict {m.verdict.state:9} label {m.verdict.label!r:36} "
              f"attestation usable={a.usable} current={getattr(a, 'current', 'n/a')} lifetime={getattr(a, 'lifetime', 'n/a')!r}")


if __name__ == "__main__":
    main()
