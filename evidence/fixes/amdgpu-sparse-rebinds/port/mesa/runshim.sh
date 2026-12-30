#!/bin/bash
# runshim.sh <base|port> <minor> <gpu> <app> <tag> [scenarios...]   (no-op drm-shim, no card)
W=WORK; w=$1 mi=$2 g=$3 app=$4 tag=$5; shift 5
[ $w = base ] && T=mesa-2633 || T=mesa-2633-port
L=$W/shimlogs/$tag.log; rm -f $L
LD_LIBRARY_PATH=$W/libdrm-inst/lib LD_PRELOAD=$W/b-$w/src/amd/drm-shim/libamdgpu_noop_drm_shim.so \
 AMDGPU_GPU_ID=$g SHIM_DRM_MINOR=$mi SHIM_LOG=$L DRIRC_CONFIGDIR=${CONFDIR-$W/$T/src/amd/vulkan} \
 VK_DRIVER_FILES=$W/b-$w/src/amd/vulkan/radeon_devenv_icd.x86_64.json MESA_SHADER_CACHE_DISABLE=1 \
 timeout 120 $W/sparse "$app" "$@"
echo "exit=$?"
