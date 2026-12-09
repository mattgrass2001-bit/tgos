"""The genuine fc45-mokmanager vector (and fc45-generic for comparison) through the REAL Verifier, as the genuine-vector
tests do (tests/test_protocol_hardening.py: simulated keys sign a quote over the vector's genuine PCRs; runtime.txt).
Run: cd <tree> && PYTHONPATH=src python3 evidence/fixes/round4/bootpath/r4b/probe_mokmanager_vector.py"""
import sys
import tempfile
from pathlib import Path

import tgos

TREE = Path(tgos.__file__).resolve().parents[2]
sys.path.insert(0, str(TREE / "tests"))
import test_ima_seal as S  # noqa: E402
from tgos.tpm import ekcert  # noqa: E402
from tgos.verifier.service import Verifier  # noqa: E402

VEC = TREE / "tests" / "vectors"


def runtime(vm):
    kernel, cmdline, lockdown, lsm = (VEC / vm / "runtime.txt").read_text().splitlines()[:4]
    level = lockdown.split("[", 1)[1].split("]", 1)[0] if "[" in lockdown else None
    return {"kernel_release": kernel, "proc_cmdline": cmdline, "lockdown": level, "lsm": lsm.split(","),
            "virtualization": "kvm"}


print(f"tgos from {Path(tgos.__file__).parent}")
for vm in ("tgos-dev-protected", "tgos-dev-general", "fc45-generic", "fc45-uki", "fc45-mokmanager"):
    if not (VEC / vm).exists():
        print(f"--- {vm}: not in this tree")
        continue
    work = Path(tempfile.mkdtemp(prefix="probe-mm-"))
    tpm = S.SimTPM(work)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    v = Verifier(trust, S.WK, work / "state")
    res = S.appraise((tpm, v), vm, S.raw_log(vm), S.quoted_pcrs(vm), S.raw_ima(vm), runtime=runtime(vm))
    verdict = res["verdicts"]["eac_linux_v2_platform_requirements"]
    print(f"--- {vm}: VERDICT {verdict['state']} failing={verdict['failing']} seal={res['boot']['boot_seal']['state']} "
          f"quote_ok={res['quote']['ok']}")
    for c in res["checks"]:
        if c["id"] in ("MB-1", "MB-2", "SB-1", "SB-2", "SB-3", "K-1"):
            print(f"    {c['id']} {c['status']}: {c['detail'][:330]}")
