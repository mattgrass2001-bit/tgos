"""R04b: more measured weakenings of Protected Gaming Mode properties that K-6 does not count (same harness as R04:
genuine protected vector re-measured with the word appended, REAL Verifier, honest TGOS 0.1.2 agent).

  norandmaps                         mm: "Don't use address space randomization" = randomize_va_space 0 at boot (user ASLR
                                     off); K-6 counts nokaslr (kernel ASLR) but not this. K-8 (informational) sees only the
                                     attester-reported runtime value.
  sysctl.kernel.randomize_va_space=0 the same as a measured sysctl (cf. R01: PM-2 compares with the LAST measured value).
  lsm=<CONFIG_LSM without yama>      the kernel keeps the LAST lsm= (K-5 reads it the same way and only asks for bpf):
                                     Yama is not initialised, /proc/sys/kernel/yama/ptrace_scope does not exist, the measured
                                     sysctl.kernel.yama.ptrace_scope=1 fails ("parameter not found") - no ptrace restriction.
                                     An honest agent then reports the running value as missing (PM-2 UNKNOWN remotely).
"""
from __future__ import annotations

import dv_common as D
from dv_common import R

NOYAMA = "lsm=lockdown,integrity,selinux,bpf,landlock,ipe"
h = D.make_harness()
print(f"{'verdict':20} {'K-5':6} {'K-6':5} {'K-8':8} {'PM-2':8} word")
for extra, scalars in (("nokaslr", {}), ("norandmaps", {"randomize_va_space": 0}),
                       ("sysctl.kernel.randomize_va_space=0", {"randomize_va_space": 0}),
                       (NOYAMA, {"lsm": "lockdown,capability,integrity,selinux,bpf,landlock,ipe".split(","),
                                 "ptrace_scope": None})):
    rt = D.honest_remote_runtime(extra, **scalars)
    if extra == NOYAMA:      # honest agent: the yama sysctl file does not exist
        rt["sysctl_values"] = dict(rt["sysctl_values"], **{"kernel/yama/ptrace_scope": None})
    res = R.appraise_vector(h, extra, runtime=rt)
    c = {x["id"]: x for x in res["checks"]}
    print(f"{D.verdict_of(res)['state']:20} {c['K-5']['status']:6} {c['K-6']['status']:5} {c['K-8']['status']:8} "
          f"{c['PM-2']['status']:8} {extra}")
    if extra == NOYAMA:
        print(f"    PM-2 detail: {c['PM-2']['detail'][:300]}")
        # the same line when the attester (root) simply reports ptrace_scope 1 / omits PM-2
        rt2 = D.honest_remote_runtime(extra, lsm=rt["lsm"])
        res2 = R.appraise_vector(h, extra, runtime=rt2)
        c2 = {x["id"]: x for x in res2["checks"]}
        print(f"    attester reports the usual values: verdict={D.verdict_of(res2)['state']} K-6={c2['K-6']['status']} "
              f"PM-2={c2['PM-2']['status']}")
