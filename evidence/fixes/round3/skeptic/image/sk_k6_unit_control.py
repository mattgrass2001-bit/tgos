#!/usr/bin/env python3
"""Skeptic (IMG-1, offline): which systemd/dracut unit-control words does the CURRENT measured-line policy flag on the
GENUINE TGOS 0.1.1 protected command line (tests/vectors/tgos-dev-protected, PCR 8 kernel_cmdline event)?
Pure policy functions only (kcmd.integrity_problems = the MB-2/IO-1 'clean line' input; kcmd.dangerous_params = K-6).
The full-Verifier result for systemd.mask is in rerun_r1_mask_lock_unseen.txt and live/attest-C.json. Run from the repo root:
    PYTHONPATH=src python3 evidence/fixes/round3/skeptic/image/sk_k6_unit_control.py
"""
from pathlib import Path

from tgos.eventlog import tcg
from tgos.policy import cmdline as kcmd
from tgos.policy.checks import EAC_V2_CHECKS

VEC = Path("tests/vectors/tgos-dev-protected")
log = tcg.parse(VEC.joinpath("eventlog.bin").read_bytes())
genuine = next(e.data.rstrip(b"\x00") for e in log.by_pcr(8) if e.data.startswith(b"kernel_cmdline: "))[len(b"kernel_cmdline: "):]
print(f"genuine measured protected line: {len(genuine)} bytes, protected={kcmd.parse(genuine).protected}, "
      f"integrity_problems={kcmd.integrity_problems(kcmd.parse(genuine))}, K-6 findings={kcmd.dangerous_params(kcmd.parse(genuine))}")
print(f"EAC v2 verdict rows: {EAC_V2_CHECKS} (K-6 is not one of them)\n")
WORDS = ["systemd.mask=tgos-protected-hardening.service", "systemd.mask=tgos-protected-sysctl.service",
         "rd.systemd.mask=tgos-protected-hardening.service", "systemd.unit=emergency.target", "systemd.wants=debug-shell.service",
         "systemd.run=/usr/bin/true", "systemd.setenv=X=1", "systemd.confirm_spawn=1", "systemd.service_watchdogs=0",
         "systemd.debug_shell=1", "rd.break", "init=/bin/bash"]
print(f"{'appended word':52} {'integrity_problems (MB-2/IO-1)':32} K-6 findings")
for w in WORDS:
    cmd = kcmd.parse(genuine + b" " + w.encode())
    ip, k6 = kcmd.integrity_problems(cmd), kcmd.dangerous_params(cmd)
    print(f"{w:52} {('NONE' if not ip else str(len(ip)) + ' problem(s)'):32} {'NONE (K-6 PASS)' if not k6 else k6[0][:70]}")
