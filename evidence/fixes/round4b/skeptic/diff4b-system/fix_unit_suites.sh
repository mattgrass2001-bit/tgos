#!/bin/bash
# Skeptic (diff4b-system), S4B-1: the full unit suite in private copies of the current tree, one at a time, each in a 2 GB cgroup (trees: see
# other_paths.sh; 'tree' is the current tree unchanged). usage (tgos-lab, root): bash fix_unit_suites.sh > fix_unit_suites.txt
set -u
W=/srv/tgos-lab/r4b-skeptic-system
echo "# $(date -u +%FT%TZ) $(python3 -V); nothing in the repository was changed"
for v in tree fix-map fix-bound fix-complete; do
  cd $W/$v && echo "## $v: cmdline.py $(sha256sum src/tgos/policy/cmdline.py | cut -c1-12), checks.py $(sha256sum src/tgos/policy/checks.py | cut -c1-12)"
  systemd-run --quiet --scope -p MemoryMax=2G -p MemorySwapMax=0 env PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src timeout 900 python3 -B -m pytest -q -p no:cacheprovider tests/ 2>&1 | tail -1
done
