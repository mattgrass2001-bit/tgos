#!/usr/bin/env python3
"""Check a folder that tools/evidence-files.py wrote, with tpm2-tools and OpenSSL, and with no code of TGOS (E-473, D-218).

    python3 -I tools/check-evidence-files.py FOLDER --nonce HEX [--ek-roots PEM [--ek-intermediates PEM]]
    python3 -I tools/check-evidence-files.py FOLDER --nonce-unknown          (stored evidence: freshness is not checked)

It stands apart from TGOS's verifier on purpose: it imports nothing from `src/tgos`, and the TPM structures are read by
tpm2-tools (`tpm2_checkquote`, `tpm2_eventlog`, `tpm2_print`), the certificate by OpenSSL. What it computes itself is
small and written out here: a key's name and qualified name (TPM 2.0 Part 1, 16 and 26), the replay of IMA's list and of
systemd's PCR 11 records.

Each line says PASS, FAIL, SKIP or NOTE. Exit code: 0 every check passed; 1 a check failed; 2 it could not run (a program
or a file is missing); 3 nothing failed, but the freshness was not checked (--nonce-unknown).

Every check shows that the files agree with each other. None shows that a TPM made the quote: a software key that signs a
quote of its own making, under the name of a real EK, passes them all. Only a credential activation and a key proof in the
verifier's own session tie the attestation key to the EK's TPM (protocol §4; the activation alone does not on a TPM with CVE-2026-6726), and only the EK certificate's chain to roots you trust ties
the EK to a TPM maker. Also not checked: the data of firmware events whose digest covers something else (a loaded image, or
data TGOS's agent withholds, D-181), PCRs 12, 13 and 15, which boot files, kernels and settings a policy accepts, and
attester.json, which the TPM does not bind. The data of the events whose digest covers it (separators, actions, Secure Boot
variables and keys, GRUB's commands) is checked (E-474).

The folder is read once, file by file, without following links; the programs then run on copies in a new private folder,
so that no file of the folder can stand in for an argument (tpm2-tools read `-q`'s value as a file first when one of that
name exists). The signed quote's PCR selection is read here, because tpm2_checkquote before tpm2-tools 5.7 takes the PCR
numbers from quote.pcrs and not from the quote (CVE-2024-29039).
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import json
import os
import re
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

BOUND_PCRS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 14)     # the firmware log must explain these
IMA_PCR, PCR11 = 10, 11
TPM_RH_ENDORSEMENT = 0x4000000B
NAME_ALGS = {0x000B: "sha256", 0x000C: "sha384", 0x000D: "sha512"}
AK_NEEDS = {"fixedtpm", "fixedparent", "sensitivedataorigin", "restricted", "sign"}
REQUIRED = ("ak.pub", "ek.pub", "quote.msg", "quote.sig", "quote.pcrs", "eventlog.bin")
UNLISTED = ("SHA256SUMS", "README.txt")          # the two files that SHA256SUMS does not list
UEFI_DIR = "uefi"
TOOLS = ("tpm2_checkquote", "tpm2_eventlog", "tpm2_print", "openssl")
TIMEOUT = 120
MAX_FILE = 64 * 1024 * 1024
MAX_IMA = 256 * 1024 * 1024
TPM_GENERATED, TPM_ST_ATTEST_QUOTE, TPM_ALG_SHA256 = 0xFF544347, 0x8018, 0x000B
QUOTED = tuple(range(16))
SELECTION = [(TPM_ALG_SHA256, b"\xff\xff\x00")]   # the one selection TGOS's agent quotes: the sha256 bank, PCRs 0-15


class Report:
    def __init__(self):
        self.failed = False

    def line(self, word: str, what: str, detail: str) -> None:
        self.failed |= word == "FAIL"
        print(f"{word:4} {what}: {detail}")


def run(argv: list[str], work: Path) -> subprocess.CompletedProcess:
    """A program, in the private folder that holds only the copies this tool wrote."""
    return subprocess.run(argv, cwd=work, capture_output=True, text=True, timeout=TIMEOUT)


def read_folder(folder: Path) -> tuple[dict[str, bytes], list[str]]:
    """Every file of the folder and of its uefi/, by name. A link, a FIFO, a device, another folder or a file larger than this
    tool reads is not read, and is named in the second list."""
    files, refused = {}, []

    def read(rel: str, entry: os.DirEntry) -> None:
        limit = MAX_IMA if rel == "ima.bin" else MAX_FILE
        if entry.is_symlink():
            refused.append(f"{rel} (a link)")
            return
        try:
            fd = os.open(entry.path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        except OSError as exc:
            refused.append(f"{rel} ({exc.strerror})")
            return
        with os.fdopen(fd, "rb") as f:
            st = os.fstat(f.fileno())
            if not stat.S_ISREG(st.st_mode):
                refused.append(f"{rel} (not a plain file)")
                return
            if st.st_size > limit:
                refused.append(f"{rel} (larger than {limit} bytes)")
                return
            data = f.read(limit + 1)
        if len(data) > limit:
            refused.append(f"{rel} (larger than {limit} bytes)")
            return
        files[rel] = data

    with os.scandir(folder) as top:
        for entry in sorted(top, key=lambda e: e.name):
            if entry.name == UEFI_DIR and entry.is_dir(follow_symlinks=False):
                with os.scandir(entry.path) as sub:
                    for e in sorted(sub, key=lambda e: e.name):
                        read(f"{UEFI_DIR}/{e.name}", e)
            else:
                read(entry.name, entry)
    return files, refused


def quote_info(msg: bytes) -> dict:
    """The fields of a TPMS_ATTEST (TPM 2.0 Part 2, 10.12) that this tool compares: magic, type, qualifiedSigner, extraData,
    the PCR selection and the PCR digest of a quote. Every byte must belong to one of its fields."""
    pos = 0

    def take(n: int) -> bytes:
        nonlocal pos
        if pos + n > len(msg):
            raise ValueError("quote.msg ends inside the quote")
        pos += n
        return msg[pos - n:pos]

    def sized() -> bytes:
        return take(struct.unpack(">H", take(2))[0])

    magic, kind = struct.unpack(">IH", take(6))
    signer, extra = sized(), sized()
    take(17 + 8)                                    # clockInfo, firmwareVersion
    count = struct.unpack(">I", take(4))[0]
    if count > 16:
        raise ValueError(f"quote.msg selects {count} banks")
    selection = []
    for _ in range(count):
        alg = struct.unpack(">H", take(2))[0]
        selection.append((alg, take(take(1)[0])))
    digest = sized()
    if pos != len(msg):
        raise ValueError(f"quote.msg has {len(msg) - pos} bytes after the quote")
    return {"magic": magic, "type": kind, "signer": signer, "extra": extra, "selection": selection, "digest": digest}


def selection_text(selection: list[tuple[int, bytes]]) -> str:
    out = []
    for alg, bits in selection:
        pcrs = [8 * i + b for i, byte in enumerate(bits) for b in range(8) if byte >> b & 1]
        out.append(f"{NAME_ALGS.get(alg, f'0x{alg:04x}')}:{','.join(map(str, pcrs)) or 'none'}")
    return " + ".join(out) or "nothing"


def name(public: bytes) -> bytes:
    """Name of an object from its TPM2B_PUBLIC: nameAlg || H_nameAlg(TPMT_PUBLIC)."""
    if len(public) < 6 or struct.unpack(">H", public[:2])[0] != len(public) - 2:
        raise ValueError("not a TPM2B_PUBLIC")
    alg = struct.unpack(">H", public[4:6])[0]
    if alg not in NAME_ALGS:
        raise ValueError(f"name algorithm 0x{alg:04x} is not one of {', '.join(NAME_ALGS.values())}")
    return public[4:6] + hashlib.new(NAME_ALGS[alg], public[2:]).digest()


def qualified_name(parent_qn: bytes, child_public: bytes) -> bytes:
    n = name(child_public)
    alg = NAME_ALGS[struct.unpack(">H", n[:2])[0]]
    return n[:2] + hashlib.new(alg, parent_qn + n).digest()


def yaml_value(text: str, key: str) -> str | None:
    m = re.search(rf"^{re.escape(key)}:[ \t]*([0-9A-Fa-f]*)[ \t]*$", text, re.M)
    return m.group(1).lower() if m else None


def sha256_pcrs(text: str) -> dict[int, bytes]:
    """The sha256 values of the last `pcrs:` block that tpm2_checkquote or tpm2_eventlog printed."""
    block = text.rsplit("\npcrs:\n", 1)
    if len(block) != 2 and not text.startswith("pcrs:\n"):
        return {}
    body = block[-1]
    m = re.search(r"^  sha256:\n((?:    .*\n?)*)", body, re.M)
    if not m:
        return {}
    return {int(p): bytes.fromhex(v) for p, v in re.findall(r"^\s+(\d+)\s*:\s*0x([0-9A-Fa-f]+)\s*$", m.group(1), re.M)}


def ima_entries(raw: bytes) -> list[tuple[int, bytes, str, bytes]]:
    """(pcr, SHA-1 template digest, template name, template data) of each entry of binary_runtime_measurements."""
    out, pos = [], 0
    while pos < len(raw):
        if pos + 28 > len(raw):
            raise ValueError(f"entry {len(out)}: header truncated")
        pcr, digest, nlen = struct.unpack_from("<I", raw, pos)[0], raw[pos + 4:pos + 24], struct.unpack_from("<I", raw, pos + 24)[0]
        if not 0 < nlen <= 255 or pos + 28 + nlen + 4 > len(raw):
            raise ValueError(f"entry {len(out)}: template name length {nlen}")
        template = raw[pos + 28:pos + 28 + nlen].decode("ascii", "replace")
        if template == "ima":
            raise ValueError(f"entry {len(out)}: the legacy template 'ima' is not read here")
        p = pos + 28 + nlen
        dlen = struct.unpack_from("<I", raw, p)[0]
        if p + 4 + dlen > len(raw):
            raise ValueError(f"entry {len(out)}: template data exceeds the list")
        data = raw[p + 4:p + 4 + dlen]
        if digest != bytes(20) and hashlib.sha1(data, usedforsecurity=False).digest() != digest:
            raise ValueError(f"entry {len(out)}: its SHA-1 template digest does not match its data")
        out.append((pcr, digest, template, data))
        pos = p + 4 + dlen
    return out


def fields(data: bytes) -> list[bytes]:
    out, pos = [], 0
    while pos + 4 <= len(data):
        n = struct.unpack_from("<I", data, pos)[0]
        out.append(data[pos + 4:pos + 4 + n])
        pos += 4 + n
    return out


EV_NO_ACTION, EV_SEPARATOR, EV_ACTION, EV_IPL, EV_EFI_ACTION = 0x3, 0x4, 0x5, 0xD, 0x80000007
VARIABLE_DATA = (0x80000001, 0x800000E0, 0x800000E3, 0x800000E4)   # driver config, authority, SPDM policy and authority
GRUB_PREFIXES = (b"grub_cmd: ", b"kernel_cmdline: ", b"module_cmdline: ", b"grub_kernel_cmdline ")
LOG_ALGS = {0x0004: "sha1", 0x000B: "sha256", 0x000C: "sha384", 0x000D: "sha512", 0x0012: "sm3_256"}
LOG_SIZES = {0x0004: 20, 0x000B: 32, 0x000C: 48, 0x000D: 64, 0x0012: 32}
SECURE_BOOT_NAMES = {"SecureBoot", "PK", "KEK", "db", "dbx", "dbt", "dbr", "SetupMode", "AuditMode", "DeployedMode"}


def firmware_events(raw: bytes) -> tuple[list[dict], dict[int, bytes]]:
    """The firmware's TCG log in its crypto-agile form (TCG PC Client PFP, 10.2), read here a second time beside
    tpm2_eventlog: each event after the Spec ID event with whether its data is what its digests cover (True, False, or None
    where the digest covers something that is not in the log: an image, a variable measured by its data only, withheld
    data), and the sha256 replay of PCRs 0-23. The types and rules are those of the TCG specification and GRUB."""
    def u32(at: int) -> int:
        if at + 4 > len(raw):
            raise ValueError(f"the log ends at byte {len(raw)}, inside an event")
        return struct.unpack_from("<I", raw, at)[0]

    if len(raw) < 32 or u32(4) != EV_NO_ACTION:
        raise ValueError("it does not start with a Spec ID event")
    spec = raw[32:32 + u32(28)]
    if not spec.startswith(b"Spec ID Event03\0") or len(spec) < 28:
        raise ValueError("it is not a crypto-agile log (no Spec ID Event03)")
    count = struct.unpack_from("<I", spec, 24)[0]
    if count > 8 or len(spec) < 28 + 4 * count:
        raise ValueError(f"its Spec ID event names {count} algorithms")
    sizes = dict(struct.unpack_from("<HH", spec, 28 + 4 * i) for i in range(count))
    for alg, size in sizes.items():
        # A size other than the algorithm's own would make this tool and tpm2_eventlog read other bytes as the data (RD-1).
        if LOG_SIZES.get(alg) != size:
            raise ValueError(f"its Spec ID event gives algorithm 0x{alg:04x} digests of {size} bytes")
    events, extends, locality, pos = [], [], 0, 32 + len(spec)
    while pos < len(raw):
        pcr, etype, n = u32(pos), u32(pos + 4), u32(pos + 8)
        p, digests = pos + 12, {}
        if not 0 < n <= len(sizes):
            raise ValueError(f"event {len(events)} carries {n} digests")
        for _ in range(n):
            if p + 2 > len(raw) or struct.unpack_from("<H", raw, p)[0] not in sizes:
                raise ValueError(f"event {len(events)} has a digest of an algorithm the Spec ID event does not name")
            alg = struct.unpack_from("<H", raw, p)[0]
            if LOG_ALGS[alg] in digests:
                raise ValueError(f"event {len(events)} has two {LOG_ALGS[alg]} digests")
            digests[LOG_ALGS[alg]] = raw[p + 2:p + 2 + sizes[alg]]
            p += 2 + sizes[alg]
        size = u32(p)
        if p + 4 + size > len(raw):
            raise ValueError(f"the data of event {len(events)} goes past the log's end")
        data, pos = raw[p + 4:p + 4 + size], p + 4 + size
        if etype == EV_NO_ACTION:
            if pcr == 0 and data.startswith(b"StartupLocality\0") and len(data) >= 17:
                locality = data[16]
            events.append({"pcr": pcr, "type": etype, "bound": None})
            continue
        if len(digests.get("sha256", b"")) != 32:
            raise ValueError(f"event {len(events)} has no sha256 digest")
        extends.append((pcr, digests["sha256"]))
        events.append({"pcr": pcr, "type": etype, "bound": event_data_fits(pcr, etype, data, digests)})
        # An event's type and PCR are not in its digest. A Secure Boot variable under a type whose digest does not cover its
        # data, or an event in GRUB's PCR 8 that is not GRUB's, would be read with nothing to check it against (RD-2).
        if events[-1]["bound"] is None and (variable_name(data) in SECURE_BOOT_NAMES or pcr == 8):
            events[-1]["bound"] = False
    replay = {p: b"\xff" * 32 if 17 <= p <= 22 else bytes(32) for p in range(24)}
    if locality:
        replay[0] = bytes(31) + bytes([locality])
    for pcr, digest in extends:
        if pcr in replay:
            replay[pcr] = hashlib.sha256(replay[pcr] + digest).digest()
    return events, replay


def variable_name(data: bytes) -> str | None:
    """The variable's name if the data is exactly one UEFI_VARIABLE_DATA (GUID, name length, data length, name, data)."""
    if len(data) < 32:
        return None
    name_len, data_len = struct.unpack_from("<QQ", data, 16)
    if 32 + 2 * name_len + data_len != len(data):
        return None
    return data[32:32 + 2 * name_len].decode("utf-16-le", "replace")


