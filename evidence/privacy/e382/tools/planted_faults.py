"""Planted faults for E-382 (D-184, TGOS-PRIV-1): each fault puts the TPM's clock, its restart counter or a digest over
PCR 0-9 back into a signed result, takes the reset counter away from it, loses what the verifier's audit log or the agent
keeps, or makes the lab's P-04 read the clock from the wrong place. Each must make the tests fail. A fault is one or more
edits; each text to change must occur once in its file. Run from the repository's root:
python3 evidence/privacy/e382/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
SVC, AGENT, LAB = "src/tgos/verifier/service.py", "src/tgos/agent/agent.py", "lab/suite/physical.py"
CLOCK_FIELDS = 'RESULT_CLOCK_FIELDS = ("reset_count", "safe")'
SEAL_FIELDS = 'RESULT_SEAL_FIELDS = ("state", "detail", "algorithm", "ima_entries_bound")'
SAVE = '    result["quote_clock"] = quote_clock(msg)\n'
MATCH = '        if isinstance(rec, dict) and rec.get("event") == "appraised" and rec.get("session") == sid:'
FAULTS = [
    ("the result's clock whole", [(SVC, "    return {k: getattr(clock_info, k) for k in RESULT_CLOCK_FIELDS}", "    return dict(clock_info.__dict__)")]),
    ("the clock signed", [(SVC, CLOCK_FIELDS, 'RESULT_CLOCK_FIELDS = ("clock", "reset_count", "safe")')]),
    ("the restart counter signed", [(SVC, CLOCK_FIELDS, 'RESULT_CLOCK_FIELDS = ("reset_count", "restart_count", "safe")')]),
    ("the reset counter dropped", [(SVC, CLOCK_FIELDS, 'RESULT_CLOCK_FIELDS = ("safe",)')]),
    ("safe dropped", [(SVC, CLOCK_FIELDS, 'RESULT_CLOCK_FIELDS = ("reset_count",)')]),
    ("the reset counter read from the wrong field", [(SVC, "    return {k: getattr(clock_info, k) for k in RESULT_CLOCK_FIELDS}",
                                                      '    return {k: getattr(clock_info, "restart_count") for k in RESULT_CLOCK_FIELDS}')]),
    ("the whole seal signed", [(SVC, '"boot_seal": seal_for_result(seal)}', '"boot_seal": seal.to_dict()}')]),
    ("boot_aggregate signed", [(SVC, SEAL_FIELDS, 'RESULT_SEAL_FIELDS = ("state", "detail", "algorithm", "ima_entries_bound", "boot_aggregate")')]),
    ("the replayed digest signed", [(SVC, SEAL_FIELDS, 'RESULT_SEAL_FIELDS = ("state", "detail", "algorithm", "ima_entries_bound", "replayed_pcr0_9")')]),
    ("the TPM's digest signed (D-107 gap)", [(SVC, SEAL_FIELDS, 'RESULT_SEAL_FIELDS = ("state", "detail", "algorithm", "ima_entries_bound", "tpm_pcr0_9")')]),
    ("the seal's state dropped", [(SVC, SEAL_FIELDS, 'RESULT_SEAL_FIELDS = ("detail", "algorithm", "ima_entries_bound")')]),
    ("the bound IMA entries dropped", [(SVC, SEAL_FIELDS, 'RESULT_SEAL_FIELDS = ("state", "detail", "algorithm")')]),
    ("the audit log without the seal's digests", [(SVC, "boot_seal=seal.to_dict(),", "boot_seal=seal_for_result(seal),")]),
    ("the audit log without the clock", [(SVC, "quote_clock=qv.attest.clock_info.__dict__ if qv.attest else None,", "quote_clock=None,")]),
    ("the agent keeps no clock", [(AGENT, SAVE, "")]),
    ("the agent keeps the verifier's clock", [(AGENT, SAVE, '    result["quote_clock"] = result.get("quote_clock") or quote_clock(msg)\n')]),
    ("the agent drops the restart counter", [(AGENT, '"restart_count": info.restart_count,\n            ', "")]),
    ("the agent raises on a quote it cannot read", [(AGENT, "    except (ValueError, struct.error):      # a quote it cannot read",
                                                     "    except struct.error:      # a quote it cannot read")]),
    ("P-04 skips the audit log", [(LAB, MATCH, MATCH.replace(":", " and False:"))]),
    ("P-04 takes another session's record", [(LAB, MATCH, MATCH.replace(' and rec.get("session") == sid', ""))]),
    ("P-04 takes a record that is not an appraisal", [(LAB, MATCH, MATCH.replace(' rec.get("event") == "appraised" and', ""))]),
    ("P-04 prefers the agent's unsigned clock", [(LAB, "    clocks = []\n    for line in reversed(lines):",
                                                  '    clocks = [(doc.get("quote_clock") or {}).get("clock")]\n    for line in reversed(lines):')]),
    ("P-04 takes true for a clock", [(LAB, "if isinstance(c, int) and not isinstance(c, bool)), None)", "if isinstance(c, int)), None)")]),
    ("P-04 without the older verifier's result", [(LAB, 'clocks += [((result.get("quote") or {}).get("clock") or {}).get("clock"), ',
                                                    "clocks += [")]),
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
