#!/bin/bash
# Skeptic (diff4b-system), S4B-1: rebuild the private trees the other scripts use. Copies the repository's src, tests, data, ... to W/tree, and makes the
# three candidates from it with the *.patch files next to this script. The repository itself is only read.
#   fix-map       the reviewer's fix: as_written() for a whole list in one pass (nothing else)
#   fix-bound     only a bound: kcmd.parse() tokenises at most 16 KiB of a line that is longer than the kernel keeps (and so fails MB-2 already)
#   fix-complete  both, the other superlinear paths made linear, and one IOMMU finding per parameter and effect
# The patches are for cmdline.py 1bc2448f9870 and checks.py b518486be169 (round 4b as reviewed). usage (tgos-lab, root): bash mktrees.sh [W]
set -eu
E=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd); W=${1:-/srv/tgos-lab/r4b-skeptic-system}; R=/srv/tgos-lab/repo
mkdir -p "$W"; cd "$W"; rm -rf tree fix-map fix-bound fix-complete; mkdir tree
for d in src tests data tools packaging image lab bench; do cp -r "$R/$d" tree/; done
find tree -name __pycache__ -type d -prune -exec rm -rf {} +
for v in fix-map fix-bound fix-complete; do
  cp -r tree $v; (cd $v && GIT_CEILING_DIRECTORIES="$W" git apply -p1 "$E/$v.patch")
  echo "$v: cmdline.py $(sha256sum $v/src/tgos/policy/cmdline.py | cut -c1-12), checks.py $(sha256sum $v/src/tgos/policy/checks.py | cut -c1-12)"
done
