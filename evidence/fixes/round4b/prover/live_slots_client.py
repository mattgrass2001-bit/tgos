"""Prover (round 4b): can ONE client address block the attestations of everybody else through the cost of evaluate() for a crafted
measured command line (bootpath engineer's open item: cmdline.as_written() is quadratic)?

Attacker (198.18.0.3): its own software TPM and its own CA (no trust anchor needed), two sessions, two evidence bodies whose event log
carries a kernel command line of N distinct 'mem=<i>' words, correctly measured and quoted by its own TPM. That is far below every
limit of the verifier (32 MiB body, 8 connections and 64 sessions per address). Honest attester (198.18.0.2): genuine-size evidence of
fc45-generic, sent 3 s later. Printed: status and latency of everything. The TPMs are simulated (tests/test_protocol_hardening.QNTPM);
the verifier is the real `tgos verifier` process of the tree under test.
usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B live_slots_client.py PORT N
"""
import base64
import json
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import test_bootpath_r4 as R4
import test_ima_seal as seal
import test_protocol_hardening as ph
from tgos.eventlog import tcg
from tgos.evidence import REQUIRED_BOUND_PCRS, derive_nonce

PORT, N = int(sys.argv[1]), int(sys.argv[2])
WAIT = float(sys.argv[3]) if len(sys.argv) > 3 else 150.0
b64 = lambda b: base64.b64encode(b).decode()  # noqa: E731


def request(method, path, body, source, timeout=WAIT):
    t = time.monotonic()
    data = b""
    try:
        s = socket.create_connection(("127.0.0.1", PORT), timeout=timeout, source_address=(source, 0))
        s.sendall(f"{method} {path} HTTP/1.1\r\nHost: x\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
        while chunk := s.recv(65536):
            data += chunk
        s.close()
    except OSError as exc:
        return type(exc).__name__, {"error": str(exc)}, time.monotonic() - t
    head, _, rest = data.partition(b"\r\n\r\n")
    return int(head.split(b" ", 2)[1]), json.loads(rest or b"{}"), time.monotonic() - t


def session(tpm, source):
    code, doc, _ = request("POST", "/v1/sessions", json.dumps({"ek_public": b64(tpm.ek_public), "ak_public": b64(tpm.ak_public),
                                                               "ek_certificate": b64(tpm.ek_cert_der)}).encode(), source)
    assert code == 200, (code, doc)
    return doc["session_id"], tpm.activate_credential(base64.b64decode(doc["credential"])), doc["ek_certificate"]["ok"]


work = Path(tempfile.mkdtemp(prefix="slots-"))
attacker, honest = ph.QNTPM(work / "a"), ph.QNTPM(work / "h")
log = R4.with_kargs(R4.PROT, " ".join(f"mem={i}" for i in range(N)))
pcrs = seal.quoted_pcrs(R4.PROT)
pcrs.update({p: v for p, v in tcg.parse(log).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})


def evidence(tpm, source, **kw):
    sid, secret, ok = session(tpm, source)
    return sid, json.dumps(ph.body(tpm, sid, derive_nonce(sid, secret), **kw)).encode(), ok


jobs = [evidence(attacker, "198.18.0.3", vm=R4.PROT, log_bytes=log, pcrs=pcrs) for _ in range(2)]
print(f"# attacker: {N} distinct words, event log {len(log) / 1e6:.2f} MB, evidence body {len(jobs[0][1]) / 1e6:.2f} MB, EK chain ok={jobs[0][2]}")
out, lock = [], threading.Lock()


def attack(sid, body):
    code, doc, dt = request("POST", f"/v1/sessions/{sid}/evidence", body, "198.18.0.3")
    with lock:
        out.append((code, round(dt, 1), doc.get("error", "") or doc["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"]))


threads = [threading.Thread(target=attack, args=(sid, body), daemon=True) for sid, body, _ in jobs]
for t in threads:
    t.start()
time.sleep(3)
sid, body, _ = evidence(honest, "198.18.0.2")
code, doc, dt = request("POST", f"/v1/sessions/{sid}/evidence", body, "198.18.0.2")
print(f"# honest attester at another address, 3 s after the attacker: HTTP {code} after {dt:.1f} s: "
      f"{doc.get('error') or 'signed result, verdict ' + doc['result']['verdicts']['eac_linux_v2_platform_requirements']['state']}")
code, _, dt = request("GET", "/healthz", b"", "198.18.0.2")
print(f"# /healthz from that address meanwhile: HTTP {code} after {dt:.2f} s")
for t in threads:
    t.join(timeout=WAIT)
print(f"# attacker's two requests: {out or 'still running when the client gave up'}")
