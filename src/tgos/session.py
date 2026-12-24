"""One PC's proof, tied to one player's connection (D-350, docs/one-pc-one-player.md).

A signed result says "a PC with this TPM started this way". It does not say that this PC is the one the player plays on: a PC that does not
pass can hand on the game server's challenge to one that does. So the proof is tied to the player's own connection. Both ends of a TLS 1.3
connection can export the same secret value (RFC 9846 section 7.5), and no other connection has it:

    exported = TLS-Exporter(EXPORTER_LABEL, context = nonce, 32 bytes)
    binding  = SHA-256(LABEL || LV(nonce) || LV(exported) || LV(account) || sequence)

LV(x) is x behind its length as two bytes, `account` is UTF-8, `sequence` four bytes, all big-endian. The game server makes a new nonce for
each question and computes the binding from ITS end of the connection; the PC computes it from its own. Nobody sends `exported`.

The agent sends the binding to the verifier in a field of its own, and the TPM signs it under a label of its own (evidence.derive_nonce).
So no answer to a `tgos attest --challenge` can pass for one, whatever version of TGOS gave it. The verifier learns neither the account nor
the connection. This module has the PC's part (answer_questions, the command `tgos session`) and the game server's part (PlayerSessions).
What stays possible is in the page: above all, a clean PC whose administrator helps one other player for as long as that player plays.
"""
from __future__ import annotations

import base64
import contextlib
import hashlib
import json
import random
import secrets
import struct
import threading
import time
from collections.abc import Callable, Hashable
from dataclasses import dataclass

from .evidence import strict_b64decode, strict_json_loads

EXPORTER_LABEL = "EXPERIMENTAL-tgos-session-v1"     # RFC 5705 section 4: labels that begin so need no registration
LABEL = b"tgos-session-binding-v1\0"
SIZE = 32                           # bytes of a nonce and of an exported value
MAX_ACCOUNT = 256                   # bytes of an account's name in UTF-8
MAX_LINE = 4096                     # bytes of one question to `tgos session`
VERIFIER_PATIENCE = 20              # seconds of silence after which `tgos session` gives a request up: an answer may take 60, so there is time to try again


def binding(nonce: bytes, exported: bytes, account: str, sequence: int) -> bytes:
    """What ties the answer to one question on one connection. ValueError for parts that are not as described above."""
    if not isinstance(account, str):
        raise ValueError("the account's name is text")
    name = account.encode("utf-8")
    if len(nonce) != SIZE or len(exported) != SIZE:
        raise ValueError(f"the nonce and the exported value have {SIZE} bytes each")
    if not 1 <= len(name) <= MAX_ACCOUNT:
        raise ValueError(f"the account's name has 1 to {MAX_ACCOUNT} bytes")
    if type(sequence) is not int or not 1 <= sequence < 2**32:
        raise ValueError("the sequence is a number from 1 to 4294967295")
    parts = b"".join(struct.pack(">H", len(p)) + p for p in (nonce, exported, name))
    return hashlib.sha256(LABEL + parts + struct.pack(">I", sequence)).digest()


# --- the PC's part ----------------------------------------------------------------------------------------------------
def answer_questions(questions, answers, make_attester: Callable) -> None:
    """Answer each question, a line of JSON on `questions`, with a line of JSON on `answers`, until the questions end.

    A question: {"nonce": base64, "exported": base64, "account": text, "sequence": number}. An answer: {"sequence": number, "answer": the
    signed result} or {"sequence": number, "error": why there is none}. Every question gets a line, whatever went wrong. `make_attester` gives an
    agent.Attester. Its keys stay prepared from one question to the next, also while the verifier is away, and are prepared anew after any other error and
    after the verifier refused the certificate of the TPM's maker: the maker's service is then asked for it again (D-468)."""
    from .agent.agent import VerifierAway, for_relying_party

    def put_away(old) -> None:
        if old is not None:
            with contextlib.suppress(Exception):            # a folder that cannot be removed costs no answer
                old.close()

    attester = None
    try:
        while line := questions.readline(MAX_LINE + 1):
            try:
                if len(line) > MAX_LINE:
                    raise ValueError(f"a question has at most {MAX_LINE} bytes")
                q = strict_json_loads(line)
                if not isinstance(q, dict) or not all(isinstance(q.get(k), str) for k in ("nonce", "exported", "account")):
                    raise ValueError("a question is a JSON object with nonce, exported, account and sequence")
                want = binding(strict_b64decode(q["nonce"]), strict_b64decode(q["exported"]), q["account"], q.get("sequence"))
                sequence = q["sequence"]
            except ValueError as exc:
                reply = {"sequence": None, "error": str(exc)}
            else:
                again = True
                try:
                    attester = attester or make_attester()
                    reply = {"sequence": sequence, "answer": for_relying_party(attester.attest(binding=want))}
                except Exception as exc:  # noqa: BLE001 - the game waits for a line, and a traceback would be none
                    again = isinstance(exc, VerifierAway)
                    reply = {"sequence": sequence, "error": str(exc) or type(exc).__name__}
                if attester is not None and (not again or attester.stale):
                    put_away(attester)
                    attester = None
            answers.write(json.dumps(reply) + "\n")
            answers.flush()
            if len(line) > MAX_LINE:            # where the next question begins is not known
                return
    finally:
        put_away(attester)


