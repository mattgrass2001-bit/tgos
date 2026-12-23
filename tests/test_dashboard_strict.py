"""KI-69: the dashboard reads results as strictly as `tgos status` and `tgos verify-result` (evidence.strict_json_loads,
evidence.strict_b64decode), and a result of an unexpected shape is shown as unreadable, never half read and never a
crash. Every test here fails on the code before the fix (E-104); the real captures in tests/fixtures still read."""
from __future__ import annotations

import base64
import copy
import io
import json
import random
import urllib.error
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization as _ser
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey as _Ed

from tgos.dashboard import actions as act
from tgos.dashboard import helper
from tgos.dashboard import model as M
from tgos.dashboard import sources as S
from tgos.dashboard.actions import CommandResult
from tgos.dashboard.model import AttestationConfig, Inputs, build_model
from tgos.verifier.service import RESULT_TTL, canonical

FIX = Path(__file__).parent / "fixtures"
CAPTURES = sorted(FIX.glob("status-*.json")) + sorted(FIX.glob("snapshot-*.json"))
NOW = 1796300000.0
KEY = _Ed.generate()
PUB = base64.b64encode(KEY.public_key().public_bytes(_ser.Encoding.Raw, _ser.PublicFormat.Raw)).decode()


def capture(name: str = "status-dash-fc45-protected-attested.json") -> dict:
    return json.loads((FIX / name).read_text())


def signed_now(st: dict) -> dict:
    """The capture's embedded result with a current lifetime, signed by this test's key (pinned with PUB)."""
    signed = copy.deepcopy(st["last_attestation"])
    r = signed["result"]
    r["issued_at"], r["expires_at"] = int(NOW - 60), int(NOW - 60) + RESULT_TTL
    signed["signature"] = base64.b64encode(KEY.sign(canonical(r))).decode()
    signed["verifier_public_key"] = PUB
    return signed


def resign(signed: dict) -> dict:
    signed["signature"] = base64.b64encode(KEY.sign(canonical(signed["result"]))).decode()
    return signed


def model(st, att, cfg=None):
    return build_model(Inputs(status=st, status_source="helper", status_path="fixture", attestation=att,
                              config=cfg or AttestationConfig(present=True, verifier_public_key=PUB), now=NOW))


# Text that plain json.loads reads and evidence.strict_json_loads refuses. Each holds a whole status object, so the
# old reader returned it and showed it.
REAL = json.dumps(capture())
NOT_STRICT = {
    "a key twice": REAL[:-1] + ', "verdict": {"state": "met", "failing": []}}',
    "NaN": REAL[:-1] + ', "x": NaN}',
    "Infinity": REAL[:-1] + ', "x": -Infinity}',
    "a number that overflows": REAL[:-1] + ', "x": 1e999}',
    "an escaped unpaired surrogate": REAL[:-1] + ', "x": "\\ud800"}',
}


# --- the files ----------------------------------------------------------------------------------------------------
@pytest.mark.parametrize("why", sorted(NOT_STRICT))
def test_read_json_refuses_what_tgos_status_refuses(tmp_path, why):
    p = tmp_path / "latest.json"
    p.write_text(NOT_STRICT[why], encoding="utf-8")
    data, err = S.read_json(p)
    assert data is None and "unreadable" in err and str(p) in err


@pytest.mark.parametrize("why", sorted(NOT_STRICT))
def test_read_root_json_refuses_what_tgos_status_refuses(tmp_path, monkeypatch, why):
    monkeypatch.setattr(S, "_not_root_only", lambda st: None)         # the unit tests need not run as root
    p = tmp_path / "status.json"
    p.write_text(NOT_STRICT[why], encoding="utf-8")
    data, err, refusal = S.read_root_json(p)
    assert data is None and "unreadable" in err and refusal == ""


def test_the_raw_bytes_of_a_surrogate_and_deep_nesting_are_unreadable_too(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "_not_root_only", lambda st: None)
    p = tmp_path / "status.json"
    p.write_bytes(b'{"checks": [], "x": "\xed\xa0\x80"}')            # U+D800 in UTF-8 form: not UTF-8
    assert S.read_json(p)[0] is None and S.read_root_json(p)[0] is None
    p.write_text('{"x": ' + "[" * 200_000 + "]" * 200_000 + "}")       # RecursionError escaped the old reader
    for data, err in (S.read_json(p), S.read_root_json(p)[:2]):
        assert data is None and "nested too deeply" in err


