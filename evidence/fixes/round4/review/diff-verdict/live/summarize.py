#!/usr/bin/env python3
"""Round 4 verdict live check (host side): summarise `tgos status --json` / `tgos attest --json`, or diff two.
Adapted from evidence/fixes/round3/skeptic/image/live/sk_summarize.py (+ K-6, PM-2 and the PM-2 facts the agent sent).
usage: summarize.py FILE [IDS...]   |   summarize.py --diff A B"""
import json
import sys


def load(path):
    doc = json.load(open(path))
    if "result" in doc and isinstance(doc["result"], dict):
        r = doc["result"]
        return r["verdicts"]["eac_linux_v2_platform_requirements"], r["checks"], {
            "agent_check": doc.get("agent_check"), "hardware_trust": r["verdicts"].get("hardware_trust")}
    return doc["verdict"], doc["checks"], {}


if sys.argv[1] == "--diff":
    (va, ca, _), (vb, cb, _) = load(sys.argv[2]), load(sys.argv[3])
    a = {c["id"]: (c["status"], c["detail"]) for c in ca}
    b = {c["id"]: (c["status"], c["detail"]) for c in cb}
    print(f"verdict {va['state']} {va['failing']} | {vb['state']} {vb['failing']}")
    for i in sorted(set(a) | set(b)):
        if a.get(i, ("absent",))[0] != b.get(i, ("absent",))[0]:
            print(f"  {i}: {a.get(i, ('absent',))[0]} -> {b.get(i, ('absent',))[0]}")
    sys.exit(0)
v, checks, extra = load(sys.argv[1])
ids = sys.argv[2:] or ["MB-1", "MB-2", "K-1", "K-3", "K-6", "K-9", "IO-1", "PM-1", "PM-2", "TPM-1"]
print(f"verdict: {v['state']} failing={v['failing']} unverified={v['unverified']} {extra if extra else ''}")
by = {c["id"]: c for c in checks}
for i in ids:
    if i in by:
        width = 900 if i in ("PM-2", "K-6", "K-9") else 170
        print(f"  {i:6} {by[i]['status']:8} [{by[i]['basis']}] {by[i]['detail'][:width]}")
        if i == "PM-2" and by[i].get("remediation"):
            print(f"         remediation: {by[i]['remediation'][:400]}")
