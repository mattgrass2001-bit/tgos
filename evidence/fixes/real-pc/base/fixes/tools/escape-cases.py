"""Run one udev-check.py on the escaped and case-free rule values (base F1 follow-up). Usage: escape-cases.py <udev-check.py> <scratch folder>"""
import importlib.util
import sys
from pathlib import Path

spec = importlib.util.spec_from_file_location("uc", sys.argv[1])
uc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(uc)
CASES = [
    'KERNEL==e"uh\\x69d", MODE="0666"',
    'KERNEL==e"\\165input", MODE=e"0\\x3666"',
    'KERNEL==ie"UH\\x49D", MODE="0666"',
    'KERNEL==ei"UINPUT", MODE="0666"',
    'KERNEL==i"UHID", MODE="0666"',
    'KERNEL==e"uhid", MODE="0600"',
]
for n, rule in enumerate(CASES):
    root = Path(sys.argv[2]) / str(n)
    (root / "usr/lib/udev/rules.d").mkdir(parents=True, exist_ok=True)
    (root / "usr/lib/udev/hwdb.d").mkdir(parents=True, exist_ok=True)
    (root / "usr/lib/udev/hwdb.d/1.hwdb").write_text("x:*\n A=1\n")
    (root / "usr/lib/udev/rules.d/70-new.rules").write_text(rule + "\n")
    found = uc.check(root)
    print(f"{rule}\n  -> {'REFUSED: ' + '; '.join(found) if found else 'passed'}")
