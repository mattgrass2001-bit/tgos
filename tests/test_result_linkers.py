"""E-382 (D-184, TGOS-PRIV-1): what a signed result keeps of the quote's clock and of the boot seal.

The TPM's clock (milliseconds since the TPM was last cleared), its restart counter and the boot seal's digests over PCR 0-9
are the same for one PC at every verifier at the same moment (the digests from start to start, while the firmware and its
settings stay), and they differ between PCs of one build. Two relying parties could link a player's results through them,
although each verifier names the TPM by its own pseudonym (D-123) and each verifier gets its own AK (D-182). The signed
result keeps the reset counter (the dashboard tells a result of this start from an older one with it) and the seal's state;
the verifier's audit log keeps the rest for its operator, and the agent keeps its own quote's clock next to the result.
"""
from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

import test_ima_seal as seal
from test_protocol_hardening import QNTPM, _server, verifier_for, wire_agent
from tgos import cli
from tgos.agent import agent
from tgos.tpm import ekcert
from tgos.verifier import service

ROOT = Path(__file__).resolve().parent.parent
CLOCK, RESET, RESTART = 123456789, 7, 0          # what QNTPM's quotes carry (tests/test_protocol_hardening.py)
HEX = re.compile(r"[0-9a-fA-F]{24,}")
BIG = 1 << 20

# Values that every result of one build shares, whichever PC sent it: they name the build, not the PC. The test below fails
# on any other value that two verifiers see the same for one PC, so a new one has to be looked at and named here.
BUILD_WIDE = (
    # the ostree= boot checksum on the kernel command line: the build's kernel and initramfs (KI-157 shows UUIDs as <uuid>)
    re.compile(r"^boot\.measured_kernel_cmdline$"),
    # digests of the build's signed boot files and of the dbx list's source, in the evidence of checks
    re.compile(r"^checks\[[A-Z0-9-]+\]\.evidence\.(first_stage\.sha256|boot_path\.kernel_sha256|kernel_authenticode_sha256|"
               r"pcr9_after_kernel\[\d+\]|dbx_list\.source)$"),
)
# Per verifier on a real PC but not in this test, whose simulated TPM has one AK for both verifiers: the AK's Name and its
# Qualified Name (D-182, tests/test_ak_per_verifier.py). Times are not a value of the PC.
NOT_HERE = (re.compile(r"^subject\.ak_name$"), re.compile(r"^quote\.qualified_signer\.(value|expected)$"),
            re.compile(r"^(issued_at|expires_at)$"))


def leaves(value, path: str = ""):
    """(path, value) of every leaf; a check's items are named by its id, not by their place in the list."""
    if isinstance(value, dict):
        for k, v in value.items():
            yield from leaves(v, f"{path}.{k}" if path else str(k))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            name = v.get("id") if path == "checks" and isinstance(v, dict) else i
            yield from leaves(v, f"{path}[{name}]")
    else:
        yield path, value


def high_entropy(value) -> bool:
    if isinstance(value, bool):
        return False
    if isinstance(value, int):
        return abs(value) >= BIG
    return isinstance(value, str) and bool(HEX.search(value))


def appraised(v: service.Verifier, sid: str) -> dict:
    for line in reversed((v.state / "audit.jsonl").read_text().splitlines()):
        rec = json.loads(line)
        if rec["event"] == "appraised" and rec["session"] == sid:
            return rec
    raise AssertionError(f"no appraised record for {sid}")


