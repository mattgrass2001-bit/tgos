#!/bin/bash
# Round 4b verdict: the new and changed verdict tests on the frozen pre-round-4b source tree and on the current one.
# Usage (tgos-lab): bash counterfactual.sh
set -u
cd /srv/tgos-lab/repo
OUT=evidence/fixes/round4b/verdict
TESTS="tests/test_verdict_r4b.py tests/test_cmdline_semantics.py"
export PYTHONDONTWRITEBYTECODE=1
for t in pre-r4b current; do
  src=src; [ $t = pre-r4b ] && src=/srv/tgos-lab/snap/pre-r4b-20261204/src
  {
    echo "# $(date -u +%FT%TZ) current tests, source tree: $src"
    PYTHONPATH=$src python3 - <<'PY'
import tgos, sys
print("# tgos imported from", tgos.__path__[0])
PY
    PYTHONPATH=$src python3 -m pytest -q -p no:cacheprovider -rA --tb=no $TESTS 2>&1 \
      | grep -E '^(PASSED|FAILED|ERROR)|passed|failed' | sed -E 's/ - .*//' | sort
  } > "$OUT/counterfactual-$t.txt"
  echo "== $t: $(tail -n +1 "$OUT/counterfactual-$t.txt" | grep -E '(passed|failed) in|passed,|failed,')"
done
echo "== tests of test_verdict_r4b.py that pass on the pre-round-4b tree (controls and P-MUT; P-MUT is shown by mutations.txt):"
grep '^PASSED tests/test_verdict_r4b' "$OUT/counterfactual-pre-r4b.txt" | sed -E 's/\[.*//' | sort | uniq -c
