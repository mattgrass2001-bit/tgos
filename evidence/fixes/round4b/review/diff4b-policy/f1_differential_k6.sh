#!/bin/bash
# old/new comparison of 60,000 random lines
cd "$(dirname "$0")" || exit 1
T=$(mktemp -d); N=${1:-60000}
PYTHONPATH=/srv/tgos-lab/repo/src python3 -B f1_differential_k6.py gen $T/lines.json $N
PYTHONPATH=/srv/tgos-lab/snap/pre-r4b-20261204/src python3 -B f1_differential_k6.py judge $T/lines.json $T/old.json &
PYTHONPATH=/srv/tgos-lab/repo/src python3 -B f1_differential_k6.py judge $T/lines.json $T/new.json &
wait
python3 - $T <<'PY'
import json, sys
from collections import Counter
T = sys.argv[1]
lines, old, new = (json.load(open(f"{T}/{n}.json")) for n in ("lines", "old", "new"))
reg, fixed, worse = [], Counter(), []
bad = lambda s: s in ("fail", "unknown")
for ln, o, n in zip(lines, old, new):
    for i in o:
        if bad(o[i]) and not bad(n[i]):
            worse.append((i, ln))
        if bad(n[i]) and not bad(o[i]):
            fixed[i] += 1
    if any(bad(s) for s in o.values()) and not any(bad(s) for s in n.values()):
        reg.append(ln)
print(f"{len(lines)} lines; checks that now fail and passed before: {dict(fixed)}")
print(f"lines failing before and passing now (verdict regressions): {len(reg)}")
for ln in reg[:25]:
    print("   ", ln[ln.index(' lsm=') + 1:] if ' lsm=' in ln else ln)
print(f"single checks that failed before and pass now: {len(worse)} {dict(Counter(i for i, _ in worse))}")
for i, ln in worse[:25]:
    print("   ", i, ln.split("selinux,bpf", 1)[-1])
PY
rm -rf $T
