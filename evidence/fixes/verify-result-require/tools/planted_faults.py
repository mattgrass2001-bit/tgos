"""Planted faults for `tgos verify-result --require-met/--require-pass` (E-261): each must make
tests/test_verify_result_require.py fail. Run from the repository's root:
python3 evidence/fixes/verify-result-require/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
CLI = ROOT / "src/tgos/cli.py"
FAULTS = [
    ("attester-reported counts as bound", 'TPM_BOUND_BASES = ("measured", "tpm", "measured+attester-reported")',
     'TPM_BOUND_BASES = ("measured", "tpm", "measured+attester-reported", "attester-reported")'),
    ("basis not read", "        elif basis not in TPM_BOUND_BASES:", "        elif False:"),
    ("met on any trust", 'if state != "met" or trust != "physical":', 'if state != "met":'),
    ("met on a virtual TPM", 'if state != "met" or trust != "physical":',
     'if state not in ("met", "met_on_virtual_tpm"):'),
    ("a duplicate counts", "        if len(found) != 1:", "        if not found:"),
    ("warn counts as pass", '        if status != "pass":', '        if status not in ("pass", "warn"):'),
    ("n/a counts as pass", '        if status != "pass":', '        if status not in ("pass", "n/a"):'),
    ("status compared without case", '        if status != "pass":', '        if str(status).strip().lower() != "pass":'),
    ("requirements not applied", "    problems += _requirement_problems(r, args.require_met, require_pass)\n", ""),
    ("--require-met ignored", "    if require_met:\n", "    if False:\n"),
    ("ids not checked", "            if not CHECK_ID.fullmatch(cid):", "            if False:"),
    ("an id prefix is enough", "            if not CHECK_ID.fullmatch(cid):", "            if not CHECK_ID.match(cid):"),
    ("an id compared without case", 'c.get("id") == cid]', 'str(c.get("id")).upper() == cid.upper()]'),
    ("no note on the TPM (RR-1)", '{lifetime_text}{unbound}{tpm_note}; ', '{lifetime_text}{unbound}; '),
    ("file text not cut (RR-3)", "    return text if len(text) <= 40 else text[:37] + \"...\"", "    return text"),
]
orig = CLI.read_text()
caught = 0
try:
    for name, old, new in FAULTS:
        assert orig.count(old) == 1, name
        CLI.write_text(orig.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
                            "tests/test_verify_result_require.py"], cwd=ROOT,
                           env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
        ok = r.returncode != 0
        caught += ok
        first = [l for l in r.stdout.splitlines() if l.startswith("FAILED")][:1]
        print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:120] if first else ''}")
finally:
    CLI.write_text(orig)
print(f"{caught}/{len(FAULTS)} planted faults caught")
