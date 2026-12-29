# For the build.sh of a part: source "$(dirname "${BASH_SOURCE[0]}")/../lib.sh"
#
# run.sh starts each build.sh in an empty folder of its own, with SOURCES (what fetch.sh brought), DESTDIR, CXXFLAGS, LDFLAGS and JOBS. A part then says where its headers
# are, what has to be generated, and which files become the plugin:
#
#   INCLUDES+=(-I"$HERE"); DEFINES+=(-DName=Other)          for the compiler and for moc
#   kcfg settings.kcfgc                                     gen/settings.h and gen/settings.cpp, from the .kcfg that it names
#   moc_all "$HERE"/*.h "$HERE"/*.cpp                       gen/moc_NAME.cpp and gen/NAME.moc, only for files that need it; call it once
#   LIBS=(Qt6Widgets KF6CoreAddons)
#   compile_plugin usr/lib64/qt6/plugins/KIND/NAME.so "$HERE"/*.cpp     takes everything in gen/ too
#   compile_library usr/lib64/libNAME.so.6.33.0 src/*.cpp               in the place of a library of the base, with our patches
# shellcheck shell=bash
set -euo pipefail
shopt -s nullglob
HERE=$(cd "$(dirname "$0")" && pwd)
mkdir -p gen obj

# every module of Qt and KDE that packages.txt has put here: another package needs no change of this line
INCLUDES=(-Igen -isystem/usr/include/qt6)
for module in /usr/include/qt6/*/ /usr/include/KF6/*/ /usr/include/KDecoration3/; do INCLUDES+=("-isystem${module%/}"); done
DEFINES=(-DQT_NO_DEBUG -DNDEBUG)
LIBS=()

kcfg() { /usr/libexec/kf6/kconfig_compiler_kf6 "$(dirname "$1")/$(sed -n 's/^File=//p' "$1")" "$1" -d gen/; }

moc_all() {
  local file base
  # shellcheck disable=SC2086
  g++ $CXXFLAGS -dM -E -x c++ /dev/null >gen/predefined.h
  for file; do
    base=${file##*/}; base=${base%.*}
    if [[ $file == *.h ]]; then
      grep -qE '\bQ_(OBJECT|GADGET|NAMESPACE)(_EXPORT)?\b' "$file" || continue
      set -- "-f${file##*/}" -o "gen/moc_$base.cpp"          # it includes the header by its bare name
    else
      grep -qF "#include \"$base.moc\"" "$file" || continue
      set -- -i -o "gen/$base.moc"
    fi
    /usr/lib64/qt6/libexec/moc "${DEFINES[@]}" "${INCLUDES[@]/#-isystem/-I}" --include gen/predefined.h "$@" "$file"
  done
}

compile() {  # compile SOURCE: one file, with what the compiler says in one piece
  local out=obj/${1//\//_}.o
  # shellcheck disable=SC2086
  g++ $CXXFLAGS $PART_FLAGS -c -o "$out" "$1" >"$out.log" 2>&1 || { echo "--- $1"; cat "$out.log"; exit 255; } >&2
  [[ ! -s $out.log ]] || { echo "--- $1"; cat "$out.log"; }
}

compile_objects() {  # compile_objects PATH SOURCE...: obj/*.o, from the sources and from everything in gen/
  local to=$1 moc; shift
  for moc in gen/moc_*.cpp; do                    # all in one go, except those that a source reads itself, as KDE's often do
    grep -qsF "\"${moc##*/}\"" "$@" || echo "#include \"${moc##*/}\"" >>gen/all-mocs.cpp
  done
  export -f compile; export PART_FLAGS="${DEFINES[*]} ${INCLUDES[*]}"
  find gen -name '*.cpp' ! -name 'moc_*' -print0 | cat <(printf '%s\0' "$@") - | xargs -0 -n 1 -P "$JOBS" bash -c 'compile "$1"' _ || { echo "$to: not compiled, see above" >&2; exit 1; }
}

link_objects() {  # link_objects PATH OPTION...
  local to=$DESTDIR/$1; shift
  mkdir -p "${to%/*}"
  # shellcheck disable=SC2046,SC2086
  g++ -shared $CXXFLAGS $LDFLAGS "$@" -o "$to" $(printf '%s\n' obj/*.o | LC_ALL=C sort) "${LIBS[@]/#/-l}"
}

compile_plugin() {  # compile_plugin PATH SOURCE...
  compile_objects "$@"
  # Qt finds a plugin by these two names. Everything else stays inside, so two plugins of one origin can live in one process
  echo '{ global: qt_plugin_query_metadata_v2; qt_plugin_instance; local: *; };' >gen/exports
  link_objects "$1" -Wl,--version-script=gen/exports
}

compile_library() {  # compile_library PATH SOURCE...: in the place of a library of the base. PATH is the file with the whole version, NAME.so.6.33.0, and programs ask for NAME.so.6
  compile_objects "$@"
  local name=${1##*/}
  link_objects "$1" "-Wl,-soname,${name%.*.*}"
}
