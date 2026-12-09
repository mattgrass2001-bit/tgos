"""M1: is every listed build's "pcr14_log" (data/reference/shim-allowlist.json, read from the BINARY's
mok_state_variable_data[] by tools/refvalues.py add-pcr14) what the upstream SOURCE of that shim version says?

For each entry: the shim version its SBAT section names -> rhboot/shim <version> mok.c (fetch_sources*.log) -> the entries of
mok_state_variable_data[] whose flags include MOK_VARIABLE_LOG and whose .pcr is 14, in table order. Then `refvalues.py verify`
per unpacked package root re-reads the binaries that are still in the lab. usage: python3 -B pcr14_log_crosscheck.py
"""
import json
import re
import subprocess
import sys
from pathlib import Path

REPO, SRC, KEYS = Path("/srv/tgos-lab/repo"), Path("/srv/tgos-lab/r4b-bootpath/src"), Path("/srv/tgos-lab/keys-src")


def source_order(version: str) -> list[str]:
    text = (SRC / f"shim-{version}_mok.c").read_text()
    table = re.split(r"struct mok_state_variable mok_state_variable(?:s|_data)\[\] = \{", text)[1].split("\n};", 1)[0]  # 15.4: ...s[]
    out = []
    for entry in re.split(r"\n\t\{", table):
        name = re.search(r'\.name8 = (?:"(\w+)"|(\w+))', entry)
        if name and "MOK_VARIABLE_LOG" in entry and re.search(r"\.pcr = 14\b", entry):
            out.append(name[1] or name[2])
    return out


entries = json.loads((REPO / "data/reference/shim-allowlist.json").read_text())["entries"]
print("shim version -> PCR 14 log order in the source:")
orders = {v: source_order(v) for v in ("15.4", "15.5", "15.6", "15.7", "15.8", "16.0", "16.1")}
for v, o in orders.items():
    print(f"  {v}: {', '.join(o)}")
bad = 0
print("\nlisted build (SBAT shim version) -> order recorded from its binary:")
for e in entries:
    vendor = next(line for line in e["sbat"].splitlines() if line.startswith("shim.")).split(",")
    version = re.match(r"\d+\.\d+", vendor[4])[0]
    ok = e.get("pcr14_log") == orders[version]
    bad += not ok
    print(f"  {'ok ' if ok else 'BAD'} {e['authenticode_sha256'][:12]} {e['distro']} {e['release']} {e['version']} (SBAT {vendor[0]} "
          f"{vendor[4]}): {len(e.get('pcr14_log') or [])} names")
print(f"{len(entries)} entries, {bad} differ from the source of their version")

print("\nre-reading the binaries in the lab (refvalues.py verify --root, PCR 14 problems only):")
seen, problems = 0, []
for root in sorted(KEYS.glob("*/*shim*/root")):
    r = subprocess.run([sys.executable, "-B", str(REPO / "tools/refvalues.py"), "verify", "--root", str(root)], capture_output=True, text=True)
    here = [f for e in entries for f in e["files"] if (root / f["path"].lstrip("/")).is_file()]
    seen += len(here)
    problems += [line for line in r.stdout.splitlines() if "pcr14" in line or "PCR 14" in line or "MOK state" in line]
print(f"{seen} listed file(s) found under {len(list(KEYS.glob('*/*shim*/root')))} package roots; PCR 14 problems: {problems or 'none'}")
