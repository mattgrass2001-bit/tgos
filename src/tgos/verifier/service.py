"""TGOS development verifier: appraises TPM evidence against EAC Linux v2-style platform requirements.

This is an independent, open verifier for development and for distribution maintainers. Its results are
labelled as such and are never presented as an anti-cheat vendor's decision.
"""
from __future__ import annotations

import base64
import contextlib
import ctypes
import hashlib
import hmac
import io
import ipaddress
import json
import math
import os
import re
import secrets
import socket
import struct
import sys
import threading
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from .. import __version__
from ..eventlog import ima as imamod
from ..eventlog import tcg
from ..evidence import (QUOTE_BANK, REQUIRED_BOUND_PCRS, Evidence, derive_nonce, refuse_unpaired_surrogates,
                        strict_b64decode, strict_json_loads, unb64)
from ..evidence import _no_constant as evidence_no_constant
from ..policy import baseline
from ..policy import measured as mbmod
from ..policy.bootfiles import ListUnreadable
from ..policy.checks import FAIL, UNKNOWN, Check, EvalContext, RuntimeState, eac_v2_verdict, evaluate, gap_excused
from ..policy.tpmfirmware import tpm_firmware_check
from ..policy.wellknown import WellKnownKeys
from ..tpm import credential, ekcert, keyproof, quote
from ..tpm import structures as s

DISCLAIMER = ("Result of the TGOS DEVELOPMENT verifier. It checks published platform requirements independently; "
              "it is NOT an attestation accepted by Epic Games / Easy Anti-Cheat, BattlEye, Activision RICOCHET or any "
              "other anti-cheat vendor, whose services make their own decisions.")
SESSION_TTL = 120                    # seconds a session is kept at most (its answer may wait for an appraisal slot)
# Seconds from the challenges to the last byte of the answer (KI-405, D-366). CVE-2026-6727 lets a PC's administrator
# open an RSA challenge by timing decryptions of its TPM, about one for each bit; the TCG (VRT0011) asks a verifier for a
# strict limit and for several challenges at once. A session has the credential and keyproof.KEYS keys, each to be opened on
# its own; the keys alone take 3 x 2048 decryptions. In 30 s that needs a TPM that does one in 5 ms.
ANSWER_LIMIT = 30
# Request bodies are limited PER ENDPOINT, and the endpoint is known before a byte of the body is read (review PROTO-1:
# json.loads used to run on up to 32 MiB of any POST before routing, ~45x memory amplification). Sizes derived from the
# real agent's requests (evidence/fixes/round4/protocol/genuine-request-stats.txt): the largest genuine evidence is
# ~127 KB (IMA list 46 KB of base64), the largest session request the verifier admits at all (16 chain certificates of
# 16 KiB, a 16 KiB EK certificate) ~373 KB.
MAX_BODY = 32 * 1024 * 1024          # POST /v1/sessions/<id>/evidence: carries the IMA list (ima_policy=tcb lists can
                                     # exceed 8 MiB; threat-model row D: larger fails closed with 413)
MAX_SESSION_BODY = 1024 * 1024       # POST /v1/sessions
# The EK certificate and each ek_chain certificate, once base64 is decoded. Refused before the certificate is parsed
# (review RE-5: one 760,000-byte OID in a ~1 MB session request cost 44 s of CPU in the certificate parser, before any
# signature check and outside the appraisal slots). Real EK certificates are 1-2 KB.
MAX_CERTIFICATE = 16 * 1024
MAX_OPEN_SESSIONS = 1024             # created but not yet used/expired sessions; 503 beyond (bounds session memory)
# Evidence is parsed and appraised by at most MAX_APPRAISALS requests at a time; the others wait up to APPRAISAL_WAIT
# seconds, then get 503. With MAX_CONNECTIONS buffered bodies this bounds the verifier's memory (lab/verifier-start.sh
# MemoryMax is derived from it), provided that freed bodies leave the process: give_freed_bodies_back().
MAX_APPRAISALS = 2
APPRAISAL_WAIT = 60
# IMA entries parsed per appraisal (the parser keeps ~300 bytes of objects per entry). A genuine SHA-2 ima-ng entry - the
# only kind whose boot_aggregate can seal - is at least 88 bytes, so a list that fits in MAX_BODY (24 MiB once base64 is
# decoded) has at most ~286,000 entries: the cap never refuses such a list, and it stops a TPM-holding client from making
# one appraisal hold ~760,000 minimal 33-byte entries (measured: evidence/fixes/round4/protocol/memory-bound.txt).
MAX_IMA_ENTRIES = 300_000
# HTTP front end (review verifier-10): at most MAX_CONNECTIONS requests are served at once (503 beyond that); a client
# gets IO_TIMEOUT seconds per socket operation and REQUEST_DEADLINE seconds in total to deliver its request, so a
# stalled or trickling client can neither pin an unbounded number of threads nor hold a slot for ever.
MAX_CONNECTIONS = 16
IO_TIMEOUT = 30
REQUEST_DEADLINE = 120
# Per CLIENT ADDRESS (review P-SESS: one unauthenticated client filled all 1,024 session slots in 0.19 s, and could hold all
# 16 connection slots). An address (client_key) may have MAX_SESSIONS_PER_CLIENT sessions open (429 beyond) and is served
# on MAX_CONNECTIONS_PER_CLIENT connections at a time; more of its connections wait up to CLIENT_SLOT_WAIT seconds for
# one of them to finish, then get 429. So one address holds at most 1/16 of the session table and half of the connection
# slots. What this cannot do: it takes 16 addresses to fill the table and 2 to take every slot, and clients that share
# one address share its limits.
# Honest margin, for many attesters behind ONE address (a NAT; all lab guests together, QEMU makes them 127.0.0.1): a session
# is open from POST /v1/sessions to its evidence, at most 1 s in all 87 genuine lab attestations (virtual TPMs; a physical
# TPM takes longer), or for SESSION_TTL if it is abandoned; 64 is 64 attestations in progress at the same time. Simultaneous
# requests wait instead of being refused: 32 evidence uploads sent at the same instant from one address are all served
# (evidence/fixes/round4b/protocol/psess_nat_burst.txt, psess_session_open_time.txt).
# Behind a reverse proxy every client has the proxy's address: set both to the global limits (which switches the
# per-address limits off) and limit clients in the proxy.
MAX_SESSIONS_PER_CLIENT = 64         # 1/16 of MAX_OPEN_SESSIONS; `tgos verifier` keeps the ratio if that is changed
MAX_CONNECTIONS_PER_CLIENT = 8       # half of MAX_CONNECTIONS; likewise
CLIENT_SLOT_WAIT = 10
# Disk (threat model §4.5 "fill the verifier's disk", D-108, E-217): every appraisal keeps its evidence body (up to
# MAX_BODY, and up to three times that once re-encoded as canonical JSON with \u escapes) and its signed result in
# <state>/results/, and every refusal adds a line to <state>/audit.jsonl. Before E-217 nothing bounded either: one client
# address stored 1.6 GiB in 30 s (evidence/fixes/round4b/protocol/psess_appraisal_load.txt). results/ is kept under
# STORE_LIMIT bytes: the oldest files (by modification time, also those from before a restart) are removed first, and an
# evidence body larger than the whole limit is not kept. audit.jsonl is renamed to audit.jsonl.1 once it reaches
# AUDIT_LIMIT bytes (.1 becomes .2, and so on), and AUDIT_KEEP old files are kept. Each audit field is cut to AUDIT_TEXT
# characters and AUDIT_ITEMS list items, so one line has at most a few KiB; a line that would take audit.jsonl past
# AUDIT_LIMIT rotates it first. So the state directory holds at most about STORE_LIMIT + (AUDIT_KEEP + 1) * AUDIT_LIMIT bytes, plus its two key
# files, as long as the verifier is the only writer there (files that others add are counted from the next start). The
# price: a client that sends enough pushes older evidence, results and audit lines out. An operator who must keep them
# copies them elsewhere first.
STORE_LIMIT = 1024 * 1024 * 1024
AUDIT_LIMIT = 64 * 1024 * 1024
AUDIT_KEEP = 3
AUDIT_TEXT = 300
AUDIT_ITEMS = 10
ATTESTER_REPORTED = "attester-reported"
PLATFORM_NOTE = ("tpm_* and ek_chain come from the EK certificate chain and are filled in only after TPM-1's proofs that this "
                 "TPM holds the AK (basis 'tpm'; attestation_key says which there were). virtualization, kernel and os "
                 "are ATTESTER-REPORTED by the agent's software: not TPM-bound. They never help a verdict; a virtual machine that "
                 "says so loses met (D-355).")


class VerifierError(ValueError):
    pass


class VerifierBusy(VerifierError):
    """Refused for capacity (503 + Retry-After), not because the request was wrong."""


class VerifierClientLimit(VerifierBusy):
    """Refused because THIS client address is at its own limit (429 + Retry-After); others are still served."""


class VerifierStorage(Exception):
    """The verifier could not write its record (a full or read-only disk). 503 + Retry-After: the request was not wrong, and
    a result that cannot be recorded is not given (KI-202)."""


def client_key(host: str) -> str:
    """What the per-client limits count: the peer's IPv4 address. Where ONE client can use many addresses, they count as one:
    all of 127.0.0.0/8 (and ::1), because a local process picks any of them as its source; and an IPv6 /56, because a
    subscriber chooses freely within its prefix (/56 is what RIPE-690 section 4.2.2 recommends per residential customer).
    IPv6 is for servers built on make_handler() with an IPv6 listener: `tgos verifier` itself listens on IPv4 only."""
    try:
        ip = ipaddress.ip_address(host.split("%", 1)[0])       # without an IPv6 zone index
    except ValueError:
        return host[:100]
    ip = getattr(ip, "ipv4_mapped", None) or ip                # ::ffff:a.b.c.d is a.b.c.d
    if ip.is_loopback:
        return "127.0.0.0/8"
    return str(ip) if ip.version == 4 else str(ipaddress.IPv6Network((int(ip) >> 72 << 72, 56)))


class ClientSlots:
    """At most `limit` concurrent holders per client address (P-SESS). limit None: the addresses are not limited. A caller
    that waits for a slot waits for its own address's holders only; other addresses are never affected."""

    def __init__(self, limit: int | None):
        self.limit = limit
        self._held: dict[str, int] = {}                        # only addresses that hold a slot right now
        self._changed = threading.Condition()

    def held(self, client: str) -> int:
        return self._held.get(client, 0)

    def acquire(self, client: str, wait: float = 0) -> bool:
        with self._changed:
            if self.limit is not None and not self._changed.wait_for(lambda: self.held(client) < self.limit, wait):
                return False
            self._held[client] = self.held(client) + 1
            return True

    def release(self, client: str) -> None:
        with self._changed:
            left = self.held(client) - 1
            if left > 0:
                self._held[client] = left
            else:
                self._held.pop(client, None)
            self._changed.notify_all()


