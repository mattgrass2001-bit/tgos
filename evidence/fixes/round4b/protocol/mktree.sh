#!/usr/bin/env bash
# Round 4b protocol engineer: a PRIVATE tree = the frozen pre-round-4b snapshot + ONLY my changed files, so that my
# tests and live runs do not depend on the other engineers' in-progress edits of the shared repo.
# usage (tgos-lab, root): [T=DIR] bash mktree.sh  -> DIR, default /srv/tgos-lab/r4b-protocol/tree (printed: files, hashes)
set -eu
SNAP=/srv/tgos-lab/snap/pre-r4b-20261204
REPO=/srv/tgos-lab/repo
T=${T:-/srv/tgos-lab/r4b-protocol/tree}
MINE="src/tgos/verifier/service.py src/tgos/cli.py packaging/dashboard/tgos-status.service packaging/dashboard/README.md lab/verifier-start.sh
      tests/test_round4b_protocol.py tests/test_dashboard_packaging.py"
rm -rf "$T"; mkdir -p "$T"
for d in src tests packaging data lab image tools bench; do cp -a "$SNAP/$d" "$T/$d"; done
find "$T" -name __pycache__ -prune -exec rm -rf {} +
for f in $MINE; do cp "$REPO/$f" "$T/$f"; echo "# mine: $f $(sha256sum "$T/$f" | cut -c1-16)"; done
echo "# private tree $T = $SNAP + the files above ($(date -u +%FT%TZ))"
