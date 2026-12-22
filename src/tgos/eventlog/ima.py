"""Linux IMA measurement list (binary_runtime_measurements): parser, PCR 10 replay and the boot_aggregate seal.

Why it matters (review eventlog-1/policy-2): replaying the TCG event log proves WHICH digests were extended into
PCRs 0-9, not WHEN. Root can extend those PCRs after boot and append matching events (e.g. a protected-looking
kernel_cmdline on a boot whose PCR 8 is genuinely empty). IMA's first measurement, boot_aggregate, is the hash of
PCR 0..9 that the kernel reads when IMA initialises - before any user space runs - and it is the first value
extended into PCR 10 after a TPM reset. Once PCR 10 is bound to the TPM (quote or local PCR read) by replaying this
list, boot_aggregate fixes PCRs 0-9 as they were when the kernel started: an event log whose replayed PCR 0-9 differ
from it contains post-boot extensions, or is not this boot's log.

Format (security/integrity/ima/ima_fs.c ima_measurements_show; little-endian, as on x86 / ima_canonical_fmt):
    u32 pcr | u8[20] template digest (SHA-1 bank only) | u32 name length | template name |
    u32 template data length | template data          (the length is absent for the legacy "ima" template)
Template data of every template except the legacy "ima" one is a sequence of fields, each a u32 length followed by
that many bytes. The kernel hashes exactly these bytes, lengths included, once per TPM bank
(ima_calc_field_array_hash_tfm), so the value extended into the SHA-256 bank is SHA-256(template data). Legacy "ima"
("d|n"): d is 20 raw bytes and n is u32 strlen + name; the hash input is d || name zero-padded to
IMA_EVENT_NAME_LEN_MAX + 1 = 256 bytes. Violations (ToMToU, open-writers) are logged with an all-zero template digest
and extend every bank with all-ones (ima_add_template_entry). boot_aggregate (ima_calc_boot_aggregate) uses the TPM
bank of the IMA hash algorithm (SHA-256 by default) and covers PCR 0..9 - but only PCR 0..7 in the SHA-1 bank, which
therefore cannot seal the boot loader's PCR 8/9.

Checked on the genuine lab vectors (tests/vectors/fc45-generic, fc45-uki): replaying every entry reproduces the
quoted SHA-256 PCR 10 and the SHA-1 PCR 10 read with tpm2_pcrread, every logged SHA-1 template digest equals
SHA-1(template data), and boot_aggregate equals SHA-256 of the replayed event log's PCR 0..9.
Limits: the seal covers PCRs 0-9 only (shim's PCR 14 MOK measurements rely on the event-log grammar), and it fixes
the state at IMA initialisation, i.e. measurements made before any user space runs are part of the sealed boot.
"""
from __future__ import annotations

import hashlib
import hmac
import struct
from dataclasses import dataclass, field, fields

from . import tcg

MEASUREMENTS = "/sys/kernel/security/ima/binary_runtime_measurements"
IMA_PCR = 10                         # CONFIG_IMA_MEASURE_PCR_IDX (Fedora/TGOS kernels)
SEALED_PCRS = range(10)              # PCRs covered by a non-SHA-1 boot_aggregate
BOOT_AGGREGATE = "boot_aggregate"
LEGACY_TEMPLATE = "ima"
EVENT_NAME_LEN_MAX = 255             # IMA_EVENT_NAME_LEN_MAX
TEMPLATE_DIGEST_LEN = 20             # binary_runtime_measurements carries the SHA-1 template digest
MAX_TEMPLATE_NAME = 1024
SEAL_ALGORITHMS = ("sha256", "sha384", "sha512")

# Field layout of the kernel's built-in templates (ima_template.c builtin_templates). A custom template
# (ima_template_fmt=) is logged under its format string, e.g. "d-ng|n-ng|sig".
TEMPLATE_FIELDS = {
    "ima-ng": ("d-ng", "n-ng"),
    "ima-ngv2": ("d-ngv2", "n-ng"),
    "ima-sig": ("d-ng", "n-ng", "sig"),
    "ima-sigv2": ("d-ngv2", "n-ng", "sig"),
    "ima-buf": ("d-ng", "n-ng", "buf"),
    "ima-modsig": ("d-ng", "n-ng", "sig", "d-modsig", "modsig"),
    "evm-sig": ("d-ng", "n-ng", "evmsig", "xattrnames", "xattrlengths", "xattrvalues", "iuid", "igid", "imode"),
}
KNOWN_FIELDS = {"d", "n", "d-ng", "d-ngv2", "n-ng", "sig", "buf", "d-modsig", "modsig", "evmsig", "xattrnames",
                "xattrlengths", "xattrvalues", "iuid", "igid", "imode"}

