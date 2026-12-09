"""Round-4b protocol fixes (evidence/fixes/round4b/lead-brief.md):

DS-1   json_body_problem()'s depth scan was O(escaped quotes x body): one unterminated string holding the allowed number
       of escaped quotes froze the whole verifier (GIL held in sre) for ~10 s per unauthenticated 1 MiB session
       request and for hours per 32 MiB evidence body. The token regex now lets an unterminated string run to the end
       of the body, so no match attempt ever fails and the scan is linear.
P-SESS per-client-address limits: one address may have at most max_sessions_per_client open sessions (429 beyond), is served
       on max_connections_per_client connections at a time (more wait for one of those, then 429) and gets at most its
       share of the server threads (429 from the accept loop beyond), so one client can no longer fill the session
       table or take every slot. Honest attesters behind one address (a NAT) wait for their turn instead of being
       refused. With it: the memory of finished requests no longer stays in glibc's per-thread arenas.

Every test here fails on the pre-round-4b tree (/srv/tgos-lab/snap/pre-r4b-20261204; counterfactual run in
evidence/fixes/round4b/protocol/counterfactual-pre-r4b.txt). New names are looked up inside the tests, so that run
fails test by test rather than at collection. Simulated: the TPM (test_protocol_hardening.QNTPM). DV-R07 (the boot
snapshot waits for plymouth) is tested with the other packaging tests in test_dashboard_packaging.py.
"""
from __future__ import annotations

import base64
import inspect
import json
import os
import platform
import random
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

import test_protocol_hardening as ph
from tgos import cli
from tgos.agent import agent
from tgos.evidence import derive_nonce
from tgos.tpm import ekcert
from tgos.verifier import service

BS, QT = b"\\", b'"'


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


# =====================================================================================================================
# DS-1: the pre-scan is linear for every body
# =====================================================================================================================
def crafted(limits, size: int, kind: str = "unterminated") -> bytes:
    """The reviewer's body (review-summary DS-1): ONE unterminated string holding max_escapes escaped quotes, filler,
    and max_depth + 1 separate '[]' pairs. It passes every byte gate and forces the depth scan; its depth is 1.
    kind "pairs-first": the pairs come before the string. kind "escaped-newline": the string's last escape is an escaped
    newline behind the filler, where a token regex that does not match it (no re.DOTALL) fails after scanning all of it."""
    pairs, n = b"[]" * (limits.max_depth + 1), limits.max_escapes
    last = BS + b"\n" if kind == "escaped-newline" else b""
    string = QT + (BS + QT) * (n - 1 if last else n)
    string += b"a" * (size - len(string) - len(last) - len(pairs)) + last
    return pairs + string if kind == "pairs-first" else string + pairs


# Runs in a child process: a regex scan that holds the GIL cannot be interrupted from inside the test process, but a
# child can be killed. It times the handler's whole pre-parse step, parse_request_json (pre-scan + json.loads).
_CHILD = "\n".join((r"""
import json, sys, time
sys.dont_write_bytecode = True
from tgos.verifier import service as svc
BS, QT = b"\\", b'"'
""", inspect.getsource(crafted), r"""
for name, lim in (("session", svc.SESSION_LIMITS), ("evidence", svc.EVIDENCE_LIMITS)):
    for kind in ("unterminated", "pairs-first", "escaped-newline"):
        raw = crafted(lim, lim.max_bytes, kind)
        t = time.perf_counter()
        try:
            svc.parse_request_json(raw, lim)
            outcome = "parsed"
        except svc.VerifierError as exc:
            outcome = str(exc)[:120]
        print(json.dumps({"case": f"{name} {kind}", "bytes": len(raw), "seconds": time.perf_counter() - t,
                          "outcome": outcome}), flush=True)
"""))


