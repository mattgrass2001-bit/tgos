"""Round-3 protocol hardening (prove-result residuals verifier-4/agent-7, verifier-5, verifier-10, verifier-6, verifier-9,
agent-10). Every test fails on the round-2 code and passes with the fix (counterfactual runs: evidence/fixes/round3/).

Simulated parts: TPM key handling and signing (QNTPM below, which - unlike the older simulators - puts the AK's real
Qualified Name into TPMS_ATTEST.qualifiedSigner) and the tpm2-tools steps of the agent. Every verifier, agent-logic,
CLI and dashboard-model code path is the real one; evidence is built from the genuine fc45 vectors.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import io
import json
import os
import select
import shutil
import socket
import struct
import threading
import time
import types
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer, ThreadingHTTPServer
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

import keyproof_support
import test_ima_seal as seal   # the tester's protected-boot construction (tests/test_ima_seal.py), reused verbatim
from tgos import cli
from tgos.agent import agent
from tgos.dashboard.model import AttestationConfig, Inputs, build_model
from tgos.dashboard.sources import parse_attestation_conf
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce
from tgos.policy.checks import EvalContext, RuntimeState
from tgos.policy.wellknown import WellKnownKeys
from tgos.status import collectors
from tgos.tpm import ekcert
from tgos.tpm import quote as q
from tgos.tpm import structures as s
from tgos.verifier import service

VEC = Path(__file__).parent / "vectors"
FIX = Path(__file__).parent / "fixtures"
WK = WellKnownKeys.load()
MOK_NAMES = ("MokListRT", "MokListXRT", "MokListTrustedRT")
GENUINE = sorted(p.name for p in VEC.iterdir() if p.is_dir() and (p / "quote.msg").exists() and (p / "ek.pub").exists())


def _tpm2b(b: bytes) -> bytes:
    return struct.pack(">H", len(b)) + b


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


class QNTPM(seal.SimTPM):
    """test_ima_seal's simulated TPM, but quoting with the AK's Qualified Name under the EK as a real TPM does
    (`signer` overrides it, e.g. with the placeholder the older simulators use)."""

    def __init__(self, workdir: Path, signer: bytes | None = None):
        workdir.mkdir(parents=True, exist_ok=True)
        super().__init__(workdir)
        self.signer = signer

    @property
    def qualified_name(self) -> bytes:
        return s.ak_qualified_name_under_ek(s.parse_public(self.ek_public), self.ak_area)

    def quote(self, nonce: bytes, pcrs: dict[int, bytes], selection: tuple[int, ...] = QUOTE_PCRS,
              key: rsa.RSAPrivateKey | None = None) -> tuple[bytes, bytes]:
        digest = hashlib.sha256(b"".join(pcrs[p] for p in sorted(selection))).digest()
        att = (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE)
               + _tpm2b(self.qualified_name if self.signer is None else self.signer) + _tpm2b(nonce)
               + struct.pack(">QIIB", 123456789, 7, 0, 1) + struct.pack(">Q", 0x2024012500120000)
               + s.marshal_pcr_selection_list([s.PCRSelection(s.ALG_SHA256, tuple(sorted(selection)))]) + _tpm2b(digest))
        sig = (key or self.ak).sign(att, padding.PKCS1v15(), hashes.SHA256())
        return att, struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + _tpm2b(sig)


def verifier_for(tpm: QNTPM, state: Path, **kw) -> service.Verifier:
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return service.Verifier(trust, WK, state, **kw)


def session(v: service.Verifier, tpm: QNTPM, **extra) -> tuple[str, bytes, dict]:
    sess = v.create_session({"ek_public": _b64(tpm.ek_public), "ak_public": _b64(tpm.ak_public),
                             "ek_certificate": _b64(tpm.ek_cert_der), **extra})
    return sess["session_id"], tpm.activate_credential(base64.b64decode(sess["credential"])), sess


def body(tpm: QNTPM, sid: str, nonce: bytes, vm: str = "fc45-generic", log_bytes: bytes | None = None,
         pcrs: dict[int, bytes] | None = None, ima_bytes: bytes | None = None, runtime: dict | None = None,
         selection: tuple[int, ...] = QUOTE_PCRS, include_ima: bool = True) -> dict:
    pcrs = seal.quoted_pcrs(vm) if pcrs is None else pcrs
    msg, sig = tpm.quote(nonce, pcrs, selection)
    ev = Evidence(session_id=sid, ek_public=tpm.ek_public, ek_certificate=tpm.ek_cert_der, ak_public=tpm.ak_public,
                  quote_message=msg, quote_signature=sig, quoted_pcrs={"sha256": {p: pcrs[p] for p in selection}},
                  event_log=seal.raw_log(vm) if log_bytes is None else log_bytes,
                  uefi_variables={n: (VEC / vm / "mok" / n).read_bytes() for n in MOK_NAMES}, runtime=runtime or {},
                  ima_log=(seal.raw_ima(vm) if ima_bytes is None else ima_bytes) if include_ima else None)
    return json.loads(ev.to_json())


def appraise(v, tpm, vm="fc45-generic", **kw) -> dict:
    sid, secret, _ = session(v, tpm)
    return v.appraise(sid, body(tpm, sid, derive_nonce(sid, secret), vm, **kw))["result"]


def by_id(result: dict) -> dict[str, dict]:
    return {c["id"]: c for c in result["checks"]}


def verdict(result: dict) -> str:
    return result["verdicts"]["eac_linux_v2_platform_requirements"]["state"]


# === verifier-6: TPMS_ATTEST.qualifiedSigner = the AK's Qualified Name (TPM 2.0 Part 1) ============================
@pytest.mark.parametrize("vm", GENUINE)
def test_qualified_name_matches_the_genuine_vtpm_quotes(vm):
    """The formula is checked against REAL swtpm quotes before it is enforced: QN(EK) = H(TPM_RH_ENDORSEMENT || Name(EK)),
    QN(AK) = nameAlg || H(QN(EK) || Name(AK))."""
    d = VEC / vm
    ek, ak = s.parse_public((d / "ek.pub").read_bytes()), s.parse_public((d / "ak.pub").read_bytes())
    att = s.parse_attest((d / "quote.msg").read_bytes())
    assert s.ak_qualified_name_under_ek(ek, ak) == att.qualified_signer
    assert att.qualified_signer not in (ak.name, b"\x00\x0b" + bytes(32))         # not the Name, not a placeholder
    # the wrong hierarchy (owner/SRK-style parent) or a missing parent level gives a different value
    wrong_parent = s.qualified_name(s.qualified_name(s.hierarchy_qualified_name(s.TPM_RH_OWNER), ek), ak)
    assert wrong_parent != att.qualified_signer
    assert s.qualified_name(s.hierarchy_qualified_name(s.TPM_RH_ENDORSEMENT), ak) != att.qualified_signer


@pytest.mark.parametrize("vm", GENUINE)
def test_verify_quote_enforces_the_expected_qualified_signer_on_the_genuine_quote(vm):
    d = VEC / vm
    import yaml
    pcrs = {int(k): int(v).to_bytes(32, "big") for k, v in yaml.safe_load((d / "quote.yaml").read_text())["pcrs"]["sha256"].items()}
    ek, ak = s.parse_public((d / "ek.pub").read_bytes()), s.parse_public((d / "ak.pub").read_bytes())
    msg, sig, nonce = (d / "quote.msg").read_bytes(), (d / "quote.sig").read_bytes(), (d / "nonce.bin").read_bytes()
    good = q.verify_quote(msg, sig, ak, nonce, {"sha256": pcrs}, expected_qualified_signer=s.ak_qualified_name_under_ek(ek, ak))
    assert good.ok and good.qualified_signer_matches is True
    bad = q.verify_quote(msg, sig, ak, nonce, {"sha256": pcrs}, expected_qualified_signer=ak.name)
    assert not bad.ok and bad.qualified_signer_matches is False and "qualifiedSigner" in bad.problems[0]


def test_enforcing_verifier_meets_a_sealed_protected_boot_and_rejects_a_foreign_signer(tmp_path):
    log_bytes, ima_bytes, pcrs, cmd = seal.protected_boot()
    rt = seal.protected_runtime(cmd)
    honest = QNTPM(tmp_path / "honest")
    v = verifier_for(honest, tmp_path / "v-enforce", qualified_signer="enforce")
    r = appraise(v, honest, log_bytes=log_bytes, pcrs=pcrs, ima_bytes=ima_bytes, runtime=rt)
    assert verdict(r) == "met_on_virtual_tpm" and r["quote"]["ok"], [(c["id"], c["status"]) for c in r["checks"]]
    assert r["quote"]["qualified_signer"] == {**r["quote"]["qualified_signer"], "matches": True, "enforced": True,
                                              "expected": honest.qualified_name.hex(), "value": honest.qualified_name.hex()}
    # placeholder signer (what the older simulators put there): the quote fails, nothing is trusted, not met
    placeholder = QNTPM(tmp_path / "placeholder", signer=b"\x00\x0b" + bytes(32))
    v2 = verifier_for(placeholder, tmp_path / "v-enforce2", qualified_signer="enforce")
    r = appraise(v2, placeholder, log_bytes=log_bytes, pcrs=pcrs, ima_bytes=ima_bytes, runtime=rt)
    assert verdict(r) == "not_met" and not r["quote"]["ok"] and r["verdicts"]["hardware_trust"] == "untrusted"
    assert any("qualifiedSigner" in p for p in r["quote"]["problems"])
    assert r["quote"]["qualified_signer"]["matches"] is False and r["quote"]["qualified_signer"]["enforced"] is True
    # library default 'report': the comparison is recorded, the verdict is unchanged (harness compatibility)
    v3 = verifier_for(placeholder, tmp_path / "v-report")
    r = appraise(v3, placeholder, log_bytes=log_bytes, pcrs=pcrs, ima_bytes=ima_bytes, runtime=rt)
    assert verdict(r) == "met_on_virtual_tpm" and r["quote"]["qualified_signer"]["matches"] is False
    assert r["quote"]["qualified_signer"]["enforced"] is False


def _vector_runtime(vm: str) -> dict:
    """runtime.txt as lab/guest/capture-vectors.sh writes it: kernel release, /proc/cmdline, lockdown, active LSMs."""
    kernel, cmdline, lockdown, lsm = (VEC / vm / "runtime.txt").read_text().splitlines()[:4]
    level = lockdown.split("[", 1)[1].split("]", 1)[0] if "[" in lockdown else None
    return {"kernel_release": kernel, "proc_cmdline": cmdline, "lockdown": level, "lsm": lsm.split(","),
            "virtualization": "kvm"}


EXPECTED_VERDICT = {"fc45-generic": "not_met", "fc45-uki": "not_met", "tgos-dev-general": "not_met",
                    "tgos-dev-protected": "met_on_virtual_tpm", "tgos-0.1.8-general": "not_met",
                    "tgos-0.1.8-protected": "met_on_virtual_tpm"}


@pytest.mark.parametrize("vm", [v for v in GENUINE if v in EXPECTED_VERDICT and (VEC / v / "runtime.txt").exists()])
def test_genuine_vectors_keep_their_verdicts_with_the_qualified_signer_enforced(tmp_path, vm):
    """Each genuine boot (its log, IMA list, MOK variables, quoted PCRs and runtime) through the enforcing verifier:
    the real TGOS image's protected boot is met_on_virtual_tpm, every other vector not_met; the seal holds and MB-3 is
    reported (UNKNOWN: the honest /proc/cmdline equals the measured one, or nothing is measured to compare with)."""
    tpm = QNTPM(tmp_path / "t")
    v = verifier_for(tpm, tmp_path / "v", qualified_signer="enforce")
    r = appraise(v, tpm, vm, runtime=_vector_runtime(vm))
    assert r["quote"]["ok"] and r["quote"]["qualified_signer"]["matches"] is True
    assert r["boot"]["boot_seal"]["state"] == "ok"
    assert verdict(r) == EXPECTED_VERDICT[vm], r["verdicts"]
    mb3 = by_id(r)["MB-3"]
    assert mb3["status"] == "unknown"
    assert ("measures no kernel command line" if r["boot"]["measured_kernel_cmdline"] is None
            else "equals the measured kernel_cmdline") in mb3["detail"]


def test_tgos_verifier_cli_enforces_the_qualified_signer_by_default(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(service, "serve", lambda v, host, port: seen.append(v))
    assert cli.main(["verifier", "--state", str(tmp_path / "st")]) == 0
    assert seen[0].qualified_signer == "enforce" and seen[0].max_connections == 16
    assert cli.main(["verifier", "--state", str(tmp_path / "st"), "--qualified-signer-check", "report",
                     "--max-connections", "4"]) == 0
    assert seen[1].qualified_signer == "report" and seen[1].max_connections == 4


# === verifier-5 residual: MB-3 never silently absent; attester-reported platform fields are labelled ===============
def test_mb3_is_never_silently_absent(tmp_path):
    tpm = QNTPM(tmp_path / "t")
    v = verifier_for(tpm, tmp_path / "v", qualified_signer="enforce")
    measured = seal.tcg.parse(seal.raw_log("fc45-generic"))
    body_line = next(e for e in measured.by_pcr(8) if e.data.startswith(b"kernel_cmdline: ")).data
    proc = "BOOT_IMAGE=" + body_line.rstrip(b"\x00").decode()[len("kernel_cmdline: "):]
    cases = {
        "no /proc/cmdline": (dict(runtime={}), "unknown", "reported no usable /proc/cmdline"),
        "not text": (dict(runtime={"proc_cmdline": 7}), "unknown", "reported no usable /proc/cmdline"),
        "same": (dict(runtime={"proc_cmdline": proc}), "unknown", "equals the measured kernel_cmdline"),
        "kexec": (dict(runtime={"proc_cmdline": proc + " lockdown=none"}), "fail", "differs from the measured"),
        "log rejected": (dict(log_bytes=b"\x00" * 64, runtime={"proc_cmdline": proc}), "unknown", "No measured boot data"),
    }
    for name, (kw, status, text) in cases.items():
        r = appraise(v, tpm, **kw)
        mb3 = by_id(r).get("MB-3")
        assert mb3 is not None, name
        assert (mb3["status"], mb3["basis"]) == (status, "runtime") and text in mb3["detail"], (name, mb3)
    r = appraise(v, tpm, "fc45-uki", runtime={"proc_cmdline": "BOOT_IMAGE=x console=tty0"})
    assert by_id(r)["MB-3"]["status"] == "unknown" and "measures no kernel command line" in by_id(r)["MB-3"]["detail"]
    # genuine verdicts unchanged (the general GRUB boot and the shim->UKI boot are both not met)
    assert verdict(appraise(v, tpm)) == "not_met" and verdict(r) == "not_met"


def test_platform_fields_from_the_attester_are_labelled_in_the_signed_result(tmp_path):
    tpm = QNTPM(tmp_path / "t")
    v = verifier_for(tpm, tmp_path / "v", qualified_signer="enforce")
    sid, secret, _ = session(v, tpm)
    signed = v.appraise(sid, body(tpm, sid, derive_nonce(sid, secret),
                                  runtime={"virtualization": "none", "kernel_release": "6.0-forged", "os_id": "tgos"}))
    plat = signed["result"]["platform"]
    assert service.verify_result_signature(signed, v.public_key_b64)            # the labels are inside the signature
    assert plat["virtualization"] == "none" and plat["kernel"] == "6.0-forged"  # reported as given ...
    assert {k: plat["basis"][k] for k in ("virtualization", "kernel", "os")} == dict.fromkeys(
        ("virtualization", "kernel", "os"), "attester-reported")                # ... and labelled as such
    assert plat["basis"]["tpm_trust"] == "tpm" and set(plat["attester_reported"]) == {"virtualization", "kernel", "os"}
    assert "ATTESTER-REPORTED" in plat["note"]


# === verifier-10: a session cannot be burnt by whoever knows its id; bounded concurrency ============================
@pytest.fixture
def http(tmp_path):
    tpm = QNTPM(tmp_path / "t")
    v = verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.make_handler(v))     # the reviewers' setup (v10, exp5)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield tpm, v, f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def _post(url: str, payload) -> tuple[int, dict]:
    data = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
    req = urllib.request.Request(url, data=data, method="POST", headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())



def test_a_session_cannot_be_burnt_by_a_party_that_only_knows_its_id(http, tmp_path):
    tpm, v, url = http
    sid, secret, _ = session(v, tpm)
    good = body(tpm, sid, derive_nonce(sid, secret))
    other = QNTPM(tmp_path / "other")
    attempts = {
        "garbage": b'{"x": 1}',
        "wrong format": dict(good, format="tgos-evidence/0"),
        "missing quote": {k: x for k, x in good.items() if k != "quote"},
        "other session id": dict(good, session_id="0" * 32),
        "other AK": dict(good, ak_public=_b64(other.ak_public)),
        "guessed nonce": body(tpm, sid, bytes(32)),
        "signed by another key": dict(good, quote=json.loads(json.dumps(good["quote"]))),
    }
    msg, sig = tpm.quote(derive_nonce(sid, secret), seal.quoted_pcrs("fc45-generic"), key=other.ak)
    attempts["signed by another key"]["quote"].update(message=_b64(msg), signature=_b64(sig))
    for name, payload in attempts.items():
        code, doc = _post(f"{url}/v1/sessions/{sid}/evidence", payload)
        assert code == 400 and "session left open" in doc["error"], (name, code, doc)
    code, doc = _post(f"{url}/v1/sessions/{sid}/evidence", good)            # the genuine attester is unaffected
    assert code == 200 and doc["result"]["session_id"] == sid and doc["result"]["quote"]["ok"]
    code, doc = _post(f"{url}/v1/sessions/{sid}/evidence", good)            # ... and the session is single-use
    assert code == 400 and "already used" in doc["error"]
    refused = [json.loads(x) for x in (v.state / "audit.jsonl").read_text().splitlines()]
    assert sum(e["event"] == "refused" and "session left open" in e["reason"] for e in refused) == len(attempts)


def test_old_agent_evidence_still_gets_a_signed_result(tmp_path):
    """Wire compatibility: evidence as pre-seal agents sent it (no PCR 10 in the quote, no IMA list, no challenge) is
    still appraised - a signed not_met, never a crash or a refusal."""
    tpm = QNTPM(tmp_path / "t")
    v = verifier_for(tpm, tmp_path / "v", qualified_signer="enforce")
    sid, secret, _ = session(v, tpm)
    r = v.appraise(sid, body(tpm, sid, derive_nonce(sid, secret), selection=seal.LEGACY_QUOTE_PCRS, include_ima=False))
    assert r["result"]["quote"]["ok"] and verdict(r["result"]) == "not_met"
    assert r["result"]["boot"]["boot_seal"]["state"] == "no-ima-evidence"


def _connect(port: int) -> socket.socket:
    return socket.create_connection(("127.0.0.1", port), timeout=10)


def _stall(port: int) -> socket.socket:
    sock = _connect(port)
    sock.sendall(b"POST /v1/sessions HTTP/1.1\r\nHost: x\r\nContent-Length: 100000\r\n\r\n{")
    return sock


def _status_of(port: int, request: bytes = b"GET /healthz HTTP/1.0\r\n\r\n") -> int:
    sock = _connect(port)
    try:
        if request:
            sock.sendall(request)
        data = b""
        while b"\r\n" not in data:
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
        return int(data.split(b" ", 2)[1])
    finally:
        sock.close()


def _reply_status(sock: socket.socket) -> int:
    """The status code of the answer already sent on SOCK (the socket's own timeout applies), or 0 if none came."""
    data = b""
    while b"\r\n" not in data:
        chunk = sock.recv(4096)
        if not chunk:
            break
        data += chunk
    parts = data.split(b" ", 2)
    return int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0


def _wait(cond, timeout: float = 10.0) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.05)
    return cond()


