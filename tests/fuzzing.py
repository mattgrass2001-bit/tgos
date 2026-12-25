"""Mutation fuzzing of what TGOS reads from an attester (E-218; threat model section 4.5, "D: parser is the attack surface").

Not a test file: tests/test_fuzz_regression.py runs a fixed number of inputs from fixed seeds in every unit run, and
evidence/fixes/parser-fuzz/campaign.py runs the same targets for minutes. No third-party fuzzer: the mutations are
plain Python, seeded from the genuine lab vectors in tests/vectors, so every run is reproducible from its seed.

Each target states its contract:
  * a parser raises only its own error type (tcg.EventLogError, ima.ImaLogError, uefi.UEFIParseError,
    structures.TPMParseError), or returns;
  * whatever tcg.parse accepts goes through measured.interpret, checks.evaluate (remote and local) and eac_v2_verdict
    without an exception;
  * whatever ima.parse accepts is the whole input, entry by entry: it serializes back to the same bytes, every
    non-violation entry's digest is SHA-1 of its template data, and every field fits in that data (ima_contract);
  * validate_ek_certificate returns a result for any bytes (it runs before a session exists, outside any handler), and
    its readers handle bad input themselves: no input ends in its last-resort `except Exception` net;
  * the real Verifier answers a mutated session request or evidence body over HTTP with 200, 400-499 or 503, never
    another 5xx; an appraisal of a mutated attester runtime report returns a signed result;
  * `tgos verify-result`, with the verifier's key pinned, exits 0 only for a result whose signed part, signature and key
    are unchanged (fields outside the signed part are not read), or for one the verifier signed that meets the documented
    rules (lifetime, challenge, AK, EK; then always 0); any other changed, re-signed or unreadable result gives 1 or 2,
    never an exception;
  * evidence whose quote message or quote signature was changed, or whose IMA list no longer starts with the measured
    entries (PCR, template digest and template data of each; the template name is not TPM-bound, KI-136), is never
    `met` or `met_on_virtual_tpm`.
  E-247 added contracts for code written after E-218:
  * the EK rule (structures.check_endorsement_key, D-123) passes a parsed area exactly when it is template L-1 as the
    TCG profile's table gives it (L1_HEAD, built here) with a 2048-bit modulus, and the ROCA test returns a truth value;
  * systemd_log.parse never raises, keeps its bounds, and returns what Pcr11Log.from_dict accepts back unchanged;
    Pcr11Log.from_dict refuses with ValueError only;
  * K-11's rule (deployment.judge) passes only a log whose shortest PCR 11-replaying prefix is plain words in the order
    of its docstring with a listed, not withdrawn composefs-verity digest (judge_contract, written from the docstring).
Inputs are byte-level mutations of genuine vectors (mutate), and structure-aware changes that keep the framing so the
input gets past the first length checks: event logs with recomputed digests (structured_log), IMA lists re-framed with
recomputed template digests (structured_ima), and signature lists with boundary size fields (structured_signature_lists).
A target returns a short outcome label; any exception that escapes it, AssertionError of a broken contract included, is
a finding.
"""
from __future__ import annotations

import base64
import contextlib
import copy
import glob
import hashlib
import http.client
import io
import json
import math
import random
import re
import struct
import tempfile
import threading
import time
import warnings
from http.server import ThreadingHTTPServer
from pathlib import Path

import test_deployment_pin as DP
import test_ima_seal as S
from tgos.eventlog import ima, tcg, uefi
from tgos.eventlog import systemd_log as sl
from tgos.evidence import REQUIRED_BOUND_PCRS, Evidence, derive_nonce
from tgos.policy import checks, deployment as dp, measured
from tgos.policy.wellknown import WellKnownKeys
from tgos.tpm import ekcert
from tgos.tpm import structures as s

ROOT = Path(__file__).resolve().parents[1]
VEC = ROOT / "tests" / "vectors"
WK = WellKnownKeys.load()
EK_NET = "EK certificate could not be checked"
INTERESTING32 = (0, 1, 2, 0x7F, 0x80, 0xFF, 0x100, 0xFFFF, 0x10000, 0x7FFFFFFF, 0x80000000, 0xFFFFFFFF, 0xFFFFFFFE)


# === byte-level mutation ===========================================================================================
def mutate(rng: random.Random, data: bytes) -> bytes:
    """1 to 10 random edits: bit flips, boundary bytes and 16/32-bit integers, deletions, insertions, copies, cuts."""
    b = bytearray(data)
    for _ in range(rng.choice((1, 1, 1, 2, 3, 5, 10))):
        if not b:
            b += bytes([rng.randrange(256)])
            continue
        op, i = rng.randrange(9), rng.randrange(len(b))
        if op == 0:
            b[i] ^= 1 << rng.randrange(8)
        elif op == 1:
            b[i] = rng.choice((0, 0xFF, 0x7F, 0x80, 1))
        elif op in (2, 8) and len(b) >= 4:
            i = rng.randrange(len(b) - 3)
            b[i:i + 4] = struct.pack("<I" if op == 2 else ">I", rng.choice(INTERESTING32))
        elif op == 3 and len(b) >= 2:
            i = rng.randrange(len(b) - 1)
            b[i:i + 2] = struct.pack("<H", rng.choice((0, 1, 0xFFFF, 0x8000, 0x7FFF, len(b) & 0xFFFF)))
        elif op == 4:
            del b[i:i + rng.randrange(1, 64)]
        elif op == 5:
            b[i:i] = bytes(rng.randrange(256) for _ in range(rng.randrange(1, 32)))
        elif op == 6:
            j = rng.randrange(len(b))
            b[i:i] = b[j:j + rng.randrange(1, 256)]
        elif op == 7:
            del b[i:]
    return bytes(b)


def _files(pattern: str) -> list[bytes]:
    return [Path(p).read_bytes() for p in sorted(glob.glob(str(VEC / pattern)))]


# === byte-level targets ============================================================================================
def t_eventlog(raw: bytes) -> str:
    try:
        log = tcg.parse(raw)
    except tcg.EventLogError:
        return "refused"
    log.replay("sha256")
    mb = measured.interpret(log, bound_pcrs=set(REQUIRED_BOUND_PCRS))
    for mode in ("remote", "local"):
        ctx = checks.EvalContext(mode=mode, log_bound=True, ek_ok=True, ak_bound=True, quote_ok=True,
                                 tpm_trust="physical", boot_seal="ok")
        rows = checks.evaluate(mb, checks.RuntimeState(), WK, ctx)
        checks.eac_v2_verdict(rows)
        json.dumps([c.to_dict() for c in rows])
    return "parsed"


