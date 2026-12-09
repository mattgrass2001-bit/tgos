#!/bin/bash
# Skeptic (diff4b-system), S4B-1 step 6 driver. Trees: the pre-round-4b snapshot, the current tree, and the three candidates of mktrees.sh:
#   fix-map       the reviewer's fix: as_written() for a whole list in one pass (nothing else)
#   fix-bound     only a bound: kcmd.parse() tokenises at most 16 KiB of a line that is longer than the kernel keeps (and so fails MB-2 already)
#   fix-complete  both, the other superlinear paths made linear (cmd.protected once per line; sets in K-4 and K-6), one IOMMU finding per
#                 parameter and effect
# usage (tgos-lab, root): bash other_paths.sh > other_paths.txt
set -u
E=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); W=/srv/tgos-lab/r4b-skeptic-system; cd "$E"
declare -A T=([pre-r4b]=/srv/tgos-lab/snap/pre-r4b-20261204 [current]=$W/tree [fix-map]=$W/fix-map [fix-bound]=$W/fix-bound [fix-complete]=$W/fix-complete)
run() { PYTHONPATH=${T[$1]}/src:${T[$1]}/tests timeout 200 python3 -B other_paths.py "$@" 2>/tmp/sk-err || echo "   $1 $3 '$2' n=$4: exit $? (124 = still running after 200 s) $(tail -1 /tmp/sk-err | cut -c1-120)"; }
echo "# $(date -u +%FT%TZ) $(python3 -V)"
for t in pre-r4b current fix-map fix-bound fix-complete; do echo "# $t: cmdline.py $(sha256sum ${T[$t]}/src/tgos/policy/cmdline.py | cut -c1-12), checks.py $(sha256sum ${T[$t]}/src/tgos/policy/checks.py | cut -c1-12)"; done
for s in "intel_iommu=off" "iommu" "--x distinct" "initcall kexec, distinct" "mem + initcall"; do
  for vm in tgos-dev-protected fc45-generic; do
    echo "## '$s' on the measured line of $vm, 20,000 words"
    for t in pre-r4b current fix-map fix-bound fix-complete; do run $t "$s" $vm 20000; done
  done
done
