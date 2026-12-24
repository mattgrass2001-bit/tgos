"""Edge cases of the release criteria (docs/release-criteria-0.9.md), function by function: clocks that differ, a verifier that cannot
write, a TPM that is busy or silent, a journal that is gone. No software TPM needed; tests/test_edge_attestation.py runs the whole chain. E-350, E-351."""
from __future__ import annotations

import errno
import json
import os
import subprocess
import sys
import threading
import types
import urllib.error
import urllib.request
from pathlib import Path

import pytest
import test_dashboard_model as D
import test_ima_seal as S
import test_verifier_disk as V
from tgos import cli
from tgos.agent import agent
from tgos.dashboard import model as dash
from tgos.dashboard import sources
from tgos.policy.checks import EvalContext
from tgos.status import collectors
from tgos.verifier import service
from tgos.verifier.service import clock_note, result_lifetime

T = 1_796_300_000
RESULT = {"issued_at": T, "expires_at": T + 600}
REPO = Path(__file__).resolve().parents[1]
FILES = Path(os.environ.get("TGOS_TEST_IMAGE_FILES") or REPO / "image" / "files")


# --- clocks (D-175, KI-200) -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("now, state", [(T - 10 ** 9, "early"), (T - 301, "early"), (T - 300, "valid"), (T - 1, "valid"), (T, "valid"),
                                        (T + 600, "valid"), (T + 601, "expired"), (T + 10 ** 9, "expired")])
def test_a_result_from_the_future_is_not_valid(now, state):
    got, text = result_lifetime(RESULT, now)
    assert got == state
    if state == "early":
        assert "in the future by this machine's clock" in text and "wrong" in text


def test_an_impossible_lifetime_stays_invalid_whatever_the_clock_says():
    assert result_lifetime({"issued_at": T, "expires_at": T - 1}, T - 10 ** 6)[0] == "invalid"
    assert result_lifetime({"issued_at": T}, 0)[0] == "invalid"


@pytest.mark.parametrize("received, words", [
    (T, ""), (T + 60, ""), (T - 60, ""), (T + 61, "61 seconds ahead of"), (T + 700, "about 12 minutes ahead of"),
    (T - 7 * 3600, "about 7 hours behind"), (T - 25 * 365 * 86400, "about 25 years behind"),
    (None, ""), ("5", ""), (True, ""), (float("nan"), ""), (float("inf"), ""), (10 ** 400, "")])
def test_the_note_about_two_clocks(received, words):
    note = clock_note({"result": RESULT, "received_at": received})
    assert (words in note) if words else note == ""
    assert clock_note({"result": None, "received_at": T}) == "" and clock_note({}) == ""


def test_the_dashboard_shows_a_result_from_the_future_as_not_current():
    st = D.with_lifetime(D.status("dash-fc45-protected-attested"), issued_ago=-3600)
    att = D.make(st, source="helper", cfg=D.pinned_test_key(), now=D.NOW).attestation
    assert att.lifetime == "early" and not att.current and att.status == "warn" and "the clocks disagree" in att.headline
    assert any("date and time" in n for n in att.notes)


def test_a_verifier_session_does_not_follow_the_wall_clock(tmp_path, monkeypatch):
    """KI-201. A clock step of ten years either way changes no session; its age is counted from the machine's start."""
    tpm, v = V.make(tmp_path)
    sid, body = S.evidence_body((tpm, v), V.VM, S.raw_log(V.VM), S.quoted_pcrs(V.VM), S.raw_ima(V.VM), runtime={})
    real = service.time.time
    for step in (10 * 365 * 86400, -10 * 365 * 86400):
        monkeypatch.setattr(service.time, "time", lambda step=step: real() + step)
        v._expire()
        assert v._open_session(sid).id == sid
    uptime = service._uptime
    monkeypatch.setattr(service, "_uptime", lambda: uptime() + service.SESSION_TTL + 1)
    with pytest.raises(service.VerifierError, match="expired"):
        v._open_session(sid)
    with pytest.raises(service.VerifierError, match="expired"):
        v.appraise(sid, body)
    v._expire()
    assert not v.sessions


