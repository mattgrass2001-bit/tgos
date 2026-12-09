#!/usr/bin/env python3
"""Prover (round 4): PROTO-1's new global session cap (MAX_OPEN_SESSIONS) - can ONE unauthenticated client hold every
session slot and lock honest attesters out? In-process Verifier (no HTTP, no lab service); the "attacker" uses ONE
key pair whose EK certificate chains to NO trust anchor (an EK certificate is required, a valid chain is not).

Run from the repo root in tgos-lab:  PYTHONPATH=src:tests python3 evidence/fixes/round4/prover/session_cap_lockout.py

ROUND 4b (protocol engineer) - minimal adaptation, copied to evidence/fixes/round4b/protocol/: the HTTP front end now
passes each request's client address to create_session(req, client=...). This copy does the same - the attacker as
203.0.113.7, the honest TPM as 198.51.100.9 - when the tree supports it, and calls create_session(req) as before on an
older tree (the mode is printed). Everything else is unchanged.
"""
import base64
import inspect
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
PER_CLIENT = "client" in inspect.signature(v.create_session).parameters
print(f"# mode: {'client addresses passed (attacker 203.0.113.7, honest 198.51.100.9)' if PER_CLIENT else 'no client parameter in this tree (pre-r4b): create_session(req)'}")


def create(req_, client):
    return v.create_session(req_, client=client) if PER_CLIENT else v.create_session(req_)


def req(t):
    b = lambda x: base64.b64encode(x).decode()  # noqa: E731
    return {"ek_public": b(t.ek_public), "ak_public": b(t.ak_public), "ek_certificate": b(t.ek_cert_der)}


t0 = time.time()
n = 0
while True:
    try:
        r = create(req(attacker), "203.0.113.7")
        n += 1
    except VerifierBusy as exc:
        busy = f"{type(exc).__name__}: {exc}"
        break
dt = time.time() - t0
print(f"MAX_OPEN_SESSIONS={service.MAX_OPEN_SESSIONS}, SESSION_TTL={service.SESSION_TTL}s"
      + (f", MAX_SESSIONS_PER_CLIENT={service.MAX_SESSIONS_PER_CLIENT}" if PER_CLIENT else ""))
print(f"attacker (EK certificate chains to no trust anchor) opened {n} sessions in {dt:.2f}s "
      f"({n / dt:.0f}/s), last ek_certificate ok={r['ek_certificate']['ok']}; then refused: {busy}")
try:
    create(req(honest), "198.51.100.9")
    print("honest TPM: session created")
except VerifierBusy as exc:
    print(f"honest TPM (EK chains to the trusted anchor): REFUSED - {exc}")
print(f"refill rate needed to keep the table full: {service.MAX_OPEN_SESSIONS / service.SESSION_TTL:.1f} sessions/s")
sys.exit(0)