def _server(handler, server_cls=ThreadingHTTPServer, **kw):
    httpd = server_cls(("127.0.0.1", 0), handler, **kw)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, httpd.server_address[1]


def test_concurrency_cap_answers_503_and_bounds_threads(tmp_path):
    v = service.Verifier(ekcert.TrustStore(), WK, tmp_path / "state", max_connections=2)
    httpd, port = _server(service.make_handler(v))      # plain ThreadingHTTPServer: the cap lives in the handler
    held, extra = [], []
    try:
        held = [_stall(port) for _ in range(2)]
        assert _wait(lambda: v.http_slots._value == 0)
        assert _status_of(port) == 503                   # immediately, not after the stalled clients time out
        before = threading.active_count()
        extra = [_stall(port) for _ in range(20)]
        assert _wait(lambda: threading.active_count() <= before + 2, timeout=8), threading.active_count() - before
        # Every stalled extra has had its 503 before the held clients go: an extra whose handler had not yet looked for a
        # slot could otherwise take one of the freed slots, and the check for 200 below could meet a 503 (a race, seen as
        # a rare failure under load, not reproduced: E-156).
        assert [_reply_status(sock) for sock in extra] == [503] * len(extra)
        for sock in held + extra:
            sock.close()
        assert _wait(lambda: v.http_slots._value == 2)    # slots come back when clients go away
        assert _wait(lambda: _status_of(port) == 200)
        assert any(json.loads(x)["event"] == "busy" for x in (v.state / "audit.jsonl").read_text().splitlines())
    finally:
        for sock in held + extra:
            sock.close()
        httpd.shutdown()
        httpd.server_close()