def test_ds1_crafted_bodies_at_the_endpoint_limits_are_refused_in_linear_time():
    """Measured: 0.003 s for each 1 MiB session body and 0.13 s for each 32 MiB evidence body. Round 4: ~10 s per session body
    and hours per evidence body, with the GIL held."""
    src = Path(service.__file__).resolve().parents[2]          # the tree under test (also for counterfactual runs)
    env = dict(os.environ, PYTHONPATH=str(src), PYTHONDONTWRITEBYTECODE="1")
    try:
        out = subprocess.run([sys.executable, "-c", _CHILD], capture_output=True, text=True, env=env, timeout=40)
    except subprocess.TimeoutExpired as exc:
        partial = exc.stdout.decode() if isinstance(exc.stdout, bytes) else exc.stdout
        pytest.fail(f"the pre-scan of the crafted bodies did not finish within 40 s (super-linear); done: {partial!r}")
    assert out.returncode == 0, out.stderr[-2000:]
    rows = [json.loads(line) for line in out.stdout.splitlines()]
    assert [r["bytes"] for r in rows] == [service.MAX_SESSION_BODY] * 3 + [service.MAX_BODY] * 3
    for row in rows:
        assert row["seconds"] < (1.0 if row["bytes"] == service.MAX_SESSION_BODY else 5.0), row
        assert "not valid JSON" in row["outcome"], row             # the pre-scan let it through, json.loads refused it
    assert "Unterminated string" in rows[0]["outcome"] and "Unterminated string" in rows[3]["outcome"]


def oracle_problem(raw: bytes, limits) -> str | None:
    """Independent reference for json_body_problem(): the byte gates in the documented order, then the nesting depth
    by a byte state machine (no regex). A string runs to the next unescaped '"', or to the end of the body."""
    if len(raw) > limits.max_bytes:
        return "bytes"
    if not raw.isascii():
        return "ascii"
    if max(raw.count(b"[") + raw.count(b"{"), raw.count(b"]") + raw.count(b"}")) > limits.max_containers:
        return "containers"
    if raw.count(b",") + raw.count(b":") > limits.max_items:
        return "items"
    if raw.count(QT) > limits.max_quotes:
        return "quotes"
    if raw.count(BS) > limits.max_escapes:
        return "escapes"
    depth, i, in_string = 0, 0, False
    while i < len(raw):
        c = raw[i]
        if in_string:
            if c == 0x5C:
                i += 2
                continue
            in_string = c != 0x22
        elif c == 0x22:
            in_string = True
        elif c in (0x5B, 0x7B):
            depth += 1
            if depth > limits.max_depth:
                return "depth"
        elif c in (0x5D, 0x7D):
            depth -= 1
        i += 1
    return None


_KINDS = (("bytes", "exceeds the limit"), ("ascii", "ASCII"), ("containers", "arrays/objects"), ("items", "keys/values"),
          ("quotes", "JSON strings"), ("escapes", "escape sequences"), ("depth", "nested deeper"))


def problem_kind(problem: str | None) -> str | None:
    return None if problem is None else next((k for k, needle in _KINDS if needle in problem), problem)


def json_depth(o) -> int:
    if isinstance(o, (list, dict)):
        return 1 + max((json_depth(x) for x in (o.values() if isinstance(o, dict) else o)), default=0)
    return 0


def ds1_corpus(seed: int = 20261204, n: int = 1500) -> list[bytes]:
    rnd = random.Random(seed)

    def value(depth: int):
        r = rnd.random()
        if depth <= 0 or r < 0.25:
            return rnd.choice([7, None, True, "".join(rnd.choice('a[]{}"\\,: ') for _ in range(rnd.randint(0, 8)))])
        if r < 0.6:
            return [value(depth - 1) for _ in range(rnd.randint(0, 3))]
        return {rnd.choice(['k', '"', '[', '\\']): value(depth - 1) for _ in range(rnd.randint(0, 3))}

    out = [b"", QT, BS, QT + BS, b'"\\"', b'"\\\\"', b'["\\"]', b'"[[[[', b'[[[["', b'[[[["]]]]', b"[" * 12 + QT,
           b'"\\\n"[[[[', b'"\\\n[[[["', b'["\\\n"]', b'"\n[[[["']                    # a raw newline after a backslash, and alone
    for _ in range(n):
        doc = json.dumps(value(rnd.randint(0, 12))).encode()
        k = rnd.randint(0, len(doc))
        out += [doc, doc[:k], doc[:k] + QT + doc[k:], doc[:k] + BS + doc[k:], doc[:k] + BS + b"\n" + doc[k:], doc + BS,
                QT + doc, bytes(rnd.choice(b'ab[]{}",:\\ \n') for _ in range(rnd.randint(0, 40)))]
    return out


