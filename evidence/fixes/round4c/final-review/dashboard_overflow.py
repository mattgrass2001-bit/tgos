#!/usr/bin/env python3
"""Final review: a correctly signed result (pinned key) with a 400-digit issued_at, through the dashboard model."""
import base64, sys, traceback
from pathlib import Path
R = Path(__file__).resolve().parents[4]; sys.path[:0] = [str(R / "src"), str(R / "tests")]
import test_dashboard_model as T
name = next(p.stem[7:] for p in sorted(T.FIX.glob("status-*.json")) if T.status(p.stem[7:]).get("last_attestation"))
for issued, expires in ((1796299940, 1796300540), (10 ** 17, 10 ** 17 + 640), (10 ** 400, 10 ** 400 + 1)):
    st = T.with_lifetime(T.status(name)); s = st["last_attestation"]; s["result"].update(issued_at=issued, expires_at=expires)
    s["signature"] = base64.b64encode(T.TEST_KEY.sign(T.canonical(s["result"]))).decode()
    try:
        a = T.make(st, cfg=T.pinned_test_key()).attestation
        print(str(issued)[:20], "->", a.lifetime, "|", a.lifetime_text[:80])
    except Exception: print(str(issued)[:20] + "...", "-> CRASH", "".join(traceback.format_exc().splitlines(True)[-4:]))
