"""Every TCG measurement log in tests/vectors and evidence/ read by measured.interpret(): its PCR 2 and PCR 4 extensions, and those on
Microsoft's dbx list (MeasuredBoot.dbx_revoked, D-078). Run from the repository root: python3 evidence/dbx-verifier/lab-logs.py

Counted by distinct content (independent review, record item 1): the same log is saved in several places, and some logs are only in
evidence JSON, as base64. Both kinds are read: files that are logs, and base64 strings in JSON files that decode to one."""
import base64, collections, hashlib, os, re, sys
sys.path.insert(0, "src")
from tgos.eventlog import tcg
from tgos.policy import measured
from tgos.status import dbxlist

files, embedded, logs, hits, from_files = 0, 0, {}, [], set()
for base in ("tests/vectors", "evidence"):
    for dp, dn, fn in sorted(os.walk(base)):
        dn.sort()
        for f in sorted(fn):
            p = os.path.join(dp, f)
            if os.path.getsize(p) > 40_000_000:
                continue
            raw = open(p, "rb").read()
            found = [raw] if b"Spec ID Event03" in raw[:200] else []
            files += bool(found)
            if p.endswith(".json"):
                more = [b for m in re.finditer(rb'"([A-Za-z0-9+/=]{200,})"', raw)
                        for b in [base64.b64decode(m.group(1), validate=False)] if b"Spec ID Event03" in b[:200]]
                embedded += len(more)
                found += more
            for c in found:
                try:
                    log = tcg.parse(c)
                except tcg.EventLogError:
                    continue
                key = hashlib.sha256(c).hexdigest()
                if c is raw:
                    from_files.add(key)
                if key not in logs:
                    logs[key] = log
                    hits += [(p, r.pcr, r.index, r.sha256) for r in measured.interpret(log).dbx_revoked]

events, digests = collections.Counter(), collections.defaultdict(set)
for log in logs.values():
    for e in log.events:
        if e.pcr in measured.DBX_PCRS and e.type != tcg.EV_NO_ACTION:
            events[f"PCR {e.pcr} {e.type_name}"] += 1
            digests[f"PCR {e.pcr} {e.type_name}"].add(e.digests.get("sha256", b"").hex())
print(f"{files} files that are logs ({len(from_files)} distinct) and {embedded} logs embedded as base64 in JSON "
      f"({len(set(logs) - from_files)} of them in no file): {len(logs)} distinct logs")
print(f"Microsoft's list as of {dbxlist.LIST_DATE}, {len(measured.DBX_REVOKED)} hashes")
print("PCR 2 and PCR 4 extensions of the distinct logs (events, distinct SHA-256 digests):")
for k in sorted(events):
    print(f"  {events[k]:4d} {len(digests[k]):3d} {k}")
print(f"on the list: {len(hits)}", *hits, sep="\n  ")
