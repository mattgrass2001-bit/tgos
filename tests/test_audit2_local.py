"""Second audit of 2026-12-15, local part (L-1 to L-5): the auditor's proof tests, adapted, and the fix's own tests.

The auditor read `dev` at eb8bf1e (UNIT, a container without a TPM). Their original files are kept unchanged, apart from
paths, in evidence/audit-2026-12-15/second-audit/proof-tests/local/; the findings are in
evidence/audit-2026-12-15/second-audit/local-audit.md and the fix record in .../second-audit/fixes/local.md.

  L-1  a plain-http loopback verifier could be answered by any local user (KI-97, D-070)
  L-2  verifier answers, refusal texts and latest.json had no size limit (KI-102)
  L-3  a task that ended during the PM-2 scan counted as a CAP_SYS_RAWIO holder (KI-103)
  L-4  a failing systemd-detect-virt was read as bare metal (KI-104)
  L-5  two parsers read /etc/tgos/attestation.conf differently (KI-105)

Tests named `..._control_...` pass on the old code too, on purpose: they show that what must keep working still works.
Every TPM step below the agent's network exchange is replaced; the sockets and /proc/net/tcp are the kernel's own.
"""
from __future__ import annotations

import base64
import http.client
import http.server
import ipaddress
import json
import os
import shutil
import stat
import struct
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

from tgos import attestconf
from tgos.agent import agent
from tgos.policy.checks import EvalContext, RuntimeState, evaluate
from tgos.policy.wellknown import WellKnownKeys
from tgos.status import collectors
from tgos.verifier.service import canonical

REPO = Path(__file__).resolve().parents[1]
MIB = 1024 * 1024
IS_ROOT = hasattr(os, "geteuid") and os.geteuid() == 0


# === helpers =========================================================================================================
def _serve(answers: dict) -> tuple[http.server.ThreadingHTTPServer, int]:
    """In-process HTTP server of this test's own user; answers: {path: (code, bytes)}."""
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


def _self_signed_result(session_id: str, padding) -> bytes:
    """A result signed by a key of its own (what anyone who answers for the verifier can make)."""
    key = Ed25519PrivateKey.generate()
    result = {"session_id": session_id, "padding": "A" * padding if isinstance(padding, int) else padding,
              "verdicts": {"eac_linux_v2_platform_requirements": {"state": "met", "note": "", "failing": []}},
              "checks": [], "verifier": {"name": "x", "mode": "x"}, "platform": {"tpm_trust": "physical"},
              "disclaimer": "x", "issued_at": 1, "expires_at": 2}
    pub = key.public_key().public_bytes(Encoding.Raw, PublicFormat.Raw)
    return json.dumps({"result": result, "verifier_public_key": base64.b64encode(pub).decode(),
                       "signature": base64.b64encode(key.sign(canonical(result))).decode()}).encode()


@pytest.fixture
def stubbed(tmp_path, monkeypatch):
    """Everything below the agent's network exchange is replaced: no TPM is touched, nothing of the real /etc is read."""
    eventlog = tmp_path / "binary_bios_measurements"
    # a real firmware log: since E-379 the agent reads it before it sends anything, and sends nothing if it cannot
    eventlog.write_bytes((Path(__file__).parent / "vectors" / "fc45-generic" / "eventlog.bin").read_bytes())
    (tmp_path / "mok").mkdir()
    (tmp_path / "mok" / "MokListRT").write_bytes(b"MOKLIST")
    monkeypatch.setattr(agent, "prepare_keys", lambda w, home=None: (b"EK-PUBLIC", b"EK-CERTIFICATE-DER", b"AK-PUBLIC"))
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


# === L-1: a plain-http loopback verifier could be answered by any local user =========================================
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
    """The auditor's squatter: as root it runs as uid 65534 (nobody: no capability, an ordinary account)."""
    kwargs = {"user": 65534} if IS_ROOT else {}
    p = subprocess.Popen([sys.executable, "-I", "-c", FAKE_VERIFIER], stdout=subprocess.PIPE, text=True, cwd="/",
                         **kwargs)
    line = p.stdout.readline()
    assert line.startswith("PORT "), line
    return p, int(line.split()[1])


def _as_another_user(monkeypatch) -> None:
    """Without root the squatter has this test's own uid, which the agent trusts (it could read the data anyway). Then
    the test makes the agent trust root only, so that the listener is another user's, as it is for the root agent."""
    if not IS_ROOT:
        monkeypatch.setattr(agent, "_trusted_listener_uids", lambda: {0}, raising=False)


def test_l1_control_plain_http_to_a_lan_address_is_refused():
    """Control (passes on the old code too): the transport policy refuses http:// to a non-loopback host."""
    from tgos.evidence import verifier_url_problem
    assert verifier_url_problem("http://192.0.2.10:8080") is not None


