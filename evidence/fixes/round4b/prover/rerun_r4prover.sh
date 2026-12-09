#!/bin/bash
# Prover (round 4b): re-run the round-4 prover's battery (its adapted copies of the round-3 anchor matrix, prover3 attacks, bypass,
# falsefail, image and skeptic repros, d008_end_to_end, pm2_junk_http, variants) VERBATIM against the CURRENT tree, and compare each
# output with the round-4 prover's recorded one (made on the code that is now the pre-round-4b snapshot). Copies go to the folders beside this script (same depth as the originals: they find the repo by their own path).
# usage (tgos-lab): bash rerun_r4prover.sh
set -uo pipefail
export PYTHONDONTWRITEBYTECODE=1
HERE=$(cd "$(dirname "$0")" && pwd); R=/srv/tgos-lab/repo; P=$R/evidence/fixes/round4/prover; D=$HERE
mkdir -p "$D"; cd "$D" || exit 1
for d in anchor bypass falsefail image prover3 sk-falsefail sk-image sk-protocol protocol; do mkdir -p $d; cp "$P/$d"/*.py "$P/$d"/*.sh "$d/" 2>/dev/null; done
cp "$P"/d008_end_to_end.py "$P"/pm2_junk_http.py "$P"/variants.py "$P"/pm2_collect_probe.* "$P"/session_cap_lockout.py .
# sk_ff6 imports its harness from the round-4 prover's folder: point it at this copy (same file)
sed -i 's#evidence/fixes/round4/prover/falsefail#evidence/fixes/round4b/prover/falsefail#' sk-falsefail/sk_ff6_pcr4_prefix.py
cd $R || exit 1
run() { local s=$1; shift; local out=$D/${s%.py}-current.txt
        { echo "# $(date -u +%FT%TZ) PYTHONPATH=src:tests python3 -B $s $*"; PYTHONPATH=src:tests timeout 900 python3 -B "$D/$s" "$@"; echo "# rc=$?"; } >"$out" 2>&1
        echo "$s: $(tail -1 "$out"), $(wc -l <"$out") lines"; }
for s in anchor/anchor_matrix.py anchor/ima_disabled_bypass.py bypass/f1_verdict_omits_k6.py bypass/probe_cmdline.py bypass/probe_grammar.py \
         bypass/probe_misc.py bypass/recon.py falsefail/ff3_4_genuine_mokmanager.py falsefail/ff_ekchain.py falsefail/ff_ekchain_part5.py \
         falsefail/ff_grubvariants.py falsefail/ff_matrix.py falsefail/ff_remediation.py image/r1_mask_lock_unseen.py \
         image/r3_status_after_sysctl_drift.py image/r5_sysctl_path_confinement.py prover3/prover3_independent.py prover3/prover3_mutation.py \
         sk-falsefail/sk_ff1_rollback.py sk-falsefail/sk_ff2_session_status.py sk-falsefail/sk_ff6_pcr4_prefix.py sk-image/sk_k6_unit_control.py \
         d008_end_to_end.py pm2_junk_http.py variants.py; do run $s; done
