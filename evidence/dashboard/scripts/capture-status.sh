#!/usr/bin/env bash
# Capture the REAL output of `sudo tgos status --json` from a lab VM (read-only: no reboot, no state change)
# and store it as a dashboard test fixture plus a provenance record.
# usage: capture-status.sh VM LABEL      -> tests/fixtures/status-LABEL.json, evidence/dashboard/capture-LABEL.txt
set -uo pipefail
VM="${1:?usage: capture-status.sh VM LABEL}"; LABEL="${2:?label}"
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
OUT="$REPO/evidence/dashboard"; FIX="$REPO/tests/fixtures"
mkdir -p "$OUT" "$FIX"
SSH="$REPO/lab/vm-ssh.sh $VM"
tmp="$(mktemp)"
{
  echo "# tgos status --json capture: vm=$VM label=$LABEL host_time=$(date -Is)"
  $SSH 'echo "guest_time: $(date -Is)"; echo "uptime: $(uptime)"; echo "btime: $(sed -n "s/^btime //p" /proc/stat)"; echo "boot_id: $(cat /proc/sys/kernel/random/boot_id)"; echo "cmdline: $(cat /proc/cmdline)"; echo "lockdown: $(cat /sys/kernel/security/lockdown 2>/dev/null)"; echo "tgos: $(command -v tgos)"'
  $SSH 'sudo tgos status --json' >"$tmp" 2>"$tmp.err"; rc=$?
  echo "tgos status --json exit code: $rc (1 = EAC v2 verdict not met, by design)"
  echo "stderr: $(cat "$tmp.err")"
  python3 - "$tmp" <<'PY'
import hashlib, json, sys
raw = open(sys.argv[1], "rb").read()
d = json.loads(raw)
print("sha256:", hashlib.sha256(raw).hexdigest())
print("verdict:", d["verdict"]["state"], "failing:", d["verdict"]["failing"])
print("checks:", " ".join(f'{c["id"]}={c["status"]}/{c["basis"]}' for c in d["checks"]))
a = d.get("last_attestation")
if a:
    r = a["result"]
    print("last_attestation:", r["verdicts"]["eac_linux_v2_platform_requirements"]["state"], "issued_at", r["issued_at"], "mode", r["boot"]["mode"], "tpm_trust", r["platform"]["tpm_trust"])
else:
    print("last_attestation: none")
PY
} >"$OUT/capture-$LABEL.txt" 2>&1
cp "$tmp" "$FIX/status-$LABEL.json"
rm -f "$tmp" "$tmp.err"
cat "$OUT/capture-$LABEL.txt"
