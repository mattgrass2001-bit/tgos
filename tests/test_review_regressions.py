"""Tester's regression tests for review findings whose fixes had no unit test (tpm-3, verifier-3/6/7/8/9/10/11/13/14,
agent-2/3/5/6/7/8/9/10). Each test replays the reviewer's attack (on the genuine fc45 vectors where the finding involves
evidence), asserts it now fails closed, and keeps a genuine/honest control that still evaluates as before.

The other findings (eventlog-1/2, policy-1..10, verifier-1/2/5/12, agent-1/4) are covered by test_ima_seal.py,
test_boot_path.py, test_cmdline_semantics.py, test_policy.py and tests/system/test_suite_regressions.py.
Simulated parts: TPM key handling/signing (SimTPM) and tpm2-tools invocations for agent code paths; every verifier,
agent-logic and CLI code path is the real one.
"""
from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import json
import os
import struct
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec, padding, rsa
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms
from cryptography.x509.oid import NameOID

try:
    from cryptography.hazmat.decrepit.ciphers.modes import CFB
except ImportError:  # pragma: no cover - older cryptography
    from cryptography.hazmat.primitives.ciphers.modes import CFB

from tgos import cli
from tgos.agent import agent
from tgos.eventlog import tcg
from tgos.evidence import QUOTE_PCRS, Evidence, derive_nonce
from tgos.policy.wellknown import WellKnownKeys
from tgos.status import collectors
from tgos.tpm import credential as cred
from tgos.tpm import ekcert
from tgos.tpm import quote as q
from tgos.tpm import structures as s
from tgos.verifier import service

VEC = Path(__file__).parent / "vectors"
GEN = VEC / "fc45-generic"
WK = WellKnownKeys.load()
MOK_NAMES = ("MokListRT", "MokListXRT", "MokListTrustedRT")


def quoted_pcrs(vm_dir: Path = GEN) -> dict[int, bytes]:
    vals = yaml.safe_load((vm_dir / "quote.yaml").read_text())["pcrs"]["sha256"]
    return {int(k): int(v).to_bytes(32, "big") for k, v in vals.items()}


def genuine_quote(vm_dir: Path = GEN):
    return ((vm_dir / "quote.msg").read_bytes(), (vm_dir / "quote.sig").read_bytes(),
            s.parse_public((vm_dir / "ak.pub").read_bytes()), (vm_dir / "nonce.bin").read_bytes())


# === tpm-3: oversized attester PCR values cannot shift bytes into a replayed PCR ===================================
def test_tpm3_pcr_length_smuggling_on_the_genuine_quote_fails_closed():
    msg, sig, ak, nonce = genuine_quote()
    real = quoted_pcrs()
    assert q.verify_quote(msg, sig, ak, nonce, {"sha256": real}).ok          # control: the genuine vTPM quote

    # The reviewer's attack: an event log with every PCR 14 event stripped replays PCR 14 = 0; the attacker reports
    # PCR 13 = real13||real14 and PCR 15 = '' so the concatenation the TPM signed is unchanged (genuine PCR 15 is 0).
    assert real[15] == bytes(32)
    forged = dict(real)
    forged[14] = bytes(32)
    forged[13] = real[13] + real[14]
    forged[15] = b""
    assert b"".join(forged[p] for p in QUOTE_PCRS) == b"".join(real[p] for p in QUOTE_PCRS)  # the smuggling works
    res = q.verify_quote(msg, sig, ak, nonce, {"sha256": forged})
    assert not res.ok and not res.pcr_digest_matches
    assert any("length 64, expected 32" in p for p in res.problems)


# === verifier-6: no SHA-1 AKs/quotes, bounded TPMS_ATTEST fields ==================================================
def _tpm2b(b: bytes) -> bytes:
    return struct.pack(">H", len(b)) + b


EK_POLICY = bytes.fromhex("837197674484B3F81A90CC8D46A5D724FD52D76E06520B64F2A1DA1B331469AA")


