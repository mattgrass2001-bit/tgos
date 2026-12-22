#!/bin/bash
# single.sh UNPATCHED PATCHED: does the bad entry also get into the single-file cache that Steam asks for, and does another build of Mesa read it?
D=$(dirname "$(readlink -f "$0")"); export SPV=$D/glsl AMDGPU_GPU_ID=gfx1201
run() { local b=$1/b; shift; VK_DRIVER_FILES=$(ls $b/src/amd/vulkan/radeon_devenv_icd.*.json) LD_PRELOAD="$1 $b/src/amd/drm-shim/libamdgpu_noop_drm_shim.so" timeout 50 $D/cacherepro graphics 600 2>&1 | grep "^graphics"; }
for s in 0 1; do export MESA_SHADER_CACHE_DIR=$(mktemp -d) MESA_DISK_CACHE_SINGLE_FILE=$s; echo "== MESA_DISK_CACHE_SINGLE_FILE=$s"
echo "unpatched, memory full: $(run $1 $D/fullmem.so)"; echo "unpatched, memory free: $(run $1)"; echo "patched, same cache, memory free: $(run $2)"; echo "unpatched again: $(run $1)"; ls $MESA_SHADER_CACHE_DIR; rm -rf $MESA_SHADER_CACHE_DIR; done
