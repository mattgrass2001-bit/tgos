"""Audit 2026-12-15, policy fixes, second round: plant faults and see whether tests/test_audit_policy.py and
tests/test_boot_path.py catch them. Runs the reviewer's 20 mutants (../review/policy/mutants.py, unchanged) and 5 more
in the second round's changes (R1 to R5 below), with the reviewer's run().

Usage, from the repository root:  python3 -I evidence/audit-2026-12-15/fixes/policy_review_mutants.py [TREE]
TREE (default .) is read only. Each mutant is a copy of TREE's src/ and data/ in a temporary directory that is removed
at the end.
"""
import importlib.util
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("review_mutants", HERE.parent / "review" / "policy" / "mutants.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

ROUND2 = {
    "R1-rp1-any-configuration-name": ("src/tgos/policy/measured.py",
        "            if v.name not in PCR7_CONFIGURATION:",
        "            if False and v.name not in PCR7_CONFIGURATION:"),
    "R2-rp1-mok-name-counts-as-firmware-configuration": ("src/tgos/policy/measured.py",
        'PCR7_CONFIGURATION = frozenset({"SecureBoot", "PK", "KEK", "db", "dbx", "dbt", "dbr"})',
        'PCR7_CONFIGURATION = frozenset({"SecureBoot", "PK", "KEK", "db", "dbx", "dbt", "dbr", "MokListRT"})'),
    "R3-rp1-sbatlevel-before-separator-allowed": ("src/tgos/policy/measured.py",
        "                if not separators.get(7):\n",
        "                if False:\n"),
    "R4-rp1-missing-separator-allowed": ("src/tgos/policy/measured.py",
        "    if not separators.get(7) and any(",
        "    if False and any("),
    "R5-rp2-no-cut": ("src/tgos/policy/measured.py",
        "    return text if len(text) <= limit else",
        "    return text if True else"),
}

if __name__ == "__main__":
    m.TREE = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    work = Path(tempfile.mkdtemp(prefix="tgos-mutants-"))
    m.WORK = work
    try:
        for name, (path, old, new) in {**m.MUTANTS, **ROUND2}.items():
            print(m.run(name, path, old, new), flush=True)
    finally:
        shutil.rmtree(work, ignore_errors=True)