def event_data_fits(pcr: int, etype: int, data: bytes, digests: dict[str, bytes]) -> bool | None:
    def fits(payload: bytes) -> bool:
        return bool(digests) and all(hashlib.new(n, payload).digest() == d for n, d in digests.items()
                                     if n in hashlib.algorithms_available)
    if etype == EV_SEPARATOR or etype in VARIABLE_DATA:
        return fits(data)               # a separator's value; a UEFI_VARIABLE_DATA: GUID, name and contents (db, dbx, SecureBoot)
    if etype in (EV_ACTION, EV_EFI_ACTION):
        return fits(data) or fits(data.rstrip(b"\0"))
    if etype == EV_IPL and pcr == 8:    # GRUB's commands and the kernel's command line: the text after GRUB's prefix
        text = data.rstrip(b"\0")
        for prefix in GRUB_PREFIXES:
            if text.startswith(prefix):
                body = text[len(prefix):]
                return fits(body) or fits(body + b"\0")
        return True if fits(text) or fits(data) else None
    return None


def check_event_data(files: dict[str, bytes], replayed: dict[int, bytes] | None, r: Report) -> None:
    try:
        events, own = firmware_events(files["eventlog.bin"])
    except (ValueError, struct.error) as exc:
        r.line("FAIL", "firmware event data", f"this tool cannot read the log: {exc}")
        return
    if replayed is not None:
        differ = [p for p in BOUND_PCRS if not hmac.compare_digest(own[p], replayed.get(p, bytes(32)))]
        if differ:
            r.line("FAIL", "firmware log, two readers", f"tpm2_eventlog replays PCR {', '.join(map(str, differ))} otherwise "
                   "than this tool")
    wrong = [f"event {k} (PCR {e['pcr']}, type 0x{e['type']:x})" for k, e in enumerate(events) if e["bound"] is False]
    beyond = sorted({e["pcr"] for e in events if e["pcr"] >= 24})
    if wrong or beyond:
        r.line("FAIL", "firmware event data", "; ".join(
            ([f"its data is not what its digests cover, or no digest covers it: {', '.join(wrong[:5])}"] if wrong else [])
            + ([f"events for PCR {', '.join(map(str, beyond))}, which no TPM has"] if beyond else [])))
    else:
        # Only events in the PCRs that the quote binds count (RD-3).
        bound = sum(e["bound"] is True for e in events if e["pcr"] in BOUND_PCRS)
        r.line("PASS", "firmware event data", f"the data of {bound} events in PCRs {', '.join(map(str, BOUND_PCRS))} "
               "(separators, actions, Secure Boot variables and keys, GRUB's commands) is what their digests cover; withheld "
               "data and loaded images are not covered by them")
    unquoted = sorted({e["pcr"] for e in events if 16 <= e["pcr"] < 24})
    if unquoted:
        r.line("NOTE", "firmware log, unquoted PCRs", f"it has events for PCR {', '.join(map(str, unquoted))}, which the quote "
               "does not cover: nothing they say is shown")


