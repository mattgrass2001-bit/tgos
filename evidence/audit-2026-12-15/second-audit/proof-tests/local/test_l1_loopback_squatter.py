"""L-1: a plain-http loopback verifier URL is answered by whoever listens on that loopback port.

`verifier_url_problem` accepts http:// to 127.0.0.0/8, ::1 and "localhost" as safe. Any local user can bind a loopback port
at or above net.ipv4.ip_unprivileged_port_start (1024 by default), for example the development verifier's own default
127.0.0.1:8080, which is the URL the real PC was attested with (evidence/physical/first-start-2026-12-10/verify-result.txt).
The active local user may start tgos-attest.service without a password (packaging/dashboard/50-tgos-dashboard.rules). The
root agent then sends the EK public key and certificate, the AK, the whole firmware event log, the IMA list, the MOK lists
and the runtime report to that user's listener - before any signature is checked, so a pinned verifier key does not help.

The fake verifier below runs as uid 65534 (nobody) when the test runs as root, to show that no privilege is needed.
"""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

import tgos
from tgos.agent import agent
from tgos.policy.checks import RuntimeState
from tgos.status import collectors

REPO = Path(tgos.__file__).resolve().parents[2]

FAKE_VERIFIER = r'''
import http.server, json, sys
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(n))
        got = {k: body[k] for k in ("ek_public", "ek_certificate", "ak_public", "event_log", "ima_log", "uefi_variables",
                                    "runtime") if k in body}
        print("GOT " + json.dumps({"path": self.path, "fields": sorted(got), "ek_certificate": got.get("ek_certificate"),
                                   "event_log": got.get("event_log"), "ima_log": got.get("ima_log")}), flush=True)
        if self.path == "/v1/sessions":
            code, out = 200, {"session_id": "squatter", "credential": "AAAA"}
        else:
            code, out = 503, {"error": "thank you"}
        data = json.dumps(out).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
s = http.server.HTTPServer(("127.0.0.1", 0), H)
print("PORT %d" % s.server_address[1], flush=True)
s.serve_forever()
'''


def _start_unprivileged_listener():
    kwargs = {}
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        kwargs["user"] = 65534          # nobody: an ordinary local account, no capability
    p = subprocess.Popen([sys.executable, "-I", "-c", FAKE_VERIFIER], stdout=subprocess.PIPE, text=True, cwd="/",
                         **kwargs)
    line = p.stdout.readline()
    assert line.startswith("PORT "), line
    return p, int(line.split()[1])


@pytest.fixture
def stubbed_tpm(tmp_path, monkeypatch):
    """Everything below the agent's network exchange is replaced: no TPM is touched."""
    eventlog = tmp_path / "binary_bios_measurements"
    eventlog.write_bytes(b"FIRMWARE-EVENT-LOG-WITH-SMBIOS-SERIALS")
    (tmp_path / "mok").mkdir()
    (tmp_path / "mok" / "MokListRT").write_bytes(b"MOKLIST")
    monkeypatch.setattr(agent, "prepare_keys", lambda w: (b"EK-PUBLIC", b"EK-CERTIFICATE-DER", b"AK-PUBLIC"))
    monkeypatch.setattr(agent, "read_ek_chain", lambda w: [])
    monkeypatch.setattr(agent, "activate", lambda w, cred: b"\x11" * 32)
    monkeypatch.setattr(agent, "quote", lambda w, nonce: (b"QUOTE-MSG", b"QUOTE-SIG", {"sha256": {0: b"\0" * 32}}))
    monkeypatch.setattr(agent, "read_ima_log", lambda *a: b"IMA-LIST")
    monkeypatch.setattr(collectors, "EVENTLOG", str(eventlog))
    monkeypatch.setattr(collectors, "MOK_DIR", str(tmp_path / "mok"))
    monkeypatch.setattr(collectors, "collect_runtime", lambda: RuntimeState())
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "attestation.conf")        # empty: nothing from the real /etc
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    return tmp_path


def test_l1_control_plain_http_to_a_lan_address_is_refused():
    """Control (passes): the transport policy exists and refuses http:// to a non-loopback host."""
    from tgos.evidence import verifier_url_problem
    assert verifier_url_problem("http://192.0.2.10:8080") is not None


def test_l1_the_agent_hands_the_tpm_identity_and_logs_to_any_loopback_listener(stubbed_tpm):
    proc, port = _start_unprivileged_listener()
    try:
        if hasattr(os, "geteuid") and os.geteuid() == 0:
            assert os.stat(f"/proc/{proc.pid}").st_uid == 65534     # the listener really is an unprivileged account
        pinned = base64.b64encode(b"\x01" * 32).decode()            # a verifier key IS pinned: it does not help here
        with pytest.raises(agent.AgentError):
            agent.attest(f"http://127.0.0.1:{port}", save=False, pinned_key=pinned)
        time.sleep(0.2)
    finally:
        proc.terminate()
        out, _ = proc.communicate(timeout=10)
    received = [json.loads(line[4:]) for line in out.splitlines() if line.startswith("GOT ")]
    leaked = {f for r in received for f in r["fields"]}
    ek_cert = [r["ek_certificate"] for r in received if r.get("ek_certificate")]
    event_log = [r["event_log"] for r in received if r.get("event_log")]
    print("received by the unprivileged listener:", sorted(leaked))
    assert not ek_cert and not event_log, (
        "a listener of an ordinary account on a loopback port received the TPM's identity and the logs: "
        f"fields {sorted(leaked)}; ek_certificate={base64.b64decode(ek_cert[0]) if ek_cert else None!r}; "
        f"event_log={base64.b64decode(event_log[0]) if event_log else None!r}")