# Seal states (EvalContext.boot_seal)
SEAL_OK = "ok"                        # boot_aggregate is TPM-bound and equals H(replayed PCR 0..9)
SEAL_MISMATCH = "mismatch"            # TPM-bound boot_aggregate differs: post-boot PCR 0-9 extension / substituted log
SEAL_MISSING = "missing"              # IMA evidence offered, but no TPM-bound SHA-2 boot_aggregate could be established
SEAL_NO_EVIDENCE = "no-ima-evidence"  # no IMA measurement list at all


class ImaLogError(ValueError):
    """Malformed IMA measurement list. Callers must treat it as 'no usable IMA evidence', never as a pass."""


def template_fields(template: str) -> tuple[str, ...] | None:
    """Field ids of a template name (or custom format string); None if unknown."""
    if template in TEMPLATE_FIELDS:
        return TEMPLATE_FIELDS[template]
    if template == LEGACY_TEMPLATE:
        return ("d", "n")
    ids = tuple(template.split("|"))
    return ids if "|" in template and all(i in KNOWN_FIELDS for i in ids) else None


@dataclass(slots=True)
class ImaEntry:
    """One measurement. A verifier holds up to 300,000 of them per appraisal, so an entry keeps only what cannot be derived
    (round 4b: slots, one shared template name, no copies of the fields that hash_input already holds; 693 -> 333 bytes per
    genuine entry, evidence/fixes/round4b/bootpath/ima_mem.txt)."""
    index: int                       # 0-based position in the measurement list
    pcr: int
    template_digest: bytes           # logged SHA-1 template digest (all zero for a violation)
    template: str                    # template name, or the format string of a custom template
    hash_input: bytes                # the exact bytes the kernel hashed for every PCR bank
    legacy: tuple[bytes, bytes] | None = None     # legacy "ima" template only: (d, name), which hash_input zero-pads

    @property
    def fields(self) -> list[bytes]:
        """Template fields (legacy "ima": [d, name]), split out of hash_input on demand; parse() checked that they are."""
        return list(self.legacy) if self.legacy is not None else _split_fields(self.hash_input, self.index)

    @property
    def violation(self) -> bool:
        return self.template_digest == bytes(TEMPLATE_DIGEST_LEN)

    def extend_value(self, bank: str) -> bytes:
        """The digest IMA extended into PCR `self.pcr` of the TPM bank `bank` for this entry."""
        if self.violation:
            return b"\xff" * hashlib.new(bank).digest_size
        return hashlib.new(bank, self.hash_input).digest()

    @property
    def name(self) -> str:
        """Event name (n / n-ng field) without its terminating NUL."""
        fields = self.fields
        if len(fields) < 2:
            return ""
        raw = fields[1]
        if self.template != LEGACY_TEMPLATE and raw.endswith(b"\x00"):
            raw = raw[:-1]
        return raw.decode("utf-8", errors="replace")

    def event_digest(self) -> tuple[str, bytes]:
        """(hash algorithm, digest) of the d / d-ng / d-ngv2 field."""
        ids, fields = template_fields(self.template), self.fields
        if not ids or not fields:
            raise ImaLogError(f"entry {self.index}: unknown template {self.template!r}")
        if ids[0] == "d":
            return "sha1", fields[0]
        if ids[0] not in ("d-ng", "d-ngv2"):
            raise ImaLogError(f"entry {self.index}: first field of {self.template!r} is not a digest")
        prefix, sep, digest = fields[0].partition(b"\x00")
        if not sep or not prefix.endswith(b":"):
            raise ImaLogError(f"entry {self.index}: malformed {ids[0]} field")
        algo = prefix[:-1].split(b":")[-1].decode("ascii", errors="replace").replace("-", "_")
        return algo, digest


@dataclass
class ImaLog:
    entries: list[ImaEntry] = field(default_factory=list)

    def replay_prefixes(self, bank: str = "sha256", pcr: int = IMA_PCR) -> list[bytes]:
        """values[k] = PCR `pcr` of bank `bank` after the first k entries; values[0] is the reset value (zero)."""
        value = bytes(hashlib.new(bank).digest_size)
        out = [value]
        for e in self.entries:
            if e.pcr == pcr:
                value = hashlib.new(bank, value + e.extend_value(bank)).digest()
            out.append(value)
        return out

    def bound_prefix(self, pcr_value: bytes, bank: str = "sha256", pcr: int = IMA_PCR) -> int | None:
        """Length of the shortest prefix whose replay equals `pcr_value` (the TPM's PCR), or None.

        The list is read after the PCR (or quote), so it may hold entries extended later; those are not bound."""
        for k, value in enumerate(self.replay_prefixes(bank, pcr)):
            if hmac.compare_digest(value, pcr_value):
                return k
        return None


