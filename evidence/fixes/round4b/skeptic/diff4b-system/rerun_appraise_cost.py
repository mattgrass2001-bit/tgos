"""Review diff4b-system: cost of ONE evidence body in the real Verifier.appraise() path (no network).

The DS-1 fix made the JSON pre-scan linear, but the measured kernel command line lives INSIDE the event-log base64
string, which the pre-scan sees as one string: its structure limits do not bound the command line. appraise() decodes
it and evaluate() builds the K-6 / IO-1 remediations. Round 4b replaced `_first_token(f)` / `bad_iommu` with
`kcmd.as_written(cmd, token)`, which rescans the whole parameter list per token, so a line with O(N) violations costs
O(N^2). appraise() runs while an appraisal slot is held (service.appraise, MAX_APPRAISALS=2, APPRAISAL_WAIT=60).

usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B appraise_cost.py <tree-label> N1 N2 ...
"""
import base64
import json
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
import test_bootpath_r4 as R4  # noqa: E402
import test_protocol_hardening as ph  # noqa: E402
from tgos.evidence import derive_nonce  # noqa: E402
from tgos.verifier import service  # noqa: E402

label = sys.argv[1]
print(f"# {label}: service.py appraise(); MAX_APPRAISALS={service.MAX_APPRAISALS} APPRAISAL_WAIT={service.APPRAISAL_WAIT} "
      f"MAX_BODY={service.MAX_BODY}", flush=True)
tmp = Path("/srv/tgos-lab/r4b-skeptic-system/appraise-tmp")
tpm = ph.QNTPM(tmp / "t")
v = ph.verifier_for(tpm, tmp / "state")
for n in (int(x) for x in sys.argv[2:]):
    raw = R4.with_kargs("tgos-dev-protected", " ".join(["intel_iommu=off"] * n))
    body = ph.body(tpm, "x", b"x", "tgos-dev-protected", log_bytes=raw)       # just to size the whole body
    wire = json.dumps(body).encode()
    prescan = service.json_body_problem(wire, service.EVIDENCE_LIMITS)
    sid, secret, _ = ph.session(v, tpm)
    real = ph.body(tpm, sid, derive_nonce(sid, secret), "tgos-dev-protected", log_bytes=raw)
    t0 = time.monotonic()
    result = v.appraise(sid, real)["result"]
    secs = time.monotonic() - t0
    mb2 = next(c for c in result["checks"] if c["id"] == "MB-2")["status"]
    print(f"  N={n:7,} cmdline~{16*n/1048576:5.1f} MiB  whole evidence body {len(wire)/1048576:5.1f} MiB  "
          f"pre-scan={'PASS' if prescan is None else prescan[:30]}  appraise {secs:8.2f} s  "
          f"MB-2={mb2} verdict={result['verdicts']['eac_linux_v2_platform_requirements']['state']}", flush=True)
