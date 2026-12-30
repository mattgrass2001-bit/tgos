#!/usr/bin/env bash
# packaging/look/build/run.sh asks this before it installs or compiles anything: is this part still needed on this base? 0 is yes, 3 is no. Anything else stops the build.
set -euo pipefail
source "$(dirname "${BASH_SOURCE[0]}")/../base.sh"
which_kwin
case $said in
  ours) ;;
  repaired) echo "packaging/kwin: NOTE the base's KWin $version has the color repair itself. It stays, and this folder can go"; exit 3 ;;
  *) echo "packaging/kwin: ${said#other: }" >&2; exit 1 ;;
esac
