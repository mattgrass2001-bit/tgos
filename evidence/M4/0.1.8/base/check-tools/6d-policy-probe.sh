#!/bin/bash
# Check 6d: the whole verdict (real Verifier, remote mode) on the genuine protected vector with the line the new bases give.
# policy_probe.py imports src/ and tests/ read-only (python3 -B: no bytecode); the Verifier's state goes to a temp dir in /tmp.
source "$(dirname "$0")/common.sh"
legend
show python3 -B policy_probe.py "$REPO"
cd /tmp && python3 -B "$HERE/policy_probe.py" "$REPO"
echo "exit status $?"
echo "=== done $(date -u +%H:%M:%SZ)"
