"""Fixed-seed mutation fuzzing of what the verifier and `tgos status` read from an attester (E-218).

The targets and their contracts are in tests/fuzzing.py. Every unit run tries a fixed number of mutated inputs per
target from a fixed seed, so a run is repeatable and a failure names the seed and the input number. Longer campaigns:
evidence/fixes/parser-fuzz/campaign.py. A fault planted in a parser's bounds checks, in the IMA template digest check,
in the EK certificate reader, in the policy's handling of attester data, in the verifier's type checks or in the quote
check is caught here (evidence/fixes/parser-fuzz/planted-faults.txt).
"""
from __future__ import annotations

import base64
import collections
import contextlib
import copy
import hashlib
import io
import json
import random
import struct
import time

import fuzzing as F
import pytest
from tgos.agent import agent
from tgos.eventlog import ima, tcg

# inputs per target in every unit run (about 5 s in all); the campaign runs the same targets for minutes
BYTE_INPUTS = {"eventlog": 1500, "ima": 3000, "signature_lists": 3000, "variable_data": 3000, "image_load": 3000,
               "tpm_public": 3000, "tpm_attest": 3000, "tpm_signature": 3000, "ek_certificate": 1500, "pcr11_log": 1500}
# the share of inputs that must get past the parser, so the checks behind it are reached (about half of what the
# fixed seeds give; the IMA list's digest check refuses almost every byte change, so structured_ima covers it)
MIN_PAST_PARSER = {"eventlog": 0.15, "ima": 0.004, "image_load": 0.4, "signature_lists": 0.02, "tpm_attest": 0.12,
                   "tpm_public": 0.12, "tpm_signature": 0.12, "variable_data": 0.25,
                   "pcr11_log": 0.03}         # systemd's log: most byte changes break one record's JSON, which is skipped
STRUCTURED_LOGS = 300
STRUCTURED_IMA = 1500
STRUCTURED_SIGLISTS = 1500
RUNTIME_REPORTS = 120
SIGNED_RESULTS = 600
HTTP_REQUESTS = 150
STRUCTURED_PCR11 = 3000
PCR11_DICTS = 3000


def _run(name: str, n: int, one) -> collections.Counter:
    rng = random.Random(f"tgos-fuzz-{name}")
    seen: collections.Counter = collections.Counter()
    for i in range(n):
        try:
            seen[one(rng)] += 1
        except Exception as exc:     # noqa: BLE001 - every escaping exception is the finding
            raise AssertionError(f"{name}: input {i} of seed 'tgos-fuzz-{name}' raised {type(exc).__name__}: "
                                 f"{str(exc)[:300]}") from exc
    return seen


@pytest.mark.parametrize("name", sorted(F.BYTE_TARGETS))
def test_a_parser_raises_only_its_own_error(name):
    target, seeds = F.BYTE_TARGETS[name]
    pool = seeds()
    assert pool, f"no seed inputs for {name}"
    seen = _run(name, BYTE_INPUTS[name], lambda rng: target(F.mutate(rng, rng.choice(pool))))
    # not vacuous: some mutations are refused, and some get past the parser (an EK certificate: refused for at least
    # three different first reasons, so they reach different steps of the validation)
    refused = {k: v for k, v in seen.items() if k.startswith("refused")}
    if name == "ek_certificate":
        assert len(refused) >= 3, dict(seen)
    else:
        past = BYTE_INPUTS[name] - sum(refused.values())
        assert refused and past >= BYTE_INPUTS[name] * MIN_PAST_PARSER[name], dict(seen)


def test_the_ek_rule_passes_exactly_the_template_l1_area():
    """E-247 (D-123): mutated EK and AK areas; the target compares check_endorsement_key with the L-1 area built from the
    profile's table. Not vacuous: some parse as L-1 and some do not."""
    target, seeds = F.BYTE_TARGETS["tpm_public"]
    pool = seeds()
    seen = _run("tpm_public-ek", 1500, lambda rng: target(F.mutate(rng, rng.choice(pool))))
    assert seen["parsed, L-1"] and seen["parsed"], dict(seen)
    # review RF2-3: every byte of the area's fields changed in turn (59 positions, about 40 changes each)
    seen = _run("structured-ek", 2500, lambda rng: target(F.structured_ek(rng)))
    assert seen["parsed, L-1"] and seen["parsed"] >= 1500, dict(seen)


