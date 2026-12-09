"""Prover (round 4b): what does a crafted, over-long measured kernel command line cost evaluate()? (bootpath engineer's open item,
extended: distinct words, so that no de-duplication helps, and the K-4 and K-6 code paths, not only IO-1's.)

Every line is longer than the 2047 bytes the kernel keeps, so MB-2 fails whatever happens; the question is only the CPU time one
request can take while it holds one of the verifier's two appraisal slots (there is no time limit on an appraisal).
usage: PYTHONPATH=<tree>/src python3 -B line_cost.py          (CPU seconds, one fresh process per case and size, 60 s limit)
"""
import subprocess
import sys
import time

CASES = {
    "intel_iommu=off (same word)": lambda n: ["intel_iommu=off"] * n,
    "intel_iommu=off<i> (IO-1, K-6)": lambda n: [f"intel_iommu=off{i}" for i in range(n)],
    "nopti=<i> (K-6)": lambda n: [f"nopti={i}" for i in range(n)],
    "mem=<i> (K-6, counted since round 2)": lambda n: [f"mem={i}" for i in range(n)],
    "--x<i> (K-6, protected line)": lambda n: [f"--x{i}" for i in range(n)],
    "initcall_blacklist=kexec_core_sysctl_init.<i> (K-4)": lambda n: [f"initcall_blacklist=kexec_core_sysctl_init.{i}" for i in range(n)],
    "initcall_blacklist=<n names kexec_core_sysctl_init.<i>> (K-4)": lambda n: [
        "initcall_blacklist=" + ",".join(f"kexec_core_sysctl_init.{i}" for i in range(n))],
    "initcall_blacklist=iommu<i> (IO-1, K-6)": lambda n: [f"initcall_blacklist=iommu{i}" for i in range(n)],
    "sysctl..k<i>=1 (clean-line rule)": lambda n: [f"sysctl..k{i}=1" for i in range(n)],
}
SIZES = (1000, 2000, 4000, 16000)


def one(name: str, n: int) -> None:
    sys.path.append("/srv/tgos-lab/repo/tests")
    import test_bootpath_r4 as R4
    import test_ima_seal as S
    from tgos.eventlog import tcg
    from tgos.evidence import REQUIRED_BOUND_PCRS
    from tgos.policy import measured
    from tgos.policy.checks import EvalContext, RuntimeState, evaluate
    raw = R4.with_kargs(R4.PROT, " ".join(CASES[name](n)))
    log = tcg.parse(raw)
    mb = measured.interpret(log, bound_pcrs=set(REQUIRED_BOUND_PCRS))
    t = time.process_time()
    checks = {c.id: c for c in evaluate(mb, RuntimeState(), S.WK, EvalContext(mode="remote", log_bound=True, boot_seal="ok"))}
    text = sum(len(c.detail) + len(c.remediation or "") for c in checks.values())
    print(f"{time.process_time() - t:.2f} s ({len(raw) / 1e6:.2f} MB log, {text / 1e6:.1f} MB text, MB-2 {checks['MB-2'].status})")


if __name__ == "__main__":
    if len(sys.argv) > 2:
        one(sys.argv[1], int(sys.argv[2]))
        sys.exit()
    import tgos
    print(f"# {time.strftime('%FT%TZ', time.gmtime())} tree: {tgos.__file__}")
    for case in CASES:
        row, over = [], False
        for n in SIZES:
            if over:
                row.append(f"n={n}: not run")
                continue
            try:
                r = subprocess.run([sys.executable, "-B", __file__, case, str(n)], capture_output=True, text=True, timeout=60)
                row.append(f"n={n}: " + (r.stdout.strip() or (r.stderr.strip().splitlines() or ["?"])[-1])[:90])
            except subprocess.TimeoutExpired:
                row.append(f"n={n}: STILL RUNNING AFTER 60 s")
                over = True
        print(f"{case}\n    " + "\n    ".join(row), flush=True)
