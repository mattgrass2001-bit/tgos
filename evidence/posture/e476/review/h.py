"""Shared by the review's programs: the test helpers of the checkout, run with the code under review (RS_ROOT, a checkout) or with
another version of src (RS_SRC, a folder src). Nothing in the checkout is written."""
import os
import sys
sys.dont_write_bytecode = True
NEW = os.environ["RS_ROOT"]                                  # the checkout whose test helpers are used
SRC = os.environ.get("RS_SRC", NEW + "/src")                # the code that is tried
sys.path[:0] = [SRC, NEW + "/tests"]
import test_deployment_pin as T            # noqa: E402
import test_cmdline_semantics as cs        # noqa: E402
from pm2_support import enforcement_ok     # noqa: E402
from test_pin_initrd_scripts import HEALTHY_POSTURE, HEALTHY_POSTURE_V1  # noqa: E402
import tgos                                # noqa: E402
assert tgos.__file__.startswith(SRC), tgos.__file__
STATES = ("K-2", "K-3", "K-4", "K-5", "IO-1", "IO-2")


def boot(word=HEALTHY_POSTURE, pin=T.PIN):
    return ["enter-initrd", *([word] if word else []), pin, "leave-initrd", "sysinit", "ready"]


def word(base=HEALTHY_POSTURE, **f):
    parts = base.split(";")
    for k, v in f.items():
        i = [i for i, p in enumerate(parts) if p.startswith(k + "=")]
        assert len(i) == 1, k
        parts[i[0]] = f"{k}={v}"
    return ";".join(parts)


def ap(words, mode="remote", argv=T.ARGV, rt=None, **kw):
    """T.appraise(), with any field of EvalContext replaced and RuntimeState fields replaced (rt)."""
    from tgos.eventlog import tcg
    from tgos.evidence import REQUIRED_BOUND_PCRS
    from tgos.policy import measured
    from tgos.policy.checks import EvalContext, RuntimeState, eac_v2_verdict, evaluate
    bound = kw.pop("bound", set(REQUIRED_BOUND_PCRS))
    wk = T.keys(T.LISTED, kw.pop("pins", True))
    mb = measured.interpret(tcg.parse(cs.log_for(argv)), bound_pcrs=bound)
    ctx = dict(log_bound=True, mok_binding=measured.bind_mok_variables(mb, cs.MOK), mok_variables=cs.MOK, boot_seal="ok",
               pcr11=T.pcr11_of(words), pcr11_log=T.log_of(words))
    if mode == "remote":
        ctx.update(tpm_trust="physical", ek_ok=True, ak_bound=True, quote_ok=True)
    ctx.update(kw)
    facts = enforcement_ok(mb.kernel_cmdline.raw) if mode == "local" else {}
    checks = evaluate(mb, RuntimeState(**dict(cs.CLEAN_RUNTIME, **facts, **(rt or {}))), wk, EvalContext(mode=mode, **ctx))
    return {c.id: c for c in checks}, eac_v2_verdict(checks), checks


def show(by, names=STATES, detail=0):
    for n in names:
        c = by[n]
        print(f"  {n:5} {c.status:8} basis={c.basis:28} measured_state={c.evidence.get('measured_state')}"
              + (f"\n        {c.detail[-detail:]}\n        remedy: {c.remediation}" if detail else ""))
