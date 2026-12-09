"""Round 4b protocol engineer, P-SESS: how many HONEST attesters behind ONE address (a NAT) can act at the same instant?

For one N: N sessions are opened one after the other from 198.18.0.4; then N threads POST their valid, pre-built evidence at
the same instant (phase E), and N threads POST a session request at the same instant (phase S). All connections open
within a few milliseconds, which is the worst burst a NAT can produce, and no client retries. Printed: the HTTP status
counts and the slowest answer. A status other than 200 for an N that the pre-round-4b tree served is a NEW refusal of
honest clients.

The TPM is simulated (tests/test_protocol_hardening.QNTPM; its EK CA is not configured, which does not matter for
capacity); the verifier is the real server process, started per N by psess_nat_burst.sh on 127.0.0.1:PORT.
usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B psess_nat_burst.py PORT N
"""
from __future__ import annotations

import base64
import collections
import json
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import test_protocol_hardening as ph
from tgos.evidence import derive_nonce

PORT, N = int(sys.argv[1]), int(sys.argv[2])
NAT = "198.18.0.4"


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def request(method: str, path: str, body: bytes, source: str = NAT, timeout: float = 90) -> tuple[int, dict]:
    data = b""
    try:
        s = socket.create_connection(("127.0.0.1", PORT), timeout=timeout, source_address=(source, 0))
    except OSError as exc:
        return -1, {"error": f"connect: {exc}"}
    try:
        s.sendall(f"{method} {path} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                  f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
        while chunk := s.recv(65536):
            data += chunk
    except OSError as exc:
        if not data:
            return -2, {"error": f"{type(exc).__name__}: {exc}"}
    finally:
        s.close()
    head, _, rest = data.partition(b"\r\n\r\n")
    try:
        return int(head.split(b" ", 2)[1]), json.loads(rest or b"{}")
    except (IndexError, ValueError):
        return -3, {"error": repr(data[:120])}


def burst(jobs: list[tuple[str, bytes]]) -> str:
    barrier, out, lock = threading.Barrier(len(jobs)), [], threading.Lock()

    def one(path: str, body: bytes) -> None:
        barrier.wait()
        t = time.monotonic()
        code, doc = request("POST", path, body)
        with lock:
            out.append((code, time.monotonic() - t, doc.get("error", "")))

    threads = [threading.Thread(target=one, args=j) for j in jobs]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    codes = collections.Counter(c for c, _, _ in out)
    refused = len(out) - codes[200]
    errors = sorted({e[:100] for c, _, e in out if c != 200})
    return (f"{codes[200]:3} served, {refused:3} refused {dict(sorted((c, n) for c, n in codes.items() if c != 200))}; "
            f"slowest {max(d for _, d, _ in out):.2f} s" + (f"  {errors}" if errors else ""))


tpm = ph.QNTPM(Path(tempfile.mkdtemp(prefix="burst-")))
req = json.dumps({"ek_public": b64(tpm.ek_public), "ak_public": b64(tpm.ak_public),
                  "ek_certificate": b64(tpm.ek_cert_der)}).encode()
bodies = []
for i in range(N):
    code, sess = request("POST", "/v1/sessions", req)
    if code != 200:
        print(f"   N={N:3}: session {i + 1} refused: {code} {sess.get('error')}")
        break
    sid = sess["session_id"]
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    bodies.append((f"/v1/sessions/{sid}/evidence", json.dumps(ph.body(tpm, sid, derive_nonce(sid, secret))).encode()))
print(f"   N={N:3} E evidence ({len(bodies[0][1]) // 1024} KiB): {burst(bodies)}", flush=True)
print(f"   N={N:3} S session requests: {burst([('/v1/sessions', req)] * N)}", flush=True)
