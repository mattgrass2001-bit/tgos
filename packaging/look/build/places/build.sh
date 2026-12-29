#!/usr/bin/env bash
# The list of places and drives of Files and of every "Open" and "Save" window: KDE's library KIOFileWidgets with our patches (patches/*.patch, in the order of their names).
# It takes the place of the base's own file, so its version has to be the base's, and what it gives to programs has to be the same (run.sh compares them). What
# src/filewidgets/CMakeLists.txt of KIO builds, without cmake. A new KIO is another line in sources.txt, and a look at whether that file has changed.
source "$(dirname "${BASH_SOURCE[0]}")/../lib.sh"

have=$(rpm -q --qf '%{VERSION}-%{RELEASE}' kf6-kio-file-widgets)
[[ $have == 6.33.0-2.* ]] || { echo "the sources are those of kf6-kio 6.33.0-2, the base has $have: take the new sources, and look whether Fedora has patched src/filewidgets" >&2; exit 1; }
tar -xf "$SOURCES"/kio-*.tar.xz --strip-components=1 --wildcards '*/src/filewidgets/*' '*/src/new_file_templates/*' '*/src/core/*_p.h' '*/src/widgets/*_p.h' '*/src/*_p.h'
for patch in "$HERE"/patches/*.patch; do
  echo "patch ${patch##*/}"
  patch -p1 --fuzz=0 --no-backup-if-mismatch <"$patch"
done

# what cmake writes by itself: configure_file(), ecm_qt_declare_logging_category(), the dialog's form and the templates of new files
: >gen/config-kiofilewidgets.h
log() {  # log HEADER IDENTIFIER CATEGORY
  printf '#pragma once\n#include <QLoggingCategory>\nQ_DECLARE_LOGGING_CATEGORY(%s)\n' "$2" >"gen/$1.h"
  printf '#include "%s.h"\nQ_LOGGING_CATEGORY(%s, "%s", QtWarningMsg)\n' "$1" "$2" "$3" >"gen/$1.cpp"
}
log kfilefiltercombo_debug KIO_KFILEWIDGETS_KFILEFILTERCOMBO kf.kio.filewidgets.kfilefiltercombo
log kfilewidgets_debug KFILEWIDGETS_LOG kf.kio.filewidgets.kfilewidgets
/usr/lib64/qt6/libexec/uic --tr tr2i18n --include KLocalizedString src/filewidgets/knewfilemenu_newfiledialog.ui -o gen/ui_knewfilemenu_newfiledialog.h
/usr/lib64/qt6/libexec/rcc --name templates src/new_file_templates/templates.qrc -o gen/qrc_templates.cpp

DEFINES+=(-DTRANSLATION_DOMAIN='"kio6"' -DWITH_QTDBUS -DQT_DBUS_LIB -DKF6KIOFileWidgets_EXPORTS
  -DQT_NO_CAST_TO_ASCII -DQT_NO_CAST_FROM_ASCII -DQT_NO_URL_CAST_FROM_STRING -DQT_NO_CAST_FROM_BYTEARRAY -DQT_USE_QSTRINGBUILDER -DQT_NO_NARROWING_CONVERSIONS_IN_CONNECT
  -DQT_NO_KEYWORDS -DQT_NO_FOREACH -DQT_STRICT_ITERATORS)          # KDEFrameworkCompilerSettings
INCLUDES+=(-isystem/usr/lib64/qt6/mkspecs/linux-g++ -isystem/usr/include/KF6/KIOCore/kio -isystem/usr/include/KF6/KIOGui/kio -isystem/usr/include/KF6/KIOWidgets/kio -Isrc/filewidgets -Isrc/core -Isrc/widgets -Isrc)
sources=()                                        # those that CMakeLists.txt names, no others
while read -r file; do sources+=("src/filewidgets/$file"); done < <(sed -n '/^target_sources(/,/^)/p' src/filewidgets/CMakeLists.txt | grep -oE '^ *[a-z]+\.cpp' | tr -d ' ')
moc_all src/filewidgets/*.h "${sources[@]}"
LIBS=(KF6KIOCore KF6KIOGui KF6KIOWidgets KF6Bookmarks KF6BookmarksWidgets KF6ColorScheme KF6Completion KF6ConfigCore KF6ConfigGui KF6CoreAddons KF6GuiAddons KF6I18n KF6IconThemes
  KF6IconWidgets KF6ItemViews KF6Service KF6Solid KF6WidgetsAddons Qt6Core Qt6DBus Qt6Gui Qt6Widgets Qt6Xml)
compile_library usr/lib64/libKF6KIOFileWidgets.so.6.33.0 "${sources[@]}"