# --- the game server's part -------------------------------------------------------------------------------------------
def strict_rules(min_release: str | None = None, require_pass: tuple[str, ...] = (), baseline: int = 1) -> Callable[[dict], list[str]]:
    """The rules to start from, as a function from a signed result to what it lacks: `tgos verify-result --require-met --require-baseline 1`,
    with --require-min-release and --require-pass if given. A maker's own function can ask for more, such as a TPM
    (`result["subject"]["ek_pseudonym"]`) that is not banned. ValueError for a rule that no result could ever meet."""
    from .cli import CHECK_ID, _baseline_version, _release, _requirement_problems

    checks, number = list(require_pass), _baseline_version(str(baseline))
    if not all(isinstance(c, str) and CHECK_ID.fullmatch(c) for c in checks):
        raise ValueError("require_pass is a list of checks, as ('K-10', 'PM-1')")
    if min_release is not None and _release(min_release) is None:
        raise ValueError("min_release is not a release name, as 0.1.9")
    return lambda result: _requirement_problems(result, True, checks, min_release, number)


@dataclass
class _Player:
    account: str
    export: Callable[[bytes], bytes]        # the exported value of this connection for a nonce
    sequence: int = 0
    nonce: bytes | None = None              # of the question that waits for its answer
    judging: bool = False                   # an answer is here and answer() looks at it
    due: float = 0.0                        # until when the answer must be here and judged, or when the next question goes out
    tpm: str | None = None                  # from the first accepted answer on: the TPM, and its count of starts
    start: str | None = None


