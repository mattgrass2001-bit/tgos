"""Audit of the verifier session flow, result signing and verify-result (area VER).

Every test here asserts the SECURE behaviour and fails on the current code because of the finding it names. Run from the
repository root:  PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/proof-tests/verifier/

Simulated parts (as in tests/test_protocol_hardening.py): the TPM's key handling and signing (QNTPM). Every verifier,
evidence and CLI code path is the real one; event logs and IMA lists are the genuine fc45 lab vectors where it matters.
"""
from __future__ import annotations

import base64
import hashlib
import json
import struct
import sys
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding

REPO = Path.cwd()
sys.path.insert(0, str(REPO / "tests"))

import test_ima_seal as seal                  # noqa: E402  genuine vectors + SimTPM
import test_protocol_hardening as ph          # noqa: E402  QNTPM (real qualifiedSigner), session/body helpers
from tgos import cli                          # noqa: E402
from tgos.agent import agent                  # noqa: E402
from tgos.evidence import Evidence, derive_nonce  # noqa: E402
from tgos.tpm import structures as s          # noqa: E402
from tgos.verifier import service             # noqa: E402


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


# ======================================================================================================================
# VER-1 (high): one evidence request costs ~100 s of CPU. bind_ima_pcr10 recomputes quote.expected_pcr_digest() for EVERY
# prefix of the IMA list (up to MAX_IMA_ENTRIES = 300,000), and the size of each recomputation is decided by the quote's
# attacker-chosen PCR selection: up to 16 sha256 selections x 64 PCRs = 1,024 values concatenated with quadratic
# `blob +=`. Anyone can reach it: a software "TPM" with its own CA gets a session and an appraisal (threat model 4.5).
# ======================================================================================================================
MINIMAL_IMA_ENTRY = struct.pack("<I", 10) + hashlib.sha1(b"").digest() + struct.pack("<I", 1) + b"a" + struct.pack("<I", 0)


def _crafted_quote(tpm: ph.QNTPM, nonce: bytes, selections: list[s.PCRSelection]) -> tuple[bytes, bytes]:
    """A quote signed by the session's AK over the session's nonce (so it passes _admit), with any PCR selection list:
    what a software TPM signs on request."""
    att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + ph._tpm2b(tpm.qualified_name)
           + ph._tpm2b(nonce) + struct.pack(">QIIB", 1, 7, 0, 1) + struct.pack(">Q", 1)
           + s.marshal_pcr_selection_list(selections) + ph._tpm2b(bytes(32)))
    sig = tpm.ak.sign(att, padding.PKCS1v15(), hashes.SHA256())
    return att, struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + ph._tpm2b(sig)


def _appraisal_cpu_seconds(tmp_path: Path, name: str, selections: list[s.PCRSelection], entries: int) -> float:
    tpm = ph.QNTPM(tmp_path / name)
    v = ph.verifier_for(tpm, tmp_path / f"{name}-state", qualified_signer="enforce")
    sid, secret, _ = ph.session(v, tpm)
    msg, sig = _crafted_quote(tpm, derive_nonce(sid, secret), selections)
    pcrs = sorted({p for sel in selections for p in sel.pcrs})
    ev = Evidence(session_id=sid, ek_public=tpm.ek_public, ek_certificate=None, ak_public=tpm.ak_public,
                  quote_message=msg, quote_signature=sig, quoted_pcrs={"sha256": {p: bytes(32) for p in pcrs}},
                  event_log=seal.raw_log("fc45-generic"), ima_log=MINIMAL_IMA_ENTRY * entries)
    raw = ev.to_json().encode()
    body = service.parse_request_json(raw, service.EVIDENCE_LIMITS)   # what the HTTP handler does
    t = time.process_time()
    v.appraise(sid, body)
    return time.process_time() - t


def test_ver1_appraisal_cost_does_not_grow_with_the_attackers_pcr_selection(tmp_path):
    entries = 4000
    agent_like = _appraisal_cpu_seconds(tmp_path, "narrow", [s.PCRSelection(s.ALG_SHA256, tuple(range(16)))], entries)
    widest = _appraisal_cpu_seconds(tmp_path, "wide", [s.PCRSelection(s.ALG_SHA256, tuple(range(64)))] * 16, entries)
    per_entry = widest / entries
    assert widest <= 5 * agent_like + 0.3, (
        f"{entries} IMA entries: agent-shaped quote {agent_like:.2f} s CPU, 16x64-PCR quote {widest:.2f} s CPU; "
        f"extrapolated to MAX_IMA_ENTRIES={service.MAX_IMA_ENTRIES}: {per_entry * service.MAX_IMA_ENTRIES:.0f} s per request")


