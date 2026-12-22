"""Independent review of local/fix-local (ae53b8f): tests that try to break L-1 to L-5.

Run from the branch's root:
  PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider evidence/audit-2026-12-15/second-audit/review/local/test_review_local.py
Tests named test_rl_* are findings: they FAIL on the branch. Tests named test_sound_* are probes that PASS (the fix held).
"""
from __future__ import annotations

import base64
import http.client
import http.server
import json
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest

BRANCH_TESTS = Path(os.environ.get("TGOS_BRANCH", Path(__file__).resolve().parents[5])) / "tests"
sys.path.insert(0, str(BRANCH_TESTS))
from test_audit2_local import IS_ROOT, _serve, _start_unprivileged_listener, stubbed  # noqa: E402,F401

from tgos import attestconf  # noqa: E402
from tgos.agent import agent  # noqa: E402


# === RL-1: an http_proxy in the agent's environment makes the L-1 check judge the proxy, not the verifier ============
class _RootForwardProxy(http.server.BaseHTTPRequestHandler):
    """A plain forward proxy run by root (this test process): what a root-run local proxy (system-wide http_proxy in
    /etc/environment, which pam_env adds under sudo; an endpoint agent's local proxy) does with an absolute-form request."""
    def log_message(self, *a):
        pass

    def do_POST(self):
        target = urllib.request.urlparse(self.path)
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        c = http.client.HTTPConnection(target.hostname, target.port, timeout=10)
        c.request("POST", target.path, body=body, headers={"Content-Type": "application/json"})
        r = c.getresponse()
        data = r.read()
        self.send_response(r.status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


@pytest.mark.skipif(not IS_ROOT, reason="needs root to run the squatter as uid 65534")
def test_rl1_a_root_run_local_proxy_lets_another_users_listener_get_the_evidence(stubbed, monkeypatch):
    squatter, port = _start_unprivileged_listener()                      # uid 65534 on 127.0.0.1:port
    proxy = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _RootForwardProxy)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    monkeypatch.setenv("http_proxy", f"http://127.0.0.1:{proxy.server_address[1]}")
    for name in ("no_proxy", "NO_PROXY"):
        monkeypatch.delenv(name, raising=False)
    # _OPENER is built when agent.py is imported, so a process started with http_proxy has exactly this opener:
    monkeypatch.setattr(agent, "_OPENER", urllib.request.build_opener(agent._NoRedirect, agent._CheckedHTTPHandler))
    try:
        with pytest.raises(agent.AgentError):
            agent.attest(f"http://127.0.0.1:{port}", save=False, pinned_key=base64.b64encode(b"\x01" * 32).decode())
        time.sleep(0.2)
    finally:
        proxy.shutdown()
        squatter.terminate()
        out, _ = squatter.communicate(timeout=10)
    got = sorted({f for line in out.splitlines() if line.startswith("GOT ") for f in json.loads(line[4:])["fields"]})
    assert not got, f"uid 65534's listener received {got} through root's proxy; the check judged the proxy's socket"


# === RL-2: ONLINE_EK_CERT=no that the parser does not understand leaves the lookup ON ================================
@pytest.mark.parametrize("text", [
    "﻿ONLINE_EK_CERT=no\n",          # a UTF-8 byte-order mark before the first key
    "ONLINE_EK_CERT: no\n",               # ':' instead of '='
    "ONLINE_EK_CERT no\n",                # no '='
    "Export ONLINE_EK_CERT=no\n",         # 'export' in another case (keys are in any case)
    "ONLINE-EK-CERT=no\n",                # '-' for '_'
    "ONLINE_EK_CERTS=no\n",               # a near-miss key
])
def test_rl2_an_opt_out_the_parser_cannot_read_still_asks_the_tpm_maker(text):
    conf = attestconf.parse(text, "attestation.conf")
    # On the branch the parser notices every one of these (conf.problems is not empty) and still asks the TPM maker.
    assert conf.online_ek_cert is False, f"{text!r}: problems {conf.problems}, but the lookup stays on"


