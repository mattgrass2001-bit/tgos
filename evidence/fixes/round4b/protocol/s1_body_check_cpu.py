"""diff-system S1: CPU cost of the round-4 pre-parse check verifier.service.json_body_problem() (review PROTO-1 fix).

json_body_problem() runs _JSON_TOKEN = '"[^"\\\\]*(?:\\\\.[^"\\\\]*)*"|[\\[\\]{}]' over the whole body whenever the body has
more opening brackets than the endpoint's max_depth (8 for POST /v1/sessions, 32 for evidence). A string that is
never closed makes every match attempt run to the end of the body and fail; finditer then retries at the next '"',
and every ESCAPED quote inside the unterminated string is such a start. Cost ~ (escaped quotes) x (body length),
while the byte counts that guard it allow 1,024 backslashes in a 1 MiB session request and 65,536 in a 32 MiB
evidence body. sre does not release the GIL, so one request stalls every thread of the verifier.

Usage (inside tgos-lab):  PYTHONPATH=<tree>/src python3 s1_body_check_cpu.py
Pure function timing: nothing is sent anywhere.
"""
from __future__ import annotations

import hashlib
import sys
import time
from pathlib import Path

from tgos.verifier import service as svc

BS, QT, LB = b"\\", b'"', b"["

print(f"# service.py {Path(svc.__file__).resolve()} sha256 "
      f"{hashlib.sha256(Path(svc.__file__).read_bytes()).hexdigest()[:16]}; python {sys.version.split()[0]}")
print(f"# SESSION_LIMITS={svc.SESSION_LIMITS}")
print(f"# EVIDENCE_LIMITS={svc.EVIDENCE_LIMITS}")


def evil(n_escapes: int, size: int, pairs: int) -> bytes:
    """'"' + n_escapes x '\\"' + 'a' filler + pairs x '[]' (opening > max_depth, depth never above 1), total `size`."""
    head = QT + (BS + QT) * n_escapes
    tail = b"[]" * pairs
    return head + b"a" * (size - len(head) - len(tail)) + tail


def honest_like(size: int, pairs: int) -> bytes:
    """Same size and bracket count, every string terminated (what a genuine agent sends)."""
    tail = b"[]" * pairs
    return b'{"k":"' + b"a" * (size - len(tail) - 13) + b'","x":[' + tail + b"]}"


def timed(raw: bytes, limits) -> tuple[float, str | None]:
    t = time.perf_counter()
    p = svc.json_body_problem(raw, limits)
    return time.perf_counter() - t, p


def gates(raw: bytes, L) -> str:
    return (f"len {len(raw)}<={L.max_bytes} ascii={raw.isascii()} containers {raw.count(LB) + raw.count(b'{')}<="
            f"{L.max_containers} separators {raw.count(b',') + raw.count(b':')}<={L.max_items} quotes {raw.count(QT)}<="
            f"{L.max_quotes} backslashes {raw.count(BS)}<={L.max_escapes} opening {raw.count(LB)}>{L.max_depth}=max_depth")


print("\n## A. POST /v1/sessions limits (reached with no session, no TPM, no authentication)")
L = svc.SESSION_LIMITS
for size in (64 * 1024, 128 * 1024, 256 * 1024, 512 * 1024, L.max_bytes):
    raw = evil(L.max_escapes, size, L.max_depth + 1)
    dt, p = timed(raw, L)
    hdt, hp = timed(honest_like(size, L.max_depth + 1), L)
    print(f"size {size:>8} B: crafted {dt:8.3f} s -> problem={p!r} | terminated-string control {hdt:.4f} s -> {hp!r}")
print("gates passed by the 1 MiB crafted body:", gates(evil(L.max_escapes, L.max_bytes, L.max_depth + 1), L))

print("\n## B. POST /v1/sessions/<sid>/evidence limits (needs one open session; see s1_live.py)")
L = svc.EVIDENCE_LIMITS
rows = []
for size in (128 * 1024, 256 * 1024, 512 * 1024):
    raw = evil(L.max_escapes, size, L.max_depth + 1)
    dt, p = timed(raw, L)
    rows.append((size, dt))
    print(f"size {size:>8} B, {L.max_escapes} escaped quotes: crafted {dt:8.3f} s -> problem={p!r}")
(s1, t1), (s2, t2) = rows[-2], rows[-1]
per_byte = (t2 - t1) / (s2 - s1)
est = t2 + per_byte * (L.max_bytes - s2)
print(f"extrapolated (linear in size, escapes fixed) for the {L.max_bytes} B evidence limit: ~{est:,.0f} s (~{est / 3600:.1f} h)")
print("gates passed by a full-size crafted evidence body:", gates(evil(L.max_escapes, L.max_bytes, L.max_depth + 1), L))
hdt, hp = timed(honest_like(L.max_bytes, 40), L)
print(f"control: {L.max_bytes} B evidence-shaped body with terminated strings and 40 '[]': {hdt:.4f} s -> {hp!r}")