# ======================================================================================================================
# VER-2 (medium): the signed subject.ek_pseudonym is HMAC(key, the request's ek_public BYTES), not of the EK. parse_public
# accepts the same EK as TPM2B_PUBLIC (what the agent sends) or as a bare TPMT_PUBLIC, so one TPM gets two identities from
# one verifier, both with a verified quote and the same trust. (With qualified_signer='report', the library default, any
# change to the EK's attributes or authPolicy that MakeCredential ignores gives yet another one.)
# ======================================================================================================================
def test_ver2_one_tpm_has_one_ek_pseudonym_whatever_the_encoding(tmp_path):
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    assert struct.unpack(">H", tpm.ek_public[:2])[0] == len(tpm.ek_public) - 2      # TPM2B form, as tpm2_createek -u
    results = []
    for ek_bytes in (tpm.ek_public, tpm.ek_public[2:]):                           # TPM2B_PUBLIC, then bare TPMT_PUBLIC
        sess = v.create_session({"ek_public": _b64(ek_bytes), "ak_public": _b64(tpm.ak_public),
                                 "ek_certificate": _b64(tpm.ek_cert_der)})
        sid = sess["session_id"]
        secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
        results.append(v.appraise(sid, ph.body(tpm, sid, derive_nonce(sid, secret)))["result"])
    a, b = results
    for r in results:   # both are full, TPM-proven results for the SAME TPM
        assert r["quote"]["ok"] and r["verdicts"]["hardware_trust"] == "virtual"
    assert a["subject"]["ak_name"] == b["subject"]["ak_name"]
    assert a["subject"]["ek_pseudonym"] == b["subject"]["ek_pseudonym"], (
        "one EK, two signed identities: " + a["subject"]["ek_pseudonym"] + " / " + b["subject"]["ek_pseudonym"])


