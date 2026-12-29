"""One PC's proof, tied to one player's connection (D-350, docs/one-pc-one-player.md, E-680): what ties the two, the game server's rules, the
exporter of the example, and the example's two programs with whole simulated PCs (tests/softpc.py; UNIT, every TPM is a software one)."""
from __future__ import annotations

import base64
import contextlib
import fcntl
import hashlib
import hmac
import inspect
import io
import json
import re
import resource
import shlex
import shutil
import signal
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

import softpc
from test_audit_verifier import _open_session
from tgos import cli, session
from tgos.agent import agent
from tgos.evidence import derive_nonce
from tgos.verifier.service import VerifierError, canonical

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "player-session"
sys.path.insert(0, str(EXAMPLE))
import tls  # noqa: E402

whole_pcs = pytest.mark.skipif(bool(softpc.missing_programs()), reason=f"not installed: {', '.join(softpc.missing_programs())}")


# --- what ties the two ----------------------------------------------------------------------------------------------------
def test_the_binding_is_the_one_that_the_page_describes():
    """The page's test vector, computed once more from the formula with nothing of tgos.session."""
    nonce, exported, account = bytes(range(32)), bytes(range(32, 64)), "Zoë"
    data = b"tgos-session-binding-v1\0" + b"\0\x20" + nonce + b"\0\x20" + exported + b"\0\x04" + account.encode() + b"\0\0\0\x07"
    want = hashlib.sha256(data).digest()
    assert session.binding(nonce, exported, account, 7) == want
    page = (ROOT / "docs" / "one-pc-one-player.md").read_text()
    assert want.hex() in page and all(base64.b64encode(part).decode() in page for part in (nonce, exported, want))


def test_no_two_questions_share_a_binding():
    base = (bytes(32), bytes(32), "ab", 1)
    others = [(b"\1" * 32, base[1], "ab", 1), (base[0], b"\1" * 32, "ab", 1), (base[0], base[1], "a", 1), (base[0], base[1], "abc", 1),
              (base[0], base[1], "ab\0", 1), (base[0], base[1], "ab", 2), (base[0], base[1], "ab", 256)]
    assert len({session.binding(*parts) for parts in (base, *others)}) == len(others) + 1


@pytest.mark.parametrize("parts", [(bytes(31), bytes(32), "a", 1), (bytes(32), bytes(33), "a", 1), (bytes(32), b"", "a", 1), (bytes(32), bytes(32), "", 1),
                                   (bytes(32), bytes(32), "a" * 257, 1), (bytes(32), bytes(32), "\ud800", 1), (bytes(32), bytes(32), "a", 0),
                                   (bytes(32), bytes(32), b"a", 1), (bytes(32), bytes(32), 7, 1), (bytes(32), bytes(32), None, 1), (bytes(32), bytes(32), "a", 2**32), (bytes(32), bytes(32), "a", True), (bytes(32), bytes(32), "a", "1")])
def test_parts_that_are_not_as_described_are_refused(parts):
    with pytest.raises(ValueError):
        session.binding(*parts)


# --- the PC's part ----------------------------------------------------------------------------------------------------
class FakeAttester:
    made: list = []
    stale = False
    fails: Exception = agent.AgentError("the TPM is gone")          # what the third question of an attester gets

    def __init__(self):
        self.asked, self.closed = [], False
        FakeAttester.made.append(self)

    def attest(self, binding):
        self.asked.append(binding)
        if len(self.asked) == 3:
            raise self.fails
        return {"result": {"n": len(self.asked)}, "signature": "s", "boot_id": "this names a start"}

    def close(self):
        self.closed = True


def ask_line(sequence=1, **changes) -> bytes:
    q = {"nonce": base64.b64encode(bytes(32)).decode(), "exported": base64.b64encode(bytes(32)).decode(), "account": "anna", "sequence": sequence}
    return json.dumps({**q, **changes}).encode() + b"\n"


def answers_to(lines: bytes, make=FakeAttester) -> list[dict]:
    FakeAttester.made = []
    out = io.StringIO()
    session.answer_questions(io.BytesIO(lines), out, make)
    return [json.loads(line) for line in out.getvalue().splitlines()]


def test_the_keys_stay_prepared_until_an_error():
    got = answers_to(b"".join(ask_line(n) for n in range(1, 6)))
    assert [("answer" in a, a["sequence"]) for a in got] == [(True, 1), (True, 2), (False, 3), (True, 4), (True, 5)]
    assert got[2]["error"] == "the TPM is gone" and "boot_id" not in got[0]["answer"]        # D-184: a start's id goes to nobody
    first, second = FakeAttester.made
    assert len(first.asked) == 3 and len(second.asked) == 2 and first.closed and second.closed
    assert first.asked[1] == session.binding(bytes(32), bytes(32), "anna", 2)


def test_after_a_refused_certificate_the_next_question_gets_a_new_one(monkeypatch):
    """The agent asks the TPM maker's service when it prepares its keys (D-468)."""
    monkeypatch.setattr(FakeAttester, "stale", True)
    got = answers_to(ask_line(1) + ask_line(2))
    assert ["answer" in a for a in got] == [True, True]
    assert [(len(a.asked), a.closed) for a in FakeAttester.made] == [(1, True), (1, True)]


def test_a_certificate_that_was_refused_while_the_verifier_went_away_is_asked_for_again(monkeypatch):
    """The verifier refuses the certificate, the agent prepares its keys anew, and then the verifier does not answer: the next question asks the maker."""
    monkeypatch.setattr(FakeAttester, "stale", True)
    monkeypatch.setattr(FakeAttester, "fails", agent.VerifierAway("the verifier does not answer"))
    first = FakeAttester()
    first.asked = [None, None]                                  # its next question is the third
    monkeypatch.setattr(FakeAttester, "made", [])
    second = FakeAttester()
    got = answers_to(ask_line(1) + ask_line(2), make=iter([first, second]).__next__)
    assert ["error" in a for a in got] == [True, False] and first.closed and len(second.asked) == 1


