"""A TPM that stores no certificate of its maker: the agent asks the maker's service, and keeps what it gives (D-468, KI-542, KI-543,
E-913). And a verifier whose list is older than the PC's release (D-467, E-912), from end to end.

Run with the real programs and a software TPM (tests/softpc.py). Only `tpm2_getekcertificate` is a stand-in, which counts its calls:
the real one asks AMD and Intel. The forms of its output are those of tpm2-tools 5.6 (evidence/fixes/honest-pcs/README.md)."""
from __future__ import annotations

import base64
import errno
import json
import os
import shutil
import signal
import stat
import subprocess
import time
from pathlib import Path

import pytest

import softpc
from tgos.agent import agent

needs_tpm = pytest.mark.skipif(bool(softpc.missing_programs()), reason=f"not installed: {', '.join(softpc.missing_programs())}")
ROOT = Path(__file__).resolve().parents[1]
VIRTUAL, DAY = "met_on_virtual_tpm", 86400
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
    assert state(pc.attest(verifier.url, verifier.key)) not in (VIRTUAL, "met") and service.calls == 1 and kept(pc).read_bytes() == refused
    service.down()
    assert state(pc.attest(verifier.url, verifier.key)) not in (VIRTUAL, "met") and service.calls == 2
    service.up()
    assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == 3 and kept(pc).read_bytes() == service.certificate
    assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == 3
    kept(pc).write_bytes(refused)
    assert state(pc.attest(verifier.url, verifier.key)) not in (VIRTUAL, "met") and service.calls == 3
    assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == 4
    kept(pc).write_bytes(refused)                                       # and while a game asks one question after the other (`tgos session`)
    value = base64.b64encode(bytes(32)).decode()
    questions = "".join(json.dumps({"nonce": value, "exported": value, "account": "x", "sequence": n}) + "\n" for n in (1, 2, 3))
    done = subprocess.run(pc.command("tgos", "session", "--verifier", verifier.url, "--verifier-key", verifier.key), input=questions, capture_output=True, text=True, timeout=120)
    states = [json.loads(line)["answer"]["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"] for line in done.stdout.splitlines()]
    assert states == ["not_met", VIRTUAL, VIRTUAL] and service.calls == 5, done.stderr[-600:]


@needs_tpm
def test_a_tpm_that_stores_its_certificate_never_asks(pc, verifier, tmp_path):
    service = Service(pc)
    tool = pc.base / "tools" / "tpm2_nvread"
    tool.write_text(tool.read_text().replace('[ "$1" = 0x01c00002 ] && exit 1\n', ""))
    for _ in range(2):
        assert state(pc.attest(verifier.url, verifier.key)) == VIRTUAL and service.calls == 0 and not kept(pc).exists()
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
        assert "try again later" in done.stderr, name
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
        calls.append(cmd[0])
        if answer[0] is None:
            raise agent.AgentError("no answer")
        (cwd / "ek-online.crt").unlink(missing_ok=True)
        if answer[0] != b"no file":
            (cwd / "ek-online.crt").write_bytes(answer[0])
    monkeypatch.setattr(agent, "_run", run)
    monkeypatch.setattr(agent, "_sent_certificate", lambda raw: raw or None)
    return w, tmp_path / "var" / "aks" / agent.KEPT_EK_CERT, answer, calls


def make_old(kept: Path) -> None:
    os.utime(kept, (time.time() - agent.KEPT_FOR - DAY,) * 2)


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


@pytest.mark.parametrize("call, there", [(None, True), ("utime", False)])
def test_a_refused_copy_is_old_at_once_whatever_the_disk_says(alone, monkeypatch, call, there):
    w, kept, answer, calls = alone
    assert agent._refused_ek_certificate() is False                     # none is kept: nothing to do, and no error
    agent._maker_ek_certificate(w)
    if call:
        monkeypatch.setattr(agent.os, call, lambda *a, **k: (_ for _ in ()).throw(PermissionError(errno.EPERM, "no")))
    assert agent._refused_ek_certificate() is True and kept.exists() == there
    answer[0] = b"mine-2"
    assert agent._maker_ek_certificate(w) == b"mine-2" == kept.read_bytes() and len(calls) == 2


@pytest.mark.parametrize("said, old", [
    (None, False), ("x", False), ([], False), ([False], False), ({}, False), ({"ok": None}, False), ({"ok": 0}, False), ({"ok": True}, False), ({"ok": False}, True)])
def test_only_a_clear_refusal_makes_the_copy_old(alone, monkeypatch, said, old):
    """Whatever a verifier sends there: no answer of its ends the agent here."""
    w, kept, _, _ = alone
    agent._maker_ek_certificate(w)
    one = agent.Attester.__new__(agent.Attester)
    one.w, one.verifier, one.ek_pub, one.ek_cert, one.ak_pub, one.chain, one.timeout, one.check_listener = w, "http://x", b"EK", b"mine-1", b"AK", [], 1, True
    monkeypatch.setattr(agent, "firmware_log_to_send", lambda: b"")
    monkeypatch.setattr(agent, "_post", lambda *a, **k: {"session_id": "s", "credential": "not base64", "ek_certificate": said})
    with pytest.raises(agent.AgentError, match="credential is not base64"):
        one.attest()
    assert (kept.stat().st_mtime == 0, one.stale) == (old, old)


@pytest.mark.parametrize("tool_says, wanted, not_wanted", [
    ("ERROR: No EK server address found for manufacturer.\nERROR: Please specify an EK server address", "TGOS knows no web service of its maker that has it", "try again later"),
    ("ERROR: curl_easy_perform() failed: Could not resolve host", "the maker's service gave none", "TGOS knows no")])
def test_the_reason_fits_the_makers_that_the_tool_knows(tmp_path, monkeypatch, tool_says, wanted, not_wanted):
    monkeypatch.setattr(agent, "_run", lambda *a, **k: (_ for _ in ()).throw(agent.AgentError(f"tpm2_getekcertificate failed: {tool_says}")))
    monkeypatch.setattr(agent, "_config", lambda: agent.attestconf.parse(""))
    assert agent._online_ek_certificate(tmp_path) is None
    said = (tmp_path / agent.NO_ONLINE_CERT).read_text()
    assert wanted in said and not_wanted not in said and ("Check the internet connection and try again later" in said) == (not_wanted != "try again later"), said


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
