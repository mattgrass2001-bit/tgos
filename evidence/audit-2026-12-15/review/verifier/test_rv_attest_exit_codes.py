"""Reviewer: VER-4 says hostile answers end in exit 2 or 5, never 1 ('not met'). check_result_shape() accepts any str, so
a self-signed answer whose printed text holds an unpaired surrogate passes it and then cannot be written to stdout."""
import os
import subprocess
import sys
import tempfile

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
VERDICT = "verdicts.eac_linux_v2_platform_requirements"


@pytest.mark.parametrize("field", ["checks.0.detail", "checks.0.title", "disclaimer", "verifier.name",
                                   "platform.tpm_trust", f"{VERDICT}.note"])
def test_rv_unauthenticated_answer_with_an_unpaired_surrogate_never_exits_1(tmp_path, field):
    env = dict(os.environ, LANG="C.UTF-8", LC_ALL="C.UTF-8")
    env.pop("PYTHONIOENCODING", None)
    p = subprocess.run([sys.executable, os.path.join(HERE, "attest_surrogate.py"), field, str(tmp_path)],
                       env=env, capture_output=True, cwd=tempfile.gettempdir(), timeout=120)
    assert p.returncode in (2, 5), (p.returncode, p.stderr.decode(errors="replace")[-600:])


def test_rv_the_saved_unauthenticated_answer_then_crashes_tgos_status(tmp_path):
    """attest() saves an unauthenticated answer (authenticated=false) to latest.json before cmd_attest prints it; every
    later `tgos status` prints the saved verifier name and dies with a traceback (exit 1) until the next attestation."""
    env = dict(os.environ, LANG="C.UTF-8", LC_ALL="C.UTF-8")
    env.pop("PYTHONIOENCODING", None)
    script = os.path.join(HERE, "attest_surrogate.py")
    subprocess.run([sys.executable, script, "verifier.name", str(tmp_path)], env=env, capture_output=True, cwd=tempfile.gettempdir(),
                   timeout=120)
    assert (tmp_path / "state" / "attestation" / "latest.json").exists()
    p = subprocess.run([sys.executable, script, "verifier.name", str(tmp_path), "status"], env=env, capture_output=True,
                       cwd=tempfile.gettempdir(), timeout=120)
    assert b"Traceback" not in p.stderr, p.stderr.decode(errors="replace")[-400:]