# --- request bodies: bounded BEFORE json.loads (review PROTO-1) ------------------------------------------------------
@dataclass(frozen=True)
class JsonLimits:
    """What one endpoint accepts, checked on the raw bytes before json.loads.

    Only a document's STRUCTURE amplifies memory when it is parsed: every array, object, key and scalar becomes a Python
    object, while strings cost about their own length. So the structure is bounded: at most `max_containers` arrays and
    objects, `max_items` separators (',' + ':' - an upper bound for the number of keys and values), `max_quotes` '"'
    (twice the number of strings), `max_escapes` backslashes and `max_depth` nesting levels. The counts run over the
    whole body, strings included, so they can only over-estimate the structure. Genuine maxima and the margins are in
    evidence/fixes/round4/protocol/genuine-request-stats.txt."""
    name: str
    max_bytes: int
    max_depth: int
    max_containers: int
    max_items: int
    max_quotes: int
    max_escapes: int


# Session request: genuine maxima depth 2, 2 containers, 24 separators, 50 quotes (with a 16-certificate ek_chain).
SESSION_LIMITS = JsonLimits("session request", MAX_SESSION_BODY, 8, 64, 4096, 8192, 1024)
# Evidence: genuine maxima depth 6, 32 containers, 340 separators, 548 quotes, no escapes (lab VMs, few IOMMU groups).
# A physical machine with 512 IOMMU groups of two devices each needs ~2,100 containers, ~22,000 separators and ~40,000
# quotes (runtime.iommu_group_devices); the limits leave about ten times that. The IMA list is ONE base64 string.
EVIDENCE_LIMITS = JsonLimits("evidence", MAX_BODY, 32, 20_000, 250_000, 500_000, 65_536)
# The depth scan's tokens: a string, or one bracket. A string runs from '"' to the next unescaped '"' - or, if it is never
# closed, to the END OF THE BODY (review DS-1). The terminator `(?:"|\\?\Z)` therefore always matches once a '"' starts a
# token: no match attempt ever fails, nothing backtracks, and every byte is scanned once (linear). The round-4 form
# required a closing '"', so an unterminated string made the attempt fail at its opening quote and again at every
# escaped quote inside it, each time after scanning to the end: O(escaped quotes x body), ~10 s of CPU with the GIL held
# for one unauthenticated 1 MiB session request, hours for a 32 MiB evidence body. Brackets after an unterminated
# string are not counted; json.loads rejects such a body before it builds anything past that string. Checked against
# a byte state machine and json.loads, exhaustively for every short body over the characters that matter, and timed at the
# endpoint limits: evidence/fixes/round4b/protocol/ds1_exhaustive.txt and ds1_verify_candidate.txt.
_JSON_TOKEN = re.compile(rb'"[^"\\]*(?:\\.[^"\\]*)*(?:"|\\?\Z)|[\[\]{}]', re.DOTALL)


def json_body_problem(raw: bytes, limits: JsonLimits) -> str | None:
    """Why `raw` must not be handed to json.loads, or None. Linear in len(raw) for every input and allocation-free for
    oversized structures: byte counts first (C speed), then - only when they are within the limits and could exceed the
    depth - one pass over the string and bracket tokens to measure the nesting depth (brackets inside strings do not
    count; an unterminated string extends to the end of the body)."""
    if len(raw) > limits.max_bytes:
        return f"{limits.name} body of {len(raw)} bytes exceeds the limit of {limits.max_bytes} bytes"
    if not raw.isascii():
        return f"{limits.name} body must be ASCII JSON (the TGOS agent escapes every non-ASCII character)"
    opening, closing = raw.count(b"[") + raw.count(b"{"), raw.count(b"]") + raw.count(b"}")
    if max(opening, closing) > limits.max_containers:
        return f"{limits.name} has more than {limits.max_containers} JSON arrays/objects"
    if raw.count(b",") + raw.count(b":") > limits.max_items:
        return f"{limits.name} has more than {limits.max_items} JSON keys/values"
    if raw.count(b'"') > limits.max_quotes:
        return f"{limits.name} has more than {limits.max_quotes // 2} JSON strings"
    if raw.count(b"\\") > limits.max_escapes:
        return f"{limits.name} has more than {limits.max_escapes} escape sequences"
    if opening <= limits.max_depth:            # the depth can never exceed the number of opening brackets
        return None
    depth = 0
    for m in _JSON_TOKEN.finditer(raw):        # at most 2 x max_containers + max_quotes / 2 tokens
        c = raw[m.start()]
        if c in (0x5B, 0x7B):
            depth += 1
            if depth > limits.max_depth:
                return f"{limits.name} is nested deeper than {limits.max_depth} levels"
        elif c in (0x5D, 0x7D):
            depth -= 1
    return None


_no_constant = evidence_no_constant   # kept for evidence/fixes/round4b/protocol/ds1_json_loads_shapes.py


def parse_request_json(raw: bytes, limits: JsonLimits) -> dict:
    """The request body as a JSON object, or VerifierError. json.loads runs only after json_body_problem() passed. It
    reads strictly (evidence.strict_json_loads): a key twice, NaN, Infinity or a number that overflows to infinity
    (1e999, audit VER-5) is refused, so nothing non-standard can reach a signed result."""
    problem = json_body_problem(raw, limits)
    if problem:
        raise VerifierError(problem)
    try:
        body = strict_json_loads(raw)
    except (ValueError, RecursionError) as exc:
        raise VerifierError(f"request body is not valid JSON: {str(exc)[:200]}") from None
    if not isinstance(body, dict):
        raise VerifierError("request body must be a JSON object")
    return body


# --- signed result lifetime (review PROTO-2) -------------------------------------------------------------------------
RESULT_MAX_LIFETIME = 24 * 3600      # a result claiming to stay valid longer than this is implausible, never current
CLOCK_SKEW = 300                     # how far the reader's clock may be behind the verifier's before a result counts as
                                     # 'early' (D-175). It is also how much longer a result can stay current that way.
CLOCKS_DIFFER = 60                   # seconds between the attested PC's clock and the verifier's that are worth a word


def _finite_number(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        f = float(v)
    except OverflowError:
        return None
    return f if math.isfinite(f) else None


def _utc(ts: float) -> str:
    """A time stamp for people. A signed number outside the calendar stays a number."""
    try:
        return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(ts))
    except (OverflowError, ValueError, OSError):
        return str(int(ts))


def result_lifetime(result, now: float | None = None) -> tuple[str, str]:
    """How long a signed result may be relied on, by THIS machine's clock. Returns (state, text):
      'valid'   - issued_at and expires_at are finite numbers, 0 < expires_at - issued_at <= RESULT_MAX_LIFETIME, and
                  `now` is not past expires_at and not before issued_at (but for CLOCK_SKEW);
      'expired' - the same, but `now` is past expires_at;
      'early'   - the same, but `now` is more than CLOCK_SKEW before issued_at (D-175). One of the two clocks is wrong, so
                  the age of the result is not known. Without this state a PC whose clock went back to 2001 called every
                  old result valid, and a verifier ten years ahead gave results that stayed valid for ten years;
      'invalid' - expires_at or issued_at missing, not a finite number, or an impossible lifetime. A result without a valid
                  expires_at (results of older TGOS verifiers, which did not set it, or a malformed one) is NEVER
                  current: 'valid forever' is not a lifetime."""
    now = time.time() if now is None else now
    if not isinstance(result, dict):
        return "invalid", "not a result object"
    issued, expires = _finite_number(result.get("issued_at")), _finite_number(result.get("expires_at"))
    if expires is None:
        why = ("expires_at missing: older TGOS verifiers did not set it" if result.get("expires_at") is None else
               f"expires_at is not a finite number: {str(result.get('expires_at'))[:40]!r}")
        return "invalid", f"no valid expires_at ({why}), so it is never current"
    if issued is None:
        why = "missing" if result.get("issued_at") is None else f"not a finite number: {str(result.get('issued_at'))[:40]!r}"
        return "invalid", f"no valid issued_at ({why}), so it is never current"
    if not 0 < expires - issued <= RESULT_MAX_LIFETIME:
        return "invalid", (f"implausible lifetime expires_at - issued_at = {expires - issued:.0f} s (must be more than 0 "
                           f"and at most {RESULT_MAX_LIFETIME} s), so it is never current")
    if now > expires:
        return "expired", f"EXPIRED at {_utc(expires)} ({now - expires:.0f} s ago by this machine's clock)"
    if now < issued - CLOCK_SKEW:
        return "early", (f"issued at {_utc(issued)}, which is {issued - now:.0f} s in the future by this machine's clock: "
                         "this clock or the verifier's is wrong, so the age of the result is not known")
    return "valid", f"valid until {_utc(expires)} ({expires - now:.0f} s left by this machine's clock)"


def clock_note(signed: dict) -> str:
    """What to say about the two clocks when a result came in: "" if they agree within CLOCKS_DIFFER seconds, or if the agent
    recorded no time. For people only: unsigned, and nothing is ever current because of it."""
    result = signed.get("result")
    issued = result.get("issued_at") if isinstance(result, dict) else None
    received = signed.get("received_at")
    if any(isinstance(v, bool) or not isinstance(v, (int, float)) or not abs(v) < 2 ** 40 for v in (issued, received)):
        return ""
    ahead = received - issued
    if abs(ahead) <= CLOCKS_DIFFER:
        return ""
    return (f"when this result arrived, this PC's clock was {_span(abs(ahead))} {'ahead of' if ahead > 0 else 'behind'} the "
            "verifier's. One of the two is wrong; check this PC's date and time first")


def _span(seconds: float) -> str:
    for size, unit in ((365 * 86400, "years"), (86400, "days"), (3600, "hours"), (60, "minutes")):
        if seconds >= 2 * size:
            return f"about {seconds / size:.0f} {unit}"
    return f"{seconds:.0f} seconds"


def _uptime() -> float:
    """Seconds since the machine started, with the time it slept. The lifetime of a session is counted with it, never with the
    wall clock: a clock set back kept sessions open for as long as the step, and one set forward ended them all (KI-201).
    CLOCK_MONOTONIC stands still while the machine sleeps, so a session would outlive the night."""
    return time.clock_gettime(getattr(time, "CLOCK_BOOTTIME", time.CLOCK_MONOTONIC))


@dataclass
class Session:
    id: str
    ek: s.PublicArea
    ak: s.PublicArea
    ak_public_raw: bytes
    ek_result: ekcert.EKCertResult
    secret: bytes
    created: float = field(default_factory=_uptime)      # by _uptime(), not the wall clock
    used: bool = False
    challenge: bytes = b""          # optional relying-party nonce, mixed into the quote nonce
    binding: bytes = b""            # or what ties the result to a player's connection, under a label of its own (D-350)
    ek_pseudonym: str = ""          # Verifier.ek_pseudonym(ek), computed once when the session is created
    client: str | None = None       # client_key() of the address that created it (per-client session limit)
    key_challenges: tuple[keyproof.Challenge, ...] = ()     # the keys with which the TPM must certify the AK (D-365)


