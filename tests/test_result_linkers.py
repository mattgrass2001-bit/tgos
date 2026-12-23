"""E-382 (D-184, TGOS-PRIV-1): a signed result carries no value that is the same for one PC at every verifier and differs
between PCs of one build.

Before E-382 a result carried the quote's TPMS_CLOCK_INFO (the TPM's clock in milliseconds since it was last cleared, its
reset and restart counters), the boot seal's digests over PCR 0-9 and the EK certificate's subject. Two relying parties
could link a player's results through them, although each verifier names the TPM by its own pseudonym (D-123) and gets its
own AK (D-182). The verifier still checks all of it; its audit log keeps the clock and the seal for its operator. What a
result still shows about the PC that the build does not decide (the checks' evidence, the TPM's maker, model and firmware
version) is listed in D-184.

The main test is a comparison: one PC at two verifiers, and another PC of the same build (other TPM keys, clock and counters,
another firmware setting in PCR 1, so other digests over PCR 0-9). A value that is the same at both verifiers for one PC and
differs for the other PC links the first PC's results, in whatever form it is written.
"""
from __future__ import annotations

import copy
import importlib.util
import json
import re
import struct
import sys
from pathlib import Path

import pytest
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec, padding
from cryptography.x509.oid import NameOID

import test_ima_seal as seal
from test_protocol_hardening import QNTPM, _server, _tpm2b, session, verifier_for, wire_agent
from tgos import cli
from tgos.agent import agent
from tgos.eventlog import ima, tcg
from tgos.evidence import QUOTE_PCRS, REQUIRED_BOUND_PCRS
from tgos.tpm import ekcert
from tgos.tpm import structures as s
from tgos.verifier import service

ROOT = Path(__file__).resolve().parent.parent
CLOCK, RESET, RESTART = 123456789, 7, 0                     # what QNTPM's quotes carry (tests/test_protocol_hardening.py)
OTHER_CLOCK, OTHER_RESET, OTHER_RESTART = 987654321, 41, 3   # the other PC's TPM
HEX = re.compile(r"[0-9a-fA-F]{24,}")
BIG = 1 << 20

# Per verifier on a real PC but not here, where one simulated TPM has one AK for both verifiers: the AK's Name and its
# Qualified Name (D-182, tests/test_ak_per_verifier.py). Times are not a value of the PC.
NOT_HERE = (re.compile(r"^subject\.ak_name$"), re.compile(r"^quote\.qualified_signer\.(value|expected)$"),
            re.compile(r"^(issued_at|expires_at)$"))
# Values that every result of one build shares, whichever PC sent it: they name the build. The shape test below fails on
# any other long value that two verifiers see the same for one PC, so a new one has to be looked at and named here.
BUILD_WIDE = (
    # the ostree= boot checksum on the kernel command line (the build's kernel and initramfs). The words a user adds to the
    # line are the PC's own (D-184 lists them); this vector has none.
    re.compile(r"^boot\.measured_kernel_cmdline$"),
    # digests of the build's signed boot files and of the dbx list's source, in the evidence of checks
    re.compile(r"^checks\[[A-Z0-9-]+\]\.evidence\.(first_stage\.sha256|boot_path\.kernel_sha256|kernel_authenticode_sha256|"
               r"pcr9_after_kernel\[\d+\]|dbx_list\.source)$"),
)


class OtherTPM(QNTPM):
    """Another PC's TPM: its own EK and AK (a new simulated TPM), and another clock and other counters in its quotes."""

    def quote(self, nonce, pcrs, selection=QUOTE_PCRS, key=None):
        att, _ = super().quote(nonce, pcrs, selection, key)
        mine = struct.pack(">QIIB", CLOCK, RESET, RESTART, 1)
        assert att.count(mine) == 1
        att = att.replace(mine, struct.pack(">QIIB", OTHER_CLOCK, OTHER_RESET, OTHER_RESTART, 1))
        sig = (key or self.ak).sign(att, padding.PKCS1v15(), hashes.SHA256())
        return att, struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + _tpm2b(sig)