def test_request_deadline_disconnects_a_trickling_client(tmp_path):
    v = service.Verifier(ekcert.TrustStore(), WK, tmp_path / "state", max_connections=2)
    handler = service.make_handler(v)
    handler.request_deadline = 1.0                       # production: REQUEST_DEADLINE (120 s)
    httpd, port = _server(handler)
    sock = _connect(port)
    try:
        sock.sendall(b"POST /v1/sessions HTTP/1.1\r\nHost: x\r\nContent-Length: 64\r\n\r\n")
        t0, closed = time.monotonic(), None
        while time.monotonic() - t0 < 6 and closed is None:   # one byte every 0.25 s: never a per-operation timeout
            try:
                sock.sendall(b" ")
                if select.select([sock], [], [], 0.25)[0] and not sock.recv(100):
                    closed = time.monotonic() - t0
            except OSError:
                closed = time.monotonic() - t0
        assert closed is not None and closed < 4, closed
        assert _wait(lambda: v.http_slots._value == 2)
    finally:
        sock.close()
        httpd.shutdown()
        httpd.server_close()


def test_bounded_server_refuses_beyond_its_thread_cap(tmp_path):
    v = service.Verifier(ekcert.TrustStore(), WK, tmp_path / "state", max_connections=8)
    httpd, port = _server(service.make_handler(v), service.VerifierHTTPServer, max_threads=3)
    held = []
    try:
        held = [_stall(port) for _ in range(3)]
        assert _wait(lambda: v.http_slots._value == 5)
        assert _status_of(port, request=b"") == 503        # answered by the accept loop, no new thread
        for sock in held:
            sock.close()
        assert _wait(lambda: v.http_slots._value == 8)
        assert _wait(lambda: _status_of(port) == 200)
    finally:
        for sock in held:
            sock.close()
        httpd.shutdown()
        httpd.server_close()


