"""Review diff4b-system: independent check that json_body_problem() (the DS-1 pre-scan) is linear and still strict.

(1) Timing: adversarial body shapes at growing sizes; a super-linear shape would show a growing time/MiB.
(2) Strictness vs json.loads: on a corpus, the pre-scan must never ACCEPT a body that json.loads then rejects for a
    reason the pre-scan is meant to bound (too deep); and it must not newly REJECT a valid body honest traffic sends.
usage: PYTHONPATH=<tree>/src python3 -B prescan_probe.py
"""
import json
import sys
import time

sys.dont_write_bytecode = True
from tgos.verifier import service as svc  # noqa: E402

E = svc.EVIDENCE_LIMITS
S = svc.SESSION_LIMITS


def shapes(size):
    body = size
    yield "unterminated string + trailing [] pairs", b'"' + b'\\"' * (E.max_escapes - 1) + b"a" * (body - 2 * E.max_escapes) + b"[]" * (E.max_depth + 1)
    yield "lone-backslash flood (no closing quote)", b'"' + b"\\\\" * (body // 2)
    yield "quote flood", b'"' * (body // 1)
    yield "open string then quote+backslash soup", b'"' + (b'\\"' * (body // 2))
    yield "bracket flood (depth 1, [] pairs)", b"[]" * (body // 2)
    yield "escaped-newline inside open string", b'"' + b"a" * (body - 4) + b"\\n"


print(f"# python {sys.version.split()[0]}; evidence max_bytes={E.max_bytes}")
print("## (1) timing (ms/MiB should stay flat if linear)")
for name, _ in shapes(1024):
    row = []
    for size in (1 << 20, 4 << 20, 16 << 20, E.max_bytes - 64):
        raw = dict(shapes(size))[name][:size]
        t = time.perf_counter()
        svc.json_body_problem(raw, E)
        dt = time.perf_counter() - t
        row.append(f"{size/1048576:4.0f}MiB {dt*1000:7.1f}ms ({dt/(size/1048576)*1000:5.1f}/MiB)")
    print(f"   {name:42} " + " | ".join(row))

print("## (2) strictness: a valid JSON deeper than max_depth must be refused; honest bodies must pass")
import random  # noqa: E402
rnd = random.Random(7)
def val(d):
    if d <= 0 or rnd.random() < 0.3:
        return rnd.choice([1, "x", None, True])
    return [val(d-1) for _ in range(rnd.randint(0, 3))] if rnd.random() < 0.5 else {"k": val(d-1)}
accepted_but_invalid = deep_let_through = 0
for _ in range(4000):
    o = val(rnd.randint(0, 12))
    raw = json.dumps(o).encode()
    prob = svc.json_body_problem(raw, E)
    try:
        json.loads(raw); valid = True
    except ValueError:
        valid = False
    depth = 0
    def d(o):
        global depth
        if isinstance(o, (list, dict)):
            vs = o.values() if isinstance(o, dict) else o
            return 1 + max((d(x) for x in vs), default=0)
        return 0
    if valid and d(o) > E.max_depth and prob is None:
        deep_let_through += 1
print(f"   valid bodies deeper than max_depth that the pre-scan let through: {deep_let_through} (must be 0)")

# honest shapes
from pathlib import Path  # noqa: E402
honest_ok = True
for name, raw in (("empty obj", b"{}"),
                  ("session-like", json.dumps({"ek_public": "AAAA", "ak_public": "BBBB", "ek_certificate": "C"*1000,
                                               "ek_chain": ["Z"*16000 for _ in range(16)]}).encode()),
                  ("evidence-like 2048 iommu groups", json.dumps({"format": "tgos-evidence/1", "session_id": "s",
                      "runtime": {"iommu_group_devices": [{"group": str(i), "type": "DMA",
                      "devices": [{"address": f"0000:{i:02x}:00.0", "vendor": "0x8086"} for _ in range(2)]}
                      for i in range(2048)]}}).encode())):
    lim = S if name == "session-like" else E
    prob = svc.json_body_problem(raw, lim)
    print(f"   honest {name:34} {len(raw):9,} B -> {'PASS' if prob is None else prob}")
    honest_ok &= prob is None
print(f"RESULT: {'PASS' if deep_let_through == 0 and honest_ok else 'FAIL'}")
