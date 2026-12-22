"""Planted faults for E-375 (D-133 part 3): each fault weakens the protected entry's IMA word, K-12's new openers or its
new limits, and must make the E-375 tests fail. Each text to change must occur once in its file.
Run from the repository's root: python3 evidence/ima-modules/e375/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
CONF, KM, CHK = "data/protected-kargs.conf", "src/tgos/policy/kernelmodules.py", "src/tgos/policy/checks.py"
WORD = "\nima_policy=critical_data\n"
FAULTS = [
    # the protected entry's word
    (CONF, "the word left out", WORD, "\n"),
    (CONF, "tcb instead of critical data", WORD, "\nima_policy=tcb\n"),
    (CONF, "tcb as well", WORD, "\nima_policy=critical_data|tcb\n"),
    (CONF, "the word twice", WORD, WORD + "ima_policy=critical_data\n"),
    (CONF, "the word after the marker", WORD + "# Marker", "\n# Marker"),
    (CONF, "another IMA word beside it", WORD, WORD + "ima_template=ima-buf\n"),
    # K-12's new openers
    (KM, "a written policy taken for any other buffer", "        elif name == POLICY_WRITTEN:\n",
     "        elif name == 'never':\n"),
    (KM, "kexec records taken for any other buffer", "        elif name in KEXEC_EVENTS:\n", "        elif name in ():\n"),
    (KM, "critical_data alone taken as an IMA word", '                t == "critical_data" for t in', '                t == "never" for t in'),
    # K-12's new limits (review RV75-1)
    (CHK, "Secure Boot not required", "    if not mb.secure_boot:\n        # Without Secure Boot",
     "    if False:\n        # Without Secure Boot"),
    (CHK, "a list without a module file passes", "    if not f.files_known:\n", "    if False:\n"),
]
TESTS = ["tests/test_ima_critical_data.py", "tests/test_kernel_modules.py", "tests/test_update_kargs.py",
         "tests/test_honest_machines.py"]
caught = 0
for rel, name, old, new in FAULTS:
    path = ROOT / rel
    orig = path.read_text()
    assert orig.count(old) == 1, f"{name}: the text to change must occur once in {rel}"
    try:
        path.write_text(orig.replace(old, new, 1))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x", *TESTS],
                           cwd=ROOT, env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
    finally:
        path.write_text(orig)
    ok = r.returncode != 0
    caught += ok
    first = [line for line in r.stdout.splitlines() if line.startswith("FAILED")][:1]
    print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:120] if first else ''}")
print(f"{caught}/{len(FAULTS)} planted faults caught")
