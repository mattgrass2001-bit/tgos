"""Match the module entries of TGOS's recorded IMA lists (tests/vectors/*/ima.bin) with the module files of a published
image (modules_scan.py's JSON lines). Run from the repository's root with PYTHONPATH=src."""
import json, sys
from pathlib import Path
from tgos.eventlog import ima
mods = [json.loads(l) for a in sys.argv[1:] for l in open(a)]
by_file = {m["file"]: m["path"] for m in mods}
by_plain = {m["plain"]: m["path"] for m in mods}
for v in sorted(Path("tests/vectors").iterdir()):
    p = v / "ima.bin"
    if not p.exists() or not v.name.startswith("tgos"):
        continue
    log = ima.parse(p.read_bytes())
    file_hit = plain_only = miss = 0
    misses = []
    for e in log.entries[1:]:
        algo, d = e.event_digest()
        h = d.hex()
        if h in by_file:
            file_hit += 1
        elif h in by_plain:
            plain_only += 1
        else:
            miss += 1; misses.append(e.name)
    print(f"{v.name}: {len(log.entries)} entries, first {log.entries[0].name!r}; of the other {len(log.entries) - 1}: "
          f"{file_hit} equal a module file's SHA-256, {plain_only} only a decompressed module's, {miss} neither"
          + (f" ({', '.join(misses[:5])})" if misses else ""))
