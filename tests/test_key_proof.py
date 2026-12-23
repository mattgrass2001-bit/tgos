"""The key proof (KI-405, D-365) and the answer limit (D-366): the TPM itself certifies the AK, in time.

Three kinds of TPM: swtpm with tpm2-tools (softpc.py: the real programs of TGOS on both sides; skipped where swtpm is missing), the simulated
TPM of test_protocol_hardening.py, whose answers can be wrong in one place each, and tables for the versions that the makers name. No test
attacks a TPM: the wrong statements are made by the simulated one."""
from __future__ import annotations

import base64
import contextlib
import json
import socket
import struct
import subprocess
import threading
import time

import keyproof_support as kp
import pytest
import softpc
import test_ima_seal as seal
from test_protocol_hardening import QNTPM, body, by_id, session, verdict, verifier_for

from tgos import cli
from tgos.agent import agent
from tgos.evidence import Evidence, derive_nonce
from tgos.policy.checks import REMEDIATION
from tgos.tpm import keyproof
from tgos.tpm import structures as s
from tgos.verifier import service

NAME_ONLY = "the statement does not place the key inside the TPM, as a child of the presented EK"


@pytest.fixture(scope="module")
def tpm(tmp_path_factory):
    return QNTPM(tmp_path_factory.mktemp("tpm"))


@pytest.fixture(scope="module")
def boot():
    """A protected start, so that only the key decides the verdict."""
    log_bytes, ima_bytes, pcrs, cmd = seal.protected_boot()
    return {"log_bytes": log_bytes, "ima_bytes": ima_bytes, "pcrs": pcrs, "runtime": seal.protected_runtime(cmd)}


def enforcing(tpm, path, **kw):
    return verifier_for(tpm, path, qualified_signer="enforce", key_proof="enforce", **kw)


def judged(v, tpm, boot, answers=None) -> dict:
    """The result for evidence whose key proof is `answers`(files), None for none."""
    sid, secret, sess = session(v, tpm)
    doc = body(tpm, sid, derive_nonce(sid, secret), **boot)
    if answers is not None:
        doc["key_proof"] = kp.in_evidence(answers(kp.files_of(sess)))
    signed = v.appraise(sid, doc)
    assert service.verify_result_signature(signed, v.public_key_b64)
    with pytest.raises(service.VerifierError, match="already used session"):       # also a refused proof uses the session up
        v.appraise(sid, doc)
    return signed["result"]


def all_right(tpm):
    return lambda files: [kp.answer(tpm, f) for f in files]


# --- the verifier's judgement -----------------------------------------------------------------------------------------
def test_a_tpm_that_certifies_its_key_is_accepted(tmp_path, tpm, boot):
    r = judged(enforcing(tpm, tmp_path / "v"), tpm, boot, all_right(tpm))
    assert verdict(r) == "met_on_virtual_tpm" and r["verdicts"]["hardware_trust"] == "virtual"
    assert r["attestation_key"] == {**r["attestation_key"], "proof": "certified", "problems": [], "enforced": True}
    assert r["subject"]["ek_pseudonym_bound"] is True
    assert "The TPM certified the AK with keys made for this session" in by_id(r)["TPM-1"]["detail"]


def test_without_a_key_proof_nothing_is_accepted(tmp_path, tpm, boot):
    r = judged(enforcing(tpm, tmp_path / "v"), tpm, boot)
    tpm1 = by_id(r)["TPM-1"]
    assert verdict(r) == "not_met" and r["verdicts"]["hardware_trust"] == "untrusted" and r["platform"]["tpm_model"] is None
    assert tpm1["status"] == "fail" and tpm1["remediation"] == REMEDIATION["key_proof_missing"] and "version 0.9" in tpm1["remediation"]
    assert "CVE-2026-6726" in tpm1["detail"] and r["attestation_key"]["proof"] == "missing"
    assert r["subject"]["ek_pseudonym_bound"] is False
    assert by_id(r)["TPM-2"]["status"] == "unknown"


