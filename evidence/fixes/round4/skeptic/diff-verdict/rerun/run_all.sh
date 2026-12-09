#!/usr/bin/bash
# Skeptic re-run of the diff-verdict reviewer's repros (verbatim copies) against the CURRENT tree.
set -uo pipefail
cd "$(dirname "$0")"
for r in r01_measured_sysctl_downgrade r02_initcall_blacklist_off_protected r04_k6_equivalents r04b_k6_more \
         r05_pm2_attester_crash r07_plymouth_boot_snapshot r08_amd_igpu_exemption_premise; do
  echo "########## $r"
  python3 -B "$r.py" > "$r.txt" 2>&1; echo "rc=$?" >> "$r.txt"
  tail -3 "$r.txt"
done
