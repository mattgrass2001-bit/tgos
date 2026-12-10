"""Replace the development PC's user name and network name in the project's text files before they are published.

usage: python -I tools/redact.py ROOT NETWORKNAME [--user NAME] [--write]

Without --write it only counts what it would change. The user name defaults to $USERNAME (Windows) or $USER (Linux). The user name
becomes "user" and the network name "lab-pc", ignoring case. Binary files are reported and never changed. Folders .git, release,
.pytest_cache and __pycache__ are skipped. Used on every new evidence folder before a commit (DEVELOPMENT.md, evidence/README.md).
"""
import argparse
import os
import pathlib
import re

ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
ap.add_argument("root", type=pathlib.Path)
ap.add_argument("host", help="the PC's network name (hostname)")
ap.add_argument("--user", default=os.environ.get("USERNAME") or os.environ.get("USER") or "")
ap.add_argument("--write", action="store_true")
a = ap.parse_args()
if len(a.user) < 3 or len(a.host) < 3:
    raise SystemExit("need a user name and a network name of at least 3 characters (a shorter one would match ordinary words)")
rx = [(re.compile(re.escape(a.user.encode()), re.I), b"user"), (re.compile(re.escape(a.host.encode()), re.I), b"lab-pc")]
SKIP = {".git", "release", ".pytest_cache", "__pycache__"}
files = changed = hits = 0
where: dict[str, int] = {}
for d, sub, names in os.walk(a.root):
    sub[:] = [s for s in sub if s not in SKIP]
    for n in names:
        p = pathlib.Path(d, n)
        files += 1
        data = p.read_bytes()
        new, k = data, 0
        for r, to in rx:
            new, c = r.subn(to, new)
            k += c
        if not k:
            continue
        if b"\0" in data[:8000]:
            print("BINARY, not changed:", p.relative_to(a.root))
            continue
        changed += 1
        hits += k
        top = "/".join(p.relative_to(a.root).parts[:2])
        where[top] = where.get(top, 0) + 1
        if a.write:
            p.write_bytes(new)
print(f"{files} files read, {changed} with {hits} places {'changed' if a.write else 'to change'}: {where}")