def test_the_operator_can_accept_older_agents_and_the_result_says_so(tmp_path, tpm, boot):
    r = judged(verifier_for(tpm, tmp_path / "v", qualified_signer="enforce", key_proof="report"), tpm, boot)
    assert verdict(r) == "met_on_virtual_tpm" and r["attestation_key"] == {**r["attestation_key"], "proof": "missing", "enforced": False}
    detail = by_id(r)["TPM-1"]["detail"]
    assert "which this verifier was told to accept" in detail and "resident" not in detail and "proved" not in detail       # nothing in it says the opposite
    assert "attestation_key says which" in r["platform"]["note"]
    assert r["subject"]["ek_pseudonym_bound"] is False         # what the operator accepts is not shown to who relies on it (7062caf8: True)


def test_no_challenges_prove_nothing(tpm):
    assert keyproof.problems((), s.parse_public(tpm.ek_public), s.parse_public(tpm.ak_public), []) == ["0 answers to 0 challenges"]


WRONG = {
    # What the TCG tells verifiers to refuse (VRT0010 and its extended guidance): equal names, empty names, names of another kind.
    "qualified name = name": (lambda t, f: kp.answer(t, f, qualified=t.ak_area.name), NAME_ONLY),
    "no qualified name": (lambda t, f: kp.answer(t, f, qualified=b""), NAME_ONLY),
    "qualified name in the null hierarchy": (
        lambda t, f: kp.answer(t, f, qualified=s.qualified_name(s.hierarchy_qualified_name(s.TPM_RH_NULL), t.ak_area)), NAME_ONLY),
    "qualified name with another hash": (lambda t, f: kp.answer(t, f, qualified=b"\x00\x0c" + bytes(48)), NAME_ONLY),
    "qualified name cut": (lambda t, f: kp.answer(t, f, qualified=s.ak_qualified_name_under_ek(s.parse_public(t.ek_public), t.ak_area)[:-1]),
                           NAME_ONLY),
    "neither name": (lambda t, f: kp.answer(t, f, name=b"", qualified=b""), "the statement is about another key"),
    "another key": (lambda t, f: kp.answer(t, f, name=b"\x00\x0b" + bytes(32)), "the statement is about another key"),
    "another hmac key": (lambda t, f: kp.answer(t, f, key=bytes(32)), "the HMAC is not one made with this session's key"),
    "another signer": (lambda t, f: kp.answer(t, f, signer=t.qualified_name), "the key that signed is not this session's key"),
    "not from a tpm": (lambda t, f: kp.answer(t, f, magic=0x00544347), "the statement is not one of TPM2_Certify"),
    "a creation statement": (lambda t, f: kp.answer(t, f, kind=0x801A), "the statement is not one of TPM2_Certify"),
    "changed after it was signed": (lambda t, f: (lambda m, sig: (m[:-1] + bytes([m[-1] ^ 1]), sig))(*kp.answer(t, f)),
                                    "the HMAC is not one made with this session's key"),
    "bytes at the end": (lambda t, f: (lambda m, sig: (m + b"\0", sig))(*kp.answer(t, f)), "malformed"),
    "the wrong signature algorithm": (lambda t, f: (kp.answer(t, f)[0], struct.pack(">HHH", s.ALG_RSASSA, s.ALG_SHA256, 0)), "not signed with HMAC"),
    "hmac with sha-1": (lambda t, f: (kp.answer(t, f)[0], struct.pack(">HH", s.ALG_HMAC, s.ALG_SHA1) + bytes(20)), "not signed with HMAC and SHA-256"),
    "an unknown hash": (lambda t, f: (kp.answer(t, f)[0], struct.pack(">HH", s.ALG_HMAC, 0xFFFF) + bytes(32)), "malformed"),
    "nothing": (lambda t, f: (b"", b""), "malformed"),
}


@pytest.mark.parametrize("policy", ["enforce", "report"])
@pytest.mark.parametrize("case", WRONG)
def test_one_wrong_answer_of_three_is_never_accepted(tmp_path, tpm, boot, case, policy):
    """In the last place, so that all are judged; and also where an older agent would be accepted: a bad proof is not a missing one."""
    wrong, why = WRONG[case]
    v = verifier_for(tpm, tmp_path / "v", qualified_signer="enforce", key_proof=policy)
    r = judged(v, tpm, boot, lambda files: [*map(lambda f: kp.answer(tpm, f), files[:-1]), wrong(tpm, files[-1])])
    key, tpm1 = r["attestation_key"], by_id(r)["TPM-1"]
    assert verdict(r) == "not_met" and r["verdicts"]["hardware_trust"] == "untrusted" and tpm1["status"] == "fail"
    assert key["proof"] == "failed" and len(key["problems"]) == 1 and key["problems"][0].startswith(f"answer {keyproof.KEYS}: ") and why in key["problems"][0]
    assert tpm1["remediation"] == REMEDIATION["key_proof_failed"] and why in tpm1["detail"]