def test_ds1_prescan_agrees_with_an_independent_byte_state_machine():
    """Same answer as the oracle on every body (valid JSON, truncated, stray quotes and backslashes, byte soup); and
    never lets json.loads build a structure deeper than max_depth. The round-4 regex disagreed on bodies with an
    unterminated string (it counted the brackets inside it)."""
    wide = service.JsonLimits("wide", 1 << 30, 3, 1 << 30, 1 << 30, 1 << 30, 1 << 30)    # only the depth decides
    tight = service.JsonLimits("tight", 1 << 20, 2, 40, 1 << 20, 1 << 20, 4)
    corpus = ds1_corpus()
    differences, deep_valid = [], 0
    for raw in corpus:
        try:
            obj, valid = json.loads(raw), True
        except ValueError:
            obj, valid = None, False
        for limits in (service.SESSION_LIMITS, service.EVIDENCE_LIMITS, wide, tight):
            got = service.json_body_problem(raw, limits)
            if problem_kind(got) != oracle_problem(raw, limits):
                differences.append((limits.name, raw[:60], got, oracle_problem(raw, limits)))
            if valid and json_depth(obj) > limits.max_depth:
                deep_valid += 1
                assert got is not None, (limits.name, raw[:80])       # never None for a deeper valid document
    assert differences == []
    assert deep_valid > 500                                            # the safety check above is not vacuous


@pytest.fixture
def live(tmp_path):
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=40)
    yield tpm, v, port
    httpd.shutdown()
    httpd.server_close()


def http(port: int, method: str, path: str, body: bytes = b"", source: str | None = None,
         timeout: float = 60) -> tuple[int, dict, dict]:
    """One request from `source` (any address of 127.0.0.0/8 reaches the loopback listener, which sees that address).
    Returns (status, headers, JSON body)."""
    sock = socket.create_connection(("127.0.0.1", port), timeout=timeout,
                                    source_address=(source, 0) if source else None)
    try:
        sock.sendall(f"{method} {path} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\n"
                     f"Content-Length: {len(body)}\r\n\r\n".encode() + body)
        data = b""
        while chunk := sock.recv(65536):
            data += chunk
    finally:
        sock.close()
    head, _, rest = data.partition(b"\r\n\r\n")
    lines = head.decode(errors="replace").split("\r\n")
    headers = dict(line.split(": ", 1) for line in lines[1:] if ": " in line)
    return int(lines[0].split(" ", 2)[1]), headers, json.loads(rest or b"{}")


def test_ds1_one_crafted_session_request_no_longer_freezes_the_verifier(live):
    """The reviewer's live repro (s1_live: one unauthenticated 1 MiB POST /v1/sessions answered after 9.98 s, /healthz
    stalled 9.68 s) through the real HTTP handler: refused at once, and /healthz is answered meanwhile."""
    _, v, port = live
    result = {}

    def attack():
        t = time.monotonic()
        result["code"], _, result["doc"] = http(port, "POST", "/v1/sessions", crafted(service.SESSION_LIMITS,
                                                                                     service.MAX_SESSION_BODY))
        result["seconds"] = time.monotonic() - t

    t = threading.Thread(target=attack)
    t.start()
    time.sleep(0.05)
    t0 = time.monotonic()
    assert http(port, "GET", "/healthz")[0] == 200
    healthz = time.monotonic() - t0
    t.join(timeout=60)
    assert result["code"] == 400 and "Unterminated string" in result["doc"]["error"]
    assert result["seconds"] < 2.0, result["seconds"]            # round 4: ~10 s
    assert healthz < 1.0, healthz                                  # round 4: stalled for the whole scan


