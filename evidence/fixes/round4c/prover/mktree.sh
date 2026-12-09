#!/bin/bash
# Prover (round 4c): a private copy of the shared tree under $1 (default /srv/tgos-lab/prover4c/tree). The shared repo is only read.
set -eu
D=${1:-/srv/tgos-lab/prover4c/tree}; R=/srv/tgos-lab/repo
rm -rf "$D"; mkdir -p "$D/evidence/fixes/round4c/engineer"
for d in src tests data tools packaging image lab bench; do cp -r "$R/$d" "$D/"; done
# tests/test_round4c.py::test_cover_early_words_fixture_matches_the_kernel runs this script of the engineer's evidence folder
cp "$R/evidence/fixes/round4c/engineer/early_words_in_kernel.py" "$D/evidence/fixes/round4c/engineer/"
find "$D" -name __pycache__ -type d -prune -exec rm -rf {} +
echo "$D: cmdline.py $(sha256sum "$D/src/tgos/policy/cmdline.py" | cut -c1-12), checks.py $(sha256sum "$D/src/tgos/policy/checks.py" | cut -c1-12), test_round4c.py $(sha256sum "$D/tests/test_round4c.py" | cut -c1-12)"
