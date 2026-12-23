"""Round-4 protocol fixes (evidence/fixes/round4/lead-brief.md): PROTO-1 (route before parsing, per-endpoint body caps,
JSON structure pre-scan, bounded appraisals and sessions), PROTO-2 (a result without a valid expires_at is never
current), PROTO-3 (the dashboard's trusted status path is fixed and root-owned), FF3-2 (the hash-pinned non-strict
Intel 'OnDie CA CSME Intermediate CA'), L1 (VIRT-1 UNKNOWN is not a virtual platform), L2 (attester-reported bases)
and the dashboard side of D-009 (the verdict's check list comes from tgos.policy.checks).

Every regression test here fails on the pre-round-4 tree (/srv/tgos-lab/snap/pre-r4-20261203; counterfactual run in
evidence/fixes/round4/protocol/counterfactual-pre-r4.txt). Simulated: the TPM key handling of the agent
(test_protocol_hardening.QNTPM) and the large IMA list's entries (real binary ima-ng format, appended to the genuine list).
Genuine: the Intel/STMicro CA certificates (data/tpm-roots, hash-pinned), the fc45/tgos-dev vectors and the dashboard
captures (verifier 0.1.0 results).
"""
from __future__ import annotations

import base64
import copy
import dataclasses
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import test_ima_seal as seal
import test_protocol_hardening as ph
from tgos import cli
from tgos.agent import agent
from tgos.dashboard import model as M
from tgos.dashboard import sources
from tgos.dashboard.model import AttestationConfig, Inputs, build_model
from tgos.eventlog import ima
from tgos.evidence import derive_nonce
from tgos.policy import checks as policy_checks
from tgos.policy.checks import RuntimeState
from tgos.status import collectors
from tgos.tpm import ekcert
from tgos.tpm.structures import parse_public
from tgos.verifier import service

REPO = Path(__file__).resolve().parents[1]
ROOTS = REPO / "data" / "tpm-roots"
INTEL = ROOTS / "intermediates" / "intel"
CSME = INTEL / "OnDie_CA_CSME_Intermediate.cer"
ONDIE_ROOT_LABEL = "intel/OnDie_CA_RootCA_Certificate.cer"
FIX = Path(__file__).parent / "fixtures"
VEC = Path(__file__).parent / "vectors"
# The walk starts from a genuine CA certificate, not from an EK certificate: the problems about the leaf itself are
# expected and filtered (its key is not the EK; since audit EK-1 also: it is a CA, may sign certificates, has no EK
# EKU). Only those are filtered: a crash ("EK certificate could not be checked"), unreadable extensions or any other
# fault of the walked certificate stays visible (review RE-3). The chain's problems name the certificate they are about.
LEAF_PROBLEMS = (
    "EK certificate public key does not match the TPM's endorsement key",
    "EK certificate is a CA certificate (BasicConstraints cA=TRUE)",
    "EK certificate's key usage allows keyCertSign",
    "EK certificate's extended key usage lacks tcg-kp-EKCertificate",
    "EK certificate has neither the tcg-kp-EKCertificate EKU",
)
# The genuine Intel issuing CAs whose ONLY issuer is the non-strict 'OnDie CA CSME Intermediate CA' (review FF3-2)
CSME_CHILDREN = ("TGL_PROD_00002004_OnDie_CA.cer", "EBG_PROD_00002001_OnDie_CA.cer", "EBG_PROD_00002483_OnDie_CA.cer",
                 "EBG_PROD_00002600_OnDie_CA.cer", "MCC_PROD_00001881_OnDie_CA.cer")


def _b64(b: bytes) -> str:
    return base64.b64encode(b).decode()


def physical_store(roots: Path = ROOTS) -> ekcert.TrustStore:
    """Exactly as `tgos verifier --trust-physical-dir <roots>/physical --physical-intermediates-dir
    <roots>/intermediates` builds it (cli.cmd_verifier)."""
    st = ekcert.TrustStore()
    st.add_dir(roots / "physical", "physical")
    st.add_dir(roots / "intermediates", "physical", as_intermediate=True)
    getattr(st, "verify_lenient", lambda: None)()     # (tolerant, so the pre-round-4 counterfactual shows the real gap)
    return st


def walk(store: ekcert.TrustStore, der: bytes, extra: list[bytes] | None = None) -> ekcert.EKCertResult:
    """The real chain walk from a genuine CA certificate (not an EK: its key mismatch is expected and filtered)."""
    ek = parse_public((VEC / "tgos-dev-protected" / "ek.pub").read_bytes())
    return ekcert.validate_ek_certificate(der, ek, store, extra_intermediates=extra)


def chain_problems(res: ekcert.EKCertResult) -> list[str]:
    return [p for p in res.problems if not p.startswith(LEAF_PROBLEMS)]


# =====================================================================================================================
# FF3-2: the hash-pinned non-strict Intel CSME intermediate, after verifying its signature over its ORIGINAL TBS bytes
# =====================================================================================================================
@pytest.fixture(scope="module")
def store():
    return physical_store()


@pytest.mark.parametrize("issuing", CSME_CHILDREN)
def test_genuine_ondie_issuing_cas_reach_the_pinned_ondie_root(store, issuing):
    """The genuine P_TGL / P_EBG / P_MCC issuing CAs (Tiger Lake, Emmitsburg, Mule Creek Canyon PTT) chain through the
    non-strict CSME intermediate to the pinned OnDie root anchor. Round 3: 'no trusted issuer found'."""
    res = walk(store, (INTEL / issuing).read_bytes())
    assert chain_problems(res) == [] and res.anchor == ONDIE_ROOT_LABEL, res.problems
    assert "OnDie CA CSME Intermediate CA" in res.chain[-2] and "signature verified with " + ONDIE_ROOT_LABEL in res.chain[-2]
    assert any("non-strict-DER intermediate CA of the hash-pinned trust set" in w for w in res.warnings)


