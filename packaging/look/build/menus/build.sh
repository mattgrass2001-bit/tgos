#!/usr/bin/env bash
# What the right-click menus of the desktop, the start button and the bar cannot do in QML: menus.cpp as the module org.tgos.menus. The shortcuts and the words are Files' own.
source "$(dirname "${BASH_SOURCE[0]}")/../lib.sh"

FILES=$HERE/../filemenu
INCLUDES+=(-I"$HERE" -I"$FILES" -isystem/usr/lib64/qt6/mkspecs/linux-g++)
DEFINES+=(-DQT_NO_KEYWORDS)
CXXFLAGS+=" -Wextra -Werror"
moc_all "$FILES/words.h" "$HERE/endtask.h" "$HERE/menus.cpp"
LIBS=(KF6AuthCore KF6WindowSystem KF6KIOCore KF6KIOGui KF6KIOWidgets KF6CoreAddons KF6ConfigCore KF6GuiAddons KF6I18n KF6Service KF6WidgetsAddons Qt6Qml Qt6Widgets Qt6Gui Qt6DBus Qt6Core)
compile_plugin usr/lib64/qt6/qml/org/tgos/menus/libtgosmenus.so "$HERE/menus.cpp" "$HERE/endtask.cpp" "$FILES/shortcut.cpp" "$FILES/words.cpp"