# === verifier-4 / agent-7: an unpinned agent never treats a result as authoritative ================================
def wire_agent(monkeypatch, tmp_path: Path, tpm: QNTPM, log_bytes: bytes, pcrs: dict[int, bytes], ima_bytes: bytes,
               runtime: dict | None = None, conf: str = "") -> Path:
    """The real agent (tgos.agent.agent.attest via the CLI) with its tpm2-tools steps answered by `tpm`."""
    monkeypatch.setattr(agent, "STATE", tmp_path / "agent-state")
    (tmp_path / "attestation.conf").write_text(conf)
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "attestation.conf")
    monkeypatch.setattr(agent, "prepare_keys", lambda w, home=None: (tpm.ek_public, tpm.ek_cert_der, tpm.ak_public))
    monkeypatch.setattr(agent, "read_ek_chain", lambda w: [])
    monkeypatch.setattr(agent, "activate", lambda w, c: tpm.activate_credential(c))
    monkeypatch.setattr(agent, "prove_key", lambda w, challenges: [keyproof_support.answer(tpm, c) for c in challenges])
    monkeypatch.setattr(agent, "quote", lambda w, n: tpm.quote(n, pcrs) + ({"sha256": dict(pcrs)},))
    monkeypatch.setattr(agent, "read_ima_log", lambda *a, **k: ima_bytes)
    (tmp_path / "eventlog.bin").write_bytes(log_bytes)
    monkeypatch.setattr(collectors, "EVENTLOG", str(tmp_path / "eventlog.bin"))
    mok = tmp_path / "mok"
    mok.mkdir(exist_ok=True)
    for n in MOK_NAMES:
        shutil.copy(VEC / "fc45-generic" / "mok" / n, mok / n)
    monkeypatch.setattr(collectors, "MOK_DIR", str(mok))
    monkeypatch.setattr(collectors, "collect_runtime", lambda root="/": RuntimeState(**(runtime or {})))
    return tmp_path / "agent-state" / "attestation" / "latest.json"


