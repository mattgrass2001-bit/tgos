#!/usr/bin/env bash
# KWin's library from KDE's source, with Fedora's patch and ours (../patches, in the order of their names). packaging/look/build/run.sh starts this with every other compiled part, and
# needed.sh has said before that the base's KWin is the one that the patches are for. KWin has over 900 files to compile and generate, so its own cmake does it here, and only the library
# is made. The settings are those of Fedora's package (%cmake_kf6) as far as they change what is compiled.
set -euo pipefail
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)

mkdir source
tar -xf "$SOURCES"/kwin-6.8.4.tar.xz -C source --strip-components=1
for patch in "$HERE"/../patches/*.patch; do
  echo "patch ${patch##*/}"
  patch -d source -p1 --fuzz=0 --no-backup-if-mismatch <"$patch"
done

export CFLAGS=${CXXFLAGS/-std=gnu++20 /}
CFLAGS=${CFLAGS/-fvisibility-inlines-hidden /}
# The two Qt6Tools are for the manual of the programming interface alone
cmake -S source -B build -G Ninja --log-level=WARNING -Wno-deprecated -DCMAKE_BUILD_TYPE=release -DCMAKE_{C,CXX}_FLAGS_RELEASE=-DNDEBUG -DCMAKE_SKIP_RPATH=ON -DBUILD_SHARED_LIBS=ON -DBUILD_TESTING=OFF \
  -DCMAKE_INSTALL_PREFIX=/usr -DKDE_INSTALL_{LIBDIR=/usr/lib64,LIBEXECDIR=/usr/libexec,BINDIR=/usr/bin,SYSCONFDIR=/etc,USE_QT_SYS_PATHS=ON} \
  -DCMAKE_DISABLE_FIND_PACKAGE_Qt6Tools=ON -DCMAKE_DISABLE_FIND_PACKAGE_Qt6ToolsTools=ON
ninja -C build -j "$JOBS" --quiet kwin
install -D -m 0755 build/bin/libkwin.so.6.8.4 "$DESTDIR/usr/lib64/libkwin.so.6.8.4"
