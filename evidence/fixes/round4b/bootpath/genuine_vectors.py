"""Verdict and failing checks of every genuine vector (its own event log, IMA list, MOK variables, PCRs and runtime.txt) through
the real Verifier (only the TPM's keys are simulated: VIRTUAL anchor). PYTHONPATH=<tree>/src python3 -B genuine_vectors.py"""
import hashlib
import sys
import tempfile
from pathlib import Path

REPO = Path("/srv/tgos-lab/repo")
sys.path.append(str(REPO / "tests"))
import tgos  # noqa: E402
import test_ima_seal as S  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402

work = Path(tempfile.mkdtemp(prefix="gv-"))
tpm = S.SimTPM(work)
trust = ekcert.TrustStore()
trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
h = (tpm, Verifier(trust, S.WK, work / "state"))
code = Path(tgos.__file__).resolve().parent
print(f"# {code} " + " ".join(f"{n}:{hashlib.sha256((code / 'policy' / n).read_bytes()).hexdigest()[:8]}" for n in ("checks.py", "cmdline.py", "measured.py")))
for d in sorted((REPO / "tests/vectors").iterdir()):
    if not (d / "quote.msg").exists():
        continue
    kernel, cmdline, lockdown, lsm = ((d / "runtime.txt").read_text().splitlines() + [""] * 4)[:4]
    rt = {"kernel_release": kernel, "proc_cmdline": cmdline, "lockdown": lockdown.split("[", 1)[1].split("]", 1)[0], "lsm": lsm.split(","),
          "virtualization": "kvm"}
    res = S.appraise(h, d.name, S.raw_log(d.name), S.quoted_pcrs(d.name), S.raw_ima(d.name), runtime=rt)
    v = res["verdicts"]["eac_linux_v2_platform_requirements"]
    print(f"{d.name:20} {v['state']:19} failing={','.join(v['failing']) or '-':34} unverified={','.join(v['unverified']) or '-':8} seal={res['boot']['boot_seal']['state']}")
