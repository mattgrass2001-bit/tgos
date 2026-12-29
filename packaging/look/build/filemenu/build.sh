#!/usr/bin/env bash
# What a right click on files offers, in Files and on the desktop (items.cpp), as the plugin that KDE's file libraries load for each such menu.
source "$(dirname "${BASH_SOURCE[0]}")/../lib.sh"

DEFINES+=(-DQT_NO_KEYWORDS -DQT_NO_CAST_FROM_ASCII -DQT_DISABLE_DEPRECATED_UP_TO=0x060a00)
CXXFLAGS+=" -Wextra -Werror"                 # it runs inside of the desktop: what the compiler doubts does not come in
INCLUDES+=(-I"$HERE" -isystem/usr/lib64/qt6/mkspecs/linux-g++)      # a header of KIO asks for qplatformdefs.h
moc_all "$HERE"/*.h "$HERE"/*.cpp
LIBS=(KF6KIOCore KF6KIOGui KF6KIOWidgets KF6CoreAddons KF6ConfigCore KF6GuiAddons KF6I18n KF6Service KF6Solid KF6WidgetsAddons Qt6Widgets Qt6Gui Qt6DBus Qt6Core)
compile_plugin usr/lib64/qt6/plugins/kf6/kfileitemaction/org.tgos.filemenu.so "$HERE"/*.cpp
