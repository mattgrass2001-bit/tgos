#!/usr/bin/env bash
# diff-system S1 live (round-4 reviewer), ADAPTED by the round-4b protocol engineer: A = my private tree (pre-r4b snapshot
# + only my changed files, mktree.sh), B = the pre-round-4b snapshot (the round-4 code with DS-1). Port 8091, state
# /srv/tgos-lab/verifier-r4b-protocol-*; never tgos-verifier.service. Otherwise unchanged.
# tgos-verifier.service. Runs the current tree (A) and the pre-round-4 snapshot (B) with the same client phases.
# usage: s1_live.sh [PHASES_A] [PHASES_B]
set -u
REPO=/srv/tgos-lab/repo
SNAP=/srv/tgos-lab/snap/pre-r4b-20261204
TREE=${TREE:-/srv/tgos-lab/r4b-protocol/tree}
D=$REPO/evidence/fixes/round4b/protocol
PORT=${PORT:-8091}
CA=/srv/tgos-lab/swtpm-ca/state
PH_A=${1:-session1,session4,evidence256k}
PH_B=${2:-session1,session4,evidence256k}

run_tree() {   # $1 label, $2 src dir, $3 phases
  local label=$1 src=$2 phases=$3 state=/srv/tgos-lab/verifier-r4b-protocol-$1
  if ss -ltn "sport = :$PORT" | grep -q LISTEN; then echo "port $PORT busy, abort"; return 1; fi
  rm -rf "$state"
  echo "################ $label: $src/tgos/verifier/service.py sha256 $(sha256sum "$src/tgos/verifier/service.py" | cut -c1-16)"
  PYTHONPATH=$src setsid python3 -m tgos verifier --host 127.0.0.1 --port "$PORT" --state "$state" \
    --trust-virtual "$CA/swtpm-localca-rootca-cert.pem" --trust-virtual-intermediate "$CA/issuercert.pem" \
    >"$state.log" 2>&1 &
  local pid=$!
  for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && break; sleep 0.2; done
  echo "# verifier pid $pid ($(ps -o comm= -p $pid)), threads now $(ls /proc/$pid/task | wc -l)"
  python3 "$D/s1_live_client.py" "$PORT" "$phases"
  echo "# verifier CPU time used (utime+stime, s): $(awk '{printf "%.1f", ($14+$15)/100}' /proc/$pid/stat)"
  kill "$pid"; wait "$pid" 2>/dev/null
  echo "# verifier log tail:"; tail -n 5 "$state.log" | cut -c1-200
  rm -rf "$state" "$state.log"
}

echo "# $(date -u +%FT%TZ) $(python3 -V)"
run_tree A-r4b-fixed "$TREE/src" "$PH_A"
run_tree B-pre-r4b "$SNAP/src" "$PH_B"
