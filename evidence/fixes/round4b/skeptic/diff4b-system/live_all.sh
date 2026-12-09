#!/bin/bash
# Skeptic (diff4b-system), S4B-1 step 4 driver: five live runs, each with its own `tgos verifier` in its own network namespace, at the same time
# (20 CPUs; one verifier uses at most one). usage (tgos-lab, root): bash live_all.sh
set -u
E=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); PRE=/srv/tgos-lab/snap/pre-r4b-20261204; CUR=/srv/tgos-lab/r4b-skeptic-system/tree; cd "$E"
#                      label                                  tree  measured line of     word             N     max s attacker
bash live_swtpm.sh "pre-round-4b, PROTECTED line"             $PRE tgos-dev-protected  intel_iommu=off  40000  120 none  >live-1-protected-pre-r4b.txt 2>&1 &
bash live_swtpm.sh "current tree, PROTECTED line"             $CUR tgos-dev-protected  intel_iommu=off  40000  480 none  >live-2-protected-current-no-tpm.txt 2>&1 &
bash live_swtpm.sh "current tree, PROTECTED line"             $CUR tgos-dev-protected  intel_iommu=off  40000  480 swtpm >live-3-protected-current-swtpm.txt 2>&1 &
bash live_swtpm.sh "pre-round-4b, NON-protected line"         $PRE fc45-generic        iommu            55000  480 none  >live-4-nonprotected-pre-r4b.txt 2>&1 &
bash live_swtpm.sh "current tree, NON-protected line"         $CUR fc45-generic        iommu            55000 1200 none  >live-5-nonprotected-current.txt 2>&1 &
wait
for d in src tests data; do diff -rq -x __pycache__ /srv/tgos-lab/repo/$d $CUR/$d || exit 1; done
echo "# all done $(date -u +%FT%TZ); private copy still identical to the repo (src, tests, data)" | tee live-all-done.txt
