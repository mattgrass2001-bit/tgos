#!/bin/bash
# Writes ogc2.1-build.txt: what the files and the sources say about kernel build 7.3.9-ogc2.1 and the color pipeline of a Radeon card's
# planes. Every "$ " line is a command, run by this script; the lines below it, indented by four spaces, are what it printed.
#   PACKAGES  a folder that holds, at its top, the two kernel packages of 7.3.9-ogc2.1, the layer they came in (layer.tar.gz) and the two saved
#             manifests (the layer itself has the packages under kernel-rpms/)
#   NEW       where rpmx.py unpacked the two packages of 7.3.9-ogc2.1
#   OLD       the unpacked desktop base, Bazzite 45.20261228, with 7.3.9-ogc1.1 (tools/unpack-base.py)
#   LINUX     a clone of github.com/OpenGamingCollective/linux with both tags, and of the kernel's stable tree
#   KWIN      a clone of invent.kde.org/plasma/kwin
#   usage: PACKAGES=... NEW=... OLD=... LINUX=... KWIN=... bash ogc2.1-build.sh > ogc2.1-build.txt   (absolute paths)
# rpmhead.py is taken from this script's folder. The script ends with 2 and writes nothing when a file, a tag or a commit that it reads is
# missing; a command's own answer, also "nothing found", is printed as it is.
set -u
here=$(cd "$(dirname "$0")" && pwd)
A=7.3.9-ogc1.1.fc45.x86_64 B=7.3.9-ogc2.1.fc45.x86_64
missing() { echo "ogc2.1-build.sh: missing: $1" >&2; exit 2; }
for f in "$PACKAGES/layer.tar.gz" "$PACKAGES/kernel-core-$B.rpm" "$PACKAGES/kernel-modules-$B.rpm" "$PACKAGES/ogc-45-$A.manifest.json" \
         "$PACKAGES/ogc-45-$B.manifest.json" "$here/rpmhead.py" "$OLD/usr/lib/modules/$A/config" "$NEW/lib/modules/$B/config" \
         "$OLD/usr/lib/modules/$A/kernel/drivers/gpu/drm/amd/amdgpu/amdgpu.ko" "$NEW/lib/modules/$B/kernel/drivers/gpu/drm/amd/amdgpu/amdgpu.ko"; do
    [ -e "$f" ] || missing "$f"
done
for r in v7.3.9 v7.3.9-ogc1 v7.3.9-ogc2 e740f5dd45 20331505df; do git -C "$LINUX" rev-parse -q --verify "$r^{commit}" > /dev/null || missing "$r in LINUX"; done
for r in v6.8.0 v6.8.4 origin/Plasma/6.8 origin/master 86a66f6d52 01222b41cb 9ca199df4d fe8c18da2c 25f3db3ef3; do
    git -C "$KWIN" rev-parse -q --verify "$r^{commit}" > /dev/null || missing "$r in KWIN"
done
say() { printf '%s\n' "$@"; }
run() { printf '$ %s\n' "$1"; bash -c "$1" 2>&1 | sed 's/^/    /'; }
folder() { cd "$1" || exit 2; say "" "In $2:"; }

say "Kernel build 7.3.9-ogc2.1 of the Open Gaming Collective, in the package that Universal Blue's image carries for Bazzite: what it changes" \
    "for the color pipeline of a Radeon card's planes (KERNEL-01, KI-720). Read on 2026-12-29 on a machine in the cloud. Nothing was started as a PC." \
    "" \
    "How to read this file: it was written by ogc2.1-build.sh next to it. A line that begins with \"\$ \" is a command, the lines below it that are" \
    "indented by four spaces are what it printed, unchanged, and every other line is our wording. The folders are named in words, not by their paths."

say "" "== 1. The package"
say "Image ghcr.io/ublue-os/akmods:ogc-45-$B. When it was fetched, the registry named its manifest sha256:fcd667dfeaf2662f88259b6c5eabf1e9cdb66e5cf76f18095cda3a7d36b76a64;" \
    "the saved copy of the manifest was written anew by our script and has another digest, so that value cannot be checked from the files here." \
    "For comparison ghcr.io/ublue-os/akmods:ogc-45-$A: its kernel has the version name of the one in Bazzite 45.20261228 (only its manifest" \
    "was fetched, not its layer), and the config and the driver file of 7.3.9-ogc1.1 below were taken from that unpacked base, not from this image."