def _u32(raw: bytes, pos: int, what: str) -> int:
    if pos + 4 > len(raw):
        raise ImaLogError(f"truncated {what} at offset {pos}")
    return struct.unpack_from("<I", raw, pos)[0]


def _take(raw: bytes, pos: int, size: int, what: str) -> bytes:
    if size < 0 or pos + size > len(raw):
        raise ImaLogError(f"{what} at offset {pos} exceeds the measurement list")
    return raw[pos:pos + size]


def _split_fields(data: bytes, index: int) -> list[bytes]:
    fields, pos = [], 0
    while pos < len(data):
        size = _u32(data, pos, f"entry {index} field length")
        fields.append(_take(data, pos + 4, size, f"entry {index} field"))
        pos += 4 + size
    return fields


def parse(raw: bytes, max_entries: int = 1_000_000) -> ImaLog:
    """Parse binary_runtime_measurements. Every malformed input raises ImaLogError."""
    raw = bytes(raw)
    log = ImaLog()
    names: dict[str, str] = {}       # one object per template name of THIS list (not sys.intern: the names are untrusted)
    pos = 0
    while pos < len(raw):
        idx = len(log.entries)
        if idx >= max_entries:
            raise ImaLogError("too many entries")
        pcr = _u32(raw, pos, "entry header")
        digest = _take(raw, pos + 4, TEMPLATE_DIGEST_LEN, "template digest")
        name_len = _u32(raw, pos + 24, "template name length")
        if not 0 < name_len <= MAX_TEMPLATE_NAME:
            raise ImaLogError(f"entry {idx}: implausible template name length {name_len}")
        try:
            template = _take(raw, pos + 28, name_len, "template name").decode("ascii")
        except UnicodeDecodeError as exc:
            raise ImaLogError(f"entry {idx}: template name is not ASCII") from exc
        template = names.setdefault(template, template)
        p = pos + 28 + name_len
        legacy = None
        if template == LEGACY_TEMPLATE:
            d = _take(raw, p, TEMPLATE_DIGEST_LEN, "legacy digest field")
            n_len = _u32(raw, p + TEMPLATE_DIGEST_LEN, "legacy name length")
            if n_len > EVENT_NAME_LEN_MAX:
                raise ImaLogError(f"entry {idx}: legacy event name longer than {EVENT_NAME_LEN_MAX} bytes")
            name = _take(raw, p + TEMPLATE_DIGEST_LEN + 4, n_len, "legacy event name")
            legacy, hash_input = (d, name), d + name.ljust(EVENT_NAME_LEN_MAX + 1, b"\x00")
            p += TEMPLATE_DIGEST_LEN + 4 + n_len
        else:
            data_len = _u32(raw, p, "template data length")
            hash_input = _take(raw, p + 4, data_len, "template data")
            fields = _split_fields(hash_input, idx)          # validated here, not kept
            ids = template_fields(template)
            if ids is not None and len(ids) != len(fields):
                raise ImaLogError(f"entry {idx}: template {template!r} needs {len(ids)} fields, found {len(fields)}")
            p += 4 + data_len
        entry = ImaEntry(idx, pcr, digest, template, hash_input, legacy)
        # Self-check of the reconstruction: for every non-violation entry the kernel logged SHA-1(hash_input).
        if not entry.violation and hashlib.sha1(hash_input, usedforsecurity=False).digest() != digest:
            raise ImaLogError(f"entry {idx}: template digest does not match the template data")
        log.entries.append(entry)
        pos = p
    return log


@dataclass
class BootSeal:
    state: str                       # SEAL_OK | SEAL_MISMATCH | SEAL_MISSING | SEAL_NO_EVIDENCE
    detail: str
    algorithm: str = ""
    boot_aggregate: str = ""         # hex digest IMA recorded when the kernel started
    replayed_pcr0_9: str = ""        # hex H(replayed PCR 0..9) of the TCG event log
    ima_entries_bound: int | None = None   # leading IMA entries proven by the TPM's PCR 10
    tpm_pcr0_9: str = ""             # D-107: hex H(the TPM's own PCR 0..9), set when the seal is compared with those
    # K-12 (D-133): the entries PCR 10 binds (boot_aggregate first), only in an `ok` seal; never in to_dict()
    entries: list = field(default_factory=list, repr=False, compare=False)

    def to_dict(self) -> dict:
        return {f.name: getattr(self, f.name) for f in fields(self) if f.name != "entries"}


