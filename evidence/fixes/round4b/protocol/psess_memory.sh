#!/usr/bin/env bash
# Round 4b protocol engineer: does the verifier's memory stay bounded (PROTO-1: 822 MiB computed in round 4, MemoryMax=2G)
# when clients keep sending full-size evidence? Adapted from evidence/fixes/round4/protocol/proto1_live_r4.sh: MY OWN
# verifier unit (r4bprotocol-verifier, port ${1:-8095}, never tgos-verifier.service), started by each tree's own
# lab/verifier-start.sh (MemoryMax=2G, MemorySwapMax=0). OLD = the pre-round-4b snapshot, NEW = my private tree (mktree.sh).
# One address is served on 8 connections only in NEW, so the clients use several addresses: this host's own non-loopback
# addresses (WSL, podman bridge) and 127.0.0.1, as the source of local connections to 127.0.0.1. Bodies: evidence-shaped
# JSON with a junk quote, 32 MiB minus 4 KiB (glibc's malloc keeps freed blocks of just that size, see
# service.give_freed_bodies_back()):
#   shaped-16          16 bodies from 2 addresses (8 each): all 16 connection slots buffer a full body
#   shaped-64, 6 x     64 of them from 4 addresses (16 each), six times: the slots are full and the others wait or are refused
# usage (tgos-lab, root): bash psess_memory.sh [PORT]
set -u
PORT="${1:-8095}"
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
OLD=/srv/tgos-lab/snap/pre-r4b-20261204
NEW=${TREE:-/srv/tgos-lab/r4b-protocol/tree}
UNIT=r4bprotocol-verifier
STATE=/srv/tgos-lab/verifier-r4b-protocol-mem
CG=/sys/fs/cgroup/system.slice/$UNIT.service
busy() { ss -ltn | grep -q "127.0.0.1:$PORT "; }
if busy; then echo "port $PORT busy - abort"; exit 1; fi
stop() { systemctl stop "$UNIT.service" 2>/dev/null; systemctl reset-failed "$UNIT.service" 2>/dev/null; rm -rf "$STATE"; }
# The lab has 8 GB for everything (/srv/tgos-lab/NOTICE) and this run needs up to 2 GB for half a minute: wait for room.
for _ in $(seq 120); do
  avail=$(awk '/^MemAvailable:/ {print int($2 / 1024)}' /proc/meminfo); (( avail >= 3000 )) && break
  echo "# waiting: only $avail MiB available"; sleep 10
done
echo "# $(date -u +%FT%TZ) $(python3 -V), $(rpm -q glibc.x86_64)"
for t in OLD NEW; do
  tree=${!t}; start="$(date "+%F %T")"
  echo; echo "################ $t: $tree (service.py sha256 $(sha256sum "$tree/src/tgos/verifier/service.py" | cut -c1-16))"
  stop
  VERIFIER_UNIT=$UNIT VERIFIER_STATE=$STATE bash "$tree/lab/verifier-start.sh" "$PORT" >/dev/null 2>&1
  for _ in $(seq 50); do busy && break; sleep 0.2; done
  echo "# unit: $(systemctl show -p MemoryMax -p MemorySwapMax -p MainPID "$UNIT.service" | tr '\n' ' ')"
  pid=$(systemctl show -p MainPID --value "$UNIT.service")
  python3 -B "$HERE/psess_memory_client.py" "$PORT" "$pid" "$CG" "$tree"
  echo "# unit after: $(systemctl show -p ActiveState -p Result -p NRestarts "$UNIT.service" | tr '\n' ' '); same PID: $([[ "$(systemctl show -p MainPID --value "$UNIT.service")" == "$pid" ]] && echo yes || echo NO)"
  echo "# kernel OOM kills of this unit (journal since $start): $(journalctl -k --no-pager -o cat --since "$start" 2>/dev/null | grep -c "task_memcg=.*$UNIT")"
  stop
done
