"""Planted faults for E-382 (D-184, TGOS-PRIV-1): each fault puts the TPM's clock, a counter, a digest over PCR 0-9 or the
EK certificate's subject back into a signed result (also in another form, as the review RL-3 planted them), puts the clock
next to the saved result, loses what the verifier's audit log keeps, or makes the lab's P-04 read the clock from the wrong
place. Each must make the tests fail. A fault is one or more edits; each text to change must occur once in its file. Run
from the repository's root: python3 evidence/privacy/e382/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
SVC, AGENT, EK, LAB = ("src/tgos/verifier/service.py", "src/tgos/agent/agent.py", "src/tgos/tpm/ekcert.py",
                       "lab/suite/physical.py")
QUOTE = '            "quote": {"ok": qv.ok, "problems": qv.problems,\n'
SEAL_FIELDS = 'RESULT_SEAL_FIELDS = ("state", "detail", "algorithm", "ima_entries_bound")'
RET = "    return {k: d.get(k) for k in RESULT_SEAL_FIELDS}\n"
SIGN = "        result = without_file_system_ids(result, grub_text(log, mb))\n"
SAVE = '    result["received_at"] = int(time.time())'
MATCH = '        if isinstance(rec, dict) and rec.get("event") == "appraised" and rec.get("session") == sid:'


def clock(expr):         # a field of the quote, from the quote's clock
    return [(SVC, QUOTE, QUOTE + f'                      "t": {expr} if qv.attest else None,\n')]


def seal_detail(expr):   # the seal's detail with something of the whole seal added
    return [(SVC, RET, f"    import base64 as _b\n    out = {{k: d.get(k) for k in RESULT_SEAL_FIELDS}}\n"
                       f"    out['detail'] += {expr}\n    return out\n")]


FAULTS = [
    ("the result's clock whole", clock("qv.attest.clock_info.__dict__")),
    ("the clock signed", clock("qv.attest.clock_info.clock")),
    ("the reset counter signed", clock("qv.attest.clock_info.reset_count")),
    ("the restart counter signed", clock("qv.attest.clock_info.restart_count")),
    ("the clock in hex (RL-3)", clock("hex(qv.attest.clock_info.clock)")),
    ("the clock in seconds (RL-3)", clock("qv.attest.clock_info.clock // 1000")),
    ("the clock in minutes in a check's detail (RL-3)",
     [(SVC, SIGN, '        result["checks"][0]["detail"] += f" up {qv.attest.clock_info.clock // 60000} min"\n' + SIGN)]),
    ("the counters' tag without the verifier's key", [(SVC, "        return hmac.new(self.pseudonym_key, data, hashlib.sha256).hexdigest()[:32]",
                                                      "        return hashlib.sha256(data[len(TPM_COUNTERS_LABEL) + 16:]).hexdigest()[:32]")]),
    ("the counters' tag without the restart counter", [(SVC, 'struct.pack(">II", clock_info.reset_count, clock_info.restart_count)',
                                                        'struct.pack(">II", clock_info.reset_count, 0)')]),
    ("the counters' tag without the reset counter", [(SVC, 'struct.pack(">II", clock_info.reset_count, clock_info.restart_count)',
                                                      'struct.pack(">II", 0, clock_info.restart_count)')]),
    ("no counters' tag", [(SVC, '                      "counters_tag": self.counters_tag(sess.ek_pseudonym, qv.attest.clock_info) if qv.attest else None,\n', "")]),
    ("the whole seal signed", [(SVC, '"boot_seal": seal_for_result(seal)}', '"boot_seal": seal.to_dict()}')]),
    ("boot_aggregate signed", [(SVC, SEAL_FIELDS, SEAL_FIELDS.replace(')', ', "boot_aggregate")'))]),
    ("the replayed digest signed", [(SVC, SEAL_FIELDS, SEAL_FIELDS.replace(')', ', "replayed_pcr0_9")'))]),
    ("the TPM's digest signed (D-107 gap)", [(SVC, SEAL_FIELDS, SEAL_FIELDS.replace(')', ', "tpm_pcr0_9")'))]),
    ("16 hex digits of boot_aggregate in the seal's detail (RL-3)", seal_detail("' ' + d['boot_aggregate'][:16]")),
    ("boot_aggregate as base64 in the seal's detail (RL-3)",
     seal_detail("' ' + _b.b64encode(bytes.fromhex(d['boot_aggregate'])).decode().replace('0', 'x')")),
    ("a UUID-shaped digest of PCR 0-9 (RL-3)",
     [(SVC, SIGN, '        _a = seal.boot_aggregate\n        result["boot"]["id"] = "-".join((_a[0:8], _a[8:12], _a[12:16], '
                  '_a[16:20], _a[20:32]))\n' + SIGN)]),
    ("the seal's state dropped", [(SVC, SEAL_FIELDS, 'RESULT_SEAL_FIELDS = ("detail", "algorithm", "ima_entries_bound")')]),
    ("the bound IMA entries dropped", [(SVC, SEAL_FIELDS, 'RESULT_SEAL_FIELDS = ("state", "detail", "algorithm")')]),
    ("the audit log without the seal's digests", [(SVC, "boot_seal=seal.to_dict(),", "boot_seal=seal_for_result(seal),")]),
    ("the audit log without the clock", [(SVC, "quote_clock=qv.attest.clock_info.__dict__ if qv.attest else None,", "quote_clock=None,")]),
    ("the EK chain with its subjects (RL-2)", [(SVC, '"ek_chain": sess.ek_result.chain_shown if', '"ek_chain": sess.ek_result.chain if')]),
    ("the EK certificate's subject shown (RL-2)", [(EK, "    return [EK_SHOWN] + [", "    return [chain[0].subject.rfc4514_string()] + [")]),
    ("every CA's subject shown (RL-2)", [(EK, "if any(c == k for k in known) else TPM_CA_SHOWN", "if True else TPM_CA_SHOWN")]),
    ("a CA known by its subject only (RL-2)", [(EK, "if any(c == k for k in known) else TPM_CA_SHOWN",
                                                 "if any(c.subject == k.subject for k in known) else TPM_CA_SHOWN")]),
    ("the agent saves its quote's clock (RL-1)", [(AGENT, SAVE, SAVE + '\n    from ..tpm.structures import parse_attest\n'
                                                   '    result["quote_clock"] = parse_attest(msg).clock_info.__dict__')]),
    ("the whole saved file printed (boot_id, received_at)", [("src/tgos/cli.py", "print(json.dumps(for_relying_party(signed), indent=2))",
                                                               "print(json.dumps(signed, indent=2))")]),
    ("the start's boot_id printed", [(AGENT, 'PRINTED = ("result", "signature", "verifier_public_key", "signature_alg", "agent_check", "authenticated", "verifier_url")',
                                      'PRINTED = ("result", "signature", "verifier_public_key", "signature_alg", "agent_check", "authenticated", "verifier_url", "boot_id")')]),
    ("the time of arrival printed", [(AGENT, 'PRINTED = ("result", "signature", "verifier_public_key", "signature_alg", "agent_check", "authenticated", "verifier_url")',
                                      'PRINTED = ("result", "signature", "verifier_public_key", "signature_alg", "agent_check", "authenticated", "verifier_url", "received_at")')]),
    ("the printed answer without its signature", [(AGENT, 'PRINTED = ("result", "signature", "verifier_public_key",', 'PRINTED = ("result", "verifier_public_key",')]),
    ("the saved file without the boot_id", [(AGENT, '    result["boot_id"] = current_boot_id()', '    result["boot_id"] = None')]),
    ("P-04 skips the audit log", [(LAB, MATCH, MATCH.replace(":", " and False:"))]),
    ("P-04 takes another session's record", [(LAB, MATCH, MATCH.replace(' and rec.get("session") == sid', ""))]),
    ("P-04 takes a record that is not an appraisal", [(LAB, MATCH, MATCH.replace(' rec.get("event") == "appraised" and', ""))]),
    ("P-04 prefers the older result's clock", [(LAB, "    clocks = []\n    for line in reversed(lines):",
                                                '    clocks = [((result.get("quote") or {}).get("clock") or {}).get("clock")]\n    for line in reversed(lines):')]),
    ("P-04 takes true for a clock", [(LAB, "if isinstance(c, int) and not isinstance(c, bool)), None)", "if isinstance(c, int)), None)")]),
    ("P-04 without the older verifier's result", [(LAB, '    clocks.append(((result.get("quote") or {}).get("clock") or {}).get("clock"))\n', "")]),
]
TESTS = ["tests/test_result_linkers.py", "tests/test_firmware_log_gap.py"]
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
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        for path, text in originals.items():
            path.write_text(text)
    ok = r.returncode != 0
    caught += ok
    first = [line for line in r.stdout.splitlines() if line.startswith(("FAILED", "ERROR"))][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:140] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
