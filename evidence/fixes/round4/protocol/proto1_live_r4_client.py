"""Round 4 (PROTO-1) live client, adapted from evidence/fixes/round3/skeptic/protocol/proto1_live_client.py: unauthenticated
bursts against MY OWN verifier unit (never tgos-verifier.service), measuring the verifier's peak RSS and its cgroup.

usage: python3 proto1_live_r4_client.py PORT VERIFIER_PID CGROUP_DIR PHASES
PHASES: comma list of
  sessions-1      one 32 MiB nested-list body to POST /v1/sessions                    (round 3: 1.5 GiB parse)
  sessions-16     16 concurrent 32 MiB nested-list bodies to POST /v1/sessions        (round 3: OOM kill at 4 GiB)
  evidence-16     16 concurrent 32 MiB nested-list bodies to 16 OPEN sessions' evidence endpoints
  shaped-16       16 concurrent ~32 MiB evidence-shaped bodies (one base64 IMA string, junk quote) to 16 open sessions
Sessions are opened with the GENUINE tgos-dev-protected EK certificate, EK and AK (public data of a lab vTPM; the
verifier trusts the lab CA, class VIRTUAL). Nobody here holds that EK's private key, so no session can be consumed.
"""
from __future__ import annotations

import base64
import json
import socket
import sys
import threading
import time
from pathlib import Path

PORT, PID, CG, PHASES = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], sys.argv[4].split(",")
VEC = Path(__file__).resolve().parents[4] / "tests" / "vectors" / "tgos-dev-protected"
MIB = 1024 * 1024
D = 32
UNIT = b"[" * D + b"]" * D + b","


