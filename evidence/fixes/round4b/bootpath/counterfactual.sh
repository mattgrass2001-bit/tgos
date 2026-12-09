#!/bin/bash
# Counterfactual: the round-4b bootpath tests (tests/test_bootpath_r4b.py with their fixtures and the new genuine vector) on the
# pre-round-4b code and reference data (/srv/tgos-lab/snap/pre-r4b-20261204), and the same tests on the current files.
# usage (tgos-lab): bash counterfactual.sh > counterfactual-pre-r4b.txt 2>&1
set -u
SNAP=/srv/tgos-lab/snap/pre-r4b-20261204; REPO=/srv/tgos-lab/repo
W=$(mktemp -d /srv/tgos-lab/r4b-bootpath/cf.XXXXXX); trap 'rm -rf "$W"' EXIT
for d in src tests data tools; do cp -r $SNAP/$d $W/; done
for f in tests/test_bootpath_r4b.py tests/fixtures/eventlogs tests/fixtures/kernel tests/vectors/fc45-mokpolicy; do cp -r $REPO/$f $W/$f; done
find $W -name __pycache__ -prune -exec rm -rf {} +
echo "# $(date -u +%FT%TZ) tests/test_bootpath_r4b.py sha256 $(sha256sum < $REPO/tests/test_bootpath_r4b.py | cut -c1-16)"
echo "## 1. pre-round-4b src, data and tools (measured.py $(sha256sum < $W/src/tgos/policy/measured.py | cut -c1-12))"
cd $W && COLUMNS=420 PYTHONPATH=src python3 -B -m pytest -q -p no:cacheprovider -rA --tb=line tests/test_bootpath_r4b.py 2>&1 | grep -E '^(PASSED|FAILED|ERROR)|passed|failed' | cut -c1-330
echo "## 2. current files"
bash $REPO/evidence/fixes/round4b/bootpath/mktree.sh >/dev/null && cd /srv/tgos-lab/r4b-bootpath/tree && PYTHONPATH=src python3 -B -m pytest -q -p no:cacheprovider tests/test_bootpath_r4b.py 2>&1 | tail -n 1
