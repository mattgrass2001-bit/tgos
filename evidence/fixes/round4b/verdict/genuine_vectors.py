"""Round 4b verdict: the genuine vectors keep their verdicts (real Verifier; only the TPM's key handling is simulated, VIRTUAL
anchor). Prints verdict, failing and unverified checks and every check status per vector.

usage (tgos-lab): PYTHONPATH=<tree>/src:/srv/tgos-lab/repo/tests python3 -B genuine_vectors.py
"""
import tempfile
from pathlib import Path

import test_bootpath_r4 as B
import test_ima_seal as S
import pm2_support as P
from tgos.tpm import ekcert
from tgos.verifier.service import Verifier

work = Path(tempfile.mkdtemp(prefix="gv-"))
tpm = S.SimTPM(work)
trust = ekcert.TrustStore()
trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
h = (tpm, Verifier(trust, S.WK, work / "state"))
EXPECTED = {"tgos-dev-protected": "met_on_virtual_tpm", "tgos-dev-general": "not_met", "fc45-generic": "not_met",
            "fc45-uki": "not_met", "fc45-mokmanager": "not_met"}
for vm, want in EXPECTED.items():
    for label, extra in (("0.1.1 agent (no PM-2 facts)", {}),) + ((("0.1.2 agent, honest PM-2 facts", P.enforcement_ok(
            B.runtime(vm)["proc_cmdline"])),) if vm == "tgos-dev-protected" else ()):
        res = S.appraise(h, vm, S.raw_log(vm), S.quoted_pcrs(vm), S.raw_ima(vm), runtime=dict(B.runtime(vm), **extra))
        v = res["verdicts"]["eac_linux_v2_platform_requirements"]
        assert v["state"] == want, (vm, v)
        print(f"{vm} [{label}]: {v['state']} failing={v['failing']} unverified={v['unverified']}")
        print("   " + " ".join(f"{c['id']}={c['status']}" for c in res["checks"]))
print("all genuine vectors keep their verdicts")