def test_the_csme_intermediate_is_pinned_and_verified_over_its_original_tbs(store):
    (li,) = [x for x in store.lenient_intermediates if x.label == "intel/OnDie_CA_CSME_Intermediate.cer"]
    assert li.sha256 == hashlib.sha256(CSME.read_bytes()).hexdigest() == \
        "5e3eee5748ac13e0b3d1227fcdc4751aa1402dde8031d21f63cb4ecf43f02440"        # pinned in data/tpm-roots/index.json
    assert li.pinned_as.endswith("index.json:intermediates/intel/OnDie_CA_CSME_Intermediate.cer")
    assert li.verified_by is not None and li.verified_by.label == ONDIE_ROOT_LABEL and li.verified_by.klass == "physical"
    assert li.sig_oid == li.tbs_sig_oid == "1.2.840.10045.4.3.3" and li.is_ca is True     # ecdsa-with-SHA384
    der = CSME.read_bytes()
    assert li.tbs in der and der.index(li.tbs) == 4                                       # the original signed bytes
    with pytest.raises(ValueError):
        x509.load_der_x509_certificate(der)                                              # still refused strictly
    assert li.signed_by(li.verified_by.public_key)
    assert "OnDie CA CSME Intermediate CA" in li.subject
    # nothing is skipped any more; the six STMicro intermediates (strict twins exist) are verified the same way
    assert sorted(x.label.split("/")[0] for x in store.usable_lenient()) == ["intel"] + ["stmicro"] * 6
    assert store.skipped == []


def _tamper_copy(tmp_path: Path, mutate, update_index: bool) -> Path:
    """A copy of data/tpm-roots whose CSME intermediate is changed by `mutate(bytearray)`; the index is either left as
    pinned (sha256 no longer matches) or re-pinned to the tampered bytes (an attacker who also edits the index)."""
    roots = tmp_path / "tpm-roots"
    shutil.copytree(ROOTS, roots)
    f = roots / "intermediates" / "intel" / "OnDie_CA_CSME_Intermediate.cer"
    der = bytearray(f.read_bytes())
    mutate(der)
    f.write_bytes(bytes(der))
    if update_index:
        idx = json.loads((roots / "index.json").read_text())
        for e in idx["files"]:
            if e["file"] == "intermediates/intel/OnDie_CA_CSME_Intermediate.cer":
                e["sha256"] = hashlib.sha256(bytes(der)).hexdigest()
        (roots / "index.json").write_text(json.dumps(idx))
    return roots


def _flip_in_tbs(der: bytearray) -> None:
    """Change the serial number: inside the signed TBS, and the DER stays valid."""
    li = ekcert.parse_lenient_intermediate(bytes(der), "x")
    _, t0, _, _ = ekcert._der_element(bytes(der), bytes(der).index(li.tbs))
    _, _, _, serial = ekcert._der_element(bytes(der), t0)          # skip the explicit [0] version
    _, _, end, _ = ekcert._der_element(bytes(der), serial)
    der[end - 1] ^= 0x01


def _flip_in_extensions(der: bytearray) -> None:
    """Flip one bit inside the extensions: since audit EK-4 the reader refuses the structure it makes (the critical
    BOOLEAN of keyUsage loses its tag) before any signature is checked."""
    li = ekcert.parse_lenient_intermediate(bytes(der), "x")
    der[bytes(der).index(li.tbs) + len(li.tbs) - 40] ^= 0x01


def _flip_in_signature(der: bytearray) -> None:
    der[-3] ^= 0x01


@pytest.mark.parametrize("mutate,update_index,why", [
    (_flip_in_tbs, False, "not pinned as a lenient intermediate"),
    (_flip_in_tbs, True, "NOT used: no configured trust anchor named as its issuer verifies its signature"),
    (_flip_in_signature, True, "NOT used: no configured trust anchor named as its issuer verifies its signature"),
    (_flip_in_extensions, True, "critical flag is not a BOOLEAN"),
])
def test_a_tampered_lenient_intermediate_is_never_used(tmp_path, mutate, update_index, why):
    roots = _tamper_copy(tmp_path, mutate, update_index)
    st = physical_store(roots)
    assert not [x for x in st.usable_lenient() if x.label.startswith("intel/")]
    assert any(s.startswith("OnDie_CA_CSME_Intermediate.cer:") or s.startswith("intel/OnDie_CA_CSME") for s in st.skipped)
    assert any(why in s for s in st.skipped), st.skipped
    res = walk(st, (INTEL / "TGL_PROD_00002004_OnDie_CA.cer").read_bytes())
    assert chain_problems(res) == ["no trusted issuer found for CN=www.intel.com,OU=OnDie CA CSME Intermediate CA"]
    assert res.anchor == "" and not res.ok


def test_a_lenient_intermediate_is_unused_until_its_pinned_issuer_verifies_it():
    st = ekcert.TrustStore()
    st.add_dir(ROOTS / "intermediates", "physical", as_intermediate=True)   # no anchors yet
    assert st.usable_lenient() == [] and any("NOT used" in s for s in st.skipped)
    res = walk(st, (INTEL / "TGL_PROD_00002004_OnDie_CA.cer").read_bytes())
    assert "no trusted issuer found" in chain_problems(res)[0]
    st.add_dir(ROOTS / "physical", "physical")
    st.verify_lenient()                                                       # cli.cmd_verifier runs it after loading
    res = walk(st, (INTEL / "TGL_PROD_00002004_OnDie_CA.cer").read_bytes())
    assert chain_problems(res) == [] and res.anchor == ONDIE_ROOT_LABEL, res.problems


def test_a_non_strict_certificate_from_the_tpm_is_ignored_never_trusted(store):
    """ek_chain (TPM NV 0x01C00100-1FF) is attacker-controlled path material: a non-strict certificate there is never
    parsed leniently. Round 3 raised ValueError (HTTP 400 for the whole session)."""
    csme = CSME.read_bytes()
    tgl = (INTEL / "TGL_PROD_00002004_OnDie_CA.cer").read_bytes()
    bare = ekcert.TrustStore()
    bare.add_dir(ROOTS / "physical", "physical")                              # anchors only, no pinned intermediates
    res = walk(bare, tgl, extra=[csme])
    assert chain_problems(res) == ["no trusted issuer found for CN=www.intel.com,OU=OnDie CA CSME Intermediate CA"]
    assert any("not strict DER X.509 and was ignored" in w for w in res.warnings)
    forged = bytearray(csme)
    _flip_in_tbs(forged)
    res = walk(store, tgl, extra=[bytes(forged)])                             # a forged copy from the TPM: ignored
    assert any("ignored" in w for w in res.warnings) and chain_problems(res) == []   # the PINNED copy completes it
    assert res.anchor == ONDIE_ROOT_LABEL, res.problems
    res = walk(store, tgl, extra=[csme])                                      # byte-identical to the pinned one
    assert any("byte-identical to the hash-pinned non-strict intermediate" in w for w in res.warnings)
    assert chain_problems(res) == [] and res.anchor == ONDIE_ROOT_LABEL, res.problems