# --- a verifier that cannot write (KI-202) --------------------------------------------------------------------------------
@pytest.fixture
def served(tmp_path):
    tpm, v = V.make(tmp_path)
    httpd = service.VerifierHTTPServer(("127.0.0.1", 0), service.make_handler(v), max_threads=8)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()

    def post(path, doc):
        req = urllib.request.Request(f"http://127.0.0.1:{httpd.server_port}{path}", data=json.dumps(doc).encode())
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return r.status, json.loads(r.read()), r.headers
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read()), exc.headers
    yield tpm, v, post
    httpd.shutdown()
    httpd.server_close()


@pytest.mark.parametrize("damage", ["{", "a folder", "not UTF-8"])
def test_a_list_that_is_damaged_while_the_verifier_runs_is_not_laid_on_the_pc(served, monkeypatch, capsys, tmp_path, damage):
    """The PC reads which list it is and that the verifier's keeper has to repair it. The path, which can hold an account name (RB-6), is on the verifier's own output only."""
    from tgos.policy import measured
    tpm, v, post = served
    path = tmp_path / "somebody's folder" / "grub-allowlist.json"
    path.parent.mkdir()
    path.write_bytes(measured.DEFAULT_GRUB_ALLOWLIST.read_bytes())
    monkeypatch.setattr(measured, "pinned_or", lambda *a: path)
    sid, body = body_for(tpm, v)
    code, answer, _ = post(f"/v1/sessions/{sid}/evidence", body)
    assert code == 200 and str(path) not in json.dumps(answer), "control"
    path.unlink()
    path.mkdir() if damage == "a folder" else path.write_bytes(b"{" if damage == "{" else b"\xff" + measured.DEFAULT_GRUB_ALLOWLIST.read_bytes())
    capsys.readouterr()
    for _ in range(2):
        sid, body = body_for(tpm, v)
        code, answer, headers = post(f"/v1/sessions/{sid}/evidence", body)
        assert code == 503 and headers["Retry-After"] and "this verifier's list grub-allowlist.json cannot be read" in answer["error"] and "nothing about this PC" in answer["error"], answer
        assert "folder" not in json.dumps(answer), answer
    said = [line for line in capsys.readouterr().out.splitlines() if "NO PC gets a result until this list is repaired: " in line]
    assert len(said) == 1 and str(path) in said[0] and str(path) in (v.state / "audit.jsonl").read_text()
    path.rmdir() if damage == "a folder" else path.unlink()
    sid, body = body_for(tpm, v)                                            # and one that went away is missing: a result that names no path either
    code, answer, _ = post(f"/v1/sessions/{sid}/evidence", body)
    assert code == 200 and "allowlist unavailable: grub-allowlist.json (missing)" in json.dumps(answer) and "folder" not in json.dumps(answer)


def full(*_a, **_k):
    raise OSError(errno.ENOSPC, "No space left on device")


def body_for(tpm, v):
    return S.evidence_body((tpm, v), V.VM, S.raw_log(V.VM), S.quoted_pcrs(V.VM), S.raw_ima(V.VM), runtime={})


def test_a_full_disk_is_an_answer_and_never_a_result(served, monkeypatch, capfd):
    """Nothing can be written: neither the evidence, nor the audit line, nor the audit line about that."""
    tpm, v, post = served
    sid, body = body_for(tpm, v)
    monkeypatch.setattr(v, "_append", full)
    monkeypatch.setattr(v.store, "put", full)
    code, doc, headers = post(f"/v1/sessions/{sid}/evidence", body)
    assert code == 503 and "cannot record" in doc["error"] and "result" not in doc and headers["Retry-After"] == "60"
    assert "No space left on device; not recorded: error" in capfd.readouterr().err
    code, doc, _ = post("/v1/sessions/unknown/evidence", {"a": 1})      # a refusal still says why
    assert code == 400 and "unknown" in doc["error"]
    monkeypatch.undo()
    sid, body = body_for(tpm, v)
    code, doc, _ = post(f"/v1/sessions/{sid}/evidence", body)
    assert code == 200 and "result" in doc, "with room again, the verifier works without a restart"


def test_a_result_whose_audit_line_cannot_be_written_is_not_given(served, monkeypatch):
    tpm, v, post = served
    sid, body = body_for(tpm, v)
    monkeypatch.setattr(v, "_append", full)
    code, doc, _ = post(f"/v1/sessions/{sid}/evidence", body)
    assert code == 503 and "result" not in doc


