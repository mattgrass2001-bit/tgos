#!/bin/bash
# build.sh KWIN_TREE WORK [--without-the-clamp-rule]: compiles the second model.
#
#   build.sh KWIN_TREE WORK                            writes WORK/night-light and WORK/near-the-maximum
#   build.sh KWIN_TREE WORK --without-the-clamp-rule   writes WORK/night-light-without-the-clamp-rule
#
# KWIN_TREE is KWin's source with the eight patches of packaging/kwin/patches applied, as for ../model/prepare.sh.
# WORK is a folder outside the repository; it is made when it is not there. Its folder kw (with the option:
# kw-without-the-clamp-rule) is deleted and made anew, so do not give the first model's folder. Nothing is written beside this script:
# KWin's files carry their authors' e-mail addresses, and the repository's check for personal data would find them.
#
# Each program prints one of the outputs that are kept here:
#   WORK/night-light                          night-light.out
#   WORK/night-light-without-the-clamp-rule   night-light-without-the-clamp-rule.out
#   WORK/near-the-maximum                     near-the-maximum.out
#
# What is compiled, in WORK/kw (with the option: WORK/kw-without-the-clamp-rule):
#   from this folder   night-light.cpp, near-the-maximum.cpp (with the option it is copied and not compiled) and everything in stand-ins/. The stand-ins take the place of
#                      KWin's headers that need a graphics device, of the header that KWin's build writes, of two
#                      functions whose files are not compiled (stub.cpp), and of what Qt 6.4 lacks (compat.h and the
#                      two files named Qt...).
#   KWin's, unchanged  src/core/colorpipeline.{h,cpp} and colorspace.{h,cpp}, src/core/colorlut3d.h, colortransformation.h
#                      and iccprofile.h, src/utils/envvar.h, src/3rdparty/colortemperature.h
#   KWin's, cut        src/backends/drm/drm_colorop.h up to the line before "class DrmColorOp", and drm_colorop.cpp up to
#                      the line before "DrmColorOp::DrmColorOp(", each with a brace that closes the namespace. What is
#                      left out reads the kernel's objects. The cut is made by these two patterns, not by line numbers.
# With --without-the-clamp-rule, "withoutRedundantClamps(pipeline.ops)" becomes "pipeline.ops" in the copy of
# drm_colorop.cpp. That is KWin's matching without the rule of patch 0006, which drops a clamp(a b) right in front of
# an inverse curve with the range [c, d] when a <= c + 0.02 and b >= 0.95 * d.
#
# Needs g++ 14, pkg-config, and Qt 6 (Gui), libdrm and lcms2 with their headers. It was run on December 30, 2026, with
# g++-14 14.2.0 (Ubuntu 14.2.0-4ubuntu2~24.04.2), Qt 6.4.2, libdrm 2.4.125 and lcms2 2.14: night-light.out and
# night-light-without-the-clamp-rule.out came out the same byte for byte, and near-the-maximum.out is from that run.
# Other versions were not tried. CXX names another compiler.
set -euo pipefail

die() { echo "build.sh: $*" >&2; exit 1; }

if [ $# -lt 2 ] || [ $# -gt 3 ] || { [ $# -eq 3 ] && [ "$3" != --without-the-clamp-rule ]; }; then
    echo "usage: build.sh KWIN_TREE WORK [--without-the-clamp-rule]" >&2
    exit 2
fi
tree=$1
variant=${3:+-without-the-clamp-rule}
here=$(cd "$(dirname "$0")" && pwd -P)
CXX=${CXX:-g++-14}

[ -f "$tree/src/backends/drm/drm_colorop.cpp" ] || die "$tree is not KWin's source: it has no src/backends/drm/drm_colorop.cpp"
tree=$(cd "$tree" && pwd -P)
# The line that patch 0006 adds is also the sign that the tree has the patches.
rule='withoutRedundantClamps(pipeline.ops)'
[ "$(grep -c -F -- "$rule" "$tree/src/backends/drm/drm_colorop.cpp")" = 1 ] \
    || die "$tree/src/backends/drm/drm_colorop.cpp does not have \"$rule\" exactly once: this is not KWin with the patches applied"

# WORK must not be in the repository. The repository is the folder above this one that has .git; a copy of this
# folder alone counts as its own.
repo=$here
while [ "$repo" != / ] && [ ! -e "$repo/.git" ]; do repo=$(dirname "$repo"); done
[ "$repo" != / ] || repo=$here
work=$(realpath -m -- "$2")
case "$work/" in
    "$repo"/*) die "WORK ($work) is inside $repo. Name a folder outside the repository." ;;
esac

# front_of FILE PATTERN: the lines of FILE in front of the first line that matches PATTERN, and the closing brace
# of "namespace KWin".
front_of() {
    local line
    line=$(grep -n -m 1 -E -- "$2" "$1" | cut -d: -f1) || true
    [ -n "$line" ] || die "$1 has no line that matches $2, so it cannot be cut"
    head -n $((line - 1)) "$1"
    echo "}"
}

kw=$work/kw$variant
rm -rf "$kw"
mkdir -p "$kw/core" "$kw/utils" "$kw/3rdparty"
cp "$here"/stand-ins/* "$here/night-light.cpp" "$here/near-the-maximum.cpp" "$kw/"
cp "$tree"/src/core/{colorpipeline,colorspace}.{h,cpp} "$tree"/src/core/{colorlut3d,colortransformation,iccprofile}.h "$kw/core/"
cp "$tree/src/utils/envvar.h" "$kw/utils/"
cp "$tree/src/3rdparty/colortemperature.h" "$kw/3rdparty/"
front_of "$tree/src/backends/drm/drm_colorop.h" '^class DrmColorOp[[:space:]]*(:|\{|$)' > "$kw/drm_colorop.h"
front_of "$tree/src/backends/drm/drm_colorop.cpp" '^DrmColorOp::DrmColorOp\(' > "$kw/drm_colorop.cpp"

[ "$(grep -c -F -- "$rule" "$kw/drm_colorop.cpp")" = 1 ] || die "\"$rule\" is not in front of the cut of drm_colorop.cpp"
if [ -n "$variant" ]; then
    sed -i 's/withoutRedundantClamps(pipeline\.ops)/pipeline.ops/' "$kw/drm_colorop.cpp"
    programs="night-light"
else
    programs="night-light near-the-maximum"
fi

cflags=$(pkg-config --cflags Qt6Gui libdrm lcms2)
libs=$(pkg-config --libs Qt6Gui libdrm lcms2)
cd "$kw"
for file in stub drm_colorop core/colorpipeline core/colorspace; do
    "$CXX" -std=c++23 -O2 -w -fPIC -include compat.h -I. $cflags -c "$file.cpp" -o "$(basename "$file").o"
done
for program in $programs; do
    "$CXX" -std=c++23 -O2 -w -fPIC -include compat.h -I. $cflags "$program.cpp" stub.o drm_colorop.o colorpipeline.o colorspace.o \
        -o "$work/$program$variant" $libs
    echo "$work/$program$variant"
done