def test_l1_the_agent_hands_the_tpm_identity_and_logs_to_any_loopback_listener(stubbed, monkeypatch):
    """The auditor's test: an ordinary account listens on a loopback port; a verifier key IS pinned. Nothing of the TPM's
    identity or of the logs may reach it."""
    _as_another_user(monkeypatch)
    proc, port = _start_unprivileged_listener()
    try:
        if IS_ROOT:
            assert os.stat(f"/proc/{proc.pid}").st_uid == 65534     # the listener really is an unprivileged account
        pinned = base64.b64encode(b"\x01" * 32).decode()            # a pinned key does not help: nothing is signed yet
        with pytest.raises(agent.AgentError) as info:
            agent.attest(f"http://127.0.0.1:{port}", save=False, pinned_key=pinned)
        time.sleep(0.2)
    finally:
        proc.terminate()
        out, _ = proc.communicate(timeout=10)
    received = [json.loads(line[4:]) for line in out.splitlines() if line.startswith("GOT ")]
    leaked = {f for r in received for f in r["fields"]}
    assert not received, f"a listener of another account on a loopback port received a request: fields {sorted(leaked)}"
    assert "--allow-insecure-http" in str(info.value) and "uid" in str(info.value), str(info.value)


def test_l1_control_a_verifier_of_the_agents_own_user_is_used(monkeypatch):
    """Control: a listener of root, or of the agent's own user (here the in-process server), is still talked to."""
    srv, port = _serve({"/v1/sessions": (200, b'{"session_id": "s", "credential": "AAAA"}')})
    try:
        assert agent._post(f"http://127.0.0.1:{port}/v1/sessions", {}) == {"session_id": "s", "credential": "AAAA"}
    finally:
        srv.shutdown()


def test_l1_the_real_proc_net_tcp_names_the_owner_of_the_answering_socket(monkeypatch):
    """The kernel's own /proc/net/tcp, a real connection: when the agent trusts nobody, its own listener is refused
    before a byte is sent; when the operator allowed plain http, the same listener is used."""
    seen = []
    srv, port = _serve({"/v1/sessions": (200, b'{"ok": 1}')})
    real_do_post = srv.RequestHandlerClass.do_POST

    def counting(self):
        seen.append(self.path)
        real_do_post(self)

    srv.RequestHandlerClass.do_POST = counting
    monkeypatch.setattr(agent, "_trusted_listener_uids", lambda: set(), raising=False)
    try:
        with pytest.raises(agent.AgentError) as info:
            agent._post(f"http://127.0.0.1:{port}/v1/sessions", {})
        assert f"uid {os.geteuid()}" in str(info.value), str(info.value)
        time.sleep(0.1)
        assert seen == []                                          # refused before the request was sent
        assert agent._post(f"http://127.0.0.1:{port}/v1/sessions", {}, check_listener=False) == {"ok": 1}
        assert seen == ["/v1/sessions"]
    finally:
        srv.shutdown()


def _proc_net_address(ip: str, port: int) -> str:
    raw = ipaddress.ip_address(ip).packed
    return "".join("%08X" % struct.unpack("=I", raw[i:i + 4])[0] for i in range(0, len(raw), 4)) + ":%04X" % port


def _proc_net_line(n: int, local: tuple, remote: tuple, state: int, uid: int) -> str:
    return (f"{n:4d}: {_proc_net_address(*local)} {_proc_net_address(*remote)} {state:02X} 00000000:00000000 "
            f"00:00000000 00000000 {uid:5d}        0 {1000 + n} 1 0000000000000000 100 0 0 10 0\n")


HEADER = "  sl  local_address rem_address   st tx_queue rx_queue tr tm->when retrnsmt   uid  timeout inode\n"


def _fake_proc_net(tmp_path: Path, tcp: list[str], tcp6: list[str] | None = None) -> Path:
    d = tmp_path / "net"
    d.mkdir()
    (d / "tcp").write_text(HEADER + "".join(tcp))
    if tcp6 is not None:
        (d / "tcp6").write_text(HEADER + "".join(tcp6))
    return d


def test_l1_the_answering_socket_is_judged_not_the_listening_port(tmp_path):
    """root listens on 127.0.0.1:8080, but the socket that accepted THIS connection (another 4-tuple entry) belongs to
    uid 65534: that uid is reported, not root's. A check by port would be raced (SO_REUSEPORT, a restart)."""
    me, verifier = ("127.0.0.1", 41000), ("127.0.0.1", 8080)
    net = _fake_proc_net(tmp_path, [
        _proc_net_line(0, verifier, ("0.0.0.0", 0), 0x0A, 0),                  # root's listening socket
        _proc_net_line(1, me, verifier, 0x01, 0),                              # the agent's own end (root)
        _proc_net_line(2, verifier, me, 0x01, 65534),                          # the end that answers: nobody's
        _proc_net_line(3, verifier, ("127.0.0.1", 41001), 0x01, 0),            # root's end of another connection
    ])
    assert agent._server_end_uid(me, verifier, str(net)) == 65534


