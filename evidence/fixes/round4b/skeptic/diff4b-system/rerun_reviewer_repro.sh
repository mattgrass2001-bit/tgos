#!/bin/bash
# Skeptic (diff4b-system), step 1: the reviewer's own repro scripts, unchanged except for the temporary directory, on the pre-round-4b
# snapshot and on a private copy of the current tree (checked identical to the repo at the start and at the end).
set -u
E=/srv/tgos-lab/repo/evidence/fixes/round4b/skeptic/diff4b-system; W=/srv/tgos-lab/r4b-skeptic-system
PRE=/srv/tgos-lab/snap/pre-r4b-20261204; CUR=$W/tree
same() { for d in src tests data; do diff -rq -x __pycache__ /srv/tgos-lab/repo/$d $CUR/$d || return 1; done; echo "# private copy identical to /srv/tgos-lab/repo (src, tests, data) at $(date -u +%FT%TZ)"; }
echo "# $(date -u +%FT%TZ) $(python3 -V), load $(cut -d' ' -f1-3 /proc/loadavg), $(nproc) CPUs"; same
for t in "pre-r4b:$PRE" "current:$CUR"; do
  label=${t%%:*}; tree=${t#*:}
  echo "## $label: checks.py $(sha256sum $tree/src/tgos/policy/checks.py | cut -c1-12) cmdline.py $(sha256sum $tree/src/tgos/policy/cmdline.py | cut -c1-12) service.py $(sha256sum $tree/src/tgos/verifier/service.py | cut -c1-12)"
  for n in 2000 8000 20000 40000; do
    rm -rf $W/appraise-tmp
    PYTHONPATH=$tree/src:$tree/tests timeout 400 python3 -B $E/rerun_appraise_cost.py $label $n | tail -n +2 || echo "  N=$n: exit $?"
  done
  rm -rf $W/np-tmp; PYTHONPATH=$tree/src:$tree/tests timeout 400 python3 -B $E/rerun_nonprotected_check.py 20000
done
rm -rf $W/appraise-tmp $W/np-tmp; same
