#!/usr/bin/env bash
# packaging/look/build/run.sh asks this before it installs or compiles anything: is this part still needed on this base? 0 is yes, 3 is no. Anything else stops the build.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../base.sh"
which_kwin
case $said in
  ours) ;;
  repaired) echo "packaging/kwin: NOTE the base's KWin $version has merge request 10567 itself. It stays. Read packaging/kwin/README.md, \"When the base has another KWin\": if the rest is missing, games may stutter with HDR again"; exit 3 ;;
  *) echo "packaging/kwin: ${said#other: }" >&2; exit 1 ;;
esac
