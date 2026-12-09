#!/usr/bin/env python3
"""Minimal TCP bulk-throughput tool (stdlib only), so the bench needs no extra package on either end.

  netperf.py server [--bind 127.0.0.1] [--port 5201] [--once]
  netperf.py client --host H --port P --mode send|recv [--seconds 10]

The client prints one JSON object: {"mode", "bytes", "seconds", "mbit_per_s"}. In 'send' mode the byte count is the
one the server acknowledged (data actually delivered), in 'recv' mode the bytes the client read.
In the lab the server runs in the tgos-lab distro and the guest reaches it at 10.0.2.2 (QEMU user networking), so
every byte crosses the guest's virtio-net device and therefore its (emulated) IOMMU when DMA remapping is on.
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import threading
import time

CHUNK = 1 << 20
HDR = 32


def serve_conn(c: socket.socket) -> None:
    try:
        hdr = b""
        while len(hdr) < HDR:
            b = c.recv(HDR - len(hdr))
            if not b:
                return
            hdr += b
        mode, secs = hdr.decode().split()[:2]
        secs = float(secs)
        if mode == "send":           # client sends, we sink
            n = 0
            while True:
                b = c.recv(CHUNK)
                if not b:
                    break
                n += len(b)
            c.sendall(f"OK {n}\n".encode())
        elif mode == "recv":         # we source for `secs`
            buf = b"\x5a" * CHUNK
            end = time.monotonic() + secs
            while time.monotonic() < end:
                c.sendall(buf)
    except OSError:
        pass
    finally:
        c.close()


def server(bind: str, port: int, once: bool) -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind((bind, port))
    s.listen(8)
    print(f"netperf server on {bind}:{port}", file=sys.stderr, flush=True)
    while True:
        c, _ = s.accept()
        t = threading.Thread(target=serve_conn, args=(c,), daemon=True)
        t.start()
        if once:
            t.join()
            return 0


def client(host: str, port: int, mode: str, secs: float) -> int:
    c = socket.create_connection((host, port), timeout=secs + 30)
    c.sendall(f"{mode} {secs}".ljust(HDR).encode())
    t0 = time.monotonic()
    n = 0
    if mode == "send":
        buf = b"\xa5" * CHUNK
        end = t0 + secs
        while time.monotonic() < end:
            c.sendall(buf)
        c.shutdown(socket.SHUT_WR)
        ack = b""
        while not ack.endswith(b"\n"):
            b = c.recv(64)
            if not b:
                break
            ack += b
        n = int(ack.split()[1]) if ack.startswith(b"OK") else 0
    else:
        while True:
            b = c.recv(CHUNK)
            if not b:
                break
            n += len(b)
    dt = time.monotonic() - t0
    c.close()
    print(json.dumps({"mode": mode, "bytes": n, "seconds": round(dt, 3),
                      "mbit_per_s": round(n * 8 / dt / 1e6, 1) if dt > 0 and n else None}))
    return 0 if n else 1


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("server")
    s.add_argument("--bind", default="127.0.0.1")
    s.add_argument("--port", type=int, default=5201)
    s.add_argument("--once", action="store_true")
    c = sub.add_parser("client")
    c.add_argument("--host", required=True)
    c.add_argument("--port", type=int, default=5201)
    c.add_argument("--mode", choices=["send", "recv"], required=True)
    c.add_argument("--seconds", type=float, default=10)
    a = ap.parse_args()
    if a.cmd == "server":
        return server(a.bind, a.port, a.once)
    return client(a.host, a.port, a.mode, a.seconds)


if __name__ == "__main__":
    sys.exit(main())
