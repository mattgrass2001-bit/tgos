"""Round-3 checks on the GENUINE vectors (real swtpm output from the lab VMs, incl. the real TGOS image tgos-dev-*):
(1) TPMS_ATTEST.qualifiedSigner of each genuine quote == QN(AK) under the EK per TPM 2.0 Part 1, and verify_quote with
    the qualified signer enforced accepts each genuine quote;
(2) the verdict of each genuine boot through the round-3 verifier with the qualified signer ENFORCED (the boot's log,
    IMA list, MOK variables, quoted PCRs and runtime.txt; signing simulated by tests/test_protocol_hardening.QNTPM).
usage: cd REPO && PYTHONPATH=src:tests python3 genuine_vectors.py"""
import tempfile
from pathlib import Path

import yaml

import test_protocol_hardening as T
from tgos.tpm import quote as q
from tgos.tpm import structures as s

print("# (1) qualifiedSigner of the genuine quotes")
for vm in T.GENUINE:
    d = T.VEC / vm
    ek, ak = s.parse_public((d / "ek.pub").read_bytes()), s.parse_public((d / "ak.pub").read_bytes())
    att = s.parse_attest((d / "quote.msg").read_bytes())
    pcrs = {int(k): int(v).to_bytes(32, "big") for k, v in yaml.safe_load((d / "quote.yaml").read_text())["pcrs"]["sha256"].items()}
    qn = s.ak_qualified_name_under_ek(ek, ak)
    res = q.verify_quote((d / "quote.msg").read_bytes(), (d / "quote.sig").read_bytes(), ak, (d / "nonce.bin").read_bytes(),
                         {"sha256": pcrs}, expected_qualified_signer=qn)
    print(f"{vm:19} qualifiedSigner {att.qualified_signer.hex()}  QN(EK->AK) {qn.hex()}  equal={att.qualified_signer == qn}"
          f"  verify_quote(enforced).ok={res.ok}  resetCount={att.clock_info.reset_count}")
print("\n# (2) verdicts with the qualified signer enforced")
for vm in T.GENUINE:
    tmp = Path(tempfile.mkdtemp())
    tpm = T.QNTPM(tmp / "t")
    v = T.verifier_for(tpm, tmp / "v", qualified_signer="enforce")
    r = T.appraise(v, tpm, vm, runtime=T._vector_runtime(vm))
    vd = r["verdicts"]["eac_linux_v2_platform_requirements"]
    c = T.by_id(r)
    print(f"{vm:19} verdict={vd['state']:19} failing={vd['failing']} unverified={vd.get('unverified')} "
          f"hardware_trust={r['verdicts']['hardware_trust']} seal={r['boot']['boot_seal']['state']} "
          f"qualifiedSigner matches={r['quote']['qualified_signer']['matches']} MB-3={c['MB-3']['status']}: {c['MB-3']['detail'][:70]}")