folder "$PACKAGES" "the folder with the fetched files"
run "python3 -I -c 'import json,sys; [print(n, m[\"annotations\"][\"org.opencontainers.image.created\"], m[\"layers\"][0][\"digest\"], m[\"layers\"][0][\"size\"]) for n in sys.argv[1:] for m in [json.load(open(n))]]' ogc-45-$A.manifest.json ogc-45-$B.manifest.json"
run "sha256sum layer.tar.gz kernel-core-$B.rpm kernel-modules-$B.rpm"
printf '$ %s\n' "python3 -I rpmhead.py kernel-core-$B.rpm"; python3 -I "$here/rpmhead.py" "kernel-core-$B.rpm" 2>&1 | sed 's/^/    /'
say "The two packages were unpacked with rpmx.py (next to this file; it reads the rpm format itself, because no rpm tools were on the machine)."

say "" "== 2. The kernel's config"
folder "$OLD/usr/lib/modules/$A" "the base's folder of 7.3.9-ogc1.1"
run "grep -n DRM_AMD_COLOR_STEAMDECK config"
run "grep -n CONFIG_DRM_VKMS config"
folder "$NEW/lib/modules/$B" "the unpacked folder of 7.3.9-ogc2.1"
run "grep -n DRM_AMD_COLOR_STEAMDECK config"
say "Every line that differs between the two files (OLD and NEW stand for the two folders):"
printf '$ %s\n' "diff OLD/config NEW/config"; diff "$OLD/usr/lib/modules/$A/config" "$NEW/lib/modules/$B/config" | sed 's/^/    /'

say "" "== 3. The driver file: kernel/drivers/gpu/drm/amd/amdgpu/amdgpu.ko"
say "grep -c -a counts the lines of the file that hold the name, not how often it occurs: 0 means the name is absent, and more says nothing more." \
    "The AMD_* names are the properties of gamescope's own interface; dm_plane_init_colorops() creates the planes' COLOR_PIPELINE property."
names="AMD_PLANE_DEGAMMA_LUT AMD_PLANE_HDR_MULT AMD_PLANE_CTM AMD_PLANE_LUT3D AMD_CRTC_REGAMMA_TF dm_plane_init_colorops dm_crtc_init_colorops drm_plane_create_color_pipeline_property amdgpu_dm_initialize_default_pipeline"
folder "$OLD/usr/lib/modules/$A/kernel/drivers/gpu/drm/amd/amdgpu" "the base's folder of 7.3.9-ogc1.1"
run "for n in $names; do echo \"\$n \$(grep -c -a \$n amdgpu.ko)\"; done"
folder "$NEW/lib/modules/$B/kernel/drivers/gpu/drm/amd/amdgpu" "the unpacked folder of 7.3.9-ogc2.1"
run "for n in $names; do echo \"\$n \$(grep -c -a \$n amdgpu.ko)\"; done"

say "" "== 4. The source: github.com/OpenGamingCollective/linux"
folder "$LINUX" "the clone of the kernel"
run "git log --no-walk --format='%h %cs %D' v7.3.9-ogc1 v7.3.9-ogc2 | sed 's/, .*//'"
say "The switch is in the source of both tags:"
run "git grep -n CONFIG_DRM_AMD_COLOR_STEAMDECK v7.3.9-ogc1 v7.3.9-ogc2 -- drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm_plane.c"
say "With the switch the driver attaches its private plane properties by what the hardware can do, not by its version (the newer tag):"
run "git show v7.3.9-ogc2:drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm_plane.c | grep -n -e '^dm_atomic_plane_attach_color_mgmt_properties' -e 'if (' -e 'always available' | awk -F: '\$1 >= 1928 && \$1 <= 1987'"
say "Its Kconfig entry has no default, so the build's config decides:"
run "git show v7.3.9-ogc2:drivers/gpu/drm/amd/display/Kconfig | grep -A 5 'config DRM_AMD_COLOR_STEAMDECK'"
say "Without the switch the driver creates the planes' pipeline only on display hardware from DCN 3.0 on, in both tags:"
run "git show v7.3.9-ogc2:drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm_plane.c | grep -n -e 'dce_version >= DCN_VERSION_3_0' -e 'drm_plane_create_color_pipeline_property(plane'"
run "git show v7.3.9-ogc1:drivers/gpu/drm/amd/display/amdgpu_dm/amdgpu_dm_plane.c | grep -n -e 'dce_version >= DCN_VERSION_3_0' -e 'drm_plane_create_color_pipeline_property(plane'"
say "The commits between the two tags:"
run "git rev-list --count v7.3.9-ogc1..v7.3.9-ogc2"
run "git log --format='%h %s' v7.3.9-ogc1..v7.3.9-ogc2"
say "Two repairs of the color pipeline that the kernel's own tree has and this tag lacks, searched by their subjects in v7.3.9..v7.3.9-ogc2:"
run "git log --oneline v7.3.9..v7.3.9-ogc2 --grep='reject colorop property changes in async flips' | wc -l"
run "git log --oneline v7.3.9..v7.3.9-ogc2 --grep='pull colorops into state when recreating a plane' | wc -l"
run "git log --no-walk --format='%h %s' e740f5dd45 20331505df"
say "The first release of the kernel's own tree with each, and whether a 7.3 release has the second:"
run "git tag --contains e740f5dd45 | grep -x 'v7\.[0-9.]*' | sort -V | head -1"
run "git tag --contains 20331505df | grep -e '-rc1\$' | sort -V | head -1; git tag --contains 20331505df | grep -c -x 'v7\.3\.[0-9]*'"

