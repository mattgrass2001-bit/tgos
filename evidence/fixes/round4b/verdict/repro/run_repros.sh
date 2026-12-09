#!/bin/bash
# Round 4b verdict: the reviewers', skeptic's and prover's round-4 repros of the items assigned to the verdict engineer, on the
# frozen pre-round-4b tree and on the current one. Copies of evidence/fixes/round4/{review,skeptic}/diff-verdict/*.py and
# evidence/fixes/round4/prover/{*,falsefail/*,sk-falsefail/*}.py; changed: import paths (own folder) and the HTTP port
# (8094). All TPMs are simulated: VIRTUAL.
# usage (tgos-lab): bash run_repros.sh
set -u
cd /srv/tgos-lab/repo
D=evidence/fixes/round4b/verdict/repro
export PYTHONDONTWRITEBYTECODE=1
for tree in pre-r4b current; do
  src=/srv/tgos-lab/repo/src; [ $tree = pre-r4b ] && src=/srv/tgos-lab/snap/pre-r4b-20261204/src
  for r in r01_measured_sysctl_downgrade r02_initcall_blacklist_off_protected r04_k6_equivalents r04b_k6_more \
           r05_pm2_attester_crash r08_amd_igpu_exemption_premise sk_offline_checks pm2_junk_http ff3_4_genuine_mokmanager \
           ff_remediation sk_ff6_pcr4_prefix ff_matrix; do
    TGOS_SRC=$src PYTHONPATH=$src:/srv/tgos-lab/repo/tests timeout 600 python3 "$D/$r.py" > "$D/$r-$tree.txt" 2>&1
    echo "$tree $r exit=$? lines=$(wc -l < "$D/$r-$tree.txt")"
  done
done