def _public_area(key: rsa.RSAPrivateKey, ek: bool, scheme_hash: int = s.ALG_SHA256) -> bytes:
    n = key.public_key().public_numbers().n.to_bytes(256, "big")
    if ek:
        attrs = (s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_SENSITIVE_DATA_ORIGIN | s.OA_ADMIN_WITH_POLICY |
                 s.OA_RESTRICTED | s.OA_DECRYPT)
        body = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, attrs) + _tpm2b(EK_POLICY) +
                struct.pack(">HHH", s.ALG_AES, 128, s.ALG_CFB) + struct.pack(">H", s.ALG_NULL) +
                struct.pack(">HI", 2048, 0) + _tpm2b(n))
    else:
        attrs = (s.OA_FIXED_TPM | s.OA_FIXED_PARENT | s.OA_SENSITIVE_DATA_ORIGIN | s.OA_USER_WITH_AUTH |
                 s.OA_RESTRICTED | s.OA_SIGN_ENCRYPT)
        body = (struct.pack(">HHI", s.ALG_RSA, s.ALG_SHA256, attrs) + _tpm2b(b"") + struct.pack(">H", s.ALG_NULL) +
                struct.pack(">HH", s.ALG_RSASSA, scheme_hash) + struct.pack(">HI", 2048, 0) + _tpm2b(n))
    return _tpm2b(body)


def _attest(nonce: bytes, pcrs: dict[int, bytes], signer: bytes = b"\x00\x0b" + bytes(32), digest_alg=hashlib.sha256):
    digest = digest_alg(b"".join(pcrs[p] for p in QUOTE_PCRS)).digest()
    return (struct.pack(">IH", s.TPM_GENERATED_VALUE, s.TPM_ST_ATTEST_QUOTE) + _tpm2b(signer) + _tpm2b(nonce) +
            struct.pack(">QIIB", 1, 1, 0, 1) + struct.pack(">Q", 1) +
            s.marshal_pcr_selection_list([s.PCRSelection(s.ALG_SHA256, QUOTE_PCRS)]) + _tpm2b(digest))


def _pkcs1_sha1(key: rsa.RSAPrivateKey, msg: bytes) -> bytes:
    """Textbook RSASSA-PKCS1-v1_5/SHA-1 (what a TPM produces for an RSASSA-SHA1 AK), independent of host policy."""
    pn = key.private_numbers()
    k = (pn.public_numbers.n.bit_length() + 7) // 8
    t = bytes.fromhex("3021300906052b0e03021a05000414") + hashlib.sha1(msg).digest()
    em = b"\x00\x01" + b"\xff" * (k - len(t) - 3) + b"\x00" + t
    return pow(int.from_bytes(em, "big"), pn.d, pn.public_numbers.n).to_bytes(k, "big")


def test_verifier6_sha1_attestation_keys_and_quotes_are_refused():
    key = rsa.generate_private_key(65537, 2048)
    sha1_ak = s.parse_public(_public_area(key, ek=False, scheme_hash=s.ALG_SHA1))
    assert "AK signing scheme uses a hash weaker than SHA-256" in s.check_attestation_key(sha1_ak)
    nonce, pcrs = bytes(32), quoted_pcrs()
    att = _attest(nonce, pcrs, digest_alg=hashlib.sha1)
    sha1_sig = struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA1) + _tpm2b(_pkcs1_sha1(key, att))
    assert not q.verify_quote(att, sha1_sig, sha1_ak, nonce, {"sha256": pcrs}).ok
    # an AK without a fixed scheme cannot be used to sign SHA-1 quotes either
    sha256_ak = s.parse_public(_public_area(key, ek=False))
    res = q.verify_quote(att, sha1_sig, sha256_ak, nonce, {"sha256": pcrs})
    assert not res.ok and not res.signature_valid
    # control: the same key and PCRs with RSASSA-SHA256 verify
    att2 = _attest(nonce, pcrs)
    sig2 = struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + _tpm2b(key.sign(att2, padding.PKCS1v15(), hashes.SHA256()))
    assert q.verify_quote(att2, sig2, sha256_ak, nonce, {"sha256": pcrs}).ok


def test_verifier6_oversized_qualified_signer_is_rejected():
    pcrs = quoted_pcrs()
    with pytest.raises(s.TPMParseError, match="larger than the TPM allows"):
        s.parse_attest(_attest(bytes(32), pcrs, signer=b"\xaa" * 700))   # room for SHA-1 collision blocks
    s.parse_attest(_attest(bytes(32), pcrs, signer=b"\x00\x0b" + bytes(64)))  # 66 bytes: the TPMU_NAME maximum
    msg, _sig, _ak, _nonce = genuine_quote()
    assert len(s.parse_attest(msg).qualified_signer) <= 66                    # the genuine quote is within bounds