def t_ima(raw: bytes) -> str:
    try:
        log = ima.parse(raw)
        log.replay_prefixes()
    except ima.ImaLogError:
        return "refused"
    ima_contract(log, raw)
    return "parsed"


def _ima_entry_bytes(e: ima.ImaEntry) -> bytes:
    name = e.template.encode("ascii")
    if e.legacy is not None:
        d, ev_name = e.legacy
        body = d + struct.pack("<I", len(ev_name)) + ev_name
    else:
        body = struct.pack("<I", len(e.hash_input)) + e.hash_input
    return struct.pack("<I", e.pcr) + e.template_digest + struct.pack("<I", len(name)) + name + body


def ima_contract(log: ima.ImaLog, raw: bytes) -> None:
    """What ima.parse accepted is exactly the input, entry by entry, and every entry is whole: each non-violation entry's
    logged digest is SHA-1 of its template data, and each field of the template data fits inside it. Checked here with
    code of its own, not with the parser's helpers. A broken contract raises AssertionError, which is a finding."""
    if b"".join(_ima_entry_bytes(e) for e in log.entries) != bytes(raw):
        raise AssertionError("contract: the accepted IMA list does not serialize back to the input")
    for e in log.entries:
        if not e.violation and hashlib.sha1(e.hash_input, usedforsecurity=False).digest() != e.template_digest:
            raise AssertionError(f"contract: IMA entry {e.index} accepted with a digest that does not cover its data")
        if e.legacy is None:
            pos, data = 0, e.hash_input
            while pos < len(data):
                if pos + 4 > len(data) or pos + 4 + struct.unpack_from("<I", data, pos)[0] > len(data):
                    raise AssertionError(f"contract: IMA entry {e.index} accepted with a field that overruns its data")
                pos += 4 + struct.unpack_from("<I", data, pos)[0]


def t_signature_lists(raw: bytes) -> str:
    try:
        uefi.parse_signature_lists(raw)
        uefi.count_signature_entries(raw)
    except uefi.UEFIParseError:
        return "refused"
    return "parsed"


def t_variable_data(raw: bytes) -> str:
    try:
        uefi.parse_variable_data(raw)
    except uefi.UEFIParseError:
        return "refused"
    return "parsed"


def t_image_load(raw: bytes) -> str:
    uefi.describe_device_path(raw)            # never raises: it describes what it can
    try:
        uefi.parse_image_load_event(raw)
    except uefi.UEFIParseError:
        return "refused"
    return "parsed"


# The TCG EK Credential Profile's template L-1 as its Table 2 writes it, built here from the table and not from
# structures.py: type RSA, nameAlg SHA-256, objectAttributes, authPolicy PolicyA, AES-128-CFB, scheme NULL, keyBits 2048,
# exponent 0; then the 256-byte modulus (D-123, E-246).
L1_HEAD = (struct.pack(">HHI", 0x0001, 0x000B, 0x000300B2) + struct.pack(">H", 32)
           + bytes.fromhex("837197674484B3F81A90CC8D46A5D724FD52D76E06520B64F2A1DA1B331469AA")
           + struct.pack(">HHHH", 0x0006, 128, 0x0043, 0x0010) + struct.pack(">HI", 2048, 0) + struct.pack(">H", 256))


def t_tpm_public(raw: bytes) -> str:
    """Every key rule runs on whatever parses. E-247: the EK rule (D-123) passes exactly the L-1 area with a 2048-bit
    modulus, and the ROCA test (D-118) returns a truth value."""
    try:
        pub = s.parse_public(raw)
    except s.TPMParseError:
        return "refused"
    s.check_attestation_key(pub)
    ek_ok = s.check_endorsement_key(pub) == []
    modulus = pub.raw[len(L1_HEAD):]
    l1 = (pub.raw[:len(L1_HEAD)] == L1_HEAD and len(modulus) == 256 and modulus[0] & 0x80 != 0)
    if ek_ok != l1:
        raise AssertionError(f"check_endorsement_key says {'L-1' if ek_ok else 'not L-1'} for an area that is "
                             f"{'' if l1 else 'not '}template L-1: {pub.raw[:60].hex()}")
    if not isinstance(s.rsa_key_has_roca_fingerprint(pub), bool):
        raise AssertionError("the ROCA test returned something other than True or False")
    return "parsed, L-1" if ek_ok else "parsed"


def structured_ek(rng: random.Random) -> bytes:
    """A genuine L-1 EK area (a lab vector) with one byte of its first 58 bytes (every field but the modulus) or of the
    modulus's first byte changed, or unchanged (review RF2-3: a rule that ignores one byte is caught in a unit run)."""
    raw = bytearray(rng.choice(_files("*/ek.pub")))
    head = len(raw) - 314              # 2 for a TPM2B-wrapped area, 0 for a bare one
    if rng.random() < 0.9:
        i = head + rng.choice(range(len(L1_HEAD) + 1))
        raw[i] = rng.choice([v for v in range(256) if v != raw[i]])
    return bytes(raw)


# === systemd's PCR 11 log and K-11's rule (E-247: code added after E-218, by E-240) ================================
WITHDRAWN_CFS = hashlib.sha256(b"a withdrawn .ostree.cfs").hexdigest()
# review RF2-1: the withdrawn digest is also named by a second entry that is not withdrawn (a withdrawal in any entry
# wins), and NEAR_CFS shares all but its last digit with the listed one
PCR11_REFERENCE = dp.DeploymentList([dp.Deployment("tgos", DP.CFS, ("0.2.0",)),
                                     dp.Deployment("tgos-nvidia", WITHDRAWN_CFS, ("0.1.9",)),
                                     dp.Deployment("tgos", WITHDRAWN_CFS, ("0.1.9",), withdrawn="test: withdrawn")],
                                    "fuzz list")
NEAR_CFS = DP.CFS[:63] + ("0" if DP.CFS[63] != "0" else "1")
# review RF2-2: the word's grammar, written here from deployment.py's docstring and not taken from its WORD
PIN_WORD = re.compile(r"tgos-deployment:composefs-verity:cfs-sha256:([0-9a-f]{64})")


def _pcr11_bounds(log, *, error_allowed: bool = False) -> None:
    if len(log.records) > sl.MAX_RECORDS:
        raise AssertionError(f"{len(log.records)} records, more than {sl.MAX_RECORDS}")
    if log.error is not None and not (error_allowed and log.error in sl.ERRORS and not log.records):
        raise AssertionError(f"error {log.error!r} with {len(log.records)} record(s)")
    for flag in (log.incomplete, log.truncated):
        if type(flag) is not bool:
            raise AssertionError(f"flag {flag!r} is not true or false")
    if type(log.unreadable_records) is not int or not 0 <= log.unreadable_records <= sl.MAX_LOG_BYTES:
        raise AssertionError(f"unreadable_records {log.unreadable_records!r}")
    for r in log.records:
        if r.sha256 is not None and not (type(r.sha256) is str and len(r.sha256) == 64
                                         and all(c in "0123456789abcdef" for c in r.sha256)):
            raise AssertionError(f"record digest {r.sha256!r} is not 64 lower-case hex digits")
        if r.string is not None and not (type(r.string) is str and 0 < len(r.string) <= sl.MAX_WORD):
            raise AssertionError(f"record word {r.string!r:.80} is out of bounds")


