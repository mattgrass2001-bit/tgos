"""Round 4b protocol engineer, P-SESS live client: the prover's session_cap_lockout (round 4) over real HTTP, with distinct
client addresses 198.18.0.x, which psess_live.sh provides in a private network namespace. Talks only to 127.0.0.1:PORT
there (my own verifier).

usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B psess_live_client.py PORT
phases
  1 flood      ATTACKER 198.18.0.3: POST /v1/sessions as fast as possible (EK certificate that chains to NO anchor of
               the verifier) until refused, at most 1,100 tries
  2 honest     a genuine lab vTPM's public EK/AK/certificate (tgos-dev-protected) from 198.18.0.2: one session
  3 nat        6 honest attesters behind ONE address (198.18.0.4), concurrently, 3 full attestations each (session,
               ActivateCredential, quote, evidence): every one must get a signed result
  4 slots      ATTACKER 198.18.0.3 opens 40 connections that send headers and then stall; then /healthz from 198.18.0.2
  4b loopback  a local process tries 20 source addresses of 127.0.0.0/8: they count as one client
  5 residual   (only with per-address limits) what they cannot stop, shown openly: 15 more attacker addresses fill the
               session table, and 2 attacker addresses take all 16 connection slots
"""
from __future__ import annotations

import base64
import json
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import test_protocol_hardening as ph
from tgos.evidence import derive_nonce

PORT = int(sys.argv[1])
VEC = Path(ph.__file__).resolve().parent / "vectors" / "tgos-dev-protected"