@pytest.mark.parametrize("stale", [True, False])
def test_keys_that_cannot_be_put_away_cost_no_answer(monkeypatch, stale):
    """The answer to a question is written even when the folder of the keys cannot be removed, and the next question gets new keys."""
    def close(self):
        self.closed = True
        raise OSError("the folder is busy")
    monkeypatch.setattr(FakeAttester, "stale", stale)
    monkeypatch.setattr(FakeAttester, "close", close)
    got = answers_to(b"".join(ask_line(i) for i in range(1, 5)))
    assert ["answer" in a for a in got] == ([True] * 4 if stale else [True, True, False, True])
    assert len(FakeAttester.made) == (4 if stale else 2)


@pytest.mark.parametrize("line", [b"{}\n", b"[]\n", b"no json\n", ask_line(nonce="AA=="), ask_line(nonce=7), ask_line(account=None), ask_line(sequence="1"),
                                  ask_line(sequence=1.0), b'{"nonce": "a", "nonce": "b"}\n'])
def test_a_wrong_question_gets_an_error_and_the_next_one_an_answer(line):
    wrong, right = answers_to(line + ask_line(2))
    assert "error" in wrong and wrong["sequence"] is None and "answer" in right
    assert len(FakeAttester.made) == 1 and len(FakeAttester.made[0].asked) == 1, "the wrong question reached the TPM"


def test_the_keys_stay_prepared_while_the_verifier_is_away_and_after_a_wrong_question(monkeypatch):
    """Else a PC would make its keys anew every few seconds during an outage, while somebody plays on it."""
    monkeypatch.setattr(FakeAttester, "fails", agent.VerifierAway("verifier unreachable: timed out"))
    got = answers_to(ask_line(1) + b"{}\n" + b"".join(ask_line(n) for n in range(2, 5)))
    assert [("answer" in a, a["sequence"]) for a in got] == [(True, 1), (False, None), (True, 2), (False, 3), (True, 4)]
    [one] = FakeAttester.made
    assert one.closed and len(one.asked) == 4, "closed at the end, and only then"


@pytest.mark.parametrize("fails, why", [(RuntimeError("no such thing"), "no such thing"), (KeyError(), "KeyError")])
def test_every_question_gets_a_line_whatever_goes_wrong(monkeypatch, fails, why):
    monkeypatch.setattr(FakeAttester, "fails", fails)
    got = answers_to(b"".join(ask_line(n) for n in range(1, 5)))
    assert got[2] == {"sequence": 3, "error": why} and "answer" in got[3] and len(FakeAttester.made) == 2


@contextlib.contextmanager
def in_the_verifiers_place(answer: bytes | None):
    """Something that takes connections where the verifier should be, and sends ANSWER, or nothing at all."""
    with socket.create_server(("127.0.0.1", 0)) as listener:
        kept = []

        def serve():
            with contextlib.suppress(OSError):
                while True:
                    one, _ = listener.accept()
                    kept.append(one)
                    if answer is not None:
                        one.recv(65536)
                        one.sendall(answer)
                        one.close()
        threading.Thread(target=serve, daemon=True).start()
        yield f"http://127.0.0.1:{listener.getsockname()[1]}"
        listener.shutdown(socket.SHUT_RDWR)
        for one in kept:
            one.close()