def test_k11_judges_changed_pcr11_logs_by_its_rule():
    """E-247 (K-11, D-121): phase and TGOS words reordered, changed, dropped or doubled, records that are not plain words,
    and PCR 11 replayed from a random prefix; a PASS must meet the rule as its docstring states it."""
    seen = _run("structured-pcr11", STRUCTURED_PCR11, F.t_pcr11_structured)
    assert seen["K-11 pass"] >= 20 and seen["K-11 fail"] >= STRUCTURED_PCR11 // 2, dict(seen)


def test_a_changed_pcr11_field_is_refused_with_valueerror_or_judged_by_the_rule():
    """E-247: the pcr11_log field of evidence with any JSON value changed."""
    seen = _run("pcr11-dict", PCR11_DICTS, F.t_pcr11_dict)
    assert seen["refused"] and any(k.startswith("accepted") and "pass" in k for k in seen), dict(seen)


def _record_cuts(raw: bytes):
    """Offsets strictly inside each record of an event log: in its header, its last digest, its eventSize, its data."""
    for _, a, b in F._records(raw):
        p = a + 12
        for _ in range(struct.unpack_from("<I", raw, a + 8)[0]):
            p += 2 + F._SIZE[struct.unpack_from("<H", raw, p)[0]]
        yield from sorted(c for c in {a + 1, a + 4, a + 8, a + 11, p - 1, p, p + 1, p + 2, p + 3, b - 1} if a < c < b)


def test_an_event_log_cut_inside_a_record_is_refused():
    """Every genuine log, cut in the middle of each record. The parser tolerates a tail shorter than a record header
    that is only 0x00/0xFF bytes (firmware padding, tcg.parse); every other cut must be refused, not read short."""
    cuts = 0
    for raw in F._files("*/eventlog.bin"):
        for c in _record_cuts(raw):
            cuts += 1
            try:
                tcg.parse(raw[:c])
            except tcg.EventLogError:
                continue
            start = max(a for _, a, _ in F._records(raw) if a < c)
            assert c - start < 12 and set(raw[start:c]) <= {0x00, 0xFF}, f"cut at {c} accepted ({len(raw)} bytes)"
    assert cuts > 5000


def test_well_formed_but_altered_event_logs_go_through_the_whole_policy():
    seen = _run("structured-log", STRUCTURED_LOGS, lambda rng: F.t_eventlog(F.structured_log(rng)))
    assert seen["parsed"] > STRUCTURED_LOGS * 0.9, dict(seen)   # the point: they parse, then reach interpret/evaluate


def test_reframed_ima_lists_are_refused_or_accepted_whole():
    seen = _run("structured-ima", STRUCTURED_IMA, lambda rng: F.t_ima(F.structured_ima(rng)))
    assert seen["refused"] and seen["parsed"], dict(seen)


def test_signature_lists_with_boundary_sizes_are_refused_cleanly():
    seen = _run("structured-siglists", STRUCTURED_SIGLISTS,
                lambda rng: F.t_signature_lists(F.structured_signature_lists(rng)))
    assert seen["refused"] and seen["parsed"], dict(seen)


@pytest.fixture(scope="module")
def live(tmp_path_factory):
    with contextlib.redirect_stdout(io.StringIO()):
        lv = F.LiveVerifier(tmp_path_factory.mktemp("fuzz"))
    yield lv
    lv.close()


def _send(live, sid, body) -> tuple[int, dict]:
    with contextlib.redirect_stdout(io.StringIO()):
        status, out = live.post(f"/v1/sessions/{sid}/evidence", json.dumps(body).encode())
    return status, (json.loads(out) if status == 200 else {})


def _state(result: dict) -> str:
    return result["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"]


def _seal(result: dict) -> dict:
    return result["result"]["boot"]["boot_seal"]


def _audited_seal(live, result: dict) -> dict:
    """The whole seal, digests too, from the verifier's audit record of this appraisal (E-382: not in the result)."""
    sid = result["result"]["session_id"]
    for line in reversed((live.v.state / "audit.jsonl").read_text().splitlines()):
        rec = json.loads(line)
        if rec["event"] == "appraised" and rec["session"] == sid:
            return rec["boot_seal"]
    raise AssertionError(f"no appraised record for {sid}")


def _ima_with(raw: bytes, index: int, *, template: str | None = None, data: bytes | None = None) -> bytes:
    """The IMA list with entry `index` renamed or given other template data (its digest recomputed to match)."""
    out = bytearray()
    for e in ima.parse(raw).entries:
        name = (template if e.index == index and template is not None else e.template).encode()
        body = data if e.index == index and data is not None else e.hash_input
        digest = hashlib.sha1(body, usedforsecurity=False).digest() if body is not e.hash_input else e.template_digest
        out += struct.pack("<I", e.pcr) + digest + struct.pack("<I", len(name)) + name + struct.pack("<I", len(body)) + body
    return bytes(out)


