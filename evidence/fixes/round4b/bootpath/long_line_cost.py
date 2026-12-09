"""What does a crafted, over-long measured kernel command line cost the appraisal? (found while bounding ima_seal_params(); every
line here is longer than the 2047 bytes the kernel keeps, so MB-2 must fail whatever else happens.)
usage: PYTHONPATH=<tree>/src python3 -B long_line_cost.py [tests-dir]   (CPU seconds, one fresh process per case, 120 s limit)"""
import subprocess
import sys
import time

CASES = {
    "initcall_blacklist=, 100,000 distinct names": lambda: "initcall_blacklist=" + ",".join(f"efi{i}" for i in range(100_000)),
    "50,000 x initcall_blacklist=x": lambda: " ".join(["initcall_blacklist=x"] * 50_000),
    "20,000 x kexec initcall + 20,000 x its sysctl": lambda: " ".join(["initcall_blacklist=kexec_core_sysctl_init"] * 20_000
                                                                        + ["sysctl.kernel.kexec_load_disabled=1"] * 20_000),
    "100,000 x a=b": lambda: " ".join(["a=b"] * 100_000),
    "50,000 x sysctl.kernel.yama.ptrace_scope=1": lambda: " ".join(["sysctl.kernel.yama.ptrace_scope=1"] * 50_000),
    "50,000 x mitigations=off": lambda: " ".join(["mitigations=off"] * 50_000),
    "50,000 x intel_iommu=off": lambda: " ".join(["intel_iommu=off"] * 50_000),
    "50,000 x --x (PID 1 words)": lambda: " ".join(["--x"] * 50_000),
    "lsm= with 200,000 names": lambda: "lsm=" + ",".join(["bpf"] * 200_000),
}


def one(name: str, tests: str) -> None:
    sys.path.append(tests)
    import test_bootpath_r4 as R4
    import test_ima_seal as S
    from tgos.eventlog import tcg
    from tgos.evidence import REQUIRED_BOUND_PCRS
    from tgos.policy import measured
    from tgos.policy.checks import EvalContext, RuntimeState, evaluate
    raw = R4.with_kargs(R4.PROT, CASES[name]())
    log = tcg.parse(raw)
    t0 = time.process_time()
    mb = measured.interpret(log, bound_pcrs=set(REQUIRED_BOUND_PCRS))
    t1 = time.process_time()
    checks = evaluate(mb, RuntimeState(), S.WK, EvalContext(mode="remote", log_bound=True, boot_seal="ok"))
    t2 = time.process_time()
    mb2 = next(c for c in checks if c.id == "MB-2")
    size = sum(len(c.detail) + len(c.remediation or "") for c in checks)
    print(f"log {len(raw) / 1e6:5.1f} MB: interpret {t1 - t0:6.1f} s, evaluate {t2 - t1:6.1f} s, text of all checks {size / 1e6:6.1f} MB, MB-2 {mb2.status}")


if __name__ == "__main__":
    tests_dir = sys.argv[1] if len(sys.argv) > 1 and not sys.argv[1].startswith("=") else "/srv/tgos-lab/repo/tests"
    if len(sys.argv) > 2:
        one(sys.argv[2], tests_dir)
    else:
        for case in CASES:
            try:
                r = subprocess.run([sys.executable, "-B", __file__, tests_dir, case], capture_output=True, text=True, timeout=120)
                out = r.stdout.strip() or r.stderr.strip().splitlines()[-1]
            except subprocess.TimeoutExpired:
                out = "STILL RUNNING AFTER 120 s"
            print(f"{case:48} {out}", flush=True)
