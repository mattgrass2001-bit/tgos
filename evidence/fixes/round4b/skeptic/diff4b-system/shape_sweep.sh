#!/bin/bash
# Skeptic (diff4b-system), S4B-1 step 7 driver: the complete candidate (trees: see other_paths.sh), 5 workers of at most 1.5 GB in a 3 GB cgroup
# without swap (the lab is shared). usage (tgos-lab, root): bash shape_sweep.sh > shape_sweep.txt
set -u
E=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); W=/srv/tgos-lab/r4b-skeptic-system; cd "$E"
for t in fix-complete; do
  systemd-run --quiet --scope -p MemoryMax=3G -p MemorySwapMax=0 env PYTHONPATH=$W/$t/src:$W/$t/tests timeout 1800 python3 -B shape_sweep.py $t 5 2>&1 | cut -c1-230
done
