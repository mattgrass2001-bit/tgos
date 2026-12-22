#!/usr/bin/python3 -I
"""What systemd-coredump did with each crash of crash-hog.py in a gameperf group folder (E-117).

usage: collect-dumps.py RESULTS_DIR   (the folder gameperf.py wrote, for example out/gameperf-results/crash-vkcube)
For each run it reads the crash-hog pid from run.json's output tail, then from the journal: the time the kernel handed the crash
to systemd-coredump, the time the core was written, the service's own account (CPU time, wall time, memory peak), whether the
core was cut (COREDUMP_TRUNCATED=1), and the core's size on disk and unpacked. Prints a table; no host or user names. The pattern for the core limit was `(\\S+)` when dumps.md was made, which kept a ';' after
the value; it was fixed afterwards, and the ';' was taken out of dumps.md by hand.
"""
import glob
import json
import os
import re
import subprocess
import sys

root = sys.argv[1]


def journal(*args):
    r = subprocess.run(["journalctl", "--no-pager", *args], capture_output=True, text=True)
    return r.stdout


rows = []
for rj in sorted(glob.glob(f"{root}/*/runs/run-*/run.json")):
    d = json.load(open(rj))
    variant = rj.split("/")[-4]
    tail = "\n".join(d.get("output_tail") or [])
    m = re.search(r"crash-hog pid (\d+): ([\d.]+) GiB written in ([\d.]+) s, core limit ([^;\s]+)", tail)
    row = {"variant": variant, "run": rj.split("/")[-2], "started": d["started"][11:19],
           "hitch_events": d["metrics"]["hitch_events"], "max_ms": round(d["metrics"]["max_ms"], 2),
           "fps_1pct_low": round(d["metrics"]["fps_1pct_low"], 1)}
    if m:
        pid = m.group(1)
        row.update(pid=pid, gib=m.group(2), limit=m.group(4))
        v = journal("-o", "verbose", f"COREDUMP_PID={pid}")
        row["truncated"] = "COREDUMP_TRUNCATED=1" in v
        fn = re.search(r"COREDUMP_FILENAME=(\S+)", v)
        lines = journal("-o", "short-unix", "--since", "-2h", "-t", "systemd-coredump").splitlines()
        start = [l for l in lines if f"Process {pid} " in l and "processing" in l]
        done = [l for l in lines if f"Process {pid} " in l and "dumped core" in l]
        if start and done:
            row["dump_s"] = round(float(done[0].split()[0]) - float(start[0].split()[0]), 2)
        units = journal("-o", "short-unix", "--since", "-2h", "_PID=1", "-g", "systemd-coredump@.*Consumed").splitlines()
        if start:
            t0 = float(start[0].split()[0])
            later = [l for l in units if float(l.split()[0]) >= t0]
            if later:
                c = re.search(r"Consumed (.+?) CPU time over (.+?) wall clock time, (.+?) memory peak", later[0])
                if c:
                    row.update(cpu=c.group(1), wall=c.group(2), mem_peak=c.group(3))
        if fn and os.path.exists(fn.group(1)):
            row["on_disk_mib"] = round(os.path.getsize(fn.group(1)) / 2**20, 1)
            z = subprocess.run(f"zstd -dc '{fn.group(1)}' | wc -c", shell=True, capture_output=True, text=True)
            row["unpacked_gib"] = round(int(z.stdout.strip() or 0) / 2**30, 3)
    rows.append(row)
keys = ["variant", "run", "started", "pid", "limit", "truncated", "dump_s", "cpu", "wall", "mem_peak", "on_disk_mib",
        "unpacked_gib", "hitch_events", "max_ms", "fps_1pct_low"]
print("| " + " | ".join(keys) + " |")
print("|" + "---|" * len(keys))
for r in sorted(rows, key=lambda r: r["started"]):
    print("| " + " | ".join(str(r.get(k, "-")) for k in keys) + " |")
