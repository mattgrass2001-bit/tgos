"""Roadmap task 7, review HW-1, risk R13, decision D-107: a firmware log that lacks events in a PCR the policy never reads.

D-107 keeps MB-1 strict: Epic's requirement 4 asks for a log that replays against the TPM (requirements-matrix EAC-4),
so a log that does not replay every one of PCR 0-9 and 14 is still `not_met`. What changes is the cascade. Before, every
other measured check turned UNVERIFIED, so an honest PC with a firmware fault lost 12 of the counted checks and was told
that this looks like tampering. Now, when

  * every PCR the policy reads (measured.POLICY_PCRS: 2, 4, 7, 8, 9, 14) replays to the TPM's value, and
  * IMA's boot_aggregate (PCR 0-9 when the kernel started, bound through PCR 10) equals the TPM's OWN PCR 0-9,

the other checks keep their own results, and MB-1 says which PCRs do not replay. MB-2 and K-1 read three facts from
every PCR (an error separator, a second separator, an event that contradicts its digest); a gap can hide them, so those
two can fail but not pass (independent review RG-1). A gap in a PCR the policy reads, a seal that does not hold, or PCR
values that cannot be read keep the old cascade.

The boots are built from the genuine fc45-generic vector (tests/test_ima_seal.py protected_boot): the TPM holds the
replay of the COMPLETE log, and the log handed to the collector or the verifier lacks some events, as a firmware without
a usable final events table would hand it over. The remote tests drive the real Verifier with a simulated TPM.
"""
from __future__ import annotations

import pytest

import hashlib
import json
import os

from tgos.eventlog import ima, tcg
from tgos.evidence import REQUIRED_BOUND_PCRS
from tgos.policy import measured
from tgos.policy import checks as _checks
from tgos.policy.checks import FAIL, NA, PASS, UNKNOWN, WARN, RuntimeState, eac_v2_verdict, evaluate

from test_ima_seal import (WK, _local, aggregate, appraise, by_id, extend, ima_with_boot_aggregate,  # noqa: F401
                           protected_boot, protected_runtime, quoted_pcrs, raw_ima, rewrite, tcg_event, harness, state)

SATISFIED = (PASS, WARN, NA)
GAP_UNPROVABLE = getattr(_checks, "GAP_UNPROVABLE", ("MB-2", "K-1"))   # getattr: the tests also run on the old code

EBS = (b"Exit Boot Services Invocation", b"Exit Boot Services Returned with Failure",
       b"Exit Boot Services Returned with Success")


def dropped(log_bytes: bytes, pick) -> bytes:
    """The log without the events for which pick(event) is true."""
    return rewrite(log_bytes, {e.index: None for e in tcg.parse(log_bytes).events if pick(e)})


def without_ebs(e) -> bool:
    return e.pcr == 5 and e.type == tcg.EV_EFI_ACTION and e.data.rstrip(b"\x00") in EBS


def without_pcr0_blob(e) -> bool:
    return e.pcr == 0 and e.type == tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB


def first_non_separator(pcr: int):
    def pick(e, seen=[]):  # noqa: B006 - one event per call of first_non_separator
        if e.pcr == pcr and e.type not in (tcg.EV_SEPARATOR, tcg.EV_NO_ACTION) and not seen:
            seen.append(e.index)
            return True
        return False
    return pick


def local(monkeypatch, tmp_path, log_bytes, pcrs, ima_bytes, body):
    out = _local(monkeypatch, tmp_path, log_bytes, pcrs, ima_bytes)
    checks = evaluate(out.measured, RuntimeState(**protected_runtime(body)), WK, out.context)
    return out, {c.id: c for c in checks}, eac_v2_verdict(checks)


@pytest.fixture(scope="module")
def boot():
    return protected_boot()


@pytest.fixture
def baseline(monkeypatch, tmp_path, boot):
    log_bytes, ima_bytes, pcrs, body = boot
    out, c, v = local(monkeypatch, tmp_path / "complete", log_bytes, pcrs, ima_bytes, body)
    # locally the lab VM's runtime fails TPM-1, SB-3 and PM-2 (a virtual TPM, no TGOS image): not the subject here
    assert out.context.log_bound and out.context.boot_seal == "ok" and "MB-1" not in v["failing"] and v["unverified"] == [], v
    return c, v


