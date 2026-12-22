"""systemd's userspace measurement log, reduced to PCR 11 (D-115, K-11, E-240).

systemd-pcrextend and systemd-pcrphase write a record for every value they extend into a PCR to
/run/log/systemd/tpm2-measure.log (systemd src/shared/tpm2-util.c, tpm2_userspace_log()). The file is RFC 7464 JSON
text sequences: each record is 0x1E, one JSON object and a newline. A record holds "pcr" (or "nv_index" for an NvPCR),
"digests" ([{"hashAlg": "sha256", "digest": hex}, ...]), "content_type": "systemd" and "content" with "string" (the word
that was measured), "bootId", "timestamp" and "eventType". systemd sets the file's sticky bit while it extends and logs,
and clears it when the record is written: a log found with the bit set lost a record (tpm2_userspace_log_dirty()).

PCR 11 holds the boot phases (enter-initrd, leave-initrd, sysinit, ready, ...) and, on a TGOS initrd with D-115's module,
the word that names the deployment it mounted. For a plain word, systemd extends SHA-256(word) (no HMAC: that is used
only for secrets, which go to PCR 15). PCR 15's records carry the machine ID and file system UUIDs, and the NvPCR records
a user's record, so only PCR 11's records are kept, and of each only its SHA-256 digest and its word: never the boot ID
or the time stamp. That reduced form is what the agent sends (Evidence.pcr11_log) and what `tgos status` reads.
"""
from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass
from pathlib import Path

LOG_PATH = Path("/run/log/systemd/tpm2-measure.log")
PCR = 11
MAX_LOG_BYTES = 1024 * 1024     # a boot writes a few kilobytes; more is not read at all
MAX_RECORDS = 64                # PCR 11 records kept: an unchanged boot has five (K-11 allows no more)
MAX_WORD = 512                  # characters of one word kept; a longer word is replaced by None (its digest stays)
ERRORS = ("missing", "unreadable", "too-large")
_HEX64 = re.compile(r"[0-9a-f]{64}")
RS = b"\x1e"


@dataclass(frozen=True)
class Pcr11Record:
    sha256: str | None           # lower-case hex of the SHA-256 value that was extended; None if the record has none
    string: str | None           # the measured word; None if the record has none or it is longer than MAX_WORD


@dataclass
class Pcr11Log:
    records: tuple[Pcr11Record, ...] = ()
    incomplete: bool = False     # the sticky bit was set: a writer extended a PCR and did not log it
    truncated: bool = False      # more than MAX_RECORDS PCR 11 records; the first MAX_RECORDS are kept
    unreadable_records: int = 0  # sequence elements that are not a JSON object (any PCR)
    error: str | None = None     # one of ERRORS: why there are no records

    def to_dict(self) -> dict:
        return {"records": [{"sha256": r.sha256, "string": r.string} for r in self.records],
                "incomplete": self.incomplete, "truncated": self.truncated,
                "unreadable_records": self.unreadable_records, "error": self.error}

    @classmethod
    def from_dict(cls, d) -> "Pcr11Log":
        """Type- and bound-check the form to_dict() writes (an attester sent it). ValueError names what is wrong, so the
        verifier refuses the evidence before it uses up the session."""
        if not isinstance(d, dict):
            raise ValueError("must be an object")
        records = d.get("records")
        if not isinstance(records, list):
            raise ValueError("'records' must be a list")
        if len(records) > MAX_RECORDS:
            raise ValueError(f"more than {MAX_RECORDS} records")
        out = []
        for i, r in enumerate(records):
            if not isinstance(r, dict) or set(r) - {"sha256", "string"}:
                raise ValueError(f"record {i} is not an object with 'sha256' and 'string'")
            digest, word = r.get("sha256"), r.get("string")
            if digest is not None and not (isinstance(digest, str) and _HEX64.fullmatch(digest)):
                raise ValueError(f"record {i}: 'sha256' is not 64 lower-case hex digits")
            if word is not None and not (isinstance(word, str) and 0 < len(word) <= MAX_WORD):
                raise ValueError(f"record {i}: 'string' is not a word of 1 to {MAX_WORD} characters")
            out.append(Pcr11Record(digest, word))
        flags = {}
        for key in ("incomplete", "truncated"):
            v = d.get(key, False)
            if not isinstance(v, bool):
                raise ValueError(f"{key!r} must be true or false")
            flags[key] = v
        n = d.get("unreadable_records", 0)
        if not isinstance(n, int) or isinstance(n, bool) or not 0 <= n <= MAX_LOG_BYTES:
            raise ValueError("'unreadable_records' must be a small non-negative integer")
        error = d.get("error")
        if error is not None and error not in ERRORS:
            raise ValueError(f"'error' must be one of {', '.join(ERRORS)}")
        if error is not None and out:
            raise ValueError("a log with an error has no records")
        return cls(tuple(out), flags["incomplete"], flags["truncated"], n, error)