class CountingTPM(QNTPM):
    """One simulated TPM whose quotes carry the counters set in `counters` (a reset or a restart between two quotes)."""
    counters = (RESET, RESTART)

    def quote(self, nonce, pcrs, selection=QUOTE_PCRS, key=None):
        att, _ = super().quote(nonce, pcrs, selection, key)
        mine = struct.pack(">QIIB", CLOCK, RESET, RESTART, 1)
        assert att.count(mine) == 1
        att = att.replace(mine, struct.pack(">QIIB", CLOCK, *self.counters, 1))
        sig = (key or self.ak).sign(att, padding.PKCS1v15(), hashes.SHA256())
        return att, struct.pack(">HH", s.ALG_RSASSA, s.ALG_SHA256) + _tpm2b(sig)


def other_boot():
    """The genuine protected boot with another firmware setting in PCR 1 (a platform configuration flag), so the digests
    over PCR 0-9 differ; IMA's boot_aggregate and the TPM's PCRs follow."""
    log_bytes, ima_bytes, pcrs, body = seal.protected_boot()
    ev = next(e for e in tcg.parse(log_bytes).events if e.pcr == 1 and e.type == 0x0000000A)
    log2 = seal.rewrite(log_bytes, {ev.index: seal.tcg_event(1, ev.type, bytes(b ^ 0x5A for b in ev.data))})
    ima2 = seal.ima_with_boot_aggregate(ima_bytes, seal.aggregate(log2))
    pcrs2 = dict(pcrs)
    pcrs2.update({p: v for p, v in tcg.parse(log2).replay("sha256").items() if p in REQUIRED_BOUND_PCRS})
    pcrs2[10] = ima.parse(ima2).replay_prefixes()[-1]
    assert seal.aggregate(log2) != seal.aggregate(log_bytes)
    return log2, ima2, pcrs2, body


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


def verifier(tpm: QNTPM, state: Path) -> service.Verifier:
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return service.Verifier(trust, seal.WK, state)           # the boot files of the genuine vector (tests/conftest.py)


