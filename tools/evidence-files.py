#!/usr/bin/env python3
"""Write a TGOS evidence bundle (`tgos-evidence/1`, docs/attestation-protocol.md §5.1) as the files that tpm2-tools and
OpenSSL read, so that a verifier that is not TGOS's can check it with standard programs (E-473, D-218).

    python3 -I tools/evidence-files.py EVIDENCE.json FOLDER

EVIDENCE.json is the body that an agent POSTs to `/v1/sessions/<id>/evidence`. FOLDER must not exist yet. The bundle is read
as strictly as the verifier reads it (`Evidence.from_json`), and its quote's PCR selection must be the one the agent asks for.
`tools/check-evidence-files.py FOLDER --nonce HEX` then checks the folder with tpm2-tools and OpenSSL alone; FOLDER/README.txt
lists what each file is.

The bundle comes from the attester and is untrusted: names of files are never taken from it.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tgos.evidence import QUOTE_BANK, QUOTE_PCRS, Evidence  # noqa: E402
from tgos.tpm import structures as s  # noqa: E402

MAX_BYTES = 64 * 1024 * 1024        # the verifier takes at most 32 MiB of JSON (verifier/service.py JsonLimits)
SHA256 = 0x000B
DIGEST = 32
# The UEFI variables the agent sends (agent.py UEFI_VARIABLES) and their files. Others are refused, so that no name from the
# attester becomes a path.
UEFI_FILES = {"MokListRT": "MokListRT.bin", "MokListXRT": "MokListXRT.bin", "MokListTrustedRT": "MokListTrustedRT.bin",
              "SbatLevelRT": "SbatLevelRT.bin"}

README = """\
TGOS evidence written as standard files (tools/evidence-files.py, E-473).

These come from the attester. Nothing here is checked yet: run
  python3 -I tools/check-evidence-files.py {folder} --nonce <the nonce your verifier gave this session, hex>
or the same steps by hand, from another, empty directory, with F standing for this folder (tpm2-tools read -q's value as
a file first when one of that name is in the working directory):
  tpm2_print -t TPMS_ATTEST F/quote.msg (pcrSelect must be one sha256 selection ffff00, PCRs 0-15: tpm2_checkquote before
                                          tpm2-tools 5.7 takes the PCR numbers from quote.pcrs, CVE-2024-29039)
  tpm2_checkquote -u F/ak.pub -m F/quote.msg -s F/quote.sig -f F/quote.pcrs -g sha256 -q <nonce>
  tpm2_eventlog F/eventlog.bin          (its "pcrs: sha256:" must equal the quoted PCRs 0-9 and 14)
  openssl verify -no-CApath -no-CAstore -CAfile <the TPM makers' roots> -untrusted <intermediates> F/ek.pem

