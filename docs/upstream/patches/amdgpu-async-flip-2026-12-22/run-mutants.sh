#!/bin/bash
# Usage: run-mutants.sh <output>
# Builds five deliberately wrong versions of the driver change, one at a time,
# and runs the KUnit suite amdgpu_dm on each. Every version must be noticed.
W=<work>
cd $W/linux || exit 1
F=drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm.c
G=$(mktemp); cp $F $G
trap 'cp $G $F; rm -f $G' EXIT
K="nice -n 10 ./tools/testing/kunit/kunit.py"
O="--kunitconfig=$W/kunitconfig-nogcov --jobs=4 --build_dir=$W/build-um"
sum0=$(sha256sum < $F)
m() { # name, python replacement pair
	cp $G $F
	python3 -I - "$F" "$2" "$3" <<'P' || exit 1
import sys
p,a,b=sys.argv[1:]
a=a.encode().decode('unicode_escape'); b=b.encode().decode('unicode_escape')
s=open(p).read(); assert s.count(a)==1,(a,s.count(a)); open(p,'w').write(s.replace(a,b))
P
	echo "## wrong helper: $1"
	git diff --no-index -U0 $G $F | grep '^[-+][^-+]'
	$K build $O 2>&1 | grep -iE "error|warning|Elapsed"
	$K exec --build_dir=$W/build-um amdgpu_dm 2>&1 | grep -E "FAILED\] dm_test|Testing complete|crashed"
}
{
echo "# base: $(git rev-parse HEAD), $(date -u +%FT%TZ), suite amdgpu_dm only"
m "flags of the old framebuffer for both" 'get_scanout_mem_type(plane, new_plane_state->fb))\n' '(amdgpu_display_supported_domains(drm_to_adev(dev), gem_to_amdgpu_bo(old_plane_state->fb->obj[0])->flags) == AMDGPU_GEM_DOMAIN_VRAM ? TTM_PL_VRAM : get_mem_type(new_plane_state->fb)))\n'
m "flags of the new framebuffer for both" 'get_scanout_mem_type(plane, old_plane_state->fb) !=' '(amdgpu_display_supported_domains(drm_to_adev(dev), gem_to_amdgpu_bo(new_plane_state->fb->obj[0])->flags) == AMDGPU_GEM_DOMAIN_VRAM ? TTM_PL_VRAM : get_mem_type(old_plane_state->fb)) !='
m "gpu_vm_support ignored, only the USWC flag read" 'amdgpu_display_supported_domains(drm_to_adev(plane->dev), abo->flags) ==\n\t    AMDGPU_GEM_DOMAIN_VRAM)' '!(abo->flags & AMDGPU_GEM_CREATE_CPU_GTT_USWC))'
m "no cursor rule" 'if (plane->type == DRM_PLANE_TYPE_CURSOR ||\n\t    amdgpu_display_supported_domains(' 'if (amdgpu_display_supported_domains('
m "always VRAM" '\treturn get_mem_type(fb);\n}\n\nSTATIC_IFN' '\treturn TTM_PL_VRAM;\n}\n\nSTATIC_IFN'
cp $G $F
echo "# driver file restored: $([ "$sum0" = "$(sha256sum < $F)" ] && echo identical || echo DIFFERENT)"
} > $W/$1 2>&1
