#!/bin/bash
# cache.sh BUILD_DIR WHAT [COUNT]: first start with the graphics memory full, then a normal start with the same shader cache
# ICD=FILE: another driver than the one in BUILD_DIR, which then only gives the stand-in for the kernel
B=$1/b; W=$2; N=${3:-400}; D=$(dirname "$(readlink -f "$0")")
export SPV=$D/glsl MESA_SHADER_CACHE_DIR=$(mktemp -d) AMDGPU_GPU_ID=${GPU:-gfx1201} VK_DRIVER_FILES=${ICD:-$(ls $B/src/amd/vulkan/radeon_devenv_icd.*.json)}
S=$B/src/amd/drm-shim/libamdgpu_noop_drm_shim.so
echo "-- 1st start, memory full"; LD_PRELOAD="$D/fullmem.so $S" timeout 50 $D/cacherepro $W $N 2>&1 | grep -v "^radv/amdgpu:\|testing use only"; echo "   exit ${PIPESTATUS[0]}"
echo "-- 2nd start, memory free"; LD_PRELOAD=$S timeout 50 $D/cacherepro $W $N 2>&1 | grep -v "testing use only"; echo "   exit ${PIPESTATUS[0]}"
rm -rf "$MESA_SHADER_CACHE_DIR"
