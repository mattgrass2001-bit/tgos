#!/bin/bash
# Skeptic (diff4b-system), S4B-1 step 8 driver: ONE evidence body per fresh `tgos verifier` process (own network namespace, own cgroup with the lab
# unit's MemoryMax=2G and no swap; one at a time). usage (tgos-lab, root): bash live_nearcap.sh > live_nearcap.txt
set -u
if [[ -z "${SK_NETNS:-}" ]]; then exec unshare --net env SK_NETNS=1 bash "${BASH_SOURCE[0]}" "$@"; fi
ip link set lo up
E=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); B=/srv/tgos-lab/r4b-skeptic-system; CA=/srv/tgos-lab/swtpm-ca/state; PORT=8094; cd "$E"
declare -A T=([pre-r4b]=/srv/tgos-lab/snap/pre-r4b-20261204 [current]=$B/tree [fix-map]=$B/fix-map [fix-bound]=$B/fix-bound [fix-complete]=$B/fix-complete)
echo "# $(date -u +%FT%TZ) $(python3 -V); one client without a TPM, ONE request; answer awaited 60 s (trees: see other_paths.sh)"
one() {   # TREE VM WORD N
  local tree=${T[$1]} W=$B/nc-$$ u=sk-nearcap-$$-$RANDOM; mkdir -p "$W"
  systemd-run --quiet --scope --unit=$u -p MemoryMax=2G -p MemorySwapMax=0 env PYTHONPATH=$tree/src python3 -B -m tgos verifier --host 127.0.0.1 --port $PORT \
    --state "$W/state" --trust-virtual $CA/swtpm-localca-rootca-cert.pem --trust-virtual-intermediate $CA/issuercert.pem >"$W/log" 2>&1 & local v=$!
  printf '   %-13s ' "$1"
  PYTHONPATH=$tree/src:$tree/tests python3 -B live_nearcap_client.py $PORT "$W" "$2" "$3" "$4" 60 2>&1 | tail -1 | tr '\n' ' '
  local cg=/sys/fs/cgroup/system.slice/$u.scope; [[ -f $cg/memory.peak ]] && printf 'cgroup peak %s MiB ' $(($(cat $cg/memory.peak) / 1048576))
  kill $v 2>/dev/null; wait $v 2>/dev/null; local rc=$?
  [[ $rc -eq 137 ]] && printf '[verifier was SIGKILLed: cgroup out of memory]'
  echo; rm -rf "$W"
}
if [[ $# -gt 0 ]]; then one "$@"; exit; fi
for t in pre-r4b current fix-map fix-bound fix-complete; do
  echo "## $t"
  one $t fc45-generic iommu 2000000
  one $t tgos-dev-protected intel_iommu=off 750000
  one $t tgos-dev-protected '--x{i}' 1000000
  one $t tgos-dev-protected 'sysctl..k{i}=1' 600000
  one $t tgos-dev-protected '1:intel_iommu=off' 4000
  one $t tgos-dev-protected '1:intel_iommu=off' 20000
done
