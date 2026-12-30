# For library/needed.sh and install.sh: which KWin the base has, and whether that one has the first half of the color repair itself, KWin's merge request 10567, on which our patches do not fit.
# shellcheck shell=bash
ours=6.8.4-3                       # the version and Fedora's build of it that patches/ and library/ were made for: library/build.sh starts from exactly its source
theirs=supportsColorPipeline       # a function that KWin's merge request 10567 adds, by its name in the library
mark=KWIN_DRM_POST_BLEND_OFFLOAD   # a variable that patches/0007 adds: the library made here has it, and no other
file=/usr/lib64/libkwin.so.6

has() { grep -qaF "$1" "$2"; }                                  # has WORD LIBRARY

which_kwin() {  # sets version, and says "ours", "repaired" or "other: why"
  local list real sum
  version=$(rpm -q --qf '%{VERSION}-%{RELEASE}\n' kwin-libs) || { said="other: the base has no package kwin-libs"; return; }
  real=$(realpath -e "$file") || { said="other: $file is missing"; return; }
  list=$(rpm -q --qf '[%{FILEDIGESTS} %{FILENAMES}\n]' kwin-libs)
  sum=$(sed -n "s|^\([0-9a-f]\{64\}\) $real\$|\1|p" <<<"$list")
  # The lab lays a change over a finished TGOS, whose library is the one of this folder. The repair counts as the base's only in the package's own file
  if [[ $sum && $(sha256sum <"$real") == "$sum "* ]] && has "$theirs" "$real"; then said=repaired
  elif [[ $version == "$ours".* ]]; then said=ours
  else said="other: the base has KWin $version, and packaging/kwin was made for $ours. Nothing in that library says that it has merge request 10567 itself. Read packaging/kwin/README.md, \"When the base has another KWin\""; fi
}