def test_a_session_whose_tpm_chain_holds_the_csme_intermediate_is_not_refused(tmp_path):
    """sk_ff2_session_status.py (skeptic, round 3) through the real HTTP handler: HTTP 400 before, 200 now."""
    tpm = ph.QNTPM(tmp_path / "t")
    st = physical_store()
    st.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    v = service.Verifier(st, ph.WK, tmp_path / "state", qualified_signer="enforce")
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=8)
    try:
        base = {"ek_public": _b64(tpm.ek_public), "ak_public": _b64(tpm.ak_public), "ek_certificate": _b64(tpm.ek_cert_der)}
        for chain in ([], [CSME.read_bytes()], [(INTEL / "TGL_PROD_00002004_OnDie_CA.cer").read_bytes(), CSME.read_bytes()]):
            code, doc = ph._post(f"http://127.0.0.1:{port}/v1/sessions", dict(base, ek_chain=[_b64(c) for c in chain]))
            assert code == 200 and doc["ek_certificate"]["ok"] is True, (code, doc)
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_the_tpm1_detail_names_the_ek_chain_problem(tmp_path):
    """Interface for the TPM-1 remediation (FF3-2): when the AK is bound and the quote verified but the
    EK chain is incomplete, TPM-1's detail says why, so the policy can call it a trust-store gap."""
    tpm = ph.QNTPM(tmp_path / "t")
    v = service.Verifier(ekcert.TrustStore(), ph.WK, tmp_path / "state", qualified_signer="enforce")   # no anchors
    r = ph.appraise(v, tpm)
    tpm1 = ph.by_id(r)["TPM-1"]
    assert tpm1["status"] == "fail" and "AK bound=True, quote ok=True" in tpm1["detail"]
    assert "EK certificate chain not established: no trusted issuer found for CN=tgos test EK CA (virtual)" in tpm1["detail"]


def test_verifier_cli_reports_the_pinned_lenient_intermediates(tmp_path, monkeypatch, capsys):
    seen = []
    monkeypatch.setattr(service, "serve", lambda v, host, port: seen.append(v))
    assert cli.main(["verifier", "--state", str(tmp_path / "st"), "--trust-physical-dir", str(ROOTS / "physical"),
                     "--physical-intermediates-dir", str(ROOTS / "intermediates")]) == 0
    out = capsys.readouterr().out
    assert ("pinned non-strict intermediate intel/OnDie_CA_CSME_Intermediate.cer (CN=www.intel.com,OU=OnDie CA CSME "
            "Intermediate CA): usable, signature verified over its original TBS bytes with "
            "intel/OnDie_CA_RootCA_Certificate.cer") in out
    assert "not usable" not in out
    assert len(seen[0].trust.usable_lenient()) == 7
    assert (seen[0].max_appraisals, seen[0].max_open_sessions) == (service.MAX_APPRAISALS, service.MAX_OPEN_SESSIONS)


# =====================================================================================================================
# PROTO-1: route before parsing, per-endpoint caps, structure pre-scan, bounded appraisals and sessions
# =====================================================================================================================
def nested_lists(size: int, depth: int = 32) -> bytes:
    """The reviewers' worst payload (mem_amplification.py): an array of [[[...]]] groups of the given depth."""
    unit = b"[" * depth + b"]" * depth + b","
    return b"[" + unit * ((size - 4) // len(unit)) + b"[]]"


def genuine_evidence_bodies() -> list[tuple[str, bytes]]:
    """Evidence exactly as the real agent serialises it (json.dumps of Evidence.to_json()), from the genuine vectors."""
    out = []
    for vm in ("fc45-generic", "fc45-uki", "tgos-dev-protected", "tgos-dev-general", "tgos-0.1.8-protected", "tgos-0.1.8-general"):
        tpm_like = {"ek_public": (VEC / vm / "ek.pub").read_bytes(), "ak_public": (VEC / vm / "ak.pub").read_bytes()}
        doc = {"format": "tgos-evidence/1", "session_id": "0" * 32, "ek_public": _b64(tpm_like["ek_public"]),
               "ek_certificate": None, "ak_public": _b64(tpm_like["ak_public"]),
               "quote": {"message": _b64((VEC / vm / "quote.msg").read_bytes()),
                         "signature": _b64((VEC / vm / "quote.sig").read_bytes()),
                         "pcrs": {"sha256": {str(k): v.hex() for k, v in seal.quoted_pcrs(vm).items()}}},
               "event_log": _b64(seal.raw_log(vm)), "ima_log": _b64(seal.raw_ima(vm)),
               "uefi_variables": {n: _b64((VEC / vm / "mok" / n).read_bytes()) for n in ph.MOK_NAMES
                                  if (VEC / vm / "mok" / n).exists()},
               "runtime": dataclasses.asdict(RuntimeState(**ph._vector_runtime(vm))) if (VEC / vm / "runtime.txt").exists()
               else {}, "agent": {"name": "tgos-agent", "version": "0.1.1", "time": 0}}
        out.append((vm, json.dumps(doc).encode()))
    return out


def physical_runtime(groups: int = 512, devices: int = 2) -> dict:
    """asdict(RuntimeState) of a large physical machine: `groups` IOMMU groups of `devices` devices each."""
    dev = {"address": "0000:c4:00.0", "vendor": "0x1002", "device": "0x15bf", "class": "0x030000",
           "bridge": "0000:00:08.1", "bridge_vendor": "0x1022", "driver": "amdgpu", "iommu": "ivhd0", "removable": "fixed"}
    rt = RuntimeState(kernel_release="7.2.11-300.fc45.x86_64", proc_cmdline="BOOT_IMAGE=x " + seal.protected_args(),
                      lsm=seal.KERNEL_LSM.split(","), iommu_groups=groups, iommu_domain_types=["DMA-FQ"] * groups,
                      iommu_group_devices=[{"group": str(g), "type": "DMA-FQ", "devices": [dict(dev)] * devices}
                                           for g in range(groups)], cpu_flags=["sme", "sev", "smx", "vmx"])
    return dataclasses.asdict(rt)


def test_genuine_requests_pass_the_prescan_with_wide_margins():
    for vm, raw in genuine_evidence_bodies():
        assert service.json_body_problem(raw, service.EVIDENCE_LIMITS) is None, vm
    big = json.dumps({"format": "tgos-evidence/1", "runtime": physical_runtime()}).encode()
    assert service.json_body_problem(big, service.EVIDENCE_LIMITS) is None
    assert big.count(b"{") + big.count(b"[") * 5 < service.EVIDENCE_LIMITS.max_containers  # >= 5x margin
    sess = json.dumps({"ek_public": "A" * 800, "ek_certificate": "B" * 2000, "ak_public": "C" * 400,
                       "ek_chain": [_b64(bytes(16384))] * 16, "challenge": _b64(bytes(64))}).encode()
    assert len(sess) < service.MAX_SESSION_BODY and service.json_body_problem(sess, service.SESSION_LIMITS) is None


PRESCAN_CASES = {   # name -> (payload factory, limits, expected refusal)
    "nested-lists-1MiB-session": (lambda: nested_lists(1024 * 1024 - 64), "SESSION_LIMITS", "JSON arrays/objects"),
    "nested-lists-32MiB-evidence": (lambda: nested_lists(32 * 1024 * 1024 - 64), "EVIDENCE_LIMITS", "JSON arrays/objects"),
    "empty-lists": (lambda: b"[" + b"[]," * 30000 + b"[]]", "EVIDENCE_LIMITS", "JSON arrays/objects"),
    "many-keys": (lambda: b"{" + b",".join(b'"k%d":0' % i for i in range(300000)) + b"}", "EVIDENCE_LIMITS",
                  "keys/values"),
    "deep-40": (lambda: b"[" * 40 + b"]" * 40, "EVIDENCE_LIMITS", "nested deeper than 32"),
    "non-ascii": (lambda: b'{"a": "\xc3\xa9"}', "SESSION_LIMITS", "ASCII"),
}


@pytest.mark.parametrize("case", sorted(PRESCAN_CASES))
def test_the_prescan_refuses_amplifying_bodies_before_json_loads(case):
    make, limits, expect = PRESCAN_CASES[case]
    assert expect in service.json_body_problem(make(), getattr(service, limits))


def test_brackets_inside_strings_do_not_count_as_nesting():
    doc = json.dumps({"runtime": {"proc_cmdline": "a" + "[" * 60 + "{" * 30}, "x": [[[1]]]}).encode()
    assert service.json_body_problem(doc, service.EVIDENCE_LIMITS) is None


@pytest.fixture
def live(tmp_path):
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=40)
    yield tpm, v, port
    httpd.shutdown()
    httpd.server_close()