def nested(size: int) -> bytes:
    return b"[" + UNIT * ((size - 4) // len(UNIT)) + b"[]]"


def first_der(raw: bytes) -> bytes:
    n = raw[1] & 0x7F
    return raw[:2 + n + int.from_bytes(raw[2:2 + n], "big")] if raw[1] & 0x80 else raw[:2 + raw[1]]


def kb(field: str) -> int | None:
    try:
        for ln in open(f"/proc/{PID}/status"):
            if ln.startswith(field + ":"):
                return int(ln.split()[1])
    except OSError:
        return None
    return None


def cg_peak() -> str:
    try:
        return f"{int(open(f'{CG}/memory.peak').read()) // MIB} MiB"
    except OSError:
        return "n/a"


def cg_events() -> str:
    try:
        return " ".join(open(f"{CG}/memory.events").read().split())
    except OSError:
        return "n/a"


def request(method: str, path: str, body: bytes = b"", timeout: float = 600) -> tuple[str, bytes]:
    s = socket.create_connection(("127.0.0.1", PORT), timeout=timeout)
    try:
        s.sendall(f"{method} {path} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                  f"Content-Length: {len(body)}\r\nConnection: close\r\n\r\n".encode() + body)
        data = b""
        while chunk := s.recv(65536):
            data += chunk
    finally:
        s.close()
    head, _, rest = data.partition(b"\r\n\r\n")
    return head.split(b"\r\n", 1)[0].decode(errors="replace"), rest


def open_session() -> str:
    b64 = lambda p: base64.b64encode(p).decode()  # noqa: E731
    req = {"ek_public": b64((VEC / "ek.pub").read_bytes()), "ak_public": b64((VEC / "ak.pub").read_bytes()),
           "ek_certificate": b64(first_der((VEC / "ek-rsa-cert.der").read_bytes()))}
    status, body = request("POST", "/v1/sessions", json.dumps(req).encode(), timeout=30)
    doc = json.loads(body)
    assert status.endswith("200 OK") and doc["ek_certificate"]["ok"], (status, doc)
    return doc["session_id"]


def shaped(sid: str, size: int) -> bytes:
    head = {"format": "tgos-evidence/1", "session_id": sid, "ek_public": "AAAA", "ak_public": "AAAA",
            "quote": {"message": "AAAA", "signature": "AAAA", "pcrs": {}}, "event_log": "", "runtime": {}, "agent": {}}
    prefix = json.dumps(head)[:-1].encode() + b', "ima_log": "'
    return prefix + b"A" * ((size - len(prefix) - 2) // 4 * 4) + b'"}'


def healthz() -> str:
    t0 = time.monotonic()
    try:
        status, _ = request("GET", "/healthz", timeout=3)
        return f"{status.split(' ', 1)[-1]} {time.monotonic() - t0:.1f}s"
    except OSError as exc:
        return f"{type(exc).__name__} {time.monotonic() - t0:.1f}s"


def burst(name: str, jobs: list[tuple[str, bytes]]) -> None:
    base = kb("VmRSS")
    try:
        open(f"/proc/{PID}/clear_refs", "w").write("5")          # reset VmHWM
    except OSError:
        pass
    res: dict = {}
    probes: list[str] = []
    stop = threading.Event()
    peak = [0]

    def sampler():
        while not stop.is_set():
            v = kb("VmRSS")
            if v is None:
                return
            peak[0] = max(peak[0], v)
            time.sleep(0.05)

    def prober():
        while not stop.wait(1.0):
            probes.append(healthz())

    def one(i: int, path: str, body: bytes):
        t0 = time.monotonic()
        try:
            status, rest = request("POST", path, body)
            err = json.loads(rest or b"{}").get("error", "")[:60]
            res[i] = (status, err, time.monotonic() - t0)
        except OSError as exc:
            res[i] = (f"{type(exc).__name__}: {exc}", "", time.monotonic() - t0)
    side = [threading.Thread(target=sampler, daemon=True), threading.Thread(target=prober, daemon=True)]
    for t in side:
        t.start()
    ths = [threading.Thread(target=one, args=(i, p, b)) for i, (p, b) in enumerate(jobs)]
    t0 = time.monotonic()
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    wall = time.monotonic() - t0
    time.sleep(1)
    stop.set()
    hwm = kb("VmHWM")
    codes: dict[str, int] = {}
    for status, err, _ in res.values():
        key = f"{status} {err}".strip()
        codes[key] = codes.get(key, 0) + 1
    alive = "PROCESS GONE" if hwm is None else f"VmHWM {hwm // 1024} MiB"
    print(f"## {name}: {len(jobs)} request(s), {sum(len(b) for _, b in jobs) / MIB:.0f} MiB sent, wall {wall:.1f}s")
    print(f"   baseline VmRSS {(base or 0) // 1024} MiB | peak {alive} | max sampled VmRSS {peak[0] // 1024} MiB | "
          f"peak increase {((hwm or peak[0]) - (base or 0)) // 1024} MiB")
    print(f"   responses: {codes}")
    print(f"   /healthz during the burst: {'; '.join(probes[:10]) or '(burst shorter than 1 s)'}; after: {healthz()}")
    print(f"   cgroup: memory.peak {cg_peak()}; memory.events: {cg_events()}")


def main() -> None:
    print(f"# verifier pid {PID}, port {PORT}, cgroup {CG}")
    big = nested(32 * MIB - 64)
    for phase in PHASES:
        if kb("VmRSS") is None:
            print(f"## {phase}: skipped, the verifier process is gone")
            continue
        if phase == "sessions-1":
            burst(phase, [("/v1/sessions", big)])
        elif phase == "sessions-16":
            burst(phase, [("/v1/sessions", big)] * 16)
        elif phase == "evidence-16":
            sids = [open_session() for _ in range(16)]
            burst(phase, [(f"/v1/sessions/{s}/evidence", big) for s in sids])
        elif phase == "shaped-16":
            sids = [open_session() for _ in range(16)]
            burst(phase, [(f"/v1/sessions/{s}/evidence", shaped(s, 32 * MIB - 64)) for s in sids])


if __name__ == "__main__":
    main()