def _strict_object(chunk: bytes):
    from ..evidence import strict_json_loads
    try:
        doc = strict_json_loads(chunk.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    return doc if isinstance(doc, dict) else None


def parse(raw: bytes, *, incomplete: bool = False) -> Pcr11Log:
    """PCR 11's records of a userspace log, in file order, as Pcr11Log."""
    out: list[Pcr11Record] = []
    bad, truncated = 0, False
    chunks = raw.split(RS)
    if chunks[0].strip():            # bytes before the first record separator
        bad += 1
    for chunk in chunks[1:]:
        doc = _strict_object(chunk.strip(b"\n\r\t "))
        if doc is None:
            bad += 1
            continue
        pcr = doc.get("pcr")
        if type(pcr) is not int or pcr != PCR:          # other PCRs, NvPCRs (no "pcr"), and true/false are not PCR 11
            continue
        if len(out) == MAX_RECORDS:
            truncated = True
            continue
        digest = None
        for d in doc.get("digests") if isinstance(doc.get("digests"), list) else ():
            if isinstance(d, dict) and d.get("hashAlg") == "sha256" and isinstance(d.get("digest"), str):
                value = d["digest"].lower()
                digest = value if _HEX64.fullmatch(value) else None
                break
        content = doc.get("content") if isinstance(doc.get("content"), dict) else {}
        word = content.get("string")
        word = word if isinstance(word, str) and 0 < len(word) <= MAX_WORD else None
        out.append(Pcr11Record(digest, word))
    return Pcr11Log(tuple(out), incomplete=incomplete, truncated=truncated, unreadable_records=bad)


def read(path: str | Path | None = None) -> Pcr11Log:
    """The log at `path` (default LOG_PATH; root only: systemd creates it 0600). Read AFTER the PCRs or the quote: the log
    only grows, so it then holds every record the PCR value covers, and K-11 binds the shortest prefix that reproduces
    it. Never follows a symbolic link and never blocks on a FIFO."""
    path = LOG_PATH if path is None else path
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
    except FileNotFoundError:
        return Pcr11Log(error="missing")
    except OSError:
        return Pcr11Log(error="unreadable")
    try:
        st = os.fstat(fd)
        if not stat.S_ISREG(st.st_mode):
            return Pcr11Log(error="unreadable")
        if st.st_size > MAX_LOG_BYTES:
            return Pcr11Log(error="too-large")
        chunks, size = [], 0
        while True:
            chunk = os.read(fd, 65536)
            if not chunk:
                break
            size += len(chunk)
            if size > MAX_LOG_BYTES:
                return Pcr11Log(error="too-large")
            chunks.append(chunk)
    except OSError:
        return Pcr11Log(error="unreadable")
    finally:
        os.close(fd)
    return parse(b"".join(chunks), incomplete=bool(st.st_mode & stat.S_ISVTX))

