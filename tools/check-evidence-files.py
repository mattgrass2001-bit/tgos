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

What it does not check, and a verifier must do itself: that the attestation key lives in the TPM that owns the EK (only a
credential activation in the verifier's own session proves it), which boot files, kernels and settings its policy accepts,
and the facts in attester.json, which the TPM does not bind.
"""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import re
import shutil
import struct
import subprocess
import sys
from pathlib import Path

BOUND_PCRS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 14)     # the firmware log must explain these
IMA_PCR, PCR11 = 10, 11
TPM_RH_ENDORSEMENT = 0x4000000B
NAME_ALGS = {0x000B: "sha256", 0x000C: "sha384", 0x000D: "sha512"}
AK_NEEDS = {"fixedtpm", "fixedparent", "sensitivedataorigin", "restricted", "sign"}
REQUIRED = ("ak.pub", "ek.pub", "quote.msg", "quote.sig", "quote.pcrs", "eventlog.bin")
TOOLS = ("tpm2_checkquote", "tpm2_eventlog", "tpm2_print")
TIMEOUT = 120
MAX_IMA = 256 * 1024 * 1024


class Report:
    def __init__(self):
        self.failed = False

    def line(self, word: str, what: str, detail: str) -> None:
        self.failed |= word == "FAIL"
        print(f"{word:4} {what}: {detail}")


def run(argv: list[str], folder: Path) -> subprocess.CompletedProcess:
    return subprocess.run(argv, cwd=folder, capture_output=True, text=True, timeout=TIMEOUT)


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


def check_ima(folder: Path, quoted: dict[int, bytes], r: Report) -> None:
    path = folder / "ima.bin"
    if not path.exists():
        r.line("SKIP", "IMA list", "not sent")
        return
    raw = path.read_bytes()[:MAX_IMA + 1]
    if len(raw) > MAX_IMA:
        r.line("FAIL", "IMA list", f"larger than {MAX_IMA} bytes")
        return
    try:
        entries = ima_entries(raw)
    except ValueError as exc:
        r.line("FAIL", "IMA list", str(exc))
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
    r.line("PASS", "IMA list", f"its first {bound} of {len(entries)} entries replay to the quoted PCR 10"
           + (" (the rest came after the quote and is not bound)" if bound < len(entries) else ""))
    if not entries or bound == 0:
        return
    pcr, digest, _template, data = entries[0]
    f = fields(data)
    seal = hashlib.sha256(b"".join(quoted.get(p, b"") for p in range(10))).digest()
    if pcr == IMA_PCR and len(f) >= 2 and f[1].rstrip(b"\0") == b"boot_aggregate" and f[0] == b"sha256:\0" + seal:
        r.line("PASS", "boot_aggregate", "IMA's first entry is the SHA-256 of the quoted PCRs 0-9")
    else:
        r.line("FAIL", "boot_aggregate", "IMA's first entry is not a SHA-256 boot_aggregate of the quoted PCRs 0-9")


def check_pcr11(folder: Path, quoted: dict[int, bytes], r: Report) -> None:
    path = folder / "pcr11.json"
    if not path.exists():
        r.line("SKIP", "PCR 11 records", "not sent")
        return
    try:
        log = json.loads(path.read_text())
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
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        r.line("FAIL", "PCR 11 records", f"unreadable: {exc}")
        return
    if hmac.compare_digest(value, quoted.get(PCR11, b"")):
        extra = [k for k in ("incomplete", "truncated") if log.get(k)]
        r.line("PASS", "PCR 11 records", f"{len(records)} records ({words} with their word) replay to the quoted PCR 11"
               + (f"; the log says {', '.join(extra)}" if extra else ""))
    else:
        r.line("FAIL", "PCR 11 records", f"{len(records)} records do not replay to the quoted PCR 11")


def check_ek_certificate(folder: Path, a, r: Report, ek_print: str) -> None:
    if not (folder / "ek.pem").exists():
        r.line("SKIP", "EK certificate", "the attester sent none")
        return
    if not shutil.which("openssl"):
        r.line("SKIP", "EK certificate", "openssl is not installed")
        return
    mod = run(["openssl", "x509", "-in", "ek.pem", "-noout", "-modulus"], folder)
    rsa = re.search(r"^rsa:[ \t]*([0-9a-fA-F]+)$", ek_print, re.M)
    if mod.returncode != 0 or not rsa:
        r.line("SKIP", "EK certificate's key", "not an RSA key that this tool compares")
    elif mod.stdout.strip().partition("=")[2].lower() == rsa.group(1).lower():
        r.line("PASS", "EK certificate's key", "it is the key in ek.pub")
    else:
        r.line("FAIL", "EK certificate's key", "the certificate names another key than ek.pub")
    if not a.ek_roots:
        r.line("SKIP", "EK certificate's chain", "no --ek-roots given: which TPM maker issued it is not checked")
        return
    argv = ["openssl", "verify", "-CAfile", str(a.ek_roots.resolve())]
    if a.ek_intermediates:
        argv += ["-untrusted", str(a.ek_intermediates.resolve())]
    v = run(argv + ["ek.pem"], folder)
    r.line("PASS" if v.returncode == 0 else "FAIL", "EK certificate's chain",
           (v.stdout + v.stderr).strip().splitlines()[-1][:300] if (v.stdout + v.stderr).strip() else f"openssl exit {v.returncode}")


def check(a) -> int:
    folder: Path = a.folder
    missing = [t for t in TOOLS if not shutil.which(t)] + [f for f in REQUIRED if not (folder / f).is_file()]
    if missing:
        print(f"check-evidence-files: missing: {', '.join(missing)}", file=sys.stderr)
        return 2
    r = Report()
    if (folder / "SHA256SUMS").exists():
        bad = []
        for line in (folder / "SHA256SUMS").read_text().splitlines():
            digest, _, fname = line.partition("  ")
            p = folder / fname
            if ".." in Path(fname).parts or not p.is_file() or hashlib.sha256(p.read_bytes()).hexdigest() != digest:
                bad.append(fname)
        r.line("FAIL" if bad else "PASS", "SHA256SUMS", f"changed or missing: {', '.join(bad[:5])}" if bad else "every file as written")

    ak, ek = (folder / "ak.pub").read_bytes(), (folder / "ek.pub").read_bytes()
    ak_print = run(["tpm2_print", "-t", "TPM2B_PUBLIC", "ak.pub"], folder)
    m = re.search(r"^attributes:\n  value: (\S+)", ak_print.stdout, re.M)
    attrs = set(m.group(1).split("|")) if m else set()
    if ak_print.returncode != 0 or not m:
        r.line("FAIL", "attestation key", f"tpm2_print cannot read ak.pub: {ak_print.stderr.strip()[:200]}")
    elif AK_NEEDS - attrs or "decrypt" in attrs:
        r.line("FAIL", "attestation key", f"its attributes are {m.group(1)}; a quote key must be a restricted signing key "
               "that never leaves the TPM (fixedtpm|fixedparent|sensitivedataorigin|restricted|sign, no decrypt)")
    else:
        r.line("PASS", "attestation key", f"a restricted signing key that never leaves its TPM ({m.group(1)})")

    attest = run(["tpm2_print", "-t", "TPMS_ATTEST", "quote.msg"], folder)
    signer, extra = yaml_value(attest.stdout, "qualifiedSigner"), yaml_value(attest.stdout, "extraData")
    if attest.returncode != 0 or yaml_value(attest.stdout, "magic") != "ff544347" or yaml_value(attest.stdout, "type") != "8018":
        r.line("FAIL", "quote", "quote.msg is not a quote that a TPM made (magic ff544347, type 8018)")
        return 1
    try:
        hierarchy = struct.pack(">I", TPM_RH_ENDORSEMENT)
        qn = qualified_name(qualified_name(hierarchy, ek), ak).hex()
    except (ValueError, KeyError) as exc:
        r.line("FAIL", "qualified signer", f"cannot compute it: {exc}")
    else:
        r.line("PASS" if qn == signer else "FAIL", "qualified signer",
               "the TPM says the attestation key is a child of the endorsement key in ek.pub" if qn == signer else
               "the quote's qualifiedSigner is not the attestation key under the endorsement key in ek.pub")

    nonce = (a.nonce or "").lower() if not a.nonce_unknown else (extra or "")
    q = run(["tpm2_checkquote", "-u", "ak.pub", "-m", "quote.msg", "-s", "quote.sig", "-f", "quote.pcrs", "-g", "sha256",
             "-q", nonce], folder)
    quoted = sha256_pcrs(q.stdout) if q.returncode == 0 else {}
    if q.returncode != 0 or not quoted:
        r.line("FAIL", "quote", "tpm2_checkquote refused it: " + " ".join(q.stderr.split())[:300])
        return 1
    r.line("PASS", "quote", f"signed by ak.pub over the PCR values in quote.pcrs (PCRs {min(quoted)}-{max(quoted)}) and "
           + ("this nonce" if not a.nonce_unknown else "its own extraData"))
    if a.nonce_unknown:
        r.line("NOTE", "freshness", "not checked (--nonce-unknown): this quote may be old, or made for somebody else")

    el = run(["tpm2_eventlog", "eventlog.bin"], folder)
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
    check_ima(folder, quoted, r)
    check_pcr11(folder, quoted, r)
    check_ek_certificate(folder, a, r, run(["tpm2_print", "-t", "TPM2B_PUBLIC", "ek.pub"], folder).stdout)
    r.line("NOTE", "not checked here", "that the attestation key lives in this TPM (credential activation in your own "
           "session proves it), which boot files and kernels your policy accepts, and attester.json, which the TPM does not bind")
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
