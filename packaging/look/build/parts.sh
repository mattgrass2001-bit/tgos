# For fetch.sh and run.sh, which know HERE: the parts, and the lists of what they need.
#
# A part is a folder with a build.sh. Most are here. Another folder of packaging/ can bring one along (console/settings), with a packages.txt of its own, and takes it with it when it is left out.
# shellcheck shell=bash
PACKAGING=$HERE
parts=("$HERE"/*/build.sh)
lists=("$HERE/packages.txt" "$HERE"/*/sources.txt)
if [[ $HERE == */packaging/look/build ]]; then
  PACKAGING=${HERE%/look/build}
  for part in "$PACKAGING"/*/*/build.sh; do
    parts+=("$part")
    for list in "${part%/build.sh}"/{packages,sources}.txt; do [[ ! -e $list ]] || lists+=("$list"); done
  done
fi