def test_l1_a_closed_server_end_does_not_count_as_roots(tmp_path):
    """/proc/net/tcp prints uid 0 for a TIME_WAIT entry, whoever owned the socket. Only a live end counts."""
    me, verifier = ("127.0.0.1", 41000), ("127.0.0.1", 8080)
    net = _fake_proc_net(tmp_path, [_proc_net_line(0, verifier, me, 0x06, 0), _proc_net_line(1, verifier, me, 0x05, 0)])
    assert agent._server_end_uid(me, verifier, str(net)) is None


def test_l1_a_half_open_server_end_counts_with_its_listeners_uid(tmp_path):
    """Before the server takes the connection, the kernel lists it as SYN_RECV with the listener's uid."""
    me, verifier = ("127.0.0.1", 41000), ("127.0.0.1", 8080)
    net = _fake_proc_net(tmp_path, [_proc_net_line(0, verifier, me, 0x03, 0)])
    assert agent._server_end_uid(me, verifier, str(net)) == 0


def test_l1_ipv6_and_ipv4_mapped_server_ends_are_found(tmp_path):
    """An IPv6 loopback connection, and an IPv4 one accepted by a dual-stack IPv6 listener (listed in tcp6 with
    ::ffff:127.0.0.1), are both found."""
    me6, verifier6 = ("::1", 41000), ("::1", 8080)
    me4, verifier4 = ("127.0.0.1", 41002), ("127.0.0.1", 8081)
    net = _fake_proc_net(tmp_path, [], [_proc_net_line(0, verifier6, me6, 0x01, 1000),
                                        _proc_net_line(1, ("::ffff:127.0.0.1", 8081), ("::ffff:127.0.0.1", 41002),
                                                       0x01, 0)])
    assert agent._server_end_uid(me6, verifier6, str(net)) == 1000
    assert agent._server_end_uid(me4, verifier4, str(net)) == 0
    assert agent._server_end_uid(("127.0.0.1", 1), verifier4, str(net)) is None


@pytest.mark.parametrize("url", ["http://localhost:8080", "http://LOCALHOST:8080/", "http://localhost"])
def test_l1_localhost_is_refused_for_plain_http(url):
    """'localhost' is a name: ::1 is tried first, so a listener on [::1]:8080 won while the verifier ran on 127.0.0.1.
    Plain http needs the address written out; https:// and an explicit allowance are unchanged."""
    from tgos.evidence import verifier_url_problem
    problem = verifier_url_problem(url)
    assert problem is not None and "127.0.0.1" in problem, problem
    assert verifier_url_problem(url, allow_insecure_http=True) is None
    assert verifier_url_problem(url.replace("http://", "https://")) is None


@pytest.mark.parametrize("url", ["http://127.0.0.1:8080", "http://127.0.0.2:8080", "http://[::1]:8080"])
def test_l1_control_literal_loopback_addresses_are_accepted(url):
    from tgos.evidence import verifier_url_problem
    assert verifier_url_problem(url) is None


def test_l1_attest_checks_the_listener_unless_plain_http_is_allowed(stubbed, monkeypatch):
    calls = []

    def fake_post(url, payload, timeout=60, check_listener=True):
        calls.append(check_listener)
        raise agent.AgentError("stop here")

    monkeypatch.setattr(agent, "_post", fake_post)
    for allow, want in ((None, True), (False, True), (True, False)):
        with pytest.raises(agent.AgentError, match="stop here"):
            agent.attest("http://127.0.0.1:8080", save=False, allow_insecure_http=allow)
        assert calls[-1] is want


# === L-2: verifier answers, refusal texts and latest.json had no size limit ==========================================
def test_l2_the_agent_buffers_an_answer_of_any_size_before_any_check():
    big = b'{"pad": "' + b"A" * (80 * MIB) + b'"}'          # far above any signed result
    srv, port = _serve({"/v1/sessions": (200, big)})
    try:
        with pytest.raises(agent.AgentError, match="larger than"):
            agent._post(f"http://127.0.0.1:{port}/v1/sessions", {})
    finally:
        srv.shutdown()


class _Endless:
    """A stream that never ends; records the size of every read (None: a read without a bound)."""
    def __init__(self, reads: list):
        self.reads = reads

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def read(self, amt=None):
        self.reads.append(amt)
        return b"A" * (amt if amt is not None and amt >= 0 else 1024)

    def close(self):
        pass


def test_l2_an_answer_is_read_with_a_bound(monkeypatch):
    """Not more than one byte over the limit is ever read: an answer that never ends costs 4 MiB, not all memory."""
    reads = []
    monkeypatch.setattr(agent, "_OPENER", type("Opener", (), {"open": lambda self, req, timeout=60: _Endless(reads)})())
    with pytest.raises(agent.AgentError, match="larger than"):
        agent._post("http://127.0.0.1:9/v1/sessions", {})
    assert reads == [agent.MAX_ANSWER + 1]


