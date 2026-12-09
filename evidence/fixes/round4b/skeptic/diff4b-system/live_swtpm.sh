#!/bin/bash
# Skeptic (diff4b-system), S4B-1 step 4: live_swtpm_client.py against my own `tgos verifier` (port 8094) in a private network namespace.
# usage (tgos-lab, root): bash live_swtpm.sh LABEL TREE VM WORD N MAX_SECONDS ATTACKER(swtpm|none)
set -u
if [[ -z "${SK_NETNS:-}" ]]; then exec unshare --net env SK_NETNS=1 bash "${BASH_SOURCE[0]}" "$@"; fi
ip link set lo up && ip addr add 198.18.0.1/16 dev lo
LABEL=$1 TREE=$2 VM=$3 WORD=$4 N=$5 MAX=$6 ATTACKER=$7
E=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); W=/srv/tgos-lab/r4b-skeptic-system/live-$$; STATE=$W/verifier; PORT=8094
mkdir -p "$W"; trap 'kill $(jobs -p) 2>/dev/null; pkill -9 -f "tpmstate dir=$W" 2>/dev/null; rm -rf "$W"' EXIT
echo "################ $(date -u +%FT%TZ) $LABEL: cmdline.py $(sha256sum "$TREE/src/tgos/policy/cmdline.py" | cut -c1-12), checks.py $(sha256sum "$TREE/src/tgos/policy/checks.py" | cut -c1-12), service.py $(sha256sum "$TREE/src/tgos/verifier/service.py" | cut -c1-12); $(swtpm --version | head -1 | cut -d, -f1)"
PYTHONPATH=$TREE/src:$TREE/tests python3 -B "$E/live_swtpm_client.py" $PORT "$STATE" "$W" "$VM" "$WORD" "$N" "$MAX" "$ATTACKER" & client=$!
for _ in $(seq 300); do [[ -f $W/ready ]] && break; sleep 0.1; done
PYTHONPATH=$TREE/src python3 -B -m tgos verifier --host 198.18.0.1 --port $PORT --state "$STATE" \
  --trust-virtual "$W/ca-honest/state/swtpm-localca-rootca-cert.pem" --trust-virtual-intermediate "$W/ca-honest/state/issuercert.pem" >"$W/verifier.log" 2>&1 & v=$!
wait $client; rc=$?
echo "# client exit $rc; verifier CPU used: $(awk -v hz="$(getconf CLK_TCK)" '{printf "%.1f", ($14+$15)/hz}' /proc/$v/stat) s, peak RSS $(awk '/VmHWM/{print int($2/1024)}' /proc/$v/status) MiB"
grep -v "healthz" "$W/verifier.log" | head -3 | cut -c1-260
