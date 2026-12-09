#!/usr/bin/bash
# Round-4 diff-verdict review repros. Run inside tgos-lab:
#   bash evidence/fixes/round4/review/diff-verdict/run_repros.sh
# Each uses the CURRENT tree (/srv/tgos-lab/repo/src) and the repo's own test helpers read-only (dv_common.py). Set
# TGOS_SRC=/srv/tgos-lab/snap/pre-r4-20261203/src to run a script against the pre-round-4 tree. Nothing here edits
# src/, tests/, image/ or lab/. The two LIVE confirmations (one throwaway fix4-* VM each, deleted at the end) are:
#   live/live_dv.sh            P/S/F/K: honest boot + the sysctl-downgrade, DMA-FQ and off-protected-initcall attacks
#   live/live_pid1_argv.sh     '--unit x' on the measured line: systemd honours the init-argv word (serial console)
set -uo pipefail
cd "$(dirname "$0")"
for r in r01_measured_sysctl_downgrade r02_initcall_blacklist_off_protected r04_k6_equivalents r04b_k6_more \
         r05_pm2_attester_crash r06_grub_dropin r07_plymouth_boot_snapshot r08_amd_igpu_exemption_premise; do
  echo "########## $r"
  python3 "$r.py" 2>&1 | tee "$r.txt" | tail -40
done