# === verifier-3/9/10/11/13: verifier service ========================================================================
class SimTPM:
    """EK/AK keys with an EK certificate under a test anchor; ActivateCredential and Quote over given PCRs."""

    def __init__(self, workdir: Path, cert_for: rsa.RSAPrivateKey | None = None):
        self.ek = rsa.generate_private_key(65537, 2048)
        self.ak = rsa.generate_private_key(65537, 2048)
        self.ek_public, self.ak_public = _public_area(self.ek, True), _public_area(self.ak, False)
        self.ak_area = s.parse_public(self.ak_public)
        ca_key = rsa.generate_private_key(65537, 2048)
        now = dt.datetime.now(dt.timezone.utc)
        name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "tgos prover EK CA")])
        ca = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(ca_key.public_key())
              .serial_number(1).not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=30))
              .add_extension(x509.BasicConstraints(ca=True, path_length=None), critical=True).sign(ca_key, hashes.SHA256()))
        workdir.mkdir(parents=True, exist_ok=True)
        self.ca_path = workdir / "prover-ek-ca.pem"
        self.ca_path.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
        subject = (cert_for or self.ek).public_key()        # cert_for: a victim's EK (verifier-3 F2)
        self.ek_cert_der = (x509.CertificateBuilder().subject_name(x509.Name([])).issuer_name(name)
                            .public_key(subject).serial_number(2)
                            .not_valid_before(now - dt.timedelta(days=1)).not_valid_after(now + dt.timedelta(days=30))
                            .add_extension(x509.SubjectAlternativeName([x509.DirectoryName(x509.Name([
                                x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.1"), "id:494E5443"),
                                x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.2"), "prover-sim"),
                                x509.NameAttribute(x509.ObjectIdentifier("2.23.133.2.3"), "id:00010000")]))]),
                                critical=True)
                            .sign(ca_key, hashes.SHA256())).public_bytes(serialization.Encoding.DER)

    def activate_credential(self, cred_file: bytes) -> bytes:
        p = 8
        n = struct.unpack(">H", cred_file[p:p + 2])[0]
        id_obj = cred_file[p + 2:p + 2 + n]
        p += 2 + n
        m = struct.unpack(">H", cred_file[p:p + 2])[0]
        seed = self.ek.decrypt(cred_file[p + 2:p + 2 + m], padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),
                                                                       algorithm=hashes.SHA256(), label=b"IDENTITY\x00"))
        hl = struct.unpack(">H", id_obj[:2])[0]
        integrity, enc = id_obj[2:2 + hl], id_obj[2 + hl:]
        name = self.ak_area.name
        assert hmac.compare_digest(hmac.new(cred.kdfa(s.ALG_SHA256, seed, "INTEGRITY", b"", b"", 256), enc + name,
                                            "sha256").digest(), integrity)
        dec = Cipher(algorithms.AES(cred.kdfa(s.ALG_SHA256, seed, "STORAGE", name, b"", 128)), CFB(bytes(16))).decryptor()
        plain = dec.update(enc) + dec.finalize()
        return plain[2:2 + struct.unpack(">H", plain[:2])[0]]

    def quote(self, nonce: bytes, pcrs: dict[int, bytes]) -> tuple[bytes, bytes]:
        att = _attest(nonce, pcrs)
        return att, struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + _tpm2b(self.ak.sign(att, padding.PKCS1v15(),
                                                                                            hashes.SHA256()))


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def _verifier(tpm: SimTPM, state: Path) -> service.Verifier:
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="prover-anchor")
    return service.Verifier(trust, WK, state)


