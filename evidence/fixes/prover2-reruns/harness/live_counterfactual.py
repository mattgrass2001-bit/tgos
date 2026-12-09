"""Counterfactual on LIVE evidence (read-only): re-appraise the evidence bundles the lab verifier stored for the live
sessions with the verifier's own steps (replay, PCR 10 from the IMA list, quote signature + PCR digest, interpret,
evaluate), once with the real IMA boot_aggregate seal state and once with the seal forced to 'ok' - i.e. what the verifier
would have said without the seal. The live nonce check already passed in the real session; here the nonce is taken from
the quote's extraData. usage: live_counterfactual.py SESSION_ID..."""
import glob
import json
import sys

sys.path.insert(0, "/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/"
                   "9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569/src")
from tgos.eventlog import tcg  # noqa: E402
from tgos.evidence import REQUIRED_BOUND_PCRS, Evidence  # noqa: E402
from tgos.policy import measured as mbmod  # noqa: E402
from tgos.policy.checks import EvalContext, RuntimeState, eac_v2_verdict, evaluate  # noqa: E402
from tgos.policy.wellknown import WellKnownKeys  # noqa: E402
from tgos.tpm import quote, structures as s  # noqa: E402
from tgos.verifier.service import bind_ima_pcr10  # noqa: E402

RES = "/srv/tgos-lab/verifier/results"
WK = WellKnownKeys.load()
bundles = {}
for path in glob.glob(f"{RES}/evidence-*.json"):
    try:
        bundles[json.load(open(path))["session_id"]] = path
    except (OSError, ValueError, KeyError):
        continue

for sid in sys.argv[1:]:
    path = bundles[sid]
    ev = Evidence.from_json(open(path).read())
    signed = json.load(open(glob.glob(f"{RES}/*-{sid}.json")[0]))["result"]
    log = tcg.parse(ev.event_log)
    pcr_values = {"sha256": dict(ev.quoted_pcrs.get("sha256", {}))}
    pcr_values["sha256"].update({p: v for p, v in log.replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    seal, _ = bind_ima_pcr10(ev.quote_message, ev.quote_signature, pcr_values, ev.ima_log, log)
    ak = s.parse_public(ev.ak_public)
    qv = quote.verify_quote(ev.quote_message, ev.quote_signature, ak, s.parse_attest(ev.quote_message).extra_data,
                            pcr_values, required_pcrs={"sha256": set(REQUIRED_BOUND_PCRS)})
    mb = mbmod.interpret(log, bound_pcrs=set(REQUIRED_BOUND_PCRS) if qv.ok else set())
    rt = RuntimeState(**{k: v for k, v in ev.runtime.items() if k in RuntimeState.__dataclass_fields__})
    print(f"=== session {sid} (bundle {path.rsplit('/', 1)[-1][:24]}...): live verdict "
          f"{signed['verdicts']['eac_linux_v2_platform_requirements']['state']}, live seal {signed['boot']['boot_seal']['state']}")
    print(f"    offline: quote signature+PCR digest ok={qv.ok}; seal={seal.state}; grammar anomalies={mb.anomalies}")
    for label, seal_state in (("with the IMA seal (as deployed)", seal.state), ("seal check removed (counterfactual)", "ok")):
        ctx = EvalContext(mode="remote", tpm_trust="virtual", ek_ok=True, ak_bound=qv.signature_valid, quote_ok=qv.ok,
                          log_bound=qv.ok, mok_binding=mbmod.bind_mok_variables(mb, ev.uefi_variables),
                          mok_variables=ev.uefi_variables, boot_seal=seal_state, boot_seal_detail=seal.detail)
        v = eac_v2_verdict(evaluate(mb, rt, WK, ctx))
        print(f"    {label:38} -> {v['state']:19} failing={v['failing']} unverified={v['unverified']}")
