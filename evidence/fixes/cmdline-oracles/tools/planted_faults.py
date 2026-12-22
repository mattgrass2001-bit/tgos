"""E-244: plant a fault in cmdline.systemd_split() in a copy of src/ and run systemd_oracle.py on it; the oracle must report
mismatches (review RV44-4). Usage: python3 -I planted_faults.py REPO [N_LINES] [SEED]"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(sys.argv[1]).resolve()
N, SEED = (sys.argv[2] if len(sys.argv) > 2 else "150"), (sys.argv[3] if len(sys.argv) > 3 else "7")
TOOL = Path(__file__).resolve().parent / "systemd_oracle.py"
FAULTS = {
    "a backslash escapes (a systemd without EXTRACT_RETAIN_ESCAPE)":
        ("def systemd_split(line: str, retain_escape: bool = True)", "def systemd_split(line: str, retain_escape: bool = False)"),
    "carriage return is not white space": ('SYSTEMD_WHITESPACE = " \\t\\n\\r"', 'SYSTEMD_WHITESPACE = " \\t\\n"'),
    "a quote opens only at the start of a word":
        ("            elif c in \"'\\\"\":\n                quote = c", "            elif c in \"'\\\"\" and not word:\n                quote = c"),
    "a newline inside an open quote is dropped (review RC-4)":
        ("            if quote:\n                if c == quote:",
         "            if quote:\n                if c == \"\\n\":\n                    i += 1\n                    continue\n                if c == quote:"),
}
caught = 0
for name, (old, new) in FAULTS.items():
    with tempfile.TemporaryDirectory() as tmp:
        shutil.copytree(REPO / "src", Path(tmp) / "src")
        f = Path(tmp) / "src/tgos/policy/cmdline.py"
        text = f.read_text()
        if text.count(old) != 1:
            print(f"STALE  {name}"); continue
        f.write_text(text.replace(old, new))
        r = subprocess.run([sys.executable, "-I", str(TOOL), tmp, N, SEED], capture_output=True, text=True, timeout=900)
        last = r.stdout.strip().splitlines()[-1:]
        ok = r.returncode == 1 and "MISMATCH" in r.stdout
        caught += ok
        print(("CAUGHT " if ok else "MISSED ") + name + f"  ({last[0] if last else r.stderr[-200:]})", flush=True)
print(f"{caught} of {len(FAULTS)} caught")
sys.exit(0 if caught == len(FAULTS) else 1)