def _evidence(tpm: SimTPM, sid: str, nonce: bytes, ek_public: bytes | None = None) -> dict:
    """The genuine GRUB vector's log + IMA list, quoted by `tpm` over the vector's PCR values."""
    pcrs = quoted_pcrs()
    msg, sig = tpm.quote(nonce, pcrs)
    ev = Evidence(session_id=sid, ek_public=ek_public or tpm.ek_public, ek_certificate=tpm.ek_cert_der,
                  ak_public=tpm.ak_public, quote_message=msg, quote_signature=sig,
                  quoted_pcrs={"sha256": {p: pcrs[p] for p in QUOTE_PCRS}},
                  event_log=(GEN / "eventlog.bin").read_bytes(), ima_log=(GEN / "ima.bin").read_bytes(),
                  uefi_variables={n: (GEN / "mok" / n).read_bytes() for n in MOK_NAMES}, runtime={})
    return json.loads(ev.to_json())


def _session(v: service.Verifier, tpm: SimTPM, ek_public: bytes | None = None, **extra) -> dict:
    return v.create_session({"ek_public": _b64(ek_public or tpm.ek_public), "ak_public": _b64(tpm.ak_public),
                             "ek_certificate": _b64(tpm.ek_cert_der), **extra})


def test_verifier3_trust_labels_only_for_a_proven_tpm(tmp_path):
    honest = SimTPM(tmp_path / "h")
    v = _verifier(honest, tmp_path / "state")
    sess = _session(v, honest)
    secret = honest.activate_credential(base64.b64decode(sess["credential"]))
    r = v.appraise(sess["session_id"], _evidence(honest, sess["session_id"], derive_nonce(sess["session_id"], secret)))
    assert r["result"]["quote"]["ok"] and r["result"]["platform"]["tpm_trust"] == "virtual"   # control
    assert r["result"]["boot"]["boot_seal"]["state"] == "ok"                                  # genuine vector sealed

    # F1: victim's EK + EK certificate with the attacker's AK; the attacker cannot activate, so it guesses the nonce.
    # Since round 3 such a quote is not this session's activation token: refused, nothing signed (not even an
    # 'untrusted' result naming the victim's EK pseudonym), and the session is not consumed (verifier-10).
    attacker = SimTPM(tmp_path / "a")
    attacker.ek, attacker.ek_public, attacker.ek_cert_der = honest.ek, honest.ek_public, honest.ek_cert_der
    sess = _session(v, attacker)
    before = sorted((v.state / "results").glob("*.json"))
    with pytest.raises(service.VerifierError, match="activation token"):
        v.appraise(sess["session_id"], _evidence(attacker, sess["session_id"], bytes(32)))
    assert sorted((v.state / "results").glob("*.json")) == before

    # F2: attacker's own (software) EK paired with the victim's certificate: a fully valid quote, still untrusted
    soft = SimTPM(tmp_path / "s", cert_for=honest.ek)
    v2 = _verifier(soft, tmp_path / "state2")
    sess = _session(v2, soft)
    assert not sess["ek_certificate"]["ok"] and sess["ek_certificate"]["trust"] == "untrusted"
    secret = soft.activate_credential(base64.b64decode(sess["credential"]))
    r = v2.appraise(sess["session_id"], _evidence(soft, sess["session_id"], derive_nonce(sess["session_id"], secret)))
    r = r["result"]
    assert r["quote"]["ok"] and r["platform"]["tpm_trust"] == "untrusted" and r["verdicts"]["hardware_trust"] == "untrusted"


def test_verifier9_result_names_the_tpm_the_challenge_and_an_expiry(tmp_path):
    tpm = SimTPM(tmp_path / "t")
    v = _verifier(tpm, tmp_path / "state")
    challenge = os.urandom(16)
    sess = _session(v, tpm, challenge=_b64(challenge))
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    # a quote over a nonce WITHOUT the relying party's challenge is not accepted for this session (refused, unsigned;
    # the session stays open, so the correct quote is still accepted afterwards)
    with pytest.raises(service.VerifierError, match="nonce"):
        v.appraise(sess["session_id"], _evidence(tpm, sess["session_id"], derive_nonce(sess["session_id"], secret)))
    r = v.appraise(sess["session_id"], _evidence(tpm, sess["session_id"],
                                                 derive_nonce(sess["session_id"], secret, challenge)))["result"]
    assert r["quote"]["ok"]
    assert r["relying_party_challenge"] == _b64(challenge)
    assert r["expires_at"] > r["issued_at"]
    assert r["subject"]["ak_name"] == tpm.ak_area.name.hex()
    pseud = r["subject"]["ek_pseudonym"]
    assert pseud == v.ek_pseudonym(tpm.ek_public) and len(pseud) == 32
    assert pseud not in (hashlib.sha256(tpm.ek_public).hexdigest()[:32], hashlib.sha256(tpm.ek_cert_der).hexdigest()[:32])
    with pytest.raises(service.VerifierError):
        _session(v, tpm, challenge=_b64(b"short"))                    # 8..64 bytes


