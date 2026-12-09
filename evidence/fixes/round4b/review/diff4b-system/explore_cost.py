"""Exploration: CPU and memory cost of evaluate() for crafted measured command lines. usage: PYTHONPATH=<tree>/src python3 -B explore_cost.py <tests-dir> CASE N"""
import resource, sys, time
sys.dont_write_bytecode = True
sys.path.append(sys.argv[1])
import test_bootpath_r4 as R4
import test_ima_seal as S
from tgos.eventlog import tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import measured
from tgos.policy.checks import EvalContext, RuntimeState, evaluate, eac_v2_verdict

CASES = {
    "iommu-same": lambda n: " ".join(["iommu"] * n),
    "iommu-distinct": lambda n: " ".join(f"iommu={i}" for i in range(n)),
    "intel_iommu=off-same": lambda n: " ".join(["intel_iommu=off"] * n),
    "nopti-distinct": lambda n: " ".join(f"nopti={i}" for i in range(n)),
    "mem-distinct": lambda n: " ".join(f"mem={i}" for i in range(n)),
    "kgdb-distinct": lambda n: " ".join(f"kgdb{i}" for i in range(n)),
    "dash-distinct": lambda n: " ".join(f"--{i}" for i in range(n)),
    "oneword-intel_iommu-elements": lambda n: "intel_iommu=" + ",".join(["off"] * n),
    "oneword-iommu-elements": lambda n: "iommu=" + ",".join(["off"] * n),
    "oneword-amd_iommu-elements": lambda n: "amd_iommu=" + ",".join(["off"] * n),
    "initcall-kexec-words": lambda n: " ".join(f"initcall_blacklist=kexec_core_sysctl_init.{i}" for i in range(n)),
    "initcall-kexec-oneword": lambda n: "initcall_blacklist=" + ",".join(f"kexec_core_sysctl_init.{i}" for i in range(n)),
    "initcall-iommu-oneword": lambda n: "initcall_blacklist=" + ",".join(f"iommu{i}" for i in range(n)),
    "initcall-distinct-words": lambda n: " ".join(f"initcall_blacklist=z{i}" for i in range(n)),
    "ima-words": lambda n: " ".join(f"ima_hash=z{i}" for i in range(n)),
    "driver_async": lambda n: " ".join(f"driver_async_probe=z{i}" for i in range(n)),
    "aslr-distinct": lambda n: " ".join(f"norandmaps{i}" for i in range(n)),
    "lockdown-distinct": lambda n: " ".join(f"lockdown={i}" for i in range(n)),
    "sysctl-distinct": lambda n: " ".join(f"sysctl.kernel.a{i}=1" for i in range(n)),
    "efi-distinct": lambda n: " ".join(f"efi=noruntime,{i}" for i in range(n)),
    "noefi-distinct": lambda n: " ".join(f"noefi={i}" for i in range(n)),
}
name, n = sys.argv[2], int(sys.argv[3])
base = R4.PROT if hasattr(R4, "PROT") else None
raw = R4.with_kargs(base, CASES[name](n))
log = tcg.parse(raw)
rss0 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
t0 = time.process_time()
mb = measured.interpret(log, bound_pcrs=set(REQUIRED_BOUND_PCRS))
t1 = time.process_time()
checks = evaluate(mb, RuntimeState(), S.WK, EvalContext(mode="remote", log_bound=True, boot_seal="ok"))
t2 = time.process_time()
size = sum(len(c.detail) + len(c.remediation or "") for c in checks)
rss1 = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
print(f"{name:32} n={n:7d} log {len(raw)/1e6:6.2f} MB interpret {t1-t0:6.2f} s evaluate {t2-t1:7.2f} s text {size/1e6:8.1f} MB "
      f"peak RSS +{(rss1-rss0)//1024} MiB verdict {eac_v2_verdict(checks)['state']}", flush=True)
