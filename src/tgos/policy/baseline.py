"""TGOS baseline: fixed, numbered sets of criteria for one start of a TGOS PC, judged on the checks of a verifier's
signed result (E-470, decision D-215; docs/anti-cheat-trust-gap.md rank 5, docs/research-report.md section 4.6 part B).

The EAC v2 verdict says what Epic publishes (D-009), and its list grows when TGOS counts a new check. A baseline is
TGOS's own posture, and a version never changes once a release has signed it: "TGOS baseline 1" names the same checks,
and the same states that meet them, in every later release; a stronger posture is a new version. What a check itself
judges is not frozen (review RB-5): its lists and limits (the lowest SBAT level, the known keys, the weakening words, the
published releases) follow the verifier's version and may grow stricter, and a check is never made weaker without a
decision record (docs/security-invariants.md). A relying party asks for a baseline by its number
(`tgos verify-result --require-baseline 1`) and can judge the signed checks itself with judge().

Version 1 asks more than the EAC v2 verdict on one start:
- each check must PASS, where the verdict also takes n/a and a warning. The exceptions are named: a virtual TPM's
  warning in TPM-1 (since D-355 also a real one's whose start-up log names a virtual machine's firmware) gives `met_on_virtual_tpm`, never `met` (CONTRIBUTING.md rule 2); SB-2 may warn about a device's option
  ROM or SPDM authentication, which verified a device and not the boot chain; K-6 may warn about words that cannot
  weaken this start, and about a later module_blacklist= that lets a driver in which TGOS's own word would keep out
  (ryzen_smu: root could write the processor's registers through it, D-243). Whoever minds that asks for K-6 to pass;
- a pass must rest on a basis that the TPM binds (D-023, D-128), except PM-2, which is the attester's word in every
  remote result, as in the verdict;
- four more checks: SB-4 (shim's SBAT revocation level), IO-2 (strict IOTLB invalidation), K-8 (no measured word that
  turns address-space randomization off) and PM-1 (the measured Protected Gaming Mode entry). With PM-1 and K-10 it can
  only be met on the protected entry of a kernel and initrd that a TGOS release published (review RB-4: K-10 says
  nothing about the deployment, which K-11 judges, or about GRUB's fixes, which SB-5 judges; neither counts in 1);
- SB-1 must have read the platform key for the test-key check (review RB-6);
- no failure that the attester reports about itself (review RB-1): a check that only the attester can report (K-7,
  CPU-1, MB-3) can never pass remotely, but its report can add a failure (D-023), and VIRT-1's warning on the
  attester's word means the attester says it runs under a hypervisor. Such a check that is absent or unknown does not
  count against the baseline. K-9 is not one of them: it also warns when a value is not reported, and on a protected
  start every value it reads is a measured sysctl, whose change PM-2 already fails on.
What version 1 leaves out, and why, is in D-215: the checks that are shown and not counted (K-11, K-12, K-13, K-14, K-15, SB-5).

This module imports nothing beyond the standard library, so `tgos verify-result` stays light.
"""
from __future__ import annotations

from dataclasses import dataclass

NAME = "tgos-baseline"
PASS, WARN, FAIL = "pass", "warn", "fail"
# E-261, D-128: the bases on which a check's pass is bound by the TPM: the replayed, quote-bound log ("measured"), the
# EK chain, credential and quote ("tpm"), and a measured request whose attester report can only add a failure (D-023).
# "attester-reported" alone (PM-2) is the attester's word, and "runtime" is a local reading; neither proves a pass.
TPM_BOUND_BASES = ("measured", "tpm", "measured+attester-reported")
ATTESTER_WORD = ("attester-reported",)
REPORTED = ("runtime", "attester-reported")     # the bases of what only the attester says
SHOWN = 40                      # characters of a value from the result that a reason shows


@dataclass(frozen=True)
class Criterion:
    check: str
    allowed: tuple[str, ...] = (PASS,)          # the states that meet it
    bases: tuple[str, ...] = TPM_BOUND_BASES    # the bases that a state which meets it must rest on
    unset: tuple[tuple[str, ...], ...] = ()     # paths in the check's evidence that must be empty or absent


@dataclass(frozen=True)
class Report:
    """A check that may be absent or unknown, and keeps the baseline from being met when it is in the result in one of
    the `refused` states on one of the `bases` (any basis when None), or more than once."""
    check: str
    refused: tuple[str, ...] = (FAIL,)
    bases: tuple[str, ...] | None = None


@dataclass(frozen=True)
class Baseline:
    version: int
    criteria: tuple[Criterion, ...]
    reports: tuple[Report, ...]
    note: str

    @property
    def key(self) -> str:
        """The baseline's key in a result's `verdicts`."""
        return f"tgos_baseline_v{self.version}"


