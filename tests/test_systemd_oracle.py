"""E-244: K-6's systemd reading of the command line (cmdline.systemd_split()) against the systemd of the machine that runs the
tests, on random lines: evidence/fixes/cmdline-oracles/tools/systemd_oracle.py. systemd's own ConditionKernelCommandLine= is the
oracle, fed through $SYSTEMD_PROC_CMDLINE; `systemd-analyze condition` only evaluates, it changes nothing. Skipped where
systemd-analyze is missing (a container without systemd); the lab and the development PC have it."""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TOOL = REPO / "evidence/fixes/cmdline-oracles/tools/systemd_oracle.py"
needs_systemd = pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="no systemd-analyze on this machine")


def run(repo: Path, lines: str, seed: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-I", str(TOOL), str(repo), lines, seed], capture_output=True, text=True, timeout=600)


@needs_systemd
def test_systemd_split_agrees_with_the_real_systemd():
    r = run(REPO, "150", "7")
    assert r.returncode == 0 and " 0 mismatches" in r.stdout, r.stdout[-3000:] + r.stderr[-2000:]
    m = re.search(r"(\d+) conditions on 150 lines \((\d+) true\)", r.stdout)
    assert m and int(m.group(1)) >= 600 and int(m.group(2)) >= 100, r.stdout[-500:]      # review RV44-5: not a vacuous run


@needs_systemd
def test_the_oracle_sees_a_wrong_split(tmp_path):
    """Review RV44-4: with a quote that opens only at the start of a word, the same run reports mismatches."""
    shutil.copytree(REPO / "src", tmp_path / "src")
    f = tmp_path / "src/tgos/policy/cmdline.py"
    old = "            elif c in \"'\\\"\":\n                quote = c"
    text = f.read_text()
    assert text.count(old) == 1
    f.write_text(text.replace(old, "            elif c in \"'\\\"\" and not word:\n                quote = c"))
    r = run(tmp_path, "40", "7")
    assert r.returncode == 1 and "MISMATCH" in r.stdout, r.stdout[-2000:] + r.stderr[-1000:]