# --- 1. the gap outside the PCRs the policy reads: the other checks are judged --------------------------------------------
@pytest.mark.parametrize("name, pick, gap", [("exit boot services (PCR 5)", without_ebs, [5]),
                                             ("a firmware volume (PCR 0)", without_pcr0_blob, [0]),
                                             ("both", lambda e: without_ebs(e) or without_pcr0_blob(e), [0, 5]),
                                             ("PCR 1", first_non_separator(1), [1]),
                                             ("PCR 6 separator", lambda e: e.pcr == 6, [6])])
def test_a_gap_the_policy_never_reads_keeps_every_other_result(monkeypatch, tmp_path, boot, baseline, name, pick, gap):
    log_bytes, ima_bytes, pcrs, body = boot
    base, bv = baseline
    out, c, v = local(monkeypatch, tmp_path / "gap", dropped(log_bytes, pick), pcrs, ima_bytes, body)
    assert out.context.log_bound is False and out.context.boot_seal == "ok", out.context.boot_seal_detail
    assert list(getattr(out.context, "log_gap", ())) == gap
    # D-107: MB-1 stays failed (Epic's requirement 4: the log replays against the TPM), so the verdict is not met
    blind = sorted(i for i in GAP_UNPROVABLE if base[i].status in SATISFIED)
    assert v["state"] == "not_met" and set(v["failing"]) == set(bv["failing"]) | {"MB-1"}, v
    assert sorted(v["unverified"]) == blind == ["K-1", "MB-2"], v          # RG-1: they can fail, not pass
    changed = {i: (base[i].status, c[i].status) for i in c
               if i not in ("MB-1", *GAP_UNPROVABLE) and c[i].status != base[i].status}
    assert changed == {}, changed
    for i in blind:
        assert c[i].status == UNKNOWN and c[i].detail.startswith("UNVERIFIED") and "D-107" in c[i].detail, c[i].detail
    mb1 = c["MB-1"]
    assert mb1.status == FAIL and f"PCR {gap}" in mb1.detail, mb1.detail
    assert "firmware" in mb1.detail and "D-107" in mb1.detail and "2, 4, 7, 8, 9, 14" in mb1.detail, mb1.detail
    assert "firmware" in mb1.remediation and "tamper" not in mb1.remediation.lower(), mb1.remediation
    unverified = sorted(x.id for x in c.values() if x.detail.startswith("UNVERIFIED"))
    assert unverified == blind, unverified


# --- 2. a gap in a PCR the policy reads: the old cascade ------------------------------------------------------------------
@pytest.mark.parametrize("pcr", [2, 4, 7, 8, 9, 14])
def test_a_gap_in_a_pcr_the_policy_reads_still_hides_the_other_checks(monkeypatch, tmp_path, boot, pcr):
    log_bytes, ima_bytes, pcrs, body = boot
    out, c, v = local(monkeypatch, tmp_path / "read", dropped(log_bytes, first_non_separator(pcr)), pcrs, ima_bytes, body)
    assert out.context.log_bound is False and not getattr(out.context, "log_gap", ())
    assert v["state"] == "not_met" and "MB-1" in v["failing"]
    assert {"SB-1", "K-1", "K-6", "K-10"} & set(v["unverified"]), v
    assert "D-107" not in c["MB-1"].detail


def test_a_gap_next_to_a_gap_the_policy_reads_is_not_excused(monkeypatch, tmp_path, boot):
    log_bytes, ima_bytes, pcrs, body = boot
    pick2 = first_non_separator(2)
    out, c, v = local(monkeypatch, tmp_path / "both", dropped(log_bytes, lambda e: without_ebs(e) or pick2(e)), pcrs,
                      ima_bytes, body)
    assert not getattr(out.context, "log_gap", ()) and "K-1" in v["unverified"], v


