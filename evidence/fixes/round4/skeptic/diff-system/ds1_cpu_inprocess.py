"""Skeptic (diff-system) DS-1, in-process: does verifier.service.json_body_problem() (the round-4 PROTO-1 pre-scan)
spend O(escaped quotes x body length) CPU on a body that passes every byte gate, and is the GIL held all that time?

Independent re-derivation (own body builder, own GIL probe), plus:
  - the pre-round-4 cost of the same body (the snapshot's do_POST ran json.loads(raw) directly, service.py:569);
  - the cost for GENUINE evidence (tests/vectors) and a large synthetic physical machine (no regression for honest use);
  - a candidate one-line fix (string token also matches an UNTERMINATED string up to the end of the body), timed on the
    same bodies and checked differentially against the current regex.

usage (tgos-lab):  PYTHONPATH=/srv/tgos-lab/repo/src python3 ds1_cpu_inprocess.py
Pure function timing in this process; nothing is sent anywhere. Writes no bytecode.
"""
from __future__ import annotations

import sys

sys.dont_write_bytecode = True

import hashlib  # noqa: E402
import json  # noqa: E402
import random  # noqa: E402
import re  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
from pathlib import Path  # noqa: E402

REPO = Path("/srv/tgos-lab/repo")
sys.path.append(str(REPO / "tests"))
from tgos.verifier import service as svc  # noqa: E402

