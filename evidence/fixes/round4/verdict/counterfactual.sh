#!/usr/bin/bash
# Round 4 (verdict engineer): run the round-4 regression tests against the pre-round-4 src (frozen snapshot) and against
# the current src. Every fix's regression test must FAIL on the snapshot and PASS now; controls (honest lines, the
# genuine vectors, the re-measure method) pass on both.
# Run inside tgos-lab:  bash evidence/fixes/round4/verdict/counterfactual.sh
set -uo pipefail
cd /srv/tgos-lab/repo
OUT=evidence/fixes/round4/verdict
TESTS="tests/test_verdict_r4.py tests/test_cmdline_semantics.py::test_amd_iommu_on_is_a_no_op_also_on_a_protected_boot
       tests/test_cmdline_semantics.py::test_iommu_spellings_fail_io1_on_a_protected_boot
       tests/test_policy.py::test_lockdown_none_appended_is_ignored_like_the_kernel_does
       tests/test_policy_honesty.py::test_k9_passes_at_ptrace_scope_1_and_says_why_2_is_not_required"
for which in pre-r4 current; do
  if [[ $which == pre-r4 ]]; then SRC=/srv/tgos-lab/snap/pre-r4-20261203/src; else SRC=src; fi
  {
    echo "# $(date -u +%FT%TZ) src=$SRC  sha256(checks.py)=$(sha256sum $SRC/tgos/policy/checks.py | cut -c1-16) sha256(cmdline.py)=$(sha256sum $SRC/tgos/policy/cmdline.py | cut -c1-16) sha256(collectors.py)=$(sha256sum $SRC/tgos/status/collectors.py | cut -c1-16)"
    PYTHONPATH=$SRC timeout 900 python3 -m pytest -q -p no:cacheprovider -rA $TESTS 2>&1 | grep -E '^(PASSED|FAILED|ERROR) |passed|failed'
  } > "$OUT/counterfactual-$which.txt"
  tail -1 "$OUT/counterfactual-$which.txt"
done
