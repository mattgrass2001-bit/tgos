#!/usr/bin/bash
# Reruns the checks of E-112 from the repository's root: the new tests on the real file, on an image with none of the new files (the old image), and against mutants of the
# file (a copy of image/files with one change; the tests read it through TGOS_TEST_IMAGE_FILES). Prints one line per run.
set -u
cd "$(git rev-parse --show-toplevel)"
export PYTHONPATH=src
T=(tests/test_coredump_limit.py)
W=$(mktemp -d)
N=0
trap 'rm -rf "$W"' EXIT
last() { python3 -m pytest -q -p no:cacheprovider "$@" 2>&1 | tail -1; }
echo "== the new test file on this tree"
for t in "${T[@]}"; do printf '%-48s %s\n' "$t" "$(last "$t")"; done
echo "== the same tests on an image without the new file (the old image)"
mkdir "$W/old"
for t in "${T[@]}"; do printf '%-48s %s\n' "$t" "$(TGOS_TEST_IMAGE_FILES=$W/old last "$t")"; done
echo "== mutants: a copy of image/files with one change; every line must say 'failed'"
mutant() {  # name, test file, file below image/files, sed expression
  local d="$W/m$((++N))"; cp -r image/files "$d"; sed -i "$4" "$d/$3"
  cmp -s "image/files/$3" "$d/$3" && { echo "$1: the sed expression changed nothing"; return; }
  printf '%-46s %s\n' "$1" "$(TGOS_TEST_IMAGE_FILES=$d last "$2")"
}
movedir() {  # name, test file, new directory name below usr/lib/systemd
  local d="$W/m$((++N))"; cp -r image/files "$d"; mv "$d/usr/lib/systemd/coredump.conf.d" "$d/usr/lib/systemd/$3"
  printf '%-46s %s\n' "$1" "$(TGOS_TEST_IMAGE_FILES=$d last "$2")"
}
C=tests/test_coredump_limit.py; F=usr/lib/systemd/coredump.conf.d/90-tgos-core-size.conf
mutant "only ProcessSizeMax set" $C $F '/^ExternalSizeMax=/d'
mutant "only ExternalSizeMax set" $C $F '/^ProcessSizeMax=/d'
mutant "ProcessSizeMax left at 32G" $C $F 's/^ProcessSizeMax=2G/ProcessSizeMax=32G/'
mutant "ExternalSizeMax left at 32G" $C $F 's/^ExternalSizeMax=2G/ExternalSizeMax=32G/'
mutant "limits of 512M (ordinary cores cut)" $C $F 's/=2G$/=512M/'
mutant "limits of 2 (bytes)" $C $F 's/=2G$/=2/'
mutant "unlimited (infinity)" $C $F 's/=2G$/=infinity/'
mutant "section [Core]" $C $F 's/^\[Coredump\]/[Core]/'
mutant "core dumps stopped (Storage=none)" $C $F 's/^\[Coredump\]/[Coredump]\nStorage=none/'
mutant "compression turned off" $C $F 's/^\[Coredump\]/[Coredump]\nCompress=no/'
mutant "MaxUse changed" $C $F 's/^\[Coredump\]/[Coredump]\nMaxUse=1G/'
mutant "comment without the cost" $C $F 's/^# Cost:/# Note:/'
mutant "comment without the way back" $C $F 's/^# To change it:/# Also:/'
mutant "comment claims the freeze is gone" $C $F 's/^# Not shown on a PC:/# Shown:/'
movedir "folder named coredump.d" $C coredump.d
movedir "folder named coredump.conf" $C coredump.conf
echo "Rerun: evidence/fixes/memory-and-cores/run.sh from the repository's root."