def canonical(obj) -> bytes:
    """The signed form: sorted keys, no spaces, standard JSON only. A non-finite number (audit VER-5) or an unpaired
    surrogate (review RV-2) raises ValueError instead of becoming NaN, Infinity or a lone "\\ud800" escape, which
    strict JSON readers cannot read or read differently."""
    refuse_unpaired_surrogates(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()


RESULT_TTL = 600  # seconds a signed result is meant to be relied on
PCR_BANKS = (QUOTE_BANK,)   # the banks the verifier takes PCR values for; a quote that selects another is refused
# subject.ek_pseudonym, version 2 (audit TPM-2): an HMAC of this label and the EK's DER SubjectPublicKeyInfo. Version 1
# (up to dev 37794b8) was an HMAC of the ek_public bytes of the request, so every pseudonym changed value with version 2.
EK_PSEUDONYM_LABEL = b"tgos-ek-pseudonym-v2\x00"
# quote.counters_tag (E-382, D-184): an HMAC of this label, the TPM's pseudonym and the quote's reset and restart counters
TPM_COUNTERS_LABEL = b"tgos-tpm-counters-v1\x00"


def _write_private(path: Path, data: bytes) -> None:
    """Create a secret file that is never world-readable, not even briefly (review verifier-13)."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as f:
        f.write(data)


class ResultStore:
    """<state>/results/ under a size limit (D-108). It counts the files it found when it was made and the files it wrote
    since; to make room it removes the oldest first (by modification time, then name). A file that someone else removed
    is skipped, and one that someone else added is not counted until the next start. Thread-safe."""

    def __init__(self, path: Path, limit: int):
        if limit < 1:
            raise ValueError("the store limit must be at least 1 byte")
        self.path, self.limit = Path(path), limit
        self.path.mkdir(mode=0o700, exist_ok=True)
        self.lock = threading.Lock()
        found = []
        with os.scandir(self.path) as entries:
            for e in entries:
                if e.is_file(follow_symlinks=False):
                    st = e.stat(follow_symlinks=False)
                    found.append((st.st_mtime_ns, e.name, st.st_size))
        found.sort()
        self.files: OrderedDict[str, int] = OrderedDict((name, size) for _, name, size in found)   # oldest first
        self.used = sum(self.files.values())

    def holds(self, name: str) -> bool:
        with self.lock:
            return name in self.files

    def put(self, name: str, data: bytes) -> bool:
        """Write `data` as `name` after removing the oldest files until it fits. Data larger than the whole limit is not
        written, and nothing is removed for it: returns False. A file that cannot be removed stays counted and the next
        oldest goes instead; if that cannot make room, nothing is written (False). A failed write raises and leaves no
        partial file."""
        if len(data) > self.limit:
            return False
        target = self.path / name
        with self.lock:
            previous = self.files.pop(name, None)        # the same content-addressed body again: counted once
            if previous is not None:
                self.used -= previous
            stuck: list[tuple[str, int]] = []
            while self.used + len(data) > self.limit and self.files:
                oldest, size = self.files.popitem(last=False)
                try:
                    (self.path / oldest).unlink()
                except FileNotFoundError:
                    pass                                  # removed by someone else: no longer on the disk
                except OSError:
                    stuck.append((oldest, size))          # still on the disk (review RD-3): still counted
                    continue
                self.used -= size
            for kept, size in reversed(stuck):
                self.files[kept] = size
                self.files.move_to_end(kept, last=False)
            if self.used + len(data) > self.limit:
                if previous is not None:                 # the earlier copy is still there
                    self.files[name] = previous
                    self.used += previous
                return False
            try:
                with open(target, "wb") as f:
                    f.write(data)
            except OSError:
                try:
                    if target.is_file() and not target.is_symlink():
                        target.unlink()
                except OSError:
                    pass
                raise
            self.files[name] = len(data)
            self.used += len(data)
            return True


def bind_ima_pcr10(quote_message: bytes, quote_signature: bytes, pcr_values: dict[str, dict[int, bytes]],
                   ima_raw: bytes | None, event_log: tcg.EventLog | None,
                   tpm_pcrs: dict[int, bytes] | None = None) -> tuple[imamod.BootSeal, str]:
    """Derive the quoted SHA-256 PCR 10 from the IMA measurement list - never from the attester - and evaluate the
    IMA boot_aggregate seal (review eventlog-1/policy-2).

    The agent reads the list right after quoting, so it may end with entries extended after the quote: the bound part
    is the SHORTEST prefix whose replayed PCR 10 reproduces the TPM-signed pcrDigest together with the other values in
    `pcr_values` (modified in place: PCR 10 is removed, then set from that replay). Without a list, PCR 10 can only
    take its reset value (an empty list). The returned seal is final only if the quote then verifies.
    Returns (seal, note for the MB-1 detail)."""
    sha256 = pcr_values.setdefault("sha256", {})
    sha256.pop(imamod.IMA_PCR, None)
    try:
        att, sig = s.parse_attest(quote_message), s.parse_signature(quote_signature)
        covered = any(sel.hash_alg == s.ALG_SHA256 and imamod.IMA_PCR in sel.pcrs for sel in att.pcr_selections)
    except s.TPMParseError:
        att, sig, covered = None, None, False
    ima_log = None
    if ima_raw is not None:
        try:
            ima_log = imamod.parse(ima_raw, max_entries=MAX_IMA_ENTRIES)
        except imamod.ImaLogError as exc:
            return (imamod.BootSeal(imamod.SEAL_MISSING, f"IMA measurement list rejected: {exc}"),
                    "IMA measurement list rejected, so the quoted PCR 10 cannot be derived." if covered else "")
    if not covered:
        if ima_log is None:
            return imamod.BootSeal(imamod.SEAL_NO_EVIDENCE, "No IMA measurement list was supplied and the quote does "
                                   "not cover PCR 10, so the IMA boot_aggregate seal is unavailable."), ""
        return imamod.BootSeal(imamod.SEAL_MISSING, "The quote does not cover PCR 10, so the IMA measurement list "
                               "cannot be bound to the TPM."), ""
    prefixes = (ima_log or imamod.ImaLog()).replay_prefixes("sha256", imamod.IMA_PCR)
    try:
        # One hash of (prefix value || the PCR values after PCR 10) per prefix; the values before it are hashed once.
        # With the parser's limits and _admit's bank check that is at most 32 + 13 x 32 bytes per prefix (audit TPM-1).
        bound = quote.first_matching_pcr_value(att, pcr_values, sig.hash_alg, "sha256", imamod.IMA_PCR, prefixes)
    except (KeyError, s.TPMParseError):  # another PCR value is unusable: verify_quote reports it
        bound = None
    sha256[imamod.IMA_PCR] = prefixes[bound if bound is not None else -1]
    if ima_log is None:
        if bound == 0:
            return imamod.BootSeal(imamod.SEAL_NO_EVIDENCE, "No IMA measurement list was supplied and the quoted PCR "
                                   "10 is in its reset state: IMA did not measure this boot.", ima_entries_bound=0), \
                "PCR 10 is in its reset state (no IMA measurements)."
        return (imamod.BootSeal(imamod.SEAL_NO_EVIDENCE, "No IMA measurement list was supplied, so the quoted PCR 10 "
                                "cannot be derived (it is never taken from the attester)."),
                "PCR 10 is quoted but no IMA measurement list was supplied to derive it.")
    if bound is None:
        return (imamod.BootSeal(imamod.SEAL_MISSING, "No prefix of the IMA measurement list, together with the "
                                "replayed event log, reproduces the TPM-signed PCR digest, so its boot_aggregate is not "
                                "TPM-bound."),
                "No prefix of the IMA measurement list reproduces the quoted PCR 10.")
    return (imamod.check_boot_aggregate(ima_log, bound, event_log, tpm_pcrs=tpm_pcrs),
            f"PCR 10 equals the replay of the first {bound} of {len(ima_log.entries)} IMA measurements.")


def runtime_cmdline_check(mb: mbmod.MeasuredBoot | None, rt: RuntimeState, log_bound: bool) -> Check:
    """MB-3: the attester-reported /proc/cmdline against the measured kernel_cmdline. Always emitted (review
    verifier-5): when either side is missing the row is UNKNOWN and says which side and why, never silently absent."""
    from ..policy import cmdline as kcmd

    def row(status: str, detail: str, remediation: str = "") -> Check:
        return Check("MB-3", "Running kernel matches the measured boot", status, "runtime", detail, remediation,
                     "TGOS-MB-3")

    if mb is None:
        return row(UNKNOWN, "No measured boot data (event log missing or rejected, see MB-1), so the attester-reported "
                            "/proc/cmdline cannot be compared with a measured kernel command line.")
    if mb.kernel_cmdline is None:
        return row(UNKNOWN, "The TPM-bound event log measures no kernel command line (no GRUB kernel_cmdline event in "
                            "PCR 8, e.g. a UKI or direct EFI-stub boot), so the attester-reported /proc/cmdline cannot "
                            "be compared with a measured value.")
    proc = rt.proc_cmdline
    if not isinstance(proc, str) or not proc.strip():
        return row(UNKNOWN, "The attester reported no usable /proc/cmdline (attester-reported runtime value missing or "
                            "not text), so the running kernel cannot be compared with the measured kernel_cmdline. "
                            "The TGOS agent always sends it; its absence proves nothing either way.")
    try:
        running = kcmd.parse(proc).params
    except Exception as exc:  # noqa: BLE001 - attester-supplied text must never crash the appraisal
        return row(UNKNOWN, f"The attester-reported /proc/cmdline could not be parsed ({type(exc).__name__}).")
    same = [p for p in running if p[0] != "BOOT_IMAGE"] == mb.kernel_cmdline.params
    if not same:
        # A mismatch is evidence of kexec or tampering after boot, even though the runtime value is attester-reported.
        return row(FAIL, "Runtime /proc/cmdline differs from the measured kernel_cmdline (kexec or tampering after boot; "
                         "basis: attester-reported /proc/cmdline vs measured kernel_cmdline).",
                   "Reboot normally into the desired entry; kexec into a protected configuration is never accepted.")
    detail = ("Attester-reported /proc/cmdline equals the measured kernel_cmdline (not verifiable; this check can only "
              "reveal a mismatch).")
    if not log_bound:
        detail = "UNVERIFIED: the event log is not bound to the TPM's PCRs (see MB-1). " + detail
    return row(UNKNOWN, detail)


def quoted_pcr11(qv: quote.QuoteVerification, claimed: dict[int, bytes]) -> tuple[bytes | None, str]:
    """PCR 11 for K-11 (D-121): the attester's SHA-256 value only when a verified quote's selection covers it, so that
    the quote's PCR digest binds it; else None and why. PCR 11 is never replayed from the firmware log: systemd extends it
    after the firmware (eventlog.systemd_log)."""
    if not qv.ok or qv.attest is None:
        return None, "the quote did not verify"
    try:
        covered = any(sel.hash == QUOTE_BANK and 11 in sel.pcrs for sel in qv.attest.pcr_selections)
    except Exception:  # noqa: BLE001 - a selection whose bank has no name; qv.ok already refuses those
        covered = False
    value = claimed.get(11)
    if not covered or not isinstance(value, bytes) or len(value) != 32:
        return None, "the quote does not cover SHA-256 PCR 11"
    return value, ""


def tpm_detail(ek: ekcert.EKCertResult) -> str:
    """TPM-1 context: the TPM model and, when the EK certificate chain was not established, why (review FF3-2: the
    policy tells a trust-store gap - AK bound and quote verified, chain incomplete - from a missing or disabled TPM)."""
    text = f"TPM: {ek.manufacturer} {ek.model}".strip()
    if not ek.ok and ek.problems:
        text += ". EK certificate chain not established: " + "; ".join(ek.problems)
    return text


@dataclass
class KeyProof:
    """What this session's key proof showed (D-365)."""
    state: str                      # certified | missing (no answer to the challenges: an agent before 0.9) | failed
    accepted: bool                  # whether the AK counts as a key inside the TPM
    problems: list[str] = field(default_factory=list)

    @property
    def text(self) -> str:
        """For TPM-1's detail."""
        if self.state == "certified":
            return "The TPM certified the AK with keys made for this session (key proof, D-365)."
        if self.state == "failed":
            return "The TPM's own statement about the AK does not hold (key proof, D-365): " + "; ".join(self.problems) + "."
        return ("The TPM did not certify the AK (no key proof, D-365): on a TPM with the flaw CVE-2026-6726 the credential "
                "alone does not show that the AK is inside it" + (", which this verifier was told to accept." if self.accepted else "."))


def key_proof(sess: Session, ev: Evidence, enforce: bool) -> KeyProof:
    """Judge the evidence's key proof. One that is there and does not hold is never accepted, whatever `enforce` says."""
    if ev.key_proof is None:
        return KeyProof("missing", not enforce)
    problems = keyproof.problems(sess.key_challenges, sess.ek, sess.ak, ev.key_proof)
    return KeyProof("failed" if problems else "certified", not problems, problems)


def _audit_value(value, depth: int = 0):
    """One audit field, cut (review RD-1 of E-217): a string to AUDIT_TEXT characters, a list to AUDIT_ITEMS items, so
    that one line stays a few KiB whatever a client sent (an EK problem can quote a certificate's issuer, and a session
    request may have 1 MiB)."""
    if isinstance(value, str):
        return value if len(value) <= AUDIT_TEXT else value[:AUDIT_TEXT] + f"... ({len(value):,} characters)"
    if isinstance(value, (list, tuple)):
        items = [_audit_value(v, depth + 1) for v in value[:AUDIT_ITEMS]]
        return items + ([f"... and {len(value) - AUDIT_ITEMS:,} more"] if len(value) > AUDIT_ITEMS else [])
    if isinstance(value, dict) and depth < 2:
        return {str(k)[:AUDIT_TEXT]: _audit_value(v, depth + 1) for k, v in list(value.items())[:AUDIT_ITEMS]}
    if isinstance(value, (dict, list, tuple)):
        return "..."
    return value


class Verifier:
    def __init__(self, trust: ekcert.TrustStore, wellknown: WellKnownKeys, state_dir: Path,
                 require_physical: bool = False, allow_missing_ek_cert: bool = False,
                 qualified_signer: str = "report", max_connections: int = MAX_CONNECTIONS,
                 max_appraisals: int = MAX_APPRAISALS, max_open_sessions: int = MAX_OPEN_SESSIONS,
                 max_sessions_per_client: int = MAX_SESSIONS_PER_CLIENT,
                 max_connections_per_client: int = MAX_CONNECTIONS_PER_CLIENT, store_limit: int | None = None,
                 key_proof: str = "report", answer_limit: float = ANSWER_LIMIT):
        """qualified_signer: 'enforce' fails a quote whose TPMS_ATTEST.qualifiedSigner is not the AK's Qualified Name
        under the presented EK; 'report' only records the comparison in the result. `tgos verifier` enforces; the
        library default stays 'report' because simulation harnesses build quotes with placeholder signers.
        key_proof: 'enforce' fails TPM-1 when the TPM did not certify the AK (tpm/keyproof.py, D-365); 'report' accepts
        evidence without a key proof, from an agent before 0.9, and says so. A key proof that does not hold always fails.
        `tgos verifier` enforces. answer_limit: seconds from the challenges to the last byte of the answer (D-366).
        The per-client limits (P-SESS) apply to requests from the HTTP front end; a value at or above the global limit
        switches that per-client limit off. store_limit: bytes kept in <state>/results/ (default STORE_LIMIT, D-108)."""
        if qualified_signer not in ("enforce", "report"):
            raise ValueError("qualified_signer must be 'enforce' or 'report'")
        if key_proof not in ("enforce", "report"):
            raise ValueError("key_proof must be 'enforce' or 'report'")
        if not 0 < answer_limit <= SESSION_TTL - APPRAISAL_WAIT:     # an answer in time may still wait for its appraisal
            raise ValueError(f"answer_limit must be more than 0 and at most {SESSION_TTL - APPRAISAL_WAIT} seconds")
        if min(max_connections, max_appraisals, max_open_sessions, max_sessions_per_client,
               max_connections_per_client) < 1:
            raise ValueError("max_connections, max_appraisals, max_open_sessions, max_sessions_per_client and "
                             "max_connections_per_client must be at least 1")
        self.trust, self.wk, self.state = trust, wellknown, Path(state_dir)
        self.require_physical, self.allow_missing_ek_cert = require_physical, allow_missing_ek_cert
        self.qualified_signer = qualified_signer
        self.key_proof, self.answer_limit = key_proof, answer_limit
        self.max_connections = max_connections
        self.http_slots = threading.BoundedSemaphore(max_connections)   # shared by every handler of this verifier
        # PROTO-1: evidence parsing + appraisal, the memory-heavy part, runs at most max_appraisals times at once
        self.max_appraisals = max_appraisals
        self.appraisal_slots = threading.BoundedSemaphore(max_appraisals)
        self.max_open_sessions = max_open_sessions
        # P-SESS: what ONE client address may hold
        self.max_sessions_per_client = min(max_sessions_per_client, max_open_sessions)
        self.max_connections_per_client = min(max_connections_per_client, max_connections)
        self.client_slots = ClientSlots(self.max_connections_per_client
                                        if self.max_connections_per_client < max_connections else None)
        self._busy_refused, self._busy_logged = 0, 0.0
        self._list_logged = -math.inf
        self.state.mkdir(parents=True, exist_ok=True, mode=0o700)
        # D-108: bounded disk use. The module's limits are read here, so a test or caller can lower them first.
        self.store = ResultStore(self.state / "results", STORE_LIMIT if store_limit is None else store_limit)
        self.audit_limit, self.audit_keep = AUDIT_LIMIT, AUDIT_KEEP
        keyfile = self.state / "verifier-ed25519.pem"
        if keyfile.exists():
            if keyfile.stat().st_mode & 0o077:
                print(f"[verifier] WARNING: {keyfile} is accessible to group/others; chmod 600 it", flush=True)
            self.key = serialization.load_pem_private_key(keyfile.read_bytes(), password=None)
        else:
            self.key = Ed25519PrivateKey.generate()
            _write_private(keyfile, self.key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                                           serialization.NoEncryption()))
        # Per-verifier secret for EK pseudonyms: results identify the TPM to this verifier's relying parties without
        # exposing the globally unique EK (privacy) - review verifier-9.
        pseud = self.state / "ek-pseudonym.key"
        if not pseud.exists():
            _write_private(pseud, secrets.token_bytes(32))
        self.pseudonym_key = pseud.read_bytes()
        self.sessions: dict[str, Session] = {}
        self.lock = threading.Lock()

    def _audit(self, event: str, **fields) -> None:
        """Append-only audit record for every session and appraisal outcome, including refusals (verifier-11). Raises
        VerifierStorage if it cannot be written; no part of the line stays behind, so the next one starts on its own line."""
        rec = {"time": int(time.time()), "event": event, **{k: _audit_value(v) for k, v in fields.items()}}
        line = json.dumps(rec, sort_keys=True) + "\n"
        path = self.state / "audit.jsonl"
        with self.lock:
            try:
                self._append(path, line)
            except OSError as exc:
                raise VerifierStorage(f"the audit log cannot be written: {exc.strerror or exc}") from exc

    def _append(self, path: Path, line: str) -> None:
        """Caller holds self.lock."""
        try:
            size = path.stat().st_size
        except FileNotFoundError:
            size = 0
        # D-108: a line that would take the file past the limit first rotates it, keeping audit_keep old files (.1
        # is the newest of them); so audit.jsonl always holds the latest record and no file passes the limit, unless
        # one line alone is longer (a few KiB at most: _audit_value)
        if size and size + len(line.encode()) > self.audit_limit:
            for n in range(self.audit_keep, 0, -1):
                older = path.with_name(f"audit.jsonl.{n - 1}") if n > 1 else path
                if older.exists():
                    os.replace(older, path.with_name(f"audit.jsonl.{n}"))
            if self.audit_keep < 1:
                path.unlink()
        size = path.stat().st_size if path.exists() else 0          # after a rotation the file is new
        try:
            with open(path, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            with contextlib.suppress(OSError):
                os.truncate(path, size)
            raise

    def _store(self, name: str, data: bytes) -> bool:
        try:
            return self.store.put(name, data)
        except OSError as exc:
            raise VerifierStorage(f"the evidence or the result cannot be stored: {exc.strerror or exc}") from exc

    def audit_refusal(self, event: str, **fields) -> None:
        """The record of a request that gets nothing. It must not keep the client from its answer: if the audit log cannot be
        written, the record goes to the standard error output (the journal) instead."""
        try:
            self._audit(event, **fields)
        except VerifierStorage as exc:
            print(f"[verifier] {exc}; not recorded: {event} {json.dumps({k: _audit_value(v) for k, v in fields.items()}, sort_keys=True)}",
                  file=sys.stderr, flush=True)

    def note_list(self, exc: ListUnreadable) -> None:
        """Say at most once a minute on this verifier's own output that one of its lists cannot be read, with its path."""
        with self.lock:
            now = time.monotonic()
            if now - self._list_logged < 60:
                return
            self._list_logged = now
        print(f"[verifier] NO PC gets a result until this list is repaired: {exc}", flush=True)

    def note_busy(self, client: str, limit: str = "connections") -> None:
        """Count requests refused for capacity (503/429); log/audit at most every 10 s so a flood cannot flood the
        audit log. `limit` names the limit that refused the last one."""
        with self.lock:
            self._busy_refused += 1
            now = time.monotonic()
            if now - self._busy_logged < 10:
                return
            n, self._busy_refused, self._busy_logged = self._busy_refused, 0, now
        print(f"[verifier] busy: refused {n} request(s) for capacity (last: {limit}, client {client}; max "
              f"{self.max_connections} concurrent, {self.max_connections_per_client} per client address)", flush=True)
        self.audit_refusal("busy", refused=n, last_client=client, last_limit=limit, max_connections=self.max_connections,
                           max_connections_per_client=self.max_connections_per_client)

    def counters_tag(self, ek_pseudonym: str, clock_info) -> str:
        """E-382 (D-184): the quote's reset and restart counters as this verifier shows them in a result. A TPM reset (a
        new start) or restart (a resume from sleep, also one where the firmware starts the TPM afresh, CVE-2018-6622)
        changes the tag, so a relying party sees whether one happened between two of its results. The counters
        themselves, the same for one TPM at every verifier, are not shown; two verifiers' tags of one TPM differ."""
        data = (TPM_COUNTERS_LABEL + bytes.fromhex(ek_pseudonym)
                + struct.pack(">II", clock_info.reset_count, clock_info.restart_count))
        return hmac.new(self.pseudonym_key, data, hashlib.sha256).hexdigest()[:32]

    def ek_pseudonym(self, ek: s.PublicArea | bytes) -> str:
        """How this verifier's results name the TPM without its globally unique EK (review verifier-9): an HMAC, with
        this verifier's secret key, of EK_PSEUDONYM_LABEL and the EK's public key as DER SubjectPublicKeyInfo. It is
        computed over the key, not over the bytes the attester sent: the EK as TPM2B_PUBLIC or as bare TPMT_PUBLIC, and
        with any authPolicy, attributes or explicit exponent that the certificate check and MakeCredential ignore, has one
        pseudonym (audit TPM-2). `ek` may be the marshalled public area."""
        area = s.parse_public(ek) if isinstance(ek, (bytes, bytearray)) else ek
        spki = area.public_key().public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
        return hmac.new(self.pseudonym_key, EK_PSEUDONYM_LABEL + spki, hashlib.sha256).hexdigest()[:32]

    @property
    def public_key_b64(self) -> str:
        raw = self.key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        return base64.b64encode(raw).decode()

    # --- step 1 ------------------------------------------------------------------------------------------------
    def _refuse_if_full(self, client: str | None) -> None:
        """Caller holds self.lock and has just called _expire()."""
        if len(self.sessions) >= self.max_open_sessions:
            raise VerifierBusy(f"verifier busy: {len(self.sessions)} open sessions (max {self.max_open_sessions}); "
                               "retry later")
        if client is not None:
            mine = sum(1 for v in self.sessions.values() if v.client == client)
            if mine >= self.max_sessions_per_client:
                raise VerifierClientLimit(f"too many open sessions from this client address ({client}): {mine} (max "
                                          f"{self.max_sessions_per_client} per address); retry later")

    def check_session_capacity(self, client: str | None) -> None:
        """Raise VerifierClientLimit / VerifierBusy if a session for `client` would be refused now (a cheap early
        refusal; create_session re-checks when it inserts)."""
        with self.lock:
            self._expire()
            self._refuse_if_full(client)

    def create_session(self, req: dict, client: str | None = None) -> dict:
        """`client`: client_key() of the requesting address (the HTTP front end always passes it). None, for in-process
        callers, means no per-client limit; the global limit always applies."""
        self.check_session_capacity(client)   # before the RSA work; the insertion below re-checks under the lock
        # The certificates' sizes come first, before anything in the request is parsed (review RE-5).
        cert = unb64(req.get("ek_certificate"))
        if cert is not None and len(cert) > MAX_CERTIFICATE:
            raise VerifierError(f"ek_certificate too large ({len(cert)} bytes, at most {MAX_CERTIFICATE})")
        chain = req.get("ek_chain") or []
        if not isinstance(chain, list) or len(chain) > 16:
            raise VerifierError("ek_chain must be a list of at most 16 certificates")
        extra = [unb64(c) for c in chain]
        if any(len(c) > MAX_CERTIFICATE for c in extra):
            raise VerifierError(f"ek_chain certificate too large (at most {MAX_CERTIFICATE} bytes each)")
        try:
            ek = s.parse_public(unb64(req["ek_public"]))
            ak_raw = unb64(req["ak_public"])
            ak = s.parse_public(ak_raw)
        except (KeyError, ValueError, s.TPMParseError) as exc:
            raise VerifierError(f"malformed key material: {exc}") from exc
        problems = s.check_endorsement_key(ek) + s.check_attestation_key(ak)    # D-123: one identity per TPM
        if problems:
            raise VerifierError("; ".join(problems))
        # Audit A-2: the cheap shape checks come before the EK chain's signature checks, so a malformed request costs no
        # signature work.
        challenge = b""
        if req.get("challenge") is not None:
            if not isinstance(req["challenge"], str):
                raise VerifierError("challenge must be base64 text")
            challenge = unb64(req["challenge"])
            if not 8 <= len(challenge) <= 64:
                raise VerifierError("challenge must be 8..64 bytes")
        binding = b""
        if req.get("session_binding") is not None:
            if challenge or not isinstance(req["session_binding"], str):
                raise VerifierError("session_binding must be base64 text, and takes the place of challenge")
            binding = unb64(req["session_binding"])
            if len(binding) != 32:
                raise VerifierError("session_binding must be 32 bytes")
        # Audit A4-2: the credential is made before the EK chain's signature checks, so a key it cannot encrypt to is
        # refused before that work. After the walk only the capacity checks can refuse, and the session limits count those.
        secret = secrets.token_bytes(32)
        try:
            id_obj, enc_secret = credential.make_credential(ek, secret, ak.name)
            key_challenges = [keyproof.make_challenge(ek) for _ in range(keyproof.KEYS)]
        except ValueError as exc:
            raise VerifierError("the endorsement key cannot take the credential (not a usable RSA public key)") from exc
        if cert:
            # TPM-supplied chain certificates are untrusted inputs: they can only help build a path that still
            # has to end at a configured trust anchor, with every signature verified.
            ek_res = ekcert.validate_ek_certificate(cert, ek, self.trust, extra_intermediates=extra)
        else:
            ek_res = ekcert.EKCertResult(problems=["no EK certificate supplied"])
            if s.rsa_key_has_roca_fingerprint(ek):      # E-236 review: said even without a certificate
                ek_res.problems.append("the TPM's RSA endorsement key " + s.ROCA_PROBLEM)
            if not self.allow_missing_ek_cert:
                raise VerifierError("EK certificate required (TPM provenance cannot be established without it)")
        sid = secrets.token_hex(16)
        pseudonym = self.ek_pseudonym(ek)       # after MakeCredential, which proved the EK is a usable public key
        with self.lock:
            self._expire()
            self._refuse_if_full(client)        # PROTO-1 / P-SESS: session memory is bounded, globally and per client
            self.sessions[sid] = Session(sid, ek, ak, ak_raw, ek_res, secret, challenge=challenge, binding=binding,
                                         ek_pseudonym=pseudonym, client=client,
                                         key_challenges=tuple(c for c, _ in key_challenges))
        try:
            self._audit("session_created", session=sid, ek_pseudonym=pseudonym, ak_name=ak.name.hex(),
                        ek_ok=ek_res.ok, ek_trust=ek_res.trust, ek_problems=ek_res.problems)
        except VerifierStorage:
            with self.lock:                     # nobody will hear of this session: it must not take up a place
                self.sessions.pop(sid, None)
            raise
        return {"session_id": sid, "expires_in": self.answer_limit,
                "challenge": req.get("challenge"),
                "credential": base64.b64encode(credential.tpm2_tools_credential_file(id_obj, enc_secret)).decode(),
                "key_challenges": [{k: base64.b64encode(v).decode() for k, v in files.items()} for _, files in key_challenges],
                "ek_certificate": {"ok": ek_res.ok, "trust": ek_res.trust, "manufacturer": ek_res.manufacturer,
                                   "model": ek_res.model, "problems": ek_res.problems, "warnings": ek_res.warnings}}

    def _expire(self) -> None:
        now = _uptime()
        for sid in [k for k, v in self.sessions.items() if now - v.created > SESSION_TTL or v.used]:
            self.sessions.pop(sid, None)

    def _open_session(self, sid: str, received: float | None = None) -> Session:
        """The open session `sid`, for an answer that was complete at `received` (by _uptime(); None: now)."""
        now = _uptime()
        with self.lock:
            sess = self.sessions.get(sid)
            if sess is None or sess.used or now - sess.created > SESSION_TTL:
                raise VerifierError("unknown, expired or already used session")
            if (now if received is None else received) - sess.created > self.answer_limit:
                raise VerifierError("unknown, expired or already used session: its answer had to be here within "
                                    f"{self.answer_limit:g} s")
            return sess

    def _consume(self, sid: str, sess: Session) -> None:
        with self.lock:
            if self.sessions.get(sid) is not sess or sess.used or _uptime() - sess.created > SESSION_TTL:
                raise VerifierError("unknown, expired or already used session")
            sess.used = True

    def _admit(self, sid: str, sess: Session, body: dict) -> Evidence:
        """Everything that must hold BEFORE the single-use session is consumed (review verifier-10): the evidence parses,
        names this session, carries the session's keys, and its quote is this session's activation token - signed by
        the session's AK over derive_nonce(session, activated secret[, challenge or binding]). Only the TPM that activated the
        credential can produce that, so a party that merely knows the session id cannot burn the session; whatever it
        sends is refused and the session stays open."""
        open_note = " (session left open)"
        try:
            ev = Evidence.from_dict(body)   # the parsed request itself: no second serialise/parse copy (PROTO-1)
        except (ValueError, KeyError, TypeError) as exc:
            raise VerifierError(f"malformed evidence: {exc}{open_note}") from exc
        if ev.session_id != sid:
            raise VerifierError("evidence is for a different session" + open_note)
        try:
            same_keys = ev.ak_public == sess.ak_public_raw and s.parse_public(ev.ek_public).raw == sess.ek.raw
        except (ValueError, s.TPMParseError):
            same_keys = False
        if not same_keys:
            raise VerifierError("evidence keys differ from the keys bound at session creation" + open_note)
        try:
            # usable_banks: a quote over a bank the verifier takes no values for can never verify; the parser has
            # already refused selections no PC Client TPM signs (audit TPM-1, TPM-3)
            proof = quote.verify_quote(ev.quote_message, ev.quote_signature, sess.ak,
                                       derive_nonce(sid, sess.secret, sess.challenge, sess.binding), usable_banks=PCR_BANKS)
        except Exception as exc:  # noqa: BLE001 - attacker-shaped bytes; refuse, never consume
            raise VerifierError(f"quote unusable ({type(exc).__name__}){open_note}") from exc
        if not proof.ok:
            raise VerifierError("the quote is not this session's activation token (signed by the session's AK over the "
                                "nonce derived from the activated credential): " + "; ".join(proof.problems) + open_note)
        return ev

    # --- step 3 ------------------------------------------------------------------------------------------------
    def appraise(self, sid: str, body: dict, received: float | None = None) -> dict:
        """`received`: when the answer was complete, by _uptime(). The HTTP front end passes it, because the answer may then
        wait for an appraisal slot, which is not the PC's fault. None, for in-process callers: now."""
        received = _uptime() if received is None else received
        sess = self._open_session(sid, received)
        ev = self._admit(sid, sess, body)
        # Content-addressed copy of the evidence (verifier-11), serialised before the session is used up, so that a body
        # that is not standard JSON (an in-process caller's float('inf'), audit VER-5) is refused with the session left
        # open, and written before the appraisal builds its own objects, so the serialised copy is not alive at the same
        # time as the parsed IMA list (PROTO-1: peak memory).
        try:
            evidence_blob = canonical(body)
        except (ValueError, TypeError) as exc:
            raise VerifierError(f"evidence is not standard JSON: {exc} (session left open)") from None
        self._consume(sid, sess)
        evidence_sha = hashlib.sha256(evidence_blob).hexdigest()
        evidence_stored = self._store(f"evidence-{evidence_sha}.json", evidence_blob)   # D-108: within the limit
        del evidence_blob
        nonce = derive_nonce(sid, sess.secret, sess.challenge, sess.binding)
        notes: list[str] = []
        try:
            log = tcg.parse(ev.event_log)
            replayed = log.replay("sha256")
        except (tcg.EventLogError, struct.error, IndexError) as exc:  # parse raises only EventLogError (eventlog-2)
            log, replayed = None, {}
            notes.append(f"event log rejected: {exc}")
        pcr_values = {"sha256": dict(ev.quoted_pcrs.get("sha256", {}))}
        for p in REQUIRED_BOUND_PCRS:  # values the policy depends on come from replay, never from the attester
            if p in replayed:
                pcr_values["sha256"][p] = replayed[p]
        # PCR 10 from the IMA list's replay; its boot_aggregate must equal the replayed PCR 0-9 (eventlog-1/policy-2)
        seal, ima_note = bind_ima_pcr10(ev.quote_message, ev.quote_signature, pcr_values, ev.ima_log, log)
        # TPMS_ATTEST.qualifiedSigner must be the AK's Qualified Name as a child of the presented EK (review verifier-6;
        # computation checked against the genuine fc45 vTPM quotes).
        expected_qn = s.ak_qualified_name_under_ek(sess.ek, sess.ak)
        enforce_qn = self.qualified_signer == "enforce"
        qv = quote.verify_quote(ev.quote_message, ev.quote_signature, sess.ak, nonce, pcr_values,
                                required_pcrs={"sha256": set(REQUIRED_BOUND_PCRS)},
                                expected_qualified_signer=expected_qn if enforce_qn else None, usable_banks=PCR_BANKS)
        # D-107 (review HW-1): a firmware that leaves events out of its log in a PCR the policy never reads. Try once
        # more with the attester's values for exactly those PCRs; every PCR the policy reads stays the replay's, and
        # PCR 10 is derived from the IMA list again. If that quote verifies, the attester's values are the TPM's, MB-1
        # still fails (log_bound below), and the seal is checked against the TPM's own PCR 0-9.
        log_gap: tuple[int, ...] = ()
        claimed = ev.quoted_pcrs.get("sha256", {})
        unread = [p for p in REQUIRED_BOUND_PCRS if p not in mbmod.POLICY_PCRS]
        if (log is not None and not qv.ok and qv.signature_valid and qv.nonce_matches and qv.pcr_digest_matches is False
                and all(isinstance(claimed.get(p), bytes) for p in unread)
                and any(claimed[p] != replayed.get(p) for p in unread)):
            alt = {"sha256": dict(claimed)}
            for p in mbmod.POLICY_PCRS:
                alt["sha256"][p] = replayed[p]
            seal2, note2 = bind_ima_pcr10(ev.quote_message, ev.quote_signature, alt, ev.ima_log, log,
                                          tpm_pcrs=alt["sha256"])
            qv2 = quote.verify_quote(ev.quote_message, ev.quote_signature, sess.ak, nonce, alt,
                                     required_pcrs={"sha256": set(REQUIRED_BOUND_PCRS)},
                                     expected_qualified_signer=expected_qn if enforce_qn else None,
                                     usable_banks=PCR_BANKS)
            gap = tuple(p for p in REQUIRED_BOUND_PCRS if alt["sha256"].get(p) != replayed.get(p))
            if qv2.ok and gap and not set(gap) & set(mbmod.POLICY_PCRS):   # never a PCR the policy reads
                log_gap, qv, seal, ima_note = gap, qv2, seal2, note2
        qn_matches = bool(qv.attest and hmac.compare_digest(qv.attest.qualified_signer, expected_qn))
        if not qv.ok and seal.state in (imamod.SEAL_OK, imamod.SEAL_MISMATCH):
            seal = imamod.BootSeal(imamod.SEAL_MISSING, "The quote did not verify, so PCR 10 and the IMA boot_aggregate "
                                   "are not TPM-bound.")
        if ima_note:
            notes.append(ima_note)
        mb = mbmod.interpret(log, bound_pcrs=set(REQUIRED_BOUND_PCRS) - set(log_gap) if qv.ok else set(),
                             shims=self.wk.shims) if log else None
        mok_binding = mbmod.bind_mok_variables(mb, ev.uefi_variables) if mb else {}
        rt = RuntimeState(**{k: v for k, v in ev.runtime.items() if k in RuntimeState.__dataclass_fields__})
        # Trust labels only once this session proved the AK is in the certified TPM (review verifier-3), and - when the
        # qualified-signer check is enforced - that the quote names that AK under that EK.
        # The credential alone does not show that the AK is in the TPM (CVE-2026-6726, KI-405): the TPM must certify it.
        proof = key_proof(sess, ev, self.key_proof == "enforce")
        tpm_verified = bool(sess.ek_result.ok and qv.nonce_matches and qv.signature_valid
                            and qv.qualified_signer_matches is not False and proof.accepted)
        trust = sess.ek_result.trust if tpm_verified else "untrusted"
        pcr11, pcr11_detail = quoted_pcr11(qv, claimed)
        ctx = EvalContext(mode="remote", tpm_trust=trust, ek_ok=sess.ek_result.ok,
                          ak_bound=qv.nonce_matches and qv.signature_valid and proof.accepted, quote_ok=qv.ok,
                          key_proof=proof.state,
                          log_bound=bool(qv.ok and qv.pcr_digest_matches and log is not None and not log_gap),
                          log_gap=log_gap,
                          log_detail=(("Quote verified; event log replay of PCR " + ",".join(map(str, REQUIRED_BOUND_PCRS)) +
                                       " matches the TPM-signed PCR digest." if not log_gap else
                                       "Quote verified with the event log's replay of PCR " +
                                       ",".join(map(str, mbmod.POLICY_PCRS)) + " and the attester's values of PCR " +
                                       ",".join(map(str, log_gap)) + ", which the log does not replay (replay mismatch "
                                       f"in PCR {list(log_gap)}).") + (f" {ima_note}" if ima_note else ""))
                          if qv.ok and log is not None else "; ".join(qv.problems + notes),
                          tpm_detail=f"{tpm_detail(sess.ek_result).rstrip('.')}. {proof.text}",
                          mok_binding=mok_binding, mok_variables=ev.uefi_variables,
                          boot_seal=seal.state, boot_seal_detail=seal.detail,
                          ima_entries=seal.entries if seal.state == imamod.SEAL_OK and seal.entries else None,
                          pcr11=pcr11, pcr11_detail=pcr11_detail, pcr11_log=ev.pcr11_log)
        checks = evaluate(mb, rt, self.wk, ctx)
        if self.require_physical and trust != "physical":
            for c in checks:
                if c.id == "TPM-1":
                    c.status, c.detail = "fail", c.detail + " Policy requires a physical TPM."
        # Runtime command line vs the measured one; a mismatch means kexec or tampering after boot. Never absent.
        checks.append(runtime_cmdline_check(mb, rt, bool(ctx.log_bound or gap_excused(mb, ctx))))
        checks.append(tpm_firmware_check(trust, sess.ek_result.manufacturer_id if tpm_verified else "",
                                         qv.attest.firmware_version if tpm_verified else None, proof.state == "certified"))
        issued_at = int(time.time())
        result = {
            "format": "tgos-attestation-result/1",
            "verifier": {"name": "tgos-dev-verifier", "version": __version__, "mode": "DEVELOPMENT"},
            "disclaimer": DISCLAIMER,
            "issued_at": issued_at, "expires_at": issued_at + RESULT_TTL, "session_id": sid,
            # Audit A4-3: the presented EK area is tied to the TPM only through the EK's Name in the AK's Qualified Name, so
            # the pseudonym names one TPM only when the quote's qualifiedSigner matches (always, where it is enforced), and
            # only when the key that signed the quote is shown to be the TPM's (the key proof, D-365), also where the
            # operator accepts a missing proof.
            "subject": {"ek_pseudonym": sess.ek_pseudonym, "ak_name": sess.ak.name.hex(),
                        "ek_pseudonym_bound": qn_matches and proof.state == "certified",
                        "note": "ek_pseudonym is per-verifier (HMAC of the EK's public key), not the globally unique EK; "
                                "it identifies one TPM only when ek_pseudonym_bound is true (the quote's qualifiedSigner "
                                "names the AK under this EK, D-123, and the TPM certified the AK, D-365)"},
            "attestation_key": {"proof": proof.state, "problems": proof.problems, "enforced": self.key_proof == "enforce",
                                "note": "certified: the TPM itself certified the attestation key with keys that only this "
                                        "session's verifier and this TPM know, which also holds on a TPM with the flaw "
                                        "CVE-2026-6726 (D-365)"},
            "relying_party_challenge": base64.b64encode(sess.challenge).decode() if sess.challenge else None,
            "session_binding": base64.b64encode(sess.binding).decode() if sess.binding else None,
            "platform": {"tpm_trust": trust,
                         "tpm_manufacturer": sess.ek_result.manufacturer if tpm_verified else None,
                         "tpm_model": sess.ek_result.model if tpm_verified else None,
                         "ek_chain": sess.ek_result.chain_shown if tpm_verified else [],
                         "virtualization": rt.virtualization, "kernel": rt.kernel_release,
                         "os": f"{rt.os_id} {rt.os_version}".strip(),
                         "basis": {"tpm_trust": "tpm", "tpm_manufacturer": "tpm", "tpm_model": "tpm", "ek_chain": "tpm",
                                   "virtualization": ATTESTER_REPORTED, "kernel": ATTESTER_REPORTED,
                                   "os": ATTESTER_REPORTED},
                         "attester_reported": ["virtualization", "kernel", "os"],
                         "note": PLATFORM_NOTE},
            "boot": {"bootloader": mb.bootloader if mb else None,
                     "measured_kernel_cmdline": mb.kernel_cmdline.raw if mb and mb.kernel_cmdline else None,
                     "mode": (mb.kernel_cmdline.last("tgos.mode") if mb and mb.kernel_cmdline else None) or "unknown",
                     "secure_boot": mb.secure_boot if mb else None,
                     # KI-112 review RB112-1: named once per kind, at most mbmod.LISTED_NAMED kinds
                     "authorities": mbmod.named([(self.wk.match(a.spki_sha256).name if self.wk.match(a.spki_sha256)
                                                  else a.subject) for a in (mb.authorities if mb else []) if a.is_certificate],
                                                "authorities"),
                     "sbat_level": mb.sbat_level if mb else None,
                     "boot_seal": seal_for_result(seal)},
            "quote": {"ok": qv.ok, "problems": qv.problems,
                      "counters_tag": self.counters_tag(sess.ek_pseudonym, qv.attest.clock_info) if qv.attest else None,
                      "tpm_firmware": hex(qv.attest.firmware_version) if qv.attest else None,
                      "qualified_signer": {"value": qv.attest.qualified_signer.hex() if qv.attest else None,
                                           "expected": expected_qn.hex(), "matches": qn_matches,
                                           "enforced": enforce_qn,
                                           "rule": "QN(AK) = H(QN(EK) || Name(AK)), QN(EK) = H(TPM_RH_ENDORSEMENT || "
                                                   "Name(EK)) (TPM 2.0 Part 1, Qualified Name)"}},
            "checks": [c.to_dict() for c in checks],
            # E-470 (D-215): every TGOS baseline this verifier knows, judged on the same checks; the EAC v2 verdict is
            # unchanged and still decides the exit codes
            "verdicts": {"eac_linux_v2_platform_requirements": eac_v2_verdict(checks),
                         "hardware_trust": trust, **baseline.verdicts([c.to_dict() for c in checks])},
        }
        result = without_file_system_ids(result, grub_text(log, mb))
        signed = {"result": result, "signature": base64.b64encode(self.key.sign(canonical(result))).decode(),
                  "verifier_public_key": self.public_key_b64, "signature_alg": "Ed25519(canonical-json)"}
        result_stored = self._store(f"{int(time.time())}-{sid}.json", json.dumps(signed, indent=2).encode())
        # review RD-2: the result may have pushed out the evidence (a limit between the two sizes); say what is kept
        evidence_stored = evidence_stored and self.store.holds(f"evidence-{evidence_sha}.json")
        self._audit("appraised", session=sid, ek_pseudonym=result["subject"]["ek_pseudonym"],
                    ak_name=result["subject"]["ak_name"], evidence_sha256=evidence_sha, evidence_stored=evidence_stored,
                    result_stored=result_stored, boot_seal=seal.to_dict(),     # E-382: the digests stay with the operator
                    quote_clock=qv.attest.clock_info.__dict__ if qv.attest else None, key_proof=proof.state,
                    key_proof_problems=proof.problems, answer_seconds=round(received - sess.created, 2),
                    verdict=result["verdicts"]["eac_linux_v2_platform_requirements"]["state"], trust=trust)
        return signed


# E-382 (D-184, TGOS-PRIV-1): what a signed result keeps of the quote's clock and of the boot seal. The TPM's clock (the
# milliseconds it has run since it was last cleared), its reset and restart counters and the digests over PCR 0-9 are the
# same for one PC at every verifier (the counters for a whole start, the digests from start to start while the firmware and
# its settings stay), and they differ between PCs of one build: two relying parties could link a player's results through
# them although each verifier names the TPM by its own pseudonym (D-123) and gets its own AK (D-182). The result carries no
# clock at all, and of the seal its state and why. The verifier still checks both; its audit log keeps them for its
# operator, who has the whole evidence anyway.
RESULT_SEAL_FIELDS = ("state", "detail", "algorithm", "ima_entries_bound")


def seal_for_result(seal) -> dict:
    """The IMA boot_aggregate seal as a signed result shows it: its state and why, without the digests over PCR 0-9."""
    d = seal.to_dict()
    return {k: d.get(k) for k in RESULT_SEAL_FIELDS}


_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)
_NAMED = re.compile(r"(?:\bUUID=|\bPARTUUID=|\bmachine_id=)([0-9A-Za-z-]{8,64})", re.I)
_VOLUME_ID = re.compile(r"(?=.*[0-9])[0-9A-Fa-f][0-9A-Fa-f-]{6,62}[0-9A-Fa-f]")   # 1234-ABCD, 01D9A1B2C3D4E5F6
HIDDEN_UUID = "<uuid>"