# =====================================================================================================================
# P-SESS: per-client-address limits
# =====================================================================================================================
def test_client_key_counts_the_addresses_one_client_can_choose_as_one():
    key = service.client_key
    assert key("203.0.113.7") == "203.0.113.7" and key("203.0.113.8") == "203.0.113.8"
    assert {key(a) for a in ("127.0.0.1", "127.0.0.2", "127.255.255.254", "::1", "::ffff:127.0.0.9")} == {"127.0.0.0/8"}
    assert key("2001:db8:1:2:aaaa::1") == key("2001:db8:1:ff::9") == "2001:db8:1::/56"    # one subscriber's prefix
    assert key("2001:db8:1:100::1") == "2001:db8:1:100::/56"                               # the next /56: another one
    assert key("::ffff:203.0.113.7") == "203.0.113.7"                                      # IPv4-mapped = the IPv4 address
    assert key("fe80::1%eth0") == "fe80::/56" and key("not-an-address") == "not-an-address"


@pytest.fixture
def loopback_clients(monkeypatch):
    """Tests have no other way to be several clients than 127.0.0.1, 127.0.0.2, ...: count those separately here. (The live
    runs use non-loopback addresses in a network namespace: evidence/fixes/round4b/protocol/psess_live.txt.)"""
    monkeypatch.setattr(service, "client_key", lambda host: host, raising=False)


def test_a_local_client_cannot_multiply_its_limits_with_loopback_addresses(tmp_path):
    """A process on the verifier's host can connect from any address of 127.0.0.0/8; they are one client."""
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "state", max_sessions_per_client=2)
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=8)
    try:
        body = json.dumps(_req(tpm)).encode()
        codes = [http(port, "POST", "/v1/sessions", body, source=f"127.0.0.{n}")[0] for n in range(1, 5)]
        assert codes == [200, 200, 429, 429]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_client_slots_bound_one_address_and_let_it_wait_for_itself_only():
    slots = service.ClientSlots(2)
    assert slots.acquire("a") and slots.acquire("a") and not slots.acquire("a") and slots.held("a") == 2
    t0 = time.monotonic()
    assert slots.acquire("b", wait=30) and time.monotonic() - t0 < 5                  # another address never waits
    assert not slots.acquire("a", wait=0.2) and 0.15 < time.monotonic() - t0 < 5      # bounded wait, then refused
    got = []
    waiter = threading.Thread(target=lambda: got.append(slots.acquire("a", wait=30)))
    waiter.start()
    time.sleep(0.1)
    assert not got
    slots.release("b")                                                                # not the address it waits for
    time.sleep(0.1)
    assert not got
    slots.release("a")
    waiter.join(timeout=10)
    assert got == [True] and slots.held("a") == 2
    slots.release("a")
    slots.release("a")
    assert slots._held == {}                                                          # nothing is kept per past address
    unlimited = service.ClientSlots(None)
    assert all(unlimited.acquire("a") for _ in range(100))


def _req(tpm) -> dict:
    return {"ek_public": _b64(tpm.ek_public), "ak_public": _b64(tpm.ak_public), "ek_certificate": _b64(tpm.ek_cert_der)}


