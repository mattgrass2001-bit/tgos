#!/bin/bash
# Skeptic D4BP-3: lab/verifier-start.sh of the given tree (its documented MemoryMax=2G, MemorySwapMax=0, Restart=on-failure, all
# verifier options at their defaults), own unit/state/port, then s3_oom_client.py. Usage: s3_oom.sh TREE LABEL MIB N
set -u
TREE=$1 LABEL=$2 MIB=$3 N=$4 PORT=8095; HERE=$(cd "$(dirname "$0")" && pwd)
export VERIFIER_UNIT=tgos-verifier-sk4bp VERIFIER_STATE=/srv/tgos-lab/r4b-skeptic-policy/verifier
rm -rf "$VERIFIER_STATE"; mkdir -p "$VERIFIER_STATE"; t0=$(date +%s)
echo "### $(date -u +%FT%TZ) $LABEL: cmdline.py $(sha256sum "$TREE/src/tgos/policy/cmdline.py" | cut -c1-12) service.py $(sha256sum "$TREE/src/tgos/verifier/service.py" | cut -c1-12)"
PYTHONDONTWRITEBYTECODE=1 bash "$TREE/lab/verifier-start.sh" $PORT >/dev/null 2>&1 || echo "start failed"
systemctl show $VERIFIER_UNIT.service -p MemoryMax,MemorySwapMax,Restart,NRestarts | tr '\n' ' '; echo
PYTHONPATH=$TREE/src:$TREE/tests python3 -B "$HERE/s3_oom_client.py" $PORT "$MIB" "$N"
systemctl show $VERIFIER_UNIT.service -p NRestarts,MemoryPeak,ActiveState | tr '\n' ' '; echo
journalctl -u $VERIFIER_UNIT.service --since "@$t0" -o cat --no-pager | grep -iE 'oom|killed|Scheduled restart' | head -4
systemctl stop $VERIFIER_UNIT.service 2>/dev/null; systemctl reset-failed $VERIFIER_UNIT.service 2>/dev/null; rm -rf "$VERIFIER_STATE"
