#!/usr/bin/env python3
"""Skeptic live check (host side): summarise a `tgos status --json` or `tgos attest --json` document, or diff two.
usage: sk_summarize.py FILE [IDS...]    |    sk_summarize.py --diff A B"""
import json
import sys


def load(path):
    doc = json.load(open(path))
    if "result" in doc and isinstance(doc["result"], dict):          # tgos attest --json (signed)
        r = doc["result"]
        return r["verdicts"]["eac_linux_v2_platform_requirements"], r["checks"], {
            "agent_check": doc.get("agent_check"), "tpm_trust": r.get("platform", {}).get("tpm_trust"),
            "hardware_trust": r["verdicts"].get("hardware_trust")}
    return doc["verdict"], doc["checks"], {}


if sys.argv[1] == "--diff":
    (va, ca, _), (vb, cb, _) = load(sys.argv[2]), load(sys.argv[3])
    a = {c["id"]: (c["status"], c["detail"]) for c in ca}
    b = {c["id"]: (c["status"], c["detail"]) for c in cb}
    print(f"verdict {va['state']} {va['failing']} | {vb['state']} {vb['failing']}")
    same_status = all(a.get(i, ("-",))[0] == b.get(i, ("-",))[0] for i in set(a) | set(b))
    print(f"every check has the same status in both: {same_status} ({len(a)} / {len(b)} checks)")
    for i in sorted(set(a) | set(b)):
        if a.get(i) != b.get(i):
            sa, sb = a.get(i, ("absent", "")), b.get(i, ("absent", ""))
            print(f"  {i}: {sa[0]} -> {sb[0]}" + ("" if sa[0] != sb[0] else "  (detail text differs only)"))
    sys.exit(0)
v, checks, extra = load(sys.argv[1])
ids = sys.argv[2:] or ["MB-1", "MB-2", "K-1", "K-3", "K-6", "K-9", "IO-1", "PM-1", "TPM-1"]
print(f"verdict: {v['state']} failing={v['failing']} unverified={v['unverified']} {extra if extra else ''}")
by = {c["id"]: c for c in checks}
for i in ids:
    if i in by:
        print(f"  {i:6} {by[i]['status']:8} {by[i]['detail'][:170]}")