def file_system_ids(text: str) -> set[str]:
    """The values in GRUB's PCR 8 text (its commands and the kernel's command line) that name the PC's file systems,
    partitions or installation: every UUID, the value of UUID=, PARTUUID= and systemd.machine_id=, and the name that a
    GRUB `search --fs-uuid` looks for (a FAT volume id such as 1234-ABCD). Lower case; at least 8 characters."""
    ids = {m[0].lower() for m in _UUID.finditer(text)} | {m[1].lower() for m in _NAMED.finditer(text)}
    for line in text.splitlines():
        words = line.split()
        if "search" in words[:2] and "--fs-uuid" in words:            # GRUB: "grub_cmd: search --fs-uuid NAME --set x"
            ids |= {w.lower() for w in words if _VOLUME_ID.fullmatch(w)}
    return {i for i in ids if 8 <= len(i) <= 64}


def grub_text(log, mb) -> str:
    """Every string in PCR 8 (GRUB's commands and the command lines it measured) and the kernel's command line as
    measured.interpret read it: where file_system_ids() looks."""
    texts = [e.data.decode("utf-8", "replace") for e in (log.events if log is not None else []) if e.pcr == 8]
    return "\n".join(texts + [mb.kernel_cmdline.raw if mb is not None and mb.kernel_cmdline else ""])