def test_one_client_address_can_no_longer_fill_the_session_table(tmp_path):
    """The prover's session_cap_lockout.py (round 4): one client with an EK certificate that chains to NO anchor filled
    all 1,024 slots and the honest TPM was refused. Now that client stops at MAX_SESSIONS_PER_CLIENT (64) with
    VerifierClientLimit (HTTP 429), other addresses are served, and the global cap still holds across addresses."""
    honest = ph.QNTPM(tmp_path / "h")
    attacker = ph.QNTPM(tmp_path / "a")                            # its EK CA is not a trust anchor of the verifier
    v = ph.verifier_for(honest, tmp_path / "state")
    assert (v.max_open_sessions, v.max_sessions_per_client) == (1024, 64)
    for _ in range(64):
        assert v.create_session(_req(attacker), client="203.0.113.7")["ek_certificate"]["ok"] is False
    with pytest.raises(service.VerifierClientLimit, match=r"from this client address \(203\.0\.113\.7\): 64 \(max 64"):
        v.create_session(_req(attacker), client="203.0.113.7")
    assert v.create_session(_req(honest), client="198.51.100.9")["ek_certificate"]["ok"] is True
    assert len(v.sessions) == 65
    small = ph.verifier_for(honest, tmp_path / "s2", max_open_sessions=4, max_sessions_per_client=2)
    for client in ("192.0.2.1", "192.0.2.1", "192.0.2.2", "192.0.2.2"):
        small.create_session(_req(honest), client=client)
    with pytest.raises(service.VerifierBusy, match="4 open sessions") as exc:   # global cap: 503, not 429
        small.create_session(_req(honest), client="192.0.2.3")
    assert not isinstance(exc.value, service.VerifierClientLimit)


def test_honest_attesters_behind_one_address_keep_working(tmp_path):
    """NAT margin: 64 attestations in progress at once behind ONE address all get sessions; finished (used) sessions
    free their slots at once, so a NAT that completes its attestations is never locked out."""
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    nat = "192.0.2.10"
    opened = []
    for _ in range(64):
        sess = v.create_session(_req(tpm), client=nat)
        opened.append((sess["session_id"], tpm.activate_credential(base64.b64decode(sess["credential"]))))
    with pytest.raises(service.VerifierClientLimit):
        v.create_session(_req(tpm), client=nat)
    for sid, secret in opened[:3]:                                  # three of them finish their attestation
        r = v.appraise(sid, ph.body(tpm, sid, derive_nonce(sid, secret)))
        assert r["result"]["session_id"] == sid and r["result"]["quote"]["ok"] is True
    for _ in range(3):
        v.create_session(_req(tpm), client=nat)                    # their slots are free again
    with pytest.raises(service.VerifierClientLimit):
        v.create_session(_req(tpm), client=nat)