def check_boot_aggregate(log: ImaLog, bound_entries: int | None, event_log: tcg.EventLog | None,
                         tpm_pcrs: dict[int, bytes] | None = None) -> BootSeal:
    """Compare the TPM-bound boot_aggregate with the replayed TCG event log.

    `bound_entries`: how many leading entries of `log` the TPM's PCR 10 proves (None: PCR 10 not bound).
    `tpm_pcrs`: the TPM's own SHA-256 PCR 0-9 (read locally, or bound by a verified quote). Given only when the log does
    not replay all of them (D-107): the seal then compares boot_aggregate with the TPM's values, which proves that PCR
    0-9 were not extended after the kernel started, whatever the firmware left out of its log."""
    def missing(why: str) -> BootSeal:
        return BootSeal(SEAL_MISSING, why, ima_entries_bound=bound_entries)

    if bound_entries is None:
        return missing("No prefix of the IMA measurement list reproduces the TPM's PCR 10, so its boot_aggregate "
                       "is not TPM-bound.")
    if bound_entries < 1 or not log.entries:
        return missing("The TPM's PCR 10 holds no IMA measurement (IMA did not extend the TPM at kernel start, e.g. "
                       "TPM-bypass mode), so there is no boot_aggregate seal.")
    first = log.entries[0]
    if first.pcr != IMA_PCR or first.violation or first.name != BOOT_AGGREGATE:
        return missing(f"The first IMA measurement is {first.name!r} in PCR {first.pcr}, not the kernel's "
                       "boot_aggregate.")
    try:
        algo, digest = first.event_digest()
    except ImaLogError as exc:
        return missing(f"boot_aggregate unreadable: {exc}")
    if algo not in SEAL_ALGORITHMS:
        return missing(f"boot_aggregate uses {algo}" + (", which the kernel computes over PCR 0-7 only (not the boot "
                                                         "loader's PCR 8/9)" if algo == "sha1" else
                                                         ", which this verifier does not support") +
                       "; a SHA-256 boot_aggregate over PCR 0-9 is required.")
    if len(digest) != hashlib.new(algo).digest_size:
        return missing(f"boot_aggregate digest has {len(digest)} bytes, not a {algo} digest.")
    if digest == bytes(len(digest)):
        return missing("boot_aggregate is all zeros: IMA had no usable TPM PCR bank when the kernel started.")
    if tpm_pcrs is not None:
        if algo != "sha256" or any(not isinstance(tpm_pcrs.get(p), bytes) or len(tpm_pcrs[p]) != 32
                                   for p in SEALED_PCRS):
            return missing(f"The event log does not replay every PCR, and the TPM's own PCR 0-9 are not all known in "
                           f"the {algo} bank of the boot_aggregate, so the seal cannot be checked.")
        expected = hashlib.sha256(b"".join(tpm_pcrs[p] for p in SEALED_PCRS)).digest()
        replayed = ""
        if event_log is not None:
            try:
                rep = event_log.replay(algo)
                replayed = hashlib.sha256(b"".join(rep[p] for p in SEALED_PCRS)).hexdigest()
            except tcg.EventLogError:
                pass
        seal = BootSeal(SEAL_OK, "", algo, digest.hex(), replayed, bound_entries, tpm_pcr0_9=expected.hex())
        if hmac.compare_digest(expected, digest):
            seal.entries = log.entries[:bound_entries]
            seal.detail = ("IMA boot_aggregate (PCR 0-9 when the kernel started, bound to the TPM through PCR 10) "
                           "equals the TPM's own PCR 0-9: no PCR 0-9 extension after the kernel started. The event "
                           "log does not replay all of them (see MB-1).")
        else:
            seal.state = SEAL_MISMATCH
            seal.detail = ("IMA boot_aggregate (PCR 0-9 when the kernel started) differs from the TPM's own PCR 0-9: "
                           "PCRs 0-9 were extended after the kernel started (post-boot PCR extension).")
        return seal
    if event_log is None:
        return missing("No usable TCG event log to compare the boot_aggregate with.")
    try:
        replay = event_log.replay(algo)
    except tcg.EventLogError as exc:
        return missing(f"The event log cannot be replayed in the {algo} bank of the boot_aggregate: {exc}")
    expected = hashlib.new(algo, b"".join(replay[p] for p in SEALED_PCRS)).digest()
    seal = BootSeal(SEAL_OK, "", algo, digest.hex(), expected.hex(), bound_entries)
    if hmac.compare_digest(expected, digest):
        seal.entries = log.entries[:bound_entries]
        seal.detail = ("IMA boot_aggregate (PCR 0-9 when the kernel started, bound to the TPM through PCR 10) equals "
                       "the event log's replayed PCR 0-9: no PCR 0-9 extension after the kernel started.")
    else:
        seal.state = SEAL_MISMATCH
        seal.detail = ("IMA boot_aggregate (PCR 0-9 when the kernel started) differs from the event log's replayed "
                       "PCR 0-9: PCRs 0-9 were extended after the kernel started (post-boot PCR extension) or the "
                       "event log is not this boot's.")
    return seal