def _pcr11_record_count(raw: bytes) -> tuple[int, int]:
    """(PCR 11 records, unreadable elements) of a log, counted here: an element is a JSON object (read as strictly as
    the verifier reads JSON), and a PCR 11 record is one whose "pcr" is the integer 11 (not 11.0, not true)."""
    from tgos.evidence import strict_json_loads
    chunks = raw.split(b"\x1e")
    pcr11, bad = 0, 1 if chunks[0].strip() else 0
    for chunk in chunks[1:]:
        try:
            doc = strict_json_loads(chunk.strip(b"\n\r\t ").decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            doc = None
        if not isinstance(doc, dict):
            bad += 1
        elif type(doc.get("pcr")) is int and doc["pcr"] == 11:
            pcr11 += 1
    return pcr11, bad


def pcr11_log_contract(log, raw: bytes | None = None) -> None:
    """What eventlog.systemd_log.parse returns is what the agent sends: bounded, accepted as it is by the verifier's
    Pcr11Log.from_dict (a log the agent read must never make its own evidence unreadable), and, for the bytes `raw` it
    read, exactly its PCR 11 records (counted independently: _pcr11_record_count, review RF2-4)."""
    _pcr11_bounds(log)
    if sl.Pcr11Log.from_dict(json.loads(json.dumps(log.to_dict()))) != log:
        raise AssertionError("the verifier reads back another log than the agent sent")
    if raw is not None:
        n, bad = _pcr11_record_count(raw)
        if (len(log.records), log.truncated, log.unreadable_records) != (min(n, sl.MAX_RECORDS), n > sl.MAX_RECORDS, bad):
            raise AssertionError(f"the reader kept {len(log.records)} record(s) (truncated {log.truncated}, "
                                 f"{log.unreadable_records} unreadable); the log has {n} PCR 11 record(s), {bad} unreadable")


def _replay11(records) -> list[bytes]:
    """PCR 11 after each record, as long as records carry a digest (index 0: nothing extended)."""
    v, out = bytes(32), [bytes(32)]
    for r in records:
        if r.sha256 is None:
            break
        v = hashlib.sha256(v + bytes.fromhex(r.sha256)).digest()
        out.append(v)
    return out


def judge_contract(pcr11: bytes, log, finding) -> str:
    """K-11's rule written from its docstring, not from deployment.py: a PASS needs the shortest record prefix that
    replays to PCR 11 to be plain words, exactly enter-initrd, a composefs-verity word with a listed digest,
    leave-initrd, then sysinit and ready or a prefix of them; and no tgos-emergency."""
    if finding.ok != (finding.problems == []):
        raise AssertionError(f"ok={finding.ok} with problems {finding.problems}")
    if not finding.ok:
        return "fail"
    values = _replay11(log.records)
    bound = next((i for i, v in enumerate(values) if v == pcr11), None)
    words = [r.string for r in log.records[:bound or 0]]
    plain = all(r.string is not None and hashlib.sha256(r.string.encode("utf-8", "surrogatepass")).hexdigest() == r.sha256
                for r in log.records[:bound or 0])
    m = PIN_WORD.fullmatch(words[1]) if bound and bound >= 3 and words[1] else None
    listed = ({e.cfs_sha256 for e in PCR11_REFERENCE.entries}
              - {e.cfs_sha256 for e in PCR11_REFERENCE.entries if e.withdrawn})
    if not (log.error is None and bound is not None and bound >= 3 and plain and words[0] == "enter-initrd"
            and words[2] == "leave-initrd" and tuple(words[3:]) == ("sysinit", "ready")[:bound - 3] and m
            and m.group(1) in listed and "tgos-emergency" not in words):
        raise AssertionError(f"K-11 passed a log that the rule refuses: bound {bound}, words {words}")
    return "pass"


def _pcr11_values(rng: random.Random, log) -> list[bytes]:
    values = _replay11(log.records)
    return [rng.choice(values), DP.pcr11_of(DP.BOOT), rng.randbytes(32)]


def t_pcr11_file(raw: bytes) -> str:
    log = sl.parse(raw)
    pcr11_log_contract(log, raw)
    rng = random.Random(raw)
    outcome = {judge_contract(v, log, dp.judge(v, log, PCR11_REFERENCE)) for v in _pcr11_values(rng, log)}
    head = "refused element(s)" if log.unreadable_records else "parsed"     # parse never raises; it skips what it refuses
    return f"{head}, {min(len(log.records), 3)}+ record(s), K-11 " + "/".join(sorted(outcome))


def _pcr11_seeds() -> list[bytes]:
    pin = DP.PIN
    return [DP.genuine_log(), DP.genuine_log(DP.BOOT[:3]),
            DP.genuine_log(["enter-initrd", "tgos-deployment:unpinned:no-verity", "leave-initrd", "sysinit"]),
            DP.genuine_log(["enter-initrd", pin.replace("composefs-verity", "composefs"), "leave-initrd"]),
            DP.genuine_log() + DP.record("tgos-emergency") + DP.record("enter-initrd"),
            DP.genuine_log() + DP.record("ready") * (sl.MAX_RECORDS - 4),       # one past the limit: cut and marked
            DP.record("enter-initrd") + DP.record("") + DP.record("x" * (sl.MAX_WORD + 1)),   # words the reader drops
            # elements that are not PCR 11 records although they look close (review RF2-4)
            b'\x1e{"pcr":11.0,"digests":[],"content":{"string":"a"}}\n\x1e{"pcr":true}\n\x1e{"pcr":"11"}\n'
            b'\x1e{"nv_index":11}\n' + DP.record("ready")]


_PCR11_WORDS = ("enter-initrd", "leave-initrd", "sysinit", "ready", "tgos-emergency", "shutdown", "final")


def structured_pcr11(rng: random.Random):
    """(PCR 11, a Pcr11Log as the verifier reads it): a sequence of systemd's phase words and TGOS words, some changed
    (another case, a space, a NUL, an unlisted or non-verity digest), some records not plain (another digest, none, no
    word), and PCR 11 the replay of a random prefix, of the honest boot, or random."""
    cfs = rng.choice((DP.CFS, DP.CFS, DP.OTHER_CFS, WITHDRAWN_CFS, NEAR_CFS, "0" * 64))
    tgos = rng.choice((f"tgos-deployment:composefs-verity:cfs-sha256:{cfs}",) * 4 + (
                       f"tgos-deployment:composefs:cfs-sha256:{cfs}",
                       "tgos-deployment:unpinned:no-verity", f"tgos-deployment:composefs-verity:cfs-sha256:{cfs.upper()}",
                       f"tgos-deployment:composefs-verity-x:cfs-sha256:{cfs}",
                       f"tgos-deployment:composefs-verity:x:cfs-sha256:{cfs}", f"tgos-deployment:composefs-verity:cfs-sha256:{cfs}0",
                       f"tgos-deployment:composefs-verity:cfs-sha256:{cfs}\n"))
    words = list(DP.BOOT[:rng.choice((3, 4, 5, 5, 5))])
    words[1] = tgos
    for _ in range(rng.choice((0, 0, 1, 1, 2, 3))):
        op, i = rng.randrange(5), rng.randrange(len(words) + 1)
        if op == 0:
            words.insert(i, rng.choice(_PCR11_WORDS + (tgos, DP.PIN)))
        elif op == 1 and words:
            del words[min(i, len(words) - 1)]
        elif op == 2 and words:
            j = min(i, len(words) - 1)
            words[j] = rng.choice((words[j].upper(), words[j] + " ", " " + words[j], words[j] + "\x00", words[j][:-1] or "x"))
        elif op == 3 and len(words) > 1:
            j = rng.randrange(len(words) - 1)
            words[j], words[j + 1] = words[j + 1], words[j]
        else:
            words.append(rng.choice(_PCR11_WORDS))
    records = []
    for w in words:
        r = rng.random()
        if w.startswith("tgos-deployment:") and rng.random() < 0.2:
            # the log names one deployment while the TPM was extended with another's word (the attack K-11's plain-word
            # test stops; review RF2, fault RF-k)
            records.append(sl.Pcr11Record(DP.sha(w.replace(cfs, DP.OTHER_CFS) if cfs != DP.OTHER_CFS else DP.PIN), w))
        elif r < 0.05:
            records.append(sl.Pcr11Record(None, w))
        elif r < 0.1:
            records.append(sl.Pcr11Record(DP.sha(w), None))
        elif r < 0.15:
            records.append(sl.Pcr11Record(DP.sha(rng.choice(_PCR11_WORDS)), w))
        else:
            records.append(sl.Pcr11Record(DP.sha(w), w if len(w) <= sl.MAX_WORD else None))
    log = sl.Pcr11Log(tuple(records[:sl.MAX_RECORDS]), incomplete=rng.random() < 0.1)
    return rng.choice(_pcr11_values(rng, log) + [_replay11(log.records)[-1]] * 2), log


def t_pcr11_structured(rng: random.Random) -> str:
    pcr11, log = structured_pcr11(rng)
    return "K-11 " + judge_contract(pcr11, log, dp.judge(pcr11, log, PCR11_REFERENCE))


def _pcr11_dict_edit(rng: random.Random, seed: dict) -> dict:
    """One edit at a bound of the field (review RF2-4): one record past the limit, an upper-case digest, a flag or
    count of another type, an error next to records, an empty or over-long word."""
    doc = copy.deepcopy(seed)
    record = {"sha256": DP.sha("ready"), "string": "ready"}
    op = rng.randrange(8)
    if op == 0:
        doc["records"] = [record] * rng.choice((sl.MAX_RECORDS, sl.MAX_RECORDS + 1))
    elif op == 1:
        doc["records"] = [dict(record, sha256=record["sha256"].upper())]
    elif op == 2:
        doc["unreadable_records"] = rng.choice((True, False, 1.0, sl.MAX_LOG_BYTES, sl.MAX_LOG_BYTES + 1, -1))
    elif op == 3:
        doc[rng.choice(("incomplete", "truncated"))] = rng.choice((0, 1, "true", None))
    elif op == 4:
        doc["error"], doc["records"] = rng.choice(sl.ERRORS), rng.choice(([], [record]))
    elif op == 5:
        doc["records"] = [dict(record, string=rng.choice(("", "x" * sl.MAX_WORD, "x" * (sl.MAX_WORD + 1))))]
    elif op == 6:
        doc["records"] = [dict(record, sha256=rng.choice((None, "0" * 63, "0" * 65, 5)))]
    else:
        doc["records"] = [{k: v for k, v in record.items() if k != rng.choice(("sha256", "string"))}]
    return doc


def t_pcr11_dict(rng: random.Random) -> str:
    """The field as an attester sends it, any JSON value changed: Pcr11Log.from_dict refuses with ValueError only, and
    what it accepts goes through K-11's rule under its contract."""
    seed = sl.parse(rng.choice(_pcr11_seeds())).to_dict()
    doc = mutate_json(rng, seed) if rng.random() < 0.7 else _pcr11_dict_edit(rng, seed)
    try:
        log = sl.Pcr11Log.from_dict(doc)
    except ValueError:
        return "refused"
    _pcr11_bounds(log, error_allowed=True)        # what the verifier takes is what an agent can send (review RF2-4)
    outcome = {judge_contract(v, log, dp.judge(v, log, PCR11_REFERENCE)) for v in _pcr11_values(rng, log)}
    return "accepted, K-11 " + "/".join(sorted(outcome))


def t_tpm_attest(raw: bytes) -> str:
    try:
        s.parse_attest(raw)
    except s.TPMParseError:
        return "refused"
    return "parsed"


def t_tpm_signature(raw: bytes) -> str:
    try:
        s.parse_signature(raw)
    except s.TPMParseError:
        return "refused"
    return "parsed"


_EK: dict = {}


def _ek_material() -> dict:
    """A simulated TPM's EK certificate under its own CA (a virtual anchor), next to the physical roots TGOS ships: an
    unchanged certificate validates, so mutations reach every step (DER, extensions, chain, signature, key match)."""
    if not _EK:
        with tempfile.TemporaryDirectory(prefix="tgos-fuzz-ek-") as work:
            tpm = S.SimTPM(Path(work))
            trust = ekcert.TrustStore()
            trust.add_file(tpm.ca_path, "virtual", label="tgos-fuzz-anchor")
            trust.add_dir(ROOT / "data" / "tpm-roots" / "physical", "physical")
            trust.add_dir(ROOT / "data" / "tpm-roots" / "intermediates", "physical", as_intermediate=True)
            _EK.update(trust=trust, ek=s.parse_public(tpm.ek_public),
                       seeds=[tpm.ek_cert_der] + _files("*/ek-rsa-cert.der"))
    return _EK


def t_ek_certificate(raw: bytes) -> str:
    m = _ek_material()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")      # cryptography warns about negative serial numbers it still parses
        res = ekcert.validate_ek_certificate(raw, m["ek"], m["trust"], extra_intermediates=[])
    if any(p.startswith(EK_NET) for p in res.problems):
        # the last-resort net of validate_ek_certificate: every reader inside handles bad input itself (audit EK-4)
        raise AssertionError(f"contract: an EK certificate reached the last-resort net: {res.problems[0][:200]}")
    return "ok" if res.ok else "refused: " + (res.problems[0][:40] if res.problems else "?")


def _mok_seeds() -> list[bytes]:
    out = []
    for raw in _files("*/mok/*"):
        out.append(raw)
        if len(raw) > 4:
            out.append(uefi.strip_efivarfs_attributes(raw))
    return [x for x in out if x]


def _variable_seeds() -> list[bytes]:
    """UEFI_VARIABLE_DATA of the vectors' EV_EFI_VARIABLE_* events (Secure Boot state, PK, KEK, db, dbx, Boot####)."""
    out: dict[bytes, None] = {}
    for raw in _files("*/eventlog.bin"):
        out.update((e.data, None) for e in tcg.parse(raw).events if "VARIABLE" in e.type_name and len(e.data) >= 32)
    return list(out)


def _signature_list_seeds() -> list[bytes]:
    """MOK lists as efivarfs holds them, and the PK, KEK, db and dbx lists the firmware measured."""
    out = dict.fromkeys(_mok_seeds())
    for raw in _variable_seeds():
        var = uefi.parse_variable_data(raw)
        if var.name in ("PK", "KEK", "db", "dbx") and var.data:
            out[var.data] = None
    return list(out)


def _image_load_seeds() -> list[bytes]:
    out = []
    for raw in _files("*/eventlog.bin")[:3]:
        out += [e.data for e in tcg.parse(raw).events if e.type_name.endswith("APPLICATION")]
    return out


def _signature_seeds() -> list[bytes]:
    return _files("*/quote.sig")


BYTE_TARGETS = {
    # name: (target, seeds)
    "eventlog": (t_eventlog, lambda: _files("*/eventlog.bin")),
    "ima": (t_ima, lambda: _files("*/ima.bin")),
    "signature_lists": (t_signature_lists, _signature_list_seeds),
    "variable_data": (t_variable_data, _variable_seeds),
    "image_load": (t_image_load, _image_load_seeds),
    "tpm_public": (t_tpm_public, lambda: _files("*/ek.pub") + _files("*/ak.pub")),
    "tpm_attest": (t_tpm_attest, lambda: _files("*/quote.msg")),
    "tpm_signature": (t_tpm_signature, _signature_seeds),
    "ek_certificate": (t_ek_certificate, lambda: _ek_material()["seeds"]),
    "pcr11_log": (t_pcr11_file, _pcr11_seeds),
}


# === structure-aware event logs: well-formed records, one event changed, digests recomputed ======================
_ALG = {0x0004: hashlib.sha1, 0x000B: hashlib.sha256, 0x000C: hashlib.sha384, 0x000D: hashlib.sha512}
_SIZE = {0x0004: 20, 0x000B: 32, 0x000C: 48, 0x000D: 64}
_TYPES = (0x0D, 0x04, 0x05, 0x06, 0x07, 0x08, 0x80000001, 0x80000002, 0x80000003, 0x80000004, 0x80000005, 0x80000006,
          0x80000007, 0x80000008, 0x80000009, 0x8000000A, 0x8000000B, 0x800000E0, 0x800000E1, 0x800000E3, 0x800000E4)


def _records(raw: bytes) -> list[tuple[int, int, int]]:
    """(index, start, end) of every record after the Spec ID event, for any digest algorithms the record lists."""
    out, pos, idx = [], 32 + struct.unpack_from("<I", raw, 28)[0], 0
    while pos + 12 <= len(raw):
        p = pos + 12
        for _ in range(struct.unpack_from("<I", raw, pos + 8)[0]):
            p += 2 + _SIZE[struct.unpack_from("<H", raw, p)[0]]
        end = p + 4 + struct.unpack_from("<I", raw, p)[0]
        idx += 1
        out.append((idx, pos, end))
        pos = end
    return out


def _split(rec: bytes) -> tuple[int, int, list[int], bytes]:
    pcr, etype, count = struct.unpack_from("<III", rec, 0)
    p, algs = 12, []
    for _ in range(count):
        alg = struct.unpack_from("<H", rec, p)[0]
        algs.append(alg)
        p += 2 + _SIZE[alg]
    size = struct.unpack_from("<I", rec, p)[0]
    return pcr, etype, algs, rec[p + 4:p + 4 + size]


def _build(pcr: int, etype: int, algs: list[int], data: bytes, payload: bytes | None = None) -> bytes:
    payload = data if payload is None else payload
    digests = b"".join(struct.pack("<H", a) + _ALG[a](payload).digest() for a in algs)
    return struct.pack("<III", pcr, etype, len(algs)) + digests + struct.pack("<I", len(data)) + data


def _rewrite(raw: bytes, replace: dict[int, bytes | None], insert: dict[int, bytes]) -> bytes:
    head = 32 + struct.unpack_from("<I", raw, 28)[0]
    out = bytearray(raw[:head])
    for idx, a, b in _records(raw):
        out += insert.get(idx, b"")
        rec = replace.get(idx, raw[a:b])
        out += rec or b""
    return bytes(out)


_LOGS: list[bytes] = []
_ALL_RECORDS: list[bytes] = []


def _logs() -> list[bytes]:
    if not _LOGS:
        _LOGS.extend(_files("*/eventlog.bin"))
        for raw in _LOGS:
            _ALL_RECORDS.extend(raw[a:b] for _, a, b in _records(raw))
    return _LOGS


def structured_log(rng: random.Random) -> bytes:
    """A genuine log with 1 to 3 well-formed changes: an event's data mutated (digests recomputed), its type or PCR
    changed, a record from any log inserted, a record dropped, or digests that no longer cover the data."""
    raw = rng.choice(_logs())
    recs = _records(raw)
    replace: dict[int, bytes | None] = {}
    insert: dict[int, bytes] = {}
    for _ in range(rng.choice((1, 1, 2, 3))):
        idx, a, b = rng.choice(recs)
        pcr, etype, algs, data = _split(raw[a:b])
        op = rng.randrange(6)
        if op == 0:
            data = mutate(rng, data)
        elif op == 1:
            etype = rng.choice(_TYPES)
        elif op == 2:
            pcr = rng.choice((0, 1, 2, 4, 5, 7, 8, 9, 11, 12, 14, 15, 23))
        elif op == 3:
            opcr, otype, _, odata = _split(rng.choice(_ALL_RECORDS))
            insert[idx] = _build(opcr if rng.random() < 0.7 else pcr, otype, algs,
                                 mutate(rng, odata) if rng.random() < 0.5 else odata)
            continue
        elif op == 4:
            replace[idx] = None
            continue
        else:
            replace[idx] = _build(pcr, etype, algs, data, payload=rng.randbytes(8))
            continue
        replace[idx] = _build(pcr, etype, algs, data)
    return _rewrite(raw, replace, insert)


# === structure-aware IMA lists and signature lists: the framing is kept, one value inside is changed ================
_IMA_LOGS: list[tuple[bytes, list[ima.ImaEntry]]] = []
_TEMPLATES = ("ima-ng", "ima-sig", "ima-buf", "ima-modsig", "ima", "d-ng|n-ng", "d-ng|n-ng|sig|d-modsig|modsig", "x")


def structured_ima(rng: random.Random) -> bytes:
    """A genuine IMA list with 1 to 3 entries changed, re-framed so the lengths agree: template data mutated with the
    digest recomputed, a field length inside the data changed (digest recomputed), the entry turned into a violation
    (all-zero digest, which the kernel logs without a digest), another template name, or another PCR."""
    if not _IMA_LOGS:
        _IMA_LOGS.extend((raw, ima.parse(raw).entries) for raw in _files("*/ima.bin"))
    _, entries = rng.choice(_IMA_LOGS)
    out = [(e.pcr, e.template_digest, e.template, e.legacy, e.hash_input) for e in entries]
    for _ in range(rng.choice((1, 1, 2, 3))):
        i = rng.randrange(len(out))
        pcr, digest, template, legacy, data = out[i]
        op = rng.randrange(5)
        if op == 0 or op == 2:
            data = mutate(rng, data)
        elif op == 1 and len(data) >= 4:
            fields, pos = [], 0
            while pos + 4 <= len(data):
                fields.append(pos)
                pos += 4 + struct.unpack_from("<I", data, pos)[0]
            at = rng.choice(fields or [0])
            cur = struct.unpack_from("<I", data, at)[0]
            new = rng.choice(INTERESTING32 + (cur + 1, max(cur - 1, 0), cur + 4, len(data), len(data) - at))
            data = data[:at] + struct.pack("<I", new & 0xFFFFFFFF) + data[at + 4:]
        elif op == 3:
            template = rng.choice(_TEMPLATES)
        else:
            pcr = rng.choice((10, 11, 0, 0xFFFFFFFF))
        legacy = None if template != "ima" or len(data) < 20 else (data[:20], data[20:20 + 255])
        if op == 2:
            digest = bytes(20)
        elif digest != bytes(20):
            digest = hashlib.sha1(data if legacy is None else legacy[0] + legacy[1].ljust(256, b"\x00"),
                                  usedforsecurity=False).digest()
        out[i] = (pcr, digest, template, legacy, data)
    blob = bytearray()
    for pcr, digest, template, legacy, data in out:
        name = template.encode()
        blob += struct.pack("<I", pcr) + digest + struct.pack("<I", len(name)) + name
        if legacy is not None:
            blob += legacy[0] + struct.pack("<I", len(legacy[1])) + legacy[1]
        else:
            blob += struct.pack("<I", len(data)) + data
    return bytes(blob)


_SIGLISTS: list[tuple[bytes, list[int]]] = []


def structured_signature_lists(rng: random.Random) -> bytes:
    """A genuine MOK or db list with 1 or 2 of its EFI_SIGNATURE_LIST size fields (SignatureListSize, SignatureHeaderSize,
    SignatureSize) set to a boundary value, or an entry added or cut without fixing the sizes."""
    if not _SIGLISTS:
        for raw in _signature_list_seeds():
            try:
                heads = [h[0] for h in uefi._signature_list_headers(raw, 1_000_000)]
            except uefi.UEFIParseError:
                continue
            if heads:
                _SIGLISTS.append((raw, heads))
    raw, heads = rng.choice(_SIGLISTS)
    b = bytearray(raw)
    for _ in range(rng.choice((1, 1, 2))):
        at = rng.choice(heads)
        if rng.random() < 0.8:
            off = at + rng.choice((16, 20, 24))
            cur = struct.unpack_from("<I", b, off)[0]
            new = rng.choice(INTERESTING32 + (1, 15, 16, 17, 28, 44, 48, cur + 1, max(cur - 1, 0), cur * 2, len(b) - at))
            b[off:off + 4] = struct.pack("<I", new & 0xFFFFFFFF)
        elif rng.random() < 0.5:
            b[at + 28:at + 28] = rng.randbytes(rng.choice((1, 16, 48)))
        else:
            del b[len(b) - rng.choice((1, 16, 48)):]
    return bytes(b)


# === JSON type confusion ===========================================================================================
def rand_json(rng: random.Random, depth: int = 0):
    c = rng.randrange(12 if depth < 3 else 8)
    if c < 8:
        return (None, True, False, 0, -1, 2**70, 1.5, "", "x" * rng.randrange(1, 300), "AAAA", "====",
                "é")[rng.randrange(12)]
    if c < 10:
        return [rand_json(rng, depth + 1) for _ in range(rng.randrange(4))]
    return {rng.choice(("sha256", "10", "0", "a", "")): rand_json(rng, depth + 1) for _ in range(rng.randrange(4))}


def mutate_json(rng: random.Random, obj):
    """1 or 2 changes anywhere in a JSON object: a value replaced by any JSON value, a key dropped or added."""
    obj = copy.deepcopy(obj)
    for _ in range(rng.choice((1, 1, 2))):
        cur = obj
        while True:
            if isinstance(cur, dict) and cur:
                k = rng.choice(list(cur))
                if isinstance(cur[k], (dict, list)) and cur[k] and rng.random() < 0.5:
                    cur = cur[k]
                    continue
                r = rng.random()
                if r < 0.1:
                    cur.pop(k)
                elif r < 0.2:
                    cur[rng.choice(("x", "", "0"))] = rand_json(rng)
                else:
                    cur[k] = rand_json(rng)
            elif isinstance(cur, list) and cur:
                i = rng.randrange(len(cur))
                if isinstance(cur[i], (dict, list)) and cur[i] and rng.random() < 0.5:
                    cur = cur[i]
                    continue
                cur[i] = rand_json(rng)
            break
    return obj


# === the real Verifier over HTTP ===================================================================================
class LiveVerifier:
    """SimTPM + the real Verifier behind its real HTTP handler on a loopback port (limits raised: refused evidence
    leaves its session open, so a fuzz run opens many)."""

    def __init__(self, workdir: Path | None = None):
        import test_verdict_r4 as R          # the genuine protected boot, remeasured honestly
        import pm2_support as P
        from tgos.verifier import service
        self.service = service
        self._own = None if workdir else tempfile.TemporaryDirectory(prefix="tgos-fuzz-")
        self.work = Path(workdir or self._own.name)
        self.tpm = S.SimTPM(self.work)
        trust = ekcert.TrustStore()
        trust.add_file(self.tpm.ca_path, "virtual", label="tgos-test-anchor")
        self.v = service.Verifier(trust, WK, self.work / "state", store_limit=64 * 1024 * 1024,
                                  max_open_sessions=1_000_000, max_sessions_per_client=1_000_000)
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), service.make_handler(self.v))
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.vm = R.VM
        self.log, self.ima, self.pcrs, body = R.remeasure("")
        self.runtime = dict(R.runtime_txt(), **P.enforcement_ok(body))
        b64 = lambda b: base64.b64encode(b).decode()            # noqa: E731
        self.session_request = {"ek_public": b64(self.tpm.ek_public), "ak_public": b64(self.tpm.ak_public),
                                "ek_certificate": b64(self.tpm.ek_cert_der)}

    def close(self) -> None:
        self.httpd.shutdown()
        self.httpd.server_close()
        if self._own:
            self._own.cleanup()

    def post(self, path: str, data: bytes) -> tuple[int, bytes]:
        c = http.client.HTTPConnection("127.0.0.1", self.httpd.server_address[1], timeout=60)
        try:
            c.request("POST", path, body=data, headers={"Content-Type": "application/json"})
            r = c.getresponse()
            return r.status, r.read()
        finally:
            c.close()

    def honest_evidence(self, runtime: dict | None = None, challenge: bytes = b"") -> tuple[str, dict]:
        req = dict(self.session_request, **({"challenge": base64.b64encode(challenge).decode()} if challenge else {}))
        status, out = self.post("/v1/sessions", json.dumps(req).encode())
        assert status == 200, (status, out[:300])
        sess = json.loads(out)
        secret = self.tpm.activate_credential(base64.b64decode(sess["credential"]))
        msg, sig = self.tpm.quote(derive_nonce(sess["session_id"], secret, challenge), self.pcrs, S.QUOTE_PCRS)
        ev = Evidence(session_id=sess["session_id"], ek_public=self.tpm.ek_public, ek_certificate=self.tpm.ek_cert_der,
                      ak_public=self.tpm.ak_public, quote_message=msg, quote_signature=sig,
                      quoted_pcrs={"sha256": {p: self.pcrs[p] for p in S.QUOTE_PCRS}}, event_log=self.log,
                      uefi_variables={n: (VEC / self.vm / "mok" / n).read_bytes() for n in S.MOK_NAMES},
                      runtime=self.runtime if runtime is None else runtime, ima_log=self.ima)
        return sess["session_id"], json.loads(ev.to_json())


