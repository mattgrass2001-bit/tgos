#!/usr/bin/env python3
"""Prover (round 4): PROTO-1's new global session cap (MAX_OPEN_SESSIONS) - can ONE unauthenticated client hold every
session slot and lock honest attesters out? In-process Verifier (no HTTP, no lab service); the "attacker" uses ONE
key pair whose EK certificate chains to NO trust anchor (an EK certificate is required, a valid chain is not).

Run from the repo root in tgos-lab:  PYTHONPATH=src:tests python3 evidence/fixes/round4/prover/session_cap_lockout.py
"""
import base64
import sys
import tempfile
import time
from pathlib import Path

import test_ima_seal as S
from tgos.tpm import ekcert
from tgos.verifier import service
from tgos.verifier.service import Verifier, VerifierBusy

work = Path(tempfile.mkdtemp(prefix="sesscap-"))
honest = S.SimTPM(work / "h") if (work / "h").mkdir() is None else None
attacker = S.SimTPM(work / "a") if (work / "a").mkdir() is None else None
trust = ekcert.TrustStore()
trust.add_file(honest.ca_path, "virtual", label="honest-anchor")          # only the honest TPM's CA is trusted
v = Verifier(trust, S.WK, work / "state")


def req(t):
    b = lambda x: base64.b64encode(x).decode()  # noqa: E731
    return {"ek_public": b(t.ek_public), "ak_public": b(t.ak_public), "ek_certificate": b(t.ek_cert_der)}


t0 = time.time()
n = 0
while True:
    try:
        r = v.create_session(req(attacker))
        n += 1
    except VerifierBusy as exc:
        busy = str(exc)
        break
dt = time.time() - t0
print(f"MAX_OPEN_SESSIONS={service.MAX_OPEN_SESSIONS}, SESSION_TTL={service.SESSION_TTL}s")
print(f"attacker (EK certificate chains to no trust anchor) opened {n} sessions in {dt:.2f}s "
      f"({n / dt:.0f}/s), last ek_certificate ok={r['ek_certificate']['ok']}")
try:
    v.create_session(req(honest))
    print("honest TPM: session created")
except VerifierBusy as exc:
    print(f"honest TPM (EK chains to the trusted anchor): REFUSED - {exc}")
print(f"refill rate needed to keep the table full: {service.MAX_OPEN_SESSIONS / service.SESSION_TTL:.1f} sessions/s")
sys.exit(0)
