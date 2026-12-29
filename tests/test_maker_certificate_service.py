"""A TPM that stores no certificate of its maker: the agent asks the maker's service, and keeps what it gives (D-468, KI-542, KI-543,
E-913). And a verifier whose list is older than the PC's release (D-467, E-912), from end to end.

Run with the real programs and a software TPM (tests/softpc.py). Only `tpm2_getekcertificate` is a stand-in, which counts its calls:
the real one asks AMD and Intel. The forms of its output are those of tpm2-tools 5.6 to 5.8 (evidence/fixes/honest-pcs/README.md). The tests
of the real tool, whichever version this system has, let it ask a server of their own."""
from __future__ import annotations

import base64
import errno
import http.server
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import threading
import time
from pathlib import Path

import pytest

import softpc
from tgos.agent import agent

needs_tpm = pytest.mark.skipif(bool(softpc.missing_programs()), reason=f"not installed: {', '.join(softpc.missing_programs())}")
ROOT = Path(__file__).resolve().parents[1]
VIRTUAL, HOUR, DAY = "met_on_virtual_tpm", 3600, 86400
WRONG = {"nothing": b"", "a web page": b"<html><body>Sign in to this network</body></html>", "cut off": b"\x30\x82\x04\x00\x30\x82",
         "a broken PEM": b"\n-----BEGIN CERTIFICATE-----\n!!\n-----END CERTIFICATE-----\n"}


class Service:
    """The maker's certificate service, as the PC's tpm2_getekcertificate sees it."""

    def __init__(self, pc: softpc.SoftPC):
        self.pc, self.folder = pc, pc.base / "service"
        self.folder.mkdir()
        self.up()
        pc.state_file()
        real = shutil.which("tpm2_nvread")
        tool = pc.base / "tools" / "tpm2_nvread"
        tool.write_text(tool.read_text().replace("#!/bin/sh\n", "#!/bin/sh\n[ \"$1\" = 0x01c00002 ] && exit 1\n", 1))
        assert real in tool.read_text()
        (pc.base / "tools" / "tpm2_getekcertificate").write_text(
            f"#!/bin/sh\necho . >> {self.folder}/calls\n[ -e {self.folder}/answer ] || {{ echo 'curl_easy_perform() failed: Could not resolve host' >&2; : > \"$4\"; exit 1; }}\n"
            f"cat {self.folder}/answer > \"$4\"\n")

    @property
    def calls(self) -> int:
        p = self.folder / "calls"
        return len(p.read_text().split()) if p.exists() else 0

    @property
    def certificate(self) -> bytes:
        out = self.folder / "nv"
        self.pc._tool("tpm2_nvread", "0x01c00002", "-o", str(out))
        return agent._first_der(out.read_bytes())

    def up(self, answer: bytes | None = None) -> None:
        (self.folder / "answer").write_bytes(self.certificate if answer is None else answer)

    def down(self) -> None:
        (self.folder / "answer").unlink()


@pytest.fixture(scope="module")
def maker(tmp_path_factory):
    return softpc.Maker(tmp_path_factory.mktemp("maker") / "ca")


@pytest.fixture
def pc(tmp_path, maker):
    pc = softpc.SoftPC(tmp_path / "pc", maker)
    pc.power_on()
    yield pc
    pc.power_off()


@pytest.fixture
def verifier(tmp_path, maker):
    v = softpc.SoftVerifier(tmp_path / "verifier", maker).start()
    yield v
    v.kill()