# Never edit a released version (tests/test_baseline.py pins it): add a new one.
V1 = Baseline(1, (
    Criterion("TPM-1", (PASS, WARN), ("tpm",)),     # a warning is a virtual TPM, or a virtual machine (D-355): met_on_virtual_tpm at best
    Criterion("MB-1"),
    Criterion("MB-2"),
    Criterion("SB-1", unset=(("platform_key", "not_read"),)),     # a warning is a known test key (PKfail, D-117)
    Criterion("SB-2", (PASS, WARN)),                # a warning is about a device's option ROM or SPDM authentication
    Criterion("SB-3"),
    Criterion("SB-4"),
    Criterion("K-1"),
    Criterion("K-2"),
    Criterion("K-3"),
    Criterion("K-4"),
    Criterion("K-5"),
    Criterion("IO-1"),
    Criterion("IO-2"),
    Criterion("K-6", (PASS, WARN)),                 # a warning names words that cannot weaken this start, or a later module_blacklist=
    Criterion("K-8"),
    Criterion("PM-1"),
    Criterion("PM-2", bases=ATTESTER_WORD),         # the attester's word in every remote result (D-009, D-023)
    Criterion("K-10"),
), (
    Report("MB-3"),                                 # the running kernel's command line is not the measured one
    Report("K-7"),                                  # SELinux not enforcing
    Report("CPU-1"),                                # SMEP or SMAP missing (a processor without UMIP only warns, D-469)
    Report("VIRT-1", (WARN, FAIL), REPORTED),       # the attester says it runs under a hypervisor
), "TGOS baseline 1 (D-215): on one start of the protected entry of a kernel and initrd that a TGOS release published "
   "(K-10, PM-1), each criterion passed on a basis the TPM binds (PM-2 is the attester's word), and the attester "
   "reported no failure of MB-3, K-7 or CPU-1 and no hypervisor (VIRT-1). TPM-1 may warn only for a virtual TPM "
   "(then met_on_virtual_tpm), SB-2 only about a device's option ROM or SPDM authentication, K-6 only about words that "
   "cannot weaken the start and about a later module_blacklist=. The deployment (K-11) and GRUB's fixes (SB-5) do not count. Not an anti-cheat decision.")

BASELINES = {V1.version: V1}
# met is the only state that meets a baseline; met_on_virtual_tpm never does (CONTRIBUTING.md rule 2).
STATES = ("met", "met_on_virtual_tpm", "not_met")


def _short(value) -> str:
    text = repr(value)
    return text if len(text) <= SHOWN else text[:SHOWN - 3] + "..."


def _at(evidence, path: tuple[str, ...]):
    """The value at `path` in a check's evidence, or None."""
    for key in path:
        evidence = evidence.get(key) if isinstance(evidence, dict) else None
    return evidence


def judge(checks, baseline: Baseline = V1) -> dict:
    """Judge a result's checks (the dicts of result["checks"], or Check objects) against `baseline`. Reads only each
    check's id, status and basis; anything else in the list, and anything that is not a check, is ignored. A criterion
    whose check is missing or appears more than once is not met; so is a report that appears more than once."""
    by: dict[str, list[dict]] = {}
    for c in checks if isinstance(checks, list) else []:
        d = c if isinstance(c, dict) else getattr(c, "__dict__", None)
        if isinstance(d, dict) and isinstance(d.get("id"), str):
            by.setdefault(d["id"], []).append(d)
    missing, reasons = [], []
    for cr in baseline.criteria:
        found = by.get(cr.check, [])
        if len(found) != 1:
            reason = "not in the result" if not found else f"in the result {len(found)} times"
        else:
            status, basis = found[0].get("status"), found[0].get("basis")
            if not (isinstance(status, str) and status in cr.allowed):
                reason = f"is {_short(status)}, and the baseline needs {' or '.join(cr.allowed)}"
            elif not (isinstance(basis, str) and basis in cr.bases):
                reason = f"is {status} on the basis {_short(basis)}, and the baseline needs {' or '.join(cr.bases)}"
            elif any(_at(found[0].get("evidence"), path) for path in cr.unset):
                named = [".".join(path) for path in cr.unset if _at(found[0].get("evidence"), path)]
                reason = f"is {status} with evidence.{', evidence.'.join(named)} set, which the baseline needs empty"
            else:
                continue
        missing.append(cr.check)
        reasons.append(f"{cr.check} {reason}")
    for rp in baseline.reports:
        found = by.get(rp.check, [])
        if len(found) > 1:
            reason = f"in the result {len(found)} times"
        elif found and found[0].get("status") in rp.refused and (rp.bases is None or found[0].get("basis") in rp.bases):
            reason = (f"is {found[0]['status']} on the basis {_short(found[0].get('basis'))}: a failure the attester "
                      "reports counts (D-023)")
        else:
            continue
        missing.append(rp.check)
        reasons.append(f"{rp.check} {reason}")
    tpm = by.get("TPM-1", [])
    virtual = len(tpm) == 1 and tpm[0].get("status") == WARN
    state = "not_met" if missing else "met_on_virtual_tpm" if virtual else "met"
    return {"name": NAME, "version": baseline.version, "state": state, "missing": missing, "reasons": reasons,
            "criteria": [cr.check for cr in baseline.criteria], "reports": [rp.check for rp in baseline.reports],
            "note": baseline.note}


def verdicts(checks) -> dict:
    """Every baseline this TGOS knows, keyed as a result's `verdicts` carries them (tgos_baseline_v1, ...)."""
    return {b.key: judge(checks, b) for b in BASELINES.values()}
