"""The engineer's 27 faults (evidence/fixes/real-pc/menu/tools/mutations.py) plus the prover's own, one at a time, against
tests/test_bootentries.py. usage: mutations-plus.py <engineer's mutations.py> <scratch tree>"""
import os, re, subprocess, sys
from pathlib import Path
src = Path(sys.argv[1]).read_text()
ns = {}
exec(src.split("ok = True")[0].replace("ROOT = Path(sys.argv[1])", f"ROOT = Path({sys.argv[2]!r})"), ns)
ROOT, SRC, UNIT, M = ns["ROOT"], ns["SRC"], ns["UNIT"], list(ns["M"])
MINE = [
    ("P1 the old block's menu time lost (set timeout=0)", 'f"  set timeout={MENU_SECONDS}",', '"  set timeout=0",'),
    ("P2 the key file is not fsynced", "                f.flush()\n                os.fsync(f.fileno())\n            os.replace(tmp, path)", "                f.flush()\n            os.replace(tmp, path)"),
    ("P3 the EFI directory is not fsynced", "        dfd = os.open(esp, os.O_RDONLY | os.O_DIRECTORY)\n        try:\n            os.fsync(dfd)", "        dfd = os.open(esp, os.O_RDONLY | os.O_DIRECTORY)\n        try:\n            pass"),
    ("P4 no wait at all for Esc (the steps flash past, then MokManager)", "\\tif ! sleep --interruptible {KEY_WAIT_SECONDS}; then", "\\tif true; then"),
    ("P5 the key file is written in place, not through a temporary file", "            with open(tmp, \"wb\") as f:", "            with open(path, \"wb\") as f:"),
    ("P6 boot unit: no WantsMountsFor", "WantsMountsFor=/boot/efi\nAfter=local-fs.target\n\n[Service]", "After=local-fs.target\n\n[Service]"),
]
BOOTUNIT = ROOT / "image/files/usr/lib/systemd/system/tgos-bootentries.service"
results = []
for name, old, new in (M + MINE if len(sys.argv) < 4 else [m for m in MINE if m[0].startswith(sys.argv[3])]):
    f = UNIT if name.startswith("unit") else (BOOTUNIT if name.startswith("P6") else SRC)
    text = f.read_text()
    if text.count(old) != 1:
        print(f"SKIP    {name}: pattern found {text.count(old)} times"); continue
    f.write_text(text.replace(old, new))
    try:
        r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_bootentries.py"], cwd=ROOT,
                           capture_output=True, text=True, env={**os.environ, "PYTHONPATH": "src", "PYTHONDONTWRITEBYTECODE": "1"})
    finally:
        f.write_text(text)
    failed = sorted(set(re.findall(r"^FAILED tests/test_bootentries\.py::(\w+)", r.stdout, re.M)))
    print(f"{'caught ' if failed else 'MISSED '} {name}: {', '.join(failed)[:150]}", flush=True)
