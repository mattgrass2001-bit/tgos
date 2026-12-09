#!/bin/bash
# batch 2: top-level review/*.py exploit scripts (finder phase) against the current tree
P=/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/prove/rerun
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
R="$P/run.sh"
export TAILN=2 TGOS_REPO=$REPO REVIEW_DIR=$P/top
for s in exp1_runtime_trust.py exp2_hardware_trust.py exp3_pcr7_append.py exp4_result_forgery.py exp5_http.py exp6_misc.py exp7_dma_event.py exp8_agent_post.py exp_der.py exp_eventlog.py exp_mitm.py exp_cli.py experiments2.py exp_agent_swtpm.py; do echo "## top/$s"; bash $R top $s; done
# realistic protected entry (measures lsm=...,bpf) so verdict-level effects are visible
for s in exp1_runtime_trust.py exp7_dma_event.py exp3_pcr7_append.py exp2_hardware_trust.py; do echo "## top/$s +lsm"; PROVER_ADD_LSM=1 bash $R top $s LSM; done
echo BATCH2-DONE