@pytest.fixture
def two(tmp_path):
    """One simulated TPM, two verifiers with their own keys and state, one genuine protected start sent to each. (Not
    module-scoped: tests/conftest.py adds the vector's boot files to K-10's list for each test.)"""
    work = tmp_path
    tpm = QNTPM(work / "t")
    log_bytes, ima_bytes, pcrs, body = seal.protected_boot()
    out = []
    for name in ("a", "b"):
        trust = ekcert.TrustStore()
        trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
        v = service.Verifier(trust, seal.WK, work / name)      # the boot files of the genuine vector (tests/test_ima_seal.py)
        res = seal.appraise((tpm, v), "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=seal.protected_runtime(body))
        assert seal.state(res) == "met_on_virtual_tpm", seal.state(res)
        out.append((v, res))
    return out


def test_the_signed_result_keeps_the_reset_counter_and_not_the_clock(two):
    for v, res in two:
        assert res["quote"]["clock"] == {"reset_count": RESET, "safe": True}, res["quote"]["clock"]
        text = json.dumps(res)
        assert not re.search(rf"(?<![0-9]){CLOCK}(?![0-9])", text), "the TPM's clock is in the signed result"
        assert "restart_count" not in text


def test_the_signed_result_keeps_the_seal_s_state_and_not_its_digests(two):
    for v, res in two:
        shown = res["boot"]["boot_seal"]
        assert set(shown) == {"state", "detail", "algorithm", "ima_entries_bound"}, shown
        assert shown["state"] == "ok" and shown["ima_entries_bound"], shown
        kept = appraised(v, res["session_id"])["boot_seal"]
        digests = [kept[k] for k in ("boot_aggregate", "replayed_pcr0_9", "tpm_pcr0_9") if kept[k]]
        assert len(digests) >= 2 and all(re.fullmatch(r"[0-9a-f]{64}", d) for d in digests), kept
        text = json.dumps(res).lower()
        assert not [d for d in digests if d in text], "a digest over PCR 0-9 is in the signed result"
        assert not HEX.search(shown["detail"]), shown["detail"]


def test_the_verifier_s_audit_log_keeps_the_whole_seal_and_clock_for_its_operator(two):
    for v, res in two:
        rec = appraised(v, res["session_id"])
        assert rec["quote_clock"] == {"clock": CLOCK, "reset_count": RESET, "restart_count": RESTART, "safe": True}
        s = rec["boot_seal"]
        assert s["state"] == "ok" and s["boot_aggregate"] == s["replayed_pcr0_9"], s
        assert s["algorithm"] == res["boot"]["boot_seal"]["algorithm"]


def test_two_verifiers_see_no_value_of_the_pc_that_names_it_among_pcs_of_one_build(two):
    (_, a), (_, b) = two
    la, lb = dict(leaves(a)), dict(leaves(b))
    shared = sorted(p for p in la.keys() & lb.keys()
                    if la[p] == lb[p] and high_entropy(la[p])
                    and not any(r.search(p) for r in BUILD_WIDE + NOT_HERE))
    assert shared == [], shared
    # and the two verifiers name the TPM differently (D-123)
    assert a["subject"]["ek_pseudonym"] != b["subject"]["ek_pseudonym"]


def test_the_build_wide_exceptions_are_all_seen(two):
    """Each exception still names a value in these results, so none of them stays behind after its field goes away."""
    paths = [p for p, _ in leaves(two[0][1])]
    for r in BUILD_WIDE:
        assert any(r.search(p) for p in paths), r.pattern


@pytest.mark.parametrize("later", [0, 1])
def test_the_dashboard_still_tells_a_result_of_this_start_from_an_older_one(later):
    """The dashboard compares the signed reset counter with this start's (D-175), which a result of E-382 still has. A
    guard (it passes on the code before E-382 too): a result without the clock still works."""
    import copy

    import test_dashboard_model as D
    st = copy.deepcopy(D.status("dash-fc45-protected-attested"))
    clock = st["last_attestation"]["result"]["quote"]["clock"]
    st["last_attestation"]["result"]["quote"]["clock"] = {"reset_count": clock["reset_count"], "safe": clock["safe"]}
    st = D.with_lifetime(st)               # re-signed with the dashboard tests' throwaway key
    a = D.make(st, source="helper", meta={"tpm_clock": {"reset_count": clock["reset_count"] + later}},
               cfg=D.pinned_test_key()).attestation
    assert a.usable and a.signature == "valid" and a.same_boot is (later == 0), a.freshness_text
    assert ("PREVIOUS BOOT" in a.freshness_text) is bool(later)


# --- the agent keeps its own quote's clock, unsigned, next to the result ------------------------------------------------
@pytest.fixture
def live(tmp_path):
    tpm = QNTPM(tmp_path / "t")
    v = verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    httpd, port = _server(service.make_handler(v), service.VerifierHTTPServer, max_threads=40)
    yield tpm, v, f"http://127.0.0.1:{port}"
    httpd.shutdown()
    httpd.server_close()


def test_the_agent_keeps_its_own_quote_s_clock_next_to_the_result(live, tmp_path, monkeypatch, capsys):
    tpm, v, url = live
    log_bytes, ima_bytes, pcrs, cmd = seal.protected_boot()
    latest = wire_agent(monkeypatch, tmp_path, tpm, log_bytes, pcrs, ima_bytes, seal.protected_runtime(cmd))
    assert cli.main(["attest", "--verifier", url, "--verifier-key", v.public_key_b64]) == 3
    saved = json.loads(latest.read_text())
    assert saved["quote_clock"] == {"clock": CLOCK, "reset_count": RESET, "restart_count": RESTART, "safe": True}
    assert saved["result"]["quote"]["clock"] == {"reset_count": RESET, "safe": True}
    assert saved["authenticated"] is True


def test_the_agent_s_clock_comes_from_its_own_quote_never_from_the_verifier(live, tmp_path, monkeypatch):
    """A verifier's answer that claims another clock changes nothing: the agent reads the quote it made."""
    tpm, v, url = live
    log_bytes, ima_bytes, pcrs, cmd = seal.protected_boot()
    latest = wire_agent(monkeypatch, tmp_path, tpm, log_bytes, pcrs, ima_bytes, seal.protected_runtime(cmd))
    real = agent._post

    def post(url_, payload, **kw):
        out = real(url_, payload, **kw)
        if url_.endswith("/evidence") and isinstance(out, dict):
            out["quote_clock"] = {"clock": 1, "reset_count": 1, "restart_count": 1, "safe": False}
        return out
    monkeypatch.setattr(agent, "_post", post)
    agent.attest(url, pinned_key=v.public_key_b64)
    assert json.loads(latest.read_text())["quote_clock"]["clock"] == CLOCK


@pytest.mark.parametrize("msg", [b"", b"\x00" * 10, b"\xff\x54\x43\x47" + b"\x00" * 3])
def test_a_quote_the_agent_cannot_read_gives_no_clock_and_no_exception(msg):
    assert agent.quote_clock(msg) is None


def test_the_agent_reads_every_field_of_a_quote_s_clock(tmp_path):
    tpm = QNTPM(tmp_path / "t")
    msg, _ = tpm.quote(b"n" * 32, seal.quoted_pcrs("fc45-generic"))
    assert agent.quote_clock(msg) == {"clock": CLOCK, "reset_count": RESET, "restart_count": RESTART, "safe": True}


# --- the lab's P-04 reads the clock where it now is ---------------------------------------------------------------------
def _physical():
    spec = importlib.util.spec_from_file_location("physical_under_test", ROOT / "lab" / "suite" / "physical.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def _audit(tmp_path: Path, *records) -> Path:
    p = tmp_path / "audit.jsonl"
    p.write_text("".join(json.dumps(r) + "\n" for r in records))
    return p


def test_p04_takes_the_clock_from_the_verifier_s_audit_record_of_the_session(tmp_path):
    ph = _physical()
    doc = {"result": {"session_id": "s1", "quote": {"clock": {"reset_count": 7, "safe": True}}},
           "quote_clock": {"clock": 5}}
    audit = _audit(tmp_path, {"event": "appraised", "session": "s0", "quote_clock": {"clock": 10}},
                   {"event": "appraised", "session": "s1", "quote_clock": {"clock": 20}},
                   {"event": "refused", "session": "s1"})
    assert ph.tpm_clock(doc, audit) == 20


def test_p04_falls_back_to_an_older_verifier_s_result_then_to_the_agent(tmp_path):
    ph = _physical()
    old = {"result": {"session_id": "s1", "quote": {"clock": {"clock": 30, "reset_count": 7}}}, "quote_clock": {"clock": 5}}
    assert ph.tpm_clock(old, tmp_path / "missing.jsonl") == 30
    new = {"result": {"session_id": "s1", "quote": {"clock": {"reset_count": 7}}}, "quote_clock": {"clock": 5}}
    assert ph.tpm_clock(new, _audit(tmp_path, {"event": "appraised", "session": "s2", "quote_clock": {"clock": 9}})) == 5
    assert ph.tpm_clock({"result": {"session_id": "s1"}}, tmp_path / "missing.jsonl") is None
    assert ph.tpm_clock({"result": {"session_id": "s1"}, "quote_clock": {"clock": True}}, tmp_path / "x") is None
