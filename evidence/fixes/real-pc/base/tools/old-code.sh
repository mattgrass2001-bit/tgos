#!/usr/bin/env bash
# The new tests against older code: old-code.sh OLDTREE (a copy of the tree before this change) EARLIER (an earlier version of udev-check.py). Every test must be able to fail.
REPO=/work/tgos; OLD=${1:?}; EARLIER=${2:?}
cp $REPO/tests/test_base_checks.py "$OLD/tests/"; cp $REPO/lab/ublue-os.pub "$OLD/lab/"; cp $REPO/image/build/udev-check.py "$OLD/image/build/"
t() { (cd "$OLD" && PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider --tb=no tests/test_base_checks.py "$@" 2>&1 | grep -E "^(FAILED|ERROR)|passed|failed" | sed "s/ - .*//" | cut -c1-230); }
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) VIRTUAL: tests/test_base_checks.py of this change against older code"
echo "## 1. the code before this change (commit 5b4cf87, a copy)"
echo "# The copy got three files that did not exist before: the test file, lab/ublue-os.pub (the key) and image/build/udev-check.py (otherwise the tests of that script could not even start)."
t
echo; echo "## 2. the same copy with udev-check.py before its last correction: it skipped the rules behind a label and did not know xaccess-... (only the tests of that script)"
cp "$EARLIER" "$OLD/image/build/udev-check.py"
t -k "a_rule_that or harmless_rule or etc_and_tmpfiles or every_rule_that_was_read"
cp $REPO/image/build/udev-check.py "$OLD/image/build/"
