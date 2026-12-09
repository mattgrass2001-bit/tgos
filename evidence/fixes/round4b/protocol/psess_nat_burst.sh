#!/usr/bin/env bash
# Round 4b protocol engineer, P-SESS honest NAT margin: psess_nat_burst.py against MY OWN verifier (127.0.0.1:$PORT, state
# /srv/tgos-lab/verifier-r4b-protocol-burst), a fresh verifier process per N, for each tree.
# usage (tgos-lab, root): bash psess_nat_burst.sh LABEL=SRCDIR [LABEL=SRCDIR ...]     env: PORT, SIZES, TESTS (tree with tests/)
set -u
# The verifier counts all of 127.0.0.0/8 as ONE client, so the clients need real addresses: the script re-runs itself in a
# private network namespace whose loopback interface holds 198.18.0.0/16 (the benchmarking range, RFC 2544). The host's
# network is not touched, and no port of the host is used.
if [[ -z "${R4B_NETNS:-}" ]]; then exec unshare --net env R4B_NETNS=1 bash "${BASH_SOURCE[0]}" "$@"; fi
ip link set lo up && ip addr add 198.18.0.1/16 dev lo
D=/srv/tgos-lab/repo/evidence/fixes/round4b/protocol
PORT=${PORT:-8093}
SIZES=${SIZES:-"8 12 16 24 32 64"}
TESTS=${TESTS:-/srv/tgos-lab/repo}
STATE=/srv/tgos-lab/verifier-r4b-protocol-burst
echo "# $(date -u +%FT%TZ) $(python3 -V), $(nproc) CPUs"
for spec in "$@"; do
  label=${spec%%=*}; src=${spec#*=}
  echo "################ $label: $src/tgos/verifier/service.py sha256 $(sha256sum "$src/tgos/verifier/service.py" | cut -c1-16)"
  for n in $SIZES; do
    if ss -ltn "sport = :$PORT" | grep -q LISTEN; then echo "port $PORT busy, abort"; exit 1; fi
    rm -rf "$STATE"
    PYTHONPATH=$src setsid python3 -B -m tgos verifier --host 127.0.0.1 --port "$PORT" --state "$STATE" ${EXTRA:-} \
      >"$STATE.log" 2>&1 &
    pid=$!
    for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && break; sleep 0.1; done
    PYTHONPATH="$TESTS/src:$TESTS/tests" timeout 300 python3 -B "$D/psess_nat_burst.py" "$PORT" "$n"
    kill "$pid"; wait "$pid" 2>/dev/null
    rm -rf "$STATE" "$STATE.log"
  done
done
