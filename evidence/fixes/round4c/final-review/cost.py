#!/usr/bin/env python3
"""Final review: time, peak memory and text size of one appraisal for hostile command lines aimed at the new rules, and hostile signed lifetimes."""
import json, sys, time, tracemalloc
from pathlib import Path
R = Path(__file__).resolve().parents[4]; sys.path[:0] = [str(R / "src"), str(R / "tests")]
import test_cmdline_semantics as cs
from tgos.verifier.service import result_lifetime
def many(fmt, n): 
    out, i = [], 0
    while sum(map(len, out)) + len(out) < n if i % 64 == 0 else True:
        out.append(fmt % i); i += 1
    return out
for lim in (1200, 16000, 200000):
    for name, a in (("trace", many("trace_instance=@%d", lim)), ("trace1", ["trace_instance=" + "@" * lim]), ("trace2", ["trace_instance=" + "@1" * (lim // 2)]),
                    ("earlyprintk", many("earlyprintk=mmio%d", lim)), ("efifb", ["video=efifb:" + "base:," * (lim // 6)]), ("efifb-many", many("video=efifb:base:%d", lim)),
                    ("nolapic", many("nolapic=%d", lim)), ("quotes", ["iommu=" + "'" * lim]), ("quotes-many", many("iommu='%d'", lim)), ("nolapic-quotes", ["nolapic=" + "'" * lim])):
        tracemalloc.start(); t = time.process_time(); _, c, v = cs.appraise(cs.STOCK_ARGV + cs.without("tgos.mode") + a); dt = time.process_time() - t; pk = tracemalloc.get_traced_memory()[1]; tracemalloc.stop()
        js = sum(len(json.dumps(k.to_dict())) for k in c.values())
        print(f"{lim:7d} {name:15s} {v['state']:8s} cpu {dt:6.2f} s  peak {pk/2**20:6.1f} MiB  result {js/1024:8.1f} KiB  longest remediation {max(len(k.remediation) for k in c.values())}")
print("lifetimes")
for i, e in ((0, 1), (-10**15, -10**15 + 5), (10**17, 10**17 + 640), (10**400, 10**400 + 1), (1e308, 1e308), (-0.5, 0.5), (True, 5), ("1", "2"), (2**55, 2**55 + 600), (-2**62, -2**62 + 2048), (float("nan"), 1), (None, None), (67767976233532799, 67767976233532800)):
    print("  ", str(i)[:22], "->", result_lifetime({"issued_at": i, "expires_at": e}, now=1796721309))