def test_the_per_client_session_limit_over_http(tmp_path, monkeypatch, loopback_clients):
    """Through the real handler: 429 + Retry-After for the address at its limit, refused without parsing its body;
    another address is still served."""
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "state", max_sessions_per_client=3)
    parsed, parse = [], service.parse_request_json
    monkeypatch.setattr(service, "parse_request_json", lambda raw, limits: (parsed.append(limits.name), parse(raw, limits))[1])
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=8)
    try:
        body = json.dumps(_req(tpm)).encode()
        for _ in range(3):
            assert http(port, "POST", "/v1/sessions", body, source="127.0.0.1")[0] == 200
        code, headers, doc = http(port, "POST", "/v1/sessions", body, source="127.0.0.1")
        assert code == 429 and headers.get("Retry-After") == "5" and len(parsed) == 3
        assert "too many open sessions from this client address (127.0.0.1): 3 (max 3 per address)" in doc["error"]
        assert http(port, "POST", "/v1/sessions", body, source="127.0.0.2")[0] == 200 and len(parsed) == 4
        info = http(port, "GET", "/v1/verifier")[2]
        assert (info["max_sessions_per_client"], info["max_connections_per_client"]) == (3, 8)
        busy = [json.loads(x) for x in (v.state / "audit.jsonl").read_text().splitlines()
                if json.loads(x)["event"] == "busy"]
        assert [(e["last_client"], e["last_limit"]) for e in busy] == [("127.0.0.1", "sessions per client")]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_the_real_agent_behind_an_address_at_its_session_limit(tmp_path, monkeypatch):
    """tgos attest through the real HTTP server, behind an address whose sessions are all taken by abandoned attestations:
    the agent reports the reason (no verdict, nothing saved), and attests normally once those sessions have expired."""
    log_bytes, ima_bytes, pcrs, cmd = ph.seal.protected_boot()
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce", max_sessions_per_client=2)
    latest = ph.wire_agent(monkeypatch, tmp_path, tpm, log_bytes, pcrs, ima_bytes, ph.seal.protected_runtime(cmd))
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=8)
    try:
        for _ in range(2):
            v.create_session(_req(tpm), client=service.client_key("127.0.0.1"))
        with pytest.raises(agent.AgentError, match=r"verifier refused \(429\): too many open sessions from this client"):
            agent.attest(f"http://127.0.0.1:{port}", pinned_key=v.public_key_b64)
        assert not latest.exists()
        for sess in v.sessions.values():
            sess.created -= service.SESSION_TTL + 1
        result = agent.attest(f"http://127.0.0.1:{port}", pinned_key=v.public_key_b64)
        assert result["authenticated"] is True and latest.exists()
        assert result["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "met_on_virtual_tpm"
    finally:
        httpd.shutdown()
        httpd.server_close()


def _stall(port: int, source: str) -> socket.socket:
    """A connection that sends headers announcing a body and then nothing: it holds its slot until the deadline."""
    sock = socket.create_connection(("127.0.0.1", port), timeout=10, source_address=(source, 0))
    sock.sendall(b"POST /v1/sessions HTTP/1.1\r\nHost: x\r\nContent-Length: 100000\r\n\r\n{")
    return sock


def test_one_client_address_cannot_take_every_connection_slot(tmp_path, loopback_clients):
    """verifier-10 left 'one client can hold all 16 slots'. Now one address is served on at most
    max_connections_per_client of them: its next connection waits for one of its own (here 0.3 s) and then gets 429,
    without ever taking a global slot, while other addresses are served at once."""
    v = service.Verifier(ekcert.TrustStore(), ph.WK, tmp_path / "state", max_connections=4,
                         max_connections_per_client=2)
    handler = service.make_handler(v)
    assert handler.client_slot_wait == service.CLIENT_SLOT_WAIT == 10
    handler.client_slot_wait = 0.3
    httpd, port = ph._server(handler, service.VerifierHTTPServer, max_threads=16)
    held = []
    try:
        held = [_stall(port, "127.0.0.1") for _ in range(2)]
        assert ph._wait(lambda: v.client_slots.held("127.0.0.1") == 2)
        t0 = time.monotonic()
        code, headers, doc = http(port, "GET", "/healthz", source="127.0.0.1")
        assert code == 429 and "from this client address" in doc["error"] and headers.get("Retry-After") == "5"
        assert time.monotonic() - t0 > 0.25                        # it waited for its own address first
        assert v.http_slots._value == 2                            # and never took a global slot
        assert http(port, "GET", "/healthz", source="127.0.0.2")[0] == 200
        for sock in held:
            sock.close()
        assert ph._wait(lambda: v.client_slots.held("127.0.0.1") == 0 and v.http_slots._value == 4)
        assert http(port, "GET", "/healthz", source="127.0.0.1")[0] == 200
    finally:
        for sock in held:
            sock.close()
        httpd.shutdown()
        httpd.server_close()


def test_a_burst_from_one_address_waits_for_its_turn(tmp_path):
    """Honest NAT margin: more simultaneous requests from one address than it may have served at once are not refused;
    each waits for one of the address's own slots. 24 requests of 50 ms each at the same instant, 8 at a time, all
    answered 200 (pre-round-4b: 16 at once, refused beyond; a cap that refuses at once would serve only 8)."""
    v = service.Verifier(ekcert.TrustStore(), ph.WK, tmp_path / "state")
    assert (v.max_connections, v.max_connections_per_client) == (16, 8)
    handler = service.make_handler(v)
    answer, most = handler.do_GET, []

    def slow(self):
        most.append(v.client_slots.held(service.client_key("127.0.0.1")))
        time.sleep(0.05)
        answer(self)

    handler.do_GET = slow
    httpd, port = ph._server(handler, service.VerifierHTTPServer, max_threads=72, max_threads_per_client=32)
    codes, barrier = [], threading.Barrier(24)

    def one():
        barrier.wait()
        codes.append(http(port, "GET", "/healthz", source="127.0.0.1")[0])

    try:
        threads = [threading.Thread(target=one) for _ in range(24)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        assert codes == [200] * 24
        assert max(most) == 8                                      # the limit held while the others waited
        assert ph._wait(lambda: httpd.client_threads._held == {} and v.http_slots._value == 16)
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_a_connection_flood_from_one_address_leaves_threads_for_the_others(tmp_path, loopback_clients):
    """The accept loop gives one address at most max_threads_per_client threads; beyond that it answers 429 itself, so a
    flood from one address no longer exhausts the threads of everyone."""
    v = service.Verifier(ekcert.TrustStore(), ph.WK, tmp_path / "state", max_connections=8)
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=6,
                             max_threads_per_client=3)
    held = []
    try:
        held = [_stall(port, "127.0.0.1") for _ in range(3)]
        assert ph._wait(lambda: httpd.client_threads.held("127.0.0.1") == 3)
        sock = socket.create_connection(("127.0.0.1", port), timeout=10, source_address=("127.0.0.1", 0))
        refused = b"".join(iter(lambda: sock.recv(4096), b""))      # sends nothing: answered by the accept loop itself
        sock.close()
        assert refused.startswith(b"HTTP/1.0 429 ") and b"from this client address" in refused
        assert httpd.client_threads.held("127.0.0.1") == 3
        assert http(port, "GET", "/healthz", source="127.0.0.2")[0] == 200
        for sock in held:
            sock.close()
        assert ph._wait(lambda: httpd.client_threads._held == {} and v.http_slots._value == 8)
    finally:
        for sock in held:
            sock.close()
        httpd.shutdown()
        httpd.server_close()


def test_per_client_limits_at_the_global_limits_are_off(tmp_path):
    """Behind a reverse proxy every client has the proxy's address: with both per-client limits set to the global ones,
    that address may use everything and is refused only by the global limits: 503, and at once."""
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "state", max_open_sessions=2, max_sessions_per_client=2, max_connections=2,
                        max_connections_per_client=2)
    assert v.client_slots.limit is None
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=16)
    held = []
    try:
        body = json.dumps(_req(tpm)).encode()
        answers = [http(port, "POST", "/v1/sessions", body) for _ in range(3)]
        assert [a[0] for a in answers] == [200, 200, 503] and "2 open sessions" in answers[2][2]["error"]
        held = [_stall(port, "127.0.0.1") for _ in range(2)]
        assert ph._wait(lambda: v.http_slots._value == 0)
        t0 = time.monotonic()
        code, _, doc = http(port, "GET", "/healthz")
        assert code == 503 and "verifier busy" in doc["error"] and time.monotonic() - t0 < 5
    finally:
        for sock in held:
            sock.close()
        httpd.shutdown()
        httpd.server_close()