def state(done) -> str | None:
    try:
        return json.loads(done.stdout)["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
    except (ValueError, KeyError, TypeError):
        return None


def kept(pc) -> Path:
    return pc.disk / "var" / "aks" / agent.KEPT_EK_CERT


@needs_tpm
def test_a_proof_does_not_need_the_service_again(pc, verifier):
    service = Service(pc)
    assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == 1
    assert kept(pc).read_bytes() == service.certificate
    assert stat.S_IMODE(kept(pc).stat().st_mode) == 0o600 and stat.S_IMODE(kept(pc).parent.stat().st_mode) == 0o700
    service.down()
    done = pc.attest(verifier.url, verifier.key)
    assert state(done) == VIRTUAL and service.calls == 1, done.stderr[-600:]
    pc.power_on()                                                       # also after a restart, and where the service must not be asked
    pc.config(extra="ONLINE_EK_CERT=no\n")
    assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == 1


@needs_tpm
def test_another_tpm_asks_again_and_never_shows_the_old_certificate(pc, verifier):
    service = Service(pc)
    assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL
    old = service.certificate
    pc.new_tpm()                                                        # another mainboard, the same disk
    pc.power_on()
    service.down()
    done = pc.attest(verifier.url, verifier.key)
    assert state(done) is None and "EK certificate required" in done.stderr and "Could not resolve host" in done.stderr and service.calls == 2
    assert "Check the internet connection and try again later" in done.stderr
    service.up()
    assert service.certificate != old
    assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == 3 and kept(pc).read_bytes() == service.certificate


@needs_tpm
def test_a_certificate_that_the_verifier_refused_is_asked_for_again_at_the_next_proof(pc, verifier):
    """The maker may have a better one by now, or the copy went bad on the disk: no month's wait then."""
    service = Service(pc)
    refused = bytearray(service.certificate)                            # for this TPM's key, and its signature is no maker's
    refused[-20] ^= 1
    service.up(bytes(refused))
    def two_hours_later():
        os.utime(kept(pc), (time.time() - 2 * HOUR,) * 2)
    for _ in range(3):                                                  # the maker has no better one: it is not asked at every proof
        assert state(pc.attest(verifier.url, verifier.key)) not in (VIRTUAL, "met") and service.calls == 1 and kept(pc).read_bytes() == refused
    two_hours_later()
    service.down()
    for calls in (1, 2, 2):
        assert state(pc.attest(verifier.url, verifier.key)) not in (VIRTUAL, "met") and service.calls == calls
    two_hours_later()
    service.up()
    assert state(pc.attest(verifier.url, verifier.key)) not in (VIRTUAL, "met") and service.calls == 2
    for _ in range(2):
        assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == 3 and kept(pc).read_bytes() == service.certificate
    kept(pc).write_bytes(refused)                                       # and while a game asks one question after the other (`tgos session`)
    two_hours_later()
    value = base64.b64encode(bytes(32)).decode()
    questions = "".join(json.dumps({"nonce": value, "exported": value, "account": "x", "sequence": n}) + "\n" for n in (1, 2, 3))
    done = subprocess.run(pc.command("tgos", "session", "--verifier", verifier.url, "--verifier-key", verifier.key), input=questions, capture_output=True, text=True, timeout=120)
    states = [json.loads(line)["answer"]["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] for line in done.stdout.splitlines()]
    assert states == ["not_met", VIRTUAL, VIRTUAL] and service.calls == 4, done.stderr[-600:]


@needs_tpm
def test_a_tpm_that_stores_its_certificate_never_asks(pc, verifier, tmp_path):
    service = Service(pc)
    tool = pc.base / "tools" / "tpm2_nvread"
    tool.write_text(tool.read_text().replace('[ "$1" = 0x01c00002 ] && exit 1\n', ""))
    for _ in range(2):
        assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == 0 and not kept(pc).exists()
    out, plain = tmp_path / "nv", service.certificate                    # and one that holds it inside an OCTET STRING, in a place that is larger than that
    out.write_bytes(b"\x04\x82" + len(plain).to_bytes(2, "big") + plain + b"\xff" * 90)
    pc._tool("tpm2_nvundefine", "-C", "p", "0x01c00002")
    pc._tool("tpm2_nvdefine", "-C", "p", "-s", str(out.stat().st_size), "-a", "ppwrite|authread|ownerread|ppread|platformcreate|no_da", "0x01c00002")
    pc._tool("tpm2_nvwrite", "-C", "p", "-i", str(out), "0x01c00002")
    pc.state_file()
    done = pc.attest(verifier.url, verifier.key)
    assert state(done) == VIRTUAL and service.calls == 0 and not kept(pc).exists(), done.stderr[-600:]
    stranger = softpc.SoftVerifier(tmp_path / "stranger", softpc.Maker(tmp_path / "another-maker")).start()                 # it does not know this TPM's maker
    done = pc.attest(stranger.url, stranger.key)
    stranger.kill()
    assert state(done) == "not_met" and service.calls == 0 and not kept(pc).exists(), done.stderr[-600:]


@needs_tpm
def test_the_service_is_asked_again_after_a_month_and_an_old_copy_still_counts_when_it_is_away(pc, verifier):
    service = Service(pc)
    assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL
    for age, calls in ((agent.KEPT_FOR - DAY, 1), (agent.KEPT_FOR + DAY, 2), (-2 * DAY, 3)):       # the last: the clock went back since
        os.utime(kept(pc), (time.time() - age,) * 2)
        assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == calls, (age, service.calls)
    service.down()
    os.utime(kept(pc), (time.time() - agent.KEPT_FOR - DAY,) * 2)
    assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == 4
    assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == 4          # not at every proof of an outage
    for wrong in WRONG.values():
        service.up(wrong)
        os.utime(kept(pc), (time.time() - agent.KEPT_FOR - DAY,) * 2)
        assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL
    assert kept(pc).read_bytes() == service.certificate


@needs_tpm
def test_a_damaged_copy_is_replaced_and_what_is_no_certificate_for_this_tpm_is_not_kept(pc, verifier, tmp_path, maker):
    service = Service(pc)
    for name, wrong in WRONG.items():
        service.up(wrong)
        done = pc.attest(verifier.url, verifier.key)
        assert state(done) is None and not kept(pc).exists(), name
        assert "EK certificate required" in done.stderr and "the maker's service answered with " in done.stderr, (name, done.stderr[-600:])
        assert "trying again later helps" in done.stderr and "Check the internet connection" not in done.stderr, (name, done.stderr[-600:])
    other = softpc.SoftPC(tmp_path / "other", maker)                   # the genuine certificate of another chip
    other.power_on()
    other._tool("tpm2_nvread", "0x01c00002", "-o", str(tmp_path / "other.der"))
    other.power_off()
    theirs = agent._first_der((tmp_path / "other.der").read_bytes())
    service.up(theirs)
    done = pc.attest(verifier.url, verifier.key)
    assert state(done) not in (VIRTUAL, "met") and not kept(pc).exists()
    service.up()
    assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL
    calls = service.calls
    for damage in (theirs, b"", b"\x00" * 700, service.certificate[:-40]):
        kept(pc).write_bytes(damage)
        calls += 1
        assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == calls
        assert kept(pc).read_bytes() == service.certificate
    kept(pc).write_bytes(theirs)                                       # copied from another PC, and the service is away: it proves nothing
    service.down()
    assert state(pc.attest(verifier.url, verifier.key)) is None


@needs_tpm
def test_intels_answer_as_the_tool_writes_it_is_read(pc, verifier):
    """tpm2_getekcertificate begins the PEM that it makes of Intel's answer with an empty line, and the agent dropped it without a word."""
    service = Service(pc)
    text = base64.b64encode(service.certificate)
    service.up(b"\n-----BEGIN CERTIFICATE-----\n" + text + b"\n-----END CERTIFICATE-----\n")
    done = pc.attest(verifier.url, verifier.key)
    assert state(done) == VIRTUAL, done.stderr[-600:]
    assert kept(pc).read_bytes() == service.certificate


@pytest.fixture
def alone(tmp_path, monkeypatch):
    """_maker_ek_certificate() without a TPM: (the work directory, the kept file, what the service gives now, its calls). A certificate for
    the EK is `mine-` and any text here."""
    from tgos.tpm import ekcert
    w, calls, answer = tmp_path / "w", [], [b"mine-1"]
    w.mkdir()
    (w / "ek.pub").write_bytes(b"EK")
    monkeypatch.setattr(agent, "STATE", tmp_path / "var")
    monkeypatch.setattr(ekcert, "certifies", lambda der, ek: ek == b"EK" and der.startswith(b"mine-"))

    def run(cmd, cwd):
        if cmd[0] == "tpm2_getcap":
            return b""
        calls.append(cmd[0])
        if answer[0] is None:
            raise agent.AgentError("no answer")
        (cwd / "ek-online.crt").unlink(missing_ok=True)
        if answer[0] != b"no file":
            (cwd / "ek-online.crt").write_bytes(answer[0])
    monkeypatch.setattr(agent, "_run", run)
    monkeypatch.setattr(agent, "_sent_certificate", lambda raw: raw or None)
    return w, tmp_path / "var" / "aks" / agent.KEPT_EK_CERT, answer, calls


def test_how_often_a_makers_service_is_asked():
    """What docs/attestation-protocol.md, section 12, and the comments of attestation.conf promise."""
    assert (agent.KEPT_FOR, agent.REFUSED_FOR, agent.NONE_FOR) == (30 * 24 * 3600, 3600, 600)


def test_a_certificate_as_large_as_a_verifier_takes_is_kept_where_only_root_reads(alone):
    from tgos.verifier.service import MAX_CERTIFICATE
    w, kept, answer, calls = alone
    answer[0] = b"mine-" + bytes(MAX_CERTIFICATE - 5)
    before = os.umask(0)
    try:
        assert [agent._maker_ek_certificate(w) for _ in range(2)] == answer * 2 and len(calls) == 1
    finally:
        os.umask(before)
    assert [stat.S_IMODE(p.stat().st_mode) for p in (kept.parent, kept)] == [0o700, 0o600]


def make_old(kept: Path, seconds: float = agent.KEPT_FOR + DAY if hasattr(agent, "KEPT_FOR") else 0) -> None:
    os.utime(kept, (time.time() - seconds,) * 2)


def test_it_is_kept_and_read(alone):
    w, kept, answer, calls = alone
    assert [agent._maker_ek_certificate(w) for _ in range(3)] == [b"mine-1"] * 3 and len(calls) == 1 and kept.read_bytes() == b"mine-1"
    make_old(kept)
    answer[0] = b"mine-2"
    assert agent._maker_ek_certificate(w) == b"mine-2" == kept.read_bytes() and len(calls) == 2


@pytest.mark.parametrize("wrong", [None, b"no file", b"", b"for another TPM"], ids=["no answer", "no file", "nothing", "another TPM's"])
def test_with_an_old_copy_a_bad_answer_changes_nothing(alone, wrong):
    w, kept, answer, calls = alone
    agent._maker_ek_certificate(w)
    make_old(kept)
    answer[0] = wrong
    assert agent._maker_ek_certificate(w) == b"mine-1" == kept.read_bytes() and len(calls) == 2


@pytest.mark.parametrize("what", ["a directory", "a pipe", "too large", "a link to nothing"])
def test_what_is_no_kept_file_is_not_read(alone, what):
    """A pipe would never end, and the file is read as root."""
    w, kept, answer, calls = alone
    kept.parent.mkdir(parents=True)
    {"a directory": kept.mkdir, "a pipe": lambda: os.mkfifo(kept), "too large": lambda: kept.write_bytes(b"mine-" + bytes(agent.KEPT_MAX)),
     "a link to nothing": lambda: kept.symlink_to("nothing")}[what]()
    answer[0] = b"mine-2"

    def too_long(*a):
        raise AssertionError("it waits for the pipe")
    before = signal.signal(signal.SIGALRM, too_long)
    signal.alarm(10)
    try:
        assert agent._maker_ek_certificate(w) == b"mine-2" and len(calls) == 1
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, before)
    if what != "a directory":
        assert kept.is_file() and not kept.is_symlink() and kept.read_bytes() == b"mine-2"
    answer[0] = None
    assert agent._maker_ek_certificate(w) == (None if what == "a directory" else b"mine-2")


@pytest.mark.parametrize("call", ["fsync", "replace"])
def test_a_full_disk_costs_neither_the_proof_nor_the_old_copy(alone, monkeypatch, call):
    w, kept, answer, calls = alone
    agent._maker_ek_certificate(w)
    make_old(kept)
    answer[0] = b"mine-2"

    def full(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(agent.os, call, full)
    assert agent._maker_ek_certificate(w) == b"mine-2" and kept.read_bytes() == b"mine-1" and [p.name for p in kept.parent.iterdir()] == [kept.name]


def test_the_same_certificate_again_needs_no_room_on_the_disk(alone, monkeypatch):
    """The maker has no better one than the one that a verifier refuses. The disk is full, so nothing can be written: it is asked once an hour all the same."""
    w, kept, answer, calls = alone
    now = time.monotonic()
    agent._maker_ek_certificate(w)
    make_old(kept, 2 * HOUR)

    def full(*a, **k):
        raise OSError(errno.ENOSPC, "No space left on device")
    monkeypatch.setattr(agent.os, "fsync", full)
    refused = []
    for _ in range(4):
        refused.append(agent._refused_ek_certificate(b"EK", b"mine-1", now))
        assert agent._maker_ek_certificate(w) == b"mine-1"
    assert refused == [True, False, False, False] and len(calls) == 2


def test_an_agent_notes_when_it_got_the_certificate(alone, monkeypatch):
    """Without a copy on the disk only this tells a session that an hour has passed, and that the maker may have a better one."""
    w, kept, _, _ = alone
    clock = [5000.0]
    monkeypatch.setattr(agent.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(agent, "prepare_keys", lambda *a: (b"EK", b"mine-1", b"AK"))
    monkeypatch.setattr(agent, "read_ek_chain", lambda w: [])
    monkeypatch.setattr(agent, "firmware_log_to_send", lambda: b"")
    monkeypatch.setattr(agent, "_config", lambda: agent.attestconf.parse(""))
    monkeypatch.setattr(agent, "_post", lambda *a, **k: {"session_id": "s", "credential": "not base64", "ek_certificate": {"ok": False}})
    one = agent.Attester("http://127.0.0.1:1", allow_insecure_http=True)
    try:
        for later, stale in ((0, False), (HOUR - 1, False), (2, True)):
            clock[0] += later
            with pytest.raises(agent.AgentError, match="credential is not base64"):
                one.attest()
            assert one.stale is stale and not kept.exists(), later
    finally:
        one.close()


@pytest.mark.parametrize("call, there", [(None, True), ("utime", False)])
def test_a_refused_copy_is_old_at_once_whatever_the_disk_says(alone, monkeypatch, call, there):
    w, kept, answer, calls = alone
    now = time.monotonic()
    agent._maker_ek_certificate(w)
    for age, old in ((0, False), (HOUR - 60, False), (HOUR + 60, True), (-DAY, True)):              # the last: the clock went back since
        make_old(kept, age)
        assert agent._refused_ek_certificate(b"EK", b"mine-1", now) is old and (kept.stat().st_mtime == 0) is old, age
    make_old(kept, 2 * HOUR)
    if call:
        monkeypatch.setattr(agent.os, call, lambda *a, **k: (_ for _ in ()).throw(PermissionError(errno.EPERM, "no")))
    assert agent._refused_ek_certificate(b"EK", b"mine-1", now) is True and kept.exists() == there
    answer[0] = b"mine-2"
    assert agent._maker_ek_certificate(w) == b"mine-2" == kept.read_bytes() and len(calls) == 2


def test_a_better_certificate_that_is_there_already_is_used_at_the_next_question(alone):
    """A game asks one question after the other, and meanwhile `tgos attest` or the dashboard got a new certificate, or the first one was never kept."""
    w, kept, answer, calls = alone
    now = time.monotonic()
    assert [agent._refused_ek_certificate(b"EK", b"other", since) for since in (now, now - HOUR + 60, now - HOUR - 60)] == [False, False, True], "none is kept"
    answer[0] = b"mine-2"
    agent._maker_ek_certificate(w)
    before = kept.stat().st_mtime
    assert agent._refused_ek_certificate(b"EK", b"mine-1", now) is True and kept.stat().st_mtime == before, "another one is kept: it is used, and nobody is asked"
    assert agent._maker_ek_certificate(w) == b"mine-2" and len(calls) == 1
    assert agent._refused_ek_certificate(b"EK", b"mine-2", now) is False
    make_old(kept)                                                      # the disk was full when the newer one came: the old copy is none that would be used
    assert agent._refused_ek_certificate(b"EK", b"mine-3", now) is False and agent._refused_ek_certificate(b"EK", b"mine-3", now - 2 * HOUR) is True
    assert agent._refused_ek_certificate(b"another TPM", b"other", now) is False, "a copy for another TPM is none"


@pytest.mark.parametrize("wrong", [None, b"no file", b""], ids=["no answer", "no file", "nothing"])
def test_a_games_questions_do_not_each_wait_for_a_maker_that_has_none(alone, monkeypatch, wrong):
    w, kept, answer, calls = alone
    clock = [1000.0]
    monkeypatch.setattr(agent.time, "monotonic", lambda: clock[0])
    answer[0] = wrong
    for _ in range(3):                                                  # `tgos attest`: each proof asks, so that trying again helps at once
        assert agent._maker_ek_certificate(w) is None
    assert len(calls) == 3
    with agent.many_proofs():
        for later, asked in ((0, 4), (1, 4), (agent.NONE_FOR - 2, 4), (2, 5), (1, 5)):
            clock[0] += later
            (w / agent.NO_ONLINE_CERT).unlink(missing_ok=True)
            assert agent._maker_ek_certificate(w) is None and len(calls) == asked, (later, len(calls))
            assert "the maker's service" in (w / agent.NO_ONLINE_CERT).read_text()
        (w / "ek.pub").write_bytes(b"another TPM")
        assert agent._maker_ek_certificate(w) is None and len(calls) == 6
        (w / "ek.pub").write_bytes(b"EK")
        clock[0] += agent.NONE_FOR
        answer[0] = b"mine-1"
        assert agent._maker_ek_certificate(w) == b"mine-1" and len(calls) == 7
    assert agent._NONE is None


@pytest.mark.parametrize("said, old", [
    (None, False), ("x", False), ([], False), ([False], False), ({}, False), ({"ok": None}, False), ({"ok": 0}, False), ({"ok": True}, False), ({"ok": False}, True)])
def test_only_a_clear_refusal_makes_the_copy_old(alone, monkeypatch, said, old):
    """Whatever a verifier sends there: no answer of its ends the agent here."""
    w, kept, _, _ = alone
    agent._maker_ek_certificate(w)
    make_old(kept, 2 * HOUR)
    one = agent.Attester.__new__(agent.Attester)
    one.w, one.verifier, one.ek_pub, one.ek_cert, one.ak_pub, one.chain, one.timeout, one.check_listener = w, "http://x", b"EK", b"mine-1", b"AK", [], 1, True
    one.since = time.monotonic()
    monkeypatch.setattr(agent, "firmware_log_to_send", lambda: b"")
    monkeypatch.setattr(agent, "_post", lambda *a, **k: {"session_id": "s", "credential": "not base64", "ek_certificate": said})
    with pytest.raises(agent.AgentError, match="credential is not base64"):
        one.attest()
    assert (kept.stat().st_mtime == 0, one.stale) == (old, old)
    make_old(kept, 2 * HOUR)
    (w / agent.STORED_CERT).write_bytes(b"mine-1")                      # the TPM stores this one itself, and the copy is left from before: no other one will come
    with pytest.raises(agent.AgentError, match="credential is not base64"):
        one.attest()
    assert kept.stat().st_mtime > 0 and one.stale is False


@pytest.mark.parametrize("tool_says, wanted, not_wanted", [
    ("ERROR: No EK server address found for manufacturer.\nERROR: Please specify an EK server address", "TGOS knows no web service of its maker that has it", "try again later"),
    ("ERROR: curl_easy_perform() failed: Could not resolve host", "the maker's service gave none", "TGOS knows no"),
    ("ERROR: curl_easy_perform() failed: HTTP response code said error", "it has no certificate for this TPM", "Check the internet connection")])
def test_the_reason_fits_the_makers_that_the_tool_knows(tmp_path, monkeypatch, tool_says, wanted, not_wanted):
    monkeypatch.setattr(agent, "_run", lambda *a, **k: (_ for _ in ()).throw(agent.AgentError(f"tpm2_getekcertificate failed: {tool_says}")))
    monkeypatch.setattr(agent, "_config", lambda: agent.attestconf.parse(""))
    assert agent._online_ek_certificate(tmp_path) is None
    said = (tmp_path / agent.NO_ONLINE_CERT).read_text()
    assert wanted in said and not_wanted not in said and ("Check the internet connection and try again later" in said) == (not_wanted == "TGOS knows no"), said


class Web:
    """The makers' web services, on this machine: `answers` by the first part of the path, and what was asked."""

    def __init__(self):
        self.answers: dict[str, bytes] = {}
        self.asked: list[str] = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(handler):
                self.asked.append(handler.path)
                body = self.answers.get(handler.path.split("/")[1])
                handler.send_response(200 if body else 404)
                handler.send_header("Content-Length", str(len(body or b"")))
                handler.end_headers()
                handler.wfile.write(body or b"")

            def log_message(handler, *a):
                pass
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"


@needs_tpm
@pytest.mark.parametrize("who, asked", [("INTC", r"/INTC/[A-Za-z0-9_%-]{43,49}(=|%3D)?"), ("AMD", r"/AMD/[0-9a-f]{32}")])
def test_the_real_tool_gets_the_certificate_although_the_tpm_stores_one_for_another_key(pc, tmp_path, monkeypatch, who, asked):
    """Some chips store a certificate for an ECC key only. Version 5.8 of the tool, the one in the image, reads that one first and then spoils the service's answer."""
    assert "0x1c00016" in pc._tool("tpm2_getcap", "handles-nv-index").lower(), "the software TPM stores one for its ECC key"
    pc._tool("tpm2_nvread", "0x01c00002", "-o", str(tmp_path / "nv"))
    certificate = agent._first_der((tmp_path / "nv").read_bytes())
    pc._tool("tpm2_nvundefine", "-C", "p", "0x01c00002")
    pc.state_file()                                                     # the wrappers that free the TPM's slots
    web, w = Web(), tmp_path / "w"
    w.mkdir()
    for name, value in (("PATH", f"{pc.base}/tools:{os.environ['PATH']}"), ("TPM2TOOLS_TCTI", pc.tcti), ("no_proxy", "127.0.0.1")):
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(agent, "STATE", tmp_path / "var")
    monkeypatch.setattr(agent, "CONFIG", tmp_path / "attestation.conf")
    assert agent._tpm_maker(w) == "IBM"
    assert agent.prepare_keys(w)[1] is None and "TGOS knows no web service of its maker" in (w / agent.NO_ONLINE_CERT).read_text() and web.asked == []
    monkeypatch.setattr(agent, "SERVICES", {name: (letter, f"{web.url}/{name}/") for name, (letter, _) in agent.SERVICES.items()})
    monkeypatch.setattr(agent, "_tpm_maker", lambda w: who)
    none = "it has no certificate for this TPM" if who == "AMD" else "made its key itself"             # as the software TPM says of its key
    assert agent.prepare_keys(w)[1] is None and none in (w / agent.NO_ONLINE_CERT).read_text()
    web.answers = {"INTC": json.dumps({"pubhash": "x", "certificate": base64.urlsafe_b64encode(certificate).decode().replace("=", "%3D")}, separators=(",", ":")).encode(),
                   "AMD": certificate}
    assert agent.prepare_keys(w)[1] == certificate, (w / agent.NO_ONLINE_CERT).read_text()
    assert len(web.asked) == 2 and all(re.fullmatch(asked, path) for path in web.asked), web.asked


@pytest.mark.parametrize("maker, wanted", [("INTC", ["-x", "-E", "i", "-u", "ek.pub", "-o", "ek-online.crt", "https://ekop.intel.com/ekcertservice/"]),
                                           ("AMD", ["-x", "-E", "a", "-u", "ek.pub", "-o", "ek-online.crt", "https://ftpm.amd.com/pki/aia/"]),
                                           ("IFX", ["-u", "ek.pub", "-o", "ek-online.crt"])])
def test_how_the_tool_is_called(tmp_path, monkeypatch, maker, wanted):
    """Whom it asks, over https with the server's certificate checked (no -X), and that it leaves the TPM alone (-x), whichever version is installed here: 5.6 and 5.7
    need no -x, and 5.8, the image's, does. The addresses are those in the tool's source."""
    ran = []
    monkeypatch.setattr(agent, "_run", lambda cmd, cwd: ran.append(cmd) or b"")
    monkeypatch.setattr(agent, "_tpm_maker", lambda w: maker)
    monkeypatch.setattr(agent, "_config", lambda: agent.attestconf.parse(""))
    agent._online_ek_certificate(tmp_path)
    assert ran[0] == ["tpm2_getekcertificate", *wanted]


@pytest.mark.parametrize("maker, own, said", [("INTC", 1, True), ("INTC", 0, False), ("INTC", None, False), ("AMD", 1, False)])
@pytest.mark.parametrize("fails", ["HTTP response code said error", "Could not resolve host", "", b'{"error":"none"}', 'ERROR: Unexpected EK cert response: missing "certificate" field'],
                         ids=["error", "no connection", "nothing", "no certificate", "no field"])
def test_an_intel_tpm_that_made_its_own_key_gets_intels_advice(tmp_path, monkeypatch, maker, own, said, fails):
    """The tool gave it, and with -x it does not look."""
    def run(cmd, cwd):
        if cmd[0] == "tpm2_getcap":
            if own is None:
                raise agent.AgentError("no answer")
            return f"TPM2_PT_PERMANENT:\n  ownerAuthSet:              0\n  tpmGeneratedEPS:           {own}\n  reserved2:                 0\nTPM2_PT_LOCKOUT_COUNTER: 0x0\n".encode()
        if isinstance(fails, bytes):
            (cwd / "ek-online.crt").write_bytes(fails)
        elif fails:
            raise agent.AgentError(f"tpm2_getekcertificate failed: {fails}")
        return b""
    monkeypatch.setattr(agent, "_run", run)
    monkeypatch.setattr(agent, "_tpm_maker", lambda w: maker)
    monkeypatch.setattr(agent, "_config", lambda: agent.attestconf.parse(""))
    assert agent._online_ek_certificate(tmp_path) is None
    text = (tmp_path / agent.NO_ONLINE_CERT).read_text()
    said = said and fails != "Could not resolve host"                              # without a connection it is the connection first
    assert ("intel-sa-00086" in text and "made its key itself" in text) == said and ("again later" in text) == (not said), text
    assert ("Check the internet connection" in text) == (fails == "Could not resolve host"), text


@needs_tpm
def test_what_the_real_tool_says_of_the_seed_is_read(pc, tmp_path, monkeypatch):
    for name, value in (("PATH", f"{pc.base}/tools:{os.environ['PATH']}"), ("TPM2TOOLS_TCTI", pc.tcti)):
        monkeypatch.setenv(name, value)
    pc.state_file()
    line = next(x for x in pc._tool("tpm2_getcap", "properties-variable").splitlines() if "tpmGeneratedEPS" in x)
    assert agent._made_its_own_seed(tmp_path) is (line.split()[-1] == "1")


@needs_tpm
def test_what_the_tpm_holds_and_is_no_certificate_of_its_key_does_not_replace_the_answer_of_the_service(pc, maker, tmp_path, monkeypatch):
    """0x01c00012 is the place of the certificate for another key of the TPM (TCG EK Credential Profile). A damaged one leaves no file that says that the TPM
    gave the certificate: the service would not be asked again after a verifier refused what it sent."""
    out = tmp_path / "nv"
    pc._tool("tpm2_nvread", "0x01c00002", "-o", str(out))
    certificate = agent._first_der(out.read_bytes())
    pc._tool("tpm2_nvundefine", "-C", "p", "0x01c00002")

    def store(data: bytes, place: str) -> None:
        out.write_bytes(data)
        pc._tool("tpm2_nvdefine", "-C", "p", "-s", str(len(data)), "-a", "ppwrite|authread|ownerread|ppread|platformcreate|no_da", place)
        pc._tool("tpm2_nvwrite", "-C", "p", "-i", str(out), place)
    pc.state_file()
    w, asked = tmp_path / "w", []
    w.mkdir()
    for name, value in (("PATH", f"{pc.base}/tools:{os.environ['PATH']}"), ("TPM2TOOLS_TCTI", pc.tcti)):
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(agent, "STATE", tmp_path / "var")
    monkeypatch.setattr(agent, "_online_ek_certificate", lambda w: asked.append(1))
    another = next(c for p in sorted((ROOT / "tests/vectors").glob("*/ek-rsa-cert.der")) if (c := agent._first_der(p.read_bytes())))
    for n, (other, place) in enumerate(((another, "0x01c00012"), (certificate[:-300], "0x01c00012"), (certificate[:-300], "0x01c00002")), 1):
        store(other, place)
        assert agent.prepare_keys(w)[1] is None and asked == [1] * n and not (w / agent.STORED_CERT).exists()
        pc._tool("tpm2_nvundefine", "-C", "p", place)


def test_the_forms_of_a_stored_certificate():
    """Keylime unwraps an OCTET STRING too, for TPMs that store the certificate so. Whether it is a good one is the verifier's question."""
    der = b"\x30\x81\x80" + b"\x02\x01\x05" * 42 + b"\xff\xff"             # a genuine one can end in 0xFF
    held = b"\x04\x81" + bytes([len(der)]) + der
    for raw in (der, der + b"\xff" * 9, held, held + b"\xff" * 9, b"\x04\x81" + bytes([len(der) + 9]) + der + b"\xff" * 9):
        assert agent._first_der(raw) == der, raw
    for raw in (b"", b"\x04", b"\x30", b"\xff" * 99, der[:-1], held[:-1], b"\x04\x81" + bytes([len(held)]) + held, b"\x04\x03\x02\x01\x05", b"\x04\x02\xff\xff",
                b"\x04\x81" + bytes([len(der) - 1]) + der, b"\x04\x84\x7f\xff\xff\xff" + der, b"\x04\x80" + der, b"\x04\x00" + der, b"\x31" + der[1:]):
        assert agent._first_der(raw) is None, raw


def test_the_forms_of_an_answer():
    der = b"\x30\x03\x02\x01\x05"
    line = base64.b64encode(der)
    for raw in (der, der + b"\xff" * 9, b"\n-----BEGIN CERTIFICATE-----\n" + line + b"\n-----END CERTIFICATE-----\n",
                b"-----BEGIN CERTIFICATE-----\r\n" + line[:4] + b"\r\n" + line[4:] + b"\r\n-----END CERTIFICATE-----\r\n",
                b"\n-----BEGIN CERTIFICATE-----\n" + line.rstrip(b"=") + b"\n-----END CERTIFICATE-----\n"):
        assert agent._sent_certificate(raw) == der, raw
    for raw in (b"", b"\n", b"-----BEGIN CERTIFICATE-----", b"-----BEGIN PUBLIC KEY-----\n" + line + b"\n-----END PUBLIC KEY-----\n", der[:-1], *WRONG.values()):
        assert agent._sent_certificate(raw) is None, raw


# --- a verifier whose list is older than the PC's release ---------------------------------------------------------------
@needs_tpm
def test_a_verifier_with_an_older_list_does_not_say_that_the_player_changed_a_file(pc, maker, tmp_path):
    """The PC runs 0.1.8's start. The verifier's list ends at 0.1.7, or knows 0.1.8's kernel only with another initrd."""
    data = shutil.copytree(ROOT / "data", tmp_path / "data")
    path = data / "reference" / "boot-files.json"
    doc = json.loads(path.read_text())
    entries = {"the kernel": doc["entries"][:2], "the initrd": [e for e in doc["entries"] if e["releases"] in (["0.1.6", "0.1.7"], ["0.1.9"])]}
    for what, some in entries.items():
        path.write_text(json.dumps({**doc, "entries": some}))
        v = softpc.SoftVerifier(tmp_path / f"v-{what[4:]}", maker, "--wellknown", str(data / "wellknown-keys")).start()
        done = pc.attest(v.url, v.key)
        v.kill()
        newest = some[-1]["releases"][-1]
        k10 = next(c for c in json.loads(done.stdout)["result"]["checks"] if c["id"] == "K-10")
        assert state(done) == "not_met" and k10["status"] == "fail", done.stderr[-600:]
        assert f"the newest release it names is {newest}" in k10["detail"] and "a release that this list does not name yet" in k10["detail"]
        assert "was exchanged or built on this PC" not in k10["detail"] and k10["remediation"].startswith("A verifier whose list is older")
        assert f"newest release {newest}" in v.log.read_text()
