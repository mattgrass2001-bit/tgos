#!/usr/bin/env bash
# Run a real remote attestation from a lab VM against the lab DEVELOPMENT verifier (VIRTUAL TPM; lab CA trust only).
# usage: attest-vm.sh VM LABEL   -> evidence/dashboard/attest-LABEL.txt (+ signed result JSON)
set -uo pipefail
VM="${1:?vm}"; LABEL="${2:?label}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
OUT="$REPO/evidence/dashboard"
curl -fs http://127.0.0.1:8080/healthz >/dev/null || { echo "verifier not running"; exit 1; }
{
  echo "# attestation: vm=$VM label=$LABEL host_time=$(date -Is)"
  "$REPO/lab/vm-ssh.sh" "$VM" 'sudo tgos attest --verifier http://10.0.2.2:8080 --json' >"$OUT/attestation-result-$LABEL.json"
  echo "tgos attest exit code: $? (1 = verdict not met)"
  python3 - "$OUT/attestation-result-$LABEL.json" <<'PY'
import json, sys
d = json.load(open(sys.argv[1]))
r = d["result"]
print("verdict:", r["verdicts"]["eac_linux_v2_platform_requirements"]["state"], r["verdicts"]["eac_linux_v2_platform_requirements"]["failing"])
print("tpm_trust:", r["platform"]["tpm_trust"], "mode:", r["boot"]["mode"], "issued_at:", r["issued_at"])
PY
  cd "$REPO" && PYTHONPATH=src python3 -m tgos verify-result "$OUT/attestation-result-$LABEL.json"
} >"$OUT/attest-$LABEL.txt" 2>&1
cat "$OUT/attest-$LABEL.txt"
