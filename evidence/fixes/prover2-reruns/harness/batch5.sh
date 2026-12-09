#!/bin/bash
# batch 5: earlier-round / finder-phase scripts that also target these findings (tpm-3 demo, s0-s4 harness, exp/exp_uki/exp_bracket)
P=/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/prove/rerun
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
R="$P/run.sh"
export TAILN=3
echo "## top/pcr_smuggle_vectors.py"; bash $R top pcr_smuggle_vectors.py $REPO
for s in s0_control.py s1_relabel.py s2_noncert_authority.py s3_append.py s4_pcr11_and_crash.py; do echo "## top/$s"; bash $R top $s $REPO; done
# finder-phase evaluate()-level scripts use relative paths: run them from the repo root
for s in exp.py exp_uki.py exp_bracket.py; do echo "## top/$s"; ( cd $REPO && export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$REPO/src:$P"; { echo "# re-run of review/$s (cwd=repo) $(date -u +%FT%TZ)"; timeout 600 python3 $P/top/$s; echo "# exit code: $?"; } > $P/out/top__${s%.py}.txt 2>&1; tail -3 $P/out/top__${s%.py}.txt ); done
echo BATCH5-DONE
