"""Prover: step 5 of the round-3 reviewer's ff_ekchain.py (TPM-1 for a TPM whose EK chain is incomplete), which the
re-run of the unmodified script no longer reaches (its step 4 expects the CSME intermediate among the SKIPPED ones, and
round 4 now uses it). Same EvalContext as the reviewer's, plus two controls."""
from tgos.policy.checks import EvalContext, REMEDIATION, evaluate
from tgos.policy.wellknown import WellKnownKeys

cases = {
    'reviewer: AK bound, quote ok, EK chain incomplete': dict(ek_ok=False, ak_bound=True, quote_ok=True,
        tpm_detail='no trusted issuer found for OU=OnDie CA CSME Intermediate CA,CN=www.intel.com'),
    'EK certificate does not match the TPM': dict(ek_ok=False, ak_bound=True, quote_ok=True,
        tpm_detail='EK certificate public key does not match the TPM EK'),
    'control: the TPM did not answer (AK not bound, no quote)': dict(ek_ok=False, ak_bound=False, quote_ok=False,
        tpm_detail=''),
}
for label, kw in cases.items():
    ctx = EvalContext(mode='remote', tpm_trust='untrusted', **kw)
    t = next(c for c in evaluate(None, None, WellKnownKeys.load(), ctx) if c.id == 'TPM-1')
    print(f'--- {label}\n    status={t.status}\n    remediation={t.remediation!r}\n    is REMEDIATION[tpm] (Enable the TPM): {t.remediation == REMEDIATION["tpm"]}')
