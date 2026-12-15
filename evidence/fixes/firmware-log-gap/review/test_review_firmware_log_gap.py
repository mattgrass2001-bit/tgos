"""Independent review of D-107 (the firmware log gap, review HW-1). Findings: REPORT.md in this folder.

Run from the repository root:
  PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/fixes/firmware-log-gap/review/

Two kinds of test:
  * test_rg<N>_...: a finding. Each asserts the SAFE (or correctly worded) behaviour, so it FAILS on the change under
    review; the failure is the evidence. RG-3 is about the author's tests and passes (it shows what they do not reach).
  * test_hold_...: an attack the change resists. These pass.

The boots are built like tests/test_firmware_log_gap.py builds them, from the genuine fc45-generic vector
(tests/test_ima_seal.py protected_boot). truth() makes a boot whose TPM and IMA boot_aggregate hold a log with one more
pre-kernel event than the log the attester sends: the attester (or a firmware) left that event out.
"""
from __future__ import annotations

import hashlib
import os

import pytest

from tgos.eventlog import ima, tcg
from tgos.evidence import QUOTE_PCRS, REQUIRED_BOUND_PCRS
from tgos.policy import measured
from tgos.policy.checks import FAIL, NA, PASS, UNKNOWN, WARN, RuntimeState, eac_v2_verdict, evaluate

from test_ima_seal import (WK, _local, aggregate, appraise, by_id, extend, harness, ima_with_boot_aggregate,  # noqa: F401
                           protected_boot, protected_runtime, quoted_pcrs, raw_ima, records, rewrite, state, tcg_event)

EBS = (b"Exit Boot Services Invocation", b"Exit Boot Services Returned with Failure",
       b"Exit Boot Services Returned with Success")
UNREAD = tuple(p for p in REQUIRED_BOUND_PCRS if p not in (2, 4, 7, 8, 9, 14))     # 0, 1, 3, 5, 6
RANK = {FAIL: 0, UNKNOWN: 1, WARN: 2, NA: 2, PASS: 3}


# --- helpers ---------------------------------------------------------------------------------------------------------------
def dropped(log_bytes: bytes, pick) -> bytes:
    return rewrite(log_bytes, {e.index: None for e in tcg.parse(log_bytes).events if pick(e)})


def without_ebs(e) -> bool:
    return e.pcr == 5 and e.type == tcg.EV_EFI_ACTION and e.data.rstrip(b"\x00") in EBS


def without_pcr0_blob(e) -> bool:
    return e.pcr == 0 and e.type == tcg.EV_EFI_PLATFORM_FIRMWARE_BLOB


def index_of(log_bytes: bytes, pcr: int, etype: int) -> int:
    return next(e.index for e in tcg.parse(log_bytes).events if e.pcr == pcr and e.type == etype)