def without_file_system_ids(result: dict, text: str) -> dict:
    """The result with each value of file_system_ids(text) shown as HIDDEN_UUID wherever it appears, also cut short
    (a check cuts a long word before it shows it: the value's first 8 characters and what follows them go) (E-379,
    D-181). The checks read those values (K-10's D-125 rule asks for root=UUID=); the relying party that gets the result
    does not need them, and they would let it link the PC's results. The stored evidence keeps them: GRUB's PCR 8 digest
    is the digest of its text. Names chosen by people (LABEL=, a volume group, a host name) and device names
    (/dev/disk/by-id/..., ifname=) are not hidden; TGOS's lines carry none."""
    ids = file_system_ids(text or "")
    if not ids:
        return result
    pattern = re.compile("|".join(re.escape(i[:8]) + "[0-9a-z-]*" for i in sorted(ids)), re.I)

    def hide(v):
        if isinstance(v, str):
            return pattern.sub(HIDDEN_UUID, v)
        if isinstance(v, dict):
            return {hide(k): hide(x) for k, x in v.items()}
        if isinstance(v, list):
            return [hide(x) for x in v]
        return v
    return hide(result)


def verify_result_signature(signed: dict, expected_public_key: str | bytes | None = None) -> bool:
    """Check the Ed25519 signature on a saved result.

    Without `expected_public_key` this only proves the result was not modified after signing by *the key embedded
    in the result*: anyone can re-sign an edited result with their own key and embed that key. Pass the verifier's
    known public key (base64 text or 32 raw bytes) to also authenticate who signed it."""
    try:
        # base64 in its one spelling (audit VER-3, review RV-3): a signature or key text has exactly one accepted form
        embedded = strict_b64decode(signed["verifier_public_key"])
        if expected_public_key is not None:
            want = (expected_public_key if isinstance(expected_public_key, bytes)
                    else strict_b64decode(expected_public_key))
            if not hmac.compare_digest(embedded, want):
                return False
        pub = Ed25519PublicKey.from_public_bytes(embedded)
        pub.verify(strict_b64decode(signed["signature"]), canonical(signed["result"]))
        return True
    except Exception:
        return False


