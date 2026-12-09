#!/usr/bin/env bash
# Live check (review, protocol lens, round 3): the reviewer's OWN `tgos verifier` (port 8095, own state dir) runs as a
# transient service capped at 4 GiB (MemoryMax, no swap) so the shared lab cannot be affected; an unauthenticated
# client sends 32 MiB JSON bodies (live_mem_client.py). Usage (tgos-lab, root): bash live_mem.sh
set -u
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
HERE=$REPO/evidence/fixes/round3/review/protocol
UNIT=r3review-protocol-verifier
STATE=/srv/tgos-lab/verifier-r3-review-protocol-mem
PORT=8095
systemctl stop $UNIT 2>/dev/null; systemctl reset-failed $UNIT 2>/dev/null
rm -rf "$STATE"
echo "# $(date -u +%FT%TZ) tgos $(PYTHONPATH=$REPO/src python3 -c 'import tgos; print(tgos.__version__)'), service.py sha256 $(sha256sum $REPO/src/tgos/verifier/service.py | cut -c1-16)"
systemd-run --quiet --unit=$UNIT -p MemoryMax=4G -p MemorySwapMax=0 -E PYTHONPATH=$REPO/src \
  python3 -m tgos verifier --host 127.0.0.1 --port $PORT --state "$STATE" \
  --trust-virtual /srv/tgos-lab/swtpm-ca/state/swtpm-localca-rootca-cert.pem \
  --trust-virtual-intermediate /srv/tgos-lab/swtpm-ca/state/issuercert.pem
for i in $(seq 50); do ss -ltn | grep -q "127.0.0.1:$PORT " && break; sleep 0.2; done
PID=$(systemctl show -p MainPID --value $UNIT)
echo "# verifier unit $UNIT pid $PID, MemoryMax=$(systemctl show -p MemoryMax --value $UNIT) (4 GiB), default --max-connections 16"
python3 "$HERE/live_mem_client.py" $PORT "$PID" 4
echo "# unit state after the test:"
systemctl show -p ActiveState -p SubState -p Result -p MainPID $UNIT | tr '\n' ' '; echo
journalctl -u $UNIT --no-pager -o cat 2>/dev/null | grep -iE "oom|killed|memory" | tail -5
journalctl -k --no-pager -o cat --since "-3 min" 2>/dev/null | grep -iE "out of memory|oom-kill|Killed process" | tail -3
systemctl stop $UNIT 2>/dev/null; systemctl reset-failed $UNIT 2>/dev/null
rm -rf "$STATE"
echo "# cleaned up: unit stopped/reset, state dir removed"
