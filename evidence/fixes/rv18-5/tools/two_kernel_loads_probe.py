"""Verdicts for the genuine protected boots with a second GRUB linux command (and kernel_cmdline) before the initrd.
Run from the repository with PYTHONPATH at the src/ to test: python3 two_kernel_loads_probe.py REPO"""
import sys
sys.path.insert(0, sys.argv[1] + "/tests")   # argv[1]: the repository
import test_ima_seal as S, test_bootpath_r4 as B
from tgos.eventlog import tcg
for vm in ("tgos-dev-protected", "tgos-0.1.8-protected"):
    raw = S.raw_log(vm)
    p8 = [e for e in tcg.parse(raw).by_pcr(8)]
    lin = next(e for e in p8 if e.data.startswith(b"grub_cmd: linux "))
    kc = next(e for e in p8 if e.data.startswith(b"kernel_cmdline: "))
    r = B.recs(raw)
    log = S.rewrite(raw, insert_before={lin.index: r[lin.index] + r[kc.index]})   # the same linux + cmdline twice
    c = B.local_checks(vm, log, S.WK)
    print(vm, {k: c[k].status for k in ("MB-2", "K-1", "K-6", "K-10")})
    print("   K-1:", c["K-1"].detail[:300])
