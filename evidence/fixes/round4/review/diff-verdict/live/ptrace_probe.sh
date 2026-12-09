#!/usr/bin/bash
# diff-verdict live (guest): an UNPRIVILEGED user reads the memory of another of its processes that is NOT its
# descendant (/proc/PID/mem needs PTRACE_MODE_ATTACH: Yama scope 1 refuses it, scope 0 allows it).
# Run as the unprivileged user: bash ptrace_probe.sh
set -u
setsid -f python3 -c 'import time; secret = b"GAME-SECRET-" + b"4242" * 4; time.sleep(120)' </dev/null >/dev/null 2>&1
sleep 1
pid=$(pgrep -n -u "$(id -u)" -f 'GAME-SECRET' || true)
echo "user $(id -un), ptrace_scope=$(cat /proc/sys/kernel/yama/ptrace_scope); victim pid $pid (parent $(awk '{print $4}' /proc/$pid/stat), not a descendant of this shell $$)"
python3 - "$pid" <<'PY'
import sys
pid = sys.argv[1]
maps = [l.split() for l in open(f"/proc/{pid}/maps")]
try:
    with open(f"/proc/{pid}/mem", "rb", buffering=0) as mem:
        found = False
        for m in maps:
            if not m[1].startswith("rw") or (len(m) > 5 and m[5].startswith("[v")):
                continue
            lo, hi = (int(x, 16) for x in m[0].split("-"))
            try:
                mem.seek(lo)
                data = mem.read(min(hi - lo, 1 << 22))
            except OSError:
                continue
            if b"GAME-SECRET-4242" in data:
                found = True
                break
        print("read /proc/%s/mem: OK - %s" % (pid, "found the victim's secret in its heap" if found else "readable"))
except PermissionError as e:
    print(f"read /proc/{pid}/mem: REFUSED ({e.strerror})")
PY
pkill -u "$(id -u)" -f 'GAME-SECRET' || true