class _DeadlineReader(io.RawIOBase):
    """Socket reader with an overall deadline. The per-operation timeout alone would let a client trickle one byte
    every IO_TIMEOUT - 1 seconds and keep a worker for ever (slowloris); this bounds the whole request."""

    def __init__(self, sock: socket.socket, deadline: float, per_op: float):
        super().__init__()
        self._sock, self._deadline, self._per_op = sock, deadline, per_op

    def readable(self) -> bool:
        return True

    def readinto(self, buf) -> int:
        left = self._deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("request not received within the verifier's deadline")
        self._sock.settimeout(min(self._per_op, left))
        return self._sock.recv_into(buf)


# Connection-limit refusals, 429 when the client's own address is at its limit and 503 when the verifier is at its
# (the same two codes as for sessions, _capacity_refusal): (status line, reason in the body).
BUSY_ALL = ("503 Service Unavailable", "verifier busy: too many concurrent connections; retry later")
BUSY_CLIENT = ("429 Too Many Requests", "too many concurrent connections from this client address; retry later")


def _busy_response(server: str, refusal: tuple[str, str] = BUSY_ALL) -> bytes:
    status, reason = refusal
    body = json.dumps({"error": reason}).encode()
    return (f"HTTP/1.0 {status}\r\nServer: {server}\r\nContent-Type: application/json\r\n"
            f"Retry-After: 5\r\nConnection: close\r\nContent-Length: {len(body)}\r\n\r\n").encode() + body


