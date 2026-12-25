#!/bin/bash
# run.sh NAME SCRIPT [ARGS]: with files in outNAME
cd "$(dirname "$0")"; export PREPARE=${PREPARE-$PWD/prepare.sh}; n=$1; s=$2; shift 2; rm -rf "out$n"; mkdir -p "out$n"; OUT=$PWD/out$n timeout ${T:-250} ./plasma.sh "${REPO:?the folder of the repository}" "$s" "$@" 2>"out$n/bus.log" | cut -c1-${C:-400}
