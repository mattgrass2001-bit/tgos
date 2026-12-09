#!/bin/bash
# Skeptic (diff4b-system), S4B-1 step 3 driver. usage (tgos-lab, root): bash fix_counterfactual.sh > fix_counterfactual.txt
set -u
E=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); PRE=/srv/tgos-lab/snap/pre-r4b-20261204; CUR=/srv/tgos-lab/r4b-skeptic-system/tree; cd "$E"
run() { PYTHONPATH=$1/src:$1/tests timeout 300 python3 -B fix_counterfactual.py "${@:2}" || echo "   ${*:2}: exit $?"; }
echo "# $(date -u +%FT%TZ) $(python3 -V), load $(cut -d' ' -f1-3 /proc/loadavg)"
echo "## pre-round-4b (cmdline.py $(sha256sum $PRE/src/tgos/policy/cmdline.py | cut -c1-12))"
run $PRE as-is tgos-dev-protected intel_iommu=off 2000 8000 20000
run $PRE as-is fc45-generic intel_iommu=off 2000 8000 20000
echo "## current tree (cmdline.py $(sha256sum $CUR/src/tgos/policy/cmdline.py | cut -c1-12))"
for vm in tgos-dev-protected fc45-generic; do for variant in as-is map map+prot; do run $CUR $variant $vm intel_iommu=off 2000 8000 20000; done; done
echo "## current tree, other words the reviewer names (distinct, so that de-duplicating the tokens does not help)"
for word in 'nopti={i}' 'mem={i}' 'noefi={i}' 'kgdb{i}' '--x{i}' 'intel_iommu=off{i}'; do for variant in as-is map+prot; do run $CUR $variant tgos-dev-protected "$word" 2000 8000; done; done
