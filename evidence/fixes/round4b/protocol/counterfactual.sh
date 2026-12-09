#!/usr/bin/env bash
# Round 4b protocol engineer: run MY new/changed tests against the frozen pre-round-4b tree.
# A private copy of /srv/tgos-lab/snap/pre-r4b-20261204 (src, tests, packaging, data, lab) gets ONLY the test files
# below; nothing else of the current tree. Each new test must FAIL there and PASS with my changes (private tree built
# by mktree.sh = the same snapshot + only my changed files, independent of the other engineers' in-progress edits).
# usage (tgos-lab, root): bash counterfactual.sh
set -u
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SNAP=/srv/tgos-lab/snap/pre-r4b-20261204
REPO=/srv/tgos-lab/repo
T=/srv/tgos-lab/r4b-protocol/cf-tree
TESTS="tests/test_round4b_protocol.py tests/test_dashboard_packaging.py"
rm -rf "$T"; mkdir -p "$T"
for d in src tests packaging data lab; do cp -a "$SNAP/$d" "$T/$d"; done
find "$T" -name __pycache__ -prune -exec rm -rf {} +
for f in $TESTS; do cp "$REPO/$f" "$T/$f"; done
echo "# $(date -u +%FT%TZ) counterfactual: pre-r4b tree ($SNAP) + the current $TESTS"
echo "# service.py in the tree: $(sha256sum "$T/src/tgos/verifier/service.py" | cut -c1-16) (snapshot $(sha256sum "$SNAP/src/tgos/verifier/service.py" | cut -c1-16), current $(sha256sum "$REPO/src/tgos/verifier/service.py" | cut -c1-16))"
cd "$T" && PYTHONPATH=src:tests timeout 900 python3 -B -m pytest -q -p no:cacheprovider -rf --tb=line $TESTS 2>&1 \
  | grep -v '^\s*$' | grep -v '^\[verifier\]'
rm -rf "$T"
echo
echo "## the same test files with my changes (private tree: snapshot + only my changed files, mktree.sh)"
N=/srv/tgos-lab/r4b-protocol/cf-new
T=$N bash "$HERE/mktree.sh" | sed 's/^/  /'
cd "$N" && PYTHONPATH=src:tests timeout 900 python3 -B -m pytest -q -p no:cacheprovider $TESTS 2>&1 | tail -1
cd / && rm -rf "$N"
