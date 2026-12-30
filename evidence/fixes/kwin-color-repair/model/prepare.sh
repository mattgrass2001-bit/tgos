#!/bin/bash
# prepare.sh KWIN_TREE NAME: the folder kw/NAME that build.sh compiles, from a checkout of KWin's source and the stand-ins beside this script.
# KWin's own files are copied unchanged; the stand-ins take the place of the headers that need a graphics device or the whole of KWin.
set -euo pipefail
tree=$1 name=$2
here=$(cd "$(dirname "$0")" && pwd)
to=$here/kw/$name
rm -rf "$to"; mkdir -p "$to"
cp -r "$here/stand-ins/." "$to/"
cp "$tree"/src/backends/drm/drm_colorop.{h,cpp} "$to/"
cp "$tree"/src/core/{colorpipeline,colorspace,colorlut3d,colortransformation,colorpipelinestage}.{h,cpp} "$to/"
cp "$tree/src/utils/envvar.h" "$to/utils/"