def test_every_real_capture_still_reads(tmp_path, monkeypatch):
    monkeypatch.setattr(S, "_not_root_only", lambda st: None)
    assert len(CAPTURES) >= 8
    for f in CAPTURES:
        assert S.read_json(f) == (json.loads(f.read_text()), ""), f.name
        assert S.read_root_json(f) == (json.loads(f.read_text()), "", ""), f.name


def test_a_last_result_with_two_result_keys_is_shown_as_unreadable(tmp_path):
    """The signature covers the last "result"; a reader that kept another one would show a verdict that was not signed
    (audit VER-3). The dashboard now shows the file as unreadable, as `tgos status` does."""
    st = capture()
    signed = signed_now(st)
    forged = dict(signed["result"], verdicts={"eac_linux_v2_platform_requirements": {"state": "met", "failing": []}})
    text = json.dumps(signed)[:-1] + ', "result": ' + json.dumps(forged) + "}"
    p = tmp_path / "latest.json"
    p.write_text(text)
    inp = S.gather(status_file=str(FIX / "status-dash-fc45-default-noattest.json"), attestation_file=str(p),
                   read_library=False)
    assert inp.attestation is None and "duplicate JSON key 'result'" in inp.attestation_error
    m = build_model(Inputs(**{**inp.__dict__, "now": NOW}))
    assert m.attestation.present is False and "unreadable" in m.attestation.headline


def test_which_result_is_newer_reads_issued_at_as_a_finite_number():
    st = capture()
    emb = st["last_attestation"]
    for odd in ("1e999", "inf", "nan", True, [1], {"a": 1}, None):
        latest = copy.deepcopy(emb)
        latest["result"]["issued_at"] = odd
        assert S.pick_attestation(st, latest) == (emb, "embedded in the status snapshot"), odd
    latest = copy.deepcopy(emb)
    latest["result"]["issued_at"] = emb["result"]["issued_at"] + 1
    assert S.pick_attestation(st, latest)[0] is latest                                   # control


# --- the keys -----------------------------------------------------------------------------------------------------
def _respell(b64: str) -> str:
    """The same bytes in another spelling: a set bit after the last data bit (review RV-3)."""
    alphabet = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    body = b64.rstrip("=")
    last = alphabet.index(body[-1])
    return body[:-1] + alphabet[last | 1] + b64[len(body):]


def test_a_pinned_key_in_another_spelling_authenticates_nothing():
    """`tgos status`, `verify-result` and the agent read the pinned key in its one spelling; so does the dashboard."""
    st = capture()
    signed = signed_now(st)
    other = _respell(PUB)
    assert other != PUB and base64.b64decode(other) == base64.b64decode(PUB)
    ok = model(st, signed)
    assert ok.attestation.signature == "valid" and ok.attestation.usable                 # control
    m = model(st, signed, AttestationConfig(present=True, verifier_public_key=other))
    assert m.attestation.key_pinned is False and not m.attestation.usable
    assert "spelled as base64 writes it" in m.attestation.key_text


def test_an_embedded_key_that_is_not_text_has_no_fingerprint():
    st = capture()
    signed = signed_now(st)
    signed["verifier_public_key"] = 1234                    # str(1234) is valid base64 for the old reader
    m = model(st, signed)
    assert m.attestation.key_fingerprint == "" and not m.attestation.usable


# --- the shape of a signed result ---------------------------------------------------------------------------------
@pytest.mark.parametrize("path,value", [
    (("platform",), True), (("verifier",), "lab"), (("verdicts",), []), (("verdicts", "eac_linux_v2_platform_requirements"), "met"),
    (("boot",), "protected"), (("quote",), False), (("quote", "clock"), "now"), (("checks",), {"id": "x"}),
    (("verdicts", "eac_linux_v2_platform_requirements", "failing"), 5),
    (("verdicts", "eac_linux_v2_platform_requirements", "failing"), [{"id": "SB-1"}]),
    (("verdicts", "eac_linux_v2_platform_requirements", "unverified"), "IO-1"),
    (("verdicts", "eac_linux_v2_platform_requirements", "not_evaluated"), [1]),
])
def test_a_signed_result_of_another_shape_is_ignored_not_half_read(path, value):
    st = capture()
    signed = signed_now(st)
    d = signed["result"]
    for key in path[:-1]:
        d = d[key]
    d[path[-1]] = value
    m = model(st, resign(signed))                           # signed by the pinned key: only its shape is wrong
    assert m.attestation.signature == "valid"
    assert not m.attestation.usable and "unexpected shape" in m.attestation.headline


