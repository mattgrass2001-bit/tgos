"""FF3-2, verdict part (TPM-1 remediation): section 5 of evidence/fixes/round3/review/falsefail/ff_ekchain.py, unchanged
in substance. ff_ekchain.py itself no longer reaches it on the current tree: the protocol engineer's round-4 trust-store
change completes the Tiger Lake chain, so its 'skipped intermediate' section raises KeyError (ff_ekchain-current.txt).
The policy question stays: what does TPM-1 tell a user whose TPM answered (AK bound, quote verified) when the EK chain
is incomplete? Plus the protocol engineer's richer tpm_detail and the two controls.
Run inside tgos-lab:  cd /srv/tgos-lab/repo && PYTHONPATH=<src> python3 evidence/fixes/round4/verdict/repro/ff3_2_tpm1_remediation.py
"""
from tgos.policy.checks import REMEDIATION, EvalContext, evaluate
from tgos.policy.wellknown import WellKnownKeys

CASES = {
    "round-3 repro (ff_ekchain.py section 5)": dict(ek_ok=False, ak_bound=True, quote_ok=True,
                                                     tpm_detail="no trusted issuer found for OU=OnDie CA CSME "
                                                                "Intermediate CA,CN=www.intel.com"),
    "round-4 verifier detail (service.tpm_detail)": dict(ek_ok=False, ak_bound=True, quote_ok=True,
                                                          tpm_detail="TPM: INTC Intel PTT. EK certificate chain not "
                                                                     "established: no trusted issuer found for CN=www."
                                                                     "intel.com,OU=OnDie CA CSME Intermediate CA"),
    "control: EK certificate of another TPM": dict(ek_ok=False, ak_bound=True, quote_ok=True,
                                                   tpm_detail="TPM: X. EK certificate chain not established: EK "
                                                              "certificate public key does not match the TPM's "
                                                              "endorsement key"),
    "control: AK not proven (no TPM answer)": dict(ek_ok=False, ak_bound=False, quote_ok=False, tpm_detail=""),
}
for label, kw in CASES.items():
    ctx = EvalContext(mode="remote", tpm_trust="untrusted", **kw)
    tpm1 = next(c for c in evaluate(None, None, WellKnownKeys.load(), ctx) if c.id == "TPM-1")
    print(f"== {label}\n  status={tpm1.status}\n  remediation={tpm1.remediation!r}\n"
          f"  is REMEDIATION['tpm'] ('Enable the TPM ...'): {tpm1.remediation == REMEDIATION['tpm']}")