def check_ima(files: dict[str, bytes], quoted: dict[int, bytes], r: Report) -> None:
    if "ima.bin" not in files:
        r.line("FAIL", "IMA list", "not sent, or not read: nothing explains the quoted PCR 10")
        return
    try:
        entries = ima_entries(files["ima.bin"])
    except ValueError as exc:
        r.line("FAIL", "IMA list", str(exc))
        return
    other = next(((k, pcr) for k, (pcr, *_rest) in enumerate(entries) if pcr != IMA_PCR), None)
    if other:
        r.line("FAIL", "IMA list", f"entry {other[0]} extends PCR {other[1]}; IMA's list here extends PCR {IMA_PCR} only")
        return
    value, bound = bytes(32), None
    if hmac.compare_digest(value, quoted.get(IMA_PCR, b"")):
        bound = 0
    for k, (pcr, digest, _template, data) in enumerate(entries, 1):
        if pcr == IMA_PCR:
            extend = b"\xff" * 32 if digest == bytes(20) else hashlib.sha256(data).digest()
            value = hashlib.sha256(value + extend).digest()
        if bound is None and hmac.compare_digest(value, quoted.get(IMA_PCR, b"")):
            bound = k
    if bound is None:
        r.line("FAIL", "IMA list", f"no first part of its {len(entries)} entries replays to the quoted PCR 10")
        return
    if bound == 0:
        r.line("FAIL", "IMA list", f"the quoted PCR 10 is zero: IMA had extended nothing when the TPM quoted, so none of its "
               f"{len(entries)} entries is bound")
        return
    r.line("PASS", "IMA list", f"its first {bound} of {len(entries)} entries replay to the quoted PCR 10"
           + (" (the rest came after the quote and is not bound)" if bound < len(entries) else ""))
    pcr, digest, _template, data = entries[0]
    f = fields(data)
    seal = hashlib.sha256(b"".join(quoted.get(p, b"") for p in range(10))).digest()
    if pcr == IMA_PCR and len(f) >= 2 and f[1].rstrip(b"\0") == b"boot_aggregate" and f[0] == b"sha256:\0" + seal:
        r.line("PASS", "boot_aggregate", "IMA's first entry is the SHA-256 of the quoted PCRs 0-9")
    else:
        r.line("FAIL", "boot_aggregate", "IMA's first entry is not a SHA-256 boot_aggregate of the quoted PCRs 0-9")