def test_l2_a_refusal_is_read_with_a_bound(monkeypatch):
    import email.message
    import urllib.error

    reads = []

    def refuse(self, req, timeout=60):
        raise urllib.error.HTTPError(req.full_url, 503, "Service Unavailable", email.message.Message(), _Endless(reads))

    monkeypatch.setattr(agent, "_OPENER", type("Opener", (), {"open": refuse})())
    with pytest.raises(agent.AgentError, match=r"verifier refused \(503\): Service Unavailable"):
        agent._post("http://127.0.0.1:9/v1/sessions", {})
    assert reads == [64 * 1024]          # a fixed number: the bound itself must not be able to grow unnoticed (review RL-3)


def test_l2_without_a_pinned_key_a_20_mib_self_signed_answer_is_saved_and_read_back_by_tgos_status(stubbed):
    from tgos import cli

    answers = {"/v1/sessions": (200, json.dumps({"session_id": "s1", "credential": "AAAA"}).encode()),
               "/v1/sessions/s1/evidence": (200, _self_signed_result("s1", 20 * MIB))}
    srv, port = _serve(answers)
    try:
        with pytest.raises(agent.AgentError, match="larger than"):
            agent.attest(f"http://127.0.0.1:{port}")        # what tgos-attest.service runs (no key pinned)
    finally:
        srv.shutdown()
    assert not agent.latest_path().exists()
    assert cli._load_last_attestation() == (None, "")


def test_l2_an_error_answer_of_any_size_becomes_the_error_text_of_the_run_record():
    """The refusal path: the verifier's "error" text became the AgentError, which tgos-dashboard-helper writes into
    /run/tgos/attest-last.json and prints into the journal."""
    srv, port = _serve({"/v1/sessions": (503, b'{"error": "' + b"E" * (40 * MIB) + b'"}')})
    try:
        with pytest.raises(agent.AgentError) as info:
            agent._post(f"http://127.0.0.1:{port}/v1/sessions", {})
    finally:
        srv.shutdown()
    assert len(str(info.value)) < 1024, f"the verifier's refusal text became a {len(str(info.value))}-character message"


def test_l2_a_long_refusal_text_is_cut():
    srv, port = _serve({"/v1/sessions": (400, json.dumps({"error": "why " * 5000}).encode())})
    try:
        with pytest.raises(agent.AgentError) as info:
            agent._post(f"http://127.0.0.1:{port}/v1/sessions", {})
    finally:
        srv.shutdown()
    text = str(info.value)
    assert text.startswith("verifier refused (400): why why") and "[20000 characters]" in text and len(text) < 1024


def test_l2_control_a_short_refusal_text_is_kept_whole():
    srv, port = _serve({"/v1/sessions": (503, b'{"error": "too many open sessions"}')})
    try:
        with pytest.raises(agent.AgentError) as info:
            agent._post(f"http://127.0.0.1:{port}/v1/sessions", {})
    finally:
        srv.shutdown()
    assert str(info.value) == "verifier refused (503): too many open sessions"


def test_l2_a_refused_session_text_is_cut(stubbed):
    srv, port = _serve({"/v1/sessions": (200, json.dumps({"error": "E" * 100_000}).encode())})
    try:
        with pytest.raises(agent.AgentError) as info:
            agent.attest(f"http://127.0.0.1:{port}", save=False)
    finally:
        srv.shutdown()
    assert str(info.value).startswith("verifier refused session: EEE") and len(str(info.value)) < 1024


def test_l2_a_small_deeply_nested_answer_cannot_become_a_huge_saved_file(stubbed):
    """latest.json is written with indent 2, and `tgos status --json` writes it again one level deeper: nesting turns a
    small answer into a large file. About 90 KB nested 100 deep would become a 6.3 MB latest.json; that is refused."""
    nested = [1] * 30_000
    for _ in range(100):
        nested = [nested]
    body = _self_signed_result("s1", nested)
    assert len(body) < 100_000
    answers = {"/v1/sessions": (200, json.dumps({"session_id": "s1", "credential": "AAAA"}).encode()),
               "/v1/sessions/s1/evidence": (200, body)}
    srv, port = _serve(answers)
    try:
        try:
            agent.attest(f"http://127.0.0.1:{port}")
        except agent.AgentError as exc:
            assert "larger than" in str(exc)
    finally:
        srv.shutdown()
    latest = agent.latest_path()
    saved = latest.stat().st_size if latest.exists() else 0
    assert saved <= 4 * MIB, f"a {len(body)}-byte answer was saved as a {saved}-byte latest.json"


def test_l2_control_a_genuine_size_answer_is_saved_and_read_back(stubbed):
    from tgos import cli

    answers = {"/v1/sessions": (200, json.dumps({"session_id": "s1", "credential": "AAAA"}).encode()),
               "/v1/sessions/s1/evidence": (200, _self_signed_result("s1", 30_000))}   # a genuine result: 17 to 31 KB
    srv, port = _serve(answers)
    try:
        signed = agent.attest(f"http://127.0.0.1:{port}")
    finally:
        srv.shutdown()
    assert signed["agent_check"] == "unauthenticated" and agent.latest_path().exists()
    data, problem = cli._load_last_attestation()
    assert problem == "" and data["result"]["session_id"] == "s1"


