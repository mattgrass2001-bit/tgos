"""Reviewer's own planted faults (not the record's 23 'undo one part of the fix' mutants). Each one is applied to a copy of
the review tree's src/ (with data/), then tests/test_audit_verifier.py runs against it; for a fault that file misses, the
whole tests/ suite and the reviewer's tests run too.
Run from the repository root:  python3 evidence/audit-2026-12-15/review/verifier/my_mutants.py [names...]
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVIEW = HERE.parents[3]                       # the repository root
WORK = Path(tempfile.mkdtemp(prefix="tgos-review-mut-"))

Q, SV, ST, EV, CLI = ("src/tgos/tpm/quote.py", "src/tgos/verifier/service.py", "src/tgos/tpm/structures.py",
                      "src/tgos/evidence.py", "src/tgos/cli.py")
MUTANTS = {
    "A split one value late": [(Q, 'before.update(b"".join(values[:at]))\n    after = b"".join(values[at:])',
                                'before.update(b"".join(values[:at + 1]))\n    after = b"".join(values[at + 1:])')],
    "B last match, not the first (shortest prefix)": [
        (Q, "        if hmac.compare_digest(h.digest(), attest.pcr_digest):\n            return k\n    return None",
         "        if hmac.compare_digest(h.digest(), attest.pcr_digest):\n            found = k\n"
         "    return locals().get('found')")],
    "C digest algorithm ignored (always SHA-256)": [(Q, "before = hashlib.new(hash_name(digest_alg))",
                                                    'before = hashlib.new("sha256")')],
    "D size check of the other PCR values dropped (review tpm-3 back)": [
        (Q, "            if size is None or len(bank[p]) != size:\n", "            if size is None:\n")],
    "E NaN/Infinity literals accepted": [(EV, "parse_float=_finite_number,\n                          parse_constant=_no_constant)",
                                          "parse_float=_finite_number)")],
    "F unusable PCR value treated as reset state": [(SV, "    except (KeyError, s.TPMParseError):  # another PCR value is unusable: verify_quote reports it\n        bound = None",
                                                     "    except (KeyError, s.TPMParseError):  # another PCR value is unusable: verify_quote reports it\n        bound = 0")],
    "G parser refuses sizeofSelect 3 (honest)": [(ST, "if size > PCR_SELECT_MAX:", "if size >= PCR_SELECT_MAX:")],
    "H usable-bank difference reversed": [(Q, "unusable = sorted(selected - set(usable_banks))",
                                           "unusable = sorted(set(usable_banks) - selected)")],
    "I left-out PCR matched by index only (bank ignored)": [(Q, "if left_out == (sel.hash, p):",
                                                            "if left_out is not None and left_out[1] == p:")],
    "J saved result read leniently again": [(CLI, "data = strict_json_loads(latest.read_bytes())",
                                             "data = json.loads(latest.read_bytes())")],
}


def run(src: Path, *paths: str) -> tuple[int, str]:
    p = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=no", *paths], cwd=REVIEW,
                       capture_output=True, text=True, env=dict(os.environ, PYTHONPATH=str(src)), timeout=1800)
    lines = p.stdout.strip().splitlines() or ["?"]
    failed = [ln.split(" ")[1].split("::")[-1] for ln in lines if ln.startswith("FAILED ")]
    return p.returncode, lines[-1] + (f" (first: {failed[0]})" if failed else "")


def main(names):
    for name in names or MUTANTS:
        d = WORK / name.split()[0]
        shutil.rmtree(d, ignore_errors=True)
        shutil.copytree(REVIEW / "src", d / "src")
        shutil.copytree(REVIEW / "data", d / "data")
        for rel, old, new in MUTANTS[name]:
            f = d / rel
            text = f.read_text()
            assert text.count(old) == 1, (name, rel, text.count(old))
            f.write_text(text.replace(old, new))
        rc, last = run(d / "src", "tests/test_audit_verifier.py")
        line = f"{'CAUGHT' if rc else 'MISSED'} by test_audit_verifier.py: {name}: {last}"
        if not rc:
            rc2, last2 = run(d / "src", "tests/", "bench/tests/")
            line += f"\n    whole suite: {'CAUGHT' if rc2 else 'MISSED'}: {last2}"
            rc3, last3 = run(d / "src", str(HERE / "test_rv_equivalence.py"),
                             str(HERE / "test_rv_bind_old_vs_new.py"))
            line += f"\n    reviewer equivalence tests: {'CAUGHT' if rc3 else 'MISSED'}: {last3}"
        print(line, flush=True)


if __name__ == "__main__":
    main(sys.argv[1:])
