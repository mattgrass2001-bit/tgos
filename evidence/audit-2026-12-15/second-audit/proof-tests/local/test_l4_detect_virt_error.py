"""L-4: when systemd-detect-virt runs but fails, `tgos status` reports "none" (bare metal) and skips its own fallback.

`collectors.detect_virtualization` returns `out.stdout.strip() or "none"`. systemd-detect-virt prints nothing and exits with
a failure code when its detection fails (systemd's run(): `return log_error_errno(v, "Failed to check for
virtualization: %m")`; for example a DMI file that cannot be read for a reason other than ENOENT). The CPU's hypervisor
flag, the fallback INV-03 describes, is consulted only when the program cannot be started at all. So inside a VM whose
CPU shows the hypervisor flag, a failing systemd-detect-virt gives TPM-1 PASS instead of WARN: `met` instead of
`met_on_virtual_tpm`. No unprivileged way to make the program fail was found (THEORETICAL trigger); the fault is the
mapping of an error to "none".
"""
from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

import tgos
from tgos.policy.checks import EvalContext, RuntimeState, evaluate
from tgos.policy.wellknown import WellKnownKeys
from tgos.status import collectors

REPO = Path(tgos.__file__).resolve().parents[2]
VM_CPUINFO = "processor\t: 0\nvendor_id\t: GenuineIntel\nflags\t\t: fpu vme de pse tsc msr hypervisor smep smap\n"


def _stub(tmp_path: Path, monkeypatch, script: str) -> None:
    d = tmp_path / "bin"
    d.mkdir()
    f = d / "systemd-detect-virt"
    f.write_text("#!/bin/sh\n" + script + "\n")
    f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    monkeypatch.setenv("PATH", f"{d}{os.pathsep}{os.environ.get('PATH', '')}")
    real_read = collectors._read
    monkeypatch.setattr(collectors, "_read",
                        lambda p, binary=False: VM_CPUINFO if str(p) == "/proc/cpuinfo" else real_read(p, binary))


def _tpm1(virt: str) -> str:
    rt = RuntimeState(tpm_present=True, tpm_version=2, virtualization=virt)
    checks = evaluate(None, rt, WellKnownKeys.load(), EvalContext(mode="local"))
    return next(c.status for c in checks if c.id == "TPM-1")


def test_l4_control_a_detected_vm_warns(tmp_path, monkeypatch):
    """Control (passes): systemd-detect-virt prints 'kvm' -> TPM-1 WARN."""
    _stub(tmp_path, monkeypatch, "echo kvm; exit 0")
    assert collectors.detect_virtualization() == "kvm"
    assert _tpm1("kvm") == "warn"


def test_l4_a_failing_systemd_detect_virt_in_a_vm_is_read_as_bare_metal(tmp_path, monkeypatch):
    _stub(tmp_path, monkeypatch, 'echo "Failed to check for virtualization: Input/output error" >&2; exit 1')
    virt = collectors.detect_virtualization()
    status = _tpm1(virt)
    assert virt != "none" and status == "warn", (
        f"systemd-detect-virt failed (exit 1, no output) on a CPU with the hypervisor flag; tgos status says "
        f"virtualization={virt!r} and TPM-1 is {status.upper()} (a VM's TPM counted as physical: met, not met_on_virtual_tpm)")
