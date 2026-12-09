#!/bin/bash
# Prover (round 4b): re-run the round-4 diff-system reviewer's and skeptic's repros (DS-1) and the round-4 prover's session_cap_lockout
# (P-SESS) against the current tree and the pre-round-4b snapshot. Scripts are copies; the only edits (printed by diff below) are the
# snapshot used as tree B (pre-r4b instead of pre-r4), the folder the client is read from and the names of my own state directories.
# My own verifiers on 127.0.0.1:8091 only. usage (tgos-lab): bash rerun_diff_system.sh
set -uo pipefail
export PYTHONDONTWRITEBYTECODE=1
HERE=$(cd "$(dirname "$0")" && pwd); R=/srv/tgos-lab/repo; SNAP=/srv/tgos-lab/snap/pre-r4b-20261204
REV=$R/evidence/fixes/round4/review/diff-system; SK=$R/evidence/fixes/round4/skeptic/diff-system; PR=$R/evidence/fixes/round4/prover
D=$HERE/diff-system; mkdir -p "$D"; cd "$D" || exit 1
cp "$REV"/s1_body_check_cpu.py "$REV"/s1_live_client.py "$REV"/s5_honest_limits.py "$SK"/ds1_cpu_inprocess.py "$SK"/ds1_live_client.py "$PR"/session_cap_lockout.py .
for f in s1_live.sh:$REV ds1_live.sh:$SK; do
  n=${f%%:*}; from=${f#*:}
  sed -e "s#SNAP=/srv/tgos-lab/snap/pre-r4-20261203#SNAP=$SNAP#" -e 's#B-pre-r4 #B-pre-r4b #' -e "s#^D=.*#D=$D#" \
      -e 's#verifier-r4-diffsystem-#verifier-r4b-prover-s1-#g' -e 's#verifier-r4-skeptic-ds-#verifier-r4b-prover-ds-#g' "$from/$n" > "$n"
  diff "$from/$n" "$n" > "$n.diff"
done
run() { local out=$1; shift; { echo "# $(date -u +%FT%TZ) $*"; "$@"; echo "# rc=$?"; } > "$out" 2>&1; echo "$out: $(tail -1 "$out")"; }
run s1_body_check_cpu-current.txt env PYTHONPATH=$R/src python3 s1_body_check_cpu.py
run s5_honest_limits-current.txt env PYTHONPATH=$R/src python3 s5_honest_limits.py
run ds1_cpu_inprocess-current.txt env PYTHONPATH=$R/src python3 ds1_cpu_inprocess.py
run session_cap_lockout-pre-r4b.txt env PYTHONPATH=$SNAP/src:$R/tests python3 session_cap_lockout.py
run session_cap_lockout-current.txt env PYTHONPATH=$R/src:$R/tests python3 session_cap_lockout.py
run s1_live.txt env PORT=8091 bash s1_live.sh session1,session4,evidence256k session1
run ds1_live.txt env PORT=8091 bash ds1_live.sh