def test_l2_tgos_status_reads_latest_json_with_a_bound(tmp_path, monkeypatch):
    """A latest.json over the limit (an older agent saved any size) is not read whole and is reported unreadable."""
    from tgos import cli

    monkeypatch.setattr(agent, "STATE", tmp_path)
    latest = agent.latest_path()
    latest.parent.mkdir(parents=True)
    latest.write_bytes(b'{"result": {"pad": "' + b"A" * (6 * MIB) + b'"}}')
    data, problem = cli._load_last_attestation()
    assert data is None and "larger than" in problem, problem
    reads = []
    endless = type("Latest", (), {"exists": lambda self: True, "open": lambda self, mode="r": _Endless(reads)})()
    monkeypatch.setattr(cli, "_latest_path", lambda: endless)
    data, problem = cli._load_last_attestation()
    assert data is None and "larger than" in problem and reads == [agent.MAX_SAVED + 1], (problem, reads)


# === L-3: a task that ends during the PM-2 scan counted as a CAP_SYS_RAWIO holder ====================================
INIT_NS = "user:[4026531837]"
CHILD_NS = "user:[4026532999]"


def _stat(pid: int, comm: str, flags: int = 0x400100, start: int = 5000) -> str:
    rest = ["S", "1", str(pid), str(pid), "0", "-1", str(flags)] + ["0"] * 12 + [str(start)] + ["0"] * 30
    return f"{pid} ({comm}) " + " ".join(rest) + "\n"


def _status(comm: str, cap: str) -> str:
    return (f"Name:\t{comm}\nState:\tS (sleeping)\nCapInh:\t0000000000000000\nCapPrm:\t{cap}\nCapEff:\t{cap}\n"
            f"CapBnd:\t{cap}\nCapAmb:\t0000000000000000\n")


def _proc(root: Path, pid: int, comm: str, cap: str, ns: str | None) -> Path:
    d = root / "proc" / str(pid)
    (d / "task" / str(pid) / "ns").mkdir(parents=True)
    (d / "ns").mkdir()
    (d / "stat").write_text(_stat(pid, comm))
    (d / "task" / str(pid) / "status").write_text(_status(comm, cap))
    if ns:
        os.symlink(ns, d / "ns" / "user")
        os.symlink(ns, d / "task" / str(pid) / "ns" / "user")
    return d


@pytest.fixture
def fake_root(tmp_path):
    _proc(tmp_path, 1, "systemd", "000001fffffdffff", INIT_NS)           # after the drop: no bit 17 in PID 1
    return tmp_path


def _readlink_failing(pid: int, exc: OSError, remove: Path | None = None):
    real_readlink = os.readlink

    def fake(path, *a, **kw):
        if str(path).endswith(f"{pid}/task/{pid}/ns/user"):
            if remove is not None:
                shutil.rmtree(remove)                   # the task ended after its status was read
            raise exc
        return real_readlink(path, *a, **kw)
    return fake


def test_l3_a_user_namespace_task_that_exits_during_the_scan_is_counted_as_a_holder(fake_root, monkeypatch):
    victim = _proc(fake_root, 4242, "sandbox-helper", "000001ffffffffff", None)   # full caps, in ITS OWN namespace
    monkeypatch.setattr(collectors.os, "readlink",
                        _readlink_failing(4242, FileNotFoundError(2, "No such file or directory"), victim))
    holders, total, error = collectors.rawio_holders(str(fake_root))
    assert error is None
    assert total == 0 and holders == [], f"a task that no longer exists was counted as a holder: {holders}"


def test_l3_a_task_that_is_gone_with_esrch_is_left_out(fake_root, monkeypatch):
    victim = _proc(fake_root, 4245, "sandbox-helper", "000001ffffffffff", None)
    monkeypatch.setattr(collectors.os, "readlink", _readlink_failing(4245, ProcessLookupError(3, "No such process"), victim))
    assert collectors.rawio_holders(str(fake_root)) == ([], 0, None)


def test_l3_control_enoent_for_a_task_that_is_still_listed_counts(fake_root, monkeypatch):
    """ENOENT while /proc still lists the task: it may be alive, so it counts (fail closed), as before."""
    _proc(fake_root, 4246, "mystery", "000001ffffffffff", None)
    monkeypatch.setattr(collectors.os, "readlink", _readlink_failing(4246, FileNotFoundError(2, "No such file or directory")))
    holders, total, error = collectors.rawio_holders(str(fake_root))
    assert total == 1 and holders[0]["pid"] == 4246 and holders[0]["user_ns"] == "unreadable"


def test_l3_control_a_live_task_whose_namespace_cannot_be_read_still_counts(fake_root, monkeypatch):
    """EACCES on a task that is still there fails closed."""
    _proc(fake_root, 4243, "mystery", "000001ffffffffff", None)
    monkeypatch.setattr(collectors.os, "readlink", _readlink_failing(4243, PermissionError(13, "Permission denied")))
    holders, total, error = collectors.rawio_holders(str(fake_root))
    assert total == 1 and holders[0]["pid"] == 4243 and holders[0]["user_ns"] == "unreadable"