@pytest.fixture
def pcs(tmp_path):
    """Two PCs of one build, each appraised by two verifiers with their own keys and state: [[(v, result) at A, at B],
    [the other PC's]]. Not module-scoped: tests/conftest.py adds the vector's boot files to K-10's list for each test."""
    out = []
    for name, tpm, boot in (("pc1", QNTPM(tmp_path / "t1"), seal.protected_boot()),
                            ("pc2", OtherTPM(tmp_path / "t2"), other_boot())):
        log_bytes, ima_bytes, pcrs, body = boot
        row = []
        for vname in ("a", "b"):
            v = verifier(tpm, tmp_path / f"{name}-{vname}")
            res = seal.appraise((tpm, v), "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=seal.protected_runtime(body))
            assert seal.state(res) == "met_on_virtual_tpm", (name, seal.state(res))
            row.append((v, res))
        out.append(row)
    return out


def test_no_value_that_differs_between_two_pcs_is_the_same_at_two_verifiers(pcs):
    (_, a1), (_, b1) = pcs[0]
    (_, a2), _ = pcs[1]
    l_a1, l_b1, l_a2 = dict(leaves(a1)), dict(leaves(b1)), dict(leaves(a2))
    linkers = sorted(p for p in l_a1 if p in l_b1 and l_a1[p] == l_b1[p] and l_a2.get(p, object()) != l_a1[p]
                     and not any(r.search(p) for r in NOT_HERE))
    assert linkers == [], [(p, str(l_a1[p])[:80]) for p in linkers]
    assert a1["subject"]["ek_pseudonym"] != b1["subject"]["ek_pseudonym"]          # per verifier (D-123)


def test_the_two_pcs_really_differ_in_what_the_result_used_to_show(pcs):
    """A positive control: the comparison above has something to find (the audit records differ between the PCs)."""
    (v1, r1), _ = pcs[0]
    (v2, r2), _ = pcs[1]
    a1, a2 = appraised(v1, r1["session_id"]), appraised(v2, r2["session_id"])
    assert a1["quote_clock"]["clock"] == CLOCK and a2["quote_clock"]["clock"] == OTHER_CLOCK
    assert a1["boot_seal"]["boot_aggregate"] != a2["boot_seal"]["boot_aggregate"]
    assert r1["subject"]["ek_pseudonym"] != r2["subject"]["ek_pseudonym"]


def test_the_signed_result_carries_no_clock_and_no_counter(pcs):
    for row in pcs:
        for _, res in row:
            assert "clock" not in res["quote"] and re.fullmatch(r"[0-9a-f]{32}", res["quote"]["counters_tag"]), res["quote"]
            text = json.dumps(res)
            for n in (CLOCK, OTHER_CLOCK):
                assert not re.search(rf"(?<![0-9]){n}(?![0-9])", text), "the TPM's clock is in the signed result"
            assert "restart_count" not in text and "reset_count" not in text


def test_the_signed_result_keeps_the_seal_s_state_and_not_its_digests(pcs):
    for row in pcs:
        for v, res in row:
            shown = res["boot"]["boot_seal"]
            assert set(shown) == {"state", "detail", "algorithm", "ima_entries_bound"}, shown
            assert shown["state"] == "ok" and shown["ima_entries_bound"], shown
            kept = appraised(v, res["session_id"])["boot_seal"]
            digests = [kept[k] for k in ("boot_aggregate", "replayed_pcr0_9", "tpm_pcr0_9") if kept[k]]
            assert len(digests) >= 2 and all(re.fullmatch(r"[0-9a-f]{64}", d) for d in digests), kept
            text = json.dumps(res).lower()
            assert not [d for d in digests if d[:12] in text], "a digest over PCR 0-9 is in the signed result"


def test_the_verifier_s_audit_log_keeps_the_whole_seal_and_clock_for_its_operator(pcs):
    for row, clock in zip(pcs, ((CLOCK, RESET, RESTART), (OTHER_CLOCK, OTHER_RESET, OTHER_RESTART))):
        for v, res in row:
            rec = appraised(v, res["session_id"])
            assert rec["quote_clock"] == dict(zip(("clock", "reset_count", "restart_count"), clock), safe=True)
            sl = rec["boot_seal"]
            assert sl["state"] == "ok" and sl["boot_aggregate"] == sl["replayed_pcr0_9"], sl
            assert sl["algorithm"] == res["boot"]["boot_seal"]["algorithm"]


def test_two_verifiers_see_no_long_value_of_one_pc_but_the_build_s(pcs):
    """The shape test: a long hex text or a large number that is the same at both verifiers names the build (BUILD_WIDE),
    also where the other PC has the same value."""
    (_, a), (_, b) = pcs[0]
    la, lb = dict(leaves(a)), dict(leaves(b))
    shared = sorted(p for p in la.keys() & lb.keys() if la[p] == lb[p] and high_entropy(la[p])
                    and not any(r.search(p) for r in BUILD_WIDE + NOT_HERE))
    assert shared == [], shared


def test_the_build_wide_exceptions_are_all_seen(pcs):
    """Each exception still names a value in these results, so none of them stays behind after its field goes away."""
    paths = [p for p, _ in leaves(pcs[0][0][1])]
    for r in BUILD_WIDE:
        assert any(r.search(p) for p in paths), r.pattern


# --- a reset or restart of the TPM, as one relying party sees it ------------------------------------------------------
def test_one_verifier_s_tag_of_the_counters_changes_with_a_tpm_reset_or_restart(tmp_path):
    """quote.counters_tag: the same for two results of one start at one verifier, another after a TPM reset or a resume
    (a relying party can watch for one during a game session, threat model: S3-resume PCR reset)."""
    tpm = CountingTPM(tmp_path / "t")
    log_bytes, ima_bytes, pcrs, body = seal.protected_boot()
    v = verifier(tpm, tmp_path / "v")
    tags = {}
    for counters in ((RESET, RESTART), (RESET, RESTART), (RESET, RESTART + 1), (RESET + 1, 0)):
        tpm.counters = counters
        res = seal.appraise((tpm, v), "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=seal.protected_runtime(body))
        assert seal.state(res) == "met_on_virtual_tpm"
        tag = res["quote"]["counters_tag"]
        assert re.fullmatch(r"[0-9a-f]{32}", tag), tag
        tags.setdefault(counters, set()).add(tag)
    assert all(len(t) == 1 for t in tags.values()), tags                    # one start, one tag
    assert len({next(iter(t)) for t in tags.values()}) == 3, tags           # a restart or a reset, another tag


def test_two_verifiers_tags_of_one_tpm_differ_and_name_nothing_else(pcs):
    (va, a), (vb, b) = pcs[0]
    assert a["quote"]["counters_tag"] != b["quote"]["counters_tag"]
    assert a["quote"]["counters_tag"] not in (a["subject"]["ek_pseudonym"], b["subject"]["ek_pseudonym"])
    # the tag is the verifier's own: another verifier's key gives another tag for the same counters
    clock = type("C", (), {"reset_count": RESET, "restart_count": RESTART})()
    assert va.counters_tag(a["subject"]["ek_pseudonym"], clock) == a["quote"]["counters_tag"]
    assert vb.counters_tag(a["subject"]["ek_pseudonym"], clock) != a["quote"]["counters_tag"]


# --- the EK certificate's chain ------------------------------------------------------------------------------------------
def test_a_device_s_own_ek_subject_is_in_no_result(tmp_path, monkeypatch):
    """A maker may write a serial number into the EK certificate's subject (the simulated TPM's is empty)."""
    real = x509.CertificateBuilder.subject_name
    unique = x509.Name([x509.NameAttribute(NameOID.SERIAL_NUMBER, "PC-SERIAL-0042")])
    monkeypatch.setattr(x509.CertificateBuilder, "subject_name", lambda self, n: real(self, unique if not list(n) else n))
    tpm = QNTPM(tmp_path / "t")
    monkeypatch.undo()
    assert "PC-SERIAL-0042" in x509.load_der_x509_certificate(tpm.ek_cert_der).subject.rfc4514_string()
    log_bytes, ima_bytes, pcrs, body = seal.protected_boot()
    res = seal.appraise((tpm, verifier(tpm, tmp_path / "v")), "fc45-generic", log_bytes, pcrs, ima_bytes,
                        runtime=seal.protected_runtime(body))
    assert res["platform"]["tpm_trust"] == "virtual", res["platform"]
    assert res["platform"]["ek_chain"][0] == ekcert.EK_SHOWN, res["platform"]["ek_chain"]
    assert "PC-SERIAL-0042" not in json.dumps(res)


def _cert(subject: str) -> x509.Certificate:
    import datetime as dt
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)])
    t = dt.datetime(2026, 1, 1, tzinfo=dt.timezone.utc)
    return (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(1)
            .not_valid_before(t).not_valid_after(t + dt.timedelta(days=9)).sign(key, hashes.SHA256()))