@pytest.mark.parametrize("answer, kind", [
    (b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n400\r\n{", agent.VerifierAway),        # a proxy whose backend starts anew
    (b"SSH-2.0-OpenSSH\r\n\r\n", agent.VerifierAway), (b"", agent.VerifierAway), (None, agent.VerifierAway),
    (b"HTTP/1.1 503 Busy\r\nContent-Length: 0\r\n\r\n", agent.VerifierAway), (b"HTTP/1.1 429 Busy\r\nContent-Length: 0\r\n\r\n", agent.VerifierAway),
    (b"HTTP/1.1 400 No\r\nContent-Length: 0\r\n\r\n", agent.AgentError), (b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nno", agent.AgentError)])
def test_a_verifier_that_is_away_is_told_from_one_that_refuses(answer, kind):
    with in_the_verifiers_place(answer) as url, pytest.raises(agent.AgentError, match="verifier ") as failed:
        agent._post(url + "/v1/sessions", {}, timeout=1)
    assert type(failed.value) is kind


def test_a_request_is_given_up_early_enough_to_try_again(monkeypatch):
    """As long as one answer may take, `tgos session` can ask a verifier that hangs three times."""
    made, remembers = [], []

    class Prepared:
        stale = False

        def __init__(self, *how):
            made.append(how)
            remembers.append(agent._NONE)

        def attest(self, binding):
            return {"result": {}}

        def close(self):
            pass
    monkeypatch.setattr(agent, "Attester", Prepared)
    monkeypatch.setattr(sys, "stdin", io.TextIOWrapper(io.BytesIO(ask_line())))
    monkeypatch.setattr(signal, "signal", lambda *how: None)
    assert cli.main(["session", "--verifier", "http://127.0.0.1:1", "--verifier-key", base64.b64encode(bytes(32)).decode()]) == 0
    [(_, _, _, patience)] = made
    assert remembers == [{}] and agent._NONE is None, "a maker that has no certificate is not asked at each question (agent.many_proofs)"
    within = inspect.signature(session.PlayerSessions).parameters["answer_within"].default
    assert 3 * patience <= within


def test_an_endless_question_ends_the_program():
    got = answers_to(b" " * (session.MAX_LINE + 1) + ask_line())
    assert len(got) == 1 and "at most" in got[0]["error"] and FakeAttester.made == []


# --- the game server's part -------------------------------------------------------------------------------------------
class Game:
    """A PlayerSessions with a clock that the test moves, and a verifier that signs what the test says."""

    def __init__(self, rules=lambda result: []):
        self.key, self.now = Ed25519PrivateKey.generate(), 0.0
        self.public = base64.b64encode(self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)).decode()
        self.sessions = session.PlayerSessions(self.public, rules, answer_within=60, ask_every=300, clock=lambda: self.now)
        self.accounts, self.questions = {}, {}

    @staticmethod
    def exported(connection, nonce: bytes) -> bytes:
        return hashlib.sha256(str(connection).encode() + nonce).digest()     # stands in for TLS: another value for each connection

    def open(self, connection, account="anna"):
        self.accounts[connection] = account
        self.questions[connection] = self.sessions.open(connection, account, lambda nonce: self.exported(connection, nonce))

    def proof(self, connection, tpm="aa", start="s1", bound=True, key=None, of=None, account=None, **changes) -> dict:
        """What the PC with `tpm` answers for the open question of `connection`; `of`: it sees another connection than that."""
        q = self.questions[connection]
        nonce = base64.b64decode(q["nonce"])
        want = session.binding(nonce, self.exported(of or connection, nonce), account or self.accounts[connection], q["sequence"])
        result = {"session_binding": base64.b64encode(want).decode(), "quote": {"counters_tag": start},
                  "subject": {"ek_pseudonym": tpm, "ek_pseudonym_bound": bound}, **changes}
        key = key or self.key
        public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        return {"result": result, "signature": base64.b64encode(key.sign(canonical(result))).decode(),
                "verifier_public_key": base64.b64encode(public).decode()}

    def answer(self, connection, **how) -> list:
        return self.sessions.answer(connection, self.proof(connection, **how))

    def tick(self, seconds: float) -> list:
        self.now += seconds
        ask, end = self.sessions.tick()
        self.questions.update(ask)
        return end


def test_a_player_plays_while_the_pc_keeps_proving_itself():
    g = Game()
    g.open("c1")
    assert not g.sessions.may_play("c1")
    for _ in range(5):
        assert g.answer("c1") == [] and g.sessions.may_play("c1")
        before = g.questions["c1"]
        assert g.tick(239) == [] and g.questions["c1"] == before
        assert g.tick(122) == [] and g.questions["c1"]["sequence"] == before["sequence"] + 1 and g.questions["c1"]["nonce"] != before["nonce"]
        assert g.sessions.may_play("c1"), "play goes on while the PC answers"
        g.now += 59


@pytest.mark.parametrize("how, why", [
    ({"of": "c2"}, "another connection"), ({"account": "bert"}, "another connection, account"), ({"session_binding": None}, "another connection"),
    ({"key": Ed25519PrivateKey.generate()}, "not signed by our verifier"), ({"bound": False}, "which TPM"), ({"bound": "yes"}, "which TPM"),
    ({"tpm": ""}, "which TPM"), ({"tpm": None}, "which TPM"), ({"start": None}, "which TPM"), ({"quote": None}, "which TPM"), ({"subject": []}, "which TPM")])
def test_what_a_first_answer_is_refused_for(how, why):
    g = Game()
    g.open("c1")
    [(connection, reason)] = g.answer("c1", **how)
    assert connection == "c1" and why in reason and not g.sessions.may_play("c1")
    assert g.sessions.answer("c1", {})[0][1] == "this connection is not open", "a refused connection got a second try"


@pytest.mark.parametrize("signed", [None, [], "x", {}, {"result": {}}, {"result": 1, "signature": "", "verifier_public_key": ""}])
def test_an_answer_that_is_no_signed_result_is_refused(signed):
    g = Game()
    g.open("c1")
    assert "not signed" in g.sessions.answer("c1", signed)[0][1]


def test_a_changed_result_is_refused():
    g = Game()
    g.open("c1")
    signed = g.proof("c1", of="c2")
    signed["result"]["session_binding"] = g.proof("c1")["result"]["session_binding"]
    assert "not signed" in g.sessions.answer("c1", signed)[0][1]


@pytest.mark.parametrize("how, why", [({"tpm": "bb"}, "another PC answered"), ({"start": "s2"}, "restarted or slept")])
def test_a_later_answer_must_come_from_the_same_pc_and_start(how, why):
    g = Game()
    g.open("c1")
    assert g.answer("c1") == [] and g.tick(361) == []
    assert why in g.answer("c1", **how)[0][1] and not g.sessions.may_play("c1")


def test_an_older_proof_does_not_answer_a_newer_question():
    g = Game()
    g.open("c1")
    first = g.proof("c1")
    assert g.sessions.answer("c1", first) == [] and g.tick(361) == []
    assert "another connection, account or question" in g.sessions.answer("c1", first)[0][1]
    g.open("c1")
    second = g.proof("c1")
    assert g.sessions.answer("c1", second) == []
    assert g.sessions.answer("c1", second)[0][1] == "an answer to no question"


def test_a_late_answer_and_no_answer_end_the_connection():
    g = Game()
    g.open("c1")
    g.open("c2")
    g.now = 60.5
    assert "within 60 s" in g.answer("c1")[0][1]
    assert g.tick(0) == [("c2", "no answer within 60 s")] and not g.sessions.may_play("c2")
    g.open("c3")
    assert g.answer("c3") == [] and g.tick(361) == [] and g.tick(60) == [] and g.sessions.may_play("c3")
    assert g.tick(0.5) == [("c3", "no answer within 60 s")] and not g.sessions.may_play("c3")


def test_one_pc_carries_one_player_and_the_newest_stays():
    g = Game()
    for c, account in (("c1", "anna"), ("c2", "bert"), ("c3", "carl")):
        g.open(c, account)
    assert g.answer("c1") == []
    assert g.answer("c2") == [("c1", "the same PC has proved itself for another account")]
    assert not g.sessions.may_play("c1") and g.sessions.may_play("c2")
    assert g.answer("c3", tpm="bb") == [] and g.sessions.may_play("c2"), "another PC's player was ended"
    g.sessions.close("c1")                                  # the caller closes the ended one: the newer one keeps the TPM
    g.open("c4", "anna")
    assert g.answer("c4") == [("c2", "the same PC has proved itself for another account")]
    g.sessions.close("c4")
    g.open("c5", "bert")
    assert g.answer("c5") == [], "a player who left still held the PC"


def test_one_player_may_have_several_connections():
    """The lobby and the match, or the old connection and the one after a lost network."""
    g = Game()
    for c in ("lobby", "match"):
        g.open(c, "anna")
        assert g.answer(c) == []
    assert g.sessions.may_play("lobby") and g.sessions.may_play("match")
    g.open("c3", "bert")
    assert sorted(c for c, _ in g.answer("c3")) == ["lobby", "match"]
    assert not g.sessions.may_play("lobby") and not g.sessions.may_play("match")


def test_another_players_proof_harms_nobody():
    """Handing in a proof that a PC gave for something else ends no game of that PC's player, and no rule or list of banned PCs sees it."""
    seen = []
    g = Game(lambda result: seen.append(result["subject"]["ek_pseudonym"]) or [])
    g.open("c1")
    g.open("c2", "bert")
    assert g.answer("c1") == [] and seen == ["aa"]
    assert [c for c, _ in g.answer("c2", of="c1")] == ["c2"] and g.sessions.may_play("c1") and seen == ["aa"]


def test_the_makers_rules_decide():
    banned = {"aa"}
    g = Game(lambda r: ["this PC is banned"] if r["subject"]["ek_pseudonym"] in banned else [])
    g.open("c1")
    assert g.answer("c1") == [("c1", "this PC is banned")]
    g.open("c2")
    assert g.answer("c2", tpm="bb") == []


def test_more_time_while_the_verifier_is_down():
    """Whoever has proved the PC gets more time; who has not does not get in."""
    g = Game()
    g.open("c1")
    assert g.answer("c1") == [] and g.tick(361) == []
    g.open("c2", "bert")
    g.sessions.give_time(100)
    assert [c for c, _ in g.tick(61)] == ["c2"] and g.sessions.may_play("c1")
    g.now += 98
    assert g.answer("c1") == []


def test_questions_are_spread():
    g = Game()
    for n in range(40):
        g.open(n, f"player {n}")
        assert g.answer(n, tpm=f"tpm {n}") == []
    first = [g.questions[n] for n in range(40)]
    g.tick(300)
    asked = sum(a != b for a, b in zip(first, g.questions.values()))
    assert 0 < asked < 40


def test_the_strict_rules_refuse_a_virtual_tpm_and_a_result_without_the_baseline():
    result = {"verdicts": {"eac_linux_v2_platform_requirements": {"state": "met_on_virtual_tpm"}, "hardware_trust": "virtual"}, "checks": []}
    problems = " ".join(session.strict_rules(min_release="0.1.9", require_pass=("K-12",))(result))
    assert all(word in problems for word in ("physical", "TGOS baseline 1", "0.1.9", "K-10", "K-12", "a key that the TPM certified"))


@pytest.mark.parametrize("wrong", [{"require_pass": "K-12"}, {"require_pass": ("K-12", "secure boot")}, {"require_pass": (7,)}, {"min_release": "0.1"},
                                   {"min_release": "latest"}, {"min_release": ""}, {"baseline": 99}, {"baseline": 0}])
def test_a_rule_that_nothing_could_meet_is_refused_when_the_server_starts(wrong):
    with pytest.raises(ValueError):
        session.strict_rules(**wrong)


@pytest.mark.parametrize("key", [None, "", "AAAA", "not base64", 7, bytes(32), base64.b64encode(bytes(31)).decode(), base64.b64encode(bytes(33)).decode()])
def test_without_the_verifiers_key_there_is_no_table(key):
    """An empty key would take every result that carries any key of its own."""
    with pytest.raises(ValueError, match="public key of the verifier"):
        session.PlayerSessions(key, lambda result: [])


@pytest.mark.parametrize("account", ["", 7, b"anna", None])
def test_a_connection_is_opened_once_and_with_a_name(account):
    g = Game()
    g.open("c1")
    with pytest.raises(ValueError):
        g.open("c1")
    with pytest.raises(ValueError):
        g.open("c2", account)
    assert not g.sessions.may_play("c2") and g.sessions.answer("c2", {})[0][1] == "this connection is not open"


def test_nobody_plays_on_when_the_server_no_longer_asks():
    """The loop that calls tick() has died: may_play() turns False by itself, with a question open and with none."""
    g = Game()
    g.open("c1")
    assert g.answer("c1") == []
    g.now += 299
    assert g.sessions.may_play("c1"), "not before the next question is due"
    g.now = 421
    assert not g.sessions.may_play("c1")
    g = Game()
    g.open("c1")
    assert g.answer("c1") == [] and g.tick(361) == []
    g.now += 60
    assert g.sessions.may_play("c1")
    g.now += 0.5
    assert not g.sessions.may_play("c1")


def test_a_question_before_a_match():
    g = Game()
    g.open("c1")
    assert g.sessions.ask_now("c1") is None, "the first question is open"
    assert g.answer("c1") == []
    g.questions["c1"] = g.sessions.ask_now("c1")
    assert g.questions["c1"]["sequence"] == 2 and g.sessions.ask_now("c1") is None and g.sessions.may_play("c1")
    assert g.tick(59) == [] and g.answer("c1") == []
    g.questions["c1"] = g.sessions.ask_now("c1")
    assert g.tick(60.5) == [("c1", "no answer within 60 s")]
    assert g.sessions.ask_now("c1") is None and g.sessions.ask_now("c2") is None


def broken(result):
    raise KeyError("no such list")


@pytest.mark.parametrize("rules, why", [(broken, "KeyError: 'no such list'"), (lambda r: None, "gave no list"), (lambda r: True, "gave no list"),
                                        (lambda r: "", "gave no list"), (lambda r: [7], "TypeError")])
def test_rules_that_fail_let_nobody_play(rules, why):
    g = Game()
    g.open("c1")
    assert g.answer("c1") == []
    g.tick(361)
    g.sessions.rules = rules
    [(connection, reason)] = g.answer("c1")
    assert connection == "c1" and why in reason and not g.sessions.may_play("c1")


def test_a_connection_that_is_gone_exports_nothing_and_ends():
    g = Game()
    g.open("c1")
    signed = g.proof("c1")

    def gone(connection, nonce):
        raise ConnectionError("the connection is closed")
    g.exported = gone
    assert g.sessions.answer("c1", signed) == [("c1", "the answer could not be judged (ConnectionError: the connection is closed)")]
    assert not g.sessions.may_play("c1")


class SlowRules:
    """Rules that wait, as for a list of banned TPMs, until the test lets them go on."""

    def __init__(self):
        self.asked, self.go_on, self.ends = threading.Event(), threading.Event(), None

    def __call__(self, result):
        if result.get("slow"):
            self.asked.set()
            assert self.go_on.wait(20)
        return []

    @contextlib.contextmanager
    def judging(self, g, connection):
        signed = g.proof(connection, slow=True)
        t = threading.Thread(target=lambda: setattr(self, "ends", g.sessions.answer(connection, signed)), daemon=True)
        t.start()
        assert self.asked.wait(20)
        try:
            yield
        finally:
            self.go_on.set()
            t.join(20)


def test_slow_rules_hold_up_nobody_else():
    rules = SlowRules()
    g = Game(rules)
    g.open("c1")
    g.open("c2", "bert")
    with rules.judging(g, "c1"):
        others = []
        t = threading.Thread(target=lambda: others.extend([g.answer("c2", tpm="bb"), g.sessions.may_play("c2"), g.sessions.may_play("c1")]), daemon=True)
        t.start()
        t.join(5)
        assert others == [[], True, False] and g.sessions.ask_now("c1") is None
    assert rules.ends == [] and g.sessions.may_play("c1")


@pytest.mark.parametrize("meanwhile, why", [
    (lambda g: g.sessions.close("c1"), None), (lambda g: g.answer("c1"), "an answer to no question"), (lambda g: g.tick(61), "judging the answer took too long")])
def test_what_happens_while_an_answer_is_judged(meanwhile, why):
    """The player leaves, sends a second answer, or the rules take longer than an answer may: the first answer lets nobody in anymore."""
    rules = SlowRules()
    g = Game(rules)
    g.open("c1")
    with rules.judging(g, "c1"):
        assert meanwhile(g) == (why and [("c1", why)])
    assert rules.ends == [("c1", "this connection is not open")] and not g.sessions.may_play("c1")
    g.open("c2", "bert")
    assert g.answer("c2") == [], "the player who is gone still held the PC"


def test_a_player_plays_on_while_an_answer_is_judged():
    rules = SlowRules()
    g = Game(rules)
    g.open("c1")
    assert g.answer("c1") == [] and g.tick(361) == []
    with rules.judging(g, "c1"):
        g.now += 60
        assert g.sessions.may_play("c1")
        g.now += 0.5
        assert not g.sessions.may_play("c1"), "no longer than an answer may take"


# --- the exporter of the example -------------------------------------------------------------------------------------
@pytest.fixture(scope="module")
def certificate(tmp_path_factory):
    d = tmp_path_factory.mktemp("certificate")
    subprocess.run(["openssl", "req", "-x509", "-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-nodes", "-days", "2", "-subj", "/CN=game.example",
                    "-addext", "subjectAltName=DNS:game.example,IP:127.0.0.1", "-keyout", d / "key.pem", "-out", d / "cert.pem"],
                   check=True, capture_output=True)
    return d


@contextlib.contextmanager
def ends(certificate, high=False, **client):
    """The two ends of one connection. `high`: with files' numbers over 1023, as in a program with many connections."""
    here, there = socket.socketpair()
    if high:
        here, there = (socket.socket(fileno=fcntl.fcntl(one.detach(), fcntl.F_DUPFD, 2000)) for one in (here, there))
    made: list = []
    t = threading.Thread(target=lambda: made.append(tls.Connection(there, certificate=str(certificate / "cert.pem"), key=str(certificate / "key.pem"))))
    t.start()
    player = tls.Connection(here, **{"trust": str(certificate / "cert.pem"), "host": "game.example", **client})
    t.join()
    yield made[0], player
    player.close()
    made[0].close()


def test_both_ends_export_one_value_and_another_connection_another(certificate):
    with ends(certificate) as (server, player), ends(certificate) as (server2, player2):
        a, b = bytes(32), b"\1" * 32
        assert server.export(a) == player.export(a) and server.export(b) == player.export(b) and server2.export(a) == player2.export(a)
        assert len({server.export(a), server.export(b), server2.export(a), server2.export(b)}) == 4
        player.send("x" * 50000)
        assert server.receive(5) == b"x" * 50000 and server.receive(0.01) is None


def test_a_connection_of_a_program_with_many_files_open(certificate):
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    if hard < 2100:
        pytest.skip("no more than 2,100 files allowed here")
    resource.setrlimit(resource.RLIMIT_NOFILE, (max(soft, 2100), hard))
    try:
        with ends(certificate, high=True) as (server, player):
            player.send("hello")
            assert server._sock.fileno() >= 2000 and server.receive(5) == b"hello" and server.receive(0.01) is None
    finally:
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))


def test_a_line_byte_by_byte_holds_up_nobody(certificate):
    with ends(certificate) as (server, player):
        stop = threading.Event()

        def drip():
            for _ in range(200):                    # 4 s
                if not stop.wait(0.02):
                    player._do(tls._ssl.SSL_write, b"x", 1)
        t = threading.Thread(target=drip)
        t.start()
        begin = time.monotonic()
        assert server.receive(0.3) is None and time.monotonic() - begin < 3
        stop.set()
        t.join()
        player.send("y")
        line = server.receive(5)
        assert line.strip(b"x") == b"y" and len(line) > 3, "what came before is part of the line"


@pytest.mark.parametrize("client", [{"host": "other.example"}, {"trust": "/etc/ssl/openssl.cnf"}])
def test_the_player_refuses_a_server_that_it_does_not_know(certificate, client):
    here, there = socket.socketpair()

    def serve():
        with contextlib.suppress(OSError):
            tls.Connection(there, certificate=str(certificate / "cert.pem"), key=str(certificate / "key.pem"))
    t = threading.Thread(target=serve)
    t.start()
    with pytest.raises(ConnectionError):
        tls.Connection(here, **{"trust": str(certificate / "cert.pem"), "host": "game.example", **client})
    t.join()


def expand(secret: bytes, label: bytes, context: bytes) -> bytes:
    """HKDF-Expand-Label of RFC 9846 section 7.1 with SHA-384, for up to one block."""
    label = b"tls13 " + label
    def out(n):
        info = struct.pack(">HB", n, len(label)) + label + bytes([len(context)]) + context
        return hmac.new(secret, info + b"\1", hashlib.sha384).digest()[:n]
    return out


def test_the_exported_value_is_the_one_of_the_standard(certificate, tmp_path):
    """Against another program and against the standard: `openssl s_client` writes the connection's exporter secret to a file, and the
    value is computed from it by hand (RFC 9846 section 7.5)."""
    log = tmp_path / "keys"
    with socket.create_server(("127.0.0.1", 0)) as listener:
        client = subprocess.Popen(["openssl", "s_client", "-connect", f"127.0.0.1:{listener.getsockname()[1]}", "-keylogfile", log, "-ciphersuites",
                                   "TLS_AES_256_GCM_SHA384", "-quiet"], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            server = tls.Connection(listener.accept()[0], certificate=str(certificate / "cert.pem"), key=str(certificate / "key.pem"))
            client.stdin.write(b"hello\n")
            client.stdin.flush()
            assert server.receive(5) == b"hello"
            secret = bytes.fromhex(re.search(r"^EXPORTER_SECRET \w+ (\w+)$", log.read_text(), re.M)[1])
            nonce = bytes(range(32))
            derived = expand(secret, session.EXPORTER_LABEL.encode(), hashlib.sha384(b"").digest())(48)
            assert server.export(nonce) == expand(derived, b"exporter", hashlib.sha384(nonce).digest())(32)
            server.close()
        finally:
            client.kill()
            client.wait()


def test_tls_1_2_is_refused(certificate):
    with socket.create_server(("127.0.0.1", 0)) as listener:
        client = subprocess.Popen(["openssl", "s_client", "-connect", f"127.0.0.1:{listener.getsockname()[1]}", "-tls1_2"], stdin=subprocess.DEVNULL,
                                  stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        with pytest.raises(ConnectionError):
            tls.Connection(listener.accept()[0], certificate=str(certificate / "cert.pem"), key=str(certificate / "key.pem"))
        client.wait(timeout=10)


def test_no_connection_can_be_taken_up_again(certificate):
    """The server sends no session ticket: every connection is new, and proves itself."""
    with socket.create_server(("127.0.0.1", 0)) as listener:
        client = subprocess.Popen(["openssl", "s_client", "-connect", f"127.0.0.1:{listener.getsockname()[1]}"], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        server = tls.Connection(listener.accept()[0], certificate=str(certificate / "cert.pem"), key=str(certificate / "key.pem"))
        client.stdin.write(b"hello\n")
        client.stdin.flush()
        assert server.receive(5) == b"hello"
        server.send("goodbye")
        server.close()
        out = client.communicate(timeout=10)[0]
    assert b"goodbye" in out and b"New, TLSv1.3" in out and b"Session Ticket arrived" not in out, out.decode()


# --- the example's two programs, with whole simulated PCs ---------------------------------------------------------------
@pytest.fixture(scope="module")
def maker(tmp_path_factory):
    return softpc.Maker(tmp_path_factory.mktemp("maker") / "ca")


class Table:
    """A verifier, the example's game server, and players, each with the PC that answers for them."""

    def __init__(self, base: Path, maker, certificate: Path):
        self.base, self.maker, self.certificate, self.made = base, maker, certificate, []
        self.verifier = softpc.SoftVerifier(base / "verifier", maker).start()
        self.server, self.log = None, base / "server.txt"

    def pc(self, vector="tgos-0.1.8-protected"):
        pc = softpc.SoftPC(self.base / f"pc{len(self.made)}", self.maker, vector).power_on()
        self.made.append(pc)
        return pc

    def program(self, name: str, *argv: str, files: int = 0, **how) -> subprocess.Popen:
        if files:
            how["preexec_fn"] = lambda: resource.setrlimit(resource.RLIMIT_NOFILE, (files, files))
        return subprocess.Popen([sys.executable, "-u", str(EXAMPLE / name), *argv], text=True, env={"PYTHONPATH": str(ROOT / "src"), "PATH": "/usr/bin:/bin"},
                                **how)

    def serve(self, *options: str, files: int = 0) -> None:
        self.server = self.program("server.py", "--certificate", str(self.certificate / "cert.pem"), "--key", str(self.certificate / "key.pem"),
                                   "--verifier-key", self.verifier.key, *options, files=files, stdout=self.log.open("w"), stderr=subprocess.STDOUT)
        self.address = "127.0.0.1:" + self.wait_for(r"listening on port (\d+)")

    def wait_for(self, pattern: str, seconds: float = 30) -> str:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            if found := re.search(pattern, self.log.read_text()):
                return found[1] if found.groups() else found[0]
            time.sleep(0.05)
        raise AssertionError(f"no {pattern!r} in the server's log:\n{self.log.read_text()}")

    def answers(self, pc) -> str:
        """The command that the maker's anti-cheat starts on `pc`."""
        return shlex.join(pc.command("tgos", "session", "--verifier", self.verifier.url, "--verifier-key", self.verifier.key, "--allow-insecure-http"))

    def play(self, account: str, pc, *options: str, server: str | None = None) -> subprocess.Popen:
        player = self.program("player.py", "--server", server or self.address, "--trust", str(self.certificate / "cert.pem"), "--account", account,
                              "--answer-with", self.answers(pc), *options, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.made.append(player)
        return player

    def stop(self) -> None:
        for one in self.made:
            if isinstance(one, subprocess.Popen):
                one.kill()
                one.communicate()
            else:
                one.power_off()
        if self.server:
            self.server.kill()
            self.server.wait()
            print(self.log.read_text())             # shown for a test that fails, and by -rP (evidence/player-session)
        self.verifier.kill()


@pytest.fixture
def table(tmp_path, maker, certificate, request):
    t = Table(tmp_path, maker, certificate)
    yield t
    print(f"--- {request.node.name}")
    t.stop()


def said(player: subprocess.Popen, seconds: int = 60) -> str:
    return player.communicate(timeout=seconds)[0]


@whole_pcs
def test_a_player_on_a_clean_pc_plays_and_is_asked_again(table):
    table.serve("--lab", "--ask-every", "0.5")
    pc = table.pc()
    player = table.play("anna", pc, "--moves", "15")
    out = said(player)
    assert player.returncode == 0 and "played 15 moves" in out, out + table.log.read_text()
    longer = table.play("anna", pc)                       # without an end: how many proofs fit into 15 moves depends on how fast the machine is
    table.wait_for(r"(?s)2 anna: connected.*" + r"anna: the PC has proved itself.*" * 3, 60)
    assert longer.poll() is None, said(longer) + table.log.read_text()


@whole_pcs
def test_no_move_counts_before_the_proof(table):
    table.serve("--lab")
    host, port = table.address.split(":")
    player = tls.Connection(socket.create_connection((host, int(port))), trust=str(table.certificate / "cert.pem"), host=host)
    for line in ({"login": "anna"}, {"move": 1}):
        player.send(json.dumps(line))
    assert "question" in json.loads(player.receive(10)) and json.loads(player.receive(10)) == {"refused": "prove your PC first"}
    player.close()


@pytest.mark.parametrize("option", [("--verifier-key", ""), ("--min-release", "newest")])
def test_the_example_does_not_start_with_a_setting_that_cannot_work(certificate, option):
    server = subprocess.run([sys.executable, str(EXAMPLE / "server.py"), "--certificate", "cert.pem", "--key", "key.pem", "--verifier-key",
                             base64.b64encode(bytes(32)).decode(), *option], env={"PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True, timeout=30)
    assert server.returncode == 2 and "error: " in server.stderr and "Traceback" not in server.stderr


@whole_pcs
def test_a_name_that_would_forge_a_line_of_the_log_is_refused(table):
    table.serve("--lab")
    host, port = table.address.split(":")
    for name in ("anna\n9 bert: the PC has proved itself", 7):
        player = tls.Connection(socket.create_connection((host, int(port))), trust=str(table.certificate / "cert.pem"), host=host)
        player.send(json.dumps({"login": name}))
        with pytest.raises(ConnectionError):
            player.receive(10)
        player.close()
    table.wait_for("2: gone: the login is no name")
    assert "bert" not in table.log.read_text()


@whole_pcs
def test_many_silent_connections_end_nobodys_game(table):
    """More than the server may have files open: it goes on, and so does the player who is in."""
    table.serve("--lab", "--ask-every", "1", "--most", "1000", files=60)
    player = table.play("anna", table.pc())
    table.wait_for("anna: the PC has proved itself")
    host, port = table.address.split(":")
    silent = [socket.create_connection((host, int(port))) for _ in range(80)]
    table.wait_for("no new connection: .*Too many open files")
    seen = table.log.read_text().count("anna: the PC has proved itself")
    table.wait_for(rf"(?s)(?:anna: the PC has proved itself.*){{{seen + 2}}}")
    assert table.server.poll() is None and player.poll() is None
    for one in silent:
        one.close()
    assert "played 1 moves" in said(table.play("bert", table.pc(), "--moves", "1"))


@whole_pcs
def test_the_server_takes_no_more_connections_than_it_may(table):
    table.serve("--lab", "--most", "2")
    host, port = table.address.split(":")
    first = [socket.create_connection((host, int(port))) for _ in range(2)]
    third = socket.create_connection((host, int(port)))
    third.settimeout(10)
    assert third.recv(1) == b"" and "3: refused: 2 connections are open" in table.wait_for("3: refused.*")
    for one in (*first, third):
        one.close()


@whole_pcs
def test_a_program_that_cannot_answer_is_said_in_plain_words(table):
    table.serve("--lab", "--answer-within", "3")
    player = table.program("player.py", "--server", table.address, "--trust", str(table.certificate / "cert.pem"), "--account", "anna", "--answer-with", "false",
                           stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    table.made.append(player)
    out = said(player)
    assert player.returncode == 1 and "Traceback" not in out and ("the program that answers has ended" in out or "no answer within 3 s" in out), out


@whole_pcs
@pytest.mark.parametrize("stop", [signal.SIGTERM, signal.SIGHUP])
def test_a_program_that_is_stopped_leaves_no_files(table, tmp_path, stop):
    """The keys' files are on the PC for as long as somebody plays, and an anti-cheat that is stopped stops this program too."""
    (work := tmp_path / "work").mkdir()
    with subprocess.Popen(["env", f"TMPDIR={work}", *shlex.split(table.answers(table.pc()))], stdin=subprocess.PIPE, stdout=subprocess.PIPE) as one:
        one.stdin.write(ask_line())
        one.stdin.flush()
        assert "answer" in json.loads(one.stdout.readline()) and len(list(work.iterdir())) == 1
        one.send_signal(stop)
        assert one.wait(20) == 2 and not list(work.iterdir())


@whole_pcs
def test_without_the_lab_switch_a_virtual_tpm_never_plays(table):
    table.serve()
    out = said(table.play("anna", table.pc(), "--moves", "1"))
    why = table.wait_for("anna: ended: (.*)")
    assert "after 0 moves" in out and "'met_on_virtual_tpm'" in why and "physical" in why, out + why
    assert "virtual" not in out and "could not be checked" in out, "the player is told what is meant for the log"


@whole_pcs
def test_a_pc_with_the_protections_off_does_not_play(table):
    table.serve("--lab")
    out = said(table.play("anna", table.pc("tgos-0.1.8-general"), "--moves", "1"))
    assert "after 0 moves" in out and "not_met" in out, out


@whole_pcs
def test_a_clean_pc_that_only_visits_another_server_does_not_answer_for_its_host(table):
    """The clean PC's player is on somebody else's server, and that server is itself a client of the real one: it hands the real server's
    question to the visitor and the visitor's answer to the real server. The clean PC answers for its own connection, which is another."""
    table.serve("--lab")
    pem, key = str(table.certificate / "cert.pem"), str(table.certificate / "key.pem")
    with socket.create_server(("127.0.0.1", 0)) as listener:
        visitor = table.play("anna", table.pc(), server=f"127.0.0.1:{listener.getsockname()[1]}")
        inside = tls.Connection(listener.accept()[0], certificate=pem, key=key)
    host, port = table.address.split(":")
    outside = tls.Connection(socket.create_connection((host, int(port))), trust=pem, host=host)
    outside.send(json.dumps({"login": json.loads(inside.receive(10))["login"]}))
    inside.send(outside.receive(10).decode())
    answer = inside.receive(30)
    assert "answer" in json.loads(answer), answer
    outside.send(answer.decode())
    end = json.loads(outside.receive(10))
    assert end == {"end": "the proof was made for another connection, account or question"}
    outside.close()
    inside.close()
    assert "ended" not in said(visitor)


@whole_pcs
def test_a_helper_that_leaves_ends_the_other_players_game(table):
    """The owner of the clean PC helps a player who sits elsewhere, and then turns that PC off."""
    table.serve("--lab", "--ask-every", "1", "--answer-within", "5")
    clean = table.pc()
    player = table.play("bert", clean)
    table.wait_for("bert: the PC has proved itself")
    clean.power_off()
    out = said(player)
    assert "no answer within 5 s" in out, out


@whole_pcs
def test_one_clean_pc_does_not_carry_two_players(table):
    table.serve("--lab", "--ask-every", "1")
    clean = table.pc()
    first = table.play("bert", clean)
    table.wait_for("bert: the PC has proved itself")
    second = table.play("carl", clean, "--moves", "15")
    assert "the same PC has proved itself for another account" in said(first)
    assert "played 15 moves" in said(second)


@whole_pcs
@pytest.mark.parametrize("next_start, why", [("tgos-0.1.8-protected", "restarted or slept"), ("tgos-0.1.8-general", "not_met")])
def test_a_restart_behind_a_living_connection_ends_the_game(table, next_start, why):
    """A game that runs on the PC that answers cannot outlive that PC's restart."""
    table.serve("--lab", "--ask-every", "2", "--answer-within", "20")
    clean = table.pc()
    player = table.play("bert", clean)
    table.wait_for("bert: the PC has proved itself")
    clean.power_on(next_start)
    out = said(player)
    assert why in out, out


@whole_pcs
def test_what_stays_possible_a_clean_pc_that_helps_all_along(table):
    """NOT stopped, and the page says so: a clean PC whose administrator answers for one player elsewhere for as long as that player plays.
    The player's program runs on no PC of TGOS at all here."""
    table.serve("--lab", "--ask-every", "0.5")
    out = said(table.play("bert", table.pc(), "--moves", "15"))
    assert "played 15 moves" in out


# --- the verifier's part ------------------------------------------------------------------------------------------------
def test_the_tpm_signs_a_binding_under_a_label_of_its_own():
    sid, secret, want = "ab" * 16, bytes(range(32)), bytes(range(32, 64))
    assert derive_nonce(sid, secret, want) == hashlib.sha256(b"tgos-attest-v1" + sid.encode() + secret + want).digest()
    assert derive_nonce(sid, secret, binding=want) == hashlib.sha256(b"tgos-attest-session-v1" + sid.encode() + secret + want).digest()


def test_the_verifier_refuses_a_binding_that_is_not_as_described(tmp_path):
    tpm, verifier, _, _ = _open_session(tmp_path)
    request = {"ek_public": agent.b64(tpm.ek_public), "ak_public": agent.b64(tpm.ak_public), "ek_certificate": agent.b64(tpm.ek_cert_der)}
    good = agent.b64(bytes(32))
    assert "session_id" in verifier.create_session({**request, "session_binding": good})
    for wrong in (agent.b64(bytes(31)), agent.b64(bytes(33)), "", 7, [good], "not base64"):
        with pytest.raises(ValueError):                     # VerifierError is a ValueError
            verifier.create_session({**request, "session_binding": wrong})
    with pytest.raises(VerifierError, match="takes the place of challenge"):
        verifier.create_session({**request, "session_binding": good, "challenge": good})


@whole_pcs
def test_an_answer_to_a_challenge_is_no_answer_for_a_connection(table):
    """Whoever asks a PC with `tgos attest --challenge`, of this version or an older one, gets nothing that a game server takes for a
    connection's proof: the TPM signs the two under different labels, and the verifier names them in different fields."""
    want = session.binding(bytes(32), bytes(32), "bert", 1)
    done = table.pc().attest(table.verifier.url, table.verifier.key, "--allow-insecure-http", "--challenge", want.hex())
    result = json.loads(done.stdout)["result"]
    assert result["relying_party_challenge"] == base64.b64encode(want).decode() and result["session_binding"] is None
