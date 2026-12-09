"""Client side of live_mem.sh: unauthenticated POSTs of a 32 MiB JSON body to the reviewer's OWN verifier.

usage: python3 live_mem_client.py PORT VERIFIER_PID CONCURRENCY
Sends one request and reports the verifier's peak RSS (VmHWM), then CONCURRENCY requests at once and reports whether
the verifier survived. The body is a JSON array (nested empty lists), so the verifier parses it completely and only
then refuses it with 400 'request body must be a JSON object' - no session, no TPM and no valid field is needed.
"""
from __future__ import annotations

import socket
import sys
import threading
import time

PORT, PID, CONC = int(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
LIMIT = 32 * 1024 * 1024 - 64
D = 32
UNIT = b"[" * D + b"]" * D + b","
BODY = b"[" + UNIT * ((LIMIT - 4) // len(UNIT)) + b"[]]"


def status(pid: int) -> str:
    try:
        lines = open(f"/proc/{pid}/status").read().splitlines()
    except OSError:
        return "process gone"
    return " ".join(ln.replace("\t", "").replace("  ", " ") for ln in lines if ln.startswith(("VmRSS", "VmHWM")))


def post(tag: str, out: dict) -> None:
    t0 = time.monotonic()
    try:
        s = socket.create_connection(("127.0.0.1", PORT), timeout=300)
        s.sendall(f"POST /v1/sessions HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: {len(BODY)}\r\n\r\n"
                  .encode() + BODY)
        data = b""
        while chunk := s.recv(65536):
            data += chunk
        s.close()
        first = data.split(b"\r\n", 1)[0].decode(errors="replace")
        body = data.split(b"\r\n\r\n", 1)[-1][:120].decode(errors="replace")
        out[tag] = f"{first} {body} ({time.monotonic() - t0:.1f}s)"
    except OSError as exc:
        out[tag] = f"{type(exc).__name__}: {exc} ({time.monotonic() - t0:.1f}s)"


def alive() -> str:
    try:
        s = socket.create_connection(("127.0.0.1", PORT), timeout=5)
        s.sendall(b"GET /healthz HTTP/1.0\r\n\r\n")
        r = s.recv(200).split(b"\r\n", 1)[0].decode()
        s.close()
        return f"/healthz -> {r}"
    except OSError as exc:
        return f"/healthz -> {type(exc).__name__}: {exc}"


print(f"body: {len(BODY)} bytes ({len(BODY) / 2**20:.1f} MiB) JSON array of nested empty lists (depth {D})")
print(f"before        : {status(PID)} | {alive()}")
res: dict = {}
post("single", res)
print(f"1 request     : {res['single']}")
print(f"after 1       : {status(PID)} | {alive()}")
res = {}
threads = [threading.Thread(target=post, args=(f"c{i}", res)) for i in range(CONC)]
for t in threads:
    t.start()
for t in threads:
    t.join()
for k in sorted(res):
    print(f"concurrent {k:3}: {res[k]}")
time.sleep(2)
print(f"after {CONC} at once: {status(PID)} | {alive()}")