@pytest.fixture
def http_verifier(tmp_path):
    tpm = SimTPM(tmp_path / "t")
    v = _verifier(tpm, tmp_path / "state")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.make_handler(v))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield tpm, v, f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


def _post(url: str, body: bytes, headers: dict | None = None) -> tuple[int, dict]:
    req = urllib.request.Request(url, data=body, method="POST", headers=headers or {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return resp.status, json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        return exc.code, json.loads(exc.read())


def test_verifier10_malformed_requests_always_get_an_answer(http_verifier):
    tpm, v, url = http_verifier
    assert _post(url + "/v1/sessions", b"[]") == (400, {"error": "request body must be a JSON object"})
    code, doc = _post(url + "/v1/sessions", json.dumps({"ek_public": 1, "ak_public": 1}).encode())
    assert code == 400 and doc["error"]
    code, doc = _post(url + "/v1/sessions", b"[" * 200_000 + b"]" * 200_000)    # RecursionError inside json
    assert code in (400, 500) and "error" in doc
    sess = _session(v, tpm)
    body = _evidence(tpm, sess["session_id"], bytes(32))
    body["runtime"] = {"tainted": "x"}                                          # type confusion in the policy
    code, doc = _post(f"{url}/v1/sessions/{sess['session_id']}/evidence", json.dumps(body).encode())
    assert code in (400, 500) and "error" in doc
    assert service.make_handler(v).timeout == 30                                # a stalled client is dropped


def test_verifier11_audit_trail_records_refusals_and_keeps_the_evidence(http_verifier):
    tpm, v, url = http_verifier
    _post(url + "/v1/sessions", json.dumps({"ek_public": "AAAA", "ak_public": "AAAA"}).encode())
    sess = _session(v, tpm)
    secret = tpm.activate_credential(base64.b64decode(sess["credential"]))
    body = _evidence(tpm, sess["session_id"], derive_nonce(sess["session_id"], secret))
    code, _ = _post(f"{url}/v1/sessions/{sess['session_id']}/evidence", json.dumps(body).encode())
    assert code == 200
    events = [json.loads(line) for line in (v.state / "audit.jsonl").read_text().splitlines()]
    kinds = [e["event"] for e in events]
    assert "refused" in kinds and "session_created" in kinds and "appraised" in kinds
    appraised = next(e for e in events if e["event"] == "appraised")
    assert appraised["ek_pseudonym"] and appraised["ak_name"] == tpm.ak_area.name.hex()
    stored = v.state / "results" / f"evidence-{appraised['evidence_sha256']}.json"
    assert json.loads(stored.read_text())["event_log"] == body["event_log"]   # re-appraisable later


def test_verifier13_signing_key_is_never_group_or_world_readable(tmp_path):
    old = os.umask(0o022)
    try:
        v = service.Verifier(ekcert.TrustStore(), WK, tmp_path / "state")
    finally:
        os.umask(old)
    assert (v.state / "verifier-ed25519.pem").stat().st_mode & 0o777 == 0o600
    assert (v.state / "ek-pseudonym.key").stat().st_mode & 0o777 == 0o600
    assert v.state.stat().st_mode & 0o077 == 0
    with pytest.raises(FileExistsError):                                    # O_EXCL: never reuse a pre-created file
        service._write_private(v.state / "verifier-ed25519.pem", b"x")


# === agent-2 / verifier-8: EK certificate extraction from NV ======================================================
def _ec_cert_ending_in_ff() -> bytes:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "prover")])
    now = dt.datetime.now(dt.timezone.utc)
    for serial in range(1, 5000):
        der = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
               .serial_number(serial).not_valid_before(now).not_valid_after(now + dt.timedelta(days=1))
               .sign(key, hashes.SHA256())).public_bytes(serialization.Encoding.DER)
        if der[-1] == 0xFF:
            return der
    raise AssertionError("no certificate ending in 0xFF")


