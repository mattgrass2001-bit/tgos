#!/bin/bash
# cachematrix.sh BUILD_DIR: all the cases of cache.sh
C="$(dirname "$(readlink -f "$0")")/cache.sh $1"; t=$(mktemp -d)
r() { local f=$1 title=$2; shift 2; { echo "== $title"; env "$@"; } >$t/$f 2>&1 & }
r 1 "graphics pipelines, vertex and fragment shader" $C graphics 600
r 2 "the same, only one request refused" FULL_FOR=1 $C graphics 600
wait
r 3 "graphics pipelines with a geometry shader (GFX8, with a GS copy shader)" GS=1 GPU=polaris10 $C graphics 600
r 4 "graphics pipelines with a geometry shader (GFX12)" GS=1 $C graphics 600
wait
r 5 "compute pipelines" $C compute 2000
r 6 "the same, only one request refused" FULL_FOR=1 $C compute 2000
wait
r 7 "shader objects" $C object 1000
r 8 "shader objects, linked" LINKED=1 $C object 1000
wait; cat $t/*
