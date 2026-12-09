#!/bin/bash
# Round-3 re-run of the reviewer scripts named in the protocol-hardening task, against the CURRENT repo (round-3 code).
# Copy of the prover's harness (scratchpad/prove/rerun -> scratchpad/r3/rerun, paths rewritten); outputs in out/.
P=/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/r3/rerun
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
R="$P/run.sh"
export TAILN=2 TGOS_REPO=$REPO REVIEW_DIR=$P/top
for s in exp_mitm.py exp5_http.py exp_cli.py; do echo "## top/$s"; bash $R top $s; done
for s in v4_forgery.py v10_http.py; do echo "## vfy_verifier/$s"; bash $R vfy_verifier $s; done
for s in a3_verify_result.py a7_a8_a10_cli_e2e.py; do echo "## vfy_collectors/$s"; bash $R vfy_collectors $s; done
echo BATCH-R3-DONE