@pytest.mark.parametrize("pick", [lambda a: a[:-1], lambda a: [], lambda a: [*a, a[0]], lambda a: a[::-1], lambda a: [a[0]] * len(a)],
                         ids=["one missing", "none", "one more", "another order", "one answer for all"])
def test_every_challenge_needs_its_own_answer(tmp_path, tpm, boot, pick):
    r = judged(enforcing(tpm, tmp_path / "v"), tpm, boot, lambda files: pick([kp.answer(tpm, f) for f in files]))
    assert verdict(r) == "not_met" and r["attestation_key"]["proof"] == "failed"


def test_answers_of_another_session_or_another_tpm_do_not_count(tmp_path, tpm, boot):
    v = enforcing(tpm, tmp_path / "v")
    old = [kp.answer(tpm, f) for f in kp.files_of(session(v, tpm)[2])]
    assert judged(v, tpm, boot, lambda files: old)["attestation_key"]["proof"] == "failed"
    other = QNTPM(tmp_path / "other")
    with pytest.raises(ValueError):                                                    # the key opens in no other TPM
        kp.answer(other, kp.files_of(session(v, tpm)[2])[0])


def test_the_challenges_are_fresh_and_give_nothing_away(tmp_path, tpm):
    v = enforcing(tpm, tmp_path / "v")
    _, secret, first = session(v, tpm)
    sid, _, second = session(v, tpm)
    parts = [c[k] for x in (first, second) for c in x["key_challenges"] for k in ("public", "private", "seed")]
    assert len(first["key_challenges"]) == keyproof.KEYS == 3 and len(set(parts)) == len(parts)
    keys = [c.key for c in v.sessions[sid].key_challenges]
    answer = b"".join(base64.b64decode(p) for p in parts)
    assert len(set(keys)) == keyproof.KEYS and not any(k in answer for k in [*keys, secret])


@pytest.mark.parametrize("field", [7, "x", {}, [7], [{}], [{"message": "AA=="}], [{"message": "AA==", "signature": 7}],
                                   [{"message": "AA==", "signature": "?"}], [{"message": "AA==", "signature": "AA=="}] * 9,
                                   [{"message": "A" * 1400, "signature": "AA=="}]])
def test_a_malformed_key_proof_is_refused_and_leaves_the_session_open(tmp_path, tpm, boot, field):
    v = enforcing(tpm, tmp_path / "v")
    sid, secret, sess = session(v, tpm)
    doc = body(tpm, sid, derive_nonce(sid, secret), **boot)
    with pytest.raises(service.VerifierError, match=r"malformed evidence: .*key_proof.*session left open"):
        v.appraise(sid, {**doc, "key_proof": field})
    doc["key_proof"] = kp.in_evidence([kp.answer(tpm, f) for f in kp.files_of(sess)])
    assert v.appraise(sid, doc)["result"]["attestation_key"]["proof"] == "certified"


def test_the_evidence_carries_the_proof_unchanged():
    ev = Evidence(session_id="s", ek_public=b"e", ak_public=b"a", quote_message=b"m", quote_signature=b"q", event_log=b"", key_proof=[(b"1", b"2")])
    assert Evidence.from_json(ev.to_json()).key_proof == [(b"1", b"2")]
    ev.key_proof = None
    assert "key_proof" not in json.loads(ev.to_json()) and Evidence.from_json(ev.to_json()).key_proof is None


# --- the time limit -----------------------------------------------------------------------------------------------------
def test_an_answer_after_the_limit_is_refused(tmp_path, tpm, boot, monkeypatch):
    v = enforcing(tpm, tmp_path / "v")
    now = [1000.0]
    monkeypatch.setattr(service, "_uptime", lambda: now[0])
    for seconds, ok in ((29.9, True), (30.1, False), (200, False)):
        now[0] = 1000.0
        sid, secret, sess = session(v, tpm)
        v.sessions[sid].created = 1000.0                                             # the default was bound before the clock was replaced
        assert sess["expires_in"] == service.ANSWER_LIMIT == 30
        doc = body(tpm, sid, derive_nonce(sid, secret), **boot)
        doc["key_proof"] = kp.in_evidence([kp.answer(tpm, f) for f in kp.files_of(sess)])
        now[0] += seconds
        if ok:
            assert verdict(v.appraise(sid, doc)["result"]) == "met_on_virtual_tpm"
        else:
            with pytest.raises(service.VerifierError, match="unknown, expired or already used session"):
                v.appraise(sid, doc)


