#!/usr/bin/env bash
# The style of Qt's widgets: KDE's Breeze with our patches (patches/*.patch, in the order of their names), as the plugin "tgos6". What kstyle/CMakeLists.txt of Breeze
# builds, without cmake. A new Breeze is another line in sources.txt, and a look at whether that file has changed.
source "$(dirname "${BASH_SOURCE[0]}")/../lib.sh"

tar -xf "$SOURCES"/breeze-*.tar.xz --strip-components=1 --wildcards '*/kstyle/*' '*/kdecoration/*' '*/libbreezecommon/*'
for patch in "$HERE"/patches/*.patch; do
  echo "patch ${patch##*/}"
  patch -p1 --fuzz=0 --no-backup-if-mismatch <"$patch"
done

# what cmake writes by itself: configure_file() and ecm_qt_declare_logging_category()
printf '#pragma once\n#define %s 1\n#define %s 1\n#define %s 1\n' BREEZE_HAVE_QTQUICK BREEZE_HAVE_KSTYLE HAVE_QTDBUS >gen/config-breeze.h
printf '#pragma once\n#include <QLoggingCategory>\nQ_DECLARE_LOGGING_CATEGORY(BREEZE)\n' >gen/breeze_logging.h
printf '#include "breeze_logging.h"\nQ_LOGGING_CATEGORY(BREEZE, "tgos6", QtWarningMsg)\n' >gen/breeze_logging.cpp

DEFINES+=(-DBreeze=Tgos)                    # the C++ namespace: KDE's own Breeze can be in the same program
INCLUDES+=(-Ikstyle -Ikstyle/animations -Ikstyle/debug -Ilibbreezecommon)
CXXFLAGS+=" -fno-operator-names -fno-exceptions"
kcfg kstyle/breezestyleconfigdata.kcfgc
kcfg kdecoration/breezesettings.kcfgc
moc_all {kstyle,kstyle/animations,kstyle/debug,libbreezecommon}/*.{h,cpp}
LIBS=(Qt6Core Qt6Gui Qt6Widgets Qt6DBus Qt6Quick KF6ColorScheme KF6ConfigCore KF6ConfigGui KF6GuiAddons KF6IconThemes KF6Style KF6WindowSystem)
compile_plugin usr/lib64/qt6/plugins/styles/tgos6.so {kstyle,kstyle/animations,kstyle/debug,libbreezecommon}/*.cpp
