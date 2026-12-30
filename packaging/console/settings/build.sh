#!/usr/bin/env bash
# The page "Console Mode" in Settings, as the plugin that KDE's System Settings loads. packaging/look/build/run.sh starts this with every other compiled part.
source "$(dirname "${BASH_SOURCE[0]}")/../../look/build/lib.sh"

cp "$HERE"/page.json "$HERE"/main.qml .
# KDE's forms are drawn by the base's own files, and Settings shows an empty page when one of them no longer knows a word of ours. `kcm`, which is page.cpp, is known only while the page runs
/usr/lib64/qt6/bin/qmllint --unqualified disable --max-warnings 0 main.qml
# where Settings looks for a page: qrc:/kcm/<name of the plugin>/main.qml
printf '<RCC><qresource prefix="/kcm/kcm_tgos_console"><file>main.qml</file></qresource></RCC>\n' >page.qrc
/usr/lib64/qt6/libexec/rcc --name page -o gen/resources.cpp page.qrc

DEFINES+=(-DQT_NO_KEYWORDS -DQT_NO_CAST_FROM_ASCII)
CXXFLAGS+=" -Wextra -Werror"
INCLUDES+=(-I.)
moc_all "$HERE/page.cpp"
LIBS=(KF6KCMUtilsQuick KF6KCMUtilsCore KF6CoreAddons Qt6Qml Qt6Core)
compile_plugin usr/lib64/qt6/plugins/plasma/kcms/systemsettings/kcm_tgos_console.so "$HERE/page.cpp"
