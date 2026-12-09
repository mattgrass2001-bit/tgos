#!/usr/bin/env bash
# Round 4 (PROTO-1), adapted from evidence/fixes/round3/skeptic/protocol/proto1_live.sh: the reviewers' unauthenticated
# JSON bursts against MY OWN verifier units (never tgos-verifier.service / port 8080), each capped like the lab unit:
#   A. the round-4 code, started by the round-4 lab/verifier-start.sh (MemoryMax=2G, MemorySwapMax=0, Restart=on-failure)
#      with VERIFIER_UNIT/VERIFIER_STATE pointing at a private unit and state directory;
#   B. the pre-round-4 code (frozen snapshot) under the SAME MemoryMax=2G/MemorySwapMax=0 (systemd-run directly: the
#      snapshot's verifier-start.sh would stop tgos-verifier.service and is never run), round-3 bursts only.
# usage (tgos-lab, root): bash proto1_live_r4.sh [PORT]   (default 8094; must be free)
set -u
PORT="${1:-8094}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NEW=/srv/tgos-lab/r4-protocol/tree          # snapshot + the protocol engineer's files (mktree.sh)
OLD=/srv/tgos-lab/snap/pre-r4-20261203
UNIT=r4protocol-verifier
STATE=/srv/tgos-lab/verifier-r4-protocol
CA=/srv/tgos-lab/swtpm-ca/state
CG=/sys/fs/cgroup/system.slice/$UNIT.service

busy() { ss -ltn | grep -q "127.0.0.1:$PORT "; }
if busy; then echo "port $PORT busy - abort"; exit 1; fi
stop() { systemctl stop "$UNIT.service" 2>/dev/null; systemctl reset-failed "$UNIT.service" 2>/dev/null; rm -rf "$STATE"; }
pid() { systemctl show -p MainPID --value "$UNIT.service"; }
echo "# $(date -u +%FT%TZ) host: $(free -m | awk '/Mem:/{print "MemTotal " $2 " MiB, available " $7 " MiB"}'); python $(python3 -c 'import sys; print(sys.version.split()[0])')"

A_START="$(date "+%F %T")"
echo; echo "################ A. round-4 code: $NEW (service.py sha256 $(sha256sum $NEW/src/tgos/verifier/service.py | cut -c1-16)), started by $NEW/lab/verifier-start.sh"
stop
VERIFIER_UNIT=$UNIT VERIFIER_STATE=$STATE bash "$NEW/lab/verifier-start.sh" "$PORT" >/dev/null 2>&1
for _ in $(seq 50); do busy && break; sleep 0.2; done
echo "# unit $UNIT: $(systemctl show -p MemoryMax -p MemorySwapMax -p Restart -p MainPID "$UNIT.service" | tr '\n' ' ')"
echo "# /v1/verifier limits: $(curl -fs "http://127.0.0.1:$PORT/v1/verifier" | python3 -c 'import json,sys; d=json.load(sys.stdin); print({k: d[k] for k in ("max_connections", "max_appraisals", "max_open_sessions", "max_body")})')"
python3 "$HERE/proto1_live_r4_client.py" "$PORT" "$(pid)" "$CG" sessions-1,sessions-16,evidence-16,shaped-16
echo "# unit after: $(systemctl show -p ActiveState -p Result -p NRestarts "$UNIT.service" | tr '\n' ' ')"
echo "# kernel OOM kills of this unit during A (journal since $A_START): $(journalctl -k --no-pager -o cat --since "$A_START" 2>/dev/null | grep -c "task_memcg=.*$UNIT")"
stop

B_START="$(date "+%F %T")"
echo; echo "################ B. pre-round-4 code: $OLD (service.py sha256 $(sha256sum $OLD/src/tgos/verifier/service.py | cut -c1-16)), same MemoryMax=2G"
systemd-run --quiet --unit="$UNIT" --collect -p MemoryMax=2G -p MemorySwapMax=0 -E PYTHONPATH="$OLD/src" \
  python3 -m tgos verifier --host 127.0.0.1 --port "$PORT" --state "$STATE" \
  --trust-virtual "$CA/swtpm-localca-rootca-cert.pem" --trust-virtual-intermediate "$CA/issuercert.pem"
for _ in $(seq 50); do busy && break; sleep 0.2; done
echo "# unit $UNIT: $(systemctl show -p MemoryMax -p MemorySwapMax -p MainPID "$UNIT.service" | tr '\n' ' ')"
python3 "$HERE/proto1_live_r4_client.py" "$PORT" "$(pid)" "$CG" sessions-1,sessions-16
echo "# unit after: $(systemctl show -p ActiveState -p Result "$UNIT.service" | tr '\n' ' ')"
echo "# kernel OOM kill messages for this unit since $B_START:"
journalctl -k --no-pager -o cat --since "$B_START" 2>/dev/null | grep -iE "oom-kill|Killed process" | grep -i "$UNIT\|python3" | tail -2 | cut -c1-220
stop
echo; echo "# $(date -u +%FT%TZ) cleaned up: unit stopped/reset, $STATE removed; host: $(free -m | awk '/Mem:/{print "available " $7 " MiB"}')"
