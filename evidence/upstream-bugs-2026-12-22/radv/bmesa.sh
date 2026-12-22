#!/bin/sh
# bmesa.sh DIR: build only RADV (with ACO, without LLVM) and the shim that stands in for the kernel driver
cd /w/$1 && { [ -d b ] || meson setup b -Dbuildtype=debugoptimized -Db_ndebug=true -Dvulkan-drivers=amd -Dgallium-drivers= -Dplatforms= -Dllvm=disabled -Dglx=disabled -Degl=disabled -Dgbm=disabled -Dopengl=false -Dgles1=disabled -Dgles2=disabled -Dvideo-codecs= -Dtools=drm-shim -Dvulkan-layers= >b.log 2>&1; } || { tail -20 b.log; exit 1; }
ninja -C b >>b.log 2>&1 || { tail -30 b.log; exit 1; }; echo "$1 built"
