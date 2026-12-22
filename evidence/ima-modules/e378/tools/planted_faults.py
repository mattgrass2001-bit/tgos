"""Planted faults for E-378 (KI-136, K-12): each fault lets a renamed IMA template help K-12, and must make
test_ki136_a_renamed_entry_never_makes_k12_better fail. The run also says whether K-12's other tests catch the fault
without it. Each text to change must occur once in its file.
Run from the repository's root: python3 evidence/ima-modules/e378/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
KM = "src/tgos/policy/kernelmodules.py"
FAULTS = [
    (KM, "a buffer's digest not checked against its buffer", "        if hashlib.sha256(buf).digest() != digest:\n",
     "        if False:\n"),
    (KM, "an entry without a readable digest skipped", '            f.add_open(f"entry {e.index} has no readable digest ({exc})")\n',
     "            pass\n"),
]
NEW = "test_ki136_a_renamed_entry_never_makes_k12_better"
ENV = {"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"}


def run(*args):
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *args], cwd=ROOT, env=ENV,
                       capture_output=True, text=True)
    first = [line for line in r.stdout.splitlines() if line.startswith("FAILED")][:1]
    return r.returncode != 0, first[0][:140] if first else ""


caught = 0
for rel, name, old, new in FAULTS:
    path = ROOT / rel
    orig = path.read_text()
    assert orig.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
    try:
        path.write_text(orig.replace(old, new, 1))
        ok, first = run("tests/test_kernel_modules.py", "-k", NEW)
        others, other_first = run("tests/test_kernel_modules.py", "tests/test_ima_critical_data.py", "-k", f"not {NEW}") \
            if (ROOT / "tests/test_ima_critical_data.py").exists() else run("tests/test_kernel_modules.py", "-k", f"not {NEW}")
    finally:
        path.write_text(orig)
    caught += ok
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first}")
    print(f"    K-12's other tests: {'fail' if others else 'all pass'}  {other_first}")
print(f"{caught}/{len(FAULTS)} planted faults caught by the new test")