def test_only_the_trust_set_s_own_cas_are_shown_by_name():
    leaf, published, supplied = _cert("ek"), _cert("Maker EK CA"), _cert("DICE layer of device 0042")
    store = ekcert.TrustStore()
    store.intermediates.append(published)
    shown = ekcert.shown_chain([leaf, published, supplied], store)
    assert shown == [ekcert.EK_SHOWN, published.subject.rfc4514_string(), ekcert.TPM_CA_SHOWN], shown
    # another certificate with the subject of a published CA is still the TPM's own
    assert ekcert.shown_chain([leaf, _cert("Maker EK CA")], store) == [ekcert.EK_SHOWN, ekcert.TPM_CA_SHOWN]


# --- what the agent saves and prints -------------------------------------------------------------------------------------
@pytest.fixture
def live(tmp_path):
    tpm = QNTPM(tmp_path / "t")
    v = verifier_for(tpm, tmp_path / "state", qualified_signer="enforce")
    httpd, port = _server(service.make_handler(v), service.VerifierHTTPServer, max_threads=40)
    yield tpm, v, f"http://127.0.0.1:{port}"
    httpd.shutdown()
    httpd.server_close()


def test_the_result_that_is_saved_and_printed_carries_no_clock(live, tmp_path, monkeypatch, capsys):
    """`tgos attest --json` prints what a launcher or a player hands to a relying party (`tgos verify-result FILE`), and
    latest.json may be handed on too: the agent adds no clock of its own quote to either, and prints no boot_id."""
    tpm, v, url = live
    log_bytes, ima_bytes, pcrs, cmd = seal.protected_boot()
    latest = wire_agent(monkeypatch, tmp_path, tpm, log_bytes, pcrs, ima_bytes, seal.protected_runtime(cmd))
    capsys.readouterr()
    assert cli.main(["attest", "--verifier", url, "--verifier-key", v.public_key_b64, "--json"]) == 3
    out = capsys.readouterr().out          # the verifier's access lines come first: it runs in this process
    start = out.index("{\n")
    shown, end = json.JSONDecoder().raw_decode(out, start)
    printed = out[start:end]
    for text in (latest.read_text(), printed):
        assert not re.search(rf"(?<![0-9]){CLOCK}(?![0-9])", text)
        assert "restart_count" not in text and "reset_count" not in text and "quote_clock" not in text
    saved = json.loads(latest.read_text())
    assert saved["authenticated"] is True and shown["authenticated"] is True
    # the start's boot_id and the PC's time of arrival stay in latest.json for `tgos status` and the dashboard
    assert saved["boot_id"] == agent.current_boot_id() and isinstance(saved["received_at"], int)
    assert "boot_id" not in shown and "received_at" not in shown, sorted(shown)
    assert shown["result"] == saved["result"] and shown["signature"] == saved["signature"]
    assert shown["verifier_url"] == url and shown["agent_check"] == "authenticated"
    assert service.verify_result_signature(shown, v.public_key_b64)