BS, QT = b"\\", b'"'
ORIGINAL = svc._JSON_TOKEN
CANDIDATE = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*(?:"|\\?\Z)|[\[\]{}]', re.DOTALL)

src = Path(svc.__file__).resolve()
print(f"# {src} sha256 {hashlib.sha256(src.read_bytes()).hexdigest()[:16]}; python {sys.version.split()[0]}")
print(f"# _JSON_TOKEN = {ORIGINAL.pattern!r}")
print(f"# SESSION_LIMITS  = {svc.SESSION_LIMITS}")
print(f"# EVIDENCE_LIMITS = {svc.EVIDENCE_LIMITS}")


def crafted(n_esc: int, size: int, pairs: int, pairs_first: bool = False) -> bytes:
    """ONE unterminated string holding n_esc escaped quotes, 'a' filler, and `pairs` separate '[]' (depth 1 only)."""
    head, tail = QT + (BS + QT) * n_esc, b"[]" * pairs
    body = head + b"a" * (size - len(head) - len(tail))
    return tail + body if pairs_first else body + tail


def gates(raw: bytes, L) -> list[str]:
    """Every byte gate of json_body_problem(), in its order; the token scan runs only if all pass and opening > depth."""
    opening = raw.count(b"[") + raw.count(b"{")
    closing = raw.count(b"]") + raw.count(b"}")
    return [f"len {len(raw)}<={L.max_bytes}: {len(raw) <= L.max_bytes}", f"ascii: {raw.isascii()}",
            f"containers {max(opening, closing)}<={L.max_containers}: {max(opening, closing) <= L.max_containers}",
            f"separators {raw.count(b',') + raw.count(b':')}<={L.max_items}: "
            f"{raw.count(b',') + raw.count(b':') <= L.max_items}",
            f"quotes {raw.count(QT)}<={L.max_quotes}: {raw.count(QT) <= L.max_quotes}",
            f"backslashes {raw.count(BS)}<={L.max_escapes}: {raw.count(BS) <= L.max_escapes}",
            f"opening {opening}>{L.max_depth} (token scan runs): {opening > L.max_depth}"]


class GilProbe:
    """A second Python thread that sleeps 5 ms in a loop; its longest wake-up gap is how long it could not get the GIL."""

    def __init__(self):
        self.max_gap, self.ticks, self._stop = 0.0, 0, threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop.is_set():
            t = time.perf_counter()
            time.sleep(0.005)
            self.max_gap = max(self.max_gap, time.perf_counter() - t)
            self.ticks += 1

    def __enter__(self):
        self._t.start()
        time.sleep(0.05)
        self.max_gap, self.ticks = 0.0, 0
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._t.join()


def timed(raw: bytes, L, token=ORIGINAL) -> tuple[float, str | None, float, int]:
    svc._JSON_TOKEN = token
    try:
        with GilProbe() as g:
            t = time.perf_counter()
            p = svc.json_body_problem(raw, L)
            dt = time.perf_counter() - t
        return dt, p, g.max_gap, g.ticks
    finally:
        svc._JSON_TOKEN = ORIGINAL


def loads_cost(raw: bytes) -> str:
    t = time.perf_counter()
    try:
        json.loads(raw)
        r = "parsed"
    except ValueError as exc:
        r = f"ValueError: {str(exc)[:60]}"
    return f"{time.perf_counter() - t:.4f} s ({r})"


print("\n## A. POST /v1/sessions (unauthenticated): crafted 1 MiB body, 1024 escaped quotes, 9 '[]' pairs")
L = svc.SESSION_LIMITS
raw = crafted(1024, L.max_bytes, L.max_depth + 1)
print("   byte gates: " + "; ".join(gates(raw, L)))
dt, p, gap, ticks = timed(raw, L)
print(f"   CURRENT json_body_problem: {dt:.2f} s -> {p!r}; GIL probe: longest stall {gap:.2f} s, {ticks} ticks ran")
print(f"   pre-r4 path (do_POST: json.loads(raw) directly): {loads_cost(raw)}")
raw2 = crafted(1024, L.max_bytes, L.max_depth + 1, pairs_first=True)
dt2, p2, gap2, _ = timed(raw2, L)
print(f"   same, '[]' pairs placed BEFORE the string: {dt2:.2f} s -> {p2!r} (GIL stall {gap2:.2f} s)")

print("\n## B. scaling: cost ~ escaped quotes x bytes after them (SESSION_LIMITS)")
for n_esc, size in ((256, 1024 * 1024), (1024, 256 * 1024), (1024, 512 * 1024), (0, 1024 * 1024)):
    r = crafted(n_esc, size, L.max_depth + 1)
    d, pp, gg, _ = timed(r, L)
    print(f"   {n_esc:>5} escaped quotes, {size // 1024:>5} KiB: {d:6.2f} s (GIL stall {gg:.2f} s) -> {pp!r}")

print("\n## C. POST /v1/sessions/<sid>/evidence limits (needs an open session): 65,536 escaped quotes")
E = svc.EVIDENCE_LIMITS
r = crafted(E.max_escapes, 128 * 1024 + 256, E.max_depth + 1)
print("   byte gates: " + "; ".join(gates(r, E)))
d, pp, gg, _ = timed(r, E)
rate = (E.max_escapes * (len(r) - E.max_escapes)) / d     # ~ positions scanned per second (lower bound)
print(f"   {len(r)} B body: CURRENT {d:.2f} s (GIL stall {gg:.2f} s) -> {pp!r}; pre-r4 json.loads {loads_cost(r)}")
full = E.max_escapes * (E.max_bytes - 2 * E.max_escapes)
print(f"   extrapolation for a {E.max_bytes} B body with the same 65,536 escaped quotes: ~{full:.2e} scanned positions "
      f"at the rate just measured (>= {rate:.2e}/s) -> ~{full / rate / 3600:.1f} h of one CPU with the GIL held "
      f"(NOT measured; an estimate)")

print("\n## D. honest traffic through the CURRENT pre-scan")
import test_round4_protocol as t4  # noqa: E402  (the repo's own genuine-body builders, read-only)
for vm, body in t4.genuine_evidence_bodies():
    d, pp, gg, _ = timed(body, E)
    print(f"   genuine {vm:20} {len(body):>8} B: {d * 1000:7.2f} ms -> {pp!r}")
big = json.dumps({"format": "tgos-evidence/1", "runtime": t4.physical_runtime(groups=2048)}).encode()
d, pp, _, _ = timed(big, E)
print(f"   synthetic physical machine, 2048 IOMMU groups, {len(big)} B: {d * 1000:.2f} ms -> {pp!r}")

print("\n## E. candidate fix: _JSON_TOKEN = " + repr(CANDIDATE.pattern))
for label, body, lim in (("A 1 MiB session crafted", raw, L), ("C evidence crafted", r, E),
                         ("full 32 MiB evidence, 65,536 escaped quotes",
                          crafted(E.max_escapes, E.max_bytes, E.max_depth + 1), E)):
    d, pp, gg, _ = timed(body, lim, CANDIDATE)
    print(f"   {label}: {d:.3f} s (GIL stall {gg:.3f} s) -> {pp!r}")

print("\n## F. differential: candidate vs current regex (results must match whenever every string is terminated; when")
print("##    they differ, json.loads must reject the body; a None from the candidate must never let json.loads build")
print("##    a structure deeper than max_depth)")
rnd = random.Random(20261204)
ALPH = 'ab[]{}"\\,:/ \x01\u00e9'


def rand_str() -> str:
    return "".join(rnd.choice(ALPH) for _ in range(rnd.randint(0, 12)))


def rand_doc(depth: int):
    k = rnd.random()
    if depth <= 0 or k < 0.3:
        return rnd.choice([rand_str(), rnd.randint(-5, 5), None, True, 1.5])
    if k < 0.65:
        return [rand_doc(depth - 1) for _ in range(rnd.randint(0, 3))]
    return {rand_str(): rand_doc(depth - 1) for _ in range(rnd.randint(0, 3))}


def depth_of(o) -> int:
    if isinstance(o, list):
        return 1 + max((depth_of(x) for x in o), default=0)
    if isinstance(o, dict):
        return 1 + max((depth_of(x) for x in o.values()), default=0)
    return 0


corpus = [b for _, b in t4.genuine_evidence_bodies()] + [big, raw, raw2, r]
for mk, _, _ in t4.PRESCAN_CASES.values():
    b = mk()
    if len(b) < 2_000_000:
        corpus.append(b)
for _ in range(4000):
    doc = json.dumps(rand_doc(rnd.randint(0, 40)), ensure_ascii=True).encode()
    corpus.append(doc)
    cut = rnd.randint(0, len(doc))                       # truncated anywhere (often inside a string)
    corpus.append(doc[:cut])
    corpus.append(doc[:cut] + b'"' + doc[cut:])          # a stray quote: strings re-pair differently
    corpus.append(doc[:cut] + b'"\\' + b'"' * rnd.randint(0, 3))
same = differ_invalid = differ_valid = unsafe = 0
tiny = svc.JsonLimits("tiny", 1 << 30, 3, 1 << 20, 1 << 20, 1 << 20, 1 << 20)
for body in corpus:
    for lim in (L, E, tiny):
        a = svc.json_body_problem(body, lim)
        svc._JSON_TOKEN = CANDIDATE
        try:
            b = svc.json_body_problem(body, lim)
        finally:
            svc._JSON_TOKEN = ORIGINAL
        if a == b:
            same += 1
            continue
        try:
            obj = json.loads(body)
        except (ValueError, RecursionError):
            differ_invalid += 1                          # harmless: json.loads refuses the body anyway
            continue
        differ_valid += 1
        print(f"   DIFFERENT on valid JSON: current {a!r} candidate {b!r}: {body[:120]!r}")
        if b is None and depth_of(obj) > lim.max_depth:
            unsafe += 1
            print(f"   UNSAFE: candidate lets depth {depth_of(obj)} through")
print(f"   {len(corpus)} bodies x 3 limit sets: identical {same}; different {differ_invalid} on bodies json.loads "
      f"rejects anyway, {differ_valid} on valid JSON; unsafe {unsafe}")