Files (each is listed with its SHA-256 in SHA256SUMS; `sha256sum -c SHA256SUMS`):
  ak.pub            the attestation key, TPM2B_PUBLIC (tpm2_createak -u)
  ek.pub            the endorsement key, TPM2B_PUBLIC (tpm2_createek -u)
  ek.der, ek.pem    the EK certificate the attester sent, if any
  quote.msg         the quote, TPMS_ATTEST (tpm2_quote -m)
  quote.sig         its signature, TPMT_SIGNATURE (tpm2_quote -s)
  quote.pcrs        the PCR values the attester read, in tpm2-tools' own layout (tpm2_quote -o); tpm2_checkquote binds
                    them to the quote's PCR digest
  eventlog.bin      the firmware's TCG event log. TGOS's agent leaves out the data of events that name the PC (D-181):
                    every digest is kept, so a replay gives the same PCRs
  ima.bin           IMA's binary_runtime_measurements, read after the quote, if sent
  pcr11.json        systemd's records of PCR 11 (word and SHA-256), if sent
  uefi/*.bin        the MOK and SBAT variables' data, if sent
  attester.json     the runtime facts and agent name the attester reported. The TPM binds none of them

What these files cannot show: that a TPM made the quote. A software key that signs a quote of its own making, under the
name of a real EK, gives files that pass every step above. Only a credential activation and a key proof tie the attestation
key to the EK's TPM (TPM2_MakeCredential to ek.pub with the AK's name, and TPM2_Certify with keys of your own, in a session your verifier runs; protocol §4. On a TPM
with CVE-2026-6726 the first alone does not), and only the EK
certificate's chain to roots you trust ties the EK to a TPM maker. The data of each firmware event is not checked against
its digest either: TGOS's agent withholds some of it (D-181).
"""


class ExportError(ValueError):
    pass


def serialized_pcrs(values: dict[int, bytes], hash_alg: int = SHA256) -> bytes:
    """The PCR file of `tpm2_quote -o` (tpm2-tools 5.x, `pcr_fwrite_serialized`): a TPML_PCR_SELECTION, then a UINT32 count
    of TPML_DIGEST, then that many TPML_DIGEST of up to 8 TPM2B_DIGEST each, all as the C structures lie in memory on a
    little-endian PC (TPMS_PCR_SELECTION is 8 bytes with its padding, TPM2B_DIGEST 66). Checked byte for byte against
    tests/vectors/*/quote.pcrs, which tpm2_quote wrote."""
    pcrs = sorted(values)
    if not pcrs or pcrs[-1] >= 32:
        raise ExportError("no PCRs, or a PCR number above 31")
    select = bytearray(4)
    for p in pcrs:
        select[p // 8] |= 1 << (p % 8)
    out = struct.pack("<I", 1) + struct.pack("<HB", hash_alg, 3) + bytes(select) + b"\0"
    out += bytes(8 * 15)                                             # the other 15 TPMS_PCR_SELECTION of the list
    groups = [pcrs[i:i + 8] for i in range(0, len(pcrs), 8)]
    out += struct.pack("<I", len(groups))
    for group in groups:
        out += struct.pack("<I", len(group))
        for i in range(8):
            digest = values[group[i]] if i < len(group) else b""
            if len(digest) > 64:
                raise ExportError("a PCR value longer than 64 bytes")
            out += struct.pack("<H", len(digest)) + digest.ljust(64, b"\0")
    return out


def pem(der: bytes) -> bytes:
    import base64
    body = base64.encodebytes(der).replace(b"\n", b"")
    lines = [body[i:i + 64] for i in range(0, len(body), 64)]
    return b"-----BEGIN CERTIFICATE-----\n" + b"\n".join(lines) + b"\n-----END CERTIFICATE-----\n"


def files_of(ev: Evidence) -> dict[str, bytes]:
    """The folder's files (relative name -> bytes) for a parsed bundle. ExportError if the quote is not the agent's kind."""
    try:
        att = s.parse_attest(ev.quote_message)
    except (s.TPMParseError, ValueError) as exc:
        raise ExportError(f"quote.message is not a TPMS_ATTEST: {exc}") from None
    if att.magic != s.TPM_GENERATED_VALUE or not att.is_quote:
        raise ExportError("quote.message is not a TPM quote")
    selected = [(sel.hash_alg, sel.pcrs) for sel in att.pcr_selections]
    if selected != [(SHA256, tuple(QUOTE_PCRS))]:
        raise ExportError(f"the quote selects {selected}, not {QUOTE_BANK} PCRs {QUOTE_PCRS[0]}-{QUOTE_PCRS[-1]}")
    bank = ev.quoted_pcrs.get(QUOTE_BANK) or {}
    if set(ev.quoted_pcrs) - {QUOTE_BANK} or set(bank) != set(QUOTE_PCRS) or any(len(v) != DIGEST for v in bank.values()):
        raise ExportError(f"quote.pcrs must hold exactly the {QUOTE_BANK} values of PCRs {QUOTE_PCRS[0]}-{QUOTE_PCRS[-1]}")
    for blob, what in ((ev.ak_public, "ak_public"), (ev.ek_public, "ek_public")):
        if len(blob) < 4 or struct.unpack(">H", blob[:2])[0] != len(blob) - 2:
            raise ExportError(f"{what} is not a TPM2B_PUBLIC")
    out = {"ak.pub": ev.ak_public, "ek.pub": ev.ek_public, "quote.msg": ev.quote_message, "quote.sig": ev.quote_signature,
           "quote.pcrs": serialized_pcrs(bank), "eventlog.bin": ev.event_log}
    if ev.ek_certificate:
        out["ek.der"], out["ek.pem"] = ev.ek_certificate, pem(ev.ek_certificate)
    if ev.ima_log is not None:
        out["ima.bin"] = ev.ima_log
    if ev.pcr11_log is not None:
        out["pcr11.json"] = (json.dumps(ev.pcr11_log.to_dict(), indent=1, sort_keys=True) + "\n").encode()
    unknown = sorted(set(ev.uefi_variables) - set(UEFI_FILES))
    if unknown:
        raise ExportError(f"uefi_variables holds names the agent never sends: {', '.join(map(repr, unknown[:4]))}")
    for name, data in ev.uefi_variables.items():
        out[f"uefi/{UEFI_FILES[name]}"] = data
    out["attester.json"] = (json.dumps({"runtime": ev.runtime, "agent": ev.agent}, indent=1, sort_keys=True) + "\n").encode()
    return out


def write(folder: Path, files: dict[str, bytes]) -> None:
    folder.mkdir(mode=0o755)            # FileExistsError if it is there: nothing is overwritten
    (folder / "uefi").mkdir(mode=0o755)
    sums = []
    for name in sorted(files):
        path = folder / name
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644)
        with os.fdopen(fd, "wb") as f:
            f.write(files[name])
        sums.append(f"{hashlib.sha256(files[name]).hexdigest()}  {name}\n")
    (folder / "SHA256SUMS").write_text("".join(sums))
    (folder / "README.txt").write_text(README.format(folder=folder.name))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("evidence", type=Path, help="the evidence body (JSON) an agent sent")
    ap.add_argument("folder", type=Path, help="a folder that does not exist yet")
    a = ap.parse_args(argv)
    try:
        with open(a.evidence, "rb") as f:
            raw = f.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ExportError(f"{a.evidence} is larger than {MAX_BYTES} bytes")
        try:
            ev = Evidence.from_json(raw)
        except ValueError as exc:
            raise ExportError(f"not a valid tgos-evidence/1 bundle: {exc}") from None
        files = files_of(ev)
        if os.path.lexists(a.folder):
            raise ExportError(f"{a.folder} exists; give a new folder")
        write(a.folder, files)
    except (ExportError, OSError) as exc:
        print(f"evidence-files: {exc}", file=sys.stderr)
        return 1
    print(f"wrote {len(files)} files to {a.folder}; check them with tools/check-evidence-files.py {a.folder} --nonce HEX")
    return 0


if __name__ == "__main__":
    sys.exit(main())