# --- 3. the seal must hold against the TPM's own PCR 0-9 -------------------------------------------------------------------
def test_a_pcr_extended_after_the_kernel_started_is_not_a_firmware_gap(monkeypatch, tmp_path, boot):
    """Root extends PCR 5 after boot. The log lacks that event as a firmware gap would, but boot_aggregate (taken at
    kernel start) no longer equals the TPM's PCR 0-9: the seal fails and every other measured check stays unverified."""
    log_bytes, ima_bytes, pcrs, body = boot
    later = dict(pcrs)
    later[5] = extend(pcrs[5], b"after the kernel started")
    out, c, v = local(monkeypatch, tmp_path / "late", log_bytes, later, ima_bytes, body)
    assert out.context.log_bound is False and out.context.boot_seal == "mismatch", out.context.boot_seal_detail
    assert c["MB-2"].status == FAIL and c["SB-1"].status == UNKNOWN and "K-1" in v["unverified"], v
    assert "D-107" not in c["MB-1"].detail


def test_without_an_ima_list_a_gap_is_not_excused(monkeypatch, tmp_path, boot):
    log_bytes, _, pcrs, body = boot
    out, c, v = local(monkeypatch, tmp_path / "noima", dropped(log_bytes, without_ebs), pcrs, None, body)
    assert out.context.boot_seal == "no-ima-evidence"
    assert c["SB-1"].status == UNKNOWN and c["SB-1"].detail.startswith("UNVERIFIED"), c["SB-1"].detail
    assert "D-107" not in c["MB-1"].detail


def test_an_unreadable_pcr_is_not_a_gap(monkeypatch, tmp_path, boot):
    log_bytes, ima_bytes, pcrs, body = boot
    fewer = {p: v for p, v in pcrs.items() if p != 3}
    out, c, v = local(monkeypatch, tmp_path / "unreadable", dropped(log_bytes, without_ebs), fewer, ima_bytes, body)
    assert not getattr(out.context, "log_gap", ()) and "SB-1" in v["unverified"], v


def test_the_seal_with_a_gap_is_compared_with_the_tpm_not_with_the_replay(monkeypatch, tmp_path, boot):
    """With a gap, H(replayed PCR 0-9) can never equal boot_aggregate; the TPM's own values can."""
    log_bytes, ima_bytes, pcrs, body = boot
    out = _local(monkeypatch, tmp_path / "seal", dropped(log_bytes, without_ebs), pcrs, ima_bytes)
    assert out.context.boot_seal == "ok" and "TPM's own PCR 0-9" in out.context.boot_seal_detail, out.context.boot_seal_detail


