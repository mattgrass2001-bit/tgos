r"""Round 4b, protocol engineer, DS-1 follow-up: after the pre-scan passes, json.loads runs. Is json.loads itself linear
for bodies that pass the evidence pre-scan? Shapes the structure counts do not bound: long numbers, long exponents,
\u escapes (bounded by max_escapes), whitespace, long keys. Each is timed at growing sizes up to the endpoint limit; a
super-linear shape would show a growing time per MiB.

usage (tgos-lab): PYTHONPATH=/srv/tgos-lab/repo/src python3 -B ds1_json_loads_shapes.py
"""
import sys

sys.dont_write_bytecode = True
import json  # noqa: E402
import time  # noqa: E402

from tgos.verifier import service as svc  # noqa: E402

E = svc.EVIDENCE_LIMITS
U = b"\\u00e9"          # one JSON \u escape (6 bytes, one backslash)


def shapes(size):
    yield "long int", b'{"a": ' + b"1" * (size - 8) + b"}"
    yield "long float mantissa", b'{"a": 1.' + b"1" * (size - 10) + b"}"
    yield "long fraction zeros", b'{"a": 0.' + b"0" * (size - 11) + b"1}"
    yield "long exponent", b'{"a": 1e' + b"9" * (size - 10) + b"}"
    yield "u-escapes (max_escapes)", b'{"a": "' + U * E.max_escapes + b"x" * (size - 9 - 6 * E.max_escapes) + b'"}'
    yield "whitespace", b"{" + b" " * (size - 9) + b'"a": 1}'
    yield "long key", b'{"' + b"k" * (size - 8) + b'": 1}'


print(f"# python {sys.version.split()[0]}; sizes up to the evidence limit {E.max_bytes}")
for size in (E.max_bytes // 8, E.max_bytes // 2, E.max_bytes - 64):
    for name, raw in shapes(size):
        p = svc.json_body_problem(raw, E)
        t = time.perf_counter()
        try:
            json.loads(raw, parse_constant=svc._no_constant)
            r = "parsed"
        except (ValueError, RecursionError) as exc:
            r = f"{type(exc).__name__}: {str(exc)[:50]}"
        dt = time.perf_counter() - t
        print(f"   {len(raw) / 1048576:6.1f} MiB {name:24} prescan={p!r:6} json.loads {dt:7.4f} s "
              f"({dt / (len(raw) / 1048576) * 1000:6.2f} ms/MiB) -> {r}")
