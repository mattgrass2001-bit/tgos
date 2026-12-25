#!/usr/bin/env bash
# The frame of TGOS's windows (frame.cpp, one file), as the plugin that KWin asks for by the name in the looks' defaults.
source "$(dirname "${BASH_SOURCE[0]}")/../lib.sh"

DEFINES+=(-DQT_NO_KEYWORDS -DQT_DISABLE_DEPRECATED_UP_TO=0x060a00)
CXXFLAGS+=" -Wextra -Werror"                 # KWin runs it for every window: what the compiler doubts does not come in
moc_all "$HERE/frame.cpp"
LIBS=(kdecorations3 KF6CoreAddons KF6ConfigCore Qt6Gui Qt6Core)          # nothing of KWin's own insides
compile_plugin usr/lib64/qt6/plugins/org.kde.kdecoration3/org.tgos.frame.so "$HERE/frame.cpp"
