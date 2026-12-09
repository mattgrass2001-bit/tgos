"""Summary of dvr07_live.txt: per configuration the median of the boots (seconds since the kernel started) and the verdicts of
the boot snapshots. usage: python3 dvr07_summary.py dvr07_live.txt"""
import json
import re
import statistics
import sys

groups, label = {}, None
for line in open(sys.argv[1], encoding="utf-8"):
    if m := re.match(r"-- (\w+?)(?:\.\d+)?: boot ", line):
        label = m[1]
    elif line.startswith("  DATA ") and label:
        groups.setdefault(label, []).append(json.loads(line[7:]))
        label = None
NAMES = {"N0": "no plymouth, OLD unit", "N1": "no plymouth, NEW unit", "P0": "plymouth, OLD unit", "P1": "plymouth, NEW unit",
         "D1": "plymouth.enable=0, NEW unit", "M1": "plymouth-quit-wait masked, NEW unit"}


def med(rows, f):
    vals = [f(r) for r in rows if r["snapshot_start"]]
    return f"{statistics.median(vals):7.3f}" if vals else "      -"


print("\n=================== SUMMARY (medians, s)")
print(f"{'configuration':38} boots  snapshot start    snapshot start      multi-user.target  boot total  snapshot verdicts")
print(f"{'':38}        after basic.target after plymouth quit  reached            (systemd-analyze)")
for key, name in NAMES.items():
    rows = groups.get(key, [])
    if not rows:
        continue
    after_quit = med([r for r in rows if r["wait_end"]], lambda r: r["snapshot_start"] - r["wait_end"])
    print(f"{key} {name:35} {len(rows):5}  {med(rows, lambda r: r['snapshot_start'] - r['basic']):>14}    {after_quit:>14}      "
          f"{med(rows, lambda r: r['multi_user']):>14}     {med(rows, lambda r: r['total'] or 0):>10}  "
          + ", ".join(f"{v}/PM-2 {p} x{n}" for (v, p), n in sorted(
              {(r.get('verdict'), r.get('pm2')): sum((x.get('verdict'), x.get('pm2')) == (r.get('verdict'), r.get('pm2'))
                                                     for x in rows) for r in rows}.items(), key=str)))
