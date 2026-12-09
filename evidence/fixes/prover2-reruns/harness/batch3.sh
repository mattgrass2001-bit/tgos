#!/bin/bash
# batch 3: adapted top-level scripts + vfy_verifier/vfy_collectors/vfy_agent scripts not yet run
P=/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/prove/rerun
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
R="$P/run.sh"
export TAILN=2 TGOS_REPO=$REPO REVIEW_DIR=$P/top
for s in exp6_misc.py exp8_agent_post.py exp_mitm.py experiments2.py; do echo "## top/$s"; bash $R top $s; done
echo "## vfy_verifier/v1_io1 +lsm"; PROVER_ADD_LSM=1 bash $R vfy_verifier v1_io1.py LSM
for s in v3_trust.py v4_forgery.py v6_sha1.py v10_http.py v13_keyrace.py v7_v8_v14_swtpm.py; do echo "## vfy_verifier/$s"; bash $R vfy_verifier $s; done
for s in a1_runtime_trust_e2e.py a2_ekcert_ff_e2e.py a3_verify_result.py a4_local_vtpm.py a5_ak_persistence_e2e.py a6_nonroot_status.py a7_a8_a10_cli_e2e.py a9_eventlog_robustness.py a9b_verifier_side.py; do echo "## vfy_collectors/$s"; bash $R vfy_collectors $s; done
for s in v1_runtime_trust.py v2_v5_swtpm.py; do echo "## vfy_agent/$s"; bash $R vfy_agent $s; done
echo BATCH3-DONE
