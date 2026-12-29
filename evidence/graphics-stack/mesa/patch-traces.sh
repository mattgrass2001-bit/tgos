#!/bin/bash
# Writes patch-traces.txt: which traces of the Open Gaming Collective's three Mesa patches the files of Bazzite 45.20261228 hold, and
# which builds of vkd3d-proton stop suballocating small image heaps (MESA-02, KI-721). Every "$ " line is a command, run by this
# script; the lines below it, indented by four spaces, are what it printed.
#   BASE    the unpacked desktop base, Bazzite 45.20261228 (tools/unpack-base.py)
#   VKD3D   a clone of github.com/HansKristian-Work/vkd3d-proton
#   usage: BASE=... VKD3D=... bash patch-traces.sh > patch-traces.txt   (absolute paths; the base's version in the text below is fixed, not read)
set -u
say() { printf '%s\n' "$@"; }
run() { printf '$ %s\n' "$1"; bash -c "$1" 2>&1 | sed 's/^/    /'; }
folder() { cd "$1" || exit 2; say "" "In $2:"; }

say "Traces of the Open Gaming Collective's Mesa patches in Bazzite 45.20261228, and the commits of vkd3d-proton that MESA-02 names." \
    "Read on 2026-12-29 on a machine in the cloud, on files. No driver was loaded and no game ran." \
    "" \
    "How to read this file: it was written by patch-traces.sh next to it. A line that begins with \"\$ \" is a command, the lines below it that are" \
    "indented by four spaces are what it printed, unchanged, and every other line is our wording. The folders are named in words, not by their paths."

say "" "== 1. The limiter patch and the defaults patch"
say "grep -c -a counts the lines of a file that hold the text; 0 means that the text is absent."
folder "$BASE/usr/lib64" "the base's folder usr/lib64"
run "grep -c -a GAMESCOPE_LIMITER_FILE libgallium-26.3.3.so libvulkan_radeon.so"
folder "$BASE/usr/share/drirc.d" "the base's folder usr/share/drirc.d"
run "sha256sum 00-radv-defaults.conf"
run "grep -n -B4 'vk_x11_override_min_image_count' 00-radv-defaults.conf"
say "The line with vk_x11_override_min_image_count under Forza Horizon 5 is the one that the collective's radv-defaults.patch adds (MESA-02 has the patch)."

say "" "== 2. The extension's name proves nothing about the third patch"
say "The third patch (vram-overcommit.patch) makes RADV offer VK_EXT_pageable_device_local_memory. The name is in the driver file of RADV and in" \
    "three other Vulkan drivers of the base, which the patch does not touch. INFERRED: Mesa builds a table of all extension names from the" \
    "Vulkan registry into the code that its drivers share, so the name alone says nothing about what a driver offers."
folder "$BASE/usr/lib64" "the base's folder usr/lib64"
run "grep -c -a VK_EXT_pageable_device_local_memory libvulkan_radeon.so libvulkan_intel.so libvulkan_lvp.so libvulkan_nouveau.so"
say "So that the base's RADV has the third patch is INFERRED from the two traces above and from the package's recipe, which applies the three" \
    "patches together. A PC with a Radeon card would show it with one line of 'vulkaninfo'; no such output exists yet."

say "" "== 3. vkd3d-proton"
folder "$VKD3D" "the clone of vkd3d-proton"
run "git log --no-walk --format='%h %ad %s' --date=short 5e966b84 7f5c6aa6"
run "for build in f5210c14 b5cecb26; do for commit in 5e966b84 7f5c6aa6; do git merge-base --is-ancestor \$commit \$build && echo \"\$commit is in \$build\" || echo \"\$commit is not in \$build\"; done; done"
run "git grep -n allow_image_heap_suballocation f5210c14 -- include/private/config_flag_decl.h"
say "f5210c14 is the commit that Proton's branch experimental_11.0 and GE-Proton pinned when MESA-02 was read; b5cecb26 is the one of Proton 11.0-3."