def test_a_session_that_cannot_be_recorded_takes_up_no_place(tmp_path, monkeypatch):
    tpm, v = V.make(tmp_path)
    monkeypatch.setattr(v, "_append", full)
    with pytest.raises(service.VerifierStorage):
        body_for(tpm, v)
    assert not v.sessions


def test_half_an_audit_line_does_not_stay(tmp_path, monkeypatch):
    """The disk fills up in the middle of a line. The next line, once there is room, must be a record of its own."""
    _tpm, v = V.make(tmp_path)
    v._audit("first", n=1)
    real = open

    def half(path, *a, **k):
        f = real(path, *a, **k)

        class Half:
            def __enter__(self):
                return self

            def write(self, text):
                f.write(text[:7])
                f.flush()
                full()

            def __exit__(self, *exc):
                f.close()
        return Half()
    monkeypatch.setattr(service, "open", half, raising=False)
    with pytest.raises(service.VerifierStorage):
        v._audit("second", n=2)
    monkeypatch.undo()
    v._audit("third", n=3)
    assert [r["event"] for r in V.audit_records(v)] == ["first", "third"]


# --- a TPM that is busy, or silent (KI-204) -------------------------------------------------------------------------------
class Sysfs:
    """/sys/class/tpm/tpm0/pcr-sha256: `ready` says from which look on each PCR has a value."""

    def __init__(self, tmp_path, monkeypatch, ready):
        self.dir, self.ready, self.looks, self.slept = tmp_path / "tpm0", ready, {}, 0.0
        monkeypatch.setattr(collectors, "PCR_DIR", str(self.dir))
        monkeypatch.setattr(collectors, "_read", self.read)
        monkeypatch.setattr(collectors.time, "sleep", self.sleep)

    def read(self, path, binary=False):
        n = int(str(path).rsplit("/", 1)[1])
        self.looks[n] = self.looks.get(n, 0) + 1
        first = self.ready(n)
        return f"{n:064x}" if first is not None and self.looks[n] >= first else ""

    def sleep(self, seconds):
        self.slept += seconds


def test_a_busy_tpm_is_asked_again(tmp_path, monkeypatch):
    fs = Sysfs(tmp_path, monkeypatch, lambda n: 3 if n in (4, 10) else 1)
    (fs.dir / "pcr-sha256").mkdir(parents=True)
    got = collectors.read_pcrs_sysfs()
    assert set(got) == set(range(24)) and got[10] == (10).to_bytes(32, "big")
    assert fs.looks[0] == 1 and fs.looks[4] == 3 and fs.slept == 1.0


def test_a_silent_tpm_is_asked_a_few_times_only(tmp_path, monkeypatch):
    fs = Sysfs(tmp_path, monkeypatch, lambda n: None)
    (fs.dir / "pcr-sha256").mkdir(parents=True)
    assert collectors.read_pcrs_sysfs() == {} and fs.looks[0] == collectors.PCR_TRIES and fs.slept <= 2


def test_without_a_tpm_nothing_waits(tmp_path, monkeypatch):
    fs = Sysfs(tmp_path, monkeypatch, lambda n: None)
    assert collectors.read_pcrs_sysfs() == {} and fs.slept == 0


@pytest.mark.parametrize("measured, pcrs, chip, answers", [
    (object(), {0: b""}, True, True), (object(), {}, True, False), (None, {}, True, True), (None, {}, False, False)])
def test_when_the_tpm_counts_as_silent(tmp_path, monkeypatch, measured, pcrs, chip, answers):
    monkeypatch.setattr(collectors, "PCR_DIR", str(tmp_path if chip else tmp_path / "none"))
    assert collectors.tpm_answers(types.SimpleNamespace(measured=measured, pcrs=pcrs, context=EvalContext())) is answers


@pytest.mark.parametrize("answers", [True, False])
def test_without_an_event_log_one_pcr_is_read(tmp_path, monkeypatch, answers):
    """The driver keeps its entry for a TPM that hangs, so the entry alone does not say that it answers (second review of D-176, 5)."""
    fs = Sysfs(tmp_path, monkeypatch, lambda n: 1 if answers else None)
    (fs.dir / "pcr-sha256").mkdir(parents=True)
    assert collectors.tpm_answers(types.SimpleNamespace(measured=None, pcrs={}, context=EvalContext())) is answers
    assert set(fs.looks) == {0}


