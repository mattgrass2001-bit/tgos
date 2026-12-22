#!/bin/bash
# run.sh LIBDIR FAIL_COUNT [ROBUST] [FRAMES] - LIBDIR holds libEGL.so.1; FAIL_COUNT CS ioctls in a row fail with ENOMEM
I=$1; D=$(dirname "$(readlink -f "$0")")
S=${SHIM_DIR:-$D/../inst-base/lib/x86_64-linux-gnu}/libamdgpu_noop_drm_shim.so
export FAIL_COUNT=$2 AMDGPU_GPU_ID=${GPU:-gfx1201} LD_LIBRARY_PATH=$I${LL:+:$LL} MESA_SHADER_CACHE_DISABLE=1
LD_PRELOAD="$D/fail.so $S" timeout -s KILL ${T:-20} $D/cs-enomem ${4:-20} ${3:-0} 2>&1; r=${PIPESTATUS[0]}
case $r in 134) r="134 (SIGABRT)";; 137) r="137 (killed after ${T:-20} s: hangs)";; esac; echo "exit status $r"
