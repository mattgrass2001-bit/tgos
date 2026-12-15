"""Reviewer: strict JSON (audit VER-3, VER-5) at every depth and spelling, and what still reaches a signed result."""
from __future__ import annotations

import json

import pytest

import test_protocol_hardening as ph
from tgos.evidence import derive_nonce, strict_json_loads
from tgos.verifier import service


@pytest.mark.parametrize("doc", [
    b'{"a": {"b": 1, "b": 2}}',                               # nested object
    b'[{"x": 1}, {"y": 1, "y": 1}]',                          # inside an array, same value twice
    b'{"result": 1, "\\u0072esult": 2}',                      # same key, one spelled with an escape
    b'{"r\\u00e9sult": 1, "r\\u00E9sult": 2}',                # escapes differing in hex case
    b'{"a": {"b": {"c": {"d": {"e": 1, "e": 1}}}}}',
])
def test_rv_duplicate_keys_refused_at_any_depth_and_spelling(doc):
    with pytest.raises(ValueError, match="duplicate"):
        strict_json_loads(doc)


@pytest.mark.parametrize("doc", [b'{"a": NaN}', b'{"a": -Infinity}', b'{"a": Infinity}', b'[1e400]', b'[-1E+999]',
                                 b'{"a": 1} {"b": 2}', b'{"a": 1}x', b'[' + b'1' * 5000 + b']'])
def test_rv_non_standard_numbers_constants_trailing_data_and_huge_ints_refused(doc):
    with pytest.raises(ValueError):
        strict_json_loads(doc)


def test_rv_finite_extremes_and_big_ints_within_the_digit_limit_still_read():
    assert strict_json_loads(b'[1.7976931348623157e308, 5e-324, -0.0, 123456789012345678901234567890]')


def _lone_surrogate_runtime(field: str):
    return {field: "\ud800"}


@pytest.mark.parametrize("field", ["kernel_release", "os_id", "virtualization", "proc_cmdline", "lockdown", "selinux",
                                   "cpu_vendor"])
def test_rv_lone_surrogate_in_attester_text_is_not_signed_back(tmp_path, field):
    """RFC 7493 (I-JSON) 2.1 forbids unpaired surrogates; Rust's serde_json refuses `"\\ud800"`, Go's encoding/json turns
    it into U+FFFD (so a Go relying party's canonical form differs and the signature fails). VER-5's rule (the parser
    refuses so that 'nothing non-standard can reach a signed result', service.parse_request_json) should cover it.
    The request is ASCII JSON, accepted by the pre-scan and by strict_json_loads."""
    tpm = ph.QNTPM(tmp_path / "tpm")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    sid, secret, _ = ph.session(v, tpm)
    body = ph.body(tpm, sid, derive_nonce(sid, secret), runtime=_lone_surrogate_runtime(field))
    raw = json.dumps(body).encode()                    # ensure_ascii: the surrogate travels as the escape \ud800
    assert b"\\ud800" in raw and raw.isascii()
    try:
        parsed = service.parse_request_json(raw, service.EVIDENCE_LIMITS)
    except service.VerifierError:
        return                                         # refused: what the fix promises
    try:
        signed = v.appraise(sid, parsed)
    except service.VerifierError:
        return
    canon = service.canonical(signed["result"])
    assert b"\\ud800" not in canon, f"runtime.{field}: an unpaired surrogate is in the signed canonical form"
