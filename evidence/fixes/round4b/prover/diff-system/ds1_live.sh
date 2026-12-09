#!/usr/bin/env bash
# Skeptic (diff-system) DS-1 live: the skeptic's OWN verifier on 127.0.0.1:${PORT:-8094} (state
# /srv/tgos-lab/verifier-r4b-prover-ds-*), never tgos-verifier.service (8080). Same client phases against
# A = the current tree and B = the pre-round-4 snapshot. Nothing else is touched; state dirs are removed at the end.
# usage (tgos-lab): bash ds1_live.sh
set -u
REPO=/srv/tgos-lab/repo
SNAP=/srv/tgos-lab/snap/pre-r4b-20261204
D=/srv/tgos-lab/repo/evidence/fixes/round4b/prover/diff-system
PORT=${PORT:-8094}
CA=/srv/tgos-lab/swtpm-ca/state
export PYTHONDONTWRITEBYTECODE=1

run_tree() {   # $1 label, $2 src dir
  local label=$1 src=$2 state=/srv/tgos-lab/verifier-r4b-prover-ds-$1
  if ss -ltn "sport = :$PORT" | grep -q LISTEN; then echo "port $PORT busy, abort"; return 1; fi
  rm -rf "$state" "$state.log"
  echo
  echo "################ $label: $src/tgos/verifier/service.py sha256 $(sha256sum "$src/tgos/verifier/service.py" | cut -c1-16)"
  PYTHONPATH=$src setsid python3 -m tgos verifier --host 127.0.0.1 --port "$PORT" --state "$state" \
    --trust-virtual "$CA/swtpm-localca-rootca-cert.pem" --trust-virtual-intermediate "$CA/issuercert.pem" \
    >"$state.log" 2>&1 &
  local pid=$!
  for _ in $(seq 50); do curl -fs "http://127.0.0.1:$PORT/healthz" >/dev/null 2>&1 && break; sleep 0.2; done
  echo "# verifier pid $pid: $(tr '\0' ' ' < /proc/$pid/cmdline | cut -c1-90)..."
  local t0=$SECONDS
  python3 "$D/ds1_live_client.py" "$PORT"
  echo "# client wall time $((SECONDS - t0)) s; verifier CPU (utime+stime) $(awk -v hz="$(getconf CLK_TCK)" '{printf "%.1f", ($14+$15)/hz}' /proc/$pid/stat) s; alive: $(kill -0 $pid 2>/dev/null && echo yes || echo no)"
  kill "$pid"; wait "$pid" 2>/dev/null
  echo "# verifier log: $(grep -c '"POST /v1/sessions' "$state.log") session POSTs logged; non-access lines:"
  grep -v '^\[verifier\] 127.0.0.1 "' "$state.log" | cut -c1-160 | sort | uniq -c | sort -rn | head -8
  rm -rf "$state" "$state.log"
}

echo "# $(date -u +%FT%TZ) $(python3 -V); load $(cut -d' ' -f1-3 /proc/loadavg); nproc $(nproc)"
run_tree A-current "$REPO/src"
run_tree B-pre-r4b "$SNAP/src"
