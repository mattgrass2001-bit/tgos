#!/usr/bin/python3
"""The kernel project's records of flaws (https://git.kernel.org/pub/scm/linux/security/vulns.git), counted by the folder under fs/ that a record names among its files.

    flaws-by-folder.py VULNS [FOLDER...]

Prints, for each folder, the records of 2026 and 2025, and at the end how many different records name one of FOLDER...
A record that names files of two file systems counts for both. A folder can hold several modules (fs/ocfs2: ocfs2, ocfs2_dlmfs and others).
"""
import collections
import json
import sys
from pathlib import Path

count, together, asked = collections.defaultdict(collections.Counter), collections.Counter(), set(sys.argv[2:])
for year in ("2026", "2025"):
    for record in sorted((Path(sys.argv[1]) / "cve/published" / year).glob("CVE-*.json")):
        text = record.read_text()
        if '"fs/' in text:
            files = {f for part in json.loads(text)["containers"]["cna"]["affected"] for f in part.get("programFiles", [])}
            folders = {f.split("/")[1] for f in files if f.startswith("fs/") and f.count("/") > 1}
            for folder in folders:
                count[folder][year] += 1
            together[year] += bool(folders & asked)
print("2026 2025")
for folder, n in sorted(count.items(), key=lambda c: (-sum(c[1].values()), c[0])):
    print(f"{n['2026']:4} {n['2025']:4}  {folder}{'  closed' if folder in asked else ''}")
print(f"{together['2026']:4} {together['2025']:4}  different records in the folders marked closed")
