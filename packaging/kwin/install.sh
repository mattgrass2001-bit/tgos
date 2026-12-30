#!/usr/bin/env bash
# Puts KWin's library with the color repair (library/, compiled in the first stage of image/Containerfile) in the place of the base's, and looks at what is there then: it is the file that
# this build made, KWin and all its parts find in it what they need, KWin keeps its one right, and KWin starts. A base whose own KWin has the first half of the repair (base.sh) keeps that one.
#
# usage: packaging/kwin/install.sh /        COMPILED=FOLDER is where packaging/look/build/run.sh has put the compiled parts, /compiled in the image build
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
. "$here/base.sh"
stop() { echo "kwin-check: $*" >&2; exit 1; }
program=/usr/bin/kwin_wayland
[[ ${1:-} == / ]] || { echo "packaging/kwin: only the image itself has a KWin, not the folder ${1:-}"; exit 0; }

which_kwin
made=${COMPILED:-/compiled}/$(<"$here/library/makes.txt")
case $said in
  repaired) echo "packaging/kwin: NOTE the base's KWin $version has merge request 10567 itself. It stays. Read packaging/kwin/README.md, \"When the base has another KWin\": if the rest is missing, games may stutter with HDR again"; name="the base's own" ;;
  ours)
    [[ -f $made ]] || stop "the library is missing: the first stage of image/Containerfile has not made $made (packaging/kwin/README.md)"
    has "$mark" "$made" || stop "$made has not the color repair"
    place=$(realpath -e "$file")
    [[ $place == */"${made##*/}" ]] || stop "KWin loads ${place##*/}, and the library made here is ${made##*/}"
    install -m 0755 "$made" "$place.new"; mv -f "$place.new" "$place"
    [[ $(sha256sum <"$file") == "$(sha256sum <"$made")" ]] || stop "$file is not the file that this build made"
    name="ours of $ours" ;;
  *) stop "${said#other: }" ;;
esac

# every program and plugin of KWin in the image, which all come from Fedora's build, finds in the library what it needs. "different size" is a class or a
# variable that the library now has in another form than the program was built for
mapfile -t users < <(rpm -ql kwin kwin-libs kwin-common | while read -r f; do [[ ! -f $f || -L $f ]] || ! grep -qaF libkwin.so.6 "$f" || echo "$f"; done)
[[ " ${users[*]} " == *" $program "* ]] || stop "$program does not load libkwin.so.6 anymore"
for f in "${users[@]}"; do
  missing=$(ldd -r "$f" 2>&1 | grep -E 'not found|undefined symbol|different size' || true)
  [[ -z $missing ]] || stop "$f does not find what it needs: $missing"
done
# image/build/root-programs.py compares the right with its list, later in the build. Here it is asked for by its name, because writing to a file takes it away
rights=$(getcap "$program")
[[ $rights == "$program cap_sys_nice=ep" ]] || stop "$program has another right than cap_sys_nice=ep: ${rights:-none}"

# A start without a screen, with one Wayland program in it. The program is a copy, because the build may not start a program that has a right which the build has not. It keeps its
# name, by which KWin knows itself
dir=$(mktemp -d); trap 'rm -rf "$dir"' EXIT
cp "$program" "$dir/kwin_wayland"; mkdir -m 0700 "$dir/run"
kwin() { env -i PATH=/usr/bin LC_ALL=C.UTF-8 HOME="$dir" XDG_RUNTIME_DIR="$dir/run" QT_FORCE_STDERR_LOGGING=1 timeout 120 "$dir/kwin_wayland" "$@" 2>&1; }
# GitHub's build container may not give a program real time, and KWin says so before its version (E-1180)
answer=$(kwin --version) || stop "KWin does not start: $answer"
says=$(grep "^kwin " <<<"$answer") || stop "KWin does not say its version: $answer"
[[ $says == "kwin ${version%-*}" ]] || stop "KWin says that it is '$says', and its package is $version"
log=$(kwin --virtual --no-lockscreen --no-global-shortcuts --exit-with-session "sh -c 'wayland-info >$dir/seen'") || stop "KWin does not run without a screen: $log"
grep -q "interface: 'wl_compositor'" "$dir/seen" || stop "a program does not find KWin: $log"
echo "kwin-check: $says with the library $name, sha256 $(sha256sum <"$file" | cut -d' ' -f1). ${#users[@]} files of KWin's find what they need, and it starts"