say "" "== 5. KWin: invent.kde.org/plasma/kwin"
folder "$KWIN" "the clone of KWin"
run "git rev-parse --short origin/Plasma/6.8; git rev-parse --short origin/master"
run "for r in v6.8.0 v6.8.4 origin/Plasma/6.8 origin/master; do echo \"\$r: \$(git grep -n 'm_colorPipelineSupported = ' \$r -- src/backends/drm/drm_gpu.cpp | sed 's/^[^:]*:[^:]*://')\"; done"
say "The variable came with 86a66f6d52, and 01222b41cb turned the default off on the branch of 6.8 (lines that name a person are left out):"
run "git log -1 --format='%h written %ad, committed %cd: %s%n%b' --date=short 86a66f6d52 | grep -v -e '@'"
run "git log -1 --format='%h written %ad, committed %cd: %s%n%b' --date=short 01222b41cb | grep -v -e '@'"
run "git tag --contains 01222b41cb | sort -V | tr '\n' ' '; echo; git merge-base --is-ancestor 01222b41cb origin/master && echo 'on master' || echo 'not on master'"
say "KWin 6.8.0 was released with color pipelines on; the switch to off is in 6.8.1 to 6.8.4 and at the head of the branch."
say "Neither v6.8.4 nor the head of Plasma/6.8 nor master asks the kernel for CRTC color pipelines in its DRM backend (no other tag or branch was searched):"
run "for r in v6.8.4 origin/Plasma/6.8 origin/master; do echo \"\$r: \$(git grep -c CRTC_COLOR_PIPELINE \$r -- src/backends/drm | wc -l) files\"; done"
say "The commit that section 6 takes for the cause of the wrong colors:"
run "git log -1 --format='%h written %ad, committed %cd: %s%n%b' --date=short 9ca199df4d | grep -v -e '@'"
run "git tag --contains 9ca199df4d | sort -V | head -1"
say "Everything that the main branch got on that commit day. Two of these are about color pipelines and their tables too (fe8c18da2c, 25f3db3ef3)," \
    "and three are about color profiles (59ae700f62, eb6a57fba6, b23f4973e3):"
run "git log origin/master --format='%cd %h written %ad: %s' --date=short | grep '^2026-08-28 '"

say "" "== 6. KDE bug 525839, as its page read on 2026-12-29 (our summary; the page is not kept)"
say "\"Weird Colors in Multiple Games With Direct Scanout\": CONFIRMED and open, reported against 6.7.90 on 2026-09-16, eleven reports marked as its duplicates." \
    "The reporter's monitor has no HDR. Colors are wrong with direct scanout and no pointer in sight, and right without direct scanout or with the pointer in sight." \
    "KWin's developer in comment 9 (2026-10-05) calls it a regression from merge request 9640 and writes: \"it looks like the LUTs in a lot of hardware have a lot" \
    "less resolution than I expected\". Comment 11 names commit 01222b41cb." \
    "The merge request was not opened, and no commit message names its number. INFERRED: it is 9ca199df4d, by its content alone: its message says that plane gamma" \
    "LUTs are often too coarse, and it is first in v6.7.90, the version the bug was reported against. The two other commits of that day about color pipelines may belong to the same request."
