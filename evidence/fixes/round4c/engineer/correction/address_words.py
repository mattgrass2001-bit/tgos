#!/usr/bin/env python3
"""Which parameters of the TGOS kernel take a memory address? (correction pass, the class of COVER residual 1)

Names: every entry of the TGOS 7.3.5-ogc3.1 __setup and kernel_param tables (evidence/fixes/round4b/verdict/kernel_params.txt, read from vmlinux).
Text:  Linux v7.3.5 Documentation/admin-guide/kernel-parameters.txt (fetch_sources.log). Printed: every table name whose documentation speaks of an
address, a physical region or an offset, with the lines that do - the list memory_address_findings() and the review in address_words.txt rest on.
usage (tgos-lab): python3 address_words.py"""
import re
from pathlib import Path
REPO = next(p for p in Path(__file__).resolve().parents if (p / "evidence/fixes/round4b/verdict/kernel_params.txt").exists())
DOC = Path("/srv/tgos-lab/r4c-fix/src/linux-v7.3.5_Documentation_admin-guide_kernel-parameters.txt").read_text()
names = {ln.split("\t")[2].rstrip("=").replace("-", "_") for ln in (REPO / "evidence/fixes/round4b/verdict/kernel_params.txt").read_text().splitlines()
         if ln.count("\t") >= 3}
entries, cur = {}, None
for ln in DOC.splitlines():
    m = re.match(r"^\t([A-Za-z0-9_.\-]+)(=|\s|$)", ln)
    if m:
        cur = m.group(1).replace("-", "_")
        entries.setdefault(cur, [])
    if cur and ln.strip():
        entries[cur].append(ln.strip())
HIT = re.compile(r"address|\baddr\b|<addr|@|membase|physical mem|\bss\[|memory region|offset", re.I)
NOT = re.compile(r"ip.?address|mac.?address|email|@.*\.(org|com)|network address", re.I)
n = 0
for name in sorted(names & set(entries)):
    hits = [t for t in entries[name] if HIT.search(t) and not NOT.search(t)]
    if hits:
        n += 1
        print(f"{name}: " + " | ".join(h[:110] for h in hits[:4]))
print(f"# {len(names)} table names, {len(names & set(entries))} documented, {n} of them mention an address")
