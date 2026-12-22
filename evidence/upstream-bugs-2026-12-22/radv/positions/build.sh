#!/bin/sh
# build.sh: the shaders, the wrapper and the test program of the review
cd "$(dirname "$(readlink -f "$0")")" && for s in v.vert f.frag t.tesc e.tese g.geom c.comp r.rgen m.rmiss; do glslangValidator -V --target-env vulkan1.3 -o ${s%%.*}.spv $s >/dev/null || exit 1; done
gcc -O1 -g -w -o xtra xtra.c -lvulkan -ldl && gcc -O1 -shared -fPIC $(pkg-config --cflags libdrm) -o shim.so shim.c -ldl
