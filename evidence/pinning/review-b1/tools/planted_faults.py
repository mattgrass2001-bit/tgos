"""Planted faults for RB1-1's fix in tgos-pcr-cap.sh (E-260): each must make tests/test_pin_initrd_scripts.py fail.
Run from the repository's root: python3 evidence/pinning/review-b1/tools/planted_faults.py ."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(sys.argv[1])
CAP = ROOT / "image/files/usr/lib/dracut/modules.d/99tgos-pin/tgos-pcr-cap.sh"
FAULTS = [
    ("raw line read again", 'case "$plain" in', 'case "$cmdline" in'),
    ("single quotes kept", "\\\"|\\'|\\\\) ;;", "\\\"|\\\\) ;;"),
    ("double quotes kept", "\\\"|\\'|\\\\) ;;", "\\'|\\\\) ;;"),
    ("backslashes kept", "\\\"|\\'|\\\\) ;;", "\\\"|\\') ;;"),
    ("only the first line read", 'while IFS= read -r line || [ -n "$line" ]; do cmdline="$cmdline $line"; done',
     'IFS= read -r line; cmdline=" $line"'),
    ("everything taken out", '*) plain="$plain$c" ;;', "*) ;;"),
    ("lenient with a TPM", 'if [ "$strict" = 1 ] && [ -e "$TPM2_TABLE" ]; then', "if false; then"),
    ("strict everywhere", "strict=0\n", "strict=1\n"),
]
orig = CAP.read_text()
caught = 0
try:
    for name, old, new in FAULTS:
        assert orig.count(old) == 1, name
        CAP.write_text(orig.replace(old, new))
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-x",
                            "tests/test_pin_initrd_scripts.py"], cwd=ROOT,
                           env={"PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1", "PATH": "/usr/bin:/bin"},
                           capture_output=True, text=True)
        ok = r.returncode != 0
        caught += ok
        first = [l for l in r.stdout.splitlines() if l.startswith("FAILED")][:1]
        print(f"{'CAUGHT' if ok else 'MISSED'}: {name}  {first[0][:120] if first else ''}")
finally:
    CAP.write_text(orig)
print(f"{caught}/{len(FAULTS)} planted faults caught")
