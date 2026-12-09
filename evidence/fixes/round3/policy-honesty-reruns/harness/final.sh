#!/bin/bash
# Round-3 policy-honesty: final evidence run (unit suite, counterfactual, full-detail evidence, tgos-dev vectors)
R=/mnt/c/Users/user/AppData/Roaming/Claude/scratch-workspaces/a04c04b0-108a-4edf-9fb0-fbfb817b1c47/9c46e2ad-186c-4051-a3df-c72911d63ff9/scratch-2026-12-01-ca6569
S=/mnt/c/Users/user/AppData/Local/Temp/claude/5d91b9c1173169cc/2a31d1c1-94ff-41b1-8676-eade562ebfc7/scratchpad
E=$R/evidence/fixes/round3
export PYTHONDONTWRITEBYTECODE=1
hashes() { (cd $R && sha256sum src/tgos/policy/checks.py src/tgos/policy/cmdline.py src/tgos/policy/measured.py src/tgos/verifier/service.py src/tgos/status/collectors.py tests/test_policy_honesty.py | cut -c1-12,65- | tr '\n' ' '); }
# 1. full unit suite
{ echo "# full unit suite, $(date -u +%Y-%m-%dT%H:%M:%SZ); tree: $(hashes)"
  cd $R && PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/ -rf 2>&1 | grep -E '^FAILED|passed|failed|error' | sed 's/ - .*//'
  echo "# the same two tests on the PRE-FIX policy code (checks.py 4baeae44, cmdline.py f9865d18) + current vectors:"
  rm -rf /tmp/r3-orig && mkdir -p /tmp/r3-orig && cp -r $R/src /tmp/r3-orig/ && ln -s $R/data /tmp/r3-orig/data && cp $S/orig/checks.py $S/orig/cmdline.py /tmp/r3-orig/src/tgos/policy/ && find /tmp/r3-orig/src -name __pycache__ -prune -exec rm -rf {} +
  PYTHONPATH=/tmp/r3-orig/src python3 -m pytest -q -p no:cacheprovider tests/test_vectors_core.py -rf 2>&1 | grep -E '^FAILED|passed|failed' | sed 's/ - .*//'
  echo "# cause: the tgos-dev command lines contain 'rootflags=subvol=/root', the test replaces 'rootflags=subvol=root' (no-op)"
  grep -c 'rootflags=subvol=root' tests/vectors/*/eventlog.yaml
} > $E/policy-honesty-unit-suite.txt 2>&1
# 2. counterfactual: new tests against the pre-fix policy code
{ echo "# counterfactual: tests/test_policy_honesty.py against the PRE-FIX policy (checks.py 4baeae44, cmdline.py f9865d18); every other module current"
  echo "# pre-fix tree: $(cd /tmp/r3-orig && sha256sum src/tgos/policy/checks.py src/tgos/policy/cmdline.py src/tgos/policy/measured.py | cut -c1-12,65- | tr '\n' ' ')"
  cd $R && PYTHONPATH=/tmp/r3-orig/src python3 -m pytest -q -p no:cacheprovider tests/test_policy_honesty.py -rf 2>&1 | grep -E '^FAILED|[0-9]+ (passed|failed)' | sed 's/ - .*//'
  echo "# post-fix:"; PYTHONPATH=src python3 -m pytest -q -p no:cacheprovider tests/test_policy_honesty.py 2>&1 | grep -E '[0-9]+ (passed|failed)'
  echo "# pre-fix tests/test_cmdline_semantics.py K-2 'true' case (changed expectation):"
  PYTHONPATH=/tmp/r3-orig/src python3 -m pytest -q -p no:cacheprovider "tests/test_cmdline_semantics.py::test_k2_module_sig_enforce_uses_kstrtobool_enable_only" 2>&1 | grep -E '^FAILED|[0-9]+ (passed|failed)' | sed 's/ - .*//'
} > $E/policy-honesty-counterfactual.txt 2>&1
rm -rf /tmp/r3-orig
# 3. full-detail evidence and tgos-dev vectors
{ echo "# round-3 policy-honesty evidence ($(date -u +%Y-%m-%dT%H:%M:%SZ)); generator: scratchpad/r3/honesty_evidence.py; all TPM results VIRTUAL (simulated TPM, virtual EK anchor)"
  cd /tmp && python3 $S/r3/honesty_evidence.py $R; echo "# exit code: $?"; } > $E/policy-honesty-evidence.txt 2>&1
{ echo "# round-3 policy-honesty: genuine TGOS image vectors (lead's capture, VIRTUAL vTPM) - $(date -u +%Y-%m-%dT%H:%M:%SZ); generator scratchpad/r3/tgosdev_check.py"
  cd /tmp && python3 $S/r3/tgosdev_check.py $R; echo "# exit code: $?"; } > $E/policy-honesty-tgos-dev-vectors.txt 2>&1
echo done; tail -4 $E/policy-honesty-unit-suite.txt; grep -E '[0-9]+ (passed|failed)' $E/policy-honesty-counterfactual.txt
