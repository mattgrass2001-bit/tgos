#!/bin/bash
# usage: run.sh DIR SCRIPT [ARGS...]  - run an (adapted) reviewer script against the CURRENT repo, output to out/
P=/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad/r3anchor/rerun
REPO=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
d="$1"; s="$2"; shift 2
mkdir -p "$P/out"
tag="${d}__${s%.py}${1:+_$(echo "$*" | tr ' /' '__')}"
cd "$P/$d" || exit 9
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$REPO/src:$P"
{ echo "# re-run of prover rerun copy $d/$s $* against the current tree ($(date -u +%Y-%m-%dT%H:%M:%SZ))"; timeout ${TMO:-900} python3 "$s" "$@"; echo "# exit code: $?"; } > "$P/out/$tag.txt" 2>&1
tail -n ${TAILN:-5} "$P/out/$tag.txt"
