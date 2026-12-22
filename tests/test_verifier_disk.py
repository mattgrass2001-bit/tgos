"""The development verifier's disk use is bounded (threat model section 4.5, "fill the verifier's disk"; D-108, E-217).

Before E-217 the verifier kept every appraised evidence body (up to 32 MiB each) and every signed result in
<state>/results/ for ever, and appended a line to <state>/audit.jsonl for every refused request: one client address
stored 1.6 GiB in 30 s (evidence/fixes/round4b/protocol/psess_appraisal_load.txt). Now results/ has a size limit (the
oldest files go first, also those from before a restart), an evidence body larger than the whole limit is not kept, and
audit.jsonl is rotated at a size limit with a fixed number of old files.

The limits are read from the module (STORE_LIMIT, AUDIT_LIMIT, AUDIT_KEEP) when a Verifier is made, so these tests set
them small with monkeypatch; on the code before E-217 the constants are not read and the files grow without bound.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest
import test_ima_seal as S
from tgos import cli
from tgos.tpm import ekcert
from tgos.verifier import service

VM = "fc45-generic"
KIB = 1024


def make(tmp_path: Path, **kw):
    tpm = S.SimTPM(tmp_path)
    trust = ekcert.TrustStore()
    trust.add_file(tpm.ca_path, "virtual", label="tgos-test-anchor")
    return tpm, service.Verifier(trust, S.WK, tmp_path / "state", **kw)


def attest(tpm, v) -> dict:
    """One honest attestation of the genuine fc45-generic vector through the real Verifier."""
    sid, body = S.evidence_body((tpm, v), VM, S.raw_log(VM), S.quoted_pcrs(VM), S.raw_ima(VM), runtime={})
    signed = v.appraise(sid, body)
    assert signed["result"]["quote"]["ok"] and signed["signature"]
    return signed


def stored(v) -> dict[str, int]:
    d = v.state / "results"
    return {p.name: p.stat().st_size for p in d.iterdir()} if d.exists() else {}


def audit_records(v, event: str | None = None) -> list[dict]:
    recs = [json.loads(x) for x in (v.state / "audit.jsonl").read_text().splitlines()]
    return [r for r in recs if event is None or r["event"] == event]


def audit_files(v) -> dict[str, int]:
    return {p.name: p.stat().st_size for p in v.state.iterdir() if p.name.startswith("audit.jsonl")}


# === results/: a size limit, the oldest files first ==============================================================
def test_the_stored_results_never_grow_past_the_limit(tmp_path, monkeypatch):
    limit = 400 * KIB                               # about four attestations (evidence ~80 KB, result ~15 KB each)
    monkeypatch.setattr(service, "STORE_LIMIT", limit, raising=False)
    tpm, v = make(tmp_path)
    for _ in range(12):
        attest(tpm, v)
        assert sum(stored(v).values()) <= limit, stored(v)
    appraised = audit_records(v, "appraised")
    assert len(appraised) == 12
    names = stored(v)
    # the newest attestation is kept whole: its evidence and its signed result
    newest, oldest = appraised[-1], appraised[0]
    assert f"evidence-{newest['evidence_sha256']}.json" in names
    assert any(n.endswith(f"-{newest['session']}.json") for n in names)
    # the oldest is gone
    assert f"evidence-{oldest['evidence_sha256']}.json" not in names
    assert not any(n.endswith(f"-{oldest['session']}.json") for n in names)
    # without a limit, twelve attestations take far more than the limit: the test is not vacuous
    per_attestation = sum(names.values()) / max(1, sum(1 for n in names if n.startswith("evidence-")))
    assert 12 * per_attestation > 2 * limit


def test_the_oldest_files_go_first_also_those_from_before_a_restart(tmp_path, monkeypatch):
    limit = 400 * KIB
    monkeypatch.setattr(service, "STORE_LIMIT", limit, raising=False)
    results = tmp_path / "state" / "results"
    results.mkdir(parents=True)
    now = time.time()
    old = {"evidence-old-a.json": now - 300, "1000-old-b.json": now - 200, "evidence-old-c.json": now - 100}
    for name, when in old.items():
        (results / name).write_bytes(b"x" * (120 * KIB))
        os.utime(results / name, (when, when))
    tpm, v = make(tmp_path)                         # a restart: these 360 KiB are counted
    attest(tpm, v)
    names = stored(v)
    assert sum(names.values()) <= limit, names
    assert "evidence-old-a.json" not in names       # the oldest went first ...
    assert {"1000-old-b.json", "evidence-old-c.json"} <= set(names)   # ... and only as many as needed
    attest(tpm, v)
    names = stored(v)
    assert sum(names.values()) <= limit and not {"evidence-old-a.json", "1000-old-b.json"} & set(names), names


def test_evidence_larger_than_the_whole_limit_is_not_kept_and_evicts_nothing(tmp_path, monkeypatch):
    limit = 40 * KIB                                # below one evidence body (~80 KB), above one result (~15 KB)
    monkeypatch.setattr(service, "STORE_LIMIT", limit, raising=False)
    results = tmp_path / "state" / "results"
    results.mkdir(parents=True)
    (results / "evidence-earlier.json").write_bytes(b"x" * KIB)
    tpm, v = make(tmp_path)
    signed = attest(tpm, v)                         # the appraisal itself is not refused
    names = stored(v)
    rec = audit_records(v, "appraised")[-1]
    assert f"evidence-{rec['evidence_sha256']}.json" not in names
    assert rec.get("evidence_stored") is False
    assert "evidence-earlier.json" in names         # nothing was removed for a body that could not be kept
    assert any(n.endswith(f"-{rec['session']}.json") for n in names)   # the signed result is kept
    assert sum(names.values()) <= limit
    assert service.verify_result_signature(signed, signed["verifier_public_key"])


def test_kept_evidence_is_recorded_as_kept(tmp_path):
    tpm, v = make(tmp_path)
    attest(tpm, v)
    rec = audit_records(v, "appraised")[-1]
    assert rec["evidence_stored"] is True and f"evidence-{rec['evidence_sha256']}.json" in stored(v)


# === the store itself ===========================================================================================
def test_rewriting_a_file_is_counted_once(tmp_path):
    st = service.ResultStore(tmp_path / "r", 10 * KIB)
    assert st.put("evidence-a.json", b"a" * (4 * KIB)) and st.put("evidence-a.json", b"a" * (4 * KIB))
    assert st.used == 4 * KIB
    assert st.put("b.json", b"b" * (4 * KIB)) and st.used == 8 * KIB
    assert st.put("c.json", b"c" * (4 * KIB))       # 12 KiB > 10 KiB: the oldest, evidence-a, goes
    assert sorted(p.name for p in (tmp_path / "r").iterdir()) == ["b.json", "c.json"] and st.used == 8 * KIB


def test_a_failed_write_leaves_the_count_and_no_partial_file(tmp_path):
    st = service.ResultStore(tmp_path / "r", 10 * KIB)
    assert st.put("a.json", b"a" * KIB)
    (tmp_path / "r" / "b.json").mkdir()             # the write of b.json fails
    with pytest.raises(OSError):
        st.put("b.json", b"b" * KIB)
    assert st.used == KIB and (tmp_path / "r" / "a.json").is_file()


def test_a_file_removed_by_the_operator_does_not_stop_the_store(tmp_path):
    st = service.ResultStore(tmp_path / "r", 3 * KIB)
    for n in "abc":
        assert st.put(f"{n}.json", b"x" * KIB)
    (tmp_path / "r" / "a.json").unlink()            # gone behind the store's back
    assert st.put("d.json", b"x" * KIB)
    assert sorted(p.name for p in (tmp_path / "r").iterdir()) == ["b.json", "c.json", "d.json"]


@pytest.mark.parametrize("bad", [0, -1])
def test_a_limit_below_one_byte_is_refused(tmp_path, bad):
    with pytest.raises(ValueError):
        make(tmp_path, store_limit=bad)


# === audit.jsonl: rotated at a size limit, a fixed number of old files =========================================
def test_the_audit_log_is_rotated_and_bounded(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "AUDIT_LIMIT", 8 * KIB, raising=False)
    tpm, v = make(tmp_path)
    for i in range(2000):                           # ~700 KB of refusals without rotation
        v._audit("refused", path="/v1/sessions", client="192.0.2.1", reason=f"{i:06d} " + "x" * 300)
    keep = getattr(service, "AUDIT_KEEP", 3)
    files = audit_files(v)
    assert all(size <= 8 * KIB for size in files.values()) and sum(files.values()) <= (keep + 1) * 8 * KIB, files
    assert set(files) == {"audit.jsonl"} | {f"audit.jsonl.{n}" for n in range(1, keep + 1)}, files
    assert audit_records(v)[-1]["reason"].startswith("001999 ")   # the newest record is in audit.jsonl
    first_old = json.loads((v.state / "audit.jsonl.1").read_text().splitlines()[-1])
    assert int(first_old["reason"][:6]) < 1999                     # .1 holds the records just before it


def test_refused_requests_over_http_cannot_fill_the_disk(tmp_path, monkeypatch):
    monkeypatch.setattr(service, "AUDIT_LIMIT", 4 * KIB, raising=False)
    tpm, v = make(tmp_path)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.make_handler(v))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{httpd.server_address[1]}/v1/sessions"
        for _ in range(400):                        # each refusal writes a "refused" line of ~200-600 bytes
            req = urllib.request.Request(url, data=b'{"not": "a session request"}', method="POST",
                                         headers={"Content-Type": "application/json"})
            with pytest.raises(urllib.error.HTTPError):
                urllib.request.urlopen(req, timeout=10)
    finally:
        httpd.shutdown()
        httpd.server_close()
    keep = getattr(service, "AUDIT_KEEP", 3)
    assert len(audit_records(v, "refused")) >= 1
    assert all(size <= 4 * KIB for size in audit_files(v).values()), audit_files(v)
    assert sum(audit_files(v).values()) <= (keep + 1) * 4 * KIB, audit_files(v)


# === the limits are visible and set from the command line ======================================================
def test_the_verifier_names_its_disk_limits(tmp_path):
    tpm, v = make(tmp_path, store_limit=5 * 1024 * KIB)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.make_handler(v))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{httpd.server_address[1]}/v1/verifier", timeout=10) as r:
            info = json.loads(r.read())
    finally:
        httpd.shutdown()
        httpd.server_close()
    assert info["store_limit"] == 5 * 1024 * KIB
    assert info["audit_log"] == {"limit": service.AUDIT_LIMIT, "rotated_files_kept": service.AUDIT_KEEP}


def test_tgos_verifier_cli_sets_the_store_limit_in_mib(tmp_path, monkeypatch):
    seen = []
    monkeypatch.setattr(service, "serve", lambda v, host, port: seen.append(v))
    assert cli.main(["verifier", "--state", str(tmp_path / "st")]) == 0
    assert seen[0].store.limit == service.STORE_LIMIT == 1024 * 1024 * KIB
    assert cli.main(["verifier", "--state", str(tmp_path / "st"), "--store-limit", "64"]) == 0
    assert seen[1].store.limit == 64 * 1024 * KIB


# === review of E-217 =============================================================================================
def test_a_result_that_pushes_out_its_own_evidence_is_recorded_truthfully(tmp_path, monkeypatch):
    """RD-2: at a limit between one evidence body (~80 KB) and evidence plus result (~98 KB), the result pushes the
    evidence out. The audit must not say the evidence was kept."""
    monkeypatch.setattr(service, "STORE_LIMIT", 90 * KIB, raising=False)
    tpm, v = make(tmp_path)
    attest(tpm, v)
    rec = audit_records(v, "appraised")[-1]
    names = stored(v)
    assert f"evidence-{rec['evidence_sha256']}.json" not in names and rec["evidence_stored"] is False
    assert rec["result_stored"] is True and any(n.endswith(f"-{rec['session']}.json") for n in names)


def test_a_file_that_cannot_be_removed_stays_counted_and_the_next_oldest_goes(tmp_path):
    """RD-3: a counted file that turned into something unlink() refuses (here a directory) is skipped, not forgotten."""
    st = service.ResultStore(tmp_path / "r", 3 * KIB)
    for n in "abc":
        assert st.put(f"{n}.json", b"x" * KIB)
    (tmp_path / "r" / "a.json").unlink()
    (tmp_path / "r" / "a.json").mkdir()               # unlink() of a directory raises IsADirectoryError
    assert st.put("d.json", b"x" * KIB)                # a.json cannot go, so b.json goes
    assert sorted(p.name for p in (tmp_path / "r").iterdir()) == ["a.json", "c.json", "d.json"]
    assert st.used == 3 * KIB and next(iter(st.files)) == "a.json"   # still counted, still the oldest


def test_nothing_is_written_when_no_room_can_be_made(tmp_path):
    st = service.ResultStore(tmp_path / "r", 2 * KIB)
    assert st.put("a.json", b"x" * KIB) and st.put("b.json", b"x" * KIB)
    for n in "ab":
        (tmp_path / "r" / f"{n}.json").unlink()
        (tmp_path / "r" / f"{n}.json").mkdir()
    assert st.put("c.json", b"x" * KIB) is False
    assert not (tmp_path / "r" / "c.json").exists() and st.used == 2 * KIB


def test_one_audit_line_stays_small_whatever_a_client_sent(tmp_path):
    """RD-1: an audit field can quote client data (an EK problem names a certificate's issuer, a session request may be
    1 MiB); every field is cut."""
    tpm, v = make(tmp_path)
    v._audit("session_created", ek_problems=["no trusted issuer found for CN=" + "A" * 500_000] * 5_000,
             nested={"k" * 1000: ["v" * 1000] * 1000}, number=7)
    line = (v.state / "audit.jsonl").read_text()
    assert len(line) < 16 * KIB, len(line)
    rec = audit_records(v)[-1]
    assert rec["number"] == 7 and rec["ek_problems"][-1].startswith("... and ") and len(rec["ek_problems"]) <= 11
    assert rec["ek_problems"][0].startswith("no trusted issuer found for CN=AAA")


@pytest.mark.parametrize("bad", ["0", "-5", "x"])
def test_a_bad_store_limit_on_the_command_line_is_a_usage_error(tmp_path, monkeypatch, bad, capsys):
    """RD-4: exit 2 with a message, not a traceback."""
    monkeypatch.setattr(service, "serve", lambda v, host, port: None)
    with pytest.raises(SystemExit) as e:
        cli.main(["verifier", "--state", str(tmp_path / "st"), "--store-limit", bad])
    err = capsys.readouterr().err
    assert e.value.code == 2 and "argument --store-limit" in err, err      # a usage error that names the option ...
    assert "must be at least 1" in err or "not a whole number" in err, err  # ... and says what is wrong with the value
