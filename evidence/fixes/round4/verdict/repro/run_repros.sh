#!/usr/bin/bash
# Round 4 (verdict engineer): re-run the round-3 reviewers' and skeptics' repros (copied here; only the old repository
# path was replaced, plus the PM-2 facts an honest 0.1.2 boot leaves in r1's fake root - see the ROUND 4 comments)
# against the CURRENT tree and, as the counterfactual, against the pre-round-4 snapshot.
# Run inside tgos-lab:  bash evidence/fixes/round4/verdict/repro/run_repros.sh
set -uo pipefail
cd /srv/tgos-lab/repo
D=evidence/fixes/round4/verdict/repro
SNAP=/srv/tgos-lab/snap/pre-r4-20261203/src
run() {   # $1 label, $2 src, $3 script
  local out="$D/$(basename "$3" .py)-$1.txt"
  { echo "# $(date -u +%FT%TZ) src=$2 sha256(checks.py)=$(sha256sum "$2/tgos/policy/checks.py" | cut -c1-16)"
    TGOS_SRC=$2 PYTHONPATH=$2:tests timeout 900 python3 "$3" 2>&1; echo "# exit $?"; } >"$out"
  echo "$out: $(wc -l <"$out") lines"
}
for s in f1_verdict_omits_k6 probe_misc probe_cmdline r1_mask_lock_unseen r3_status_after_sysctl_drift \
         r5_sysctl_path_confinement sk_k6_unit_control ff_matrix ff_remediation ff_ekchain ff3_2_tpm1_remediation; do
  run current src "$D/$s.py"
  run pre-r4 "$SNAP" "$D/$s.py"
done