def _decoded(holder, key: str) -> bytes | None:
    try:
        return base64.b64decode(holder[key], validate=True)
    except Exception:   # noqa: BLE001 - anything the verifier cannot read as this field
        return None


def ima_bound_entries(raw: bytes | None) -> list[tuple] | None:
    """What PCR 10 binds of each IMA entry: its PCR, its logged template digest and its template data (with the legacy
    template's digest and name). The template name is not bound (the kernel hashes the template data only; KI-136)."""
    try:
        return [(e.pcr, e.template_digest, e.hash_input, e.legacy) for e in ima.parse(raw).entries]
    except (ima.ImaLogError, TypeError):
        return None


def _bound_parts_changed(honest: dict, sent: dict) -> bool:
    """True when the quote message or signature differs, or the IMA list no longer starts with the honest entries'
    bound parts (entries after them are not covered by the quote, by design: the list grows while the agent quotes)."""
    sq = sent.get("quote")
    if not isinstance(sq, dict):
        return True
    if any(_decoded(honest["quote"], k) != _decoded(sq, k) for k in ("message", "signature")):
        return True
    h = ima_bound_entries(base64.b64decode(honest["ima_log"]))
    got = ima_bound_entries(_decoded(sent, "ima_log")) if "ima_log" in sent else None
    return got is None or got[:len(h)] != h