def test_l3_control_a_live_task_in_its_own_namespace_is_left_out(fake_root):
    _proc(fake_root, 4244, "sandbox-helper", "000001ffffffffff", CHILD_NS)
    assert collectors.rawio_holders(str(fake_root)) == ([], 0, None)


# === L-4: a failing systemd-detect-virt was read as bare metal =======================================================
VM_CPUINFO = "processor\t: 0\nvendor_id\t: GenuineIntel\nflags\t\t: fpu vme de pse tsc msr hypervisor smep smap\n"
METAL_CPUINFO = "processor\t: 0\nvendor_id\t: GenuineIntel\nflags\t\t: fpu vme de pse tsc msr smep smap\n"


def _stub_detect_virt(tmp_path: Path, monkeypatch, script: str, cpuinfo: str = VM_CPUINFO) -> None:
    d = tmp_path / "bin"
    d.mkdir()
    f = d / "systemd-detect-virt"
    f.write_text("#!/bin/sh\n" + script + "\n")
    f.chmod(f.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    monkeypatch.setenv("PATH", f"{d}{os.pathsep}{os.environ.get('PATH', '')}")
    real_read = collectors._read
    monkeypatch.setattr(collectors, "_read",
                        lambda p, binary=False: cpuinfo if str(p) == "/proc/cpuinfo" else real_read(p, binary))


def _tpm1(virt: str) -> str:
    rt = RuntimeState(tpm_present=True, tpm_version=2, virtualization=virt)
    checks = evaluate(None, rt, WellKnownKeys.load(), EvalContext(mode="local"))
    return next(c.status for c in checks if c.id == "TPM-1")


def test_l4_control_a_detected_vm_warns(tmp_path, monkeypatch):
    _stub_detect_virt(tmp_path, monkeypatch, "echo kvm; exit 0")
    assert collectors.detect_virtualization() == "kvm"
    assert _tpm1("kvm") == "warn"


def test_l4_control_bare_metal_stays_none(tmp_path, monkeypatch):
    """On bare metal systemd-detect-virt prints 'none' AND exits 1: that is an answer, not a failure."""
    _stub_detect_virt(tmp_path, monkeypatch, "echo none; exit 1", METAL_CPUINFO)
    assert collectors.detect_virtualization() == "none"
    assert _tpm1("none") == "pass"


def test_l4_a_failing_systemd_detect_virt_in_a_vm_is_read_as_bare_metal(tmp_path, monkeypatch):
    _stub_detect_virt(tmp_path, monkeypatch, 'echo "Failed to check for virtualization: Input/output error" >&2; exit 1')
    virt = collectors.detect_virtualization()
    status = _tpm1(virt)
    assert virt == "unknown-hypervisor" and status == "warn", (virt, status)


def test_l4_an_answer_that_is_not_one_of_its_own_falls_back_to_the_cpu_flag(tmp_path, monkeypatch):
    _stub_detect_virt(tmp_path, monkeypatch, "echo 'Failed to check for virtualization'; exit 1")
    assert collectors.detect_virtualization() == "unknown-hypervisor"


def test_l4_exit_0_with_no_output_is_no_answer_either(tmp_path, monkeypatch):
    _stub_detect_virt(tmp_path, monkeypatch, "exit 0")
    assert collectors.detect_virtualization() == "unknown-hypervisor"


def test_l4_a_failing_tool_on_a_cpu_without_the_flag_cannot_tell(tmp_path, monkeypatch):
    """No answer and no hypervisor flag: 'unknown', as when the program cannot run (INV-03), never 'none'."""
    _stub_detect_virt(tmp_path, monkeypatch, "exit 1", METAL_CPUINFO)
    assert collectors.detect_virtualization() == "unknown"


# === L-5: two parsers read /etc/tgos/attestation.conf differently ====================================================
KEY = base64.b64encode(b"\x07" * 32).decode()


def _online_lookups(tmp_path: Path, monkeypatch, text: str | bytes | None) -> list[str]:
    conf = tmp_path / "attestation.conf"
    if text is not None:
        conf.write_bytes(text if isinstance(text, bytes) else text.encode())
    monkeypatch.setattr(agent, "CONFIG", conf)
    calls = []

    def fake_run(args, cwd, input_=None):
        calls.append(args[0])
        raise agent.AgentError("no network in this test")

    monkeypatch.setattr(agent, "_run", fake_run)
    agent._online_ek_certificate(tmp_path)
    return calls


@pytest.mark.parametrize("line", ["ONLINE_EK_CERT='no'", "online_ek_cert=no", "export ONLINE_EK_CERT=no",
                                  'ONLINE_EK_CERT="off"', "ONLINE_EK_CERT=nope", "ONLINE_EK_CERT=",
                                  "ONLINE_EK_CERT=no  # never ask the vendor"])
def test_l5_the_online_ek_certificate_opt_out_is_ignored(tmp_path, monkeypatch, line):
    """The auditor's three spellings, and values that are not a clear yes: no request to the TPM maker's service."""
    calls = _online_lookups(tmp_path, monkeypatch, line + "\n")
    assert "tpm2_getekcertificate" not in calls, f"{line!r}: the agent still asked the TPM maker's service"


@pytest.mark.parametrize("text", [None, "", "# nothing\n", "ONLINE_EK_CERT=yes\n", "online_ek_cert='true'\n"])
def test_l5_control_the_documented_default_and_a_clear_yes_ask_the_service(tmp_path, monkeypatch, text):
    """attestation.conf.example: ONLINE_EK_CERT=yes is the default; a missing file or key keeps it."""
    assert _online_lookups(tmp_path, monkeypatch, text)[-1] == "tpm2_getekcertificate"          # before it: which maker (D-468)


def test_l5_a_config_that_cannot_be_read_does_not_enable_the_lookup(tmp_path, monkeypatch):
    """A file that is there but cannot be read as text may say no: fail safe, no request."""
    calls = _online_lookups(tmp_path, monkeypatch, b"ONLINE_EK_CERT=no\n# \xff\xfe not UTF-8\n")
    assert "tpm2_getekcertificate" not in calls


@pytest.mark.parametrize("line", [f"VERIFIER_PUBLIC_KEY='{KEY}'", f"verifier_public_key={KEY}",
                                  f"export VERIFIER_PUBLIC_KEY={KEY}", f'VERIFIER_PUBLIC_KEY = "{KEY}"'])
def test_l5_the_attestation_run_and_tgos_status_pin_different_keys(tmp_path, monkeypatch, line):
    from tgos.dashboard.sources import parse_attestation_conf

    conf = tmp_path / "attestation.conf"
    conf.write_text(line + "\n")
    monkeypatch.setattr(agent, "CONFIG", conf)
    service_key = parse_attestation_conf(conf.read_text(), str(conf)).verifier_public_key   # tgos-attest.service
    status_key = agent._config().verifier_public_key                                       # tgos status, verify-result
    assert service_key == KEY
    assert status_key == service_key, f"{line!r}: the attestation pins {service_key!r}, tgos status pins {status_key!r}"


def test_l5_tgos_status_pins_the_key_the_service_pins(tmp_path, monkeypatch):
    """The same through `tgos status`'s own code: describe_last_attestation gets the unquoted key."""
    from tgos import cli

    conf = tmp_path / "attestation.conf"
    conf.write_text(f"VERIFIER_PUBLIC_KEY='{KEY}'\n")
    monkeypatch.setattr(agent, "CONFIG", conf)
    assert cli._pinned_verifier_key() == KEY


@pytest.mark.parametrize("line", ["ALLOW_INSECURE_HTTP='yes'", "allow_insecure_http=yes", "export ALLOW_INSECURE_HTTP=on"])
def test_l5_allow_insecure_http_is_read_as_the_service_reads_it(stubbed, monkeypatch, line):
    """`tgos attest` without --allow-insecure-http reads ALLOW_INSECURE_HTTP itself; it must agree with the service."""
    from tgos.dashboard.sources import parse_attestation_conf

    (stubbed / "attestation.conf").write_text(line + "\n")
    assert parse_attestation_conf(line + "\n").allow_insecure_http is True
    monkeypatch.setattr(agent, "prepare_keys", lambda w, home=None: (_ for _ in ()).throw(agent.AgentError("reached the TPM step")))
    with pytest.raises(agent.AgentError, match="reached the TPM step"):
        agent.attest("http://192.0.2.10:8080", save=False)     # past the transport policy: the allowance was read


LINES = ["VERIFIER_URL=https://v.example/", "verifier_url = 'https://v.example:8443'", "export VERIFIER_URL=\"http://10.0.2.2:8080\"",
         "VERIFIER_URL=file:///etc/shadow", "VERIFIER_URL=", f"VERIFIER_PUBLIC_KEY={KEY}", f"verifier_public_key='{KEY}'",
         "VERIFIER_PUBLIC_KEY=", "ALLOW_INSECURE_HTTP=yes", "ALLOW_INSECURE_HTTP='1'", "allow_insecure_http=no",
         "ALLOW_INSECURE_HTTP=maybe", "  # comment", "nonsense", "export  ALLOW_INSECURE_HTTP=TRUE"]


@pytest.mark.parametrize("line", LINES)
def test_l5_the_agent_reads_what_the_dashboard_reads(line):
    """Until the dashboard's own parser is replaced by tgos.attestconf (sources.py belongs to another change), both must
    give the same URL, key and allowance for every line."""
    from tgos.dashboard.sources import parse_attestation_conf

    ours, theirs = attestconf.parse(line + "\n", "x.conf"), parse_attestation_conf(line + "\n", "x.conf")
    assert (ours.verifier_url, ours.verifier_public_key, ours.allow_insecure_http) == \
           (theirs.verifier_url, theirs.verifier_public_key, theirs.allow_insecure_http)
    assert [p for p in theirs.problems if p not in ours.problems] == []


def test_l5_unknown_keys_and_unclear_values_are_reported():
    from tgos import attestconf

    conf = attestconf.parse("ONLINE_EK_CERTS=no\nONLINE_EK_CERT=maybe\nALLOW_INSECURE_HTTP=perhaps\n", "x.conf")
    assert conf.online_ek_cert is False and conf.allow_insecure_http is False
    assert any("ONLINE_EK_CERTS" in p and "unknown" in p for p in conf.problems), conf.problems
    assert any("ONLINE_EK_CERT" in p and "maybe" in p for p in conf.problems), conf.problems
    assert any("ALLOW_INSECURE_HTTP" in p and "perhaps" in p for p in conf.problems), conf.problems


# === review round 2 (RL-1 to RL-3, /tmp copy of the reviewer's tests, adapted) ====================================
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
        with pytest.raises(agent.AgentError, match="through the proxy"):
            agent.attest(f"http://127.0.0.1:{port}", save=False, pinned_key=base64.b64encode(b"\x01" * 32).decode())
        time.sleep(0.2)
    finally:
        proxy.shutdown()
        squatter.terminate()
        out, _ = squatter.communicate(timeout=10)
    got = sorted({f for line in out.splitlines() if line.startswith("GOT ") for f in json.loads(line[4:])["fields"]})
    assert not got, f"uid 65534's listener received {got} through root's proxy; the check judged the proxy's socket"




def test_rl1_control_a_proxy_does_not_stop_a_request_that_is_not_checked(monkeypatch):
    """Plain http that is allowed (check_listener False) and https are not judged by the listener check: a proxy stays."""
    seen = []
    monkeypatch.setattr(agent._CheckedHTTPHandler, "do_open", lambda self, cls, req: seen.append(cls) or "opened")
    req = urllib.request.Request("http://127.0.0.1:9/")
    req.set_proxy("127.0.0.1:3128", "http")
    req.check_listener = False
    assert agent._CheckedHTTPHandler().http_open(req) == "opened" and seen == [http.client.HTTPConnection]
    req.check_listener = True
    with pytest.raises(agent.AgentError, match="through the proxy 127.0.0.1:3128"):
        agent._CheckedHTTPHandler().http_open(req)
    assert [h for h in agent._OPENER.handlers if isinstance(h, urllib.request.HTTPSHandler)], "https keeps its handler"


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


def test_rl2_the_agent_does_not_ask_the_tpm_maker_for_an_opt_out_it_could_not_read(tmp_path, monkeypatch):
    conf = tmp_path / "attestation.conf"
    conf.write_text("ONLINE_EK_CERT: no\n")
    monkeypatch.setattr(agent, "CONFIG", conf)
    called = []
    monkeypatch.setattr(agent, "_run", lambda cmd, w: called.append(cmd))
    assert agent._online_ek_certificate(tmp_path) is None
    assert not called, f"{called[0][0]} was run although the file asks for no lookup"


def test_rl2_tgos_attest_says_what_it_could_not_read(tmp_path, monkeypatch, capsys):
    from tgos import cli

    conf = tmp_path / "attestation.conf"
    conf.write_text("ONLINE_EK_CERT: no\n")
    monkeypatch.setattr(agent, "CONFIG", conf)
    monkeypatch.setattr(agent, "attest", lambda *a, **k: (_ for _ in ()).throw(agent.AgentError("stop")))
    args = type("A", (), {"verifier": "https://v.example", "verifier_key": None, "challenge": None,
                          "allow_insecure_http": False})()
    assert cli.cmd_attest(args) != 0
    err = capsys.readouterr().err
    assert "attestation.conf" in err and "not a KEY=VALUE line" in err, err


def test_rl2_a_byte_order_mark_is_dropped_and_the_first_line_is_read():
    conf = attestconf.parse("\ufeffVERIFIER_URL=https://v.example\nONLINE_EK_CERT=yes\n", "attestation.conf")
    assert conf.verifier_url == "https://v.example" and conf.problems == [] and conf.online_ek_cert is True


def test_rl2_control_a_clear_yes_keeps_the_lookup_on_next_to_an_unrelated_problem():
    conf = attestconf.parse("ONLINE_EK_CERT=yes\nsomething odd\n", "attestation.conf")
    assert conf.problems and conf.online_ek_cert is True


def test_rl3_an_end_the_kernel_does_not_list_is_refused(monkeypatch):
    """Fails under the planted fault `if uid is None: return None`. This is the branch a sandbox that hides /proc/net (ProcSubset=pid, PrivateNetwork=) or a proxy would take."""
    srv, port = _serve({"/v1/sessions": (200, b'{"ok": 1}')})
    monkeypatch.setattr(agent, "_server_end_uid", lambda here, there, proc_net=None: None)
    monkeypatch.setattr(agent.time, "sleep", lambda s: None)
    try:
        with pytest.raises(agent.AgentError, match="lists no live socket"):
            agent._post(f"http://127.0.0.1:{port}/v1/sessions", {})
    finally:
        srv.shutdown()
