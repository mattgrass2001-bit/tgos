#!/usr/bin/env bash
# Round 4b protocol engineer: psess_appraisal_load.py against MY OWN verifier (127.0.0.1:$PORT), per tree.
# usage (tgos-lab, root): bash psess_appraisal_load.sh LABEL=SRCDIR [...]     env: PORT, CONNS, DURATION, KIND, TESTS
set -u
# The verifier counts all of 127.0.0.0/8 as ONE client, so the clients need real addresses: the script re-runs itself in a
# private network namespace whose loopback interface holds 198.18.0.0/16 (the benchmarking range, RFC 2544). The host's
# network is not touched, and no port of the host is used.
if [[ -z "${R4B_NETNS:-}" ]]; then exec unshare --net env R4B_NETNS=1 bash "${BASH_SOURCE[0]}" "$@"; fi
ip link set lo up && ip addr add 198.18.0.1/16 dev lo
D=/srv/tgos-lab/repo/evidence/fixes/round4b/protocol
PORT=${PORT:-8094}
TESTS=${TESTS:-/srv/tgos-lab/repo}
STATE=/srv/tgos-lab/verifier-r4b-protocol-appraisal
# The lab has 8 GB for everything (/srv/tgos-lab/NOTICE) and this run needs about 1.2 GB for half a minute: wait for room.
for _ in $(seq 120); do
  avail=$(awk '/^MemAvailable:/ {print int($2 / 1024)}' /proc/meminfo); (( avail >= 2500 )) && break
  echo "# waiting: only $avail MiB available"; sleep 10
done
echo "# $(date -u +%FT%TZ) $(python3 -V), $(nproc) CPUs"
for spec in "$@"; do
  label=${spec%%=*}; src=${spec#*=}
  echo "################ $label: $src/tgos/verifier/service.py sha256 $(sha256sum "$src/tgos/verifier/service.py" | cut -c1-16)"
  if ss -ltn "sport = :$PORT" | grep -q LISTEN; then echo "port $PORT busy, abort"; exit 1; fi
  rm -rf "$STATE"
  PYTHONPATH=$src setsid python3 -B -m tgos verifier --host 127.0.0.1 --port "$PORT" --state "$STATE" >"$STATE.log" 2>&1 &
  pid=$!
  for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && break; sleep 0.1; done
  PYTHONPATH="$TESTS/src:$TESTS/tests" timeout 500 python3 -B "$D/psess_appraisal_load.py" "$PORT" "${CONNS:-16}" "${DURATION:-40}" "${KIND:-realistic}"
  echo "# verifier RSS $(awk '/VmHWM/{print $2" "$3}' /proc/$pid/status) (peak); state dir $(du -sm "$STATE" | cut -f1) MiB"
  kill "$pid"; wait "$pid" 2>/dev/null
  rm -rf "$STATE" "$STATE.log"
done