def test_rl2_the_agent_does_not_say_why(tmp_path, monkeypatch, capsys):
    """The agent prints none of `problems`; the dashboard's own parser does not report unknown keys either."""
    conf = tmp_path / "attestation.conf"
    conf.write_text("ONLINE_EK_CERT: no\n")
    monkeypatch.setattr(agent, "CONFIG", conf)
    called = []
    monkeypatch.setattr(agent, "_run", lambda cmd, w: called.append(cmd) or (_ for _ in ()).throw(RuntimeError("x")))
    try:
        agent._online_ek_certificate(tmp_path)
    except Exception:  # noqa: BLE001
        pass
    err = capsys.readouterr().err
    assert not called or "ONLINE_EK_CERT" in err, f"tpm2_getekcertificate was run ({called[0][0]}) and nothing said why"


# === probes that held (PASS on the branch) ==========================================================================
@pytest.mark.skipif(not IS_ROOT, reason="needs root")
def test_sound_reuseport_cannot_mix_owners():
    """root listens with SO_REUSEPORT; uid 65534 cannot join the group (the kernel compares sk_uid)."""
    s = socket.socket()
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)
    s.bind(("127.0.0.1", 0))
    s.listen()
    port = s.getsockname()[1]
    code = ("import socket; s=socket.socket(); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEPORT, 1)\n"
            f"try:\n s.bind(('127.0.0.1', {port})); s.listen(); print('JOINED')\nexcept OSError as e: print('REFUSED', e.errno)")
    out = subprocess.run([sys.executable, "-I", "-c", code], user=65534, capture_output=True, text=True).stdout
    s.close()
    assert out.startswith("REFUSED"), out


def test_sound_a_chunked_endless_answer_is_bounded():
    """Chunked transfer encoding: read(MAX_ANSWER + 1) stops at the bound."""
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.send_response(200)
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            chunk = b"A" * 65536
            try:
                for _ in range(200):                       # 12.5 MiB, more than the bound
                    self.wfile.write(b"%x\r\n%s\r\n" % (len(chunk), chunk))
                self.wfile.write(b"0\r\n\r\n")
            except OSError:
                pass

    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with pytest.raises(agent.AgentError, match="larger than"):
            agent._post(f"http://127.0.0.1:{srv.server_address[1]}/v1/sessions", {})
    finally:
        srv.shutdown()


@pytest.mark.skipif(not IS_ROOT, reason="needs root")
def test_sound_a_listener_that_passes_its_connection_on_is_judged_by_the_socket():
    """Hand-off: uid 65534 cannot make a root-owned socket answer. A user listener refused even when the verifier key is
    root's: the uid is the accepted socket's, whoever holds the descriptor."""
    p, port = _start_unprivileged_listener()
    try:
        c = socket.create_connection(("127.0.0.1", port))
        assert agent._server_end_uid(c.getsockname(), c.getpeername()) == 65534
        c.close()
    finally:
        p.terminate()
        p.communicate(timeout=10)


# === RL-3 (test gap): nothing in tests/test_audit2_local.py checks that an end the kernel does not list is refused ====
def test_rl3_an_end_the_kernel_does_not_list_is_refused(monkeypatch):
    """Passes on the branch; FAILS under the planted fault `if uid is None: return None` (which all 73 new tests miss).
    This is the branch a sandbox that hides /proc/net (ProcSubset=pid, PrivateNetwork=) or a proxy would take."""
    srv, port = _serve({"/v1/sessions": (200, b'{"ok": 1}')})
    monkeypatch.setattr(agent, "_server_end_uid", lambda here, there, proc_net=None: None)
    monkeypatch.setattr(agent.time, "sleep", lambda s: None)
    try:
        with pytest.raises(agent.AgentError, match="lists no live socket"):
            agent._post(f"http://127.0.0.1:{port}/v1/sessions", {})
    finally:
        srv.shutdown()
