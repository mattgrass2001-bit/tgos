"""Skeptic (diff4b-system), S4B-1 step 7: is any OTHER crafted measured line more than linear in the real Verifier.appraise() once a candidate fix
is in? (What a complete fix has to cover.)

The parameter names come from the policy code itself: every string literal of policy/{cmdline,measured,checks}.py that looks like a kernel
parameter. Each is tried in several spellings, repeated and distinct, and as one parameter with a long comma list, on a protected and on a
non-protected genuine line. N1 = 1,500 and N2 = 12,000 words: a linear cost grows 8x, a quadratic one 64x. Printed: every case that takes
more than 0.6 s at N2 (or 0.3 s at N1), i.e. clearly more than the ~0.1-0.2 s of a linear one, worst first. A weak quadratic path stays below
that threshold, so live_nearcap.txt tests the candidates again with bodies near the 32 MiB limit.
Every worker is limited to 1.5 GB of address space: a case that needs more is reported as MemoryError. (A first run on fix-map, a tree without a
bound, had no limit: the kernel killed three of its workers at 4.6, 5.3 and 6.3 GB (kernel log, 2026-12-08T04:28Z). Which cases they were working on was
not recorded; live_nearcap.txt shows one shape that needs that much: one IOMMU parameter with thousands of elements.)
usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B shape_sweep.py LABEL [WORKERS]
"""
import ast
import multiprocessing as mp
import re
import resource
import sys
import time
from pathlib import Path

import tgos.policy
from s4b1_common import Bench, expand

N1, N2 = 1_500, 12_000
VMS = ("tgos-dev-protected", "fc45-generic")
FORMS = ("{w}", "{w}=off", "{w}=0", "{w}=1", "{w}=on", "{w}={{i}}", "{w}{{i}}", "{w}=x{{i}}", "{w}.{{i}}=1", "-{w}{{i}}", "1:{w}=off{{i}}", "1:{w}={{i}}")
NAME = re.compile(r"^-{0,2}[A-Za-z_][A-Za-z0-9_.\-/]{1,60}$")


def names() -> list[str]:
    found: dict[str, None] = {}
    for f in ("cmdline.py", "measured.py", "checks.py"):
        for node in ast.walk(ast.parse((Path(tgos.policy.__file__).parent / f).read_text())):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and len(node.value) < 70:
                text = node.value.strip()
                head = text.split("=", 1)[0].split(" ", 1)[0].rstrip(".,:;")
                if " " not in text and NAME.match(head):
                    found.setdefault(head)
                    if "=" in text:
                        found.setdefault("V:" + text)
    return list(found)


bench = None


def init() -> None:
    global bench
    resource.setrlimit(resource.RLIMIT_AS, (1_500_000_000, 1_500_000_000))
    bench = Bench()


def one(job: tuple[str, str]):
    vm, word = job
    try:
        t1, _, _ = bench.run(vm, expand(word, N1))
        t2, size, r = bench.run(vm, expand(word, N2)) if t1 < 0.3 else (float("nan"), 0, None)
        text = sum(len(c["detail"]) + len(c.get("remediation") or "") for c in r["checks"]) if r else 0
        return vm, word, t1, t2, size, text, ""
    except Exception as exc:  # noqa: BLE001 - report it
        return vm, word, 0.0, 0.0, 0, 0, repr(exc)[:200]


def done(_):
    bench.close()


if __name__ == "__main__":
    label, workers = sys.argv[1], int(sys.argv[2]) if len(sys.argv) > 2 else 6
    jobs = []
    for n in names():
        words = [n[2:], n[2:] + "{i}", "1:" + n[2:].split("=", 1)[0] + "=" + (n[2:].split("=", 1)[1] or "x")] if n.startswith("V:") else \
            [f.format(w=n) for f in FORMS]
        jobs += [(vm, w) for w in words for vm in VMS]
    print(f"# {time.strftime('%FT%TZ', time.gmtime())} tree {label}; {len(names())} literals, {len(jobs)} cases, N {N1:,} and {N2:,}", flush=True)
    t = time.time()
    with mp.get_context("fork").Pool(workers, init) as pool:
        rows = pool.map(one, jobs, chunksize=4)
        pool.map(done, range(workers * 4), chunksize=1)
    errors = [r for r in rows if r[6]]
    slow = sorted((r for r in rows if not r[6] and (r[3] != r[3] or r[3] > 0.6)), key=lambda r: -(r[2] * 64 if r[3] != r[3] else r[3]))
    normal = sorted(r[3] for r in rows if not r[6] and r[3] == r[3])
    print(f"# done in {time.time() - t:.0f} s; N2 cost over all cases: median {normal[len(normal) // 2]:.2f} s, 99 % {normal[int(len(normal) * .99)]:.2f} s, "
          f"max {normal[-1]:.2f} s; {len(slow)} cases above the threshold; {len(errors)} errors")
    for vm, word, t1, t2, size, text, _ in slow[:40]:
        print(f"   {vm:19} {word[:60]:60} N1 {t1:5.2f} s  N2 {'not run' if t2 != t2 else format(t2, '7.2f') + ' s'}  x{t2 / max(t1, .001):5.1f}  text {text / 1e6:5.1f} MB")
    for r in errors[:5]:
        print("   ERROR", r)