@pytest.mark.parametrize("later", [False, True])
def test_the_dashboard_tells_a_result_of_this_start_by_the_boot_id(later):
    """A result without the reset counter (D-184): the dashboard compares the boot_id that the agent saved with this
    start's, which the root helper reads. A guard: it passes on the code before E-382 too."""
    import test_dashboard_model as D
    st = copy.deepcopy(D.status("dash-fc45-protected-attested"))
    del st["last_attestation"]["result"]["quote"]["clock"]
    st["last_attestation"]["boot_id"] = "boot-of-the-result"
    st = D.with_lifetime(st)               # re-signed with the dashboard tests' throwaway key
    meta = {"boot_id": "another-boot" if later else "boot-of-the-result"}
    a = D.make(st, source="helper", meta=meta, cfg=D.pinned_test_key()).attestation
    assert a.usable and a.signature == "valid" and a.same_boot is (not later), a.freshness_text
    assert "boot_id" in a.freshness_text and ("PREVIOUS BOOT" in a.freshness_text) is later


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
    doc = {"result": {"session_id": "s1", "quote": {"clock": {"clock": 5}}}}
    audit = _audit(tmp_path, {"event": "appraised", "session": "s0", "quote_clock": {"clock": 10}},
                   {"event": "appraised", "session": "s1", "quote_clock": {"clock": 20}},
                   {"event": "refused", "session": "s1"})
    assert ph.tpm_clock(doc, audit) == 20


def test_p04_falls_back_to_an_older_verifier_s_result(tmp_path):
    ph = _physical()
    old = {"result": {"session_id": "s1", "quote": {"clock": {"clock": 30, "reset_count": 7}}}}
    assert ph.tpm_clock(old, tmp_path / "missing.jsonl") == 30
    new = {"result": {"session_id": "s1", "quote": {"ok": True}}}
    assert ph.tpm_clock(new, _audit(tmp_path, {"event": "appraised", "session": "s2", "quote_clock": {"clock": 9}})) is None
    assert ph.tpm_clock({"result": {"session_id": "s1", "quote": {"clock": {"clock": True}}}}, tmp_path / "x") is None