def make_handler(verifier: Verifier):
    class Handler(BaseHTTPRequestHandler):
        server_version = f"tgos-dev-verifier/{__version__}"
        timeout = IO_TIMEOUT                # seconds per socket operation
        request_deadline = REQUEST_DEADLINE  # seconds for the whole request (headers + body)
        client_slot_wait = CLIENT_SLOT_WAIT  # seconds a connection waits for one of its address's own slots

        def setup(self):
            super().setup()
            plain = self.rfile
            self.rfile = io.BufferedReader(_DeadlineReader(self.connection, time.monotonic() + self.request_deadline,
                                                           self.timeout), 65536)
            plain.close()   # drops the makefile() reference only; the socket stays open

        def handle(self):
            # P-SESS: first one of the client address's own slots, so that one address cannot take them all. A connection
            # waits for it (client_slot_wait), because honest attesters behind one NAT may send more requests at the
            # same instant than the address may have served at once; only its address's own threads wait.
            client = client_key(self.client_address[0])
            if not verifier.client_slots.acquire(client, self.client_slot_wait):
                return self._busy(BUSY_CLIENT, "connections per client")
            try:
                # Concurrency cap (review verifier-10): a slot per connection, never waited for. Without a free slot the
                # client gets 503 at once, so stalled clients cannot pin more than max_connections workers.
                if not verifier.http_slots.acquire(blocking=False):
                    return self._busy()
                try:
                    super().handle()
                finally:
                    verifier.http_slots.release()
            finally:
                verifier.client_slots.release(client)

        def _busy(self, refusal: tuple[str, str] = BUSY_ALL, limit: str = "connections"):
            verifier.note_busy(self.client_address[0], limit)
            try:
                self.connection.settimeout(2)
                self.connection.sendall(_busy_response(self.server_version, refusal))
                self.connection.shutdown(socket.SHUT_WR)
                end = time.monotonic() + 1.0          # drain what the client already sent, so closing does not reset
                while (left := end - time.monotonic()) > 0:   # the connection before it has read the refusal
                    self.connection.settimeout(left)
                    if not self.connection.recv(65536):
                        break
            except OSError:
                pass
            self.close_connection = True

        def _send(self, code: int, obj: dict, headers: dict[str, str] | None = None) -> None:
            data = json.dumps(obj, allow_nan=False).encode()     # standard JSON only (audit VER-5)
            self.connection.settimeout(self.timeout)
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _discard_body(self, n: int) -> None:
            """Read and drop up to n bytes of the request body through a fixed 64 KiB buffer (nothing accumulates), so
            an early refusal reaches a client that sends its whole body before reading, instead of a connection reset.
            The request deadline still bounds the time this can take."""
            buf = memoryview(bytearray(65536))
            try:
                while n > 0:
                    got = self.rfile.readinto(buf[:min(n, len(buf))])
                    if not got:
                        return
                    n -= got
            except OSError:
                return

        def _refuse(self, code: int, reason: str, discard: int = 0, audit: bool = True,
                    headers: dict[str, str] | None = None) -> None:
            if discard > 0:
                self._discard_body(discard)
            self.close_connection = True
            if audit:
                verifier.audit_refusal("refused", path=self.path[:200], client=self.client_address[0], reason=reason[:300])
            self._send(code, {"error": reason}, headers)

        def _capacity_refusal(self, exc: VerifierBusy, discard: int = 0) -> None:
            """429 when this client address is at its own limit (P-SESS), 503 when the verifier is; both Retry-After."""
            per_client = isinstance(exc, VerifierClientLimit)
            verifier.note_busy(self.client_address[0], "sessions per client" if per_client else "open sessions")
            return self._refuse(429 if per_client else 503, str(exc), discard=discard, audit=False,
                                headers={"Retry-After": "5"})

        def do_GET(self):  # noqa: N802
            if self.path == "/v1/verifier":
                self._send(200, {"name": "tgos-dev-verifier", "version": __version__, "disclaimer": DISCLAIMER,
                                 "public_key": verifier.public_key_b64, "require_physical_tpm": verifier.require_physical,
                                 "qualified_signer_check": verifier.qualified_signer,
                                 "key_proof_check": verifier.key_proof, "answer_limit": verifier.answer_limit,
                                 "max_connections": verifier.max_connections,
                                 "max_appraisals": verifier.max_appraisals,
                                 "max_open_sessions": verifier.max_open_sessions,
                                 "max_sessions_per_client": verifier.max_sessions_per_client,
                                 "max_connections_per_client": verifier.max_connections_per_client,
                                 "max_body": {"session_request": SESSION_LIMITS.max_bytes,
                                              "evidence": EVIDENCE_LIMITS.max_bytes},
                                 "store_limit": verifier.store.limit,
                                 "audit_log": {"limit": verifier.audit_limit,
                                               "rotated_files_kept": verifier.audit_keep}})
            elif self.path == "/healthz":
                self._send(200, {"ok": True})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self):  # noqa: N802
            # Route FIRST (review PROTO-1): the path decides the body limits, and nothing is buffered or parsed for an
            # unknown path, for a body above its endpoint's limit, or for evidence that names no open session.
            raw_length = self.headers.get("Content-Length")
            try:
                length = int(raw_length) if raw_length is not None else None
            except ValueError:
                length = -1
            parts = self.path.strip("/").split("/")
            if parts == ["v1", "sessions"]:
                endpoint, sid, limits = "sessions", None, SESSION_LIMITS
            elif len(parts) == 4 and parts[:2] == ["v1", "sessions"] and parts[3] == "evidence":
                endpoint, sid, limits = "evidence", parts[2], EVIDENCE_LIMITS
            else:   # drained (never buffered) so that a client sending its whole body first still reads the 404
                return self._refuse(404, "not found", discard=min(max(length or 0, 0), MAX_BODY), audit=False)
            if length is None:
                return self._refuse(411, "Content-Length required (chunked request bodies are not accepted)")
            if length <= 0:
                return self._refuse(400, "invalid Content-Length" if length < 0 else "request body missing")
            if length > limits.max_bytes:
                hint = (" - a very large IMA measurement list? See docs/threat-model.md (section 4.5, very large IMA lists)" if endpoint == "evidence"
                        else "")
                return self._refuse(413, f"{limits.name} body of {length} bytes exceeds this verifier's limit of "
                                         f"{limits.max_bytes} bytes{hint}",
                                    discard=length if length <= 4 * limits.max_bytes else 0)
            client = client_key(self.client_address[0])
            if endpoint == "evidence":
                try:
                    verifier._open_session(sid)          # a dict lookup: refused before the body is buffered
                except VerifierError as exc:
                    return self._refuse(400, str(exc), discard=length)
            else:
                try:                                     # P-SESS: a full table or an address at its own session
                    verifier.check_session_capacity(client)   # limit is refused before the body is buffered
                except VerifierBusy as exc:
                    return self._capacity_refusal(exc, discard=length)
            try:
                raw = self.rfile.read(length)
            except OSError as exc:            # TimeoutError included: deadline or per-operation timeout
                self.close_connection = True
                verifier.audit_refusal("refused", path=self.path[:200], client=self.client_address[0],
                                reason=f"request body not received: {exc}"[:300])
                return None
            if len(raw) != length:            # client closed the connection early
                self.close_connection = True
                return None
            received = _uptime()              # the answer limit ends here, not after the wait for an appraisal slot
            slot = None
            try:
                if endpoint == "evidence":    # bounded parsing + appraisal memory: max_appraisals at a time
                    if not verifier.appraisal_slots.acquire(timeout=APPRAISAL_WAIT):
                        verifier.note_busy(self.client_address[0], "appraisals")
                        # The wait is longer than any answer limit: the session is over, but nothing here may close it (verifier-10).
                        return self._refuse(503, "verifier busy appraising other evidence; attest again with a new session (the "
                                                 "time for an answer in this one is over)", audit=False,
                                            headers={"Retry-After": "5"})
                    slot = verifier.appraisal_slots
                body = parse_request_json(raw, limits)
                raw = None
                answer = (verifier.create_session(body, client=client) if endpoint == "sessions"
                          else verifier.appraise(sid, body, received))
                body = None
                if slot is not None:          # free the appraisal slot before writing to a possibly slow client
                    slot.release()
                    slot = None
                return self._send(200, answer)
            except VerifierBusy as exc:       # VerifierClientLimit included
                return self._capacity_refusal(exc)
            except VerifierStorage as exc:    # not the client's fault, and no result that is not recorded (KI-202)
                verifier.audit_refusal("error", path=self.path[:200], client=self.client_address[0], reason=str(exc)[:300])
                return self._send(503, {"error": "this verifier cannot record attestations at the moment (its disk may be full), "
                                                 "so it gives no result; try again later"}, {"Retry-After": "60"})
            except ListUnreadable as exc:     # not the client's fault either; the path of the list is for whoever runs the verifier
                verifier.note_list(exc)
                verifier.audit_refusal("error", path=self.path[:200], client=self.client_address[0], reason=str(exc)[:300])
                return self._send(503, {"error": f"this verifier's list {exc.name} cannot be read, so it gives no result until its keeper has repaired the "
                                                 "list. That says nothing about this PC"}, {"Retry-After": "60"})
            except (VerifierError, ValueError, KeyError, TypeError) as exc:
                verifier.audit_refusal("refused", path=self.path[:200], client=self.client_address[0], reason=str(exc)[:300])
                return self._send(400, {"error": str(exc)})
            except Exception as exc:  # noqa: BLE001 - never drop the connection without an answer (verifier-10)
                verifier.audit_refusal("error", path=self.path[:200], client=self.client_address[0], reason=repr(exc)[:300])
                return self._send(500, {"error": "internal error while processing the request (logged)"})
            finally:
                if slot is not None:
                    slot.release()

        def log_message(self, fmt, *args):  # quieter, structured
            print(f"[verifier] {self.client_address[0]} {fmt % args}", flush=True)

    return Handler


class VerifierHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer with a hard bound on handler threads (review verifier-10). The handler's per-verifier slots
    already answer 503 beyond max_connections; this bound also caps the threads that write those 503s, so a connection
    flood cannot make the accept loop start unbounded threads. Beyond it, the accept loop answers 503 itself
    (non-blocking) and closes. P-SESS: one client address gets at most `max_threads_per_client` of the threads (None: all)
    and beyond that 429 from the accept loop, so its flood leaves threads for the other addresses."""
    daemon_threads = True
    request_queue_size = 64

    def __init__(self, server_address, handler, max_threads: int, max_threads_per_client: int | None = None):
        self._thread_slots = threading.BoundedSemaphore(max_threads)
        self.client_threads = ClientSlots(max_threads_per_client)
        super().__init__(server_address, handler)

    def _refuse_now(self, request, refusal: tuple[str, str]) -> None:
        try:
            request.setblocking(False)
            request.send(_busy_response(f"tgos-dev-verifier/{__version__}", refusal))
        except OSError:
            pass
        self.shutdown_request(request)

    def process_request(self, request, client_address):
        client = client_key(client_address[0])
        if not self.client_threads.acquire(client):            # no waiting here: this is the accept loop
            return self._refuse_now(request, BUSY_CLIENT)
        if not self._thread_slots.acquire(blocking=False):
            self.client_threads.release(client)
            return self._refuse_now(request, BUSY_ALL)
        try:
            threading.Thread(target=self._process_then_release, args=(request, client_address, client),
                             daemon=True).start()
        except BaseException:
            self._thread_slots.release()
            self.client_threads.release(client)
            self.shutdown_request(request)
            raise

    def _process_then_release(self, request, client_address, client):
        try:
            self.process_request_thread(request, client_address)
        finally:
            self._thread_slots.release()
            self.client_threads.release(client)


def give_freed_bodies_back() -> bool:
    """Make glibc return large freed blocks (request bodies and their parsed copies) to the kernel at once. By default it
    raises its mmap threshold to the largest block freed so far, up to 32 MiB, which is MAX_BODY. After one body just below
    that limit, such bodies come from the arena of the connection's thread and stay there when they are freed, so the
    bodies of finished requests add up: 64 of them at a time, sent by 4 client addresses, brought the round-4 verifier to
    1.4-1.5 GiB and left it at 1.1 GiB when idle, although never more than 16 were buffered (the bound computed in round 4
    was 0.8 GiB; MemoryMax is 2 GiB). A fixed threshold ends that (mallopt(3)): 0.6 GiB at most for the same load, less than
    50 MiB when idle again (evidence/fixes/round4b/protocol/psess_memory.txt). It applies to the whole process, so only
    serve() calls it. Returns False without glibc."""
    m_mmap_threshold = -3                                       # malloc.h
    try:
        return ctypes.CDLL(None).mallopt(m_mmap_threshold, 1024 * 1024) == 1
    except (AttributeError, OSError, TypeError):                # no mallopt (musl), or no such library handle (Windows)
        return False


def serve(verifier: Verifier, host: str = "127.0.0.1", port: int = 8080) -> None:
    give_freed_bodies_back()
    # Threads: for every connection slot one that is served and three that wait for a slot of their address (at most
    # CLIENT_SLOT_WAIT) or write a refusal (a few seconds), + 8. They hold no request body. One address gets four times its
    # own connection slots (by default 32 of 72), so its flood leaves threads for the others (P-SESS).
    httpd = VerifierHTTPServer((host, port), make_handler(verifier), max_threads=4 * verifier.max_connections + 8,
                               max_threads_per_client=(4 * verifier.max_connections_per_client
                                                       if verifier.client_slots.limit is not None else None))
    print(f"[verifier] listening on http://{host}:{port}  (DEVELOPMENT verifier; key {verifier.public_key_b64[:16]}…; "
          f"max {verifier.max_connections} concurrent connections, {verifier.max_connections_per_client} per client "
          f"address; max {verifier.max_open_sessions} open sessions, {verifier.max_sessions_per_client} per client "
          f"address; qualifiedSigner check: {verifier.qualified_signer}; results kept up to "
          f"{verifier.store.limit // (1024 * 1024)} MiB, audit log rotated at {verifier.audit_limit // (1024 * 1024)} MiB "
          f"with {verifier.audit_keep} old files)", flush=True)
    httpd.serve_forever()
