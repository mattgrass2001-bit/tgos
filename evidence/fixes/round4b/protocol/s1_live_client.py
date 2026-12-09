"""diff-system S1 live client: does one crafted request stall the WHOLE verifier (every thread)?

usage: python3 s1_live_client.py PORT PHASES      PHASES: comma list of session1, session4, evidence256k
  session1     ONE crafted 1 MiB POST /v1/sessions (no session, no TPM needed)
  session4     FOUR concurrent crafted 1 MiB POST /v1/sessions
  evidence256k one crafted 256 KiB evidence body to a session opened with the GENUINE tgos-dev-protected public EK, AK
               and EK certificate (public data of a lab vTPM; nobody here holds the EK key, so nothing is appraised)
While a phase runs, a second thread polls GET /healthz and an honest client opens a session with the genuine vector's
public data; their latencies show whether other requests are served. Only ever talks to 127.0.0.1:PORT (my own verifier).
"""
from __future__ import annotations

import base64
import json
import socket
import sys
import threading
import time
from pathlib import Path

PORT, PHASES = int(sys.argv[1]), sys.argv[2].split(",")
VEC = Path(__file__).resolve().parents[4] / "tests" / "vectors" / "tgos-dev-protected"   # round 4b: moved one level up
BS, QT = b"\\", b'"'


def crafted(n_escapes: int, size: int, pairs: int) -> bytes:
    head = QT + (BS + QT) * n_escapes
    tail = b"[]" * pairs
    return head + b"a" * (size - len(head) - len(tail)) + tail


def request(method: str, path: str, body: bytes = b"", timeout: float = 900) -> tuple[str, bytes, float]:
    t = time.monotonic()
    s = socket.create_connection(("127.0.0.1", PORT), timeout=timeout)
    try:
        s.sendall(f"{method} {path} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                  f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
        data = b""
        while chunk := s.recv(65536):
            data += chunk
    except OSError as exc:
        return f"{type(exc).__name__}: {exc}", b"", time.monotonic() - t
    finally:
        s.close()
    head, _, rest = data.partition(b"\r\n\r\n")
    return head.split(b"\r\n", 1)[0].decode(errors="replace"), rest, time.monotonic() - t


def first_der(raw: bytes) -> bytes:
    n = raw[1] & 0x7F
    return raw[:2 + n + int.from_bytes(raw[2:2 + n], "big")] if raw[1] & 0x80 else raw[:2 + raw[1]]


def genuine_session_body() -> bytes:
    b64 = lambda p: base64.b64encode(p).decode()  # noqa: E731
    return json.dumps({"ek_public": b64((VEC / "ek.pub").read_bytes()), "ak_public": b64((VEC / "ak.pub").read_bytes()),
                       "ek_certificate": b64(first_der((VEC / "ek-rsa-cert.der").read_bytes()))}).encode()


def open_session() -> str:
    line, body, _ = request("POST", "/v1/sessions", genuine_session_body())
    if " 200 " not in line:
        raise SystemExit(f"could not open a session: {line} {body[:200]!r}")
    return json.loads(body)["session_id"]


def watch(stop: threading.Event, out: list) -> None:
    """/healthz every 0.5 s and an honest session request every 2 s, each with its own latency."""
    n = 0
    while not stop.is_set():
        line, _, dt = request("GET", "/healthz", timeout=900)
        out.append(("healthz", round(dt, 2), line))
        if n % 4 == 0:
            line, _, dt = request("POST", "/v1/sessions", genuine_session_body(), timeout=900)
            out.append(("honest-session", round(dt, 2), line))
        n += 1
        stop.wait(0.5)


def phase(name: str, attackers: list[tuple[str, bytes]]) -> None:
    print(f"\n## {name}: {len(attackers)} crafted request(s) of {', '.join(str(len(b)) for _, b in attackers)} bytes")
    base = [request("GET", "/healthz")[2] for _ in range(3)]
    print(f"   baseline /healthz latency: {', '.join(f'{x:.3f}s' for x in base)}")
    results: list = []
    lock = threading.Lock()

    def attack(path: str, body: bytes) -> None:
        line, rbody, dt = request("POST", path, body)
        with lock:
            results.append((round(dt, 2), line, rbody[:160].decode(errors="replace")))

    stop, seen = threading.Event(), []
    t0 = time.monotonic()
    ts = [threading.Thread(target=attack, args=a) for a in attackers]
    for t in ts:
        t.start()
    time.sleep(0.3)
    w = threading.Thread(target=watch, args=(stop, seen))
    w.start()
    for t in ts:
        t.join()
    stop.set()
    w.join()
    print(f"   crafted request(s) answered after (s, status, body): {sorted(results)}")
    print(f"   wall time of the phase: {time.monotonic() - t0:.1f} s")
    worst = max((x for x in seen if x[0] == "healthz"), key=lambda x: x[1], default=None)
    worst_s = max((x for x in seen if x[0] == "honest-session"), key=lambda x: x[1], default=None)
    print(f"   during the phase: {len(seen)} probe(s); slowest /healthz {worst}; slowest honest session {worst_s}")
    print(f"   all probes: {seen[:12]}{' ...' if len(seen) > 12 else ''}")
    after = request("GET", "/healthz")
    print(f"   after: /healthz {after[0]} in {after[2]:.3f}s")


for ph in PHASES:
    if ph == "session1":
        phase(ph, [("/v1/sessions", crafted(1024, 1024 * 1024, 9))])
    elif ph == "session4":
        phase(ph, [("/v1/sessions", crafted(1024, 1024 * 1024, 9)) for _ in range(4)])
    elif ph == "evidence256k":
        sid = open_session()
        print(f"\n# opened session {sid[:8]}... with the genuine vector's public EK/AK/certificate")
        phase(ph, [(f"/v1/sessions/{sid}/evidence", crafted(65536, 256 * 1024, 33))])
    else:
        raise SystemExit(f"unknown phase {ph}")
