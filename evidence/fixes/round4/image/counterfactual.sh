#!/usr/bin/bash
# Counterfactual: the round-4 image tests (this tree's tests/) run against the PRE-round-4 code
# (/srv/tgos-lab/snap/pre-r4-20261203: src/ via PYTHONPATH, image/files via TGOS_TEST_IMAGE_FILES) and against this
# tree. Every new regression test must FAIL on the snapshot and PASS here.
set -u
SNAP=/srv/tgos-lab/snap/pre-r4-20261203
REPO=/srv/tgos-lab/repo
cd "$REPO" || exit 1
TESTS="tests/test_image_runtime.py tests/test_bootentries.py tests/test_mode.py"
echo "### pre-round-4 code ($SNAP): src + image/files"
PYTHONPATH=$SNAP/src TGOS_TEST_IMAGE_FILES=$SNAP/image/files python3 -B -m pytest -q -p no:cacheprovider -rf $TESTS 2>&1 \
  | grep -E '^(FAILED|ERROR)|passed|failed' | sed -E 's/ - .{150}.*$/ .../'
echo
echo "### this tree (round 4)"
PYTHONPATH=$REPO/src python3 -B -m pytest -q -p no:cacheprovider -rf $TESTS 2>&1 | tail -2
