#!/usr/bin/python3
"""Summarize the case logs of runcases.sh: for each case, what udev-check.py said and what the real udev, systemd-udevd or systemd-tmpfiles did.

usage: summary.py LOGDIR CASES...   (CASES: the case files, for the order and the ids)
A case counts as MISSED if the real program changed a node, tagged one with uaccess, listed or ran a program, or tagged a static node, and the check passed it.
"""
import re
import sys
from pathlib import Path

logs, cases = Path(sys.argv[1]), sys.argv[2:]
ids = []
for c in cases:
    for line in Path(c).read_text().splitlines():
        if line and not line.startswith("#") and line.split("|")[0] not in ids:
            ids.append(line.split("|")[0])
missed = refused = 0
for i in ids:
    text = (logs / f"{i}.txt").read_text()
    head, _, real = text.partition("--- real\n")
    rc = int(re.search(r"--- udev-check.py exit (\d+)", head)[1])
    nodes = [l for l in re.findall(r"^(\d{3} \S+ \S+ \S+)$", real.split("=== nodes afterwards")[-1] if "=== nodes afterwards" in real else real, re.M)
             if not l.startswith("600 root root") and not l.startswith("600 0 0")]
    uaccess = []
    for block in real.split("=== udevadm test ")[1:]:
        if re.search(r"^(CURRENT_)?TAGS=.*:uaccess:", block, re.M):
            uaccess.append(block.split("\n")[0].rsplit("/", 1)[-1])
    run = re.findall(r"^run: '?(.*?)'?$", real, re.M) + re.findall(r"Starting '(.*?)'", real)
    static = re.findall(r"^static node tag: .*$", real, re.M)
    acted = bool(nodes or uaccess or run or static)
    verdict = "refused" if rc else "PASSED"
    missed += acted and not rc
    refused += bool(rc)
    first = next((l for l in head.splitlines() if l.startswith("udev-check:")), "exit 0")
    print(f"{i}: check {verdict} | real: nodes={nodes or '-'} uaccess={sorted(set(uaccess)) or '-'} run={sorted(set(run)) or '-'} static={static or '-'}")
    if rc:
        print(f"    {first[:200]}")
print(f"\n{len(ids)} cases: {refused} refused by udev-check.py, {len(ids) - refused} passed; MISSED (the real program acted, the check passed): {missed}")
