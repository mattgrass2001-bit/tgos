#!/usr/bin/env bash
# Compiles the frame of TGOS's windows (frame.cpp, one file) into DESTDIR. It needs the base with its packages for building programs, and no network.
# DESTDIR, CXXFLAGS and LDFLAGS come from outside; it is run in an empty folder.
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODULES="${DESTDIR:?}/usr/lib64/qt6/plugins/org.kde.kdecoration3"
LIBRARIES=/usr/lib64

include=(-I/usr/include/qt6 -I/usr/include/qt6/Qt{Core,Gui} -I/usr/include/KDecoration3{,/KDecoration3,/kdecoration3} -I/usr/include/KF6/{KCoreAddons,KConfig,KConfigCore})
# no word of debugging, nothing visible but the plugin itself, and no path of this folder in the result: the same source gives the same file everywhere
flags=(-std=c++20 -fPIC -Wall -Wextra -Werror -fvisibility=hidden -fvisibility-inlines-hidden "-ffile-prefix-map=$HERE=." "-ffile-prefix-map=$PWD=."
       -DQT_PLUGIN -DQT_NO_DEBUG -DQT_NO_KEYWORDS -DQT_DISABLE_DEPRECATED_UP_TO=0x060a00)

cp "$HERE/frame.cpp" "$HERE/frame.json" .
"$LIBRARIES/qt6/libexec/moc" -DQT_PLUGIN "${include[@]}" frame.cpp -o frame.moc
# shellcheck disable=SC2086   # the flags of the image build are several words
g++ ${CXXFLAGS:--O2} "${flags[@]}" "${include[@]}" -I. -shared frame.cpp -o org.tgos.frame.so ${LDFLAGS:-} -Wl,-z,relro,-z,now -Wl,--as-needed -Wl,--no-undefined \
  "$LIBRARIES"/lib{kdecorations3.so.6,KF6CoreAddons.so.6,KF6ConfigCore.so.6,Qt6Gui.so.6,Qt6Core.so.6}
install -D -m 0755 org.tgos.frame.so "$MODULES/org.tgos.frame.so"
