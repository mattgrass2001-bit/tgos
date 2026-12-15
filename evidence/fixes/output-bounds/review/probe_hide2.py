"""Reviewer probe: 30 distinct revoked digests (30 distinct problem kinds) before one different problem.
Run: PYTHONPATH=src:tests python3 evidence/fixes/output-bounds/review/probe_hide2.py"""
import sys, json
sys.path.insert(0, "tests")
import test_dbx_verdict as T, test_ima_seal as S
from tgos.eventlog import tcg
from tgos.status import dbxlist
from tgos.policy import measured
base = T.protected_log()
digs = [h for hs in dbxlist.X64.values() for h in hs][:30]
revoked = b"".join(T.record(4, T.EV_APP, b"", h) for h in digs)
other = S.tcg_event(4, tcg.EV_EFI_ACTION, b"Returning from EFI Application from Boot Option")
raw = S.rewrite(base, insert_before={31: revoked}) + other    # 30 revoked images before shim, one flood-kind action after the kernel
c, v = T.appraise(raw)
for cid in ("MB-2", "K-1"):
    pr = c[cid].evidence["boot_path"]["problems"]
    print(cid, c[cid].status, "kinds listed", len(pr), "last item:", pr[-1][:100])
    print("   detail has 'more problems of':", "more problems of" in c[cid].detail or "more reasons of" in c[cid].detail, len(c[cid].detail))
print(v["state"], "revoked digests named in K-1 detail:", sum(h in c["K-1"].detail for h in digs), "of", len(digs))
full = measured.tgos_boot_path(measured.interpret(tcg.parse(raw), bound_pcrs={0,1,2,3,4,5,6,7,8,9}), T.WK.shims)
print("whole problems list:", len(full.problems))