@pytest.mark.parametrize("pad", [b"", b"\xff" * 64, b"\x00" * 64])
def test_agent2_ek_certificate_is_taken_by_its_der_length(pad):
    genuine = (GEN / "ek-rsa-cert.der").read_bytes()
    assert agent._first_der(genuine + pad) == genuine
    ends_ff = _ec_cert_ending_in_ff()
    got = agent._first_der(ends_ff + pad)
    assert got == ends_ff                                      # the old rstrip(b'\xff') lost the last signature byte
    x509.load_der_x509_certificate(got)
    assert agent._first_der(b"\xff" * 32) is None and agent._first_der(genuine[:100]) is None


# === agent-7 / verifier-4 / agent-3: result authentication ========================================================
def _signed(result: dict, key: Ed25519PrivateKey) -> dict:
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return {"result": result, "signature": _b64(key.sign(service.canonical(result))),
            "verifier_public_key": _b64(pub), "signature_alg": "Ed25519(canonical-json)"}


def _pub_b64(key: Ed25519PrivateKey) -> str:
    return _b64(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))


def test_agent7_only_results_for_this_session_and_the_pinned_key_are_accepted():
    real, mitm = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    result = {"session_id": "s1", "verdicts": {"eac_linux_v2_platform_requirements": {"state": "not_met"}}}
    genuine = _signed(result, real)
    assert agent.check_result(genuine, "s1", _pub_b64(real)) == "authenticated"
    forged = _signed(dict(result, verdicts={"eac_linux_v2_platform_requirements": {"state": "met"}}), mitm)
    with pytest.raises(agent.AgentError, match="pinned"):
        agent.check_result(forged, "s1", _pub_b64(real))
    with pytest.raises(agent.AgentError, match="different session"):        # replay of an older genuine result
        agent.check_result(genuine, "s0", _pub_b64(real))
    tampered = json.loads(json.dumps(genuine))
    tampered["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] = "met"
    with pytest.raises(agent.AgentError):
        agent.check_result(tampered, "s1", None)
    with pytest.raises(agent.AgentError):
        agent.check_result({"error": "x"}, "s1", None)
    # Without a pinned key a re-signed forgery is only labelled; it is never 'authenticated'.
    assert agent.check_result(forged, "s1", None) == "unauthenticated"


def test_agent7_refused_results_are_never_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "attestation.conf")
    monkeypatch.setattr(agent, "prepare_keys", lambda w, home=None: (b"ek", None, b"ak"))
    monkeypatch.setattr(agent, "read_ek_chain", lambda w: [])
    monkeypatch.setattr(agent, "activate", lambda w, c: b"s" * 32)
    monkeypatch.setattr(agent, "quote", lambda w, n: (b"m", b"s", {"sha256": {}}))
    monkeypatch.setattr(agent, "read_ima_log", lambda *a, **k: None)
    monkeypatch.setattr(collectors, "EVENTLOG", str(GEN / "eventlog.bin"))
    monkeypatch.setattr(collectors, "MOK_DIR", str(tmp_path / "nomok"))
    monkeypatch.setattr(collectors, "collect_runtime", lambda root="/": collectors.RuntimeState())
    replies = iter([{"session_id": "s1", "credential": "AAAA"},
                    _signed({"session_id": "attacker-chosen", "verdicts": {}}, Ed25519PrivateKey.generate())])
    monkeypatch.setattr(agent, "_post", lambda url, payload, timeout=60, check_listener=True: next(replies))
    with pytest.raises(agent.AgentError, match="different session"):
        agent.attest("http://127.0.0.1:9", save=True)
    assert not (tmp_path / "state" / "attestation" / "latest.json").exists()


