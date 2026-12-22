#!/bin/bash
# E-370 evidence: run holds_rawio() from a copy of tgos-measure-deployment.sh against a live process that has no
# CAP_SYS_RAWIO in any set and whose /proc status file changes length all the time (State flips between R and S), and
# count the reads that call it a holder. Usage: status_tear.sh SCRIPT [SECONDS]
set -u
script=$1 secs=${2:-10}
target='
import ctypes, os, sys, time
if sys.argv[1:] != ["run"]:
    ctypes.CDLL(None, use_errno=True).prctl(24, 17, 0, 0, 0)
    os.execv(sys.executable, [sys.executable, "-I", "-c", sys.argv[1], "run"])
while True:
    for _ in range(3000):
        pass
    time.sleep(0.0002)
'
python3 -I -c "$target" "$target" & pid=$!
sleep 0.5
grep '^Cap' "/proc/$pid/status"
defs=$(grep -E '^(CAP_SYS_RAWIO|NL|TAB)=' "$script"; sed -n '/^holds_rawio()/,/^}/p' "$script")
eval "$defs"
n=0 bad=0 end=$((SECONDS + secs))
while (( SECONDS < end )); do
    n=$((n + 1))
    holds_rawio "/proc/$pid/status" && bad=$((bad + 1))
done
kill "$pid"
echo "$script: $bad of $n reads counted the process as holding CAP_SYS_RAWIO"