def check_pcr11(files: dict[str, bytes], quoted: dict[int, bytes], r: Report) -> None:
    if "pcr11.json" not in files:
        if hmac.compare_digest(quoted.get(PCR11, b""), bytes(32)):
            r.line("PASS", "PCR 11 records", "none sent, and the quoted PCR 11 was never extended")
        else:
            r.line("FAIL", "PCR 11 records", "not sent, or not read: nothing explains the quoted PCR 11")
        return
    try:
        log = json.loads(files["pcr11.json"].decode())
        records = log["records"]
        value, words = bytes(32), 0
        for rec in records:
            digest = bytes.fromhex(rec["sha256"])
            if len(digest) != 32:
                raise ValueError("a record's sha256 is not 32 bytes")
            if rec.get("string") is not None:
                if hashlib.sha256(rec["string"].encode()).digest() != digest:
                    raise ValueError(f"the record {rec['string'][:40]!r} does not hash to its sha256")
                words += 1
            value = hashlib.sha256(value + digest).digest()
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        r.line("FAIL", "PCR 11 records", f"unreadable: {exc}")
        return
    if hmac.compare_digest(value, quoted.get(PCR11, b"")):
        extra = [k for k in ("incomplete", "truncated") if log.get(k)]
        r.line("PASS", "PCR 11 records", f"{len(records)} records ({words} with their word) replay to the quoted PCR 11"
               + (f"; the log says {', '.join(extra)}" if extra else ""))
    else:
        r.line("FAIL", "PCR 11 records", f"{len(records)} records do not replay to the quoted PCR 11")


