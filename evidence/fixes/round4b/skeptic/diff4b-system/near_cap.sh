#!/bin/bash
# Skeptic (diff4b-system), S4B-1 step 5 driver: near_cap.py, one at a time, each in a cgroup limited to 3 GB without swap (the lab is shared).
# usage (tgos-lab, root): bash near_cap.sh > near_cap.txt
set -u
E=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); PRE=/srv/tgos-lab/snap/pre-r4b-20261204; CUR=/srv/tgos-lab/r4b-skeptic-system/tree; cd "$E"
echo "# $(date -u +%FT%TZ) $(python3 -V), load $(cut -d' ' -f1-3 /proc/loadavg)"
run() { echo "## $1"; systemd-run --quiet --scope -p MemoryMax=3G -p MemorySwapMax=0 env PYTHONPATH=$2/src:$2/tests python3 -B near_cap.py "${@:3}" 2>&1 | cut -c1-330 || echo "   exit $?"; }
run "current tree, protected line"          $CUR tgos-dev-protected intel_iommu=off 750000 120
run "current tree, non-protected line"      $CUR fc45-generic       iommu          2000000 120
run "pre-round-4b tree, non-protected line" $PRE fc45-generic       iommu          2000000 120
run "pre-round-4b tree, protected line"     $PRE tgos-dev-protected intel_iommu=off 750000 120
