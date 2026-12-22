"""Q1: the same random inputs through one version of the code; compare with c_cmp.py. RS_SRC picks the version."""
import json, random, sys
from h import *
import tgos.policy.posture as ps
R = random.Random(int(sys.argv[2]) if len(sys.argv) > 2 else 476)      # N [SEED]
N = int(sys.argv[1])
P = lambda *a: R.choice(a)
DEV = ["1002.0300.1022.ivhd.f.amdgpu.1", "1002.0300.1022.ivhd.f.-.0", "1002.0380.root.ivhd.-.radeon.1", "8086.0200.root.dmar.f.e1000e.0",
       "1002.0300.1002.ivhd.f.amdgpu.1", "1002.0300.1022.ivhd.r.amdgpu.1", "1002.0300.1022.ivhd.f.vfio-pci.0", "?.0300.1022.ivhd.f.amdgpu.1"]
def rword():
    if R.random() < .06: return P(None, "tgos-posture:unreadable", "tgos-posture:v3;lockdown=none", "tgos-posture:v2;lockdown=none")
    ident = P(0, 0, 0, 1, 1, 2)
    kinds = {"DMA": P(3, 6, 20), **({"DMA-FQ": 2} if R.random() < .1 else {}), **({"blocked": 1} if R.random() < .3 else {}),
             **({"identity": ident} if ident else {}), **({P("unknown", "unmanaged"): 1} if R.random() < .1 else {})}
    g = P(*[",".join(f"{k}:{n}" for k, n in kinds.items())] * 8, "none", "?")
    if g == "?": i = "?"
    elif g == "none" or not ident: i = "none"
    else: i = P(",".join(P(*DEV) for _ in range(ident)), ",".join(P(*DEV) for _ in range(ident)), "?")
    f = dict(lockdown=P("integrity", "integrity", "integrity", "none", "confidentiality", "?"),
             lsm=P(*["lockdown,capability,yama,selinux,bpf"] * 4, "lockdown,selinux", "?"), sig_enforce=P("Y", "N", "N", "?"),
             kexec_load_disabled=P("1", "1", "1", "0", "?"), iommus=P("1", "2", "2", "0", "?"), groups=g,
             no_group=P("none", "none", "0806:1,0600:1", "0200:1", "?"))
    v1 = "tgos-posture:v1;" + ";".join(f"{k}={v}" for k, v in f.items())
    if R.random() < .1: return v1
    return v1.replace(":v1;", ":v2;") + f";kernel={P('7.3.6-ogc4.1', '7.4.0-x', '8.0.1', '?')};mem_encrypt={P('0', '0', '0', '1', '?')};identity={i}"
def rwords():
    w = rword(); pin = P(*[T.PIN] * 6, "tgos-deployment:composefs:cfs-sha256:" + T.CFS, "tgos-deployment:unpinned:init", "tgos-deployment:unpinned:rawio", "tgos-deployment:unpinned:new")
    b = boot(w, pin)
    k = R.random()
    if k < .04: b = b[:1] + b[2:] + ([w] if w else [])
    elif k < .08: b.insert(3, "tgos-emergency")
    elif k < .12: b = b[:P(2, 3, 4)]
    elif k < .15: b.append("x")
    return b
OFF = [[], [], [], [], ["SYSTEMD_FORCE_MEASURE=0"], ["nokaslr"], ["mem_encrypt=on"], ["iommu=pt"], ["lockdown=confidentiality"], ["x=\xff"], ["bootconfig"], ["initcall_blacklist=kexec_core_sysctl_init"], ["amd_iommu=off"]]
DROP = [None] * 6 + ["sysctl.kernel.kexec_load_disabled=1", "lockdown=integrity", "amd_iommu=force_isolation", "intel_iommu=on", "tgos.mode=protected", "iommu.strict=1"]
for n in range(N):
    drop = P(*DROP)
    argv = [a for a in T.ARGV if a != drop and not (drop is None and False)] + P(*OFF)
    rt = {}
    if R.random() < .5:
        rt = {k: v for k, v in dict(lockdown=P("integrity", "none", "confidentiality", None), lsm=P(["bpf"], ["selinux"], []),
              kexec_load_disabled=P(1, 0, None), sig_enforce=P(True, False, None), tainted=P(0, 1 << 13), iommu_groups=P(0, 6, None),
              iommu_domain_types=P(["DMA"] * 6, ["DMA", "identity"], []), dmar_or_ivrs_present=P(True, False, None), chassis_type=P(3, 11)).items() if R.random() < .4}
    kw = {}
    if R.random() < .15: kw["log_bound"] = False
    if R.random() < .15: kw["boot_seal"] = P("mismatch", "missing", "no-ima-evidence", None)
    if R.random() < .15: kw["treat_as_handheld"] = P(True, False)
    if R.random() < .06: kw["pins"] = False
    if R.random() < .05: kw["pcr11"] = P(None, bytes(32))
    if R.random() < .05: kw["pcr11_log"] = None
    if R.random() < .05: kw["log_bound"], kw["log_gap"] = False, (P(1, 5, 6),)
    if R.random() < .08: kw["bound"] = P(set(), {4, 7, 8, 14}, set(T.REQUIRED_BOUND_PCRS) - {9})
    mode = P("remote", "remote", "remote", "local")
    if mode == "remote" and R.random() < .1: kw["tpm_trust"] = P("virtual", "untrusted")
    words = rwords()
    try: by, v, cl = ap(words, mode=mode, argv=argv, rt=rt, **kw)
    except Exception as e:
        print(json.dumps({"n": n, "error": repr(e)})); continue
    print(json.dumps({"n": n, "in": [words, argv[len(T.ARGV) - 1:], drop, rt, {k: str(x) for k, x in kw.items()}, mode], "v": v, "checks": [c.to_dict() for c in cl]}))