def test_agent3_verify_result_requires_a_pinned_key(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "no-attestation.conf")
    real, mitm = Ed25519PrivateKey.generate(), Ed25519PrivateKey.generate()
    now = int(dt.datetime.now(dt.timezone.utc).timestamp())
    result = {"session_id": "s1", "issued_at": now, "expires_at": now + 600,
              "verdicts": {"eac_linux_v2_platform_requirements": {"state": "not_met"}}}
    paths = {}
    for name, doc in (("genuine", _signed(result, real)), ("forged", _signed(dict(result, x=1), mitm)),
                      ("expired", _signed(dict(result, expires_at=now - 1), real))):
        paths[name] = tmp_path / f"{name}.json"
        paths[name].write_text(json.dumps(doc))
    assert cli.main(["verify-result", str(paths["forged"])]) == 5            # no pin: UNAUTHENTICATED (exit 5), not 'valid'
    assert "UNAUTHENTICATED" in capsys.readouterr().out
    assert cli.main(["verify-result", str(paths["genuine"]), "--public-key", _pub_b64(real)]) == 0
    assert cli.main(["verify-result", str(paths["forged"]), "--public-key", _pub_b64(real)]) == 1
    assert cli.main(["verify-result", str(paths["expired"]), "--public-key", _pub_b64(real)]) == 1


# === verifier-14 / agent-8: refusals reach the user ===============================================================
def test_verifier14_agent8_the_verifiers_reason_is_reported(http_verifier, monkeypatch, capsys):
    _tpm, _v, url = http_verifier
    with pytest.raises(agent.AgentError, match=r"verifier refused \(400\): malformed key material"):
        agent._post(url + "/v1/sessions", {"ek_public": "AAAA", "ak_public": "AAAA"})

    def refused(*a, **k):
        raise agent.AgentError("verifier refused (400): EK certificate required")
    monkeypatch.setattr(agent, "attest", refused)
    assert cli.main(["attest", "--verifier", url]) == 2                   # not 1 (= requirements not met)
    assert "EK certificate required" in capsys.readouterr().err
    with pytest.raises(agent.AgentError, match="unreachable"):
        agent._post("http://127.0.0.1:9/v1/sessions", {}, timeout=5)


# === agent-5 / verifier-7: key and certificate handling (tpm2-tools simulated) =====================================
class FakeTools:
    """Stands in for tpm2-tools: records calls, writes the files each tool would write, fails where told to."""

    def __init__(self, fail=(), online_cert: bytes | None = None):
        self.calls, self.fail, self.online_cert = [], set(fail), online_cert

    def __call__(self, args, cwd, input_=None):
        tool = args[0]
        self.calls.append(tool)
        if tool in self.fail:
            raise agent.AgentError(f"{tool} failed")
        cwd = Path(cwd)
        if tool == "tpm2_createek":
            (cwd / "ek.pub").write_bytes(b"EKPUB")
        elif tool == "tpm2_createak":
            (cwd / "ak.pub").write_bytes(b"NEW-AKPUB")
            (cwd / "ak.priv").write_bytes(b"NEW-AKPRIV")
        elif tool == "tpm2_getekcertificate":
            if self.online_cert is None:
                raise agent.AgentError("no online certificate")
            (cwd / "ek-online.crt").write_bytes(self.online_cert)
        return b""


def test_agent5_an_unloadable_stored_ak_is_replaced(tmp_path, monkeypatch):
    state = tmp_path / "state"
    state.mkdir()
    (state / "ak.pub").write_bytes(b"OLD-AKPUB")
    (state / "ak.priv").write_bytes(b"OLD-AKPRIV")       # e.g. endorsement seed changed: tpm2_load fails
    tools = FakeTools(fail={"tpm2_load", "tpm2_nvread"})
    monkeypatch.setattr(agent, "_run", tools)
    monkeypatch.setattr(agent, "STATE", state)
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "attestation.conf")
    work = tmp_path / "w"
    work.mkdir()
    ek_pub, cert, ak_pub = agent.prepare_keys(work)
    assert ak_pub == b"NEW-AKPUB" and "tpm2_createak" in tools.calls and cert is None
    assert (state / "ak.pub").read_bytes() == b"NEW-AKPUB" and (state / "ak.priv").read_bytes() == b"NEW-AKPRIV"
    assert (state / "ak.priv").stat().st_mode & 0o777 == 0o600
    kept = sorted(p.name.split("-")[0] for p in state.glob("ak.*.unusable-*"))
    assert kept == ["ak.priv.unusable", "ak.pub.unusable"]
    # control: a loadable stored AK is reused, not replaced
    tools2 = FakeTools(fail={"tpm2_nvread"})
    monkeypatch.setattr(agent, "_run", tools2)
    work2 = tmp_path / "w2"
    work2.mkdir()
    assert agent.prepare_keys(work2)[2] == b"NEW-AKPUB" and "tpm2_createak" not in tools2.calls


