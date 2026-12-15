"""Every TCG measurement log in tests/vectors and evidence/ read by measured.interpret(): its PCR 2 and PCR 4 extensions, and those on
Microsoft's dbx list (MeasuredBoot.dbx_revoked, D-078). Run from the repository root: python3 evidence/dbx-verifier/lab-logs.py"""
import collections, os, sys
sys.path.insert(0, "src")
from tgos.eventlog import tcg
from tgos.policy import measured
from tgos.status import dbxlist
n, pcr, hits = 0, collections.Counter(), []
for base in ("tests/vectors", "evidence"):
    for dp, dn, fn in sorted(os.walk(base)):
        for f in sorted(fn):
            p = os.path.join(dp, f)
            if os.path.getsize(p) > 4_000_000:
                continue
            raw = open(p, "rb").read()
            if b"Spec ID Event03" not in raw[:200]:
                continue
            try:
                log = tcg.parse(raw)
            except Exception:
                continue
            n += 1
            for e in log.events:
                if e.pcr in measured.DBX_PCRS and e.type != tcg.EV_NO_ACTION:
                    pcr[f"PCR {e.pcr} {e.type_name}"] += 1
            hits += [(p, r.pcr, r.index, r.sha256) for r in measured.interpret(log).dbx_revoked]
print(f"{n} logs; Microsoft's list as of {dbxlist.LIST_DATE}, {len(measured.DBX_REVOKED)} hashes")
for k, v in sorted(pcr.items()):
    print(f"  {v:4d} {k}")
print(f"on the list: {len(hits)}", *hits, sep="\n  ")
