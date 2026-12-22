#!/bin/bash
# matrix.sh LIBDIR: every case for one build of Mesa. A case is "failures in a row, robust context or not".
D=$(dirname "$(readlink -f "$0")")
for c in "0 0" "1 0" "50 0" "100000 0" "1 1" "100000 1"; do set -- "$1" $c
  echo "=== $2 submissions in a row fail with ENOMEM, robust context: $3"; T=${T:-40} "$D/run.sh" "$1" "$2" "$3"; done
