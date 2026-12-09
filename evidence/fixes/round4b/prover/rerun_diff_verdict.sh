#!/bin/bash
# Prover (round 4b): re-run the round-4 diff-verdict reviewer's and skeptic's offline repros, VERBATIM copies, on the current
# tree and on the pre-round-4b snapshot. Output: diff-verdict/<script>-{current,pre-r4b}.txt. python3 -B: no bytecode in image/files.
# usage (inside tgos-lab): bash rerun_diff_verdict.sh
set -uo pipefail
HERE=$(cd "$(dirname "$0")" && pwd); R=/srv/tgos-lab/repo; SNAP=/srv/tgos-lab/snap/pre-r4b-20261204
REV=$R/evidence/fixes/round4/review/diff-verdict; SK=$R/evidence/fixes/round4/skeptic/diff-verdict
D=$HERE/diff-verdict; mkdir -p "$D/rerun"
for f in dv_common r01_measured_sysctl_downgrade r02_initcall_blacklist_off_protected r04_k6_equivalents r04b_k6_more \
         r05_pm2_attester_crash r06_grub_dropin r07_plymouth_boot_snapshot r08_amd_igpu_exemption_premise; do
  cp "$REV/$f.py" "$D/$f.py"; cmp "$REV/$f.py" "$D/$f.py" || echo "NOT VERBATIM: $f"
done
cp "$SK/sk_offline_checks.py" "$D/"; cp "$REV/dv_common.py" "$D/rerun/dv_common.py"
cd "$D" || exit 1
for tree in current pre-r4b; do
  src=$R/src; [ $tree = pre-r4b ] && src=$SNAP/src
  for f in r01_measured_sysctl_downgrade r02_initcall_blacklist_off_protected r04_k6_equivalents r04b_k6_more \
           r05_pm2_attester_crash r06_grub_dropin r07_plymouth_boot_snapshot r08_amd_igpu_exemption_premise sk_offline_checks; do
    { echo "# $(date -u +%FT%TZ) TGOS_SRC=$src python3 -B $f.py"; TGOS_SRC=$src python3 -B "$f.py"; echo "# rc=$?"; } >"$f-$tree.txt" 2>&1
    echo "$f $tree: $(tail -1 "$f-$tree.txt")"
  done
done
