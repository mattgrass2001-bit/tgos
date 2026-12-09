#!/bin/bash
# Private tree for the bootpath engineer: the pre-round-4b snapshot plus ONLY the files this engineer owns, taken from the
# shared repo. Runs of it are independent of the other engineers' edits in progress. usage: bash mktree.sh [TREE]
set -eu
SNAP=/srv/tgos-lab/snap/pre-r4b-20261204; REPO=/srv/tgos-lab/repo; TREE=${1:-/srv/tgos-lab/r4b-bootpath/tree}
MINE="src/tgos/policy/measured.py src/tgos/policy/wellknown.py src/tgos/eventlog data/reference tools/refvalues.py
      tests/test_image_runtime.py tests/test_bootpath_r4b.py tests/fixtures/eventlogs tests/fixtures/kernel tests/vectors/fc45-mokpolicy"
rm -rf "$TREE"; mkdir -p "$TREE"
for d in src tests image lab data tools packaging bench; do [ -e "$SNAP/$d" ] && cp -r "$SNAP/$d" "$TREE/"; done
find "$TREE" -name __pycache__ -prune -exec rm -rf {} +
for f in $MINE; do [ -e "$REPO/$f" ] || { echo "missing: $f"; continue; }; rm -rf "${TREE:?}/$f"; mkdir -p "$(dirname "$TREE/$f")"; cp -r "$REPO/$f" "$TREE/$f"; done
find "$TREE" -name __pycache__ -prune -exec rm -rf {} +
echo "tree $TREE: snapshot + $(echo $MINE | wc -w) owned paths"
