"""E-473: plant faults in the agent's withheld data (tcg.py), tools/evidence-files.py and tools/check-evidence-files.py, and see
whether the tests catch each.
    python3 evidence/attestation/e473/tools/planted_faults.py REPO_ROOT [WORD ...]
Each fault changes text that must occur once; the files are put back after each run."""
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
T = "src/tgos/eventlog/tcg.py"
E = "tools/evidence-files.py"
K = "tools/check-evidence-files.py"


def one(rel, old, new):
    return [(rel, old, new)]


FAULTS = [
    # --- what the agent sends in place of withheld data ---
    ("a withheld boot variable has no header again", one(T, "WITHHELD_DATA = {EV_EFI_VARIABLE_BOOT: bytes(32), ", "WITHHELD_DATA = {")),
    ("a withheld BOOT2 variable has no header", one(T, "EV_EFI_VARIABLE_BOOT2: bytes(32), EV_S_CRTM", "EV_S_CRTM")),
    ("a withheld firmware blob has no header", one(T, "EV_EFI_PLATFORM_FIRMWARE_BLOB: bytes(16), ", "")),
    ("a withheld image load event has no header", one(T, ", **{t: bytes(32) for t in IMAGE_LOAD_TYPES}}", "}")),
    ("a withheld H-CRTM event loses its text", one(T, "    if ev.type == EV_EFI_HCRTM_EVENT and ev.data == HCRTM_TEXT:\n        return HCRTM_TEXT\n", "")),
    ("the header keeps the boot variable's name", one(T, "        if withheld(ev, pcrs):\n            data = withheld_data(ev)",
                                                      "        if withheld(ev, pcrs):\n            data = ev.data[:32] if ev.type in "
                                                      "(EV_EFI_VARIABLE_BOOT, EV_EFI_VARIABLE_BOOT2) else withheld_data(ev)")),
    ("withheld data is sent whole", one(T, "        if withheld(ev, pcrs):\n            data = withheld_data(ev)",
                                        "        if withheld(ev, pcrs):\n            data = ev.data")),
    # --- the converter ---
    ("the PCR file is big-endian", one(E, 'out = struct.pack("<I", 1) + struct.pack("<HB", hash_alg, 3)', 'out = struct.pack(">I", 1) + struct.pack(">HB", hash_alg, 3)')),
    ("the PCR file lacks its padding", one(E, " + bytes(select) + b\"\\0\"\n", " + bytes(select)\n")),
    ("the PCR file holds the 8 digests of a group unpadded", one(E, 'out += struct.pack("<H", len(digest)) + digest.ljust(64, b"\\0")',
                                                             'out += struct.pack("<H", len(digest)) + digest')),
    ("the PCRs are written in another order", one(E, "    pcrs = sorted(values)\n", "    pcrs = sorted(values, reverse=True)\n")),
    ("a missing PCR is taken", one(E, "set(bank) != set(QUOTE_PCRS) or ", "")),
    ("another bank is taken", one(E, "if set(ev.quoted_pcrs) - {QUOTE_BANK} or ", "if ")),
    ("a short PCR value is taken", one(E, " or any(len(v) != DIGEST for v in bank.values())", "")),
    ("a quote over other PCRs is taken", one(E, "    if selected != [(SHA256, tuple(QUOTE_PCRS))]:\n", "    if False:\n")),
    ("a message that is no quote is taken", one(E, "    if att.magic != s.TPM_GENERATED_VALUE or not att.is_quote:\n", "    if False:\n")),
    ("any UEFI variable name is taken", one(E, "    if unknown:\n        raise ExportError", "    if False:\n        raise ExportError")),
    ("a key that is no TPM2B_PUBLIC is taken", one(E, "        if len(blob) < 4 or struct.unpack(\">H\", blob[:2])[0] != len(blob) - 2:\n", "        if False:\n")),
    ("an existing folder is written into", one(E, "    folder.mkdir(mode=0o755)            # FileExistsError", "    folder.mkdir(mode=0o755, exist_ok=True)  # FileExistsError")),
    ("the bundle is not read as the verifier reads it", one(E, "            ev = Evidence.from_json(raw)", "            ev = Evidence.from_dict(json.loads(raw))")),
    ("the sums are not written", one(E, '        sums.append(f"{hashlib.sha256(files[name]).hexdigest()}  {name}\\n")\n', "")),
    ("the EK certificate is not written", one(E, '        out["ek.der"], out["ek.pem"] = ev.ek_certificate, pem(ev.ek_certificate)\n', "        pass\n")),
    ("IMA's list is not written", one(E, '        out["ima.bin"] = ev.ima_log\n', "        pass\n")),
    # --- the checker ---
    ("a key that may decrypt passes", one(K, ' or "decrypt" in attrs:', ":")),
    ("an unrestricted key passes", one(K, 'AK_NEEDS = {"fixedtpm", "fixedparent", "sensitivedataorigin", "restricted", "sign"}',
                                       'AK_NEEDS = {"fixedtpm", "fixedparent", "sensitivedataorigin", "sign"}')),
    ("the qualified signer is not compared", one(K, 'r.line("PASS" if qn == q["signer"] else "FAIL", "qualified signer",', 'r.line("PASS", "qualified signer",')),
    ("the EK is not part of the qualified name", one(K, "qn = qualified_name(qualified_name(hierarchy, ek), ak)",
                                                     "qn = qualified_name(hierarchy, ak)")),
    ("the given nonce is not used", one(K, '    if not a.nonce_unknown and not hmac.compare_digest(q["extra"], bytes.fromhex(a.nonce)):', "    if False:")),
    ("checkquote's failure is not seen", [(K, "    quoted = sha256_pcrs(c.stdout) if c.returncode == 0 else {}", "    quoted = sha256_pcrs(c.stdout)"),
                                          (K, "    if c.returncode != 0 or not quoted:", "    if not quoted:")]),
    ("the signed PCR selection is not read (RE-1)", one(K, '    if q["selection"] != SELECTION or len(q["digest"]) != 32:', '    if len(q["digest"]) != 32:')),
    ("the printed PCRs are not bound to the signed digest", one(K, "            or not hmac.compare_digest(hashlib.sha256(values).digest(), q[\"digest\"]):",
                                                                 "            or False:")),
    ("a message that is no quote passes", one(K, '    if q["magic"] != TPM_GENERATED or q["type"] != TPM_ST_ATTEST_QUOTE:\n', "    if False:\n")),
    ("tpm2_print's reading is not compared", one(K, "    if not same:\n", "    if False:\n")),
    ("the firmware log is not compared", one(K, "        wrong = [p for p in BOUND_PCRS if not hmac.compare_digest(",
                                             "        wrong = [p for p in () if not hmac.compare_digest(")),
    ("a PCR the log never extends is not compared", one(K, "replayed.get(p, bytes(32)), quoted.get(p, b\"\"))]",
                                                        "replayed.get(p, quoted.get(p, b\"\")), quoted.get(p, b\"\"))]")),
    ("PCR 14 is not compared", one(K, "BOUND_PCRS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 14)", "BOUND_PCRS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 9)")),
    ("tpm2_eventlog's failure is not seen", one(K, "    replayed = sha256_pcrs(el.stdout) if el.returncode == 0 else None",
                                                "    replayed = sha256_pcrs(el.stdout)")),
    ("an IMA violation is extended as zeros", one(K, 'extend = b"\\xff" * 32 if digest == bytes(20)', 'extend = bytes(32) if digest == bytes(20)')),
    ("IMA's SHA-1 is not checked", one(K, "        if digest != bytes(20) and hashlib.sha1(data, usedforsecurity=False).digest() != digest:",
                                       "        if False:")),
    # --- E-474: the data of each event whose digest covers it ---
    ("E-474: event data is not compared", one(K, ' for k, e in enumerate(events) if e["bound"] is False]', ' for k, e in enumerate(events) if False]')),
    ("E-474: a separator's data is not hashed", one(K, "    if etype == EV_SEPARATOR or etype in VARIABLE_DATA:", "    if etype in VARIABLE_DATA:")),
    ("E-474: Secure Boot variables' data is not hashed", one(K, "    if etype == EV_SEPARATOR or etype in VARIABLE_DATA:", "    if etype == EV_SEPARATOR:")),
    ("E-474: an action's data is not hashed", one(K, "    if etype in (EV_ACTION, EV_EFI_ACTION):\n", "    if False:\n")),
    ("E-474: GRUB's commands are not hashed", one(K, "    if etype == EV_IPL and pcr == 8:", "    if False:")),
    ("E-474: GRUB's prefix is hashed too", one(K, "                body = text[len(prefix):]", "                body = text")),
    ("E-474: the two readers of the log are not compared", one(K, "        if differ:\n", "        if False:\n")),
    ("E-474: the startup locality is ignored", one(K, "    if locality:\n        replay[0]", "    if False:\n        replay[0]")),
    ("E-474: DRTM PCRs start at zero", one(K, 'replay = {p: b"\\xff" * 32 if 17 <= p <= 22 else bytes(32) for p in range(24)}',
                                            "replay = {p: bytes(32) for p in range(24)}")),
    ("E-474: an unreadable log passes", one(K, '        r.line("FAIL", "firmware event data", f"this tool cannot read the log: {exc}")',
                                            '        r.line("SKIP", "firmware event data", f"this tool cannot read the log: {exc}")')),
    ("E-474: a digest size other than the algorithm's own passes (RD-1)", one(K, "        if LOG_SIZES.get(alg) != size:", "        if False:")),
    ("E-474: two digests of one algorithm pass (RD-1)", one(K, "            if LOG_ALGS[alg] in digests:", "            if False:")),
    ("E-474: an event without digests passes", one(K, "        if not 0 < n <= len(sizes):", "        if False:")),
    ("E-474: a Secure Boot variable under another type passes (RD-2)", one(K, '(variable_name(data) in SECURE_BOOT_NAMES or pcr == 8)', "(pcr == 8)")),
    ("E-474: a PCR 8 event that fits no rule passes (RD-2)", one(K, '(variable_name(data) in SECURE_BOOT_NAMES or pcr == 8)',
                                                                 "(variable_name(data) in SECURE_BOOT_NAMES)")),
    ("E-474: events of unquoted PCRs are counted (RD-3)", one(K, 'for e in events if e["pcr"] in BOUND_PCRS)', "for e in events)")),
    ("E-474: events for PCRs that no TPM has pass (RD-3)", one(K, '    beyond = sorted({e["pcr"] for e in events if e["pcr"] >= 24})', "    beyond = []")),
    ("E-474: unquoted PCRs are not named (RD-3)", one(K, "    if unquoted:\n", "    if False:\n")),
    ("an IMA entry of another PCR passes (RE-5)", one(K, "    if other:\n", "    if False:\n")),
    ("an IMA list that the quote binds nothing of passes (RE-5)", one(K, "    if bound == 0:\n", "    if False:\n")),
    ("a missing IMA list passes (RE-4)", one(K, 'r.line("FAIL", "IMA list", "not sent, or not read', 'r.line("SKIP", "IMA list", "not sent, or not read')),
    ("missing PCR 11 records pass", one(K, 'r.line("FAIL", "PCR 11 records", "not sent, or not read', 'r.line("PASS", "PCR 11 records", "not sent, or not read')),
    ("IMA's replay is taken without the quote", one(K, '    if bound is None:\n        r.line("FAIL", "IMA list"', '    if False:\n        r.line("FAIL", "IMA list"')),
    ("boot_aggregate is not compared", one(K, ' and f[0] == b"sha256:\\0" + seal:', ":")),
    ("PCR 11's words are not hashed", one(K, "                if hashlib.sha256(rec[\"string\"].encode()).digest() != digest:", "                if False:")),
    ("PCR 11 is not compared", one(K, "    if hmac.compare_digest(value, quoted.get(PCR11, b\"\")):", "    if True:")),
    ("the EK certificate's key is not compared", one(K, '    elif mod.stdout.strip().partition("=")[2].lower() == rsa.group(1).lower():', "    elif True:")),
    ("a missing certificate passes although roots are given (RE-4)", one(K, 'r.line("FAIL", "EK certificate", "the attester sent none',
                                                                           'r.line("SKIP", "EK certificate", "the attester sent none')),
    ("ek.der and ek.pem may differ", one(K, "    if der is not None and pem is not None and pem_der(pem) != der:", "    if False:")),
    ("the system's CA store is trusted (RE-3)", one(K, 'argv = ["openssl", "verify", "-no-CApath", "-no-CAstore", "-CAfile",', 'argv = ["openssl", "verify", "-CAfile",')),
    ("links are read (RE-8)", [(K, "        if entry.is_symlink():\n", "        if False:\n"), (K, "os.O_RDONLY | os.O_NOFOLLOW |", "os.O_RDONLY |")]),
    ("a FIFO or device is read (RE-8)", one(K, "            if not stat.S_ISREG(st.st_mode):", "            if False:")),
    ("openssl's verdict is not used", one(K, '    r.line("PASS" if v.returncode == 0 else "FAIL", "EK certificate\'s chain",', '    r.line("PASS", "EK certificate\'s chain",')),
    ("a changed file passes its sum", one(K, "    if bad or extra:\n", "    if extra:\n")),
    ("a file the sums do not list passes (RE-4)", one(K, "    if bad or extra:\n", "    if bad:\n")),
    ("a missing SHA256SUMS passes (RE-4)", one(K, 'r.line("FAIL", "SHA256SUMS", "missing:', 'r.line("SKIP", "SHA256SUMS", "missing:')),
    ("a file that is not read passes (RE-8)", one(K, '        r.line("FAIL", "folder", "not read: "', '        r.line("NOTE", "folder", "not read: "')),
    ("stored evidence exits 0", one(K, "    return 3 if a.nonce_unknown else 0", "    return 0")),
    ("a failure exits 0", one(K, "    if r.failed:\n        return 1\n", "")),
]
# Left out as equivalent (each was tried; no test can tell, because another layer gives the same line or exit code):
# - the programs run in the evidence folder and not in the private copy: the checker compares extraData with the nonce
#   itself, so a file named like the nonce changes nothing (RE-2 has two layers; removing both is "the given nonce is not used");
# - openssl left out of TOOLS: the first call of openssl then raises, and main() exits 2 as for a missing program;
# - a file larger than the limit read up to the limit: read() refuses it after reading, with the same line;
# - bytes after the quote in quote.msg: tpm2_checkquote verifies the signature over the whole file.
# Left out as equivalent: "a link is followed" (lexists() replaced by exists() and not islink()): write() then calls mkdir() on
# the link's path, which the kernel refuses with EEXIST, so the link is not followed and nothing is written; no test can tell.
TESTS = ["tests/test_evidence_files.py", "tests/test_firmware_log_privacy.py"]
ONLY = sys.argv[2:]
FAULTS = [f for f in FAULTS if not ONLY or any(w in f[0] for w in ONLY)]
caught = 0
for name, edits in FAULTS:
    originals = {}
    try:
        for rel, old, new in edits:
            path = ROOT / rel
            text = originals.setdefault(path, path.read_text()) if path not in originals else path.read_text()
            assert text.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
            path.write_text(text.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": os.environ["PATH"]},
                           capture_output=True, text=True, timeout=900)
    finally:
        for path, text in originals.items():
            path.write_text(text)
    ok = r.returncode != 0
    caught += ok
    first = [line for line in r.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:140] if first else ''}", flush=True)
print(f"{caught}/{len(FAULTS)} planted faults caught")