@pytest.fixture
def live(tmp_path):
    tpm = QNTPM(tmp_path / "t")
    v = verifier_for(tpm, tmp_path / "state", qualified_signer="enforce", key_proof="enforce")
    httpd, port = _server(service.make_handler(v), service.VerifierHTTPServer, max_threads=40)
    yield tpm, v, f"http://127.0.0.1:{port}"
    httpd.shutdown()
    httpd.server_close()


def test_unpinned_attest_is_never_authoritative(live, tmp_path, monkeypatch, capsys):
    tpm, v, url = live
    log_bytes, ima_bytes, pcrs, cmd = seal.protected_boot()
    latest = wire_agent(monkeypatch, tmp_path, tpm, log_bytes, pcrs, ima_bytes, seal.protected_runtime(cmd))
    assert cli.main(["attest", "--verifier", url]) == 5                       # not 3, although the verdict is met...
    out = capsys.readouterr().out
    assert "UNAUTHENTICATED RESULT" in out and "MET_ON_VIRTUAL_TPM" in out    # ...on a virtual TPM: shown, not trusted
    saved = json.loads(latest.read_text())
    assert saved["authenticated"] is False and saved["agent_check"] == "unauthenticated"
    assert saved["boot_id"] == agent.current_boot_id() and saved["verifier_url"] == url
    assert cli.main(["attest", "--verifier", url, "--json"]) == 5
    assert "UNAUTHENTICATED RESULT" in capsys.readouterr().err
    # pinned: the verdict's own exit code, authenticated=true
    assert cli.main(["attest", "--verifier", url, "--verifier-key", v.public_key_b64]) == 3
    saved = json.loads(latest.read_text())
    assert saved["authenticated"] is True and saved["agent_check"] == "authenticated"
    assert "UNAUTHENTICATED" not in capsys.readouterr().out
    # VERIFIER_PUBLIC_KEY in attestation.conf pins it the same way
    (tmp_path / "attestation.conf").write_text(f"VERIFIER_PUBLIC_KEY={v.public_key_b64}\n")
    assert cli.main(["attest", "--verifier", url]) == 3


