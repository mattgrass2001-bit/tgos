"""Reviewer probe: can 25 distinct junk kinds push a real problem out of the named kinds?
Run: PYTHONPATH=src:tests python3 evidence/fixes/output-bounds/review/probe_hide.py"""
import sys
sys.path.insert(0, "tests")
import test_dbx_verdict as T, test_ima_seal as S
from tgos.eventlog import tcg
base = T.protected_log()
def junk(n): return b"".join(S.tcg_event(4, tcg.EV_EFI_ACTION, b"Returning from EFI Application from Boot Option %d" % i) for i in range(n))
important = T.record(4, T.EV_APP, b"", T.X64_SHIM)      # a revoked image after the kernel
important2 = T.record(4, T.EV_APP, b"\x7f\xff\x04\x00", T.GRUB_83)
for label, raw in (("no junk", base + important), ("25 junk kinds then the revoked app", base + junk(25) + important),
                   ("5 junk kinds then the revoked app", base + junk(5) + important)):
    c, v = T.appraise(raw)
    for cid in ("MB-2", "K-1"):
        txt = c[cid].detail + str(c[cid].evidence)
        print(f"{label:40} {cid} state={c[cid].status} revoked-named={T.PHRASE in txt} apps-after-kernel-named={'after the kernel' in txt} remedy-len={len(c[cid].remediation)}")
    import json
    print("   problems:", [p[:90] for p in c["K-1"].evidence["boot_path"]["problems"]][-3:])
