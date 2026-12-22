"""Run from a worktree root: PYTHONPATH=src:tests python3 <this file>. Prints every leaf of one signed result (simulated TPM)."""
import json, tempfile
from pathlib import Path
import conftest  # noqa
import test_result_linkers as L
import test_ima_seal as seal
from tgos.tpm import ekcert
from tgos.verifier import service
work = Path(tempfile.mkdtemp())
tpm = L.QNTPM(work / "t")
log_bytes, ima_bytes, pcrs, body = seal.protected_boot()
trust = ekcert.TrustStore(); trust.add_file(tpm.ca_path, "virtual", label="x")
v = service.Verifier(trust, seal.WK, work / "a")
res = seal.appraise((tpm, v), "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=seal.protected_runtime(body))
for p, val in L.leaves(res):
    if not (p.startswith("checks[") and p.split("].")[1] in ("title","basis","remediation","requirement","id")):
        print(p, "=", str(val)[:200])