def test_status_shows_authentication_and_the_boot_of_the_saved_result(live, tmp_path, monkeypatch, capsys):
    tpm, v, url = live
    latest = wire_agent(monkeypatch, tmp_path, tpm, seal.raw_log("fc45-generic"), seal.quoted_pcrs("fc45-generic"),
                        seal.raw_ima("fc45-generic"))
    assert cli.main(["attest", "--verifier", url]) == 5 and latest.exists()
    capsys.readouterr()
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(collectors, "collect_local_measured_boot",
                        lambda *a, **k: types.SimpleNamespace(measured=None, context=EvalContext(mode="local", log_bound=False)))
    monkeypatch.setattr(agent, "current_boot_id", lambda: "boot-now")
    saved = json.loads(latest.read_text())
    saved["boot_id"] = "boot-now"
    latest.write_text(json.dumps(saved))
    cli.main(["status"])
    line = next(x for x in capsys.readouterr().out.splitlines() if x.startswith("Last remote attestation"))
    assert "recorded during this boot" in line and "UNAUTHENTICATED (no VERIFIER_PUBLIC_KEY pinned)" in line
    monkeypatch.setattr(agent, "current_boot_id", lambda: "boot-later")
    cli.main(["status", "--json"])
    doc = json.loads(capsys.readouterr().out)
    chk = doc["last_attestation_check"]
    assert chk["same_boot"] is False and chk["authenticated"] is None and "FROM AN EARLIER BOOT" in chk["boot"]
    (tmp_path / "attestation.conf").write_text(f"VERIFIER_PUBLIC_KEY={v.public_key_b64}\n")
    cli.main(["status", "--json"])
    assert json.loads(capsys.readouterr().out)["last_attestation_check"]["authenticated"] is True
    (tmp_path / "attestation.conf").write_text(f"VERIFIER_PUBLIC_KEY={_b64(bytes(32))}\n")
    cli.main(["status"])
    assert "SIGNATURE DOES NOT VERIFY" in capsys.readouterr().out


def test_plain_http_to_a_non_loopback_verifier_is_refused_unless_allowed(tmp_path, monkeypatch, capsys):
    touched = []

    def tpm_step(w, home=None):
        touched.append(w)
        raise RuntimeError("TPM touched")
    monkeypatch.setattr(agent, "prepare_keys", tpm_step)
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    conf = tmp_path / "attestation.conf"
    conf.write_text("")
    monkeypatch.setattr(agent, "CONFIG", conf)
    for url in ("http://10.0.2.2:8080", "http://verifier.example", "http://127.0.0.1.nip.io:8080", "ftp://10.0.2.2/x",
                "file:///etc/passwd"):
        with pytest.raises(agent.AgentError, match="http"):
            agent.attest(url)
    assert touched == []                                   # refused before any TPM work or network traffic
    assert cli.main(["attest", "--verifier", "http://10.0.2.2:8080"]) == 2
    assert "--allow-insecure-http" in capsys.readouterr().err
    for url in ("http://127.0.0.1:9", "http://[::1]:9", "https://verifier.example"):
        with pytest.raises(RuntimeError, match="TPM touched"):
            agent.attest(url)
    with pytest.raises(agent.AgentError, match="127.0.0.1"):   # a name, not an address: refused (audit L-1, D-070)
        agent.attest("http://localhost:9")                    # before the TPM step, which raises RuntimeError
    with pytest.raises(RuntimeError, match="TPM touched"):
        agent.attest("http://localhost:9", allow_insecure_http=True)
    with pytest.raises(RuntimeError, match="TPM touched"):
        agent.attest("http://10.0.2.2:8080", allow_insecure_http=True)
    conf.write_text("ALLOW_INSECURE_HTTP=yes\n")
    with pytest.raises(RuntimeError, match="TPM touched"):
        agent.attest("http://10.0.2.2:8080")
    with pytest.raises(agent.AgentError, match="http"):    # an explicit False wins over the file
        agent.attest("http://10.0.2.2:8080", allow_insecure_http=False)


