#!/bin/bash
# batch 1: scripts the earlier prover had already adapted (IMA seal simulation) - re-run on the current tree
P=/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/prove/rerun
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
R="$P/run.sh"
export TAILN=3
for s in repro_eventlog1.py repro_eventlog1_fixprobe.py probe_label_variants.py probe_loadoptions.py repro_eventlog2.py; do echo "## elverify/$s"; bash $R elverify $s; done
echo "## v_tpm"; bash $R v_tpm t3_vector.py $REPO; bash $R v_tpm t3_diag.py $REPO; mkdir -p /tmp/prover2-t3out; bash $R v_tpm t3_e2e.py $REPO /tmp/prover2-t3out
echo "## vfy_policy/verify_all"; bash $R vfy_policy verify_all.py
echo "## vfy_policy2/fixcheck"; bash $R vfy_policy2 fixcheck.py
for s in v1_io1.py v2_pcr7.py v2b_always_execute.py v5_runtime_only.py v12_pcr11.py; do echo "## vfy_verifier/$s"; bash $R vfy_verifier $s; done
echo BATCH1-DONE