def t_http(live: LiveVerifier, rng: random.Random) -> str:
    """One mutated request: a session request (30 %), or an evidence body for a fresh honest session (70 %) with either
    the bytes of its quote message, quote signature, IMA list or event log changed, or any JSON value changed."""
    if rng.random() < 0.3:
        req = mutate_json(rng, live.session_request)
        try:
            data = json.dumps(req, allow_nan=False).encode()
        except ValueError:
            return "unsendable"
        status, out = live.post("/v1/sessions", data)
        if status >= 500 and status != 503:
            raise AssertionError(f"session request answered {status}: {out[:300]!r} for {json.dumps(req)[:300]}")
        return f"session {status}"
    sid, honest = live.honest_evidence()
    if rng.random() < 0.3:      # E-247: systemd's PCR 11 log, as an agent of 0.1.9 sends it
        honest["pcr11_log"] = sl.parse(rng.choice(_pcr11_seeds())).to_dict()
    if rng.random() < 0.4:      # the bytes of a TPM-bound part, changed and sent as valid base64
        sent = copy.deepcopy(honest)
        where = rng.choice((("quote", "message"), ("quote", "signature"), ("ima_log",), ("event_log",)))
        holder = sent["quote"] if where[0] == "quote" else sent
        holder[where[-1]] = base64.b64encode(mutate(rng, base64.b64decode(holder[where[-1]]))).decode()
    else:
        sent = mutate_json(rng, honest)
    try:
        data = json.dumps(sent, allow_nan=False).encode()
    except ValueError:
        return "unsendable"
    status, out = live.post(f"/v1/sessions/{sid}/evidence", data)
    if status >= 500 and status != 503:
        raise AssertionError(f"evidence answered {status}: {out[:300]!r}")
    if status == 200:
        state = json.loads(out)["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
        if state in ("met", "met_on_virtual_tpm") and _bound_parts_changed(honest, sent):
            raise AssertionError(f"evidence with a changed quote or bound IMA entry was {state}")
        return f"evidence 200 {state}"
    return f"evidence {status}"


# === the relying party: `tgos verify-result` on a signed result that passed through the attester ====================
CHALLENGE = bytes(range(16))
ATTACKER_KEY = None


class SignedResult:
    """One genuine signed result of the real verifier (with a relying-party challenge) and what verify-result is told to
    expect: the verifier's key, the challenge, the AK name and the EK pseudonym."""

    def __init__(self, live: LiveVerifier):
        sid, body = live.honest_evidence(challenge=CHALLENGE)
        status, out = live.post(f"/v1/sessions/{sid}/evidence", json.dumps(body).encode())
        assert status == 200, (status, out[:300])
        self.signed = json.loads(out)
        self.text = out
        self.key = self.signed["verifier_public_key"]
        subject = self.signed["result"]["subject"]
        self.expect = ["--public-key", self.key, "--challenge", CHALLENGE.hex(),
                       "--expect-ak-name", subject["ak_name"], "--expect-ek-pseudonym", subject["ek_pseudonym"]]
        self.signed_part = live.service.canonical(self.signed["result"])
        self.dir = tempfile.TemporaryDirectory(prefix="tgos-fuzz-result-")
        self.path = Path(self.dir.name) / "result.json"


def _resign(live: LiveVerifier, signed: dict) -> dict:
    """The result re-signed with a key of the attacker's own, embedded as verifier_public_key (review verifier-4)."""
    global ATTACKER_KEY
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
    ATTACKER_KEY = ATTACKER_KEY or Ed25519PrivateKey.from_private_bytes(bytes(range(32)))
    out = dict(signed)
    out["signature"] = base64.b64encode(ATTACKER_KEY.sign(live.service.canonical(signed["result"]))).decode()
    out["verifier_public_key"] = base64.b64encode(ATTACKER_KEY.public_key().public_bytes(Encoding.Raw,
                                                                                         PublicFormat.Raw)).decode()
    return out


def sign_genuine(live: LiveVerifier, signed: dict) -> dict:
    """The result signed again with the verifier's own key: a stand-in for any result the verifier could have signed."""
    out = dict(signed)
    out["signature"] = base64.b64encode(live.v.key.sign(live.service.canonical(signed["result"]))).decode()
    return out


def _number(v) -> float | None:
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    try:
        f = float(v)
    except OverflowError:
        return None
    return f if math.isfinite(f) else None


def acceptable(sr: SignedResult, result) -> bool:
    """Would a relying party that pinned the verifier's key and expects this challenge, AK and EK accept a result that
    the verifier did sign? Written here from the documented rules (docs/attestation-protocol.md, exit code 0), not
    with the code under test: issued_at and expires_at finite numbers, 0 < lifetime <= 24 h, not expired, and the
    challenge, AK name and EK pseudonym as expected (names compared without case)."""
    if not isinstance(result, dict):
        return False
    issued, expires = _number(result.get("issued_at")), _number(result.get("expires_at"))
    if issued is None or expires is None or not 0 < expires - issued <= 24 * 3600 or time.time() > expires:
        return False
    if result.get("relying_party_challenge") != base64.b64encode(CHALLENGE).decode():
        return False
    subject = result.get("subject") if isinstance(result.get("subject"), dict) else {}
    want = dict(zip(sr.expect[4::2], sr.expect[5::2]))
    return (str(subject.get("ak_name", "")).lower() == want["--expect-ak-name"].lower()
            and str(subject.get("ek_pseudonym", "")).lower() == want["--expect-ek-pseudonym"].lower())


def verify_result(sr: SignedResult, data: bytes, args: list[str] | None = None) -> int:
    from tgos import cli
    sr.path.write_bytes(data)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        return cli.main(["verify-result", str(sr.path)] + (sr.expect if args is None else args))


def t_verify_result(live: LiveVerifier, sr: SignedResult, rng: random.Random) -> str:
    """The signed result as the attester passes it on: its bytes changed (45 %); a JSON value changed (25 %); a JSON value
    changed and the whole re-signed with the attacker's own key (15 %); or a JSON value changed and signed again with
    the verifier's own key (15 %, as if the verifier had signed another result: its lifetime and the expectations are
    then what decide). verify-result must answer 1 (invalid or not as expected) or 2 (unreadable), and 0 only for the
    genuine signed part, or for a result the verifier signed that `acceptable` accepts, and then always 0."""
    r, resigned = rng.random(), False
    if r < 0.45:
        data = mutate(rng, sr.text)
    else:
        changed = mutate_json(rng, sr.signed)
        if r >= 0.7 and isinstance(changed, dict) and isinstance(changed.get("result"), dict):
            try:
                changed = _resign(live, changed) if r < 0.85 else sign_genuine(live, changed)
            except ValueError:                      # not canonical JSON (a NaN, an unpaired surrogate): unsignable
                return "unsignable"
            resigned = r >= 0.85 and changed.get("verifier_public_key") == sr.key
        try:
            data = json.dumps(changed, allow_nan=False).encode()
        except ValueError:
            return "unsendable"
    code = verify_result(sr, data)
    if code not in (0, 1, 2):
        raise AssertionError(f"contract: verify-result exited {code} with the verifier's key pinned")
    if resigned:
        ok = acceptable(sr, changed["result"])
        if (code == 0) != ok:
            raise AssertionError(f"contract: verify-result exited {code} for a result the verifier signed that "
                                 f"{'meets' if ok else 'does not meet'} the documented rules")
        return f"signed again, exit {code}"
    if code == 0:
        check_accepted_result(live, sr, data)
    return f"exit {code}"


def check_accepted_result(live: LiveVerifier, sr: SignedResult, data: bytes) -> None:
    """What verify-result accepted reads the same to every JSON reader (no key twice, audit VER-3), and its signed part,
    signature and key are the genuine ones in their one spelling (review RV-3). Checked with code of its own."""
    twice: list[str] = []

    def pairs(items):
        keys = [k for k, _ in items]
        twice.extend(k for k in set(keys) if keys.count(k) > 1)
        return dict(items)

    got = json.loads(data, object_pairs_hook=pairs)
    if twice:
        raise AssertionError(f"contract: verify-result accepted a result with a key twice: {twice[:3]}")
    if (live.service.canonical(got["result"]) != sr.signed_part or got["verifier_public_key"] != sr.key
            or got["signature"] != sr.signed["signature"]):
        raise AssertionError("contract: verify-result accepted a result whose signed part, signature or key changed")


def t_runtime(live: LiveVerifier, rng: random.Random) -> str:
    """The attester's runtime report with 1 or 2 values of any JSON type: the real Verifier still signs a result."""
    rt = mutate_json(rng, live.runtime)
    try:
        sid, body = live.honest_evidence(runtime=rt)
    except (ValueError, TypeError, OverflowError):
        return "unsendable"
    try:
        res = live.v.appraise(sid, body)
    except live.service.VerifierError:
        return "refused"
    return res["result"]["verdicts"]["eac_linux_v2_platform_requirements"]["state"]