def raw_post(port: int, path: str, body: bytes, content_length: int | None = None, timeout: float = 60) -> tuple[int, dict]:
    """Like a client that sends its whole body before reading (urllib does): the answer must still arrive."""
    s = socket.create_connection(("127.0.0.1", port), timeout=timeout)
    try:
        n = len(body) if content_length is None else content_length
        s.sendall(f"POST {path} HTTP/1.1\r\nHost: x\r\nContent-Type: application/json\r\nContent-Length: {n}\r\n\r\n"
                  .encode() + body)
        data = b""
        while chunk := s.recv(65536):
            data += chunk
    finally:
        s.close()
    head, _, rest = data.partition(b"\r\n\r\n")
    return int(head.split(b" ", 2)[1]), json.loads(rest or b"{}")


@pytest.fixture
def loads_spy(monkeypatch):
    """Records the size of every json.loads input of 64 KiB or more (bodies the verifier parses)."""
    seen: list[int] = []
    real = json.loads

    def spy(s, *a, **kw):
        if isinstance(s, (bytes, bytearray, str)) and len(s) >= 65536:
            seen.append(len(s))
        return real(s, *a, **kw)
    monkeypatch.setattr(json, "loads", spy)
    return seen


def test_unknown_paths_and_oversized_session_bodies_are_refused_unparsed(live, loads_spy):
    _, v, port = live
    payload = nested_lists(4 * 1024 * 1024)
    code, doc = raw_post(port, "/v1/anything", payload)
    assert code == 404 and loads_spy == []
    code, doc = raw_post(port, "/v1/sessions", payload)
    assert code == 413 and "limit of 1048576 bytes" in doc["error"] and loads_spy == []
    code, doc = raw_post(port, "/v1/sessions", nested_lists(1024 * 1024 - 64))
    assert code == 400 and "JSON arrays/objects" in doc["error"] and loads_spy == []
    code, doc = raw_post(port, "/v1/sessions", b"{}", content_length=None)
    assert code == 400                                                          # parsed, then refused by create_session


def test_evidence_for_no_open_session_is_refused_before_the_body_is_buffered(live, loads_spy):
    tpm, v, port = live
    code, doc = raw_post(port, "/v1/sessions/" + "0" * 32 + "/evidence", nested_lists(30 * 1024 * 1024))
    assert code == 400 and "unknown, expired or already used session" in doc["error"] and loads_spy == []
    sid, _, _ = ph.session(v, tpm)                                             # an open session: pre-scan, no parse
    code, doc = raw_post(port, f"/v1/sessions/{sid}/evidence", nested_lists(30 * 1024 * 1024))
    assert code == 400 and "JSON arrays/objects" in doc["error"] and loads_spy == []
    code, doc = raw_post(port, f"/v1/sessions/{sid}/evidence", b"x" * (40 * 1024 * 1024))   # drained, never buffered
    assert code == 413 and "IMA measurement list" in doc["error"] and loads_spy == []


