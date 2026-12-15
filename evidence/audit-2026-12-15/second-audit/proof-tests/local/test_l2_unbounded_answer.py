"""L-2: the agent reads the verifier's answer without a size limit, and with no pinned key it saves any self-signed
answer, of any size, to /var/lib/tgos/attestation/latest.json, which every `tgos status` run (and so every snapshot of
tgos-status.service) reads and embeds again without a limit.

Who can answer for the verifier: anyone on a loopback port of an http:// URL (L-1, an ordinary local account, started
through the password-less tgos-attest.service), anyone on the path of an http:// URL allowed by ALLOW_INSECURE_HTTP, or the
verifier itself. Effects: the root agent buffers the whole answer before any check (memory); without a pinned key a
20 MiB answer is saved, `tgos status` embeds it, and the status snapshot then exceeds the dashboard's 16 MiB limit, so the
dashboard shows no local status at all until the next attestation.
"""
from __future__ import annotations

import base64
import http.server
import json
import threading
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

import tgos
from tgos.agent import agent
from tgos.dashboard import sources
from tgos.policy.checks import RuntimeState
from tgos.status import collectors
from tgos.verifier.service import canonical

REPO = Path(tgos.__file__).resolve().parents[2]
MIB = 1024 * 1024


def _serve(answers):
    """In-process HTTP server; answers: {path: (code, bytes)}. Stands in for whoever answers for the verifier."""
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            code, data = answers.get(self.path, (404, b'{"error": "no"}'))
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, srv.server_address[1]


def _self_signed_result(session_id: str, padding: int) -> bytes:
    key = Ed25519PrivateKey.generate()
    result = {"session_id": session_id, "padding": "A" * padding,
              "verdicts": {"eac_linux_v2_platform_requirements": {"state": "met", "note": "", "failing": []}},
              "checks": [], "verifier": {"name": "x", "mode": "x"}, "platform": {"tpm_trust": "physical"},
              "disclaimer": "x", "issued_at": 1, "expires_at": 2}
    pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return json.dumps({"result": result, "verifier_public_key": base64.b64encode(pub).decode(),
                       "signature": base64.b64encode(key.sign(canonical(result))).decode()}).encode()


def test_l2_the_agent_buffers_an_answer_of_any_size_before_any_check():
    big = b'{"pad": "' + b"A" * (80 * MIB) + b'"}'          # far above any signed result (the audit's worst case: 11.5 MB)
    srv, port = _serve({"/v1/sessions": (200, big)})
    try:
        try:
            answer = agent._post(f"http://127.0.0.1:{port}/v1/sessions", {})
        except agent.AgentError:
            return                                          # fixed: an oversized answer is refused
        size = len(answer.get("pad", ""))
        del answer
    finally:
        srv.shutdown()
    pytest.fail(f"the agent (root) read and parsed a {size // MIB} MiB verifier answer without a limit")


@pytest.fixture
def stubbed(tmp_path, monkeypatch):
    eventlog = tmp_path / "eventlog"
    eventlog.write_bytes(b"LOG")
    (tmp_path / "mok").mkdir()
    monkeypatch.setattr(agent, "prepare_keys", lambda w: (b"EK", b"EKCERT", b"AK"))
    monkeypatch.setattr(agent, "read_ek_chain", lambda w: [])
    monkeypatch.setattr(agent, "activate", lambda w, cred: b"\x11" * 32)
    monkeypatch.setattr(agent, "quote", lambda w, nonce: (b"M", b"S", {"sha256": {0: b"\0" * 32}}))
    monkeypatch.setattr(agent, "read_ima_log", lambda *a: None)
    monkeypatch.setattr(collectors, "EVENTLOG", str(eventlog))
    monkeypatch.setattr(collectors, "MOK_DIR", str(tmp_path / "mok"))
    monkeypatch.setattr(collectors, "collect_runtime", lambda: RuntimeState())
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "attestation.conf")     # no VERIFIER_PUBLIC_KEY pinned
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    return tmp_path


def test_l2_without_a_pinned_key_a_20_mib_self_signed_answer_is_saved_and_read_back_by_tgos_status(stubbed):
    from tgos import cli

    answers = {"/v1/sessions": (200, json.dumps({"session_id": "s1", "credential": "AAAA"}).encode()),
               "/v1/sessions/s1/evidence": (200, _self_signed_result("s1", 20 * MIB))}
    srv, port = _serve(answers)
    try:
        signed = agent.attest(f"http://127.0.0.1:{port}")   # what tgos-attest.service runs (no key pinned)
    except agent.AgentError:
        return                                              # fixed: refused
    finally:
        srv.shutdown()
    assert signed["agent_check"] == "unauthenticated"
    latest = agent.latest_path()
    saved = latest.stat().st_size if latest.exists() else 0
    data, problem = cli._load_last_attestation()            # every `tgos status` run, and so every status snapshot
    if data is None:
        return                                              # fixed: refused when read
    snap = json.dumps({"checks": [], "verdict": None, "last_attestation": data}, indent=2).encode()
    snapshot = len(snap)
    import os
    if os.geteuid() == 0:                                   # show the dashboard's reader refusing it (needs root ownership)
        run = stubbed / "run"
        run.mkdir(mode=0o755)
        (run / "status.json").write_bytes(snap)
        (run / "status.json").chmod(0o644)
        shown, err, refusal = sources.read_root_json(run / "status.json")
        assert shown is None and "too large" in err, (err, refusal)
    pytest.fail(f"root saved a {saved // MIB} MiB answer from whoever answered at the verifier URL; tgos status reads it "
                f"back whole and its snapshot ({snapshot // MIB} MiB) exceeds the dashboard's limit "
                f"({sources.MAX_JSON // MIB} MiB), so the dashboard refuses the root status snapshot")


def test_l2_an_error_answer_of_any_size_becomes_the_error_text_of_the_run_record():
    """The refusal path too: `_post` copies the verifier's "error" text, of any length, into the AgentError, which
    tgos-dashboard-helper writes into /run/tgos/attest-last.json (tmpfs, RAM) and prints into the journal."""
    srv, port = _serve({"/v1/sessions": (503, b'{"error": "' + b"E" * (40 * MIB) + b'"}')})
    try:
        with pytest.raises(agent.AgentError) as info:
            agent._post(f"http://127.0.0.1:{port}/v1/sessions", {})
    finally:
        srv.shutdown()
    size = len(str(info.value))
    assert size < 64 * 1024, f"the verifier's refusal text became a {size // MIB} MiB error message (no limit)"
