"""Edge cases of the release criteria, sections 6, 7, 8 and 11 (docs/release-criteria-0.9.md): the TPM, Protected Gaming Mode's
checks, the verifier and combined failures, run with the real programs and a software TPM (tests/softpc.py). E-350, E-351.

Each test names its case. The verdict of such a PC is never better than met_on_virtual_tpm: its TPM is a software one, and says so."""
from __future__ import annotations

import base64
import contextlib
import http.server
import json
import os
import shutil
import subprocess
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

import softpc

pytestmark = pytest.mark.skipif(bool(softpc.missing_programs()), reason=f"not installed: {', '.join(softpc.missing_programs())}")

DAY = 86400
YEAR = 365 * DAY
VIRTUAL = "met_on_virtual_tpm"


class Network:
    """What lies between the agent and the verifier. `before(path, body)` runs when a request has arrived, `after(path, body)` when the
    verifier has answered it; either can return "cut": the connection ends there, and the agent hears nothing."""

    def __init__(self, target: str):
        self.target, self.before, self.after, self.seen = target, lambda p, b: None, lambda p, b: None, []
        net = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                net.seen.append((self.path, body))
                if net.before(self.path, body) == "cut":
                    return
                code, answer = net.send(self.path, body)
                if net.after(self.path, body) == "cut":
                    return
                self.send_response(code)
                self.send_header("Content-Length", str(len(answer)))
                self.end_headers()
                self.wfile.write(answer)

            def log_message(self, *a):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def send(self, path: str, body: bytes) -> tuple[int, bytes]:
        req = urllib.request.Request(self.target + path, data=body, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                return r.status, r.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.read()


@pytest.fixture(scope="module")
def maker(tmp_path_factory):
    return softpc.Maker(tmp_path_factory.mktemp("maker") / "ca")


@pytest.fixture
def pcs(tmp_path, maker):
    made = []

    def new(vector="tgos-0.1.8-protected"):
        pc = softpc.SoftPC(tmp_path / f"pc{len(made)}", maker, vector).power_on()
        made.append(pc)
        return pc
    yield new
    for pc in made:
        pc.power_off()


@pytest.fixture
def pc(pcs):
    return pcs()


@pytest.fixture
def verifier(tmp_path, maker):
    v = softpc.SoftVerifier(tmp_path / "verifier", maker).start()
    yield v
    v.kill()


@pytest.fixture
def net(verifier):
    n = Network(verifier.url)
    yield n
    n.server.shutdown()
    n.server.server_close()


def state(result) -> str | None:
    """The verdict that `tgos attest --json` printed, or None if it gave none."""
    with contextlib.suppress(ValueError, KeyError, TypeError):
        return json.loads(result.stdout)["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
    return None


def attest(pc, url, key):
    return pc.attest(url, key, "--allow-insecure-http")


def saved(pc) -> dict:
    """What `tgos status` says about the saved result."""
    return json.loads(pc.tgos("status", "--json").stdout)["last_attestation_check"]


def test_a_pc_attests_and_its_result_is_current(pc, verifier):
    """The base line of every case below."""
    pc.config(verifier.url, verifier.key)
    done = pc.helper("attest")
    assert done.returncode == 0 and VIRTUAL in done.stdout, done.stdout + done.stderr
    snap = pc.snapshot()
    assert snap["verdict"]["state"] == VIRTUAL and snap["verdict"]["failing"] == []
    assert snap["last_attestation_check"]["current"] is True and snap["last_attestation_check"]["tpm_answers"] is True
    assert pc.latest()["result"]["verdicts"]["hardware_trust"] == "virtual"


# --- section 6: Secure Boot and the TPM ---------------------------------------------------------------------------------
def test_6_1_a_tpm_that_stops_answering_ends_the_trust(pc, verifier):
    assert state(attest(pc, verifier.url, verifier.key)) == VIRTUAL
    pc.config(verifier.url, verifier.key)
    pc.power_off()                                       # only the TPM: the PC goes on
    out = pc.tgos("status", "--json")
    doc = json.loads(out.stdout)
    assert out.returncode == 1 and doc["verdict"]["state"] == "not_met" and "MB-1" in doc["verdict"]["failing"]
    mb1 = next(c for c in doc["checks"] if c["id"] == "MB-1")
    assert "gave no PCR value" in mb1["detail"] and "cannot be read" in mb1["remediation"]
    att = doc["last_attestation_check"]
    assert att["current"] is False and "does not answer" in att["lifetime_text"]
    assert attest(pc, verifier.url, verifier.key).returncode == 2


def test_6_2_every_start_is_judged_by_its_own_measurements(pc, verifier):
    """Protected Gaming Mode, then a start in General Mode, then a start whose firmware measured something else (another PCR 7)."""
    assert state(attest(pc, verifier.url, verifier.key)) == VIRTUAL
    pc.power_on("tgos-0.1.8-general")
    assert saved(pc)["current"] is False                 # the saved result is of the start before
    done = attest(pc, verifier.url, verifier.key)
    assert done.returncode == 1 and state(done) == "not_met"
    pc.power_on("tgos-0.1.8-protected")
    pc._tool("tpm2_pcrextend", "7:sha256=" + "11" * 32)  # Secure Boot's state changed; the log still tells the old story
    done = attest(pc, verifier.url, verifier.key)
    assert state(done) in (None, "not_met"), done.stdout[-500:]
    assert json.loads(pc.tgos("status", "--json").stdout)["verdict"]["state"] == "not_met"


def test_6_3_a_cleared_tpm_is_judged_again(pc, verifier):
    assert state(attest(pc, verifier.url, verifier.key)) == VIRTUAL
    before = pc.latest()["result"]["subject"]
    pc.clear_tpm()
    assert state(attest(pc, verifier.url, verifier.key)) == VIRTUAL
    after = pc.latest()["result"]["subject"]
    assert before["ak_name"] != after["ak_name"], "the old attestation key cannot survive TPM2_Clear"


@pytest.mark.parametrize("cut", [0, 1, 31, 32, 700, 0.25, 0.5, 0.9, -40, -1])
def test_6_4_an_incomplete_event_log_never_passes(pcs, verifier, cut):
    """Cut in the header, in the middle of an event, near the end."""
    pc = pcs()
    whole = pc.log_file.read_bytes()
    pc.log_file.write_bytes(whole[:int(len(whole) * cut) if isinstance(cut, float) else cut])
    out = pc.tgos("status", "--json")
    assert out.returncode == 1 and json.loads(out.stdout)["verdict"]["state"] == "not_met", out.stderr[-500:]
    done = attest(pc, verifier.url, verifier.key)
    assert done.returncode in (1, 2) and state(done) in (None, "not_met")


def test_6_4_a_log_cut_between_any_two_events_never_passes():
    """Every place where a cut leaves a well-formed log: the replay must then differ from the TPM. In one process, for speed."""
    from tgos.eventlog import tcg
    from tgos.policy.measured import POLICY_PCRS
    from tgos.status.collectors import FIRMWARE_PCRS
    raw = (softpc.VEC / "tgos-0.1.8-protected" / "eventlog.bin").read_bytes()
    log = tcg.parse(raw)
    whole = log.replay("sha256")
    accepted = 0
    for n in range(len(raw)):
        try:
            part = tcg.parse(raw[:n]).replay("sha256")
        except (tcg.EventLogError, ValueError, IndexError):
            continue
        accepted += 1
        same = {p for p in FIRMWARE_PCRS if part.get(p) == whole.get(p)}
        assert not set(FIRMWARE_PCRS) <= same, f"a log cut after {n} of {len(raw)} bytes replays like the whole one"
    assert accepted >= len(log.events) - 2, "the cuts between events were not reached"
    assert set(POLICY_PCRS) <= set(FIRMWARE_PCRS)


def firmware(what: str):
    """A change of the genuine event log as another firmware version ("version") or setting ("secure boot off") would make it."""
    import test_ima_seal as seal
    from tgos.eventlog import tcg

    def change(raw: bytes) -> bytes:
        for e in tcg.parse(raw).events:
            if what == "version" and e.pcr == 0 and e.type != tcg.EV_NO_ACTION:
                return seal.rewrite(raw, {e.index: seal.tcg_event(0, e.type, e.data, b"another firmware version")})
            if what == "secure boot off" and e.pcr == 7 and "SecureBoot".encode("utf-16-le") in e.data:
                return seal.rewrite(raw, {e.index: seal.tcg_event(7, e.type, e.data[:-1] + b"\x00")})
        raise AssertionError("the event to change is not in the log")
    return change


def test_6_6_a_firmware_update_is_judged_by_what_it_measures(pc, verifier):
    """Another PCR 0. TGOS keeps no list of good firmware and claims none, so a consistent log passes, and nothing calls it known."""
    before = json.loads(attest(pc, verifier.url, verifier.key).stdout)["result"]
    pc.power_on(firmware=firmware("version"))
    done = attest(pc, verifier.url, verifier.key)
    assert state(done) == VIRTUAL, done.stderr
    assert saved(pc)["same_boot"] is True
    after = json.loads(done.stdout)["result"]
    assert [c["status"] for c in after["checks"]] == [c["status"] for c in before["checks"]]


def test_6_2_and_11_8_the_perfectly_secure_brick(pc, verifier):
    """A firmware update switched Secure Boot off. The verdict fails, says which setting to change and warns about BitLocker, the PC still
    starts (the verdict never stops a start), and with the setting back the verdict is what it was."""
    pc.config(verifier.url, verifier.key)
    assert pc.helper("attest").returncode == 0
    pc.power_on(firmware=firmware("secure boot off"))
    assert pc.helper("status").returncode == 0
    snap = pc.snapshot()
    assert snap["verdict"]["state"] == "not_met" and "SB-1" in snap["verdict"]["failing"]
    assert snap["last_attestation_check"]["current"] is False
    remedy = next(c for c in snap["checks"] if c["id"] == "SB-1")["remediation"]
    assert "Enable Secure Boot in firmware setup" in remedy and "BitLocker" in remedy
    done = attest(pc, verifier.url, verifier.key)
    assert state(done) == "not_met"
    pc.power_on()
    assert pc.helper("attest").returncode == 0 and pc.snapshot()["verdict"]["state"] == VIRTUAL


def test_6_10_hundreds_of_enrolled_keys_take_bounded_time(pc, verifier, tmp_path):
    """500 certificates in shim's list. The list is not the one that was measured, so it is not believed either."""
    import struct
    der = (pc.maker.issuer).read_bytes().split(b"-----")[2]
    cert = base64.b64decode(der)
    guid = bytes.fromhex("a159c0a5e494a74a87b5ab155c2bf072")      # EFI_CERT_X509_GUID
    entry = guid + struct.pack("<III", 28 + 16 + len(cert), 0, 16 + len(cert)) + bytes(16) + cert
    pc.mok = tmp_path / "mok"
    pc.mok.mkdir()
    (pc.mok / "MokListRT").write_bytes(entry * 500)
    began = time.monotonic()
    out = pc.tgos("status", "--json")
    done = attest(pc, verifier.url, verifier.key)
    assert time.monotonic() - began < 20
    assert json.loads(out.stdout)["verdict"]["state"] == "not_met" and state(done) in ("not_met", None), done.stderr[-300:]


def test_6_7_a_software_tpm_never_reads_as_physical_even_when_the_software_says_so(pc, verifier):
    pc.runtime = {"virtualization": "none"}
    assert state(attest(pc, verifier.url, verifier.key)) == VIRTUAL
    assert pc.latest()["result"]["verdicts"]["hardware_trust"] == "virtual"


def test_6_9_a_silent_certificate_service_is_named(pc, verifier, tmp_path, monkeypatch):
    """The TPM holds no certificate, and its maker's service does not answer."""
    pc.state_file()
    tool = pc.base / "tools" / "tpm2_nvread"
    tool.write_text("#!/bin/sh\nexit 1\n")
    (pc.base / "tools" / "tpm2_getekcertificate").write_text("#!/bin/sh\necho 'curl_easy_perform() failed: Could not resolve host' >&2\nexit 1\n")
    pc.config(verifier.url, verifier.key)
    done = pc.helper("attest")
    assert done.returncode != 0
    error = json.loads((pc.run_dir / "attest-last.json").read_text())["error"]
    assert "EK certificate required" in error and "the maker's service gave none" in error and "Could not resolve host" in error


def test_6_12_a_verifier_with_a_wrong_clock_gives_no_result_that_stays_current(pc, verifier):
    for offset in (10 * YEAR, -25 * YEAR):
        verifier.kill()
        verifier.time_offset = offset
        verifier.start()
        attest(pc, verifier.url, verifier.key)
        pc.config(verifier.url, verifier.key)
        att = saved(pc)
        assert att["current"] is False, att["lifetime_text"]
        assert "clock" in att["lifetime_text"]


# --- section 7: the protection itself ------------------------------------------------------------------------------------
def facts(**changes):
    """The enforcement facts of a good protected start, with something changed, as the collectors would find them."""
    import pm2_support
    vec = softpc.VEC / "tgos-0.1.8-protected"
    line = (vec / "runtime.txt").read_text().splitlines()[1].removeprefix("BOOT_IMAGE=")
    return lambda boot_id: pm2_support.with_record(pm2_support.enforcement_ok(line, boot_id), **{
        k: v(boot_id) if callable(v) else v for k, v in changes.items()})


def unit(state, result="success") -> dict:
    import pm2_support
    good = {"mask_files": [], "load_state": "loaded", "active_state": "active", "sub_state": "exited", "result": "success", "unit_file_state": "static"}
    bad = good | {"active_state": state, "sub_state": "dead" if state == "inactive" else state, "result": result}
    return {pm2_support.PM2_UNITS[0]: bad, pm2_support.PM2_UNITS[1]: good}


@pytest.mark.parametrize("case", [
    {"units": unit("failed", "exit-code"), "hardening": None, "hardening_error": "no such file"},                # it failed at the start
    {"units": unit("inactive"), "hardening": None, "hardening_error": "no such file"},                           # it never ran
    {"pid1_capbnd": "000001ffffffffff"},                                                                         # it said ok, and PID 1 has the capability again
])
def test_7_2_and_7_4_a_hardening_service_that_failed_shows_in_every_verdict(pc, verifier, case):
    """On the PC, in the snapshot that the dashboard shows, and at the verifier: with a good result from earlier in the same start."""
    pc.config(verifier.url, verifier.key)
    assert pc.helper("attest").returncode == 0 and pc.snapshot()["verdict"]["failing"] == []
    pc.runtime = facts(**case)(pc.boot_id)
    pc.helper("status")
    verdict = pc.snapshot()["verdict"]
    assert verdict["state"] == "not_met" and verdict["failing"] == ["PM-2"]
    assert pc.tgos("status").returncode == 1
    done = attest(pc, verifier.url, verifier.key)
    result = json.loads(done.stdout)["result"]["verdicts"]["eac_linux_v2_platform_requirements"]
    assert result["state"] == "not_met" and result["failing"] == ["PM-2"]
    pc.runtime = {}
    pc.helper("status")
    assert pc.snapshot()["verdict"]["failing"] == []


def test_7_6_checks_that_run_while_the_settings_change_stay_consistent(pc, tmp_path):
    """Snapshots are made over and over while the protection goes and comes back, and several at once. Each one that a reader finds is whole,
    and its verdict is the one of its own checks."""
    commands = []
    for name, runtime in (("good", {}), ("bad", facts(pid1_capbnd="000001ffffffffff")(pc.boot_id))):
        pc.runtime = runtime
        cmd = pc.command("helper", "status")
        shutil.copy(cmd[cmd.index("run") + 1], tmp_path / f"{name}.json")
        cmd[cmd.index("run") + 1] = str(tmp_path / f"{name}.json")
        commands.append(cmd)
    pc.runtime = {}
    pc.helper("status")

    def again(cmd):
        for _ in range(4):
            subprocess.run(cmd, capture_output=True, timeout=60)
    writers = [threading.Thread(target=again, args=(c,)) for c in commands * 2]
    for t in writers:
        t.start()
    seen, reads = set(), 0
    while any(t.is_alive() for t in writers):
        snap = pc.snapshot()                                                   # json.loads: half a file would raise
        checks = {c["id"]: c["status"] for c in snap["checks"]}
        assert snap["verdict"]["failing"] == [i for i in snap["verdict"]["failing"] if checks[i] != "pass"]
        assert (snap["verdict"]["state"] == VIRTUAL) == (checks["PM-2"] == "pass")
        seen.add(snap["verdict"]["state"])
        reads += 1
    assert seen == {VIRTUAL, "not_met"} and reads > 20


# --- section 8: the verifier --------------------------------------------------------------------------------------------
def test_8_1_the_verifier_restarts_in_the_middle_of_a_session(pc, verifier, net):
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL
    before = pc.latest()["result"]["session_id"]

    def restart(path, _body):
        if path.endswith("/evidence"):
            verifier.kill()
            verifier.start()
    net.before = restart
    done = attest(pc, net.url, verifier.key)
    assert done.returncode == 2 and "unknown, expired or already used session" in done.stderr
    assert pc.latest()["result"]["session_id"] == before, "a failed attempt must not touch the saved result"
    net.before = lambda p, b: None
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL


def test_8_2_a_result_expires_by_itself(pc, verifier):
    pc.config(verifier.url, verifier.key)
    pc.helper("attest")
    assert pc.snapshot()["last_attestation_check"]["current"] is True
    pc.time_offset = 660
    att = saved(pc)
    assert att["current"] is False and "EXPIRED" in att["lifetime_text"]


def test_8_3_a_new_verifier_key_is_an_explicit_change(pc, verifier, net):
    """The verifier's key changes between the session and the evidence of the next one. Nothing signed by the new key is believed until
    the administrator pins it, and then the old result is not."""
    old = verifier.key
    pc.config(net.url, old)
    assert state(attest(pc, net.url, old)) == VIRTUAL

    def rotate(path, _body):
        if path == "/v1/sessions" and verifier.key == old:
            verifier.kill()
            (verifier.state / "verifier-ed25519.pem").rename(verifier.state / "old.pem")
            verifier.start()
    net.before = rotate
    done = attest(pc, net.url, old)
    assert done.returncode == 2 and "does not verify with the pinned" in done.stderr
    assert saved(pc)["current"] is True                  # the earlier result, still by the pinned key
    pc.config(net.url, verifier.key)
    att = saved(pc)
    assert att["current"] is False and "SIGNATURE DOES NOT VERIFY" in att["signature"]
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL and saved(pc)["current"] is True


def test_8_4_two_pcs_behind_one_address(pcs, verifier):
    one, two = pcs(), pcs()
    with ThreadPoolExecutor(2) as pool:
        verdicts = list(pool.map(lambda p: [state(attest(p, verifier.url, verifier.key)) for _ in range(3)], (one, two)))
    assert verdicts == [[VIRTUAL] * 3] * 2
    a, b = one.latest()["result"], two.latest()["result"]
    assert a["subject"]["ek_pseudonym"] != b["subject"]["ek_pseudonym"] and a["subject"]["ak_name"] != b["subject"]["ak_name"]
    assert a["session_id"] != b["session_id"]


@pytest.mark.parametrize("offset, current, words", [
    (-25 * YEAR, False, "in the future by this machine's clock"), (-3600, False, "in the future by this machine's clock"),
    (-240, True, "valid until"), (540, True, "valid until"), (660, False, "EXPIRED"), (10 * YEAR, False, "EXPIRED")])
def test_8_5_clocks_that_differ_are_named(pc, verifier, offset, current, words):
    """The PC's clock is `offset` seconds away from the verifier's. The attestation itself does not depend on a clock."""
    pc.config(verifier.url, verifier.key)
    pc.time_offset = offset
    done = attest(pc, verifier.url, verifier.key)
    assert state(done) == VIRTUAL
    assert (f"clock was" in done.stderr) is (abs(offset) > 60)
    att = saved(pc)
    assert att["current"] is current and words in att["lifetime_text"], att["lifetime_text"]
    if not current:
        assert "check this PC's date and time" in att["lifetime_text"]
        check = pc.tgos("verify-result", str(pc.disk / "var/attestation/latest.json"), "--public-key", verifier.key)
        assert check.returncode == 1 and "not current" in check.stdout or "EXPIRED" in check.stdout
    pc.time_offset = 0                                   # the clock is put right: the result needs no new attestation
    assert saved(pc)["current"] is True


def test_8_6_the_internet_goes_right_after_the_evidence_was_sent(pc, verifier, net):
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL
    before = pc.latest()["result"]["session_id"]
    net.after = lambda path, _body: "cut" if path.endswith("/evidence") else None
    done = attest(pc, net.url, verifier.key)
    assert done.returncode == 2 and "unreachable" in done.stderr and pc.latest()["result"]["session_id"] == before
    path, body = net.seen[-1]
    code, answer = net.send(path, body)                  # the same evidence a second time
    assert code == 400 and b"already used session" in answer
    net.after = lambda p, b: None
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL


def test_8_8_evidence_of_an_earlier_start_is_refused(pc, verifier, net):
    """A quote answers the nonce of one session, and a restart changes what the TPM can quote."""
    old = {}
    net.before = lambda path, body: old.update({path: body}) if path.endswith("/evidence") else None
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL
    earlier = json.loads(next(iter(old.values())))
    pc.power_on("tgos-0.1.8-general")                    # not the start that would pass

    answers = []

    def swap(path, _body):
        if path.endswith("/evidence"):
            forged = dict(earlier, session_id=path.split("/")[3])
            answers.append(net.send(path, json.dumps(forged).encode()))
            return "cut"
    net.before = swap
    assert attest(pc, net.url, verifier.key).returncode == 2
    assert answers and answers[0][0] == 400 and b"activation token" in answers[0][1]
    pc.config(net.url, verifier.key)
    assert saved(pc)["same_boot"] is False and saved(pc)["current"] is False


def test_8_9_evidence_of_an_unknown_kind_is_refused_and_leaves_the_session_open(pc, verifier, net):
    answers = []

    def try_first(path, body):
        if not path.endswith("/evidence"):
            return
        good = json.loads(body)
        for bad in (dict(good, format="tgos-evidence/99"), {"format": good["format"]}, dict(good, quote={}), []):
            answers.append(net.send(path, json.dumps(bad).encode()))
    net.before = try_first
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL, "the whole evidence, in the same session"
    assert [code for code, _ in answers] == [400] * 4
    assert b"unsupported evidence format" in answers[0][1]
    answers.clear()

    def without_the_log(path, body):
        if path.endswith("/evidence"):
            answers.append(net.send(path, json.dumps({k: v for k, v in json.loads(body).items() if k != "event_log"}).encode()))
    net.before = without_the_log                         # a genuine quote with a part missing: a signed answer, and it is no
    attest(pc, net.url, verifier.key)
    code, answer = answers[0]
    assert code in (200, 400) and b'"state": "met' not in answer
    if code == 200:
        assert json.loads(answer)["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] == "not_met"


# --- section 11: several failures at once -------------------------------------------------------------------------------
def test_11_3_two_identical_computers(pcs, verifier):
    """One disk is a copy of the other's, with the attestation key's files and the saved result. The copy inherits nothing."""
    one, two = pcs(), pcs()
    one.config(verifier.url, verifier.key)
    assert state(attest(one, verifier.url, verifier.key)) == VIRTUAL
    assert json.loads(one.tgos("status", "--json").stdout)["last_attestation_check"]["current"] is True
    shutil.rmtree(two.disk)
    shutil.copytree(one.disk, two.disk)
    first = json.loads(two.tgos("status", "--json").stdout)
    assert first["last_attestation_check"]["current"] is False
    assert state(attest(two, verifier.url, verifier.key)) == VIRTUAL
    a, b = one.latest()["result"]["subject"], two.latest()["result"]["subject"]
    assert a["ak_name"] != b["ak_name"] and a["ek_pseudonym"] != b["ek_pseudonym"]
    assert state(attest(one, verifier.url, verifier.key)) == VIRTUAL
    assert one.latest()["result"]["subject"]["ak_name"] == a["ak_name"], "the original keeps its key"


def test_11_4_the_worst_possible_tuesday(pcs, verifier, net):
    """The clock is years wrong, the mainboard (with its TPM) was replaced, the verifier restarts in the middle and then the answer is
    lost. Nothing may read as current until all of it is over, and then one attestation is enough."""
    pc = pcs()
    pc.config(net.url, verifier.key)
    assert state(attest(pc, net.url, verifier.key)) == VIRTUAL
    pc.power_off()
    pc.new_tpm()
    pc.power_on()
    pc.time_offset = -25 * YEAR
    assert saved(pc)["current"] is False

    def restart(path, _body):
        if path.endswith("/evidence"):
            verifier.kill()
            verifier.start()
    net.before = restart
    assert pc.helper("attest").returncode != 0 and pc.snapshot()["last_attestation_check"]["current"] is False
    net.before, net.after = lambda p, b: None, lambda path, _b: "cut" if path.endswith("/evidence") else None
    assert pc.helper("attest").returncode != 0 and pc.snapshot()["last_attestation_check"]["current"] is False
    net.after = lambda p, b: None
    assert pc.helper("attest").returncode == 0
    assert pc.snapshot()["last_attestation_check"]["current"] is False, "the clock is still wrong"
    pc.time_offset = 0
    assert saved(pc)["current"] is True


def test_11_5_the_time_traveler(pc, verifier):
    """The clock is years ahead, a result comes in, the clock is set right in the same start, then the PC restarts."""
    pc.config(verifier.url, verifier.key)
    verifier.kill()
    pc.time_offset = verifier.time_offset = 8 * YEAR     # verifier on the same PC: both wrong, and they agree
    verifier.start()
    assert pc.helper("attest").returncode == 0 and pc.snapshot()["last_attestation_check"]["current"] is True
    pc.time_offset = 0
    att = saved(pc)
    assert att["current"] is False and "in the future" in att["lifetime_text"], "current until 2034"
    verifier.kill()
    verifier.time_offset = 0
    verifier.start()
    assert pc.helper("attest").returncode == 0 and pc.snapshot()["last_attestation_check"]["current"] is True
    pc.power_on()
    assert saved(pc)["current"] is False
