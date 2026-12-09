#!/bin/bash
# Prover (round 4b): live_slots_client.py against my own verifier processes (port 8091, private network namespace with 198.18.0.0/16 on
# its loopback, so nothing of the host is used) of the pre-round-4b snapshot and of the current tree. usage (tgos-lab, root): bash live_slots.sh N
set -u
if [[ -z "${R4B_NETNS:-}" ]]; then exec unshare --net env R4B_NETNS=1 bash "${BASH_SOURCE[0]}" "$@"; fi
ip link set lo up && ip addr add 198.18.0.1/16 dev lo
N=${1:-30000}; PORT=8091; R=/srv/tgos-lab/repo; SNAP=/srv/tgos-lab/snap/pre-r4b-20261204; D=$R/evidence/fixes/round4b/prover
echo "# $(date -u +%FT%TZ) $(python3 -V)"
for t in pre-r4b:$SNAP current:$R; do
  label=${t%%:*}; tree=${t#*:}; state=/srv/tgos-lab/verifier-r4b-prover-slots-$label; rm -rf "$state"
  echo "################ $label: cmdline.py $(sha256sum "$tree/src/tgos/policy/cmdline.py" | cut -c1-12), service.py $(sha256sum "$tree/src/tgos/verifier/service.py" | cut -c1-12)"
  PYTHONPATH=$tree/src setsid python3 -B -m tgos verifier --host 127.0.0.1 --port $PORT --state "$state" >"$state.log" 2>&1 &
  pid=$!
  for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && break; sleep 0.2; done
  PYTHONPATH="$R/src:$R/tests" timeout 400 python3 -B "$D/live_slots_client.py" $PORT "$N"
  echo "# verifier CPU used: $(awk -v hz="$(getconf CLK_TCK)" '{printf "%.1f", ($14+$15)/hz}' /proc/$pid/stat) s"
  kill -9 "$pid"; wait "$pid" 2>/dev/null; rm -rf "$state" "$state.log"
done
