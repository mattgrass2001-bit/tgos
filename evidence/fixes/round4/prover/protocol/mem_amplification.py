"""Review (protocol lens, round 3): memory cost of the verifier's request parsing.

service.Handler.do_POST reads up to MAX_BODY (32 MiB) and runs json.loads(raw) BEFORE it routes the request or checks
anything (no session, no TPM, any path). This script measures, in a fresh child process per payload, how much memory
that single json.loads call takes for bodies an unauthenticated client can send, and compares it with the body size.

usage: PYTHONPATH=<repo>/src python3 mem_amplification.py
"""
from __future__ import annotations

import json
import os
import resource
import subprocess
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "..", "..", "..", "src"))
from tgos.verifier import service  # noqa: E402

LIMIT = service.MAX_BODY - 64          # just under the 413 threshold


def payload(kind: str) -> bytes:
    """JSON documents of ~LIMIT bytes."""
    if kind == "ints":                  # baseline: small ints are cached objects (only list slots cost memory)
        unit, head, tail = b"0,", b"[", b"0]"
    elif kind == "empty-lists":         # one new list object per 3 input bytes
        unit, head, tail = b"[],", b"[", b"[]]"
    elif kind == "empty-dicts":         # one new dict object per 3 input bytes
        unit, head, tail = b"{},", b"[", b"{}]"
    elif kind == "nested-lists":        # [[[[...]]]] groups of depth 32: ~2 input bytes per list object
        d = 32
        unit, head, tail = b"[" * d + b"]" * d + b",", b"[", b"[]]"
    else:
        raise ValueError(kind)
    n = (LIMIT - len(head) - len(tail)) // len(unit)
    return head + unit * n + tail


CHILD = r"""
import json, resource, sys
raw = sys.stdin.buffer.read()
before = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
obj = json.loads(raw)            # exactly what Handler.do_POST does with the request body
after = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
print(before, after, type(obj).__name__)
"""


def main() -> None:
    print(f"# service.MAX_BODY = {service.MAX_BODY} bytes, MAX_CONNECTIONS = {service.MAX_CONNECTIONS}; "
          f"python {sys.version.split()[0]}")
    print("# kind           body_MiB  peak_RSS_increase_MiB  amplification  (one json.loads, fresh child process)")
    rows = {}
    for kind in ("ints", "empty-lists", "empty-dicts", "nested-lists"):
        body = payload(kind)
        assert len(body) <= service.MAX_BODY
        p = subprocess.run([sys.executable, "-c", CHILD], input=body, capture_output=True, timeout=600)
        if p.returncode:
            print(f"  {kind:14} child failed rc={p.returncode}: {p.stderr.decode()[-300:]}")
            continue
        before, after, typ = p.stdout.decode().split()
        inc = (int(after) - int(before)) / 1024            # ru_maxrss is KiB on Linux
        rows[kind] = inc
        print(f"  {kind:14} {len(body) / 2**20:8.1f}  {inc:21.0f}  {inc / (len(body) / 2**20):12.1f}x  ({typ})")
    worst = max(rows, key=rows.get)
    print(f"# worst payload: {worst}: ~{rows[worst]:.0f} MiB per request; the handler admits "
          f"{service.MAX_CONNECTIONS} concurrent requests -> ~{rows[worst] * service.MAX_CONNECTIONS / 1024:.1f} GiB "
          "that one unauthenticated client can make the verifier allocate at once")


if __name__ == "__main__":
    main()
