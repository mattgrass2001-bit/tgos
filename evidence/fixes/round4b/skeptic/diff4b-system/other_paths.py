"""Skeptic (diff4b-system), S4B-1 step 6: superlinear paths OTHER than the one the reviewer names, and what each candidate fix leaves open.
CPU seconds of one real Verifier.appraise(); one fresh process per row; every line is far longer than the 2,047 bytes the kernel keeps.
usage: PYTHONPATH=<tree>/src:<tree>/tests python3 -B other_paths.py LABEL SHAPE VM N"""
import sys

from s4b1_common import Bench

SHAPES = {
    "intel_iommu=off": lambda n: " ".join(["intel_iommu=off"] * n),                             # the reviewer's word
    "iommu": lambda n: " ".join(["iommu"] * n),                                                 # IO-1 only; cmd.protected per word
    "--x distinct": lambda n: " ".join(f"--x{i}" for i in range(n)),                            # K-6 only
    "initcall kexec, distinct": lambda n: " ".join(f"initcall_blacklist=kexec_core_sysctl_init.{i}" for i in range(n)),      # K-4: set(blocked) per word
    "mem + initcall": lambda n: " ".join([f"mem={i}" for i in range(n // 2)] + [f"initcall_blacklist=zz{i}" for i in range(n // 2)]),   # K-6: list membership
}
label, shape, vm, n = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
b = Bench()
try:
    dt, size, r = b.run(vm, SHAPES[shape](n))
    text = sum(len(c["detail"]) + len(c.get("remediation") or "") for c in r["checks"])
    mb2, k6, io1 = (next(c["status"] for c in r["checks"] if c["id"] == i) for i in ("MB-2", "K-6", "IO-1"))
    print(f"   {label:13} {vm:19} {shape:25} n={n:>9,} body {size / 1048576:5.2f} MiB  appraise {dt:7.2f} s CPU  text {text / 1e6:6.1f} MB  "
          f"MB-2 {mb2}, K-6 {k6}, IO-1 {io1}, verdict {r['verdicts']['eac_linux_v2_platform_requirements']['state']}", flush=True)
finally:
    b.close()
