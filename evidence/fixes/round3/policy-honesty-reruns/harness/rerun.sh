#!/bin/bash
# usage: rerun.sh DIR SCRIPT [TAG]  - run a reviewer/prover script (unchanged copy in the prover's rerun dir) against the
# CURRENT repo; output to evidence/fixes/round3/rerun/<dir>__<script>[_TAG].txt (round-3 policy-honesty engineer)
P=/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/prove/rerun
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
OUT=$REPO/evidence/fixes/round3/policy-honesty-reruns
d="$1"; s="$2"; tag="${3:+_$3}"
mkdir -p "$OUT"
cd "$P/$d" || exit 9
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$REPO/src:$P" TGOS_REPO=$REPO REVIEW_DIR=$P/top
f="$OUT/${d}__${s%.py}${tag}.txt"
{ echo "# round-3 re-run of $d/$s ${3:+(PROVER_ADD_LSM=$PROVER_ADD_LSM) }against the current tree ($(date -u +%Y-%m-%dT%H:%M:%SZ))";
  echo "# policy: $(cd $REPO && sha256sum src/tgos/policy/checks.py src/tgos/policy/cmdline.py src/tgos/policy/measured.py src/tgos/verifier/service.py | cut -c1-12,65- | tr '\n' ' ')";
  timeout ${TMO:-900} python3 "$s"; echo "# exit code: $?"; } > "$f" 2>&1
echo "$f"