def test_verifier7_ek_certificate_falls_back_to_the_manufacturer_service(tmp_path, monkeypatch):
    der = (GEN / "ek-rsa-cert.der").read_bytes()
    pem = x509.load_der_x509_certificate(der).public_bytes(serialization.Encoding.PEM)
    monkeypatch.setattr(agent, "STATE", tmp_path / "state")
    conf = tmp_path / "attestation.conf"
    monkeypatch.setattr(agent, "CONFIG", conf)
    for online, want in ((pem, der), (der + b"\xff" * 32, der)):
        monkeypatch.setattr(agent, "_run", FakeTools(fail={"tpm2_nvread"}, online_cert=online))
        work = tmp_path / f"w{len(online)}"
        work.mkdir()
        assert agent.prepare_keys(work)[1] == want
    conf.write_text("ONLINE_EK_CERT=no\n")                        # operator opted out of contacting the vendor
    tools = FakeTools(fail={"tpm2_nvread"}, online_cert=pem)
    monkeypatch.setattr(agent, "_run", tools)
    work = tmp_path / "w-off"
    work.mkdir()
    assert agent.prepare_keys(work)[1] is None and "tpm2_getekcertificate" not in tools.calls


# === agent-6 / agent-9 / agent-10: local status ====================================================================
def test_agent6_status_refuses_to_guess_without_root(monkeypatch, capsys):
    monkeypatch.setattr(os, "geteuid", lambda: 1000)
    assert cli.main(["status"]) == 4
    assert "Run `ujust tgos-status` instead" in capsys.readouterr().err


def _sha1_only(raw: bytes) -> bytes:
    """The genuine crypto-agile log as firmware with only the SHA-1 PCR bank active would write it."""
    hdr_size = struct.unpack_from("<I", raw, 28)[0]
    spec = raw[32:32 + hdr_size]
    nalg = struct.unpack_from("<I", spec, 24)[0]
    vendor = spec[28 + 4 * nalg:]
    new_spec = spec[:24] + struct.pack("<I", 1) + struct.pack("<HH", 0x0004, 20) + vendor
    out = bytearray(raw[:28] + struct.pack("<I", len(new_spec)) + new_spec)
    for e in tcg.parse(raw).events:
        out += struct.pack("<III", e.pcr, e.type, 1) + struct.pack("<H", 0x0004) + e.digests["sha1"]
        out += struct.pack("<I", len(e.data)) + e.data
    return bytes(out)


def test_agent9_collector_reports_unusable_logs_instead_of_crashing(tmp_path):
    raw = (GEN / "eventlog.bin").read_bytes()
    sha1 = tmp_path / "sha1-only.bin"
    sha1.write_bytes(_sha1_only(raw))
    assert list(tcg.parse(sha1.read_bytes()).algorithms) == ["sha1"]
    res = collectors.collect_local_measured_boot(str(sha1))
    assert res.measured is None and res.context.log_bound is False and "sha256" in res.context.log_detail
    cut = tmp_path / "cut.bin"
    for offset in range(len(raw) - 1, 100, -997):                        # cut inside events all over the log
        cut.write_bytes(raw[:offset])
        res = collectors.collect_local_measured_boot(str(cut))
        if res.measured is None:
            assert res.context.log_bound is False and res.context.log_detail


def test_agent10_unreadable_last_attestation_is_reported_not_raised(tmp_path, monkeypatch):
    latest = tmp_path / "latest.json"
    real_path = cli.Path
    monkeypatch.setattr(cli, "Path", lambda p, *a: latest if str(p) == "/var/lib/tgos/attestation/latest.json"
                        else real_path(p, *a))
    for content in ('{"result": {"verdicts": {"eac_linux_v2', json.dumps({"error": "x"}), "[]"):
        latest.write_text(content)
        doc, problem = cli._load_last_attestation()
        assert doc is None and problem.startswith("last attestation unreadable")
    latest.write_text(json.dumps({"result": {"verdicts": {"eac_linux_v2_platform_requirements": {"state": "met"}}}}))
    assert cli._load_last_attestation()[0] is not None
