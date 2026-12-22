#!/usr/bin/bash
# Waits until candidate 4's resumed release run has begun step 4 (so step 3 has built and checked both ISOs), then runs e219-start.sh once.
# Gives up when the run ends before that, or at 20:45 UTC.
LOG=/srv/tgos-lab/logs/release-0.1.9-c4.log; S=$(grep -n "start: release-all.sh --start-at 2 --stages suite" $LOG | tail -1 | cut -d: -f1)
while :; do
  tail -n +$S $LOG | grep -q "=== TGOS 0.1.9: 4\." && { echo "##### $(date -u +%T) step 4 begun"; exec /srv/tgos-lab/run/e219-start.sh; }
  tail -n +$S $LOG | grep -q "chain exit" && { echo "##### $(date -u +%T) the run ended before step 4: nothing started"; exit 1; }
  (( $(date -u +%H%M) >= 2045 )) && { echo "##### $(date -u +%T) too late: nothing started"; exit 1; }
  sleep 10
done
