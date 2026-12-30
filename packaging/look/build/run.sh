#!/usr/bin/env bash
# Compiles every part, that is every folder here and in packaging/*/ with a build.sh, and checks what comes out. It runs in a throwaway stage of the image build that starts from the same base
# as the image (image/Containerfile), as root and without a network. Nothing of the stage reaches the image but OUT.
#
# usage: packaging/look/build/run.sh SOURCES OUT        SOURCES is the folder that fetch.sh filled, OUT gets usr/lib64/qt6/plugins/... Environment: JOBS, SOURCE_DATE_EPOCH
set -euo pipefail
shopt -s nullglob
umask 022

HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
SOURCES=$(cd "${1:?usage: run.sh SOURCES OUT}" && pwd)
mkdir -p "${2:?usage: run.sh SOURCES OUT}"
OUT=$(cd "$2" && pwd)
: "${SOURCE_DATE_EPOCH:=1796083200}"
[[ -n ${JOBS:-} ]] || { JOBS=$(nproc); (( JOBS <= 4 )) || JOBS=4; }          # up to 0.9 GB each
die() { printf '%s\n' "packaging/look/build/run.sh: $1" "${@:2}" >&2; exit 1; }
[[ -z $(ls -A "$OUT") ]] || die "$OUT is not empty"

source "$HERE/parts.sh"          # PACKAGING, parts, lists

