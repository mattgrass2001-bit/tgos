#!/usr/bin/env bash
# Round 4, protocol engineer: run the round-4 protocol tests against the FROZEN pre-round-4 tree (snapshot src, lab,
# data) with only the test files taken from the repo. Every regression test must fail there; tests that only confirm
# existing behaviour may pass (test_new_runtime_state_fields_flow_from_agent_to_verifier).
# usage (tgos-lab, root): bash evidence/fixes/round4/protocol/counterfactual.sh
set -uo pipefail
SNAP=/srv/tgos-lab/snap/pre-r4-20261203
REPO=/srv/tgos-lab/repo
CF=/srv/tgos-lab/r4-protocol/cf
rm -rf "$CF"; mkdir -p "$CF"
for d in src tests lab data tools packaging image bench; do cp -a "$SNAP/$d" "$CF/$d"; done
find "$CF" -name __pycache__ -type d -prune -exec rm -rf {} +
for f in tests/test_round4_protocol.py tests/test_dashboard_model.py tests/test_protocol_hardening.py; do
  install -m 0644 "$REPO/$f" "$CF/$f"
done
cd "$CF"
echo "# $(date -u +%FT%TZ) counterfactual: $SNAP (src, lab, data) + round-4 test files from $REPO"
echo "# snapshot service.py sha256 $(sha256sum src/tgos/verifier/service.py | cut -c1-16), ekcert.py $(sha256sum src/tgos/tpm/ekcert.py | cut -c1-16), model.py $(sha256sum src/tgos/dashboard/model.py | cut -c1-16), cli.py $(sha256sum src/tgos/cli.py | cut -c1-16), sources.py $(sha256sum src/tgos/dashboard/sources.py | cut -c1-16)"
PYTHONPATH=src timeout 2400 python3 -m pytest -q -p no:cacheprovider -rA --tb=line \
  tests/test_round4_protocol.py tests/test_dashboard_model.py tests/test_protocol_hardening.py > "$CF/pytest.out" 2>&1
echo "# pytest exit $?"
grep -E '^(PASSED|FAILED|ERROR) ' "$CF/pytest.out" | sed -e 's/ - .*//' | cut -c1-200
tail -1 "$CF/pytest.out"
echo "# why each failing test fails on the pre-round-4 tree (pytest --tb=line, one line per failure):"
grep -E "^$CF/tests/.*: " "$CF/pytest.out" | sed -e "s|$CF/||" | cut -c1-260
