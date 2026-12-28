"""Attestation evidence bundle exchanged between the TGOS agent (attester) and a verifier.

Protocol (two round trips, see docs/attestation-protocol.md):
  1. POST /v1/sessions            {ek_public, ek_certificate?, ak_public}  -> {session_id, credential}
     The verifier validates the EK certificate and AK attributes, then MakeCredential(EK, secret, Name(AK)).
     With the credential come fresh HMAC keys, wrapped for the EK (key_challenges, tpm/keyproof.py).
  2. Agent: secret = ActivateCredential(...)   (only the TPM holding that EK, with that AK loaded, can do this)
     key proof = Certify(AK) with each of the HMAC keys (holds also on a TPM with CVE-2026-6726, D-365)
     nonce = SHA-256("tgos-attest-v1" || session_id || secret); quote PCRs with that nonce.
  3. POST /v1/sessions/<id>/evidence {Evidence}                            -> signed attestation result
Deriving the nonce from the activated secret makes a single quote prove freshness AND AK residency. The same quote is
the session's activation token: the verifier consumes a session only for evidence whose quote carries this session's
nonce and verifies with the session's AK, so a party that merely knows the session id cannot burn it (review
verifier-10). Anything else is refused and the session stays open until it expires.
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import ipaddress
import json
import math
import re
from dataclasses import asdict, dataclass, field
from urllib.parse import urlsplit

FORMAT = "tgos-evidence/1"
NONCE_LABEL = b"tgos-attest-v1"
SESSION_NONCE_LABEL = b"tgos-attest-session-v1"      # for a proof that is tied to a player's connection (D-350)
# PCR 10 (IMA) is quoted so that the IMA list, read right after the quote, can be bound by replay: its first entry,
# boot_aggregate, seals PCRs 0-9 as they were when the kernel started (review eventlog-1/policy-2, eventlog/ima.py).
QUOTE_PCRS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15)
QUOTE_BANK = "sha256"    # the one PCR bank the agent quotes and the verifier replays; it refuses quotes over others
REQUIRED_BOUND_PCRS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 14)         # replayable from the firmware event log


def derive_nonce(session_id: str, secret: bytes, challenge: bytes = b"", binding: bytes = b"") -> bytes:
    """Quote qualifying data. `challenge` is an optional relying-party nonce (e.g. a game server's), so a result
    can be tied to that party's request instead of acting as a reusable bearer token (review verifier-9). `binding`, in
    its place, ties the result to one player's connection (tgos.session). It has a label of its own, so the TPM's
    signature says which of the two was asked for: a PC of any version that answers somebody's challenge never answers
    for somebody's connection (D-350)."""
    return hashlib.sha256((SESSION_NONCE_LABEL if binding else NONCE_LABEL) + session_id.encode() + secret + challenge + binding).digest()


def is_loopback_host(host: str | None) -> bool:
    """Literal loopback addresses (127.0.0.0/8, ::1) only: nothing that needs a resolver to decide. The name
    'localhost' is not one: it was tried as ::1 first, so a listener on [::1]:8080 got the connection while the
    verifier ran on 127.0.0.1:8080 (audit L-1)."""
    if not host:
        return False
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def verifier_url_problem(url: str | None, allow_insecure_http: bool = False) -> str | None:
    """Transport policy for the verifier URL (review verifier-4/agent-7). Returns why the URL must not be used, or None.

    https:// is always acceptable (certificate verification is on). Plain http:// is acceptable only to a loopback
    address written as one (127.0.0.1, [::1]), or when the administrator explicitly allowed it (ALLOW_INSECURE_HTTP=yes
    / --allow-insecure-http): the EK certificate (a permanent hardware identifier) and the event log would cross the
    network in clear, and an on-path attacker could answer for the verifier. To a loopback address the agent also
    checks, before it sends anything, that root or its own user owns the socket that answers (agent.listener_problem,
    audit L-1, D-070)."""
    try:
        u = urlsplit(url or "")
        host = u.hostname
        u.port                      # a port that is no number or out of range is refused here (E-380)
    except ValueError as exc:
        return f"verifier URL {url!r} is malformed ({exc})"
    if u.scheme not in ("http", "https") or not host:
        return f"verifier URL {url!r} must be an https:// URL (or http:// to a loopback address)"
    if u.query or u.fragment or "?" in (url or "") or "#" in (url or ""):
        return (f"verifier URL {url!r} must not have a query or a fragment: the agent adds the protocol's paths to it "
                "(review RA80-4)")
    if u.scheme == "http" and not allow_insecure_http and host.lower() == "localhost":
        return ("refusing plain http:// to 'localhost': write the loopback address itself (http://127.0.0.1:PORT or "
                "http://[::1]:PORT), so that it is clear which socket answers")
    if u.scheme == "http" and not is_loopback_host(host) and not allow_insecure_http:
        return (f"refusing plain http:// to the non-loopback verifier {host}: the EK certificate and the event log would "
                "cross the network in clear and anyone on the path could answer for the verifier. Use https://, or allow "
                "it explicitly for a lab network you control (--allow-insecure-http, or ALLOW_INSECURE_HTTP=yes in "
                "/etc/tgos/attestation.conf)")
    return None


def _one_value_per_key(pairs: list) -> dict:
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate JSON key {key[:60]!r}")
        out[key] = value
    return out


def _finite_number(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"number {text[:40]} is not finite")
    return value


def _no_constant(name: str):
    raise ValueError(f"non-standard JSON constant {name}")


_SURROGATE = re.compile("[\ud800-\udfff]")


def refuse_unpaired_surrogates(doc) -> None:
    """ValueError if a string anywhere in `doc`, key or value, holds a surrogate code point. In a document read from JSON
    that is an unpaired surrogate: an escape such as "\\ud800" without its pair, or a surrogate's own UTF-8 bytes, both
    of which json.loads lets through. Such text is not I-JSON (RFC 7493 section 2.1): UTF-8 cannot carry it, so printing
    it fails, and readers disagree about it (Go's encoding/json reads U+FFFD, Rust's serde_json refuses it), so a
    signature over it does not verify everywhere (review RV-1, RV-2). The walk is cheap: str.isascii() costs nothing,
    and only a string with a non-ASCII character is searched."""
    stack = [doc]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            if not item.isascii() and _SURROGATE.search(item):
                raise ValueError("unpaired surrogate in a JSON string (not I-JSON, RFC 7493 section 2.1)")
        elif isinstance(item, dict):
            stack.extend(item)
            stack.extend(item.values())
        elif isinstance(item, (list, tuple)):
            stack.extend(item)


def strict_json_loads(data: str | bytes):
    """json.loads for a document that another party wrote, read the way a signature over it is checked: one value per
    key (with two "result" keys, a reader that keeps the first would see another verdict than the one signed, audit
    VER-3), finite numbers only (1e999 parses to infinity, which standard JSON cannot carry back, audit VER-5), no
    NaN or Infinity, and no unpaired surrogate (refuse_unpaired_surrogates, review RV-1 and RV-2). Nesting too deep for
    the parser is a ValueError too, not a RecursionError (audit VER-4), so every refusal is a ValueError."""
    try:
        doc = json.loads(data, object_pairs_hook=_one_value_per_key, parse_float=_finite_number,
                         parse_constant=_no_constant)
    except RecursionError:
        raise ValueError("JSON document is nested too deeply") from None
    refuse_unpaired_surrogates(doc)
    return doc


def b64(data: bytes | None) -> str | None:
    return None if data is None else base64.b64encode(data).decode()


def strict_b64decode(text: str | bytes) -> bytes:
    """base64 in its one spelling, the one base64.b64encode writes: the standard alphabet, '=' padding, and the bits
    that carry no data zero. Anything else is a binascii.Error (a ValueError). validate=True alone checks only the
    alphabet; the low bits of the last character before the padding carry no data, so an Ed25519 signature (64 bytes,
    88 characters) had 16 accepted spellings (review RV-3). Every group of 4 characters but the last stands for exactly
    3 bytes, so the last group decides: it is compared with how b64encode writes the last bytes, which copies nothing
    large."""
    raw = base64.b64decode(text, validate=True)
    n = len(text)
    if n % 4:
        raise binascii.Error("base64 text is not a multiple of 4 characters (not canonical)")
    if n:
        last = text[-4:]
        if base64.b64encode(raw[3 * (n // 4 - 1):]) != (last.encode("ascii") if isinstance(last, str) else bytes(last)):
            raise binascii.Error("base64 text is not canonical: bits after the last data bit are set, so the same bytes "
                                 "have another spelling")
    return raw


def unb64(text: str | None) -> bytes | None:
    return None if text is None else strict_b64decode(text)


def _field(d: dict, key: str, kind, where: str = "evidence", optional: bool = False):
    if key not in d or d[key] is None:
        if optional:
            return None
        raise ValueError(f"{where}: missing field {key!r}")
    if not isinstance(d[key], kind):
        raise ValueError(f"{where}: field {key!r} has the wrong type ({type(d[key]).__name__})")
    return d[key]


def _bytes(d: dict, key: str, where: str = "evidence", optional: bool = False) -> bytes | None:
    text = _field(d, key, str, where, optional)
    if text is None:
        return None
    try:
        return strict_b64decode(text)
    except (binascii.Error, ValueError) as exc:
        raise ValueError(f"{where}: field {key!r} is not base64 ({exc})") from None


def _key_proof(d: dict) -> list[tuple[bytes, bytes]] | None:
    from .tpm.keyproof import MAX_ANSWERS, MAX_MESSAGE
    answers = _field(d, "key_proof", list, optional=True)
    if answers is None:
        return None
    if len(answers) > MAX_ANSWERS:
        raise ValueError(f"evidence: field 'key_proof' has more than {MAX_ANSWERS} entries")
    out = []
    for n, a in enumerate(answers):
        where = f"evidence.key_proof[{n}]"
        if not isinstance(a, dict):
            raise ValueError(f"{where} must be an object")
        pair = _bytes(a, "message", where), _bytes(a, "signature", where)
        if max(map(len, pair)) > MAX_MESSAGE:
            raise ValueError(f"{where} is longer than {MAX_MESSAGE} bytes")
        out.append(pair)
    return out


@dataclass
class Evidence:
    session_id: str
    ek_public: bytes
    ak_public: bytes
    quote_message: bytes
    quote_signature: bytes
    event_log: bytes
    quoted_pcrs: dict[str, dict[int, bytes]] = field(default_factory=dict)  # attester-read values (for unbound PCRs)
    ek_certificate: bytes | None = None
    uefi_variables: dict[str, bytes] = field(default_factory=dict)
    runtime: dict = field(default_factory=dict)
    agent: dict = field(default_factory=dict)
    ima_log: bytes | None = None     # IMA binary_runtime_measurements read after the quote (optional: older agents)
    # systemd's userspace measurement log, PCR 11's records only, read after the quote (D-115, K-11; optional: agents
    # before 0.1.9). eventlog.systemd_log.Pcr11Log.
    pcr11_log: object | None = None
    # (TPMS_ATTEST, TPMT_SIGNATURE) of TPM2_Certify over the AK, one for each of the session's key_challenges, in their
    # order (D-365, tpm.keyproof; None: agents before 0.9)
    key_proof: list[tuple[bytes, bytes]] | None = None

    def to_json(self) -> str:
        d = {
            "format": FORMAT, "session_id": self.session_id,
            "ek_public": b64(self.ek_public), "ek_certificate": b64(self.ek_certificate), "ak_public": b64(self.ak_public),
            "quote": {"message": b64(self.quote_message), "signature": b64(self.quote_signature),
                      "pcrs": {bank: {str(k): v.hex() for k, v in vals.items()} for bank, vals in self.quoted_pcrs.items()}},
            "event_log": b64(self.event_log), "ima_log": b64(self.ima_log),
            "uefi_variables": {k: b64(v) for k, v in self.uefi_variables.items()},
            "runtime": self.runtime, "agent": self.agent,
        }
        if self.pcr11_log is not None:
            d["pcr11_log"] = self.pcr11_log.to_dict()
        if self.key_proof is not None:
            d["key_proof"] = [{"message": b64(m), "signature": b64(s)} for m, s in self.key_proof]
        return json.dumps(d)

    @classmethod
    def from_json(cls, text: str | bytes) -> "Evidence":
        """Parse and type-check an evidence bundle. Every malformation raises ValueError with the offending field, so
        the verifier can refuse it before the session is consumed (review verifier-10). Read as strictly as the
        verifier reads a request (strict_json_loads): a key twice, a non-finite number, an unpaired surrogate or too
        deep nesting is a ValueError too."""
        return cls.from_dict(strict_json_loads(text))

    @classmethod
    def from_dict(cls, d) -> "Evidence":
        """Type-check an already parsed evidence bundle (the verifier's request body: no second serialize/parse round
        trip of a body that can be 32 MiB, review PROTO-1). Same checks and errors as from_json."""
        if not isinstance(d, dict):
            raise ValueError("evidence must be a JSON object")
        if d.get("format") != FORMAT:
            raise ValueError(f"unsupported evidence format {d.get('format')!r}")
        q = _field(d, "quote", dict)
        pcrs = _field(q, "pcrs", dict, "evidence.quote", optional=True) or {}
        quoted: dict[str, dict[int, bytes]] = {}
        for bank, vals in pcrs.items():
            if not isinstance(vals, dict):
                raise ValueError(f"evidence.quote.pcrs.{bank} must be an object")
            try:
                quoted[str(bank)] = {int(k): bytes.fromhex(v) for k, v in vals.items()}
            except (TypeError, ValueError) as exc:
                raise ValueError(f"evidence.quote.pcrs.{bank}: {exc}") from None
        uefi = _field(d, "uefi_variables", dict, optional=True) or {}
        pcr11_log = None
        if d.get("pcr11_log") is not None:
            from .eventlog.systemd_log import Pcr11Log
            try:
                pcr11_log = Pcr11Log.from_dict(d["pcr11_log"])
            except ValueError as exc:
                raise ValueError(f"evidence: field 'pcr11_log': {exc}") from None
        return cls(
            session_id=_field(d, "session_id", str), ek_public=_bytes(d, "ek_public"), ak_public=_bytes(d, "ak_public"),
            quote_message=_bytes(q, "message", "evidence.quote"), quote_signature=_bytes(q, "signature", "evidence.quote"),
            quoted_pcrs=quoted, event_log=_bytes(d, "event_log", optional=True) or b"",  # absent: MB-1 fails, not a refusal
            ek_certificate=_bytes(d, "ek_certificate", optional=True),
            uefi_variables={str(k): _bytes(uefi, k, "evidence.uefi_variables") for k in uefi},
            runtime=_field(d, "runtime", dict, optional=True) or {}, agent=_field(d, "agent", dict, optional=True) or {},
            ima_log=_bytes(d, "ima_log", optional=True), pcr11_log=pcr11_log, key_proof=_key_proof(d))


def runtime_to_dict(rt) -> dict:
    return asdict(rt)
