#!/usr/bin/env python3
"""Which published flaws a newer stable kernel fixes, and which of them sit in modules that a program can make the kernel load (E-478).

    python3 -I flaws.py VULNS MODULES CHANGELOG...

VULNS is a clone of https://git.kernel.org/pub/scm/linux/security/vulns.git (the kernel project's own CVE records), MODULES the folder /usr/lib/modules/<kernel> of an image, and
each CHANGELOG a file of https://cdn.kernel.org/pub/linux/kernel/v7.x/. A module counts for a flaw when the fix changes its source file, or for a protocol or file system with a
folder of its own, a file in that folder. So the table can name a module that a flaw does not touch; it is a list to read, not a verdict."""
import collections
import json
import re
import sys
from pathlib import Path

SHARED = ("net/core", "net/ipv4", "net/ipv6", "net/netfilter", "fs", "net/sched", "crypto")       # folders of many modules


def norm(s):
    return s.replace("-", "_")


vulns, folder, logs = Path(sys.argv[1]), Path(sys.argv[2]), [Path(p) for p in sys.argv[3:]]
cve_of = collections.defaultdict(list)
for f in (vulns / "cve/published").glob("*/CVE-*.sha1"):
    for sha in f.read_text().split():
        cve_of[sha[:40]].append(f.stem)

path, needs, soft = {}, {}, collections.defaultdict(list)
for line in (folder / "modules.dep").read_text().splitlines():
    a, b = line.split(":", 1)
    m = norm(Path(a).name.split(".ko")[0])
    path[m], needs[m] = a.removeprefix("kernel/").split(".ko")[0], [norm(Path(x).name.split(".ko")[0]) for x in b.split()]
for line in (folder / "modules.alias").read_text().splitlines():
    if line.startswith("alias ") and ":" not in line:
        soft[norm(line.split()[2])].append(line.split()[1])
brought_by = collections.defaultdict(set)
for m in soft:
    for d in [m, *needs.get(m, [])]:
        brought_by[d].add(m)
in_folder = collections.defaultdict(list)
for m, p in path.items():
    in_folder[p.rsplit("/", 1)[0]].append(m)

without_root = re.compile(r"unprivileged|local user|user ?(\+ ?net(work)? )?namespace|any user", re.I)
memory = re.compile(r"use.after.free|\bUAF\b|out.of.bounds|\bOOB\b|double.free|slab-|type confusion|corrupt|overflow", re.I)
table, plain = collections.defaultdict(list), []
for log in logs:
    commits = re.split(r"^commit (?=[0-9a-f]{40}$)", log.read_text(errors="replace"), flags=re.M)[1:]
    with_cve = 0
    for c in commits:
        up = re.search(r"commit ([0-9a-f]{40}) upstream|\[ Upstream commit ([0-9a-f]{40}) \]", c)
        cves = cve_of.get((up[1] or up[2]) if up else c[:40]) or cve_of.get(c[:40], [])
        if not cves:
            continue
        with_cve += 1
        title = next(x.strip() for x in c.split("\n\n", 1)[1].splitlines() if x.strip())
        if without_root.search(c) and memory.search(c):
            plain.append(f"{log.name[10:]:6} {cves[0]:16} {title}")
        record = json.loads(next((vulns / "cve/published").glob(f"*/{cves[0]}.json")).read_text())
        mods = set()
        for f in {f for a in record["containers"]["cna"]["affected"] for f in a.get("programFiles", []) if f.endswith(".c")}:
            d, m = f.rsplit("/", 1)[0], norm(f[:-2].rsplit("/", 1)[1])
            if m in path and path[m].rsplit("/", 1)[0] == d:
                mods.add(m)
            elif d.startswith(("net/", "fs/", "drivers/net/")) and d not in SHARED:
                mods |= set(in_folder.get(d, []))
        for m in mods & set(brought_by):
            table[m].append(cves[0])
    print(f"{log.name}: {len(commits)} commits, {with_cve} with a CVE")
print(f"\n{len(plain)} of them speak of a user without root, or of a namespace that such a user can make, and of a fault with memory:", *plain, sep="\n  ")
print("\nmodules with a fixed flaw that an alias without a colon loads: number of flaws, module, one alias (or the module that brings it), the CVEs")
for m, c in sorted(table.items(), key=lambda t: (-len(t[1]), t[0])):
    print(f"  {len(c):3} {m:28} {soft[m][0] if soft.get(m) else 'with ' + sorted(brought_by[m])[0]:44} {' '.join(x[9:] for x in c[:6])}{' ...' if len(c) > 6 else ''}")