# --- the VM suite's P-04 too: 0.1.9's first full run stopped there, `KeyError: 'clock'` ---------------------------------
def _cases():
    sys.path.insert(0, str(ROOT / "tests" / "system"))
    from securitysuite import cases
    return cases


def test_the_vm_suite_s_p04_finds_the_clock_of_a_real_result(tmp_path):
    """The real verifier's signed results and its real audit log, not records made up here."""
    cases = _cases()
    tpm = CountingTPM(tmp_path / "t")
    v = verifier(tpm, tmp_path / "v")
    log_bytes, ima_bytes, pcrs, body = seal.protected_boot()
    docs = [{"result": seal.appraise((tpm, v), "fc45-generic", log_bytes, pcrs, ima_bytes, runtime=seal.protected_runtime(body))} for _ in (1, 2)]
    want = {"clock": CLOCK, "reset_count": RESET, "restart_count": RESTART}
    audit = v.state / "audit.jsonl"
    for d in docs:
        assert "clock" not in d["result"]["quote"]
        assert {k: cases.quote_clock(d, audit)[k] for k in want} == want
    audit.rename(audit.with_name("audit.jsonl.1"))                          # rotated between the attestation and the look
    assert cases.quote_clock(docs[0], audit)["clock"] == CLOCK
    audit.with_name("audit.jsonl.1").unlink()
    assert cases.quote_clock(docs[0], audit) == {}
    assert cases.quote_clock({"result": {"session_id": "s", "quote": {"clock": want}}}, audit) == want       # a verifier before E-382


@pytest.mark.parametrize("limit, broken", [(30, False), (60, False), (30, True)])
def test_p04_waits_for_the_answer_limit_and_a_verifier_without_one_does_not_pass(tmp_path, monkeypatch, limit, broken):
    """P-04's wait and words against the real verifier with the clock moved. After 125 s, as before, the session's own end gives the refusal, and a limit that does not
    work passed too."""
    tpm = CountingTPM(tmp_path / "t")
    v = verifier(tpm, tmp_path / "v")
    v.answer_limit = limit
    sess = session(v, tpm)[2]
    seconds, words = _cases().answer_limit({"steps": [{"step": "create session"}, {"step": "prepared session", "expires_in": sess["expires_in"]}]})
    assert seconds == limit
    if broken:
        v.answer_limit = 10 ** 9
    now = service._uptime() + seconds + 5
    monkeypatch.setattr(service, "_uptime", lambda: now)
    if broken:
        assert v._open_session(sess["session_id"])                         # accepted, so P-04 fails
        monkeypatch.setattr(service, "_uptime", lambda: now + 90)          # and 125 s after the start the words are others
    with pytest.raises(service.VerifierError) as e:
        v._open_session(sess["session_id"])
    assert (words in str(e.value)) is (not broken)
    assert _cases().answer_limit({"steps": [{"expires_in": 120}]}) == _cases().answer_limit({}) == (120, "expired or already used session")


def test_the_vm_suite_s_p04_judges_the_two_attestations():
    cases = _cases()
    one = {"session_id": "a", "verdict": "met_on_virtual_tpm", "tpm_clock_ms": 10, "reset_count": 7, "restart_count": 0, "counters_tag": "t"}
    two = {**one, "session_id": "b", "tpm_clock_ms": 20}
    assert cases.fresh_run_problems([one, two]) == []
    for change, word in (({"verdict": "not_met"}, "not met_on_virtual_tpm"), ({"verdict": "met"}, "not met_on_virtual_tpm"), ({"session_id": "a"}, "session reused"),
                         ({"tpm_clock_ms": None}, "neither in"), ({"reset_count": None}, "neither in"), ({"tpm_clock_ms": 10}, "not monotonic"),
                         ({"reset_count": 8}, "not monotonic"), ({"counters_tag": "u"}, "counters_tag differs")):
        probs = cases.fresh_run_problems([one, {**two, **change}])
        assert len(probs) == 1 and word in probs[0], (change, probs)
    assert cases.fresh_run_problems([one, {**two, "restart_count": 1, "counters_tag": "u"}]) == []          # a resume from sleep in between
