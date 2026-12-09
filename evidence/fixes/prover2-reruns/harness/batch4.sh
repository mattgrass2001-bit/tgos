#!/bin/bash
# batch 4: re-run the scripts adapted after batch 3 (e2e_lib PCR 8 pairing + IMA list, v4/v6/v7 minimal adaptations)
P=/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/prove/rerun
R="$P/run.sh"
export TAILN=1
for s in v4_forgery.py v6_sha1.py v7_v8_v14_swtpm.py; do echo "## vfy_verifier/$s"; bash $R vfy_verifier $s; done
for s in a1_runtime_trust_e2e.py a2_ekcert_ff_e2e.py a4_local_vtpm.py a5_ak_persistence_e2e.py a6_nonroot_status.py a7_a8_a10_cli_e2e.py; do echo "## vfy_collectors/$s"; bash $R vfy_collectors $s; done
echo BATCH4-DONE
