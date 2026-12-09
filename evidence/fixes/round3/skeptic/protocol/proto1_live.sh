#!/usr/bin/env bash
# Skeptic (round 3, PROTO-1): live memory behaviour of MY OWN `tgos verifier` (port 8094, own state dir) under the
# reviewer's unauthenticated nested-list JSON bodies. The verifier runs as a transient unit capped at MemoryMax=4G with
# no swap, so nothing outside its cgroup can be affected. tgos-verifier.service (8080) is never touched.
# usage (tgos-lab, root): bash proto1_live.sh
set -u
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
HERE=$REPO/evidence/fixes/round3/skeptic/protocol
UNIT=r3skeptic-proto1-verifier
STATE=/srv/tgos-lab/verifier-r3-skeptic-proto
PORT=8094
CAP=4G
CG=/sys/fs/cgroup/system.slice/$UNIT.service

if ss -ltn | grep -q "127.0.0.1:$PORT "; then echo "port $PORT busy - abort"; exit 1; fi
echo "# $(date -u +%FT%TZ) tgos $(PYTHONPATH=$REPO/src python3 -c 'import tgos; print(tgos.__version__)'), service.py sha256 $(sha256sum $REPO/src/tgos/verifier/service.py | cut -c1-16), python $(python3 -c 'import sys; print(sys.version.split()[0], "GIL" if getattr(sys, "_is_gil_enabled", lambda: True)() else "free-threaded")')"
echo "# host before: $(free -m | awk '/Mem:/{print "MemTotal " $2 " MiB, available " $7 " MiB"}')"

start() {
  systemctl stop $UNIT 2>/dev/null; systemctl reset-failed $UNIT 2>/dev/null
  rm -rf "$STATE"
  systemd-run --quiet --unit=$UNIT -p MemoryMax=$CAP -p MemorySwapMax=0 -E PYTHONPATH=$REPO/src \
    python3 -m tgos verifier --host 127.0.0.1 --port $PORT --state "$STATE" \
    --trust-virtual /srv/tgos-lab/swtpm-ca/state/swtpm-localca-rootca-cert.pem \
    --trust-virtual-intermediate /srv/tgos-lab/swtpm-ca/state/issuercert.pem
  for _ in $(seq 50); do ss -ltn | grep -q "127.0.0.1:$PORT " && break; sleep 0.2; done
  PID=$(systemctl show -p MainPID --value $UNIT)
  echo "# verifier $UNIT pid $PID up (MemoryMax=$(systemctl show -p MemoryMax --value $UNIT), MemorySwapMax=0, default --max-connections 16)"
}
ensure_up() { systemctl is-active -q $UNIT || { echo "# verifier is DOWN ($(systemctl show -p Result --value $UNIT)); restarting"; start; }; }
cg() { echo "#   cgroup: memory.peak $(( $(cat $CG/memory.peak 2>/dev/null || echo 0) / 1048576 )) MiB; $(tr '\n' ' ' < $CG/memory.events 2>/dev/null); unit $(systemctl show -p ActiveState -p Result $UNIT | tr '\n' ' ')"; }

start
echo; echo "## P1: one 4 MiB body (per-body cost at 4 MiB)"
python3 "$HERE/proto1_live_client.py" $PORT "$PID" 4 1 2; cg
ensure_up
echo; echo "## P2: 16 concurrent 4 MiB bodies (does the peak scale x16?)"
python3 "$HERE/proto1_live_client.py" $PORT "$PID" 4 16 3; cg
ensure_up
echo; echo "## P3: one 32 MiB body"
python3 "$HERE/proto1_live_client.py" $PORT "$PID" 32 1 1; cg
ensure_up
echo; echo "## P4: 16 concurrent 32 MiB bodies (reviewer's scenario; cap 4 GiB)"
python3 "$HERE/proto1_live_client.py" $PORT "$PID" 32 16 1; cg
echo; echo "# kernel OOM messages for this unit (last 3 min):"
journalctl -k --no-pager -o cat --since "-3 min" 2>/dev/null | grep -iE "oom-kill|Killed process|memory cgroup out of memory" | grep -i "$UNIT\|python3" | tail -4
echo "# verifier audit (refusals) count: $(grep -c '"refused"' $STATE/audit.jsonl 2>/dev/null)"
systemctl stop $UNIT 2>/dev/null; systemctl reset-failed $UNIT 2>/dev/null
rm -rf "$STATE"
echo "# host after: $(free -m | awk '/Mem:/{print "available " $7 " MiB"}'); cleaned up: unit stopped/reset, state dir removed"
