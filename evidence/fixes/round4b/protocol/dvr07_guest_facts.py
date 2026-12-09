"""Guest side of dvr07_live.sh: what happened on this boot, from systemd's own monotonic timestamps and /run/tgos.
Run as root in the VM:  python3 -B dvr07_guest_facts.py"""
import json
import re
import subprocess
from pathlib import Path


def sh(*a):
    return subprocess.run(a, capture_output=True, text=True).stdout.strip()


def unit(name):
    out = sh("systemctl", "show", name, "-p", "LoadState,ActiveState,SubState,Result,InactiveExitTimestampMonotonic,"
             "ActiveEnterTimestampMonotonic,ExecMainStartTimestampMonotonic,ExecMainExitTimestampMonotonic,"
             "InactiveEnterTimestampMonotonic")
    d = dict(line.split("=", 1) for line in out.splitlines() if "=" in line)
    return d, {k: int(v) / 1e6 for k, v in d.items() if k.endswith("Monotonic") and v.isdigit()}


cmd = Path("/proc/cmdline").read_text()
print("  cmdline: " + " ".join(re.findall(r"(?:tgos\.mode|plymouth\.enable|rd\.plymouth|rhgb|quiet)\S*", cmd)))
print(f"  plymouth package: {sh('rpm', '-q', 'plymouth')}; plymouthd running now: {sh('pgrep', '-x', 'plymouthd') or 'no'}")
times = {}
for name in ("plymouth-start.service", "plymouth-quit.service", "plymouth-quit-wait.service", "tgos-status.service",
             "multi-user.target"):
    d, t = unit(name)
    begin, main0, main1 = (t.get(k, 0) for k in ("InactiveExitTimestampMonotonic", "ExecMainStartTimestampMonotonic",
                                                 "ExecMainExitTimestampMonotonic"))
    active = t.get("ActiveEnterTimestampMonotonic", 0)
    times[name] = (begin, main0, main1, active)
    print(f"  {name:27} {d.get('LoadState', '?'):9} {d.get('ActiveState', '?'):10} {d.get('SubState', ''):8} "
          + (f"started {begin:7.3f} s  " if begin else "not started        ")
          + (f"process {main0:7.3f} - {main1:7.3f} s  " if main0 else "")
          + (f"active at {active:7.3f} s" if active and name.endswith(".target") else ""))
wait, snap = times["plymouth-quit-wait.service"], times["tgos-status.service"]
basic = unit("basic.target")[1].get("ActiveEnterTimestampMonotonic", 0)
total = re.search(r"= ([\d.]+)s", sh("systemd-analyze", "time"))
data = {"basic": basic, "snapshot_start": snap[1], "snapshot_end": snap[2], "wait_end": wait[2],
        "multi_user": times["multi-user.target"][3], "total": float(total[1]) if total else None}
if snap[1]:
    print(f"  basic.target (every service waits for it) active at {basic:.3f} s; the snapshot process started "
          f"{snap[1] - basic:+.3f} s after it")
    if wait[2]:
        print(f"  snapshot process started {snap[1] - wait[2]:+.3f} s relative to the end of `plymouth --wait`")
    print(f"  snapshot process ran for {snap[2] - snap[1]:.3f} s")
print(f"  systemd-analyze: {(sh('systemd-analyze', 'time').splitlines() or ['(not finished)'])[0]}")
jobs = sh("systemctl", "list-jobs", "--no-legend")
print(f"  pending jobs: {re.sub(r' +', ' ', jobs).replace(chr(10), '; ') or 'none'}")
try:
    h = json.loads(Path("/run/tgos/protected-hardening.json").read_text())
    print(f"  hardening result: {h.get('result')}; CAP_SYS_RAWIO holders recorded at the drop: "
          f"{[(x['pid'], x['comm']) for x in h.get('rawio_holders') or []]}")
except (OSError, ValueError) as exc:
    print(f"  hardening result: {exc}")
try:
    s = json.loads(Path("/run/tgos/status.json").read_text())
    up = s["meta"]["generated_at"] - int(next(x.split()[1] for x in Path("/proc/stat").read_text().splitlines()
                                              if x.startswith("btime")))
    pm2 = next(c for c in s["checks"] if c["id"] == "PM-2")
    data.update(verdict=s["verdict"]["state"], pm2=pm2["status"])
    print(f"  BOOT SNAPSHOT /run/tgos/status.json (written ~{up} s after boot): verdict {s['verdict']['state']} "
          f"failing {s['verdict']['failing']}")
    print(f"    PM-2 {pm2['status']}: {pm2['detail'][:330]}")
except (OSError, ValueError, KeyError, StopIteration) as exc:
    print(f"  BOOT SNAPSHOT: none ({type(exc).__name__}: {exc})")
print("  DATA " + json.dumps(data))
