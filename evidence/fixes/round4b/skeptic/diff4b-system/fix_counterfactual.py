"""Skeptic (diff4b-system), S4B-1 step 3: is as_written() the root cause, and is the fix the reviewer proposes enough? (see s4b1_common.py)
usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B fix_counterfactual.py VARIANT VM WORD N [N...]"""
import sys

from s4b1_common import Bench, expand, install

variant, vm, word = sys.argv[1:4]
install(variant)
b = Bench()
try:
    for n in (int(x) for x in sys.argv[4:]):
        dt, size, r = b.run(vm, expand(word, n))
        print(f"   {variant:9} {vm:19} {n:>8,} x {word:24} body {size / 1048576:5.2f} MiB  appraise {dt:8.2f} s CPU  verdict "
              f"{r['verdicts']['eac_linux_v2_platform_requirements']['state']}", flush=True)
finally:
    b.close()
