"""What the script of E-560 did: it keeps every line of a journal in memory as a Python object, without a limit. The lines are made here.

  journal_hog.py [MIB_PER_SECOND]      default 220, as on that day; it ends only when something ends it
"""
import json
import sys
import time

rate = float(sys.argv[1]) if len(sys.argv) > 1 else 220
rows, t0, n = [], time.monotonic(), 0
statm = open("/proc/self/statm")
while True:
    for _ in range(500):
        n += 1
        rows.append(json.loads(json.dumps({
            "__CURSOR": f"s={n:032x};i={n:x};b={n * 7:032x};m={n * 13:x};t={n * 17:x};x={n * 31:016x}", "__REALTIME_TIMESTAMP": str(1766000000000000 + n * 977), "_PID": str(n % 40000),
            "_SYSTEMD_USER_UNIT": "app-steam@autostart.service", "_SYSTEMD_CGROUP": f"/user.slice/user-1000.slice/user@1000.service/app.slice/app-{n % 900}.scope", "_COMM": f"program-{n % 300}",
            "_CMDLINE": f"/usr/lib/program-{n % 300} --type=renderer --lang=en-US --id={n}", "SYSLOG_IDENTIFIER": f"program-{n % 300}", "_BOOT_ID": f"{n % 9:032x}", "PRIORITY": "6",
            "MESSAGE": f"EGL Driver message (Error) eglGetMscRateANGLE: glXGetMscRateOML failed. {n}"})))
    statm.seek(0)
    has = int(statm.read().split()[0]) / 256                                              # MiB of address space: with what lies in the swap
    ahead = has / rate - (time.monotonic() - t0)
    if ahead > 0:
        time.sleep(min(ahead, 0.2))