def test_open_sessions_are_bounded(tmp_path):
    tpm = ph.QNTPM(tmp_path / "t")
    v = service.Verifier(ph.verifier_for(tpm, tmp_path / "s0").trust, ph.WK, tmp_path / "state", max_open_sessions=3)
    for _ in range(3):
        ph.session(v, tpm)
    with pytest.raises(service.VerifierBusy, match="3 open sessions"):
        ph.session(v, tpm)
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=8)
    try:
        req = {"ek_public": _b64(tpm.ek_public), "ak_public": _b64(tpm.ak_public), "ek_certificate": _b64(tpm.ek_cert_der)}
        code, doc = ph._post(f"http://127.0.0.1:{port}/v1/sessions", req)
        assert code == 503 and "open sessions" in doc["error"]
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_appraisals_are_bounded_and_wait_for_a_slot(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "APPRAISAL_WAIT", 0.5)
    tpm = ph.QNTPM(tmp_path / "t")
    v = service.Verifier(ph.verifier_for(tpm, tmp_path / "s0").trust, ph.WK, tmp_path / "state", max_appraisals=1)
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=8)
    try:
        sid, secret, _ = ph.session(v, tpm)
        good = ph.body(tpm, sid, derive_nonce(sid, secret))
        assert v.appraisal_slots.acquire(blocking=False)                      # another appraisal is running
        code, doc = ph._post(f"http://127.0.0.1:{port}/v1/sessions/{sid}/evidence", good)
        assert code == 503 and "attest again with a new session" in doc["error"]
        v.appraisal_slots.release()
        code, doc = ph._post(f"http://127.0.0.1:{port}/v1/sessions/{sid}/evidence", good)   # nobody can close another's session
        assert code == 200 and doc["result"]["session_id"] == sid
    finally:
        httpd.shutdown()
        httpd.server_close()


def big_ima(base: bytes, target_bytes: int) -> bytes:
    """The genuine list plus realistic ima-ng entries (sha256 file digests, /usr paths) until ~target_bytes."""
    out = [base]
    size, i = len(base), 0
    while size < target_bytes:
        path = f"/usr/lib64/python3.15/site-packages/pkg{i % 997}/module_{i}.cpython-315.pyc".encode()
        e = seal.ima_entry("ima-ng", [b"sha256:\x00" + hashlib.sha256(path).digest(), path + b"\x00"])
        out.append(e)
        size += len(e)
        i += 1
    return b"".join(out)