def pem_der(pem: bytes) -> bytes | None:
    m = re.fullmatch(rb"\s*-----BEGIN CERTIFICATE-----\s*([A-Za-z0-9+/=\s]+?)\s*-----END CERTIFICATE-----\s*", pem)
    try:
        return base64.b64decode(re.sub(rb"\s", b"", m.group(1)), validate=True) if m else None
    except ValueError:
        return None


def check_ek_certificate(files: dict[str, bytes], a, r: Report, ek_print: str, work: Path) -> None:
    der, pem = files.get("ek.der"), files.get("ek.pem")
    if der is None and pem is None:
        if a.ek_roots:
            r.line("FAIL", "EK certificate", "the attester sent none, so nothing ties ek.pub to the roots given")
        else:
            r.line("SKIP", "EK certificate", "the attester sent none")
        return
    if der is not None and pem is not None and pem_der(pem) != der:
        r.line("FAIL", "EK certificate", "ek.der and ek.pem are not the same certificate")
        return
    (work / "ek.der").write_bytes(der if der is not None else pem_der(pem) or b"")
    mod = run(["openssl", "x509", "-inform", "DER", "-in", "ek.der", "-noout", "-modulus"], work)
    rsa = re.search(r"^rsa:[ \t]*([0-9a-fA-F]+)$", ek_print, re.M)
    if mod.returncode != 0:
        r.line("FAIL", "EK certificate", "OpenSSL cannot read it: " + " ".join(mod.stderr.split())[:200])
        return
    if not rsa:
        r.line("FAIL", "EK certificate's key", "ek.pub is not an RSA key, the only kind this tool compares (TGOS's agent makes an "
               "RSA EK)")
    elif mod.stdout.strip().partition("=")[2].lower() == rsa.group(1).lower():
        r.line("PASS", "EK certificate's key", "it is the key in ek.pub")
    else:
        r.line("FAIL", "EK certificate's key", "the certificate names another key than ek.pub")
    if not a.ek_roots:
        r.line("SKIP", "EK certificate's chain", "no --ek-roots given: which TPM maker issued it is not checked")
        return
    # Only the roots given count: not the system's CA file, directory or store, which hold web CAs (RE-3).
    argv = ["openssl", "verify", "-no-CApath", "-no-CAstore", "-CAfile", str(a.ek_roots.resolve())]
    if a.ek_intermediates:
        argv += ["-untrusted", str(a.ek_intermediates.resolve())]
    run(["openssl", "x509", "-inform", "DER", "-in", "ek.der", "-out", "ek.pem"], work)
    v = run(argv + ["ek.pem"], work)
    r.line("PASS" if v.returncode == 0 else "FAIL", "EK certificate's chain",
           (v.stdout + v.stderr).strip().splitlines()[-1][:300] if (v.stdout + v.stderr).strip() else f"openssl exit {v.returncode}")


