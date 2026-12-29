#!/usr/bin/env bash
# The style of Qt's widgets: KDE's Breeze with our patches (patches/*.patch, in the order of their names), as the plugin "tgos6". What kstyle/CMakeLists.txt of Breeze
# builds, without cmake. A new Breeze is another line in sources.txt, and a look at whether that file has changed.
source "$(dirname "${BASH_SOURCE[0]}")/../lib.sh"

tar -xf "$SOURCES"/breeze-*.tar.xz --strip-components=1 --wildcards '*/kstyle/*' '*/kdecoration/*' '*/libbreezecommon/*'
for patch in "$HERE"/patches/*.patch; do
  echo "patch ${patch##*/}"
  patch -p1 --fuzz=0 --no-backup-if-mismatch <"$patch"
done

# KDE's newer programs draw with QML files. qml/base.patch changes the base's own. qml/whole/ has the ones that the base holds only in compiled form, inside a program: pages
# of Settings, the question for the administrator's password, the questions of other programs. Their paths are the ones inside of the program.
# They are compiled into the plugin, which offers them to Qt in place of KDE's (kstyle/tgosqml.cpp). No file of the base changes
for pages in plasma-desktop-6.8.4-2 plasma-workspace-6.8.4-2 polkit-kde-6.8.4-1 xdg-desktop-portal-kde-6.8.4-2; do
  have=$(rpm -q --qf '%{NAME}-%{VERSION}-%{RELEASE}' "${pages%-*-*}")
  [[ $have == "$pages".* ]] || { echo "qml/whole/ comes from $pages, the base has $have: Fedora may have repaired one of these files. Compare them with the new ones and change this line" >&2; exit 1; }
done
cp -r "$HERE"/qml/whole qml
while read -r file; do install -Dpm 0644 "/usr/lib64/qt6/qml/$file" "qml/$file"; done < <(sed -n 's,^--- a/,,p' "$HERE"/qml/base.patch)
patch -d qml -p1 --fuzz=0 --no-backup-if-mismatch <"$HERE"/qml/base.patch
# qml/programs/PACKAGE.patch changes the files inside of an everyday program (packaging/apps), or of one that the base has. The original comes out of the very program that goes
# into the image (qml/originals.py), so a new version of it goes on by itself until it has changed the lines that a patch is about. Then the build stops here.
APPS=$HERE/../../../apps
for changes in "$HERE"/qml/programs/*.patch; do
  package=$(basename "$changes" .patch) found=("$APPS"/rpms/"$package"-[0-9]*.rpm)
  if (( ${#found[@]} == 1 )); then
    mkdir -p "programs/$package"
    rpm2cpio "${found[0]}" | (cd "programs/$package" && cpio -id --quiet './usr/bin/*' './usr/lib64/*')
    mapfile -t files < <(find "programs/$package" -type f)
  elif mapfile -t files < <(rpm -ql "$package" 2>/dev/null | grep -E '^/usr/(bin|lib64)/'); (( ! ${#files[@]} )); then
    [[ ! -e $APPS ]] || { echo "qml/programs/$package.patch: neither the base nor packaging/apps/rpms has the package $package. packaging/apps/fetch.sh brings the everyday programs before the build" >&2; exit 1; }
    echo "qml/programs/$package.patch: this version comes without the everyday programs"
    continue
  fi
  python3 -I "$HERE/qml/originals.py" "$changes" qml "${files[@]}"
  patch -d qml -p1 --fuzz=0 --no-backup-if-mismatch <"$changes"
done
number=0; units="" rows=""
while read -r file; do
  (cd qml && /usr/lib64/qt6/libexec/qmlcachegen --only-bytecode --resource-path "/$file" -o "../gen/qmlunit$number.cpp" "$file")
  space=$(sed -n 's/^namespace \(_[A-Za-z0-9_]*\) {.*/\1/p' "gen/qmlunit$number.cpp" | head -1)
  units+="namespace QmlCacheGeneratedCode { namespace $space { extern const unsigned char qmlData[]; extern const QQmlPrivate::AOTCompiledFunction aotBuiltFunctions[];
static const QQmlPrivate::CachedQmlUnit unit = {reinterpret_cast<const QV4::CompiledData::Unit *>(&qmlData), &aotBuiltFunctions[0], nullptr}; } }
"
  rows+="    {\"$file\", &QmlCacheGeneratedCode::$space::unit},
"
  number=$((number + 1))
done < <(cd qml && find . -name '*.qml' -printf '%P\n' | LC_ALL=C sort)
printf '#include "tgosqml.h"\n%snamespace Breeze::Qml\n{\nextern const Unit units[] = {\n%s    {nullptr, nullptr}};\nextern const int unitCount = %d;\n}\n' "$units" "$rows" "$number" >gen/qmlunits.cpp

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
LIBS=(Qt6Core Qt6Gui Qt6Widgets Qt6DBus Qt6Qml Qt6Quick KF6ColorScheme KF6ConfigCore KF6ConfigGui KF6CoreAddons KF6GuiAddons KF6I18n KF6IconThemes KF6Style KF6WindowSystem)
compile_plugin usr/lib64/qt6/plugins/styles/tgos6.so {kstyle,kstyle/animations,kstyle/debug,libbreezecommon}/*.cpp
