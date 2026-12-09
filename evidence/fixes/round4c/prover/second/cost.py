#!/usr/bin/env python3
"""Prover (round 4c, second proof): appraisal cost of a crafted long measured line is bounded in time, memory and text
(D4BP-3, S4B-1), independent of the engineer. In-process real evaluate(); peak RSS via ru_maxrss. parse() cuts a line to
LINE_LIMIT, so every K-6 helper (including log_address_findings) is bounded whatever the shape.
usage (tgos-lab): PYTHONPATH=<tree>/src:<repo>/tests python3 -B cost.py"""
import resource
import time
from pathlib import Path

from tgos.policy import cmdline as kcmd, measured
from tgos.policy.checks import EvalContext, RuntimeState, eac_v2_verdict, evaluate
import test_ima_seal as S

MARK = "tgos.mode=protected"
print(f"# cmdline.py {Path(kcmd.__file__).resolve()}  LINE_LIMIT={kcmd.LINE_LIMIT}")
for label, unit, mib in [("intel_iommu=off (S4B-1)", "intel_iommu=off", 11), ("earlyprintk mmio (my finding shape)", "earlyprintk=xmmio32,0x1000", 11),
                         ("bare 'a'", "a", 20)]:
    body = (unit + " ") * ((mib << 20) // (len(unit) + 1))
    t = time.process_time()
    cmd = kcmd.parse("(hd0)/vmlinuz root=UUID=x " + body + " " + MARK)
    mb = measured.MeasuredBoot(secure_boot=True, bootloader="grub"); mb.kernel_cmdline = cmd
    checks = list(evaluate(mb, RuntimeState(), S.WK, EvalContext(mode="remote", log_bound=True, boot_seal="ok")))
    dt = time.process_time() - t
    rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
    text = sum(len(c.detail) + len(c.remediation or "") for c in checks)
    v = eac_v2_verdict(checks)
    print(f"  {label:38} line~{mib}MiB  data={len(cmd.data)}B  CPU {dt:5.2f}s  peakRSS {rss:6.0f}MiB  resulttext {text:6d}B  {v['state']} failing={v['failing']}")