def test_an_honest_agent_with_a_large_ima_list_still_works(tmp_path, monkeypatch):
    """The real agent (tgos attest) through the real HTTP server with a ~12 MiB IMA list (~85,000 entries, ~350x the
    largest genuine lab list) on a sealed protected boot: a signed met_on_virtual_tpm with the seal ok. A list beyond the
    evidence limit gets a clean 413 that names the IMA list, not a connection reset."""
    log_bytes, ima_bytes, pcrs, cmd = seal.protected_boot()
    ima_bytes = big_ima(ima_bytes, 12 * 1024 * 1024)
    pcrs = dict(pcrs)
    pcrs[10] = ima.parse(ima_bytes).replay_prefixes()[-1]
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=40)
    try:
        latest = ph.wire_agent(monkeypatch, tmp_path, tpm, log_bytes, pcrs, ima_bytes, seal.protected_runtime(cmd))
        assert cli.main(["attest", "--verifier", f"http://127.0.0.1:{port}", "--verifier-key", v.public_key_b64]) == 3
        r = json.loads(latest.read_text())["result"]
        assert r["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "met_on_virtual_tpm"
        assert r["boot"]["boot_seal"]["state"] == "ok" and r["quote"]["ok"]
        stored = max((v.state / "results").glob("evidence-*.json"), key=lambda p: p.stat().st_size)
        assert stored.stat().st_size > 16 * 1024 * 1024                    # the ~16 MiB evidence really went through
        # beyond the limit: refused with 413 and a reason the agent can show
        huge = big_ima(ima_bytes, 26 * 1024 * 1024)
        huge_pcrs = dict(pcrs)
        huge_pcrs[10] = ima.parse(huge).replay_prefixes()[-1]
        ph.wire_agent(monkeypatch, tmp_path, tpm, log_bytes, huge_pcrs, huge, seal.protected_runtime(cmd))
        with pytest.raises(agent.AgentError, match=r"verifier refused \(413\).*IMA measurement list"):
            agent.attest(f"http://127.0.0.1:{port}", pinned_key=v.public_key_b64)
    finally:
        httpd.shutdown()
        httpd.server_close()


def test_the_ima_entry_cap_never_refuses_a_sealable_list_that_fits_the_body_limit():
    """A genuine SHA-2 ima-ng entry (the only kind whose boot_aggregate seals) is >= 88 bytes: 4 PCR + 20 template digest
    + 4 + 'ima-ng' + 4 + (4 + 'sha256:\\0' + 32) + (4 + one-character name + NUL). The largest list that fits in the
    evidence limit (base64 = 4/3) therefore has fewer entries than MAX_IMA_ENTRIES."""
    smallest = seal.ima_entry("ima-ng", [b"sha256:\x00" + bytes(32), b"/\x00"])
    assert len(smallest) == 88
    assert (service.MAX_BODY * 3 // 4) // len(smallest) < service.MAX_IMA_ENTRIES
    minimal = struct.pack("<I", 10) + hashlib.sha1(b"").digest() + struct.pack("<I", 1) + b"a" + struct.pack("<I", 0)
    assert len(minimal) == 33                                                     # what an attacker would send
    sealed, note = service.bind_ima_pcr10(b"", b"", {"sha256": {}}, minimal * (service.MAX_IMA_ENTRIES + 1), None)
    assert sealed.state == ima.SEAL_MISSING and "too many entries" in sealed.detail


def test_the_verifier_info_reports_its_limits(live):
    _, v, port = live
    with urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/verifier", timeout=10) as resp:
        info = json.loads(resp.read())
    assert info["max_body"] == {"session_request": 1048576, "evidence": 33554432}
    assert info["max_appraisals"] == service.MAX_APPRAISALS and info["max_open_sessions"] == service.MAX_OPEN_SESSIONS


def test_lab_verifier_unit_has_a_memory_limit():
    text = (REPO / "lab" / "verifier-start.sh").read_text()
    assert "--property=MemoryMax=" in text and "--property=MemorySwapMax=0" in text
    assert "--property=Restart=on-failure" in text


# =====================================================================================================================
# PROTO-2: a result without a valid expires_at is never current
# =====================================================================================================================
def _resign(signed: dict, key: Ed25519PrivateKey, **changes) -> dict:
    out = copy.deepcopy(signed)
    for k, v in changes.items():
        if v is ...:
            out["result"].pop(k, None)
        else:
            out["result"][k] = v
    out["signature"] = _b64(key.sign(service.canonical(out["result"])))
    return out


def test_verify_result_fails_without_a_valid_expires_at(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "v", qualified_signer="enforce")
    sid, secret, _ = ph.session(v, tpm)
    signed = v.appraise(sid, ph.body(tpm, sid, derive_nonce(sid, secret)))
    pin = ["--public-key", v.public_key_b64]
    now = int(time.time())
    cases = {
        "fresh": ({}, 0, "valid until"),
        "no expires_at (older verifier)": ({"expires_at": ...}, 1, "expires_at missing: older TGOS verifiers"),
        "expires_at not a number": ({"expires_at": "tomorrow"}, 1, "no valid expires_at"),
        "expires_at a boolean": ({"expires_at": True}, 1, "no valid expires_at"),
        "no issued_at": ({"issued_at": ...}, 1, "no valid issued_at"),
        "valid for ten years": ({"expires_at": now + 10 * 365 * 86400}, 1, "implausible lifetime"),
        "expired": ({"issued_at": now - 7200, "expires_at": now - 6600}, 1, "EXPIRED"),
    }
    for name, (changes, rc, text) in cases.items():
        f = tmp_path / "r.json"
        f.write_text(json.dumps(_resign(signed, v.key, **changes)))
        assert cli.main(["verify-result", str(f)] + pin) == rc, name
        assert text in capsys.readouterr().out, name


def test_a_genuine_legacy_result_is_not_valid_forever(tmp_path, monkeypatch, capsys):
    """The skeptic's repro on genuine data: a real verifier-0.1.0 result (no expires_at), signed by the lab verifier
    key, issued 2026-12-02. Round 3: 'signature valid (pinned verifier key)', exit 0."""
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    signed = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())["last_attestation"]
    assert "expires_at" not in signed["result"] and signed["result"]["verifier"]["version"] == "0.1.0"
    f = tmp_path / "legacy.json"
    f.write_text(json.dumps(signed))
    assert cli.main(["verify-result", str(f), "--public-key", signed["verifier_public_key"]]) == 1
    out = capsys.readouterr().out
    assert "signature valid (pinned key) but the result is not current: no valid expires_at" in out
    chk = cli.describe_last_attestation(signed, signed["verifier_public_key"], None)
    assert chk["authenticated"] is True and chk["lifetime"] == "invalid" and chk["current"] is False
    assert chk["lifetime_text"].startswith("NOT CURRENT")


def test_the_dashboard_never_shows_an_expired_or_lifetime_less_result_as_current():
    st = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())
    key = Ed25519PrivateKey.generate()
    pub = _b64(key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
    now = 1796300000.0
    games = {"schema": "tgos-games/1", "profiles": {"p": {"checks": ["TPM-1"]}}, "games": [{"id": "g", "title": "G",
                                                                                             "profile": "p"}]}

    def view(**changes):
        signed = _resign(st["last_attestation"], key, **changes)
        signed["verifier_public_key"] = pub
        m = build_model(Inputs(status=st, status_source="helper", attestation=signed, games=games, now=now,
                               config=AttestationConfig(verifier_public_key=pub)))
        return m.attestation, m.games.items[0]
    a, g = view(issued_at=int(now - 60), expires_at=int(now + 540))
    assert a.current and a.lifetime == "valid" and g.attested is not None and "EXPIRED" not in a.headline
    a, g = view(issued_at=int(now - 3600), expires_at=int(now - 3000))
    assert not a.current and a.lifetime == "expired" and a.status == "warn" and "EXPIRED" in a.headline
    assert g.attested is None and a.usable and a.checks                     # still shown, as history
    for changes in ({"expires_at": ...}, {"issued_at": int(now - 60), "expires_at": "never"},
                    {"issued_at": int(now - 60), "expires_at": int(now + 86400 * 400)}):
        a, g = view(**changes)
        assert a.lifetime == "invalid" and not a.current and a.status == "fail" and "NOT CURRENT" in a.headline
        assert g.attested is None, changes


# =====================================================================================================================
# PROTO-3: the trusted status path is fixed; TGOS_RUN_DIR only behind --testing-env-run-dir, shown as untrusted
# =====================================================================================================================
def forged_status_dir(tmp_path: Path) -> Path:
    d = tmp_path / "forged"
    d.mkdir()
    st = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())
    st["meta"] = {"format": "tgos-status-snapshot/1", "generated_at": int(time.time()), "euid": 0, "error": ""}
    (d / "status.json").write_text(json.dumps(st))
    return d


def dump_model(env_extra: dict, *args: str) -> dict:
    """`python3 -I` + the packaged launcher's bootstrap, as the installed tgos-dashboard runs (skeptic's faithful repro)."""
    boot = (f"import sys; sys.path.insert(0, {str(REPO / 'src')!r}); from tgos.dashboard.__main__ import main; "
            "sys.exit(main())")
    env = {k: v for k, v in os.environ.items() if not k.startswith("PYTHON")}
    env.update(env_extra)
    out = subprocess.run([sys.executable, "-I", "-c", boot, "--dump-model", *args], capture_output=True, text=True,
                         env=env, timeout=120)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


FORGED_AT = 1234567890      # the forged snapshot's time: no snapshot that tgos-status.service writes carries it
FORGED_MARK = "zq-forged-run-dir-zq"    # written into every text of the forged folder: nothing real carries it


