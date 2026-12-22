#!/bin/bash
# Section 5.16 of the 1.0 edge cases: the dashboard is started 30 times at the same moment, in one session (Xvfb, a session bus, the real
# GTK 4). One window and one process should be left, and a start after that should hand over to it.
#   xvfb-run -a dbus-run-session -- evidence/edge-cases-1.0/tools/thirty_dashboards.sh [SRC]
src=${1:-$(cd "$(dirname "$0")/../../../src" && pwd)}
export PYTHONPATH=$src GTK_A11Y=none
pids=()
for _ in $(seq 30); do /usr/bin/python3.12 -m tgos.dashboard --no-auto-refresh 2>/dev/null & pids+=($!); done
sleep 25
alive=0; for p in "${pids[@]}"; do kill -0 "$p" 2>/dev/null && alive=$((alive + 1)); done
echo "30 starts: $alive process(es) left after 25 s"
start=$(date +%s.%N); timeout 20 /usr/bin/python3.12 -m tgos.dashboard --no-auto-refresh 2>/dev/null; rc=$?
echo "one more start: ended by itself with $rc after $(echo "$(date +%s.%N) - $start" | bc | cut -c1-4) s"
failed=0; for p in "${pids[@]}"; do kill -0 "$p" 2>/dev/null && continue; wait "$p" || failed=$((failed + 1)); done
echo "starts that ended with an error: $failed"
for p in "${pids[@]}"; do kill "$p" 2>/dev/null; done
exit 0