def check_sums(files: dict[str, bytes], refused: list[str], r: Report) -> None:
    if refused:
        r.line("FAIL", "folder", "not read: " + ", ".join(refused[:5]))
    text = files.get("SHA256SUMS")
    if text is None:
        r.line("FAIL", "SHA256SUMS", "missing: nothing lists the files that were written")
        return
    listed, bad = set(), []
    for line in text.decode("utf-8", "replace").splitlines():
        m = re.fullmatch(r"([0-9a-f]{64})  (\S+)", line)
        if not m or m.group(2) in listed or m.group(2) in UNLISTED:
            bad.append(repr(line[:60]))
            continue
        listed.add(m.group(2))
        data = files.get(m.group(2))
        if data is None or not hmac.compare_digest(hashlib.sha256(data).hexdigest(), m.group(1)):
            bad.append(m.group(2))
    extra = sorted(set(files) - listed - set(UNLISTED))
    if bad or extra:
        r.line("FAIL", "SHA256SUMS", "; ".join(([f"changed or missing: {', '.join(bad[:5])}"] if bad else [])
                                              + ([f"not listed: {', '.join(extra[:5])}"] if extra else [])))
    else:
        r.line("PASS", "SHA256SUMS", f"the {len(listed)} files it lists are there as written, and no other")