# --- 0. a part that repairs something in the base says itself whether this base still needs it (needed.sh): 0 is yes, 3 is no, and anything else stops the build --------------
for part in "${parts[@]}"; do
  folder=${part%/build.sh} answer=0
  [[ -e $folder/needed.sh ]] || continue
  bash "$folder/needed.sh" || answer=$?
  (( answer == 0 )) && continue
  (( answer == 3 )) || die "${folder#"$PACKAGING"/} does not fit this base, see above"
  left=(); for other in "${parts[@]}"; do [[ $other == "$part" ]] || left+=("$other"); done; parts=("${left[@]}")
  left=(); for list in "${lists[@]}"; do [[ $list == "$folder"/* ]] || left+=("$list"); done; lists=("${left[@]}")
done

# --- 1. the files, once more by their checksums -----------------------------------------------------------------------------------------
rpms=()
for list in "${lists[@]}"; do
  while read -r sum address _; do
    [[ -n $sum && $sum != \#* ]] || continue
    file=$SOURCES/${address##*/}
    [[ -f $file ]] || die "${file##*/} is missing. packaging/look/build/fetch.sh fetches it before the build"
    [[ $(sha256sum <"$file") == "$sum "* ]] || die "${file##*/} has not the checksum of ${list#"$PACKAGING"/}"
    [[ $list != */packages.txt ]] || rpms+=("$file")
  done <"$list"
done

# --- 2. the packages: each from the same source package as its sister in the base --------------------------------------------------------
declare -A base=()
installed=$(rpm -qa --qf '%{SOURCERPM}\n' | sort -u)
while read -r source; do base[${source%-*-*}]+=" $source"; done <<<"$installed"
listed=$(rpm -qp --nosignature --qf '%{NAME} %{VERSION}-%{RELEASE} %{SOURCERPM}\n' "${rpms[@]}")
old=()
while read -r name version source; do
  have=${base[${source%-*-*}]:-}
  [[ -z $have || "$have " == *" $source "* ]] || old+=("  $name $version is made from $source, the base has$have")
done <<<"$listed"
(( ! ${#old[@]} )) || die "The base has other versions than packages.txt. These lines have to be renewed (packaging/look/README.md, \"The compiled parts\"):" "${old[@]}"
rpm -i --replacepkgs --nodeps --nosignature --noscripts --notriggers --excludedocs "${rpms[@]}"

# --- 3. the parts, one after the other ----------------------------------------------------------------------------------------------------
work=$(mktemp -d "${TMPDIR:-/tmp}/look-build.XXXXXX"); trap 'rm -rf "$work"' EXIT
for part in "${parts[@]}"; do
  name=${part%/build.sh} name=${name#"$HERE"/} name=${name#"$PACKAGING"/} name=${name//\//-} start=$SECONDS         # frame, console-settings
  mkdir "$work/$name"
  # what Fedora builds its own programs with, C++20, no debug information, and no name of this folder in the result
  ( cd "$work/$name" && env -i PATH=/usr/bin:/usr/sbin HOME="$work" LC_ALL=C.UTF-8 TZ=UTC SOURCES="$SOURCES" DESTDIR="$OUT" JOBS="$JOBS" SOURCE_DATE_EPOCH="$SOURCE_DATE_EPOCH" \
      CXXFLAGS="-std=gnu++20 -O2 -fPIC -fvisibility=hidden -fvisibility-inlines-hidden -Wall -Werror=return-type -Werror=format-security -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=3 -D_GLIBCXX_ASSERTIONS -fstack-protector-strong -fstack-clash-protection -fcf-protection -ffile-prefix-map=$work/$name=. -ffile-prefix-map=$PACKAGING=. -ffile-prefix-map=$HERE=." \
      LDFLAGS="-Wl,-z,relro,-z,now -Wl,--as-needed -Wl,--no-undefined -Wl,-s" bash "$part" ) || die "the part $name could not be built, see above"
  echo "$name: $((SECONDS - start)) s"
done

# --- 4. what came out: the files that the parts promise and no others, and each of them fit for the image ------------------------------------
promised=$(cat /dev/null "${parts[@]/%build.sh/makes.txt}" | LC_ALL=C sort)
made=$(cd "$OUT" && find . ! -type d -printf '%P\n' | LC_ALL=C sort)
[[ "$made" == "$promised" ]] || die "The compiled files are not those of */makes.txt (< promised, > made):" "$(diff <(echo "$promised") <(echo "$made") || true)"
exported() { nm -D --defined-only --extern-only "$1" | awk '{print $NF}' | LC_ALL=C sort -u; }
soname() { readelf -dW "$1" | sed -n 's/.*(SONAME).*\[\(.*\)\]$/\1/p'; }
bad=()
while read -r path; do
  [[ -n $path ]] || continue                         # no part at all
  file=$OUT/$path
  [[ $path == usr/* ]] || bad+=("$path is outside of /usr")
  head=$(readelf -hW "$file" 2>&1 || true) parts_of=$(readelf -lW "$file" 2>&1 || true) dynamic=$(readelf -dW "$file" 2>&1 || true)
  [[ -f $file && ! -L $file && $head == *"DYN (Shared object file)"* ]] || { bad+=("$path is no shared object"); continue; }
  [[ $parts_of == *GNU_RELRO* && $dynamic == *NOW* ]] || bad+=("$path is not closed after loading (RELRO, NOW)")
  [[ $dynamic != *PATH* ]] || bad+=("$path looks for libraries in a folder of its own (RPATH)")
  ! grep -qaF -e "$work" -e "$PACKAGING" -e "$SOURCES" "$file" || bad+=("$path names a folder of the build")
  if [[ -e /$path ]]; then                           # in the place of a library of the base: the same name for the loader, and everything that programs may take from it
    [[ $(soname "$file") == "$(soname "/$path")" ]] || bad+=("$path has another name inside than the base's: $(soname "$file")")
    theirs=$(exported "/$path"); [[ -n $theirs ]] || bad+=("$path: nm finds nothing in the base's")
    # lacks.txt beside the makes.txt that names this file: what it may leave out, each name written there with the reason
    may=(); for part in "${parts[@]}"; do [[ ! -e ${part%build.sh}lacks.txt ]] || ! grep -qxF "$path" "${part%build.sh}makes.txt" || may+=("${part%build.sh}lacks.txt"); done
    gone=$(LC_ALL=C comm -13 <(cat <(exported "$file") <(grep -hv '^#' /dev/null "${may[@]}") | LC_ALL=C sort -u) <(echo "$theirs"))
    [[ -z $gone ]] || bad+=("$path lacks what the base's gives to programs: ${gone//$'\n'/ }")
  else
    others=$(exported "$file" | grep -vxE 'qt_plugin_(query_metadata_v2|instance)' || true)
    [[ -z $others ]] || bad+=("$path exports more than Qt asks for: ${others//$'\n'/ }")
  fi
  linked=$(ldd -r "$file" 2>&1 || true)
  missing=$(grep -E 'not found|undefined symbol' <<<"$linked" || true)
  [[ -z $missing ]] || bad+=("$path needs what the base does not have:" "$missing")
  # a library that came with packages.txt is here and not in the image
  owners=$(awk '$3 ~ /^\// {print $3}' <<<"$linked" | xargs -r rpm -qf --qf '%{NAME}\n' | sort -u)
  only=$(comm -12 <(echo "$owners") <(cut -d' ' -f1 <<<"$listed" | sort -u))
  [[ -z $only ]] || bad+=("$path needs a library that only the package ${only//$'\n'/, } of packages.txt has")
  echo "compiled-check: $path $(stat -c %s "$file") bytes, sha256 $(sha256sum <"$file" | cut -d' ' -f1), $(grep -c '=> /' <<<"$linked") libraries, all of them in the base"
done <<<"$made"
(( ! ${#bad[@]} )) || die "${bad[@]}"
find "$OUT" -mindepth 1 -type d -exec chmod 0755 {} +
find "$OUT" -type f -exec chmod 0755 {} +
find "$OUT" -exec touch -h -d "@$SOURCE_DATE_EPOCH" {} +
