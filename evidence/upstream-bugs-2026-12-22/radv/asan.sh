#!/bin/bash
# asan.sh: the patched Mesa with AddressSanitizer and its own assertions on, all cases with the memory full, then with it free
D=$(dirname "$(readlink -f "$0")"); B=/w/mesa/b-asan; export SPV=$D/glsl VK_DRIVER_FILES=$(ls $B/src/amd/vulkan/radeon_devenv_icd.*.json) ASAN_OPTIONS=detect_leaks=${LEAKS:-0}:handle_segv=0:verify_asan_link_order=0
A=/usr/lib64/libasan.so.8
one() { local t=$1; shift; local o=$(for f in $D/fullmem.so ""; do env "$@" LD_PRELOAD="$A $f $B/src/amd/drm-shim/libamdgpu_noop_drm_shim.so" timeout 100 $D/cacherepro $W $N 2>&1 | grep -v "^radv/amdgpu:\|testing use only"; done); echo "== $t"$'\n'"$o"; }
x() { MESA_SHADER_CACHE_DIR=$(mktemp -d); export MESA_SHADER_CACHE_DIR; one "$@"; }
export AMDGPU_GPU_ID=gfx1201
(W=graphics N=500 x graphics) & (W=compute N=1400 x compute) & (W=object N=300 x "shader objects") & (W=object N=300 x "shader objects, linked" LINKED=1) & wait
(W=graphics N=300 x "geometry shader, GFX8" GS=1 AMDGPU_GPU_ID=polaris10) & (W=graphics N=300 x "geometry shader, GFX12" GS=1) & (W=graphics N=500 x "graphics, one refusal" FULL_FOR=1) & wait