# ======================================================================================================================
# VER-3 (low): tgos verify-result says 'signature valid' (exit 0) for a file whose text carries a second, forged result.
# json.loads keeps the LAST duplicate key, the signature covers canonical(last); a reader that keeps the first (or a person,
# or grep) reads the forged one. verify-result never prints the verdict, so a relying party must parse the file itself.
# ======================================================================================================================
def test_ver3_verify_result_refuses_a_file_with_duplicate_keys(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "v", qualified_signer="enforce")
    sid, secret, _ = ph.session(v, tpm)
    signed = v.appraise(sid, ph.body(tpm, sid, derive_nonce(sid, secret)))   # genuine fc45 GRUB boot: not met
    genuine = signed["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
    assert genuine == "not_met"
    forged = json.loads(json.dumps(signed["result"]))
    forged["verdicts"]["eac_linux_v2_platform_requirements"].update(state="met", failing=[])
    forged["verdicts"]["hardware_trust"] = "physical"
    rest = ",".join(f"{json.dumps(k)}:{json.dumps(x)}" for k, x in signed.items() if k != "result")
    text = '{"result":' + json.dumps(forged) + ',"result":' + json.dumps(signed["result"]) + "," + rest + "}"
    f = tmp_path / "result.json"
    f.write_text(text)

    def first_wins(pairs):
        out = {}
        for k, x in pairs:
            out.setdefault(k, x)
        return out
    other_reader = json.loads(text, object_pairs_hook=first_wins)
    assert other_reader["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "met"
    rc = cli.main(["verify-result", str(f), "--public-key", v.public_key_b64])
    out = capsys.readouterr().out
    assert rc != 0, f"verify-result accepted a file whose first 'result' says met (genuine: {genuine}): {out.strip()}"


# ======================================================================================================================
# VER-4 (low, robustness of the exit codes): hostile input ends in a Python traceback with exit code 1 ("not met" /
# "invalid") instead of the documented 2 (error / unreadable) or 5 (unauthenticated). check_result_shape() was meant to
# stop exactly this for self-signed answers (round 2), but it does not check what cmd_attest prints; RecursionError from
# json.loads is not a ValueError and is caught nowhere.
# ======================================================================================================================
def _unpinned_agent(monkeypatch, tmp_path, replies):
    from tgos.policy.checks import RuntimeState
    from tgos.status import collectors
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    monkeypatch.setattr(agent, "prepare_keys", lambda w: (b"ek", None, b"ak"))
    monkeypatch.setattr(agent, "read_ek_chain", lambda w: [])
    monkeypatch.setattr(agent, "activate", lambda w, c: b"s" * 32)
    monkeypatch.setattr(agent, "quote", lambda w, n: (b"m", b"s", {"sha256": {}}))
    monkeypatch.setattr(agent, "read_ima_log", lambda *a, **k: None)
    monkeypatch.setattr(collectors, "EVENTLOG", str(ph.VEC / "fc45-generic" / "eventlog.bin"))
    monkeypatch.setattr(collectors, "MOK_DIR", str(tmp_path / "nomok"))
    monkeypatch.setattr(collectors, "collect_runtime", lambda root="/": RuntimeState())
    it = iter(replies)
    monkeypatch.setattr(agent, "_post", lambda url, payload, timeout=60: next(it)())


def test_ver4a_unauthenticated_answer_that_passes_the_shape_check_exits_5_not_a_traceback(tmp_path, monkeypatch):
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    key = Ed25519PrivateKey.generate()
    result = {"session_id": "s1", "checks": [], "verifier": {}, "platform": {}, "disclaimer": "",
              "verdicts": {"eac_linux_v2_platform_requirements": {"state": "met"}}}   # passes check_result_shape
    signed = {"result": result, "signature": _b64(key.sign(service.canonical(result))),
              "verifier_public_key": _b64(key.public_key().public_bytes(serialization.Encoding.Raw,
                                                                        serialization.PublicFormat.Raw))}
    _unpinned_agent(monkeypatch, tmp_path, [lambda: {"session_id": "s1", "credential": "AAAA"}, lambda: signed])
    try:
        rc = cli.main(["attest", "--verifier", "http://127.0.0.1:9"])
    except Exception as exc:   # noqa: BLE001
        pytest.fail(f"tgos attest crashed ({type(exc).__name__}: {exc}); the process would exit 1 ('not met'), not 5")
    assert rc in (2, 5)


def test_ver4b_attest_turns_a_deeply_nested_verifier_answer_into_exit_2(tmp_path, monkeypatch):
    deep = b"[" * 200_000 + b"]" * 200_000      # what a MITM of an unpinned/allowed-http verifier can answer
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class H(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers["Content-Length"]))
            self.send_response(200)
            self.send_header("Content-Length", str(len(deep)))
            self.end_headers()
            self.wfile.write(deep)

        def log_message(self, *a):
            pass
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        monkeypatch.setattr(agent, "STATE", tmp_path / "state")
        monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
        monkeypatch.setattr(agent, "prepare_keys", lambda w: (b"ek", None, b"ak"))
        monkeypatch.setattr(agent, "read_ek_chain", lambda w: [])
        try:
            rc = cli.main(["attest", "--verifier", f"http://127.0.0.1:{httpd.server_address[1]}"])
        except Exception as exc:   # noqa: BLE001
            pytest.fail(f"tgos attest crashed ({type(exc).__name__}); exit code 1 ('not met') instead of 2 (error)")
        assert rc == 2
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_ver4c_verify_result_turns_a_deeply_nested_file_into_exit_2(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    f = tmp_path / "deep.json"
    f.write_text('{"result": ' + "[" * 200_000 + "]" * 200_000 + "}")
    try:
        rc = cli.main(["verify-result", str(f), "--public-key", _b64(bytes(32))])
    except Exception as exc:   # noqa: BLE001
        pytest.fail(f"tgos verify-result crashed ({type(exc).__name__}); exit code 1 instead of 2 (unreadable input)")
    assert rc == 2


# ======================================================================================================================
# VER-5 (low): the attester puts a non-finite number into the SIGNED result. parse_request_json refuses the literals NaN
# and Infinity, but 1e999 parses to float('inf'); RuntimeState passes it to platform.virtualization/kernel, and
# canonical()/json.dumps write `Infinity`, which is not JSON. A strict reader (JavaScript's JSON.parse, RFC 8259 parsers)
# cannot read, let alone verify, the result.
# ======================================================================================================================
def test_ver5_signed_results_are_standard_json_whatever_the_attester_reports(tmp_path):
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "s", qualified_signer="enforce")
    sid, secret, _ = ph.session(v, tpm)
    raw = json.dumps(ph.body(tpm, sid, derive_nonce(sid, secret))).replace(
        '"runtime": {}', '"runtime": {"virtualization": 1e999, "kernel_release": -1e999}').encode()
    body = service.parse_request_json(raw, service.EVIDENCE_LIMITS)      # accepted by the pre-scan and the parser
    answer = json.dumps(v.appraise(sid, body))                           # what make_handler._send writes

    def strict(name):
        raise ValueError(f"non-standard JSON constant {name}")
    json.loads(answer, parse_constant=strict)
