#!/usr/bin/env bash
# Skeptic (round 3, PROTO-2) control: a GENUINE result that carries expires_at and is past it must give rc=1.
set -u
REPO=/srv/tgos-lab/repo
KEY=tYANSoGyy+nfYcofO0HEjWgW6IL0/VTg3IPVQWQakJo=
F=/srv/tgos-lab/verifier/results/1796259933-ba6b6feceab486b077945ab78cab812e.json
INFO=$(python3 - "$F" <<'EOF'
import json, sys, time
r = json.load(open(sys.argv[1]))["result"]
print(f"issued_at {r['issued_at']} expires_at {r['expires_at']} age {(time.time() - r['issued_at']) / 3600:.1f} h")
EOF
)
echo "# control (genuine, expired): $(basename "$F"): $INFO"
OUT=$(TGOS_ATTESTATION_CONF=/nonexistent PYTHONPATH=$REPO/src python3 -m tgos verify-result "$F" --public-key "$KEY" 2>&1)
echo "  verify-result --public-key <today's lab key>: rc=$? :: $OUT"