def test_the_met_check_fires_on_a_changed_quote_or_ima_entry(live):
    """A positive control of t_http's contract: the honest evidence is met (on the virtual TPM), and one changed byte
    of the quote's signature or message, or of a measured IMA entry's template data, is refused or not met."""
    sid, honest = live.honest_evidence()
    status, res = _send(live, sid, honest)
    assert status == 200 and _state(res) == "met_on_virtual_tpm", (status, res and _state(res))
    assert not F._bound_parts_changed(honest, copy.deepcopy(honest))
    for key in ("signature", "message"):
        raw = base64.b64decode(honest["quote"][key])
        for at in (0, len(raw) // 2, len(raw) - 1):
            sid, body = live.honest_evidence()
            orig, changed = copy.deepcopy(body), bytearray(base64.b64decode(body["quote"][key]))
            changed[at] ^= 0x01
            body["quote"][key] = base64.b64encode(bytes(changed)).decode()
            assert F._bound_parts_changed(orig, body)
            status, res = _send(live, sid, body)
            assert status == 400, (key, at, status)
    ima_raw = base64.b64decode(honest["ima_log"])
    entries = ima.parse(ima_raw).entries
    for index in (0, len(entries) // 2, len(entries) - 1):
        data = bytearray(entries[index].hash_input)
        data[-2] ^= 0x01
        sid, body = live.honest_evidence()
        orig = copy.deepcopy(body)
        body["ima_log"] = base64.b64encode(_ima_with(ima_raw, index, data=bytes(data))).decode()
        assert F._bound_parts_changed(orig, body)
        status, res = _send(live, sid, body)
        assert status == 200 and _state(res) == "not_met", (index, status, res and _state(res))


RENAMES = ("ima-ngv2", "ima-sig", "ima-buf", "ima", "d|n-ng", "d-ng|n-ng", "d-ngv2|n-ng", "n-ng|d-ng", "x", "ima-ng ")


def test_a_renamed_ima_template_changes_nothing_the_tpm_binds(live):
    """KI-136: an IMA entry's template name is outside the template digest, so a renamed entry still replays to the
    quoted PCR 10. A rename can only make the boot_aggregate seal unreadable (missing) or leave it as it was, with the
    same boot_aggregate: never another value, and never a better verdict."""
    sid, honest = live.honest_evidence()
    status, res = _send(live, sid, honest)
    base_state, base_seal = _state(res), _audited_seal(live, res)
    assert base_seal["state"] == "ok" and _seal(res)["state"] == "ok"
    ima_raw = base64.b64decode(honest["ima_log"])
    entries = ima.parse(ima_raw).entries
    seen = collections.Counter()
    for index in (0, len(entries) - 1):
        for name in RENAMES:
            sid, body = live.honest_evidence()
            orig = copy.deepcopy(body)
            body["ima_log"] = base64.b64encode(_ima_with(ima_raw, index, template=name)).decode()
            status, res = _send(live, sid, body)
            assert status == 200, (index, name, status)
            state, seal = _state(res), _audited_seal(live, res)
            assert _seal(res)["state"] == seal["state"], (index, name, seal)
            assert state in (base_state, "not_met"), (index, name, state)
            assert seal["state"] in ("ok", "missing"), (index, name, seal)
            if seal["state"] == "ok":
                assert seal["boot_aggregate"] == base_seal["boot_aggregate"], (index, name, seal)
            if F.ima_bound_entries(base64.b64decode(body["ima_log"])) is not None:
                assert not F._bound_parts_changed(orig, body), (index, name)
            seen[state] += 1
    assert seen[base_state] and seen["not_met"], dict(seen)   # the name is unbound, and a rename can still break it


@pytest.fixture(scope="module")
def signed_result(live):
    with contextlib.redirect_stdout(io.StringIO()):
        return F.SignedResult(live)


B64 = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"


def test_verify_result_accepts_the_genuine_result_and_refuses_each_forgery(live, signed_result):
    """Fixed cases, so they do not depend on a seed: the genuine result passes with every expectation pinned; a changed
    verdict, the same re-signed with the attacker's own key, a second "result" key (either order), another spelling of
    the signature's base64, and nesting too deep for the parser are refused with 1 or 2, never accepted."""
    sr = signed_result
    assert F.verify_result(sr, sr.text) == 0
    forged = copy.deepcopy(sr.signed)
    forged["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] = "met"
    forged["result"]["verdicts"]["hardware_trust"] = "physical"
    assert F.verify_result(sr, json.dumps(forged).encode()) == 1
    assert F.verify_result(sr, json.dumps(F._resign(live, forged)).encode()) == 1
    text = sr.text.decode()
    forged_first = '{"result": ' + json.dumps(forged["result"]) + ", " + text.lstrip()[1:]
    forged_last = text.rstrip()[:-1] + ', "result": ' + json.dumps(forged["result"]) + "}"
    assert F.verify_result(sr, forged_first.encode()) == 2
    assert F.verify_result(sr, forged_last.encode()) == 2
    sig = sr.signed["signature"]
    data = sig.rstrip("=")
    last = B64.index(data[-1])
    spellings = [data[:-1] + B64[(last & ~0xF) | k] + sig[len(data):] for k in range(16) if (last & ~0xF) | k != last]
    assert len(spellings) == 15 and all(s != sig for s in spellings)
    for other in spellings:
        assert F.verify_result(sr, json.dumps(dict(sr.signed, signature=other)).encode()) == 1, other
    assert F.verify_result(sr, b"[" * 100_000 + b"]" * 100_000) == 2


def test_verify_result_refuses_a_signed_result_out_of_date_or_for_another_party(live, signed_result, tmp_path,
                                                                              monkeypatch):
    """A result the verifier did sign (signed again here with its key) is refused (1) when it is expired, has no valid
    lifetime, or names another challenge, AK or EK. An empty expectation is unusable input (2), not skipped: before
    review RF-1 of E-219, `--challenge ""` checked nothing and the result read as valid. With no key pinned, 5."""
    sr, now = signed_result, time.time()
    genuine = sr.signed["result"]

    def signed_with(**changes) -> bytes:
        return json.dumps(F.sign_genuine(live, dict(sr.signed, result=dict(copy.deepcopy(genuine), **changes)))).encode()

    assert F.verify_result(sr, signed_with()) == 0
    other = base64.b64encode(bytes(16)).decode()
    cases = {"expired": dict(issued_at=now - 1000, expires_at=now - 400),
             "no expires_at": dict(expires_at=None),
             "expires_at as text": dict(expires_at=str(now + 300)),
             "a lifetime over 24 h": dict(issued_at=now - 10, expires_at=now - 10 + 24 * 3600 + 1),
             "a lifetime of 0 s": dict(issued_at=now + 10, expires_at=now + 10),
             "another challenge": dict(relying_party_challenge=other),
             "no challenge": dict(relying_party_challenge=None),
             "another AK": dict(subject=dict(genuine["subject"], ak_name="000b" + "00" * 32)),
             "another EK": dict(subject=dict(genuine["subject"], ek_pseudonym="00" * 16)),
             "no subject": dict(subject=None)}
    for name, change in cases.items():
        assert not F.acceptable(sr, dict(genuine, **change)), name
        assert F.verify_result(sr, signed_with(**change)) == 1, name
    for flag in ("--challenge", "--expect-ak-name", "--expect-ek-pseudonym"):
        for empty in ("", "  "):
            args = list(sr.expect)
            args[args.index(flag) + 1] = empty
            assert F.verify_result(sr, sr.text, args) == 2, (flag, empty)
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")      # this PC's own pinned key, if any, is not read
    assert F.verify_result(sr, sr.text, sr.expect[2:]) == 5


def test_a_changed_signed_result_is_never_accepted(live, signed_result):
    seen = _run("verify-result", SIGNED_RESULTS, lambda rng: F.t_verify_result(live, signed_result, rng))
    assert seen["exit 0"] and seen["exit 1"] and seen["exit 2"], dict(seen)


def test_any_runtime_report_still_gets_a_signed_result(live):
    seen = _run("runtime", RUNTIME_REPORTS, lambda rng: F.t_runtime(live, rng))
    assert seen["met_on_virtual_tpm"] > 0 and seen["not_met"] > 0, dict(seen)


def test_mutated_requests_never_get_a_server_error_or_a_met_with_a_changed_quote(live):
    with contextlib.redirect_stdout(io.StringIO()):          # the HTTP front end logs every request
        seen = _run("http", HTTP_REQUESTS, lambda rng: F.t_http(live, rng))
    assert any(k.startswith("evidence 200") for k in seen) and any(k.endswith(" 400") for k in seen), dict(seen)