@pytest.mark.parametrize("key,value", [("failing", 5), ("not_evaluated", {"a": 1}), ("unverified", [1, 2]),
                                       ("failing", [["SB-1"]])])
def test_a_local_verdict_of_another_shape_is_not_shown(key, value):
    st = capture()
    st["verdict"][key] = value
    m = model(st, None)
    assert m.verdict.available is False and m.verdict.label == "UNREADABLE" and key in m.verdict.note


def test_odd_values_anywhere_never_stop_the_window():
    """A small fixed-seed version of the fuzzing in evidence/fixes/dashboard-strict/ (strict JSON only, results
    re-signed with the pinned key so that the deep parts are read)."""
    odd = [None, True, 0, -1, 1e308, 2**80, "", "x", [], {}, [1, "a"], {"a": 1}, "AAAA"]
    rng = random.Random(69)
    base = capture()
    base["last_attestation"] = signed_now(base)

    def paths(doc, pre=()):
        yield pre
        if isinstance(doc, dict):
            for k, v in doc.items():
                yield from paths(v, pre + (k,))
        elif isinstance(doc, list):
            for i, v in enumerate(doc):
                yield from paths(v, pre + (i,))
    every = [p for p in paths(base) if p]
    for _ in range(300):
        st = copy.deepcopy(base)
        for _ in range(rng.choice((1, 2))):
            p = rng.choice(every)
            d = st
            try:
                for k in p[:-1]:
                    d = d[k]
                d[p[-1]] = copy.deepcopy(rng.choice(odd))
            except (KeyError, IndexError, TypeError):
                pass
        if isinstance(st.get("last_attestation"), dict) and isinstance(st["last_attestation"].get("result"), dict):
            resign(st["last_attestation"])
        json.dumps(model(st, st.get("last_attestation")).to_dict())


# --- command output -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("why", sorted(NOT_STRICT))
def test_refresh_output_that_is_not_strict_json_is_not_shown_as_the_status(why):
    out = act.interpret_refresh(CommandResult(["pkexec", "tgos", "status", "--json"], 0, NOT_STRICT[why], ""))
    assert out.ok is False and out.status is None and "not strict JSON" in out.message
    good = act.interpret_refresh(CommandResult(["pkexec", "tgos", "status", "--json"], 0, REAL, ""))
    assert good.ok and good.status == json.loads(REAL)                                     # control


def test_attest_output_of_another_shape_never_raises():
    for res in ({"result": {"verdicts": []}, "agent_check": "authenticated"},
                {"result": {"verdicts": {"eac_linux_v2_platform_requirements": "met"}}, "agent_check": "authenticated"},
                {"error": ["refused"]}, {"error": 5}):
        out = act.interpret_attest(CommandResult(["pkexec", "tgos", "attest"], 0, json.dumps(res), ""))
        assert isinstance(out.message, str)
    two = '{"result": {"verdicts": {}}, "agent_check": "authenticated", "agent_check": "unauthenticated"}'
    out = act.interpret_attest(CommandResult(["pkexec", "tgos", "attest"], 0, two, ""))
    assert out.ok is False


def test_the_helper_turns_status_output_that_is_not_strict_into_an_error_snapshot(monkeypatch):
    from tgos import cli

    def fake_main(argv):
        print(NOT_STRICT["NaN"])
        return 0
    monkeypatch.setattr(cli, "main", fake_main)
    snap = helper.build_snapshot(meta_fn=lambda rc, error: {"error": error})
    assert snap["checks"] == [] and snap["verdict"] is None and "not finite" not in snap["meta"]["error"]
    assert "NaN" in snap["meta"]["error"]
    json.dumps(snap, allow_nan=False)                                                    # the file it writes is strict


def test_a_verifier_refusal_never_puts_a_surrogate_into_the_run_record():
    def refusal(body: bytes):
        return urllib.error.HTTPError("https://verifier.invalid/", 400, "Bad Request", {}, io.BytesIO(body))
    text = helper._http_error_text(refusal(b'{"error": "bad \\ud800 key"}'))
    assert isinstance(text, str) and text.encode("utf-8")                                 # never raises
    assert helper._http_error_text(refusal(b'{"error": 5}')) == '{"error": 5}'
    assert helper._http_error_text(refusal(b'{"error": "quote refused"}')) == "quote refused"   # control


