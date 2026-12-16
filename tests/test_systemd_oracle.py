"""E-244: K-6's systemd reading of the command line (cmdline.systemd_split()) against the systemd of the machine that runs the
tests, on random lines: evidence/fixes/cmdline-oracles/tools/systemd_oracle.py. systemd's own ConditionKernelCommandLine= is the
oracle, fed through $SYSTEMD_PROC_CMDLINE; `systemd-analyze condition` only evaluates, it changes nothing. Skipped where
systemd-analyze is missing (a container without systemd); the lab and the development PC have it."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "evidence/fixes/cmdline-oracles/tools/systemd_oracle.py"


@pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="no systemd-analyze on this machine")
def test_systemd_split_agrees_with_the_real_systemd():
    r = subprocess.run([sys.executable, "-I", str(TOOL), str(REPO), "150", "7"], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0 and " 0 mismatches" in r.stdout, r.stdout[-3000:] + r.stderr[-2000:]
