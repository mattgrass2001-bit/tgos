#!/usr/bin/env python3
"""How many published flaws each module had that a program can make the kernel load (E-480).

    python3 -I surface.py VULNS ROOT YEAR...

VULNS is a clone of https://git.kernel.org/pub/scm/linux/security/vulns.git (the kernel project's own CVE records), ROOT an image's root without TGOS's files in
usr/lib/modprobe.d. A record counts for a module when it names the module's own source file, one whose name begins with the module's (ip_vs_core.c is `ip_vs`), or a file in a
folder that holds only this module or has its name (net/sctp). A file that fits none of these counts for no module, so a number can be too low. The numbers say where flaws
are found, not which of them a program can use. "closed" are the modules of image/build/modules-check.py."""
import collections
import importlib.util
import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

spec = importlib.util.spec_from_file_location("check", Path(__file__).resolve().parents[4] / "image/build/modules-check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def record(path):
    named = {f for a in json.loads(path.read_text())["containers"]["cna"]["affected"] for f in a.get("programFiles", [])}
    return path.stem, path.parent.name, sorted(f for f in named if f.endswith((".c", ".h")))


def main():
    vulns, root, years = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:]
    kernel = check.kernels(root, check.config(root))[0]
    asked = {m for a, m in kernel.by_programs() if a != m}
    folder = next((root / "usr/lib/modules").iterdir())
    path = {check.module_name(line.split(":")[0]): line.split(":")[0].removeprefix("kernel/") for line in (folder / "modules.dep").read_text().splitlines()}
    here = collections.defaultdict(set)
    for m, p in path.items():
        here[str(Path(p).parent)].add(m)
    with ProcessPoolExecutor(4) as pool:
        records = list(pool.map(record, [p for y in years for p in sorted((vulns / "cve/published" / y).glob("CVE-*.json"))], chunksize=200))
    own = collections.defaultdict(set)
    for cve, year, files in records:
        for f in files:
            d, name = str(Path(f).parent), check.norm(Path(f).stem)
            while d not in here and d.count("/") > 1:                      # a folder without a module of its own belongs to the one above, but nothing belongs to all of fs/
                d = str(Path(d).parent)
            whole = check.norm(Path(d).name)
            begins = sorted((m for m in here[d] if name.startswith(m + "_")), key=len)
            alone = list(here[d]) if "/" in d and len(here[d]) == 1 else []
            if fits := [m for m in (name, f"{whole}_{name}", *begins[-1:], whole, *alone) if m in here[d]]:
                own[fits[0]].add((year, cve))
    count = lambda s, y: sum(year == y for year, _ in s)
    print(f"{len(asked)} modules that a program can ask for, {len(asked & set(check.CLOSED))} of them closed; records: " + ", ".join(f"{y}: {sum(r[1] == y for r in records)}" for y in years))
    print(" ".join(f"{y:>4}" for y in years))
    for m in sorted(asked | set(check.CLOSED), key=lambda m: ([-count(own[m], y) for y in years], m)):
        if own[m] or m in check.CLOSED:
            print(" ".join(f"{count(own[m], y):4}" for y in years), " closed " if m in check.CLOSED else "        ", m + ("" if m in asked else " (comes with another one)"), sep="")
    closed = set().union(*(own[m] for m in check.CLOSED), set())
    print("records of the closed modules, each counted once: " + ", ".join(f"{y}: {count(closed, y)}" for y in years))


if __name__ == "__main__":
    main()
