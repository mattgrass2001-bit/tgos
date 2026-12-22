"""Planted faults for E-470 (D-215, TGOS baseline 1): each fault weakens or changes baseline 1's criteria, the way they are
judged, the verifier's signed verdict, `tgos verify-result --require-baseline` or what `tgos attest` prints. Each must make
the tests fail. A fault is one or more edits; each text to change must occur once in its file. Run from the repository's
root: python3 evidence/baseline/e470/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
B, CLI, SVC = "src/tgos/policy/baseline.py", "src/tgos/cli.py", "src/tgos/verifier/service.py"
ALLOWED = "                reason = f\"is {_short(status)}, and the baseline needs {' or '.join(cr.allowed)}\""
SIGNED = '    if signed.get("state") != "met":'
VERSION = '    if type(signed_version) is not int or signed_version != version:       # review RB-7: not true, not 1.0'


def crit(old, new):
    return [(B, old, new)]


FAULTS = [
    ("TPM-1 may not warn (a virtual TPM is not_met, not met_on_virtual_tpm)",
     crit('Criterion("TPM-1", (PASS, WARN), ("tpm",)),', 'Criterion("TPM-1", (PASS,), ("tpm",)),')),
    ("TPM-1 on any bound basis", crit('Criterion("TPM-1", (PASS, WARN), ("tpm",)),', 'Criterion("TPM-1", (PASS, WARN)),')),
    ("SB-1 may warn (a test platform key)", crit('Criterion("SB-1", unset=', 'Criterion("SB-1", (PASS, WARN), unset=')),
    ("SB-1 without the platform key read (RB-6)", crit('Criterion("SB-1", unset=(("platform_key", "not_read"),)),',
                                                       'Criterion("SB-1"),')),
    ("evidence that must be empty is not read (RB-6)", crit('            elif any(_at(found[0].get("evidence"), path) for path in cr.unset):',
                                                            '            elif False:')),
    ("the attester's reports are not read (RB-1)", crit("    for rp in baseline.reports:", "    for rp in ():")),
    ("MB-3 is no report (RB-1)", crit('    Report("MB-3"),', '')),
    ("K-7 is no report (RB-1)", crit('    Report("K-7"),', '')),
    ("CPU-1 is no report (RB-1)", crit('    Report("CPU-1"),', '')),
    ("VIRT-1 counts only a failure (RB-1)", crit('    Report("VIRT-1", (WARN, FAIL), REPORTED),', '    Report("VIRT-1", (FAIL,), REPORTED),')),
    ("VIRT-1 counts on any basis (a virtual TPM is then not_met)", crit('    Report("VIRT-1", (WARN, FAIL), REPORTED),',
                                                                        '    Report("VIRT-1", (WARN, FAIL)),')),
    ("a report that is twice in the result does not count", crit("        if len(found) > 1:", "        if False:")),
    ("a report counts in any state", crit('        elif found and found[0].get("status") in rp.refused and',
                                          '        elif found and found[0].get("status") != "unknown" and')),
    ("SB-2 must pass", crit('Criterion("SB-2", (PASS, WARN)),', 'Criterion("SB-2"),')),
    ("K-6 must pass", crit('Criterion("K-6", (PASS, WARN)),', 'Criterion("K-6"),')),
    ("IO-2 may warn (lazy invalidation)", crit('    Criterion("IO-2"),', '    Criterion("IO-2", (PASS, WARN)),')),
    ("SB-4 left out", crit('    Criterion("SB-4"),\n', '')),
    ("K-8 left out", crit('    Criterion("K-8"),\n', '')),
    ("PM-1 may warn (a general start)", crit('    Criterion("PM-1"),', '    Criterion("PM-1", (PASS, WARN)),')),
    ("PM-2 may be n/a (no enforcement report)", crit('Criterion("PM-2", bases=ATTESTER_WORD),',
                                                     'Criterion("PM-2", (PASS, "n/a"), bases=ATTESTER_WORD + ("measured",)),')),
    ("PM-2 must be TPM-bound (never met remotely)", crit('Criterion("PM-2", bases=ATTESTER_WORD),', 'Criterion("PM-2"),')),
    ("K-10 may be n/a (no TGOS release)", crit('    Criterion("K-10"),', '    Criterion("K-10", (PASS, "n/a")),')),
    ("an attester's report proves a pass", crit('TPM_BOUND_BASES = ("measured", "tpm", "measured+attester-reported")',
                                                 'TPM_BOUND_BASES = ("measured", "tpm", "measured+attester-reported", "attester-reported")')),
    ("a local reading proves a pass", crit('TPM_BOUND_BASES = ("measured", "tpm", "measured+attester-reported")',
                                           'TPM_BOUND_BASES = ("measured", "tpm", "measured+attester-reported", "runtime")')),
    ("the basis is not read", crit("            elif not (isinstance(basis, str) and basis in cr.bases):", "            elif False:")),
    ("the state is not read", crit("            if not (isinstance(status, str) and status in cr.allowed):",
                                   "            if not isinstance(status, str):")),
    ("a state is read without its case", crit("            if not (isinstance(status, str) and status in cr.allowed):",
                                              "            if not (isinstance(status, str) and status.lower() in cr.allowed):")),
    ("a check that is twice in the result counts", crit("        if len(found) != 1:", "        if not found:")),
    ("a virtual TPM gives met", crit('    state = "not_met" if missing else "met_on_virtual_tpm" if virtual else "met"',
                                     '    state = "not_met" if missing else "met"')),
    ("a missing criterion gives met_on_virtual_tpm", crit('    state = "not_met" if missing else "met_on_virtual_tpm" if virtual else "met"',
                                                          '    state = "met_on_virtual_tpm" if missing else "met_on_virtual_tpm" if virtual else "met"')),
    ("what is not a list breaks the judgement", crit("    for c in checks if isinstance(checks, list) else []:", "    for c in checks or []:")),
    ("a reason shows the whole value", crit("    return text if len(text) <= SHOWN else text[:SHOWN - 3] + \"...\"", "    return text")),
    ("no reasons", crit("        reasons.append(f\"{cr.check} {reason}\")", "        pass")),
    ("the verifier signs no baseline", [(SVC, '"hardware_trust": trust, **baseline.verdicts([c.to_dict() for c in checks])},',
                                         '"hardware_trust": trust},')]),
    ("the verifier judges the baseline before TPM-1 knows the policy's physical rule",
     [(SVC, '"hardware_trust": trust, **baseline.verdicts([c.to_dict() for c in checks])},',
       '"hardware_trust": trust, **baseline.verdicts([dict(c.to_dict(), status="pass") if c.id == "TPM-1" else c.to_dict() for c in checks])},')]),
    ("verify-result trusts the signed state alone", [(CLI, '    own = baseline.judge(result.get("checks"), b)\n    if own["state"] != "met":',
                                                      '    own = baseline.judge(result.get("checks"), b)\n    if False:')]),
    ("verify-result takes met_on_virtual_tpm", [(CLI, SIGNED, '    if signed.get("state") not in ("met", "met_on_virtual_tpm"):'),
                                                (CLI, '    if own["state"] != "met":', '    if own["state"] == "not_met":')]),
    ("verify-result ignores the signed version", [(CLI, VERSION, '    if False:')]),
    ("verify-result takes true or 1.0 for 1 (RB-7)", [(CLI, VERSION, '    if signed_version != version:')]),
    ("verify-result takes a missing version (RB-9)", [(CLI, VERSION, '    if signed_version is not None and signed_version != version:')]),
    ("verify-result takes any hardware trust (RB-2)", [(CLI, '    if verdicts.get("hardware_trust") != "physical":', '    if False:')]),
    ("verify-result takes digits of any script", [(CLI, 'if not (isinstance(text, str) and re.fullmatch(r"[1-9][0-9]{0,3}", text)):',
                                                   'if not (isinstance(text, str) and re.fullmatch(r"[1-9]\\d{0,3}|\\d", text)):')]),
    ("tgos attest prints a verifier's escape bytes (RB-10)", [(CLI, '    return re.sub(r"[^A-Z0-9-]", "?", str(value)[:12])',
                                                              '    return str(value)[:12]')]),
    ("the signed note is empty (RB-9)", crit('), "TGOS baseline 1 (D-215): on one start', '), "" if True else "TGOS baseline 1 (D-215): on one start')),
    ("verify-result without a signed baseline judges the checks alone",
     [(CLI, "    if not isinstance(signed, dict):\n        return (", "    if not isinstance(signed, dict):\n        signed = {\"state\": \"met\", \"version\": version}\n    if False:\n        return (")]),
    ("verify-result takes a baseline it does not know as the newest it knows",
     [(CLI, "    if int(text) not in baseline.BASELINES:", "    if False:"),
      (CLI, "    b = baseline.BASELINES[version]", "    b = baseline.BASELINES.get(version, baseline.V1)")]),
    ("verify-result takes baseline 0", [(CLI, 'if not (isinstance(text, str) and re.fullmatch(r"[1-9][0-9]{0,3}", text)):',
                                         'if not (isinstance(text, str) and re.fullmatch(r"[0-9]{1,4}", text)):'),
                                        (CLI, "    if int(text) not in baseline.BASELINES:", "    if int(text) not in (0, *baseline.BASELINES) and False:"),
                                        (CLI, "    b = baseline.BASELINES[version]", "    b = baseline.BASELINES.get(version, baseline.V1)")]),
    ("verify-result does not ask for the baseline", [(CLI, "        if problem:\n            problems.append(problem)\n    return problems",
                                                      "        pass\n    return problems")]),
    ("verify-result names no baseline in what it required", [(CLI, '                + ([f"TGOS baseline {require_baseline} met"] if require_baseline is not None else []))',
                                                              "                )")]),
    ("tgos attest prints no baseline", [(CLI, "        for line in _baseline_lines(r):\n            print(line)\n", "")]),
    ("tgos attest hides what is missing", [(CLI, '                     + (f" (missing: {\', \'.join(_check_id(m) for m in missing[:20])})" if missing else ""))',
                                            "                     )")]),
]
TESTS = ["tests/test_baseline.py"]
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