def b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def request(method: str, path: str, body: bytes = b"", source: str = "198.18.0.1",
            timeout: float = 30) -> tuple[int, dict]:
    s = socket.create_connection(("127.0.0.1", PORT), timeout=timeout, source_address=(source, 0))
    try:
        s.sendall(f"{method} {path} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                  f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
        data = b""
        while chunk := s.recv(65536):
            data += chunk
    except OSError as exc:
        return -1, {"error": f"{type(exc).__name__}: {exc}"}
    finally:
        s.close()
    head, _, rest = data.partition(b"\r\n\r\n")
    try:
        return int(head.split(b" ", 2)[1]), json.loads(rest or b"{}")
    except (IndexError, ValueError):
        return -2, {"error": repr(data[:200])}


def first_der(raw: bytes) -> bytes:
    n = raw[1] & 0x7F
    return raw[:2 + n + int.from_bytes(raw[2:2 + n], "big")] if raw[1] & 0x80 else raw[:2 + raw[1]]


work = Path(tempfile.mkdtemp(prefix="psess-"))
attacker = ph.QNTPM(work / "attacker")          # its EK CA is not configured in the verifier: chains to no anchor
honest_nat = ph.QNTPM(work / "nat")
attacker_req = json.dumps({"ek_public": b64(attacker.ek_public), "ak_public": b64(attacker.ak_public),
                           "ek_certificate": b64(attacker.ek_cert_der)}).encode()
genuine_req = json.dumps({"ek_public": b64((VEC / "ek.pub").read_bytes()), "ak_public": b64((VEC / "ak.pub").read_bytes()),
                          "ek_certificate": b64(first_der((VEC / "ek-rsa-cert.der").read_bytes()))}).encode()
info = request("GET", "/v1/verifier")[1]
print(f"# verifier limits: max_open_sessions={info.get('max_open_sessions')} "
      f"max_sessions_per_client={info.get('max_sessions_per_client', 'n/a (no per-client limit)')} "
      f"max_connections={info.get('max_connections')} "
      f"max_connections_per_client={info.get('max_connections_per_client', 'n/a (no per-client limit)')}")

print("\n## 1 flood: attacker 198.18.0.3 opens sessions until refused")
t0, n_ok, refusal = time.monotonic(), 0, None
for _ in range(1100):
    code, doc = request("POST", "/v1/sessions", attacker_req, source="198.18.0.3")
    if code != 200:
        refusal = (code, doc.get("error"))
        break
    n_ok += 1
    last_ok = doc["ek_certificate"]["ok"]
dt = time.monotonic() - t0
print(f"   attacker opened {n_ok} sessions in {dt:.2f} s (ek_certificate ok={last_ok}); then: {refusal}")

print("\n## 2 honest: the genuine lab vTPM's public EK/AK/certificate from 198.18.0.2")
code, doc = request("POST", "/v1/sessions", genuine_req, source="198.18.0.2")
print(f"   honest session request: HTTP {code} {'ek_certificate ok=' + str(doc['ek_certificate']['ok']) if code == 200 else doc}")

print("\n## 3 nat: 6 honest attesters behind ONE address (198.18.0.4), 3 full attestations each, concurrently")
results: list[tuple[int, int]] = []
lock = threading.Lock()


def attest_three() -> None:
    for _ in range(3):
        code, sess = request("POST", "/v1/sessions", json.dumps({
            "ek_public": b64(honest_nat.ek_public), "ak_public": b64(honest_nat.ak_public),
            "ek_certificate": b64(honest_nat.ek_cert_der)}).encode(), source="198.18.0.4")
        if code != 200:
            with lock:
                results.append((code, -1))
            continue
        sid = sess["session_id"]
        secret = honest_nat.activate_credential(base64.b64decode(sess["credential"]))
        ev = json.dumps(ph.body(honest_nat, sid, derive_nonce(sid, secret))).encode()
        code2, res = request("POST", f"/v1/sessions/{sid}/evidence", ev, source="198.18.0.4", timeout=120)
        with lock:
            results.append((code, code2 if code2 != 200 or res.get("result", {}).get("session_id") == sid else -3))


threads = [threading.Thread(target=attest_three) for _ in range(6)]
t0 = time.monotonic()
for t in threads:
    t.start()
for t in threads:
    t.join()
ok = sum(1 for a, b in results if a == 200 and b == 200)
print(f"   {ok} of {len(results)} attestations got a signed result in {time.monotonic() - t0:.1f} s; "
      f"(session, evidence) status codes: {sorted(set(results))}")

print("\n## 4 slots: attacker 198.18.0.3 opens 40 stalled connections, then /healthz from 198.18.0.2")
held = []
for _ in range(40):
    try:
        s = socket.create_connection(("127.0.0.1", PORT), timeout=5, source_address=("198.18.0.3", 0))
        s.sendall(b"POST /v1/sessions HTTP/1.1\r\nHost: x\r\nContent-Length: 100000\r\n\r\n{")
        held.append(s)
    except OSError:
        pass
time.sleep(2.0)                                   # refused ones are answered and closed; holders keep their slot
code, doc = request("GET", "/healthz", source="198.18.0.2")
info = request("GET", "/v1/verifier", source="198.18.0.2")[0]
print(f"   attacker sockets opened: {len(held)}; honest /healthz from 198.18.0.2: HTTP {code} {doc}; GET /v1/verifier: {info}")
code3, doc3 = request("GET", "/healthz", source="198.18.0.3")
print(f"   one more connection from the attacker's address: HTTP {code3} {doc3}")
for s in held:
    s.close()

print("\n## 4b loopback: a local process opens sessions from 20 different loopback addresses (127.0.1.1-20), 64 tries each")
opened = 0
for i in range(1, 21):
    for _ in range(64):
        c, d = request("POST", "/v1/sessions", attacker_req, source=f"127.0.1.{i}")
        if c != 200:
            break
        opened += 1
print(f"   sessions opened: {opened}; last answer: HTTP {c} {d.get('error', 'ok')}")

if refusal and refusal[0] == 429:
    time.sleep(11)                                # the attacker's waiting connections (10 s) are gone
    print("\n## 5 residual: 2 attacker addresses (198.18.0.3, 198.18.0.5), 8 stalled connections each, then /healthz from 198.18.0.2")
    held = []
    for i in range(16):
        s = socket.create_connection(("127.0.0.1", PORT), timeout=5, source_address=(("198.18.0.3", "198.18.0.5")[i % 2], 0))
        s.sendall(b"GET /healthz HTTP/1.1\r\nHost: x\r\n")        # headers never finished
        held.append(s)
    time.sleep(1)
    code, doc = request("GET", "/healthz", source="198.18.0.2")
    print(f"   honest /healthz from 198.18.0.2: HTTP {code} {doc}")
    for s in held:
        s.close()
    time.sleep(1)
    print("\n## 5 residual: 15 more attacker addresses (198.18.0.10-24), 64 sessions each, then an honest request")
    total = n_ok
    for i in range(10, 25):
        for _ in range(70):
            c, d = request("POST", "/v1/sessions", attacker_req, source=f"198.18.0.{i}")
            if c != 200:
                break
            total += 1
    code, doc = request("POST", "/v1/sessions", genuine_req, source="198.18.0.2")
    print(f"   attacker sessions now: {total} from 16 addresses; honest from 198.18.0.2: HTTP {code} "
          f"{doc.get('error') if code != 200 else 'session created'}")
