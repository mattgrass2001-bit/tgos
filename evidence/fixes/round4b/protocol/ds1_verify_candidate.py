r"""Round 4b, protocol engineer, DS-1: INDEPENDENT verification of the skeptic's candidate token regex for
verifier.service.json_body_problem() (review-summary.md, DS-1).

    OLD (pre-r4b):  rb'"[^"\\]*(?:\\.[^"\\]*)*"|[\[\]{}]'
    CANDIDATE:      rb'"[^"\\]*(?:\\.[^"\\]*)*(?:"|\\?\Z)|[\[\]{}]'          (both re.DOTALL)

What this script checks (own code; it does not reuse the skeptic's corpus, oracle or body builders):
  A. The linearity invariant: at EVERY '"' of every corpus body, the candidate's string alternative matches (it can never
     fail), so finditer never re-scans the rest of the body from a later quote. For the old regex the same check finds
     failing starts (each costing a scan to the end of the body).
  B. Semantics against an independent pure-Python oracle (a byte state machine: a string runs to the next unescaped
     '"', or to the end of the body if there is none; '\\' escapes the next byte): json_body_problem() with the
     candidate must give exactly the oracle's answer on every corpus body, for three limit sets.
  C. Safety against json.loads: whenever the candidate's json_body_problem() returns None, json.loads either raises or
     builds a structure no deeper than max_depth; and every valid JSON body deeper than max_depth is refused.
  D. Time on adversarial families at the endpoint limits, with a GIL probe (a second thread's longest stall), for the
     candidate (all sizes) and the old regex (small sizes only: it is quadratic). Linear scaling is shown per family.
  E. Memory of the regex engine for one string with the maximum number of escapes (tracemalloc peak), plain vs atomic.

usage (tgos-lab):  PYTHONPATH=/srv/tgos-lab/repo/src python3 -B ds1_verify_candidate.py
Pure in-process computation; nothing is sent anywhere; the tree is not modified (the module attribute is patched in
this process only).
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
import tracemalloc  # noqa: E402
from pathlib import Path  # noqa: E402

from tgos.verifier import service as svc  # noqa: E402

OLD = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*"|[\[\]{}]', re.DOTALL)
CAND = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*(?:"|\\?\Z)|[\[\]{}]', re.DOTALL)
ATOMIC = re.compile(rb'"(?>[^"\\]*+(?:\\.[^"\\]*+)*+)(?:"|\\?\Z)|[\[\]{}]', re.DOTALL)   # E only (needs 3.11+)
LOADED = svc._JSON_TOKEN
src = Path(svc.__file__).resolve()
print(f"# {src} sha256 {hashlib.sha256(src.read_bytes()).hexdigest()[:16]}; python {sys.version.split()[0]}")
print(f"# loaded service._JSON_TOKEN is {'OLD' if LOADED.pattern == OLD.pattern else 'CANDIDATE' if LOADED.pattern == CAND.pattern else 'OTHER: ' + repr(LOADED.pattern)}")
S, E = svc.SESSION_LIMITS, svc.EVIDENCE_LIMITS
WIDE = svc.JsonLimits("wide", 1 << 30, 3, 1 << 30, 1 << 30, 1 << 30, 1 << 30)   # only the depth scan decides
BS, QT = b"\\", b'"'


def with_token(token, fn, *a):
    saved = svc._JSON_TOKEN
    svc._JSON_TOKEN = token
    try:
        return fn(*a)
    finally:
        svc._JSON_TOKEN = saved


# --- the oracle: an independent byte state machine (no regex) ---------------------------------------------------------
def oracle(raw: bytes, lim) -> str | None:
    """Byte gates copied in order from the documented contract, then the depth by a state machine."""
    if len(raw) > lim.max_bytes:
        return "bytes"
    if not raw.isascii():
        return "ascii"
    opening = raw.count(b"[") + raw.count(b"{")
    if max(opening, raw.count(b"]") + raw.count(b"}")) > lim.max_containers:
        return "containers"
    if raw.count(b",") + raw.count(b":") > lim.max_items:
        return "items"
    if raw.count(QT) > lim.max_quotes:
        return "quotes"
    if raw.count(BS) > lim.max_escapes:
        return "escapes"
    depth, i, n, in_str = 0, 0, len(raw), False
    while i < n:
        c = raw[i]
        if in_str:
            if c == 0x5C:          # backslash: the next byte (if any) belongs to the string
                i += 2
                continue
            if c == 0x22:
                in_str = False
        elif c == 0x22:
            in_str = True
        elif c in (0x5B, 0x7B):
            depth += 1
            if depth > lim.max_depth:
                return "depth"
        elif c in (0x5D, 0x7D):
            depth -= 1
        i += 1
    return None


def kind(problem: str | None) -> str | None:
    if problem is None:
        return None
    for k, needle in (("bytes", "exceeds the limit"), ("ascii", "ASCII"), ("containers", "arrays/objects"),
                      ("items", "keys/values"), ("quotes", "JSON strings"), ("escapes", "escape sequences"),
                      ("depth", "nested deeper")):
        if needle in problem:
            return k
    return "?" + problem


def json_depth(o) -> int:
    if isinstance(o, list):
        return 1 + max((json_depth(x) for x in o), default=0)
    if isinstance(o, dict):
        return 1 + max((json_depth(x) for x in o.values()), default=0)
    return 0


# --- corpus (own generator) --------------------------------------------------------------------------------------------
rnd = random.Random(0x4B0DE5)
ALPHABET = b'ab[]{}",:\\/ \t0-.eu'


def rand_value(depth: int):
    r = rnd.random()
    if depth <= 0 or r < 0.25:
        return rnd.choice([rnd.randint(-99, 99), None, False, 2.5e-3,
                           "".join(rnd.choice('xy[]{}"\\/,: \u00e9\u2028\x07') for _ in range(rnd.randint(0, 10)))])
    if r < 0.6:
        return [rand_value(depth - 1) for _ in range(rnd.randint(0, 4))]
    return {"".join(rnd.choice('k"[\\') for _ in range(rnd.randint(0, 4))): rand_value(depth - 1)
            for _ in range(rnd.randint(0, 4))}


corpus: list[bytes] = []
for _ in range(3000):                                   # valid JSON, ASCII-escaped, random depth 0..14
    corpus.append(json.dumps(rand_value(rnd.randint(0, 14))).encode())
for _ in range(3000):                                   # random byte soup over the structural alphabet
    corpus.append(bytes(rnd.choice(ALPHABET) for _ in range(rnd.randint(0, 80))))
for base in list(corpus[:3000]):                        # mutations of valid JSON
    k = rnd.randint(0, len(base))
    corpus.append(base[:k])                                         # truncated (often inside a string)
    corpus.append(base[:k] + QT + base[k:])                         # stray quote
    corpus.append(base[:k] + BS + base[k:])                         # stray backslash
    corpus.append(base + BS)                                        # trailing backslash
    corpus.append(QT + base)                                        # everything inside one unterminated string
corpus += [b"", QT, BS, QT + BS, QT + BS + QT, b'"\\\\"', b'["\\"]', b'"[[[[', b'[[[["', b'"\\', b'[' * 5 + QT]
print(f"# corpus: {len(corpus)} bodies (seeded, own generator)")

# --- A. linearity invariant -------------------------------------------------------------------------------------------
print("\n## A. at every '\"' the string alternative must match (never fail and fall through to a rescan)")
for name, tok in (("OLD", OLD), ("CANDIDATE", CAND)):
    starts = fails = 0
    for raw in corpus:
        for p in [i for i, c in enumerate(raw) if c == 0x22]:
            starts += 1
            m = tok.match(raw, p)
            if m is None or m.end() <= p:
                fails += 1
    print(f"   {name:9}: {starts} quote positions, {fails} where the token does not match")

# --- B. candidate == oracle -------------------------------------------------------------------------------------------
print("\n## B. json_body_problem() with the CANDIDATE vs the independent oracle (kinds of refusal must be identical)")
diff = 0
for raw in corpus:
    for lim in (S, E, WIDE):
        a, b = kind(with_token(CAND, svc.json_body_problem, raw, lim)), oracle(raw, lim)
        if a != b:
            diff += 1
            if diff <= 5:
                print(f"   DIFFERENT {lim.name}: candidate {a!r} oracle {b!r} body {raw[:80]!r}")
old_diff = sum(kind(with_token(OLD, svc.json_body_problem, raw, lim)) != oracle(raw, lim)
               for raw in corpus for lim in (S, E, WIDE))
print(f"   {len(corpus)} bodies x 3 limit sets: candidate differs from the oracle {diff} times "
      f"(old regex: {old_diff} times, all on bodies with an unterminated string, see C)")

# --- C. safety vs json.loads ------------------------------------------------------------------------------------------
print("\n## C. None from the candidate => json.loads raises or depth <= max_depth; valid JSON deeper than max_depth is refused")
unsafe = deep = valid = invalid = 0
for raw in corpus:
    try:
        obj, ok = json.loads(raw), True
    except (ValueError, RecursionError):
        obj, ok = None, False
    valid += ok
    invalid += not ok
    for lim in (S, E, WIDE):
        if ok and json_depth(obj) > lim.max_depth:
            deep += 1                                   # positive control: the check below is not vacuous
            if with_token(CAND, svc.json_body_problem, raw, lim) is None:
                unsafe += 1
print(f"   {valid} valid / {invalid} invalid JSON bodies; (valid body, limits) pairs deeper than max_depth: {deep}, "
      f"of which the candidate lets through: {unsafe}")
old_vs_new = [(raw, lim) for raw in corpus for lim in (S, E, WIDE)
              if with_token(OLD, svc.json_body_problem, raw, lim) != with_token(CAND, svc.json_body_problem, raw, lim)]
loads_ok = 0
for raw, _ in old_vs_new:
    try:
        json.loads(raw)
        loads_ok += 1
    except (ValueError, RecursionError):
        pass
print(f"   old vs candidate differ on {len(old_vs_new)} (body, limits) pairs; json.loads accepts {loads_ok} of those bodies")


# --- D. time on adversarial families ----------------------------------------------------------------------------------
class GilProbe:
    def __init__(self):
        self.gap, self._stop = 0.0, threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)

    def _run(self):
        while not self._stop.is_set():
            t = time.perf_counter()
            time.sleep(0.002)
            self.gap = max(self.gap, time.perf_counter() - t)

    def __enter__(self):
        self._t.start()
        time.sleep(0.02)
        self.gap = 0.0
        return self

    def __exit__(self, *exc):
        self._stop.set()
        self._t.join()


def fam_unterminated(lim, size):       # the reviewer's family: one open string, max escaped quotes, depth+1 '[]' pairs
    head, tail = QT + (BS + QT) * lim.max_escapes, b"[]" * (lim.max_depth + 1)
    return head + b"a" * (size - len(head) - len(tail)) + tail


def fam_pairs_first(lim, size):
    head, tail = b"[]" * (lim.max_depth + 1), QT + (BS + QT) * lim.max_escapes
    return head + tail + b"a" * (size - len(head) - len(tail))


def fam_trailing_backslash(lim, size):  # every escape a '\\\\' pair, string left open by a final lone backslash
    head = b"[]" * (lim.max_depth + 1) + QT + (BS + BS) * ((lim.max_escapes - 1) // 2)
    return head + b"a" * (size - len(head) - 1) + BS


def fam_many_strings(lim, size):        # the maximum number of quotes as tiny strings separated by filler
    n = lim.max_quotes // 2
    unit = max(4, size // max(n, 1))
    out = b"[]" * (lim.max_depth + 1) + b"".join(b'"' + b"x" * (unit - 3) + b'" ' for _ in range(n))
    return out[:size]


def fam_quotes_in_open_string(lim, size):   # escaped quotes spread evenly through one open string
    n = lim.max_escapes
    step = max(3, (size - 2 * (lim.max_depth + 1)) // max(n, 1))
    body = b"[]" * (lim.max_depth + 1) + QT + b"".join(b"z" * (step - 2) + BS + QT for _ in range(n))
    return body[:size]


def fam_deep_at_limit(lim, size):           # legal nesting depth, many containers, strings with brackets inside
    d = lim.max_depth - 1                    # + the outer array = exactly max_depth
    unit = b"[" * d + b'"[{]}\\""' + b"]" * d + b","
    k = min(lim.max_containers // d - 1, size // len(unit))
    return (b"[" + unit * k)[:-1] + b"]"


FAMILIES = [fam_unterminated, fam_pairs_first, fam_trailing_backslash, fam_many_strings, fam_quotes_in_open_string,
            fam_deep_at_limit]


def timed(tok, raw, lim):
    with GilProbe() as g:
        t = time.perf_counter()
        p = with_token(tok, svc.json_body_problem, raw, lim)
        dt = time.perf_counter() - t
    return dt, g.gap, p


print("\n## D. time (s) and longest GIL stall of a second thread (s); OLD only where it finishes in reasonable time")
for lim in (S, E):
    sizes = (lim.max_bytes // 8, lim.max_bytes // 4, lim.max_bytes // 2, lim.max_bytes)
    print(f"   -- {lim.name} limits (max_bytes {lim.max_bytes}, max_escapes {lim.max_escapes}, max_quotes {lim.max_quotes})")
    for fam in FAMILIES:
        row = []
        for size in sizes:
            raw = fam(lim, size)
            assert len(raw) <= lim.max_bytes, (fam.__name__, len(raw))
            dt, gap, p = timed(CAND, raw, lim)
            row.append(f"{len(raw) // 1024}KiB {dt:.4f}s/{gap:.3f}")
        old = ""
        small = fam(lim, 64 * 1024)
        if lim is S or fam in (fam_many_strings, fam_deep_at_limit):
            dt, gap, p = timed(OLD, small, lim)
            old = f" | OLD at 64 KiB: {dt:.3f}s (GIL stall {gap:.3f}s)"
        print(f"   {fam.__name__:26} CANDIDATE " + ", ".join(row) + old)
print("   OLD on the reviewer's family at the session limit (1 MiB):", end=" ", flush=True)
dt, gap, p = timed(OLD, fam_unterminated(S, S.max_bytes), S)
print(f"{dt:.2f}s, GIL stall {gap:.2f}s -> {p!r}")

# --- E. regex engine memory for one string with the maximum number of escapes ----------------------------------------
print("\n## E. tracemalloc peak while tokenising one 32 MiB string holding 65,536 escapes (plain vs atomic/possessive)")
raw = fam_unterminated(E, E.max_bytes)
for name, tok in (("CANDIDATE", CAND), ("ATOMIC", ATOMIC)):
    tracemalloc.start()
    t = time.perf_counter()
    n = sum(1 for _ in tok.finditer(raw))
    dt = time.perf_counter() - t
    _, peak = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    print(f"   {name:9}: {n} tokens in {dt:.4f}s, traced peak {peak / 1024:.0f} KiB")
same = all([m.span() for m in CAND.finditer(b)] == [m.span() for m in ATOMIC.finditer(b)] for b in corpus)
print(f"   CANDIDATE and ATOMIC give identical token spans on the whole corpus: {same}")
