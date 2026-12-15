#!/usr/bin/env bash
# What changed against 0.1.7: the files that lab/image-build.sh writes about an image, of 0.1.7's release and of the trial, side by side. compare-builds.sh REPO FOLDER-OF-THE-TRIAL
# A line with - stands only in 0.1.7, a line with + only in the trial.
set -uo pipefail
REPO=${1:?}; NEW=${2:?}
both() {  # an empty list would look like "no difference", so it is an error
  [[ -n "$("$1" "$OLDV")" && -n "$("$1" "$NEWV")" ]] || { echo "  NOTHING TO COMPARE in $OLDV or $NEWV"; return; }
  local d; d=$(diff <("$1" "$OLDV") <("$1" "$NEWV") | sed -n 's/^< /- /p; s/^> /+ /p'); echo "${d:-  (no difference)}"
}
section() { sed -n "/^## $2/,/^## /p" "$3/$1" | grep -v '^## '; }
files() { grep -E '^[ACD] ' "$1/image-diff-vs-bazzite.txt"; }
labels() { section image-build.txt 'labels' "$1" | grep .; }
kargs() { section kargs-and-kernel.txt '\/usr\/lib\/bootc\/kargs.d' "$1" | grep -v '^total\|^-rw'; section kargs-and-kernel.txt 'build report' "$1"; }
kernel() { section kargs-and-kernel.txt 'kernel' "$1"; section kargs-and-kernel.txt 'boot payload' "$1" | sed 's/[0-9a-f]\{50\}//g'; }
os() { section image-contents.txt '\/usr\/lib\/os-release' "$1"; section image-contents.txt '\/usr\/share\/tgos\/image-info' "$1"; }
lists() { section image-contents.txt 'units' "$1" | sed -E 's/^([-dlrwxst]+)\.? .* (\/usr.*)$/\1 \2/'; section image-contents.txt 'systemd-analyze' "$1"; section image-contents.txt 'shutdown ordering' "$1"
          section image-contents.txt 'well-known' "$1"; section image-contents.txt 'runtime' "$1"; }
for v in desktop nvidia-open; do
  OLDV="$REPO/evidence/M4/0.1.7/$v"; NEWV="$NEW/$v"
  [[ -f "$NEWV/image-build.txt" ]] || { echo "no build of $v"; continue; }
  echo "=================== $v"
  grep -E '^(image id|size|base image|base signature|tgos version|SOURCE_DATE_EPOCH)' "$OLDV/image-build.txt" "$NEWV/image-build.txt" | sed "s#^$OLDV/image-build.txt:#- #; s#^$NEWV/image-build.txt:#+ #" | sort -s -k1,1
  for w in files labels kargs kernel os lists; do echo "## $w"; both "$w"; done
  echo "## checks of the trial: lint, shim and GRUB in data/reference, the boot payload"
  tail -1 "$NEWV/bootc-lint.txt"; tail -1 "$NEWV/boot-path-refcheck.txt"
  python3 -B -I "$REPO/lab/release_judge.py" build "$NEWV" | sed "s#$NEW/##g"
  grep '^boot path digest' "$NEWV/kargs-and-kernel.txt" | awk '{split($4, a, "="); split($5, b, "="); print "boot payload before and after the build of TGOS: " (a[2] == b[2] ? "the same" : "DIFFERENT")}'
done
if [[ -f "$NEW/desktop/image-diff-vs-bazzite.txt" && -f "$NEW/nvidia-open/image-diff-vs-bazzite.txt" ]]; then
  echo "=================== the two trials: files that TGOS adds or changes in only one of them"
  diff <(files "$NEW/desktop") <(files "$NEW/nvidia-open") && echo "  (none)"
fi
