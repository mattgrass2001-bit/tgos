#!/bin/bash
# V=NAME build.sh: compiles the model with the files of kw/NAME (prepare.sh) to match-NAME. Needs g++ 14, Qt 6 (Gui), libdrm and lcms2 with their headers.
set -euo pipefail
cd "$(dirname "$0")"
V=${V:-series}
g++-14 -std=c++23 -O2 -w -fPIC -include kw/$V/utils/common.h -include kw/$V/kwin_drm_log.h -Ikw/$V $(pkg-config --cflags Qt6Gui libdrm lcms2) main.cpp logcat.cpp kw/$V/{colorpipeline,colorspace,drm_colorop,colorlut3d,colortransformation,colorpipelinestage}.cpp -o match-$V $(pkg-config --libs Qt6Gui libdrm lcms2)
