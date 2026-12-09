#!/bin/bash
# Skeptic (diff4b-system), S4B-1 step 2 driver. usage (tgos-lab, root): bash profile_eval.sh > profile_eval.txt
set -u
E=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); cd "$E"
echo "# $(date -u +%FT%TZ) cProfile of one Verifier.appraise(), top functions by own time (profiler overhead included)"
for t in "pre-r4b:/srv/tgos-lab/snap/pre-r4b-20261204" "current:/srv/tgos-lab/r4b-skeptic-system/tree"; do
  echo "#### ${t%%:*}"
  for vm in tgos-dev-protected fc45-generic; do PYTHONPATH=${t#*:}/src:${t#*:}/tests python3 -B profile_eval.py $vm intel_iommu=off 4000; done
done