def test_a_malformed_self_signed_answer_is_refused_not_printed(tmp_path, monkeypatch, capsys):
    """Whoever answers for an unpinned verifier can sign anything; a result without checks/platform must be refused
    before it is saved or printed (round 2 crashed in the CLI with a KeyError traceback)."""
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    monkeypatch.setattr(agent, "prepare_keys", lambda w, home=None: (b"ek", None, b"ak"))
    monkeypatch.setattr(agent, "read_ek_chain", lambda w: [])
    monkeypatch.setattr(agent, "activate", lambda w, c: b"s" * 32)
    monkeypatch.setattr(agent, "quote", lambda w, n: (b"m", b"s", {"sha256": {}}))
    monkeypatch.setattr(agent, "read_ima_log", lambda *a, **k: None)
    monkeypatch.setattr(collectors, "EVENTLOG", str(VEC / "fc45-generic" / "eventlog.bin"))
    monkeypatch.setattr(collectors, "MOK_DIR", str(tmp_path / "nomok"))
    monkeypatch.setattr(collectors, "collect_runtime", lambda root="/": RuntimeState())
    key = Ed25519PrivateKey.generate()
    result = {"session_id": "s1", "verdicts": {"eac_linux_v2_platform_requirements": {"state": "met"}}}
    signed = {"result": result, "signature": _b64(key.sign(service.canonical(result))),
              "verifier_public_key": _b64(key.public_key().public_bytes(serialization.Encoding.Raw,
                                                                        serialization.PublicFormat.Raw))}
    replies = iter([{"session_id": "s1", "credential": "AAAA"}, signed])
    monkeypatch.setattr(agent, "_post", lambda url, payload, timeout=60, check_listener=True: next(replies))
    assert cli.main(["attest", "--verifier", "http://127.0.0.1:9"]) == 2
    assert "malformed" in capsys.readouterr().err
    assert not (tmp_path / "state" / "attestation" / "latest.json").exists()


def test_a_malformed_pinned_key_is_refused_before_any_tpm_work(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "prepare_keys", lambda w, home=None: pytest.fail("TPM touched"))
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    for key in ("not base64!", _b64(b"short"), _b64(bytes(33))):
        with pytest.raises(agent.AgentError, match="Ed25519"):
            agent.attest("http://127.0.0.1:9", pinned_key=key)


def test_verifier_redirects_are_not_followed():
    hits = []

    class Redirect(BaseHTTPRequestHandler):
        def do_POST(self):  # noqa: N802
            self.rfile.read(int(self.headers.get("Content-Length", "0")))
            self.send_response(302)
            self.send_header("Location", f"http://127.0.0.1:{self.server.server_address[1]}/elsewhere")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):  # noqa: N802
            hits.append(self.path)
            data = json.dumps({"session_id": "x", "credential": "AAAA"}).encode()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *a):
            pass

    httpd, port = _server(Redirect, HTTPServer)
    try:
        with pytest.raises(agent.AgentError, match="302"):
            agent._post(f"http://127.0.0.1:{port}/v1/sessions", {"x": 1}, timeout=10)
        assert hits == []
    finally:
        httpd.shutdown()
        httpd.server_close()


# === dashboard: Signature PASS and use of a result only with a pinned key =========================================
def test_dashboard_never_uses_an_unpinned_result():
    st = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())
    key = st["last_attestation"]["verifier_public_key"]

    def view(cfg: AttestationConfig):
        m = build_model(Inputs(status=st, status_source="helper", attestation=st["last_attestation"], config=cfg,
                               games={"schema": "tgos-games/1", "profiles": {"p": {"checks": ["TPM-1"]}},
                                      "games": [{"id": "g", "title": "G", "profile": "p"}]}, now=1796300000.0))
        return m.attestation, m.games.items[0]

    a, g = view(AttestationConfig(verifier_url="https://verifier.example"))  # a verifier is configured, its key is not pinned
    assert not a.usable and a.signature == "unauthenticated" and a.signature_status == "warn"
    assert a.status == "warn" and "UNAUTHENTICATED" in a.headline and a.checks == [] and a.state == ""
    assert g.attested is None and not a.not_set_up
    a, g = view(AttestationConfig())                                         # no verifier at all: calm words, still never used (D-258)
    assert a.not_set_up and not a.usable and not a.current and a.signature == "unauthenticated" and a.signature_status == "warn"
    assert a.status == "n/a" and a.checks == [] and a.state == "" and g.attested is None
    a, _ = view(AttestationConfig(verifier_public_key=_b64(bytes(32))))      # another key pinned
    assert not a.usable and a.signature == "wrong-key" and a.signature_status == "fail"
    a, g = view(AttestationConfig(verifier_public_key=key))                  # the verifier's key pinned
    assert a.usable and a.signature == "valid" and a.signature_status == "pass"
    assert "(attester-reported)" in a.platform_text
    # round 4 (PROTO-2): this genuine 0.1.0 result carries no expires_at, so it is never current and feeds no game
    assert a.lifetime == "invalid" and not a.current and g.attested is None
    # the same result with a signed lifetime, re-signed by a throwaway TEST key that is then pinned: current, used
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    test_key = Ed25519PrivateKey.generate()
    signed = json.loads(json.dumps(st["last_attestation"]))
    signed["result"].update(issued_at=1796300000 - 60, expires_at=1796300000 - 60 + service.RESULT_TTL)
    signed["signature"] = _b64(test_key.sign(service.canonical(signed["result"])))
    signed["verifier_public_key"] = _b64(test_key.public_key().public_bytes(serialization.Encoding.Raw,
                                                                           serialization.PublicFormat.Raw))
    st["last_attestation"] = signed
    a, g = view(AttestationConfig(verifier_public_key=signed["verifier_public_key"]))
    assert a.usable and a.current and a.lifetime == "valid" and g.attested is not None


