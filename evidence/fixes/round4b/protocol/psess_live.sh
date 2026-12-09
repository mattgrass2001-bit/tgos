#!/usr/bin/env bash
# Round 4b protocol engineer, P-SESS live: psess_live_client.py against MY OWN verifier (127.0.0.1:${PORT:-8092},
# state /srv/tgos-lab/verifier-r4b-protocol-psess-*), never tgos-verifier.service.
#   A = my private tree (pre-r4b snapshot + only my changed files, mktree.sh), B = the pre-round-4b snapshot.
# The client code (and its simulated TPMs) is the same for both; only the verifier differs.
# usage (tgos-lab, root): bash psess_live.sh
set -u
# The verifier counts all of 127.0.0.0/8 as ONE client, so the clients need real addresses: the script re-runs itself in a
# private network namespace whose loopback interface holds 198.18.0.0/16 (the benchmarking range, RFC 2544). The host's
# network is not touched, and no port of the host is used.
if [[ -z "${R4B_NETNS:-}" ]]; then exec unshare --net env R4B_NETNS=1 bash "${BASH_SOURCE[0]}" "$@"; fi
ip link set lo up && ip addr add 198.18.0.1/16 dev lo
SNAP=/srv/tgos-lab/snap/pre-r4b-20261204
TREE=${TREE:-/srv/tgos-lab/r4b-protocol/tree}
D=/srv/tgos-lab/repo/evidence/fixes/round4b/protocol
PORT=${PORT:-8092}
CA=/srv/tgos-lab/swtpm-ca/state

run_tree() {   # $1 label, $2 verifier src dir
  local label=$1 src=$2 state=/srv/tgos-lab/verifier-r4b-protocol-psess-$1
  if ss -ltn "sport = :$PORT" | grep -q LISTEN; then echo "port $PORT busy, abort"; return 1; fi
  rm -rf "$state"
  echo "################ $label: $src/tgos/verifier/service.py sha256 $(sha256sum "$src/tgos/verifier/service.py" | cut -c1-16)"
  PYTHONPATH=$src setsid python3 -B -m tgos verifier --host 127.0.0.1 --port "$PORT" --state "$state" \
    --trust-virtual "$CA/swtpm-localca-rootca-cert.pem" --trust-virtual-intermediate "$CA/issuercert.pem" \
    >"$state.log" 2>&1 &
  local pid=$!
  for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && break; sleep 0.2; done
  PYTHONPATH="$TREE/src:$TREE/tests" timeout 600 python3 -B "$D/psess_live_client.py" "$PORT"
  echo "# verifier still alive: $(kill -0 $pid 2>/dev/null && echo yes || echo NO); threads $(ls /proc/$pid/task 2>/dev/null | wc -l); RSS $(awk '/VmRSS/{print $2" "$3}' /proc/$pid/status 2>/dev/null)"
  kill "$pid"; wait "$pid" 2>/dev/null
  echo "# verifier log: $(grep -c . "$state.log") lines; busy lines: $(grep '\] busy:' "$state.log" | head -3 | cut -c1-220)"
  echo "# audit events: $(python3 -c "import collections,json,sys; print(dict(collections.Counter(json.loads(l)['event'] for l in open(sys.argv[1]))))" "$state/audit.jsonl" 2>/dev/null)"
  rm -rf "$state" "$state.log"
}

echo "# $(date -u +%FT%TZ) $(python3 -V)"
run_tree A-r4b-fixed "$TREE/src"
echo
run_tree B-pre-r4b "$SNAP/src"