@pytest.mark.skipif(platform.libc_ver()[0] != "glibc", reason="about glibc's malloc")
def test_the_memory_of_freed_request_bodies_goes_back_to_the_kernel(tmp_path):
    """The memory bound of PROTO-1 counts the bodies that are buffered at one time. With its default settings glibc kept
    the freed body of every finished request in the arena of its thread, for bodies just below the 32 MiB limit: the
    bodies of finished requests added up (round 4: 1.1 GiB when idle, evidence/fixes/round4b/protocol/psess_memory.txt).
    The real `tgos verifier` process, 2 rounds of 4 simultaneous bodies: ~40 MiB when idle again, round 4: ~160 MiB."""
    with socket.create_server(("127.0.0.1", 0)) as free:
        port = free.getsockname()[1]
    env = dict(os.environ, PYTHONPATH=str(Path(service.__file__).resolve().parents[2]), PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.Popen([sys.executable, "-m", "tgos", "verifier", "--port", str(port), "--state", str(tmp_path / "v")],
                            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    filler = b"A" * (service.MAX_BODY - 4096)                       # shared by all connections
    codes: list[bytes] = []

    def up() -> bool:
        try:
            return http(port, "GET", "/healthz")[0] == 200
        except OSError:
            return False

    def rss_mib() -> int:
        status = Path(f"/proc/{proc.pid}/status").read_text()
        return next(int(line.split()[1]) for line in status.splitlines() if line.startswith("VmRSS:")) // 1024

    def junk_evidence(sid: str) -> None:                            # parsed, then refused: the session stays open
        head, tail = b'{"format": "tgos-evidence/1", "ima_log": "', b'"}'
        with socket.create_connection(("127.0.0.1", port), timeout=60) as sock:
            sock.sendall(f"POST /v1/sessions/{sid}/evidence HTTP/1.1\r\nHost: x\r\n"
                         f"Content-Length: {len(head) + len(filler) + len(tail)}\r\n\r\n".encode() + head)
            sock.sendall(filler)
            sock.sendall(tail)
            codes.append(b"".join(iter(lambda: sock.recv(65536), b"")).split(b"\r\n", 1)[0])

    try:
        assert ph._wait(up, timeout=30)
        request = json.dumps(_req(ph.QNTPM(tmp_path / "t"))).encode()
        sids = [http(port, "POST", "/v1/sessions", request)[2]["session_id"] for _ in range(4)]
        for _ in range(2):
            threads = [threading.Thread(target=junk_evidence, args=(sid,)) for sid in sids]
            for th in threads:
                th.start()
            for th in threads:
                th.join(timeout=60)
        assert codes == [b"HTTP/1.0 400 Bad Request"] * 8
        assert ph._wait(lambda: rss_mib() < 90), f"{rss_mib()} MiB when idle again"
    finally:
        proc.terminate()
        proc.wait(timeout=30)


def test_serve_bounds_the_threads_in_total_and_per_address(tmp_path, monkeypatch):
    built = []

    class Recorder:
        def __init__(self, address, handler, max_threads, max_threads_per_client=None):
            built.append((max_threads, max_threads_per_client))

        def serve_forever(self):
            return None

    monkeypatch.setattr(service, "VerifierHTTPServer", Recorder)
    service.serve(service.Verifier(ekcert.TrustStore(), ph.WK, tmp_path / "a"), "127.0.0.1", 0)
    service.serve(service.Verifier(ekcert.TrustStore(), ph.WK, tmp_path / "b", max_connections_per_client=16),
                  "127.0.0.1", 0)
    assert built == [(72, 32), (72, None)]                          # the second: per-client limit off (reverse proxy)


def test_verifier_cli_passes_the_per_client_limits(tmp_path, monkeypatch):
    """Also: lowering a global limit lowers the per-address default with it; a fixed default would silently be off."""
    seen = []
    monkeypatch.setattr(service, "serve", lambda v, host, port: seen.append(v))

    def limits(*args) -> tuple[int, int, int | None]:
        assert cli.main(["verifier", "--state", str(tmp_path / "v"), *args]) == 0
        return seen[-1].max_sessions_per_client, seen[-1].max_connections_per_client, seen[-1].client_slots.limit

    assert limits() == (service.MAX_SESSIONS_PER_CLIENT, service.MAX_CONNECTIONS_PER_CLIENT, 8) == (64, 8, 8)
    assert limits("--max-open-sessions", "100", "--max-connections", "4") == (6, 2, 2)
    assert limits("--max-open-sessions", "8", "--max-connections", "2") == (1, 1, 1)
    assert limits("--max-sessions-per-client", "1024", "--max-connections-per-client", "99") == (1024, 16, None)   # off
    for bad in ("--max-sessions-per-client", "--max-connections-per-client"):
        with pytest.raises(ValueError, match="at least 1"):
            limits(bad, "0")
