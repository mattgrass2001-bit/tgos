"""Client of psess_memory.sh (adapted from evidence/fixes/round4/protocol/proto1_live_r4_client.py: same evidence-shaped body,
same sampling; new: several client addresses, and all connections share one 32 MiB filler, so that the client itself stays
small). usage: psess_memory_client.py PORT VERIFIER_PID CGROUP_DIR TREE
Sessions are opened with the genuine tgos-dev-protected vTPM's PUBLIC EK/AK/certificate (VIRTUAL); nobody here holds that
EK's private key, so no session can be consumed."""
from __future__ import annotations

import base64
import json
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

PORT, PID, CG, VEC = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], Path(sys.argv[4]) / "tests/vectors/tgos-dev-protected"
MIB = 1024 * 1024


def first_der(raw: bytes) -> bytes:
    n = raw[1] & 0x7F
    return raw[:2 + n + int.from_bytes(raw[2:2 + n], "big")] if raw[1] & 0x80 else raw[:2 + raw[1]]


def kb(field: str) -> int:
    try:
        return next((int(ln.split()[1]) for ln in open(f"/proc/{PID}/status") if ln.startswith(field + ":")), 0)
    except OSError:
        return 0                                              # the process is gone


def cgroup(name: str) -> str:
    try:
        return " ".join(Path(CG, name).read_text().split())
    except OSError:
        return "n/a (unit stopped)"


def request(path: str, parts: list[bytes], source: str, timeout: float = 200) -> tuple[str, bytes]:
    s = socket.create_connection(("127.0.0.1", PORT), timeout=timeout, source_address=(source, 0))
    data = b""
    try:
        s.sendall(f"POST {path} HTTP/1.1\r\nHost: x\r\nContent-Length: {sum(map(len, parts))}\r\n"
                  "Connection: close\r\n\r\n".encode())
        for part in parts:
            s.sendall(part)
        while chunk := s.recv(65536):
            data += chunk
    except OSError as exc:
        if not data:
            return f"{type(exc).__name__}", b""
    finally:
        s.close()
    head, _, rest = data.partition(b"\r\n\r\n")
    return head.split(b"\r\n", 1)[0].decode(errors="replace"), rest


b64 = lambda p: base64.b64encode(p).decode()  # noqa: E731
REQ = json.dumps({"ek_public": b64((VEC / "ek.pub").read_bytes()), "ak_public": b64((VEC / "ak.pub").read_bytes()),
                  "ek_certificate": b64(first_der((VEC / "ek-rsa-cert.der").read_bytes()))}).encode()


SIDS: dict[str, list[str]] = {}


def open_session(source: str, n: int) -> str:
    """The n-th session of this address: opened once and reused by the later rounds (junk evidence leaves it open)."""
    have = SIDS.setdefault(source, [])
    while len(have) <= n:
        status, body = request("/v1/sessions", [REQ], source)
        assert status.endswith("200 OK"), (status, body)
        have.append(json.loads(body)["session_id"])
    return have[n]


FILL = b"A" * (32 * MIB - 4096)


def shaped(sid: str) -> list[bytes]:
    """Evidence-shaped JSON of just under 32 MiB: junk quote, one base64 string as the IMA list (FILL, shared)."""
    head = {"format": "tgos-evidence/1", "session_id": sid, "ek_public": "AAAA", "ak_public": "AAAA",
            "quote": {"message": "AAAA", "signature": "AAAA", "pcrs": {}}, "event_log": "", "runtime": {}, "agent": {}}
    return [json.dumps(head)[:-1].encode() + b', "ima_log": "', FILL, b'"}']


def burst(name: str, sources: list[str]) -> None:
    sids = [open_session(s, sources[:i].count(s)) for i, s in enumerate(sources)]
    out, peak, threads, stop = {}, [0], [0], threading.Event()

    def sampler():
        while not stop.is_set():
            peak[0] = max(peak[0], kb("VmRSS"))
            threads[0] = max(threads[0], kb("Threads"))
            time.sleep(0.02)

    def one(i: int):
        status, rest = request(f"/v1/sessions/{sids[i]}/evidence", shaped(sids[i]), sources[i])
        out[i] = f"{status} {json.loads(rest or b'{}').get('error', '')[:70]}".strip()

    sam = threading.Thread(target=sampler, daemon=True)
    sam.start()
    ts = [threading.Thread(target=one, args=(i,)) for i in range(len(sources))]
    t0 = time.monotonic()
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    wall = time.monotonic() - t0
    stop.set()
    codes: dict[str, int] = {}
    for v in out.values():
        codes[v] = codes.get(v, 0) + 1
    print(f"## {name}: {len(sources)} connections of 32 MiB from {len(set(sources))} addresses, wall {wall:.1f} s; peak RSS "
          f"{peak[0] // 1024} MiB, most threads {threads[0]}; cgroup memory.peak {cgroup('memory.peak')} bytes, {cgroup('memory.events')}")
    for k, n in sorted(codes.items()):
        print(f"   {n:3} x {k}")


own = [a.split()[3].split("/")[0] for a in subprocess.run(["ip", "-4", "-o", "addr"], capture_output=True, text=True,
                                                          check=True).stdout.splitlines()]
clients = [a for a in own if not a.startswith("127.")][:3] + ["127.0.0.1"]
assert len(clients) >= 3, f"need at least two non-loopback addresses, have {clients}"
print(f"# client addresses: {clients}")
burst("shaped-16", [clients[i % 2] for i in range(16)])
for n in range(1, 7):                                         # the same clients again and again: does memory add up?
    if not Path(f"/proc/{PID}").exists():
        print(f"## shaped-64, round {n}: the verifier process is gone")
        break
    burst(f"shaped-64, round {n}", [clients[i % len(clients)] for i in range(64)])
time.sleep(2)
if Path(f"/proc/{PID}").exists():
    print(f"## idle again, 2 s after the last answer: RSS {kb('VmRSS') // 1024} MiB")