def test_waiting_for_the_verifier_is_not_counted_against_the_pc(tmp_path, tpm, boot, monkeypatch):
    v = enforcing(tpm, tmp_path / "v")
    now = [1000.0]
    monkeypatch.setattr(service, "_uptime", lambda: now[0])
    sid, secret, sess = session(v, tpm)
    v.sessions[sid].created = 1000.0
    doc = body(tpm, sid, derive_nonce(sid, secret), **boot)
    doc["key_proof"] = kp.in_evidence([kp.answer(tpm, f) for f in kp.files_of(sess)])
    now[0] = 1029.0 + service.APPRAISAL_WAIT
    v.check_session_capacity(None)                                                   # another request expires old sessions meanwhile
    assert verdict(v.appraise(sid, doc, received=1029.0)["result"]) == "met_on_virtual_tpm"


@contextlib.contextmanager
def served(v):
    server = service.VerifierHTTPServer(("127.0.0.1", 0), service.make_handler(v), 16)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()


def post(port: int, sid: str, data: bytes, pause: float = 0.0) -> tuple[int, dict]:
    """POST the evidence; all but its last byte at once, that one after `pause` seconds."""
    with socket.create_connection(("127.0.0.1", port), timeout=30) as c:
        c.sendall(f"POST /v1/sessions/{sid}/evidence HTTP/1.0\r\nContent-Length: {len(data)}\r\n\r\n".encode() + data[:-1])
        time.sleep(pause)
        c.sendall(data[-1:])
        answer = b"".join(iter(lambda: c.recv(65536), b""))
    head, _, text = answer.partition(b"\r\n\r\n")
    return int(head.split()[1]), json.loads(text)


def test_over_http_the_limit_ends_with_the_last_byte_of_the_answer(tmp_path, tpm, boot):
    """An answer whose body comes too late is refused even if its request began in time; one that waits for an appraisal slot is not."""
    v = enforcing(tpm, tmp_path / "v", answer_limit=1.0, max_appraisals=1)
    with served(v) as port:
        def ready():
            sid, secret, sess = session(v, tpm)
            doc = body(tpm, sid, derive_nonce(sid, secret), **boot)
            doc["key_proof"] = kp.in_evidence([kp.answer(tpm, f) for f in kp.files_of(sess)])
            v.sessions[sid].created = service._uptime()                              # the test's own work before does not count
            return sid, json.dumps(doc).encode()
        code, answer = post(port, *ready(), pause=1.3)
        assert code == 400 and "had to be here within 1 s" in answer["error"]
        sid, data = ready()
        v.appraisal_slots.acquire()
        threading.Timer(1.3, v.appraisal_slots.release).start()
        code, answer = post(port, sid, data)
        assert code == 200 and verdict(answer["result"]) == "met_on_virtual_tpm"
    line = [json.loads(x) for x in (tmp_path / "v" / "audit.jsonl").read_text().splitlines()][-1]
    assert line["event"] == "appraised" and line["key_proof"] == "certified" and line["answer_seconds"] < 1