def test_a_result_is_not_current_while_its_tpm_is_silent():
    signed = {"result": RESULT, "boot_id": "b"}
    ok = lambda **k: cli.describe_last_attestation(signed, None, "b", T + 1, **k)   # noqa: E731
    assert ok()["lifetime"] == "valid" and "NOT CURRENT" not in ok()["lifetime_text"]
    silent = ok(tpm_answers=False)
    assert silent["current"] is False and "does not answer" in silent["lifetime_text"]


@pytest.mark.parametrize("source, answers, current", [("helper", True, True), ("helper", False, False), ("pkexec", False, False)])
def test_the_dashboard_drops_a_result_whose_tpm_is_silent(source, answers, current):
    st = D.with_lifetime(D.status("dash-fc45-protected-attested"))
    st["last_attestation_check"] = {"tpm_answers": answers}
    att = D.make(st, source=source, cfg=D.pinned_test_key(), now=D.NOW).attestation
    assert att.current is current
    assert ("the TPM does not answer now" in att.headline) is not current


# --- the maker's certificate service (KI-203) -----------------------------------------------------------------------------
def test_the_maker_s_service_has_less_time_than_the_unit(tmp_path, monkeypatch):
    seen = {}

    def run(args, **k):
        seen[args[0]] = k["timeout"]
        raise agent.subprocess.TimeoutExpired(args, k["timeout"])
    monkeypatch.setattr(agent.subprocess, "run", run)
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "none.conf")
    assert agent._online_ek_certificate(tmp_path) is None
    unit = (S.ROOT if hasattr(S, "ROOT") else collectors.Path(__file__).resolve().parents[1]) / "packaging/dashboard/tgos-attest.service"
    limit = int(next(ln for ln in unit.read_text().splitlines() if ln.startswith("TimeoutStartSec=")).split("=")[1])
    assert seen["tpm2_getekcertificate"] <= limit / 4
    assert "did not finish within 30 s" in (tmp_path / agent.NO_ONLINE_CERT).read_text()


# --- an open window (KI-205) ----------------------------------------------------------------------------------------------
def window_model(now=D.NOW, generated=D.NOW - 10, **kw):
    st = D.with_lifetime(D.status("dash-fc45-protected-attested"), **kw)
    return D.make(st, source="helper", cfg=D.pinned_test_key(), now=now, meta={"generated_at": generated})


def test_when_an_open_window_must_be_built_again():
    m = window_model(issued_ago=60)                       # expires in 540 s, stale in 890 s
    assert dash.next_change(m) == D.NOW + 540
    assert not dash.outdated(m, D.NOW, D.NOW + 540, False) and dash.outdated(m, D.NOW, D.NOW + 541, False)
    assert dash.outdated(m, D.NOW, D.NOW + 1, True), "a file of root was replaced"
    assert dash.outdated(m, D.NOW, D.NOW - 1, False), "the clock was set back"
    expired = window_model(issued_ago=700)
    assert dash.next_change(expired) == D.NOW - 10 + dash.STALE_AFTER_SECONDS
    old = window_model(issued_ago=700, generated=D.NOW - 1000)
    assert old.source.stale and dash.next_change(old) is None and not dash.outdated(old, D.NOW, D.NOW + 10 ** 6, False)


def test_the_ages_in_an_open_window_go_on():
    m = window_model(issued_ago=60)
    assert "(10 s ago)" in dash.source_text(m.source, D.NOW) and "(5 min ago)" in dash.source_text(m.source, D.NOW + 290)
    assert "(540 s left" in dash.lifetime_now(m.attestation, D.NOW) and "(40 s left" in dash.lifetime_now(m.attestation, D.NOW + 500)
    assert "EXPIRED" in dash.lifetime_now(m.attestation, D.NOW + 541)


@pytest.mark.parametrize("state, status", [("met", "warn"), ("met_on_virtual_tpm", "warn"), ("not_met", "fail")])
def test_a_verdict_of_an_old_snapshot_is_never_green_and_says_when(state, status):
    st = D.status("dash-fc45-protected-attested")
    st["verdict"]["state"] = state
    st["checks"] = [dict(c, status="pass", detail="none (bare metal)") if c["id"] == "VIRT-1" else c for c in st["checks"]]
    fresh = D.make(st, source="helper", now=D.NOW, meta={"generated_at": D.NOW - 5}).verdict
    old = D.make(st, source="helper", now=D.NOW, meta={"generated_at": D.NOW - 1000}).verdict
    assert "when last measured" not in fresh.label and old.label == fresh.label + " (when last measured)"
    assert old.status == status