def test_tgos_run_dir_is_ignored_without_the_testing_flag(tmp_path):
    # The dashboard then reads this PC's own /run/tgos/status.json. A PC that runs TGOS has one, and it may say met
    # (KI-20). So the test asks whether anything of the forged folder was read, not what the verdict is.
    d = forged_status_dir(tmp_path)
    forged = json.loads((d / "status.json").read_text())
    forged["meta"].update(generated_at=FORGED_AT, kernel_release=FORGED_MARK, os=FORGED_MARK, boot_id=FORGED_MARK)
    for c in forged["checks"]:
        c["title"], c["detail"] = f"{c.get('title', '')} {FORGED_MARK}", f"{c.get('detail', '')} {FORGED_MARK}"
    (d / "status.json").write_text(json.dumps(forged))
    (d / "attest-last.json").write_text(json.dumps({"result": FORGED_MARK, "message": FORGED_MARK, "at": FORGED_AT}))
    assert FORGED_MARK not in str(tmp_path)
    m = dump_model({"TGOS_RUN_DIR": str(d)})
    plain = dump_model({"TGOS_RUN_DIR": ""})    # the same PC without TGOS_RUN_DIR
    assert FORGED_MARK not in json.dumps(m)
    assert m["source"]["kind"] in ("helper", "none") and m["source"]["path"] == "/run/tgos/status.json"
    assert (m["source"]["kind"], m["source"]["generated_at"]) == (plain["source"]["kind"], plain["source"]["generated_at"])
    assert m["source"]["generated_at"] != FORGED_AT
    if m["source"]["kind"] == "none":       # no snapshot of this PC (GitHub, the lab): then nothing may say met
        assert m["verdict"]["label"] != "MET" and not m["verdict"]["label"].startswith("MET")
    assert any("TGOS_RUN_DIR is set but ignored" in n["text"] for n in m["notices"])
    assert not any("TGOS_RUN_DIR is set but ignored" in n["text"] for n in plain["notices"])


def test_the_testing_flag_shows_tgos_run_dir_as_untrusted(tmp_path):
    d = forged_status_dir(tmp_path)
    m = dump_model({"TGOS_RUN_DIR": str(d)}, "--testing-env-run-dir")
    assert m["source"]["kind"] == "testing" and "UNTRUSTED" in m["source"]["label"]
    assert m["verdict"]["label"].startswith("UNTRUSTED TEST DATA: ") and m["verdict"]["status"] == "unknown"
    assert m["verdict"]["untrusted_source"] is True
    assert [a["id"] for a in m["actions"] if a["enabled"]] == ["refresh"]
    assert any(n["level"] == "error" and "UNTRUSTED TEST DATA" in n["text"] for n in m["notices"])


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() != 0, reason="needs root to create root/non-root files")
def test_the_status_snapshot_is_used_only_when_root_owned_and_not_writable_by_others(tmp_path, monkeypatch):
    run = tmp_path / "run-tgos"
    run.mkdir(mode=0o755)
    snap = run / "status.json"
    st = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())
    snap.write_text(json.dumps(st))
    os.chmod(snap, 0o644)
    monkeypatch.setattr(sources, "STATUS_SNAPSHOT", snap)
    monkeypatch.setattr(sources, "ATTEST_RUN", run / "attest-last.json")
    monkeypatch.setattr(sources, "ATTESTATION_LATEST", tmp_path / "none.json")
    monkeypatch.delenv("TGOS_RUN_DIR", raising=False)
    inp = sources.gather()
    assert inp.status_source == "helper" and inp.status is not None and not inp.status_refused
    os.chown(snap, 1000, 1000)                                              # written by a user
    inp = sources.gather()
    assert inp.status is None and inp.status_source == "none" and "owned by uid 1000, not root" in inp.status_refused
    m = build_model(inp)
    assert m.verdict.label == "NO DATA" and any(n.level == "error" and "Refused" in n.text for n in m.notices)
    os.chown(snap, 0, 0)
    os.chmod(snap, 0o666)                                                    # writable by everybody
    assert "writable by group or others" in sources.gather().status_refused
    os.chmod(snap, 0o644)
    os.chmod(run, 0o777)                                                     # the directory is writable by everybody
    assert "writable by group or others" in sources.gather().status_refused
    os.chmod(run, 0o755)
    snap.rename(run / "real.json")
    snap.symlink_to(run / "real.json")                                       # a symbolic link is not followed
    assert "cannot be opened safely" in sources.gather().status_refused


# =====================================================================================================================
# L1, L2 and the dashboard side of D-009
# =====================================================================================================================
def physical_result(tmp_path: Path, virtualization: str) -> dict:
    """A real verifier result for a sealed protected boot whose EK chains to a TEST-ONLY anchor classified 'physical'
    (unit test of the dashboard's physical branch; nothing here is a physical TPM)."""
    log_bytes, ima_bytes, pcrs, cmd = seal.protected_boot()
    tpm = ph.QNTPM(tmp_path / f"t-{virtualization}")
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "physical", label="TEST-ONLY anchor classified physical (unit test)")
    v = service.Verifier(trust, ph.WK, tmp_path / f"v-{virtualization}", qualified_signer="enforce")
    sid, secret, _ = ph.session(v, tpm)
    rt = dict(seal.protected_runtime(cmd), virtualization=virtualization)
    signed = v.appraise(sid, ph.body(tpm, sid, derive_nonce(sid, secret), log_bytes=log_bytes, pcrs=pcrs,
                                     ima_bytes=ima_bytes, runtime=rt))
    return signed


def test_virt1_unknown_is_not_a_virtual_platform(tmp_path):
    signed = physical_result(tmp_path, "none")
    r = signed["result"]
    virt = ph.by_id(r)["VIRT-1"]
    assert virt["status"] == "unknown" and r["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "met"
    rows = M.check_rows(r["checks"], "verifier")
    p = M.build_platform(M._by_id(rows), {})
    assert p.is_virtual is None and p.banner == "" and p.note == M.VIRT_NOT_REPORTED
    m = build_model(Inputs(attestation=signed, config=AttestationConfig(verifier_public_key=signed["verifier_public_key"]),
                           now=float(r["issued_at"]) + 5))
    a = m.attestation
    assert a.platform_virtual is None and a.headline == "MET - physical TPM" and a.status == "pass"
    assert a.virtualization_text == ("virtualization: the attester reports none (not TPM-bound, not proof of bare "
                                     "metal)") and a.virtualization_text in a.platform_text
    # a status whose rows carry the same VIRT-1 UNKNOWN: no VIRTUAL MACHINE suffix on a met verdict
    st = {"checks": r["checks"], "verdict": r["verdicts"]["eac_linux_v2_platform_requirements"]}
    m = build_model(Inputs(status=st, status_source="file", now=1.0))
    assert m.platform.is_virtual is None and "VIRTUAL" not in m.verdict.label


def test_virt1_warn_still_marks_the_platform_virtual(tmp_path):
    signed = physical_result(tmp_path, "kvm")                     # a physical TPM passed through to a VM
    r = signed["result"]
    assert ph.by_id(r)["VIRT-1"]["status"] == "warn"
    m = build_model(Inputs(attestation=signed, config=AttestationConfig(verifier_public_key=signed["verifier_public_key"]),
                           now=float(r["issued_at"]) + 5))
    a = m.attestation
    assert a.platform_virtual is True and a.status == "warn" and "reports virtualization: kvm" in a.headline
    st = {"checks": r["checks"], "verdict": r["verdicts"]["eac_linux_v2_platform_requirements"]}
    m = build_model(Inputs(status=st, status_source="file", now=1.0))
    assert m.platform.is_virtual is True and m.verdict.label.endswith("(VIRTUAL MACHINE)")
    vtpm = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())["last_attestation"]["result"]
    rows = M.check_rows(vtpm["checks"], "verifier")                # genuine vTPM result (0.1.0: VIRT-1 WARN runtime)
    assert M.build_platform(M._by_id(rows), {}).is_virtual is True


