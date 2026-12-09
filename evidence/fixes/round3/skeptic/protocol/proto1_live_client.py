"""Skeptic (round 3, PROTO-1) client: unauthenticated POSTs of nested-list JSON bodies to MY OWN verifier.

usage: python3 proto1_live_client.py PORT VERIFIER_PID SIZE_MIB CONCURRENCY REPS
For each repetition: reset the verifier's VmHWM (/proc/PID/clear_refs = 5), send CONCURRENCY bodies of SIZE_MIB at
once (JSON array of [[[...]]] groups of depth 32, the reviewer's worst payload), sample VmRSS every 50 ms, probe
GET /healthz every second, and report the peak RSS increase. The question tested: does the peak grow with the number
of concurrent requests (the reviewer's 16 x 1.46 GiB extrapolation), or does the GIL serialise the C json scanner so
that only a few parsed bodies are alive at once?
"""
from __future__ import annotations

import socket
import sys
import threading
import time

PORT, PID, SIZE_MIB, CONC, REPS = (int(sys.argv[1]), int(sys.argv[2]), float(sys.argv[3]), int(sys.argv[4]),
                                   int(sys.argv[5]))
D = 32
UNIT = b"[" * D + b"]" * D + b","
LIMIT = int(SIZE_MIB * 1024 * 1024) - 64
BODY = b"[" + UNIT * ((LIMIT - 4) // len(UNIT)) + b"[]]"


def kb(field: str) -> int | None:
    try:
        for ln in open(f"/proc/{PID}/status"):
            if ln.startswith(field + ":"):
                return int(ln.split()[1])
    except OSError:
        return None
    return None


def reset_hwm() -> None:
    try:
        with open(f"/proc/{PID}/clear_refs", "w") as f:
            f.write("5")
    except OSError:
        pass


def post(tag: str, out: dict) -> None:
    t0 = time.monotonic()
    try:
        s = socket.create_connection(("127.0.0.1", PORT), timeout=600)
        s.sendall(f"POST /v1/sessions HTTP/1.0\r\nContent-Type: application/json\r\nContent-Length: {len(BODY)}\r\n\r\n"
                  .encode() + BODY)
        data = b""
        while chunk := s.recv(65536):
            data += chunk
        s.close()
        first = data.split(b"\r\n", 1)[0].decode(errors="replace")
        out[tag] = (first, time.monotonic() - t0)
    except OSError as exc:
        out[tag] = (f"{type(exc).__name__}: {exc}", time.monotonic() - t0)


def healthz(timeout: float = 3.0) -> str:
    t0 = time.monotonic()
    try:
        s = socket.create_connection(("127.0.0.1", PORT), timeout=timeout)
        s.sendall(b"GET /healthz HTTP/1.0\r\n\r\n")
        r = s.recv(200).split(b"\r\n", 1)[0].decode()
        s.close()
        return f"{r.split(' ', 1)[-1] if r else 'EMPTY'} {time.monotonic() - t0:.1f}s"
    except OSError as exc:
        return f"{type(exc).__name__} {time.monotonic() - t0:.1f}s"


def run_once(rep: int) -> None:
    base = kb("VmRSS")
    reset_hwm()
    stop = threading.Event()
    samples: list[tuple[float, int]] = []
    probes: list[str] = []
    t_start = time.monotonic()

    def sampler():
        while not stop.is_set():
            v = kb("VmRSS")
            if v is None:
                samples.append((time.monotonic() - t_start, -1))
                return
            samples.append((time.monotonic() - t_start, v))
            time.sleep(0.05)

    def prober():
        while not stop.wait(1.0):
            probes.append(f"t={time.monotonic() - t_start:.0f}s {healthz()}")

    res: dict = {}
    ths = [threading.Thread(target=post, args=(f"c{i:02d}", res)) for i in range(CONC)]
    side = [threading.Thread(target=sampler, daemon=True)] + ([threading.Thread(target=prober, daemon=True)]
                                                              if CONC > 1 else [])
    for t in side:
        t.start()
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    time.sleep(1.0)
    stop.set()
    for t in side:
        t.join(timeout=5)
    hwm = kb("VmHWM")
    peak_sampled = max((v for _, v in samples), default=-1)
    codes: dict[str, int] = {}
    for first, _ in res.values():
        codes[first] = codes.get(first, 0) + 1
    durs = sorted(d for _, d in res.values())
    alive = "process gone" if hwm is None else f"VmHWM {hwm / 1024:.0f} MiB"
    print(f"  rep {rep}: baseline VmRSS {base / 1024 if base else -1:.0f} MiB | peak {alive} | "
          f"max sampled VmRSS {peak_sampled / 1024:.0f} MiB | peak increase "
          f"{((hwm if hwm is not None else peak_sampled) - (base or 0)) / 1024:.0f} MiB | wall {durs[-1]:.1f}s "
          f"(first done {durs[0]:.1f}s)")
    print(f"         responses: {codes}")
    if probes:
        print(f"         /healthz during the burst: {'; '.join(probes[:12])}{' ...' if len(probes) > 12 else ''}")
    # coarse RSS timeline (every ~2 s) to show how many parsed bodies coexist
    tl, last = [], -2.0
    for t, v in samples:
        if t - last >= 2.0:
            tl.append(f"{t:.0f}s:{v / 1024:.0f}")
            last = t
    print(f"         VmRSS MiB timeline: {' '.join(tl[:40])}")


print(f"# body {len(BODY)} bytes ({len(BODY) / 2**20:.1f} MiB), nested empty lists depth {D}; {CONC} concurrent x {REPS}")
for r in range(1, REPS + 1):
    run_once(r)
    if kb("VmRSS") is None:
        print("  verifier process is gone")
        break
    time.sleep(2)
print(f"# after: /healthz -> {healthz()}")