def test_root_s_files_seen_from_outside(tmp_path, monkeypatch):
    names = ("STATUS_SNAPSHOT", "ATTESTATION_LATEST", "ATTEST_RUN", "ATTESTATION_CONF")
    for n in names:
        monkeypatch.setattr(sources, n, tmp_path / n)
    before = sources.root_files()
    assert before == (None,) * 4
    for n in names:
        (tmp_path / "new").write_text("{}")
        (tmp_path / "new").rename(tmp_path / n)
        now = sources.root_files()
        assert now != before, n
        before = now
    (tmp_path / "new").write_text("{}")                 # as long as before, written in the same moment: another file all the same
    (tmp_path / "new").rename(tmp_path / names[0])
    assert sources.root_files() != before and sources.root_files() == sources.root_files()


# --- the journal is gone (KI-226) -----------------------------------------------------------------------------------------
PROGRAMS = sorted(p for p in (FILES / "usr/libexec/tgos").iterdir()
                  if p.is_file() and "\ndef log(prio" in p.read_text())
LOG = """
import importlib.machinery, importlib.util, os, sys
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[2])
loader = importlib.machinery.SourceFileLoader("program", sys.argv[1])
m = importlib.util.module_from_spec(importlib.util.spec_from_loader("program", loader))
loader.exec_module(m)
m.log(4, "the first line that nobody reads")
m.log(4, "the second")
os.write(int(os.environ["SAY"]), b"the work went on")
"""


def without_a_journal(code, *argv, where):
    """Run code whose stdout nobody can write to: a full device, or a pipe whose reader has ended, as when journald died. What it has to
    say comes through a descriptor of its own."""
    r, w = os.pipe()
    say, said = os.pipe()
    os.close(r)
    out = w if where == "pipe" else os.open("/dev/full", os.O_WRONLY)
    done = subprocess.Popen([sys.executable, "-c", code, *argv], stdout=out, stderr=subprocess.PIPE, pass_fds=(said,), text=True,
                            env=os.environ | {"SAY": str(said)})
    os.close(said)
    err = done.communicate(timeout=60)[1]
    text = os.read(say, 4096).decode()
    for fd in {w, out, say}:
        os.close(fd)
    return done.returncode, text, err


@pytest.mark.parametrize("where", ["pipe", "full"])
@pytest.mark.parametrize("path", PROGRAMS, ids=lambda p: p.name)
def test_a_program_goes_on_when_its_log_cannot_be_written(path, where):
    """1.0 edge case 7.14. Before, the first line that could not be written ended the program: the measured sysctls were in force, but the
    record that says so was missing, and an update's starts were not counted."""
    rc, said, err = without_a_journal(LOG, str(path), str(REPO / "src"), where=where)
    assert (rc, said) == (0, "the work went on"), err


def test_which_programs_have_a_log():
    assert {"tgos-protected-sysctl", "tgos-failed-updates", "tgos-update-rule", "tgos-keep-version"} <= {p.name for p in PROGRAMS}


def test_the_measured_sysctls_are_put_in_force_and_recorded_without_a_journal(tmp_path):
    prog = next(p for p in PROGRAMS if p.name == "tgos-protected-sysctl")
    (tmp_path / "sys/kernel/yama").mkdir(parents=True)
    (tmp_path / "sys/kernel/yama/ptrace_scope").write_text("0\n")
    (tmp_path / "cmdline").write_text("root=x tgos.mode=protected sysctl.kernel.yama.ptrace_scope=1\n")
    code = LOG[:LOG.index("m.log(4")] + """
from pathlib import Path
t = Path(sys.argv[3])
rc = m.main(t / "cmdline", t / "sys", t / "out.json", t / "99.conf", t / "boot_id")
os.write(int(os.environ["SAY"]), str(rc).encode())
"""
    rc, said, err = without_a_journal(code, str(prog), str(REPO / "src"), str(tmp_path), where="pipe")
    assert rc == 0 and said in ("0", "1"), err
    assert json.loads((tmp_path / "out.json").read_text())["schema"] == "tgos-protected-sysctl/1"