class PlayerSessions:
    """Which connections may play. The caller owns the connections: it sends the questions, hands the answers over, ends the connections
    that answer() and tick() name, and lets a player do only what may_play() allows, whatever way the player's data comes in. A connection
    is any value that a dict takes as a key and that never comes back, such as a running number: not a socket's number, nor an address.
    Safe to call from several threads.

    `rules` gets a signed result and returns a list of what it lacks; an empty one lets the player in. It may take its time, as for a look
    into a list of banned TPMs, and holds up nobody else.

    One TPM carries one account: when it proves itself for another one, the connections of the first end. So one PC cannot carry two players
    at once, and a player who reconnects or has two connections is not locked out. That holds within one object and one verifier: all
    servers of a game share one table, and all its verifiers the keys that name a TPM (docs/one-pc-one-player.md).

    The reasons are for the maker's log. None proves that somebody cheats: a PC that slept is a reason too, and a new connection and a new
    proof mend it."""

    def __init__(self, verifier_key: str, rules: Callable[[dict], list[str]], answer_within: float = 60, ask_every: float = 300,
                 clock: Callable[[], float] = time.monotonic):
        # Without a key every result would pass that carries any key of its own, and a server whose setting is missing would not know.
        try:
            known = isinstance(verifier_key, str) and len(strict_b64decode(verifier_key)) == 32
        except ValueError:
            known = False
        if not known:
            raise ValueError("verifier_key is the public key of the verifier whose results count: 32 bytes in base64")
        self.verifier_key, self.rules, self.answer_within, self.ask_every = verifier_key, rules, answer_within, ask_every
        self._clock, self._lock = clock, threading.RLock()
        self._players: dict[Hashable, _Player] = {}
        self._of_tpm: dict[str, set[Hashable]] = {}

    def open(self, connection: Hashable, account: str, export: Callable[[bytes], bytes]) -> dict:
        """A player has logged in as `account` on `connection`. Returns the first question. `export(nonce)` is TLS-Exporter(EXPORTER_LABEL,
        nonce, 32) of this connection, taken at the server's end of it and nowhere else; answer() calls it, in the thread that calls answer()."""
        with self._lock:
            if connection in self._players:
                raise ValueError("this connection is open already")
            binding(bytes(SIZE), bytes(SIZE), account, 1)           # refuses an account that no answer can be tied to
            self._players[connection] = _Player(account, export)
            return self._ask(connection)

    def _ask(self, connection: Hashable) -> dict:
        p = self._players[connection]
        p.sequence, p.nonce, p.due = p.sequence + 1, secrets.token_bytes(SIZE), self._clock() + self.answer_within
        return {"nonce": base64.b64encode(p.nonce).decode(), "sequence": p.sequence}

    def ask_now(self, connection: Hashable) -> dict | None:
        """A question for a player who has proved the PC, before tick() would ask: as before a ranked match, or while a level loads. None
        when no question can go out, because one is open or the connection is not. may_play() goes on answering for the older proof until
        the new one is judged: start the match when answer() has taken the new one."""
        with self._lock:
            p = self._players.get(connection)
            return None if p is None or p.nonce is not None or p.judging else self._ask(connection)

    def may_play(self, connection: Hashable) -> bool:
        """True from the first accepted answer until the connection ends or a question is overdue. So it turns False by itself when nobody
        calls tick() any more."""
        with self._lock:
            p = self._players.get(connection)
            asked = p is not None and (p.judging or p.nonce is not None)
            return p is not None and p.tpm is not None and self._clock() <= p.due + (0 if asked else self.answer_within)

    def answer(self, connection: Hashable, signed: dict) -> list[tuple[Hashable, str]]:
        """Judge the answer to the open question. Returns the connections to end now, each with the reason: this one when it is refused, or
        those of another account that the same TPM has carried until now."""
        arrived = self._clock()
        with self._lock:
            p = self._players.get(connection)
            if p is None:
                return [(connection, "this connection is not open")]
            nonce, sequence, due = p.nonce, p.sequence, p.due
            if nonce is not None and arrived <= due:
                p.nonce, p.judging, p.due = None, True, arrived + self.answer_within        # one answer to each question, and time to judge it
        try:            # without the lock: the maker's rules may be slow
            why = self._problem(p, nonce, sequence, arrived > due, signed)
        except Exception as exc:  # noqa: BLE001 - the connection has ended meanwhile, or the maker's rules failed: nobody plays on that
            why = f"the answer could not be judged ({type(exc).__name__}: {exc})"
        with self._lock:
            if self._players.get(connection) is not p:
                return [(connection, "this connection is not open")]
            if why:
                self.close(connection)
                return [(connection, why)]
            p.tpm, p.start = signed["result"]["subject"]["ek_pseudonym"], signed["result"]["quote"]["counters_tag"]
            p.judging = False
            p.due = self._clock() + self.ask_every * random.uniform(0.8, 1.2)       # so that not all PCs are asked at once
            mine = self._of_tpm.setdefault(p.tpm, set())
            others = [c for c in mine if self._players[c].account != p.account]
            mine.add(connection)
            for c in others:
                self.close(c)
            return [(c, "the same PC has proved itself for another account") for c in others]

    def _problem(self, p: _Player, nonce: bytes | None, sequence: int, late: bool, signed: dict) -> str:
        """Why the answer is refused, or "". The order matters: the maker's rules, and with them a list of banned TPMs, see only a result
        that was made for this very question, so nobody can hand in another player's proof to harm that player."""
        from .verifier.service import verify_result_signature

        if nonce is None:
            return "an answer to no question"
        if late:
            return self._late()
        if not isinstance(signed, dict) or not verify_result_signature(signed, self.verifier_key):
            return "the answer is not signed by our verifier"
        # The nonce is new and the time since we asked is ours, so the proof is fresh by our own clock. The result's own lifetime is by the
        # verifier's clock; it adds nothing here, and clocks that differ would lock players out.
        result = signed["result"]
        want = binding(nonce, p.export(nonce), p.account, sequence)
        if result.get("session_binding") != base64.b64encode(want).decode():
            return "the proof was made for another connection, account or question"
        problems = self.rules(result)
        if not isinstance(problems, list):
            return "the rules gave no list of what the result lacks"
        if problems:
            return "; ".join(problems)
        subject, quote = result.get("subject"), result.get("quote")
        tpm = subject.get("ek_pseudonym") if isinstance(subject, dict) and subject.get("ek_pseudonym_bound") is True else None
        start = quote.get("counters_tag") if isinstance(quote, dict) else None
        if not (isinstance(tpm, str) and tpm and isinstance(start, str) and start):
            return "the result does not say which TPM answered, or in which of its starts"
        if p.tpm is not None and tpm != p.tpm:
            return "another PC answered than before"
        if p.start is not None and start != p.start:
            return "the PC that answers was restarted or slept while the player stayed connected"
        return ""

    def _late(self) -> str:
        return f"no answer within {self.answer_within:g} s"

    def tick(self) -> tuple[list[tuple[Hashable, dict]], list[tuple[Hashable, str]]]:
        """Call this about once a second. Returns the questions to send now and the connections to end now, each with its connection."""
        with self._lock:
            now, ask, end = self._clock(), [], []
            for connection, p in list(self._players.items()):
                if now <= p.due:
                    continue
                if p.nonce is None and not p.judging:
                    ask.append((connection, self._ask(connection)))
                else:
                    self.close(connection)
                    end.append((connection, "judging the answer took too long" if p.judging else self._late()))
            return ask, end

    def give_time(self, seconds: float) -> None:
        """The verifier is down: everybody whose PC has proved itself gets this much more time; nobody new gets in. Call it when the game
        server's own look at the verifier says so, never because a player's PC does, and only up to a limit of your own."""
        with self._lock:
            for p in self._players.values():
                if p.tpm is not None:
                    p.due += seconds

    def close(self, connection: Hashable) -> None:
        """The player has left, or the caller has ended the connection. Nothing of this player's may count from now on."""
        with self._lock:
            p = self._players.pop(connection, None)
            if p is not None and p.tpm is not None:
                self._of_tpm[p.tpm].discard(connection)
                if not self._of_tpm[p.tpm]:
                    del self._of_tpm[p.tpm]