def test_attester_reported_bases_have_labels_and_legend_entries():
    for raw, label in (("attester-reported", "ATTESTER-REPORTED"),
                       ("measured+attester-reported", "MEASURED + ATTESTER-REPORTED")):
        kind, lbl, text = M.basis_info(raw)
        assert kind != "other" and lbl == label and "not bound to the tpm quote" in text.lower()
        assert "never" in text and ("add a failure" in text or "add failures" in text)
    legend = M.legend()
    assert {"ATTESTER-REPORTED", "MEASURED + ATTESTER-REPORTED"} <= {b["label"] for b in legend["basis"]}


def test_the_dashboard_takes_the_verdict_set_from_the_policy(monkeypatch):
    src = (REPO / "src" / "tgos" / "dashboard" / "model.py").read_text()
    assert "EAC_V2_CHECKS = (" not in src                           # no literal copy of the check list (D-009)
    assert M.EAC_V2_CHECKS == M.VERDICT_CHECKS
    # whatever tgos.policy.checks counts is what the dashboard shows as gating: here a policy that counts K-6 and PM-2
    real = policy_checks.eac_v2_verdict

    def d008(checks):
        v = real(checks)
        by = {c.id: c for c in checks}
        extra = [i for i in ("K-6", "PM-2") if i in by and by[i].status in ("fail", "unknown")]
        missing = [i for i in ("K-6", "PM-2") if i not in by]
        if extra or missing:
            v = dict(v, state="not_met", failing=v["failing"] + [i for i in extra if by[i].status == "fail"],
                     not_evaluated=v["not_evaluated"] + missing)
        return v
    monkeypatch.setattr(policy_checks, "eac_v2_verdict", d008)
    monkeypatch.delattr(policy_checks, "VERDICT_CHECKS", raising=False)
    gating = M.verdict_check_ids()
    assert set(gating) == set(policy_checks.EAC_V2_CHECKS) | {"K-6", "PM-2"}
    st = json.loads((FIX / "status-dash-fc45-protected-attested.json").read_text())
    st["checks"].append({"id": "PM-2", "title": "Protected Gaming Mode runtime enforcement", "status": "fail",
                         "basis": "runtime", "detail": "tgos-protected-hardening.service is masked", "remediation": "x"})
    m = build_model(Inputs(status=st, status_source="file", now=1.0))
    rows = {r.id: r for g in m.groups for r in g.rows}
    assert rows["K-6"].eac_v2 and rows["PM-2"].eac_v2 and not rows["K-7"].eac_v2
    assert "PM-2" in [r.id for r in next(g for g in m.groups if g.id == "mode").rows]
    assert {"cmdline_integrity", "enforcement"} <= {t.key for t in m.summary}
    assert next(t for t in m.summary if t.key == "enforcement").status == "fail"
    assert [p.id for p in m.problems][:1] == ["PM-2"]                 # gating failures first
    assert set(m.verdict.gating) == set(gating) and set(m.legend["gating"]["checks"]) == set(gating)
    st["checks"] = [c for c in st["checks"] if c["id"] != "PM-2"]    # a status of an older tgos: PM-2 not evaluated
    assert "PM-2" in build_model(Inputs(status=st, status_source="file", now=1.0)).verdict.not_evaluated
    monkeypatch.setattr(policy_checks, "VERDICT_CHECKS", ("TPM-1", "K-6"), raising=False)   # a named set wins
    assert M.verdict_check_ids() == ("TPM-1", "K-6")


# =====================================================================================================================
# The agent sends asdict(collect_runtime()): new RuntimeState fields reach the verifier without agent changes
# =====================================================================================================================
def test_new_runtime_state_fields_flow_from_agent_to_verifier(tmp_path, monkeypatch):
    Extended = dataclasses.make_dataclass("Extended", [("pm2_probe", "str | None", dataclasses.field(default=None))],
                                          bases=(RuntimeState,))
    tpm = ph.QNTPM(tmp_path / "t")
    v = ph.verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    seen = {}
    real_eval = service.evaluate

    def spy(mb, rt, wk, ctx):
        seen["rt"] = rt
        return real_eval(mb, rt, wk, ctx)
    monkeypatch.setattr(service, "evaluate", spy)
    monkeypatch.setattr(service, "RuntimeState", Extended)          # the verifier's RuntimeState knows the new field
    httpd, port = ph._server(service.make_handler(v), service.VerifierHTTPServer, max_threads=8)
    try:
        ph.wire_agent(monkeypatch, tmp_path, tpm, seal.raw_log("fc45-generic"), seal.quoted_pcrs("fc45-generic"),
                      seal.raw_ima("fc45-generic"))
        monkeypatch.setattr(collectors, "collect_runtime", lambda root="/": Extended(pm2_probe="reported"))
        posted = []
        real_post = agent._post
        monkeypatch.setattr(agent, "_post", lambda url, payload, timeout=60, check_listener=True: (
            posted.append(payload), real_post(url, payload, timeout, check_listener))[1])
        agent.attest(f"http://127.0.0.1:{port}", pinned_key=v.public_key_b64)
        assert posted[1]["runtime"]["pm2_probe"] == "reported"      # the agent sent asdict(collect_runtime())
        assert seen["rt"].pm2_probe == "reported"                    # the verifier kept it
    finally:
        httpd.shutdown()
        httpd.server_close()
