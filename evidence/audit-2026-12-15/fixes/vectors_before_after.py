"""Every recorded vector in tests/vectors through the real Verifier (qualified signer enforced), printed as verdict,
hardware trust, quote state, seal state and every check's status: run once with the old and once with the fixed src/
and compare (the verifier fixes of the audit of 2026-12-15 must not change any of it).

Run from the repository root:  PYTHONPATH=src python3 evidence/audit-2026-12-15/fixes/vectors_before_after.py
Simulated part: the TPM's keys and signing (QNTPM from tests/test_protocol_hardening.py); the event log, IMA list, MOK
variables, quoted PCR values and, where recorded, the runtime facts are the vectors' own.
"""
from __future__ import annotations

import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tests"))

import test_protocol_hardening as ph   # noqa: E402

work = Path(tempfile.mkdtemp())
for vm in sorted(p.name for p in ph.VEC.iterdir() if p.is_dir() and (p / "quote.msg").exists()):
    tpm = ph.QNTPM(work / vm / "tpm")
    v = ph.verifier_for(tpm, work / vm / "state", qualified_signer="enforce")
    runtime = ph._vector_runtime(vm) if (ph.VEC / vm / "runtime.txt").exists() else None
    r = ph.appraise(v, tpm, vm, runtime=runtime)
    checks = " ".join(f"{c['id']}={c['status']}" for c in sorted(r["checks"], key=lambda c: c["id"]))
    print(f"{vm}: verdict={ph.verdict(r)} hardware_trust={r['verdicts']['hardware_trust']} quote_ok={r['quote']['ok']} "
          f"seal={r['boot']['boot_seal']['state']} runtime={'recorded' if runtime else 'none'}\n  {checks}")
