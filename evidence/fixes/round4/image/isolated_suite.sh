#!/usr/bin/bash
# The full unit suite on the PRE-round-4 tree with ONLY the image engineer's round-4 files applied (the other
# engineers edit the shared tree concurrently, so its suite state mixes everyone's work in progress). Copies the
# frozen snapshot to /srv/tgos-lab/fix4-image/r2/isolated, overlays the image engineer's files from the repo, runs
# pytest there. Read-only towards the snapshot and the repo.
set -euo pipefail
SNAP=/srv/tgos-lab/snap/pre-r4-20261203
REPO=/srv/tgos-lab/repo
T=/srv/tgos-lab/fix4-image/r2/isolated
rm -rf "$T"; mkdir -p "$T"
cp -a "$SNAP"/. "$T"/
MINE=(src/tgos/bootentries.py src/tgos/mode.py tests/test_bootentries.py tests/test_mode.py tests/test_image_runtime.py)
while IFS= read -r f; do MINE+=("$f"); done < <(cd "$REPO" && find image -type f ! -path '*/__pycache__/*' ! -name '*.pyc')
rm -rf "$T/image"
for f in "${MINE[@]}"; do mkdir -p "$T/$(dirname "$f")"; cp -a "$REPO/$f" "$T/$f"; done
echo "overlaid ${#MINE[@]} files of the image engineer onto the snapshot:"
(cd "$T" && diff -rq --exclude=__pycache__ "$SNAP" . | sed "s|^|  |") || true
cd "$T"
PYTHONPATH=$T/src python3 -B -m pytest -q -p no:cacheprovider tests/ 2>&1 | tail -3
