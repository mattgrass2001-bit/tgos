"""INV-07: one session gives one signed result, also when the same evidence arrives twice at the same moment, and evidence with another endorsement key is refused without using the session
up (with another attestation key: tests/test_protocol_hardening.py, test_a_session_cannot_be_burnt_by_a_party_that_only_knows_its_id).

The verifier looks at the session twice: when the evidence comes in, and again, under its lock, when it uses the session up (service.Verifier._consume). A second look that let everything
through was noticed by no test, because every test sends the second evidence after the first one was answered; the first look then refuses it."""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

import test_ima_seal as S
import test_verdict_r4 as V
from test_ima_seal import harness  # noqa: F401
from tgos.verifier.service import VerifierError


def test_the_same_evidence_twice_at_once_gives_one_result(harness, monkeypatch):  # noqa: F811
    verifier = harness[1]
    log, ima, pcrs, _ = V.remeasure("")
    sid, body = S.evidence_body(harness, V.VM, log, pcrs, ima, runtime=V.runtime_txt())
    both, admit = threading.Barrier(2, timeout=60), verifier._admit

    def together(*args):
        evidence = admit(*args)
        both.wait()                                                             # both were found good before either of them uses the session up
        return evidence
    monkeypatch.setattr(verifier, "_admit", together)

    def send(_):
        try:
            return verifier.appraise(sid, body)["result"]["session_id"]
        except VerifierError as exc:
            return str(exc)
    with ThreadPoolExecutor(2) as pool:
        answers = sorted(pool.map(send, range(2)))
    assert both.n_waiting == 0 and not both.broken
    assert sorted(a == sid for a in answers) == [False, True], answers
    assert "unknown, expired or already used session" in answers


def test_evidence_with_another_endorsement_key_is_refused_and_the_session_stays_open(harness):  # noqa: F811
    log, ima, pcrs, _ = V.remeasure("")
    sid, body = S.evidence_body(harness, V.VM, log, pcrs, ima, runtime=V.runtime_txt())
    with pytest.raises(VerifierError, match=r"evidence keys differ from the keys bound at session creation \(session left open\)"):
        harness[1].appraise(sid, body | {"ek_public": body["ak_public"]})       # a key that can be read, of the same TPM
    assert harness[1].appraise(sid, body)["result"]["session_id"] == sid         # control: the same evidence with its own keys, in the same session