def truth(edit):
    """protected_boot(), but the TPM (PCR 0-9, 14 and 10) and IMA's boot_aggregate hold the log changed by edit(): a
    change made before the kernel started. Returns (true_log, sent_log, ima_bytes, pcrs, body); sent_log is
    protected_boot()'s log, which lacks the change."""
    sent, _, _, body = protected_boot()
    true_log = edit(sent)
    ima_bytes = ima_with_boot_aggregate(raw_ima("fc45-generic"), aggregate(true_log))
    pcrs = quoted_pcrs("fc45-generic")
    pcrs.update({p: v for p, v in tcg.parse(true_log).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    return true_log, sent, ima_bytes, pcrs, body


def error_separator_pcr5(log_bytes: bytes) -> bytes:
    """The firmware reports a measurement error in PCR 5 (separator value 1 instead of 0)."""
    return rewrite(log_bytes, {index_of(log_bytes, 5, tcg.EV_SEPARATOR): tcg_event(5, tcg.EV_SEPARATOR, b"\x01\x00\x00\x00")})


def second_separator_pcr5(log_bytes: bytes) -> bytes:
    """A second PCR 5 separator, directly after the first one (long before the kernel)."""
    return rewrite(log_bytes, insert_before={index_of(log_bytes, 6, tcg.EV_SEPARATOR):
                                             tcg_event(5, tcg.EV_SEPARATOR, b"\x00" * 4)})


def contradicting_pcr5_action(log_bytes: bytes) -> bytes:
    """A PCR 5 EV_EFI_ACTION whose logged text is not what was extended."""
    first = next(e.index for e in tcg.parse(log_bytes).events if e.pcr == 5 and e.type == tcg.EV_EFI_ACTION)
    return rewrite(log_bytes, insert_before={first: tcg_event(5, tcg.EV_EFI_ACTION, b"Exit Boot Services Invocation",
                                                              b"not this text")})


def remote(harness, log_bytes, pcrs, ima_bytes, body, **kw):  # noqa: F811
    return appraise(harness, "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=protected_runtime(body), **kw)


def local(monkeypatch, path, log_bytes, pcrs, ima_bytes, body):
    out = _local(monkeypatch, path, log_bytes, pcrs, ima_bytes)
    checks = evaluate(out.measured, RuntimeState(**protected_runtime(body)), WK, out.context)
    return out, {c.id: c for c in checks}, eac_v2_verdict(checks)


def count_quote_checks(monkeypatch) -> list:
    from tgos.verifier import service
    calls = []
    real = service.quote.verify_quote

    def counting(*a, **kw):
        r = real(*a, **kw)
        calls.append(r)
        return r
    monkeypatch.setattr(service.quote, "verify_quote", counting)
    return calls


# === RG-1: a failure recorded in an unread PCR is hidden by leaving its event out ===========================================
HIDDEN = [("error separator in PCR 5", error_separator_pcr5, "measurement error separators in PCR [5]", ("MB-2",)),
          ("second separator in PCR 5", second_separator_pcr5, "second EV_SEPARATOR in PCR 5", ("MB-2", "K-1")),
          ("PCR 5 event text contradicts its digest", contradicting_pcr5_action, "event data contradicts digests",
           ("MB-2",))]


@pytest.mark.parametrize("name, edit, problem, ids", HIDDEN, ids=[h[0] for h in HIDDEN])
def test_rg1_remote_a_failure_in_an_unread_pcr_cannot_be_stripped_into_a_pass(harness, name, edit, problem, ids):  # noqa: F811
    true_log, sent, ima_bytes, pcrs, body = truth(edit)
    whole = by_id(remote(harness, true_log, pcrs, ima_bytes, body))        # the attester sends the whole log
    assert whole["MB-1"]["status"] == PASS and problem in whole["MB-2"]["detail"], whole["MB-2"]["detail"]
    assert {i: whole[i]["status"] for i in ids} == {i: FAIL for i in ids}
    res = remote(harness, sent, pcrs, ima_bytes, body)                      # same TPM; the event left out of the log
    c = by_id(res)
    assert res["quote"]["ok"] and res["boot"]["boot_seal"]["state"] == "ok" and "D-107" in c["MB-1"]["detail"]
    # SAFE: what the TPM-bound log fails may not become a pass because the attester left the event out
    assert {i: c[i]["status"] for i in ids if c[i]["status"] == PASS} == {}, \
        {i: (c[i]["status"], c[i]["detail"][:120]) for i in ids}


@pytest.mark.parametrize("name, edit, problem, ids", HIDDEN, ids=[h[0] for h in HIDDEN])
def test_rg1_local_a_failure_in_an_unread_pcr_cannot_be_left_out_into_a_pass(monkeypatch, tmp_path, name, edit,
                                                                             problem, ids):
    true_log, sent, ima_bytes, pcrs, body = truth(edit)
    _, whole, _ = local(monkeypatch, tmp_path / "whole", true_log, pcrs, ima_bytes, body)
    assert problem in whole["MB-2"].detail and {i: whole[i].status for i in ids} == {i: FAIL for i in ids}
    out, c, _ = local(monkeypatch, tmp_path / "gap", sent, pcrs, ima_bytes, body)
    assert out.context.log_gap == (5,) and out.context.boot_seal == "ok"
    assert {i: c[i].status for i in ids if c[i].status == PASS} == {}, {i: (c[i].status, c[i].detail[:120]) for i in ids}


# === RG-2: MB-1's text says more than the evidence shows ==================================================================
def test_rg2_remote_mb1_does_not_blame_the_firmware_for_what_the_attester_left_out(harness):  # noqa: F811
    """The TPM-bound truth: the firmware's log was complete, the attester removed one event. The signed result still
    says, as fact, that the firmware left it out and that nothing at all was extended after the kernel started (the
    seal covers PCR 0-9 only; PCR 14 is not in boot_aggregate)."""
    _, sent, ima_bytes, pcrs, body = truth(second_separator_pcr5)
    mb1 = by_id(remote(harness, sent, pcrs, ima_bytes, body))["MB-1"]
    assert "D-107" in mb1["detail"]
    text = mb1["detail"] + " " + mb1["remediation"]
    overclaims = [t for t in ("this is the firmware's log", "That is a firmware bug",
                              "so nothing was extended after the kernel started", "restarting does not help")
                  if t in text]
    assert overclaims == [], overclaims


# === RG-3: the author's 'false value' test never reaches the second quote try ============================================
def test_rg3_the_authors_false_value_test_never_runs_the_second_try(harness, monkeypatch):  # noqa: F811
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    gap_log = dropped(log_bytes, without_ebs)
    calls = count_quote_checks(monkeypatch)
    # tests/test_firmware_log_gap.py::test_remote_a_false_value_for_an_unread_pcr_does_not_verify claims the replay's
    # value for PCR 5: equal to the replay, so the gate (some unread PCR differs from the replay) is closed
    remote(harness, gap_log, pcrs, ima_bytes, body, claimed={5: tcg.parse(gap_log).replay("sha256")[5]})
    assert len(calls) == 2, len(calls)                      # _admit and the first try only
    calls.clear()
    # what that test means to show: a value that is neither the replay's nor the TPM's runs the second try, which fails
    res = remote(harness, gap_log, pcrs, ima_bytes, body, claimed={5: os.urandom(32)})
    assert len(calls) == 3 and not calls[-1].ok and calls[-1].pcr_digest_matches is False
    assert not res["quote"]["ok"] and "D-107" not in by_id(res)["MB-1"]["detail"]
    calls.clear()
    # the TPM's own PCR 5, but a false value for another unread PCR: the second try runs and fails too
    res = remote(harness, gap_log, pcrs, ima_bytes, body, claimed={3: os.urandom(32)})
    assert len(calls) == 3 and not res["quote"]["ok"] and by_id(res)["SB-1"]["status"] == UNKNOWN


def test_rg3_the_authors_policy_pcr_test_never_runs_the_second_try(harness, monkeypatch):  # noqa: F811
    """tests/test_firmware_log_gap.py::test_remote_the_policy_pcrs_never_come_from_the_attester drops a PCR 4 event
    only: every unread PCR replays, so the gate is closed and only the first try (as before D-107) is tested."""
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    first4 = next(e.index for e in tcg.parse(log_bytes).events
                  if e.pcr == 4 and e.type not in (tcg.EV_SEPARATOR, tcg.EV_NO_ACTION))
    calls = count_quote_checks(monkeypatch)
    remote(harness, dropped(log_bytes, lambda e: e.index == first4), pcrs, ima_bytes, body)
    assert len(calls) == 2, len(calls)


# === RG-4: the signed result calls the TPM's values a replay ==============================================================
def test_rg4_the_seal_field_replayed_pcr0_9_is_the_replay(harness):  # noqa: F811
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    gap_log = dropped(log_bytes, without_ebs)
    seal = remote(harness, gap_log, pcrs, ima_bytes, body)["boot"]["boot_seal"]
    rep = tcg.parse(gap_log).replay("sha256")
    tpm = hashlib.sha256(b"".join(pcrs[p] for p in range(10))).hexdigest()
    assert seal["state"] == "ok" and seal["replayed_pcr0_9"] == tpm          # what it holds now
    assert seal["replayed_pcr0_9"] == hashlib.sha256(b"".join(rep[p] for p in range(10))).hexdigest(), \
        "BootSeal.replayed_pcr0_9 holds H(TPM PCR 0-9), not the replay, when the seal is checked against the TPM"


# === holds: root after boot ==================================================================================================
@pytest.mark.parametrize("pcr", UNREAD)
@pytest.mark.parametrize("how", ["extend only", "extend and append the event", "extend, next to a firmware gap"])
def test_hold_remote_post_boot_extension_of_an_unread_pcr_is_never_excused(harness, pcr, how):  # noqa: F811
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    later = dict(pcrs)
    later[pcr] = extend(pcrs[pcr], b"root, after the kernel started")
    sent = log_bytes
    if how == "extend and append the event":
        sent = log_bytes + tcg_event(pcr, tcg.EV_EFI_ACTION, b"root, after the kernel started")
    elif how == "extend, next to a firmware gap":
        sent = dropped(log_bytes, without_pcr0_blob if pcr == 5 else without_ebs)
    res = remote(harness, sent, later, ima_bytes, body)
    c, v = by_id(res), res["verdicts"]["eac_linux_v2_platform_requirements"]
    # with the event appended the log replays (MB-1 passes, as before D-107); the seal against the replay catches it
    assert "D-107" not in c["MB-1"]["detail"], c["MB-1"]["detail"]
    assert c["MB-1"]["status"] == (PASS if how == "extend and append the event" else FAIL)
    assert res["boot"]["boot_seal"]["state"] == "mismatch" and c["MB-2"]["status"] == FAIL
    assert state(res) == "not_met" and {"SB-1", "K-1", "K-6"} <= set(v["unverified"]), v


@pytest.mark.parametrize("pcr", UNREAD)
def test_hold_local_post_boot_extension_of_an_unread_pcr_is_never_excused(monkeypatch, tmp_path, pcr):
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    later = dict(pcrs)
    later[pcr] = extend(pcrs[pcr], b"root, after the kernel started")
    out, c, v = local(monkeypatch, tmp_path, dropped(log_bytes, without_pcr0_blob if pcr == 5 else without_ebs),
                      later, ima_bytes, body)
    assert out.context.boot_seal == "mismatch" and "D-107" not in c["MB-1"].detail
    assert {"SB-1", "K-1", "K-6"} <= set(v["unverified"]), v


def test_hold_remote_a_forged_boot_aggregate_for_the_extended_pcrs_is_not_bound(harness):  # noqa: F811
    """Root extends PCR 5 after boot and sends an IMA list whose boot_aggregate is H(the TPM's PCR 0-9 now): the TPM's
    PCR 10 holds the real list, so no prefix of the forged one reproduces the quote and the seal is missing."""
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    later = dict(pcrs)
    later[5] = extend(pcrs[5], b"after boot")
    forged = ima_with_boot_aggregate(ima_bytes, hashlib.sha256(b"".join(later[p] for p in range(10))).digest())
    res = remote(harness, dropped(log_bytes, without_ebs), later, forged, body)
    assert res["boot"]["boot_seal"]["state"] == "missing" and "D-107" not in by_id(res)["MB-1"]["detail"]
    assert by_id(res)["SB-1"]["status"] == UNKNOWN


# === holds: the second quote try ============================================================================================
@pytest.mark.parametrize("pcr", [2, 4, 7, 8, 9, 14])
def test_hold_remote_a_forged_policy_pcr_never_verifies_in_the_second_try(harness, monkeypatch, pcr):  # noqa: F811
    """The log forges a policy PCR (an event left out) and also differs in PCR 5, so the second try runs; the attester
    claims the TPM's true value for every PCR. The second try still takes the policy PCR from the replay."""
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    first = next(e.index for e in tcg.parse(log_bytes).events
                 if e.pcr == pcr and e.type not in (tcg.EV_SEPARATOR, tcg.EV_NO_ACTION))
    sent = dropped(log_bytes, lambda e: without_ebs(e) or e.index == first)
    calls = count_quote_checks(monkeypatch)
    res = remote(harness, sent, pcrs, ima_bytes, body)
    assert len(calls) == 3 and not calls[-1].ok                              # the second try ran and failed
    assert not res["quote"]["ok"] and "D-107" not in by_id(res)["MB-1"]["detail"]
    assert state(res) == "not_met"


@pytest.mark.parametrize("pair", [(0, 1), (5, 6)])
def test_hold_remote_bytes_shifted_between_adjacent_unread_pcrs_do_not_verify(harness, pair):  # noqa: F811
    """PCR 0/1 and 5/6 are adjacent in the quote's digest and both come from the attester in the second try."""
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    a, b = pair
    joined = pcrs[a] + pcrs[b]
    res = remote(harness, dropped(log_bytes, without_ebs), pcrs, ima_bytes, body,
                 claimed={a: joined[:33], b: joined[33:]})
    assert not res["quote"]["ok"] and "D-107" not in by_id(res)["MB-1"]["detail"]


@pytest.mark.parametrize("left_out", [5, 10])
def test_hold_remote_a_quote_without_an_unread_pcr_or_pcr10_is_not_excused(harness, left_out):  # noqa: F811
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    res = remote(harness, dropped(log_bytes, without_ebs), pcrs, ima_bytes, body,
                 selection=tuple(p for p in QUOTE_PCRS if p != left_out))
    assert "D-107" not in by_id(res)["MB-1"]["detail"] and by_id(res)["SB-1"]["status"] == UNKNOWN
    assert state(res) == "not_met"


# === holds: MB-1 and the verdict =============================================================================================
GAPS = {"0": [0], "1": [1], "3": [3], "5": [5], "6": [6], "0,1,3,5,6": [0, 1, 3, 5, 6]}


@pytest.mark.parametrize("gap", GAPS.values(), ids=GAPS.keys())
def test_hold_an_excused_gap_never_passes_mb1_and_is_never_met(harness, monkeypatch, tmp_path, gap):  # noqa: F811
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    sent = dropped(log_bytes, lambda e: e.pcr in gap and e.type != tcg.EV_NO_ACTION)
    res = remote(harness, sent, pcrs, ima_bytes, body)
    c = by_id(res)
    assert c["MB-1"]["status"] == FAIL and "D-107" in c["MB-1"]["detail"] and c["MB-1"]["evidence"]["log_gap"] == gap
    assert state(res) == "not_met" and "MB-1" in res["verdicts"]["eac_linux_v2_platform_requirements"]["failing"]
    out, lc, v = local(monkeypatch, tmp_path, sent, pcrs, ima_bytes, body)
    assert list(out.context.log_gap) == gap and lc["MB-1"].status == FAIL and v["state"] == "not_met"


# === holds: no positive fact comes from an unread PCR ==========================================================================
@pytest.mark.parametrize("target", UNREAD)
def test_hold_policy_pcr_events_copied_into_an_unread_pcr_make_no_check_better(harness, target):  # noqa: F811
    """Every record of PCR 2, 4, 7, 8, 9 and 14 copied into an unread PCR of the sent log (already gapped in PCR 5 or 0):
    no check moves towards PASS. Relabelled authorities, kernel command lines, boot applications and MOK events there
    are not read."""
    log_bytes, ima_bytes, pcrs, body = protected_boot()
    base_log = dropped(log_bytes, without_pcr0_blob if target == 5 else without_ebs)
    copies = b""
    for idx, start, end in records(base_log):
        rec = base_log[start:end]
        if int.from_bytes(rec[:4], "little") in (2, 4, 7, 8, 9, 14):
            copies += target.to_bytes(4, "little") + rec[4:]
    base = by_id(remote(harness, base_log, pcrs, ima_bytes, body))
    res = by_id(remote(harness, base_log + copies, pcrs, ima_bytes, body))
    assert "D-107" in base["MB-1"]["detail"] and "D-107" in res["MB-1"]["detail"]
    better = {i: (base[i]["status"], res[i]["status"]) for i in base
              if i in res and RANK.get(res[i]["status"], 0) > RANK.get(base[i]["status"], 0)}
    assert better == {}, better
