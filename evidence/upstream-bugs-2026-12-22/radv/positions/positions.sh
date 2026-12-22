#!/bin/bash
# positions.sh BUILD_DIR: with 0, 1, 2, ... free places in the shader memory, create one thing of each kind, then the same with the memory free.
# So the failure moves through every shader of it. A build with AddressSanitizer (name ends with asan) also gets the leak check.
B=$1; D=$(dirname "$(readlink -f "$0")"); export SPV=$D VK_DRIVER_FILES=$(ls $B/src/amd/vulkan/radeon_devenv_icd.*.json); t=$(mktemp -d)
case $B in *asan) A=/usr/lib64/libasan.so.8; export ASAN_OPTIONS=detect_leaks=1:handle_segv=0:verify_asan_link_order=0;; esac
r() { local f=$1 g=$2 m=$3 j=$4; shift 4; { echo "== $g $m $*"; env AMDGPU_GPU_ID=$g MESA_SHADER_CACHE_DIR=$(mktemp -d) "$@" LD_PRELOAD="$A $D/shim.so $B/src/amd/drm-shim/libamdgpu_noop_drm_shim.so" timeout 170 $D/xtra $m $j 2>&1 | grep -v "^radv/amdgpu:\|testing use only"; echo "   exit ${PIPESTATUS[0]}"; } >$t/$f; }
i=10; while read -r a; do r $i $a & i=$((i+1)); [ $(jobs -r | wc -l) -ge 4 ] && wait -n; done <<'M'
gfx1201 gfx 6
polaris10 gfx 6
gfx1201 lib 0 LTO=0 STEP=2
gfx1201 lib 0 LTO=0 STEP=3
gfx1201 lib 0 LTO=0 STEP=4
gfx1201 lib 0 LTO=0 STEP=5
gfx1201 lib 0 LTO=1 STEP=2
gfx1201 lib 0 LTO=1 STEP=3
gfx1201 lib 0 LTO=1 STEP=4
gfx1201 lib 0 LTO=1 STEP=5
gfx1201 lib 0 LTO=2 STEP=2
gfx1201 lib 0 LTO=2 STEP=3
gfx1201 lib 0 LTO=2 STEP=4
gfx1201 lib 0 LTO=2 STEP=5
gfx1201 bin 0
gfx1201 obj 7
gfx1201 objbin 0
gfx1201 rt 10
polaris10 meta 6 OP=0
polaris10 meta 6 OP=1
polaris10 meta 6 OP=2
polaris10 meta 6 OP=3
polaris10 meta 6 OP=4
vega10 meta 6 OP=2
gfx1201 meta 6 OP=0
gfx1201 meta 6 OP=2
gfx1201 meta 6 OP=3
M
wait; cat $t/*; rm -rf $t
