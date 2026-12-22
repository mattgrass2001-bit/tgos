#!/bin/bash
# check.sh SCALE...: inside a session started by run.sh, for each scale: set it, then print what X clients see
D=$(dirname "$(readlink -f "$0")")
for s in "$@"; do echo "== scale $s"; timeout 5 kscreen-doctor output.1.scale.$s >/dev/null 2>&1; sleep 1; timeout 10 $D/fs; done