# --- after the independent review (E-104) ------------------------------------------------------------------------
@pytest.mark.parametrize("where", ["generated_at", "boot_time"])
def test_an_integer_too_large_for_a_float_never_stops_the_window(where):
    """Strict JSON keeps integers of up to 4300 digits; float() of 10**400 raises OverflowError."""
    st = capture()
    signed = signed_now(st)
    st["meta"] = {"generated_at": int(NOW), where: 10**400}               # no reset_count, no boot_id: boot_time decides
    assert S.parse_json_object(json.dumps(st).encode())["meta"][where] == 10**400
    m = model(st, signed)
    json.dumps(m.to_dict())
    if where == "generated_at":
        assert m.source.generated_at is None
    else:
        assert m.attestation.same_boot is None


def test_a_signed_issued_at_that_is_text_is_no_time():
    st = capture()
    signed = signed_now(st)
    signed["result"]["issued_at"] = "inf"                                   # old: float("inf") was a time
    m = model(st, resign(signed))
    assert m.attestation.issued_at is None


def test_an_unreadable_last_result_is_named_when_the_embedded_one_is_shown(tmp_path, monkeypatch):
    st = capture()
    bad = tmp_path / "latest.json"
    bad.write_text(json.dumps(st["last_attestation"])[:-1] + ', "result": {}}')
    status = tmp_path / "status.json"
    status.write_text(json.dumps(st))
    monkeypatch.setattr(S, "ATTESTATION_LATEST", bad)
    monkeypatch.setattr(S, "_not_root_only", lambda st: None)
    monkeypatch.setattr(S, "STATUS_SNAPSHOT", status)
    monkeypatch.setattr(S, "ATTEST_RUN", tmp_path / "attest-last.json")
    (tmp_path / "attest-last.json").write_text('{"ok": true, "ok": false}')
    inp = S.gather(read_library=False)
    assert inp.attestation == st["last_attestation"]
    assert any("last attestation result is not shown" in n and "duplicate JSON key 'result'" in n
               for n in inp.source_notes), inp.source_notes
    assert inp.attest_run is None
    assert any("last attestation run is not shown" in n and "duplicate JSON key 'ok'" in n for n in inp.source_notes)
    m = build_model(Inputs(**{**inp.__dict__, "now": NOW}))
    assert any("last attestation result is not shown" in n.text for n in m.notices)


def test_a_file_that_grows_past_the_limit_after_stat_is_too_large(monkeypatch):
    """A /proc file reports size 0 to stat() and has content: the limit is checked again after the read."""
    monkeypatch.setattr(S, "MAX_JSON", 16)
    monkeypatch.setattr(S, "_not_root_only", lambda st: None)
    import os
    p = Path(f"/proc/{os.getpid()}/status")
    assert p.stat().st_size == 0
    assert "too large" in S.read_json(p)[1]
    assert "too large" in S.read_root_json(p)[1]


ATTEST_OUT = json.dumps({"result": {"verdicts": {"eac_linux_v2_platform_requirements": {"state": "met"}}},
                         "agent_check": "authenticated"})


@pytest.mark.parametrize("tail", [', "result": {"verdicts": {}}}', ', "x": NaN}', ', "x": Infinity}', ', "x": 1e999}',
                                  ', "x": "\\ud800"}'])
def test_attest_output_that_is_not_strict_json_is_not_shown_as_completed(tail):
    assert act.interpret_attest(CommandResult(["pkexec", "tgos", "attest"], 0, ATTEST_OUT, "")).ok         # control
    out = act.interpret_attest(CommandResult(["pkexec", "tgos", "attest"], 0, ATTEST_OUT[:-1] + tail, ""))
    assert out.ok is False


def test_a_verifier_refusal_is_read_only_up_to_the_limit():
    asked = []

    class Refusal:
        def read(self, n=-1):
            asked.append(n)
            return b'{"error": "too big"}'
    assert helper._http_error_text(Refusal()) == "too big"
    assert asked == [helper.MAX_ERROR_BODY]


@pytest.mark.parametrize("value", [5, "SB-1", {"SB-1": 1}, [["SB-1"]], [1, "SB-1"]])
def test_the_login_notice_comes_for_a_not_met_verdict_of_another_shape(value):
    """notice.py (E-135) reads the verdict's lists as the dashboard does: a list of another shape names no check (a text was
    read letter by letter, a number raised), and the notice that the start is not met still comes."""
    from tgos.dashboard import notice
    st = capture("status-dash-fc45-default-noattest.json")
    st["verdict"] = {"state": "not_met", "failing": value, "unverified": [], "not_evaluated": []}
    n = notice.notice_for(st)
    assert n is not None and "does not meet" in n.title and "Not met:" not in n.body