def test_the_command_enforces_both_by_default(tmp_path, monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(service, "serve", lambda v, host, port: seen.append(v))
    assert cli.main(["verifier", "--state", str(tmp_path / "st")]) == 0
    assert (seen[0].key_proof, seen[0].answer_limit) == ("enforce", 30)
    assert cli.main(["verifier", "--state", str(tmp_path / "st"), "--key-proof-check", "report", "--answer-limit", "60"]) == 0
    assert (seen[1].key_proof, seen[1].answer_limit) == ("report", 60)
    for bad in ("0", "61", "x"):
        with pytest.raises(SystemExit) as e:
            cli.main(["verifier", "--state", str(tmp_path / "st"), "--answer-limit", bad])
        assert e.value.code == 2
    for bad in ({"key_proof": "off"}, {"answer_limit": 0}, {"answer_limit": 61}):
        with pytest.raises(ValueError):
            service.Verifier(None, None, tmp_path / "st", **bad)


# --- the agent ----------------------------------------------------------------------------------------------------------
def test_the_agent_does_not_need_the_challenges_and_refuses_broken_ones():
    assert agent.key_challenges({}) is None                                              # a verifier before 0.9
    public = keyproof._tpm2b(keyproof._public(bytes(32)))
    good = {"public": base64.b64encode(public).decode(), "private": "AAA=", "seed": "AAA="}
    assert agent.key_challenges({"key_challenges": [good]}) == [{"public": public, "private": b"\0\0", "seed": b"\0\0"}]
    for bad in (7, "abc", {"a": 1}, [7], [{}], [{**good, "seed": 7}], [{**good, "seed": "?"}], [good] * 9, [{**good, "seed": "A" * 1400}]):
        with pytest.raises(agent.AgentError, match="unusable key_challenges"):
            agent.key_challenges({"key_challenges": bad})


def test_the_agent_lets_its_tpm_use_only_the_kind_of_key_that_a_verifier_makes(tpm):
    """The answer to POST /v1/sessions is not signed. A key without noDA could raise the TPM's lockout counter, which BitLocker with a PIN feels too."""
    public = keyproof.make_challenge(s.parse_public(tpm.ek_public))[1]["public"]
    assert keyproof.is_challenge(public)
    bits = struct.unpack(">I", public[6:10])[0]
    assert bits == keyproof.ATTRIBUTES and bits & s.OA_NO_DA
    others = [public[:6] + struct.pack(">I", bits ^ 1 << n) + public[10:] for n in range(32)]                              # each attribute alone
    others += [public[:n] + bytes([public[n] ^ 1]) + public[n + 1:] for n in range(len(public) - 32)]                      # each byte before the unique value
    others += [public + b"\0", public[:-1], public[2:], public[:2], b"", tpm.ak_public, tpm.ek_public]
    for other in others:
        assert not keyproof.is_challenge(other)
        with pytest.raises(agent.AgentError, match="this TPM uses no other"):
            agent.key_challenges({"key_challenges": [{"public": base64.b64encode(other).decode(), "private": "AAA=", "seed": "AAA="}]})


def test_a_tpm_that_cannot_do_it_is_reported_not_hidden(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent, "prove_key", lambda w, c: (_ for _ in ()).throw(agent.AgentError("tpm2_import failed: no such command")))
    assert agent.prove_key_or_say_why(tmp_path, []) == []
    assert "did not certify the attestation key: tpm2_import failed" in capsys.readouterr().err


# --- swtpm and tpm2-tools: TGOS's own programs on both sides ---------------------------------------------------------------
swtpm = pytest.mark.skipif(bool(softpc.missing_programs()), reason=f"needs {', '.join(softpc.missing_programs())}")


@pytest.fixture(scope="module")
def maker(tmp_path_factory):
    return softpc.Maker(tmp_path_factory.mktemp("maker") / "ca")


@pytest.fixture
def pc(tmp_path, maker):
    pc = softpc.SoftPC(tmp_path / "pc", maker, "tgos-0.1.8-protected").power_on()
    yield pc
    pc.power_off()


@swtpm
def test_a_software_tpm_proves_its_key_to_the_verifier(pc, tmp_path, maker):
    v = softpc.SoftVerifier(tmp_path / "verifier", maker).start()
    try:
        for _ in range(2):                                                               # a new AK, then the stored one
            done = pc.attest(v.url, v.key, "--allow-insecure-http")
            result = json.loads(done.stdout)["result"]
            assert verdict(result) == "met_on_virtual_tpm" and result["attestation_key"]["proof"] == "certified", done.stderr
            assert result["attestation_key"]["enforced"] is True and by_id(result)["TPM-2"]["status"] == "n/a"
        assert [x["key_proof"] for x in v.audit() if x["event"] == "appraised"] == ["certified"] * 2
    finally:
        v.kill()


def with_keys(pc, tmp_path):
    """(a function that runs one of tpm2-tools' programs on the PC's TPM, its EK, a new AK in ak.ctx)"""
    def tool(*args):
        return subprocess.run(args, cwd=tmp_path, check=True, capture_output=True, timeout=30,
                              env={"PATH": "/usr/bin:/bin:/usr/local/bin", "TPM2TOOLS_TCTI": pc.tcti})
    tool("tpm2_createek", "-c", "ek.ctx", "-G", "rsa", "-u", "ek.pub")
    tool("tpm2_createak", "-C", "ek.ctx", "-c", "ak.ctx", "-G", "rsa", "-g", "sha256", "-s", "rsassa", "-u", "ak.pub", "-n", "ak.name")
    tool("tpm2_flushcontext", "-t")
    return tool, *(s.parse_public((tmp_path / f).read_bytes()) for f in ("ek.pub", "ak.pub"))


def take_in(tool, tmp_path, files):
    """Import the challenge `files` and load it as h.ctx."""
    for k, blob in files.items():
        (tmp_path / k).write_bytes(blob)
    for args in (("tpm2_import", "-C", "ek.ctx", "-u", "public", "-i", "private", "-s", "seed", "-r", "h.priv"),
                 ("tpm2_load", "-C", "ek.ctx", "-u", "public", "-r", "h.priv", "-c", "h.ctx")):
        tool("tpm2_startauthsession", "--policy-session", "-S", "s.ctx")
        tool("tpm2_policysecret", "-S", "s.ctx", "-c", "e")
        tool(*args, "-P", "session:s.ctx")
        tool("tpm2_flushcontext", "s.ctx")
        tool("tpm2_flushcontext", "-t")


@swtpm
def test_a_key_of_the_kind_that_the_agent_accepts_never_counts_towards_the_lockout(pc, tmp_path, monkeypatch):
    """A hostile verifier can still give such a key an authorization value that the agent does not know. The TPM then refuses to sign, and counts nothing (noDA)."""
    tool, ek, _ = with_keys(pc, tmp_path)
    real = keyproof.protect
    empty = struct.pack(">H", s.ALG_KEYEDHASH) + b"\0\0"

    def with_a_value(ek, seed, name, sensitive):
        assert sensitive[2:].startswith(empty)
        return real(ek, seed, name, keyproof._tpm2b(empty[:2] + keyproof._tpm2b(b"unknown to the agent") + sensitive[2 + len(empty):]))
    monkeypatch.setattr(keyproof, "protect", with_a_value)
    files = keyproof.make_challenge(ek)[1]
    assert keyproof.is_challenge(files["public"])                                          # what the agent checks says nothing about the value
    take_in(tool, tmp_path, files)
    for _ in range(4):                                                                     # one more than swtpm's limit
        with pytest.raises(subprocess.CalledProcessError) as e:
            tool("tpm2_certify", "-c", "ak.ctx", "-C", "h.ctx", "-g", "sha256", "-o", "m", "-s", "s")
        assert b"authorization failure without DA implications" in e.value.stderr           # TPM_RC_BAD_AUTH (DA: the lockout)
        tool("tpm2_flushcontext", "-t")
    state = tool("tpm2_getcap", "properties-variable").stdout.decode()
    assert "TPM2_PT_LOCKOUT_COUNTER: 0x0\n" in state and "inLockout:                 0" in state


@swtpm
def test_a_software_tpm_does_not_certify_a_key_of_which_it_has_only_the_public_half(pc, tmp_path):
    """swtpm (libtpms has not had CVE-2026-6726 since 0.8.5 and 0.9.0) refuses the command itself, before the verifier's own check of the two names. How
    a TPM with the flaw answers was not tried: WRONG has the shape that the TCG describes."""
    tool, ek, ak = with_keys(pc, tmp_path)
    tool("tpm2_loadexternal", "-C", "n", "-u", "ak.pub", "-c", "public.ctx")
    challenge, files = keyproof.make_challenge(ek)
    take_in(tool, tmp_path, files)
    tool("tpm2_certify", "-c", "ak.ctx", "-C", "h.ctx", "-g", "sha256", "-o", "m", "-s", "s")
    tool("tpm2_flushcontext", "-t")
    assert keyproof.problem(challenge, ek, ak, (tmp_path / "m").read_bytes(), (tmp_path / "s").read_bytes()) is None
    with pytest.raises(subprocess.CalledProcessError) as e:
        tool("tpm2_certify", "-c", "public.ctx", "-C", "h.ctx", "-g", "sha256", "-o", "m2", "-s", "s2")
    assert b"0x12F" in e.value.stderr                                                      # TPM_RC_AUTH_UNAVAILABLE