def test_dashboard_offers_attestation_only_with_a_pinned_key_and_an_allowed_transport():
    st = json.loads((FIX / "status-dash-fc45-default-noattest.json").read_text())

    def attest_action(conf: str):
        m = build_model(Inputs(status=st, status_source="helper", config=parse_attestation_conf(conf), now=1.0,
                               tgos_command="/usr/bin/tgos"))
        return next(x for x in m.actions if x.id == "attest")

    key = _b64(bytes(range(32)))
    assert "VERIFIER_PUBLIC_KEY" in attest_action("VERIFIER_URL=https://v.example\n").reason
    assert not attest_action("VERIFIER_URL=https://v.example\n").enabled
    lab = attest_action(f"VERIFIER_URL=http://10.0.2.2:8080\nVERIFIER_PUBLIC_KEY={key}\n")
    assert not lab.enabled and "plain http://" in lab.reason
    assert attest_action(f"VERIFIER_URL=http://10.0.2.2:8080\nVERIFIER_PUBLIC_KEY={key}\nALLOW_INSECURE_HTTP=yes\n").enabled
    assert attest_action(f"VERIFIER_URL=https://v.example\nVERIFIER_PUBLIC_KEY={key}\n").enabled
    assert attest_action(f"VERIFIER_URL=http://127.0.0.1:8080\nVERIFIER_PUBLIC_KEY={key}\n").enabled


# === verifier-9 residual: verify-result checks the challenge and the identity ======================================
def test_verify_result_checks_challenge_ak_name_and_ek_pseudonym(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    tpm = QNTPM(tmp_path / "t")
    v = verifier_for(tpm, tmp_path / "v", qualified_signer="enforce")
    challenge = os.urandom(16)
    sid, secret, _ = session(v, tpm, challenge=_b64(challenge))
    signed = v.appraise(sid, body(tpm, sid, derive_nonce(sid, secret, challenge)))
    f = tmp_path / "result.json"
    f.write_text(json.dumps(signed))
    subject = signed["result"]["subject"]
    pin = ["--public-key", v.public_key_b64]
    ok = ["--challenge", challenge.hex(), "--expect-ak-name", subject["ak_name"].upper(),
          "--expect-ek-pseudonym", subject["ek_pseudonym"]]
    assert cli.main(["verify-result", str(f)] + pin + ok) == 0
    assert "challenge, AK name, EK pseudonym as expected" in capsys.readouterr().out
    for flag, wrong in (("--challenge", os.urandom(16).hex()), ("--expect-ak-name", "000b" + "00" * 32),
                        ("--expect-ek-pseudonym", "00" * 16)):
        args = list(ok)
        args[args.index(flag) + 1] = wrong
        assert cli.main(["verify-result", str(f)] + pin + args) == 1, flag
        assert "but" in capsys.readouterr().out
    assert cli.main(["verify-result", str(f)] + ok) == 5                       # nothing pinned: unauthenticated
    assert cli.main(["verify-result", str(f), "--challenge", "zz"] + pin) == 2  # unusable input


# === evidence format errors are refusals that name the field (checked before the session is consumed) =============
def test_evidence_format_errors_name_the_field():
    good = Evidence(session_id="s", ek_public=b"e", ak_public=b"a", quote_message=b"m", quote_signature=b"q",
                    event_log=b"l", quoted_pcrs={"sha256": {0: bytes(32)}})
    base = json.loads(good.to_json())
    assert Evidence.from_json(json.dumps(base)).quote_message == b"m"
    for mutate, field_name in ((lambda d: d.pop("quote"), "quote"), (lambda d: d.update(quote=[]), "quote"),
                               (lambda d: d["quote"].update(message=5), "message"),
                               (lambda d: d["quote"].update(signature="%%%"), "signature"),
                               (lambda d: d.update(session_id=7), "session_id"),
                               (lambda d: d.update(runtime=[]), "runtime"),
                               (lambda d: d["quote"]["pcrs"].update(sha256={"0": "xyz"}), "pcrs"),
                               (lambda d: d.update(uefi_variables={"MokListRT": 1}), "MokListRT")):
        doc = json.loads(json.dumps(base))
        mutate(doc)
        with pytest.raises(ValueError, match=field_name):
            Evidence.from_json(json.dumps(doc))
