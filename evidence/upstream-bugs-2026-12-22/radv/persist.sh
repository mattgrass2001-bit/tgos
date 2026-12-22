#!/bin/bash
# persist.sh UNPATCHED_BUILD_DIR SINGLE_FILE(0|1): how long must the process live after the crash of the first start for the second start to be broken too? 20 tries each.
B=$1/b; D=$(dirname "$(readlink -f "$0")"); S=$B/src/amd/drm-shim/libamdgpu_noop_drm_shim.so; export SPV=$D/glsl AMDGPU_GPU_ID=gfx1201 VK_DRIVER_FILES=$(ls $B/src/amd/vulkan/radeon_devenv_icd.*.json) MESA_DISK_CACHE_SINGLE_FILE=$2
try() { local n=0; for i in $(seq 20); do export MESA_SHADER_CACHE_DIR=$(mktemp -d); { env $2 LD_PRELOAD="$D/fullmem.so $S" $D/cacherepro graphics 460; LD_PRELOAD=$S WAIT_US=0 $D/cacherepro graphics 460 || n=$((n+1)); } >/dev/null 2>&1; rm -rf "$MESA_SHADER_CACHE_DIR"; done; echo "$1: the second start is broken in $n of 20"; }
exec 2>/dev/null; echo "== $1, MESA_DISK_CACHE_SINGLE_FILE=$2"
try "no handler, ends by the signal" NO_HANDLER=1; for us in 0 1000 10000; do try "lives for $((us/1000)) ms more" WAIT_US=$us; done