# --- 4. the remote verifier -------------------------------------------------------------------------------------------------
def remote(harness, log_bytes, pcrs, ima_bytes, body, **kw):  # noqa: F811
    return appraise(harness, "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=protected_runtime(body), **kw)


def test_remote_a_gap_the_policy_never_reads_keeps_every_other_result(harness, boot):  # noqa: F811
    log_bytes, ima_bytes, pcrs, body = boot
    base = remote(harness, log_bytes, pcrs, ima_bytes, body)
    assert state(base) == "met_on_virtual_tpm"
    res = remote(harness, dropped(log_bytes, without_ebs), pcrs, ima_bytes, body)
    c, b = by_id(res), by_id(base)
    v = res["verdicts"]["eac_linux_v2_platform_requirements"]
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "ok", (res["quote"], res["boot"]["boot_seal"])
    assert state(res) == "not_met" and v["failing"] == ["MB-1"] and sorted(v["unverified"]) == ["K-1", "MB-2"], v
    changed = {i: (b[i]["status"], c[i]["status"]) for i in c
               if i not in ("MB-1", *GAP_UNPROVABLE) and c[i]["status"] != b[i]["status"]}
    assert changed == {}, changed
    assert "PCR [5]" in c["MB-1"]["detail"] and "D-107" in c["MB-1"]["detail"], c["MB-1"]["detail"]
    assert "came from the attester" in c["MB-1"]["detail"], c["MB-1"]["detail"]          # review RG-2
    # review RG-4; E-382 (D-184): the digests are in the verifier's audit record, the result has the seal's state only
    audited = [json.loads(line) for line in (harness[1].state / "audit.jsonl").read_text().splitlines()]
    seal = next(r["boot_seal"] for r in reversed(audited)
                if r["event"] == "appraised" and r["session"] == res["session_id"])
    assert set(res["boot"]["boot_seal"]) == {"state", "detail", "algorithm", "ima_entries_bound"}
    rep = tcg.parse(dropped(log_bytes, without_ebs)).replay("sha256")
    assert seal["tpm_pcr0_9"] == hashlib.sha256(b"".join(pcrs[p] for p in range(10))).hexdigest()
    assert seal["replayed_pcr0_9"] == hashlib.sha256(b"".join(rep[p] for p in range(10))).hexdigest()


def test_remote_the_policy_pcrs_never_come_from_the_attester(harness, boot):  # noqa: F811
    """A gap in PCR 4 cannot be excused with the attester's value for it: PCR 4 is always taken from the replay."""
    log_bytes, ima_bytes, pcrs, body = boot
    res = remote(harness, dropped(log_bytes, first_non_separator(4)), pcrs, ima_bytes, body)
    v = res["verdicts"]["eac_linux_v2_platform_requirements"]
    assert not res["quote"]["ok"] and "K-1" in v["unverified"] + v["failing"], v
    assert "D-107" not in by_id(res)["MB-1"]["detail"]


def test_remote_a_gap_in_a_policy_pcr_next_to_an_unread_one_is_not_excused(harness, boot, monkeypatch):  # noqa: F811
    """The second try runs (PCR 5 differs), but PCR 4 must still come from the replay, so the quote cannot verify."""
    log_bytes, ima_bytes, pcrs, body = boot
    pick4 = first_non_separator(4)
    gap_log = dropped(log_bytes, lambda e: without_ebs(e) or pick4(e))
    calls = quote_checks(monkeypatch)
    res = remote(harness, gap_log, pcrs, ima_bytes, body)
    rep = tcg.parse(gap_log).replay("sha256")
    second = [r for vals, r in calls if vals and vals["sha256"].get(5) == pcrs[5]]
    assert second and vals_never_take_pcr4_from_the_attester(calls, rep[4]) and not any(r.ok for r in second), calls
    v = res["verdicts"]["eac_linux_v2_platform_requirements"]
    assert not res["quote"]["ok"] and "K-1" in v["unverified"] + v["failing"], v
    assert "D-107" not in by_id(res)["MB-1"]["detail"]


def quote_checks(monkeypatch) -> list:
    """Every verify_quote call of the verifier, with the PCR values it was given (review RG-3: show the second try ran)."""
    from tgos.verifier import service
    calls, real = [], service.quote.verify_quote

    def counting(*a, **kw):
        r = real(*a, **kw)
        calls.append((a[4] if len(a) > 4 else kw.get("pcr_values"), r))
        return r
    monkeypatch.setattr(service.quote, "verify_quote", counting)
    return calls


@pytest.mark.parametrize("pcr", [5, 3])
def test_remote_a_false_value_for_an_unread_pcr_does_not_verify(harness, boot, monkeypatch, pcr):  # noqa: F811
    """A value that is neither the replay's nor the TPM's: the second try runs with it and fails."""
    log_bytes, ima_bytes, pcrs, body = boot
    gap_log = dropped(log_bytes, without_ebs)
    false = os.urandom(32)
    calls = quote_checks(monkeypatch)
    res = remote(harness, gap_log, pcrs, ima_bytes, body, claimed={pcr: false})
    tried = [r for vals, r in calls if vals and vals.get("sha256", {}).get(pcr) == false]
    assert tried and not any(r.ok for r in tried), calls                     # the second try ran, and failed
    assert not res["quote"]["ok"] and "D-107" not in by_id(res)["MB-1"]["detail"]
    assert by_id(res)["SB-1"]["status"] == UNKNOWN


def test_remote_a_pcr_extended_after_the_kernel_started_fails_the_seal(harness, boot):  # noqa: F811
    log_bytes, ima_bytes, pcrs, body = boot
    later = dict(pcrs)
    later[5] = extend(pcrs[5], b"after the kernel started")
    res = remote(harness, log_bytes, later, ima_bytes, body)
    c = by_id(res)
    assert res["boot"]["boot_seal"]["state"] != "ok" and c["MB-2"]["status"] == FAIL and c["SB-1"]["status"] == UNKNOWN
    assert "D-107" not in c["MB-1"]["detail"]


def test_remote_the_quote_still_needs_the_nonce_and_the_signature(harness, boot):  # noqa: F811
    """The second try with the attester's values only replaces values: a quote over another session's nonce is still
    refused before any appraisal."""
    import json as _json
    from tgos.verifier.service import VerifierError
    from test_ima_seal import evidence_body
    log_bytes, ima_bytes, pcrs, body = boot
    sid, ev = evidence_body(harness, "fc45-generic", dropped(log_bytes, without_ebs), pcrs, ima_bytes,
                            runtime=protected_runtime(body))
    _, other = evidence_body(harness, "fc45-generic", dropped(log_bytes, without_ebs), pcrs, ima_bytes,
                             runtime=protected_runtime(body))
    ev["quote"]["message"], ev["quote"]["signature"] = other["quote"]["message"], other["quote"]["signature"]
    with pytest.raises(VerifierError, match="nonce"):
        harness[1].appraise(sid, _json.loads(_json.dumps(ev)))


def vals_never_take_pcr4_from_the_attester(calls, replayed4: bytes) -> bool:
    return all(vals["sha256"].get(4) == replayed4 for vals, _ in calls if vals and 4 in vals.get("sha256", {}))


def test_remote_a_post_boot_extension_of_an_unread_pcr_gives_a_verified_quote_but_no_excuse(harness, boot):  # noqa: F811
    """Review RG-6: root extends PCR 5 after boot and sends the whole log. The second try verifies with the attester's
    PCR 5, which is the TPM's, so the quote and TPM-1 are fine (before D-107, TPM-1 failed). The seal against the TPM's
    PCR 0-9 does not hold, so nothing is excused: MB-1 and MB-2 fail, the other measured checks stay unverified."""
    log_bytes, ima_bytes, pcrs, body = boot
    later = dict(pcrs)
    later[5] = extend(pcrs[5], b"after the kernel started")
    res = remote(harness, log_bytes, later, ima_bytes, body)
    c = by_id(res)
    assert res["quote"]["ok"] and c["TPM-1"]["status"] != FAIL, (res["quote"], c["TPM-1"])
    assert res["boot"]["boot_seal"]["state"] == "mismatch" and state(res) == "not_met"
    assert c["MB-1"]["status"] == c["MB-2"]["status"] == FAIL and c["SB-1"]["status"] == c["K-1"]["status"] == UNKNOWN
    assert "D-107" not in c["MB-1"]["detail"]


# --- 4b. review RG-1: a failure recorded in an unread PCR cannot be left out into a pass ----------------------------------------
def truth(boot, edit):
    """The TPM (PCR 0-9, 14 and 10) and IMA's boot_aggregate hold the protected boot's log changed by edit(): a change made
    before the kernel started. The attester (or the firmware) hands over the log without it."""
    sent, _, _, body = boot
    true_log = edit(sent)
    ima_bytes = ima_with_boot_aggregate(raw_ima("fc45-generic"), aggregate(true_log))
    pcrs = quoted_pcrs("fc45-generic")
    pcrs.update({p: v for p, v in tcg.parse(true_log).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return true_log, sent, ima_bytes, pcrs, body


def _index(log_bytes: bytes, pcr: int, etype: int) -> int:
    return next(e.index for e in tcg.parse(log_bytes).events if e.pcr == pcr and e.type == etype)


HIDDEN = [
    ("error separator", lambda lb: rewrite(lb, {_index(lb, 5, tcg.EV_SEPARATOR): tcg_event(5, tcg.EV_SEPARATOR, b"\x01\x00\x00\x00")}),
     "measurement error separators in PCR [5]", ("MB-2",)),
    ("second separator", lambda lb: rewrite(lb, insert_before={_index(lb, 6, tcg.EV_SEPARATOR): tcg_event(5, tcg.EV_SEPARATOR, bytes(4))}),
     "second EV_SEPARATOR in PCR 5", ("MB-2", "K-1")),
    ("contradicting text", lambda lb: rewrite(lb, insert_before={_index(lb, 5, tcg.EV_EFI_ACTION): tcg_event(
        5, tcg.EV_EFI_ACTION, b"Exit Boot Services Invocation", b"not this text")}), "event data contradicts digests", ("MB-2",))]


@pytest.mark.parametrize("name, edit, problem, ids", HIDDEN, ids=[h[0] for h in HIDDEN])
def test_remote_a_failure_in_an_unread_pcr_cannot_be_left_out_into_a_pass(harness, boot, name, edit, problem, ids):  # noqa: F811
    true_log, sent, ima_bytes, pcrs, body = truth(boot, edit)
    whole = by_id(remote(harness, true_log, pcrs, ima_bytes, body))
    assert whole["MB-1"]["status"] == PASS and problem in whole["MB-2"]["detail"]
    assert all(whole[i]["status"] == FAIL for i in ids)
    res = remote(harness, sent, pcrs, ima_bytes, body)
    c = by_id(res)
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "ok" and "D-107" in c["MB-1"]["detail"]
    assert {i: c[i]["status"] for i in GAP_UNPROVABLE} == {i: UNKNOWN for i in GAP_UNPROVABLE}


@pytest.mark.parametrize("name, edit, problem, ids", HIDDEN, ids=[h[0] for h in HIDDEN])
def test_local_a_failure_in_an_unread_pcr_cannot_be_left_out_into_a_pass(monkeypatch, tmp_path, boot, name, edit,
                                                                         problem, ids):
    true_log, sent, ima_bytes, pcrs, body = truth(boot, edit)
    _, whole, _ = local(monkeypatch, tmp_path / "whole", true_log, pcrs, ima_bytes, body)
    assert problem in whole["MB-2"].detail and all(whole[i].status == FAIL for i in ids)
    out, c, _ = local(monkeypatch, tmp_path / "gap", sent, pcrs, ima_bytes, body)
    assert out.context.log_gap == (5,) and out.context.boot_seal == "ok"
    assert {i: c[i].status for i in GAP_UNPROVABLE} == {i: UNKNOWN for i in GAP_UNPROVABLE}


def test_only_mb2_and_k1_read_the_facts_a_gap_can_hide(boot):
    """GAP_UNPROVABLE must name every check that reads separator_errors, anomalies or unbound_events: plant each fact in
    an otherwise clean, bound boot and see which checks change."""
    from tgos.policy.checks import EvalContext
    log_bytes, _, _, body = boot
    rt = RuntimeState(**protected_runtime(body))
    ctx = EvalContext(mode="local", log_bound=True, log_detail="test", boot_seal="ok")
    clean = {c.id: c.status for c in evaluate(measured.interpret(tcg.parse(log_bytes)), rt, WK, ctx)}
    for field, value in (("separator_errors", [5]), ("anomalies", ["#99: second EV_SEPARATOR in PCR 5"]),
                         ("unbound_events", ["#99 PCR5 EV_EFI_ACTION"])):
        mb = measured.interpret(tcg.parse(log_bytes))
        setattr(mb, field, value)
        planted = {c.id: c.status for c in evaluate(mb, rt, WK, ctx)}
        moved = {i for i in clean if planted[i] != clean[i]}
        assert moved and moved <= set(GAP_UNPROVABLE), (field, moved)


# --- 5. which PCRs the policy reads -------------------------------------------------------------------------------------------
def test_the_policy_pcrs_cover_every_pcr_the_interpreter_reads():
    pol = set(getattr(measured, "POLICY_PCRS", ()))
    assert pol == {2, 4, 7, 8, 9, 14}
    assert set(measured.DBX_PCRS) <= pol and set(measured._ALLOWED_TYPES) <= pol and pol <= set(REQUIRED_BOUND_PCRS)


@pytest.mark.parametrize("pcr", [0, 1, 3, 5, 6])
def test_the_policy_reads_no_fact_from_the_other_firmware_pcrs(boot, pcr):
    """Drop every event of one unread PCR, and tell the policy the log is bound: no check changes its status. So events
    that only the attester vouches for in those PCRs cannot make a check pass."""
    log_bytes, ima_bytes, pcrs, body = boot
    from tgos.policy.checks import EvalContext
    rt = RuntimeState(**protected_runtime(body))
    ctx = dict(mode="local", log_bound=True, log_detail="test", boot_seal="ok")

    def run(lb):
        return {c.id: c.status for c in evaluate(measured.interpret(tcg.parse(lb)), rt, WK, EvalContext(**ctx))}
    assert run(dropped(log_bytes, lambda e: e.pcr == pcr and e.type != tcg.EV_NO_ACTION)) == run(log_bytes)


def test_the_ima_list_of_the_boot_matches_the_complete_log(boot):
    """The premise of these tests: the genuine-vector boot's boot_aggregate is H(TPM PCR 0-9)."""
    import hashlib
    _, ima_bytes, pcrs, _ = boot
    _, digest = ima.parse(ima_bytes).entries[0].event_digest()
    assert digest == hashlib.sha256(b"".join(pcrs[p] for p in range(10))).digest()


# --- 6. gap_excused on its own: every condition is needed ---------------------------------------------------------------------
def _excused(**change):
    from tgos.policy.checks import EvalContext
    gap_excused = getattr(_checks, "gap_excused", lambda mb, ctx: False)
    bound = change.pop("bound", set(REQUIRED_BOUND_PCRS) - {5})
    mb = change.pop("mb", "default")
    if mb == "default":
        mb = measured.MeasuredBoot()
        mb.bound_pcrs = None if bound is None else frozenset(bound)
    ctx = dict(mode="remote", log_bound=False, log_gap=(5,), boot_seal="ok")
    ctx.update(change)
    return gap_excused(mb, EvalContext(**ctx))


def test_gap_excused_holds_only_when_every_condition_holds():
    assert _excused()
    assert _excused(log_gap=(0, 1, 3, 5, 6), bound={2, 4, 7, 8, 9, 14})


@pytest.mark.parametrize("change", [
    {"boot_seal": "mismatch"}, {"boot_seal": "missing"}, {"boot_seal": "no-ima-evidence"}, {"boot_seal": None},
    {"log_bound": True}, {"log_bound": None}, {"log_gap": ()},
    {"log_gap": (4,), "bound": set(REQUIRED_BOUND_PCRS) - {4}},           # a PCR the policy reads
    {"log_gap": (2,), "bound": set(REQUIRED_BOUND_PCRS) - {2}},           # PCR 2: the dbx check (D-078)
    {"bound": set(REQUIRED_BOUND_PCRS) - {5, 7}},                          # a policy PCR not bound
    {"log_gap": (10,), "bound": set(REQUIRED_BOUND_PCRS)},                # not a firmware-log PCR
    {"log_gap": (5,), "bound": set(REQUIRED_BOUND_PCRS)},                 # the "gap" is bound after all
    {"mb": None}, {"bound": None}])
def test_gap_excused_refuses_when_one_condition_fails(change):
    assert not _excused(**change)


@pytest.mark.parametrize("algo", ["sha384", "sha512"])
def test_a_seal_in_another_bank_cannot_be_checked_against_sha256_values(boot, algo):
    """The TPM's values are SHA-256 ones; a SHA-384/512 boot_aggregate over them would compare unlike things."""
    import hashlib
    _, _, pcrs, _ = boot
    digest = hashlib.new(algo, b"".join(pcrs[p] for p in range(10))).digest()
    data = [f"{algo}:".encode() + b"\x00" + digest, b"boot_aggregate\x00"]
    from test_ima_seal import ima_entry
    log = ima.parse(ima_entry("ima-ng", data))
    seal = ima.check_boot_aggregate(log, 1, None, tpm_pcrs=pcrs)
    assert seal.state == ima.SEAL_MISSING and "not all known" in seal.detail, seal
    sha = hashlib.sha256(b"".join(pcrs[p] for p in range(10))).digest()
    ok = ima.check_boot_aggregate(ima.parse(ima_entry("ima-ng", [b"sha256:\x00" + sha, b"boot_aggregate\x00"])), 1,
                                  None, tpm_pcrs=pcrs)
    assert ok.state == ima.SEAL_OK, ok      # control: the same in SHA-256 holds
    short = dict(pcrs)
    del short[3]
    assert ima.check_boot_aggregate(ima.parse(ima_entry("ima-ng", [b"sha256:\x00" + sha, b"boot_aggregate\x00"])), 1,
                                    None, tpm_pcrs=short).state == ima.SEAL_MISSING