def check(a) -> int:
    missing = [t for t in TOOLS if not shutil.which(t)]
    if missing:
        print(f"check-evidence-files: missing: {', '.join(missing)}", file=sys.stderr)
        return 2
    files, refused = read_folder(a.folder)
    missing = [f for f in REQUIRED if f not in files]
    if missing:
        print(f"check-evidence-files: missing, or not a plain file: {', '.join(missing)}", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="tgos-check-") as tmp:
        work = Path(tmp)
        for f in REQUIRED:
            (work / f).write_bytes(files[f])
        return check_files(a, files, refused, work)


def check_files(a, files: dict[str, bytes], refused: list[str], work: Path) -> int:
    r = Report()
    check_sums(files, refused, r)

    ak, ek = files["ak.pub"], files["ek.pub"]
    ak_print = run(["tpm2_print", "-t", "TPM2B_PUBLIC", "ak.pub"], work)
    m = re.search(r"^attributes:\n  value: (\S+)", ak_print.stdout, re.M)
    attrs = set(m.group(1).split("|")) if m else set()
    if ak_print.returncode != 0 or not m:
        r.line("FAIL", "attestation key", f"tpm2_print cannot read ak.pub: {ak_print.stderr.strip()[:200]}")
    elif AK_NEEDS - attrs or "decrypt" in attrs:
        r.line("FAIL", "attestation key", f"its attributes are {m.group(1)}; a quote key must be a restricted signing key "
               "made in a TPM (fixedtpm|fixedparent|sensitivedataorigin|restricted|sign, no decrypt)")
    else:
        r.line("PASS", "attestation key", f"its public area claims a restricted signing key made in a TPM ({m.group(1)})")

    attest = run(["tpm2_print", "-t", "TPMS_ATTEST", "quote.msg"], work)
    try:
        q = quote_info(files["quote.msg"])
    except (ValueError, struct.error) as exc:
        r.line("FAIL", "quote", f"quote.msg is not a quote: {exc}")
        return 1
    same = attest.returncode == 0 and all(yaml_value(attest.stdout, key) == value for key, value in (
        ("magic", f"{q['magic']:08x}"), ("type", f"{q['type']:04x}"), ("qualifiedSigner", q["signer"].hex()),
        ("extraData", q["extra"].hex())))
    if q["magic"] != TPM_GENERATED or q["type"] != TPM_ST_ATTEST_QUOTE:
        r.line("FAIL", "quote", "quote.msg is not a quote that a TPM made (magic ff544347, type 8018)")
        return 1
    if not same:
        r.line("FAIL", "quote", "tpm2_print reads quote.msg otherwise than this tool does")
        return 1
    if q["selection"] != SELECTION or len(q["digest"]) != 32:
        r.line("FAIL", "quote", f"the signed quote selects {selection_text(q['selection'])}, not the sha256 PCRs 0-15 that "
               "TGOS's agent quotes (and that the PCR numbers in quote.pcrs claim)")
        return 1
    try:
        hierarchy = struct.pack(">I", TPM_RH_ENDORSEMENT)
        qn = qualified_name(qualified_name(hierarchy, ek), ak)
    except (ValueError, KeyError) as exc:
        r.line("FAIL", "qualified signer", f"cannot compute it: {exc}")
    else:
        r.line("PASS" if qn == q["signer"] else "FAIL", "qualified signer",
               "the quote names the attestation key as a child of the endorsement key in ek.pub" if qn == q["signer"] else
               "the quote's qualifiedSigner is not the attestation key under the endorsement key in ek.pub")

    if not a.nonce_unknown and not hmac.compare_digest(q["extra"], bytes.fromhex(a.nonce)):
        r.line("FAIL", "quote", "it was made for another nonce than this one")
        return 1
    # The private folder holds no file named like the nonce, which tpm2-tools would read in its place (RE-2).
    c = run(["tpm2_checkquote", "-u", "ak.pub", "-m", "quote.msg", "-s", "quote.sig", "-f", "quote.pcrs", "-g", "sha256",
             "-q", q["extra"].hex()], work)
    quoted = sha256_pcrs(c.stdout) if c.returncode == 0 else {}
    if c.returncode != 0 or not quoted:
        r.line("FAIL", "quote", "tpm2_checkquote refused it: " + " ".join(c.stderr.split())[:300])
        return 1
    values = b"".join(quoted.get(p, b"") for p in QUOTED)
    if sorted(quoted) != list(QUOTED) or any(len(v) != 32 for v in quoted.values()) \
            or not hmac.compare_digest(hashlib.sha256(values).digest(), q["digest"]):
        r.line("FAIL", "quote", "the PCR values in quote.pcrs are not the sha256 PCRs 0-15 that the signed digest covers")
        return 1
    r.line("PASS", "quote", "signed by ak.pub over the sha256 PCRs 0-15, whose values quote.pcrs holds, and "
           + ("this nonce" if not a.nonce_unknown else "its own extraData"))
    if a.nonce_unknown:
        r.line("NOTE", "freshness", "not checked (--nonce-unknown): this quote may be old, or made for somebody else")

    el = run(["tpm2_eventlog", "eventlog.bin"], work)
    replayed = sha256_pcrs(el.stdout) if el.returncode == 0 else None
    if replayed is None:
        r.line("FAIL", "firmware log", "tpm2_eventlog cannot read it: " + " ".join(el.stderr.split())[:300])
    else:
        wrong = [p for p in BOUND_PCRS if not hmac.compare_digest(replayed.get(p, bytes(32)), quoted.get(p, b""))]
        r.line("FAIL" if wrong else "PASS", "firmware log",
               f"its replay differs from the quote in PCR {', '.join(map(str, wrong))}" if wrong else
               f"its replay gives the quoted PCRs {', '.join(map(str, BOUND_PCRS))}")
        later = sorted(set(replayed) - set(BOUND_PCRS))
        if later:
            r.line("NOTE", "firmware log, other PCRs", f"it also extends PCR {', '.join(map(str, later))}, which programs after "
                   "the boot loader extend further (systemd, IMA); those are not compared with it")
    check_event_data(files, replayed, r)
    check_ima(files, quoted, r)
    check_pcr11(files, quoted, r)
    check_ek_certificate(files, a, r, run(["tpm2_print", "-t", "TPM2B_PUBLIC", "ek.pub"], work).stdout, work)
    r.line("NOTE", "limits", "these lines show that the files agree with each other; they cannot show that a TPM made the "
           "quote, which a software key under a real EK's name would pass too. Only a credential activation and a key proof in your "
           "own session (protocol §4; the activation alone does not on a TPM with CVE-2026-6726) tie the attestation key to the EK's TPM, and only --ek-roots ties the EK to a TPM maker. Not checked: "
           "the data of events whose digest covers something else (images, withheld data, D-181), PCRs 12, 13 and 15, which boot files "
           "and kernels your policy accepts, and attester.json, which the TPM does not bind")
    if r.failed:
        return 1
    return 3 if a.nonce_unknown else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("folder", type=Path)
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--nonce", help="the nonce your verifier gave the session, as hex")
    group.add_argument("--nonce-unknown", action="store_true", help="evidence kept from earlier: do not check freshness")
    ap.add_argument("--ek-roots", type=Path, help="PEM file of the TPM makers' root certificates you trust")
    ap.add_argument("--ek-intermediates", type=Path, help="PEM file of intermediate certificates")
    a = ap.parse_args(argv)
    if a.nonce is not None and not re.fullmatch(r"(?:[0-9A-Fa-f]{2}){1,64}", a.nonce):
        ap.error("--nonce must be 1 to 64 bytes of hex")
    try:
        return check(a)
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"check-evidence-files: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
