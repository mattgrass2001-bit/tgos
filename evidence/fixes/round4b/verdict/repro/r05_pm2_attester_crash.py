"""R05 (robustness): attester-supplied PM-2 facts can crash the appraisal (TypeError) instead of yielding FAIL/UNKNOWN.

checks.pm2_findings(): when the attester reports at least one live holder, it builds
  recorded = {(h.get("pid"), h.get("starttime")) for h in hardening["rawio_holders"] ...}
and tests (h.get("pid"), h.get("starttime")) in recorded. A JSON list as "pid" is unhashable -> TypeError. The real
Verifier's appraise() raises; the HTTP handler answers 400 "unhashable type: 'list'" and the session is already consumed.
No verdict is produced (nothing passes), but attester data is supposed to be judged, never to crash evaluate()
(cf. service.runtime_cmdline_check: "attester-supplied text must never crash the appraisal").
"""
from __future__ import annotations

import dv_common as D
from dv_common import P, R

h = D.make_harness()
for tag, hard_holders, live in (
        ("unhashable pid in the hardening file's rawio_holders", [{"pid": [467], "comm": "plymouthd"}],
         [{"pid": 467, "comm": "plymouthd", "sets": ["CapBnd"]}]),
        ("unhashable pid in the live holder list", [{"pid": 467, "comm": "plymouthd"}],
         [{"pid": {"x": 1}, "comm": "plymouthd", "sets": ["CapBnd"]}])):
    rt = D.honest_remote_runtime("")
    rec = rt["protected_enforcement"]
    rec["hardening"] = P.hardening_file(holders=[{"pid": 467, "comm": "plymouthd"}])
    rec["hardening"]["rawio_holders"] = hard_holders
    rec["rawio_holders"], rec["rawio_holders_total"] = live, 1
    try:
        res = R.appraise_vector(h, "", runtime=rt)
        print(f"[{tag}] appraised: verdict={D.verdict_of(res)['state']} PM-2={D.S.by_id(res)['PM-2']['status']}")
    except Exception as exc:  # noqa: BLE001
        print(f"[{tag}] Verifier.appraise RAISED {type(exc).__name__}: {exc}  (HTTP: 400, session consumed, no verdict)")
