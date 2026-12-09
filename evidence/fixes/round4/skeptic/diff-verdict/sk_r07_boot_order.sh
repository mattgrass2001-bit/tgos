#!/usr/bin/bash
# Skeptic (diff-verdict DV-R07): on a GENUINE TGOS protected boot, does tgos-status.service take its boot snapshot
# before plymouthd quits? Evidence: the lead's recorded serial console of the TGOS 0.1.0 protected boot (M6, tgos-dev,
# VIRTUAL) and the M5 hardening log naming plymouthd as a pre-drop CAP_SYS_RAWIO holder. Read-only greps.
set -uo pipefail
cd "$(dirname "$0")/../../../../.."
S=evidence/M6/tgos-dev-0.1.0/phases/protected/serial-console.txt
echo "== $S (line numbers = console order)"
grep -n -E "Starting tgos-protected-hardening|Starting tgos-status|Finished tgos-status|Starting systemd-user-sessions|Starting plymouth-quit|login:" "$S" | cut -c1-140
echo "== evidence/M5/tgos-dev-protected.txt (hardening log)"
grep -n -i "plymouthd" evidence/M5/tgos-dev-protected.txt | cut -c1-200
echo "== packaging/dashboard/tgos-status.service ordering"
grep -E "^(After|Before|WantedBy)=" packaging/dashboard/tgos-status.service
echo "== dashboard auto-refresh condition (src/tgos/dashboard/app.py) and staleness (model.py)"
grep -n -E "m.source.kind == \"none\" or m.source.stale|STALE_AFTER_SECONDS =" src/tgos/dashboard/app.py src/tgos/dashboard/model.py
echo "== PM-2 remediation for this case (src/tgos/policy/checks.py)"
grep -n -A2 '"plymouthd" in text' src/tgos/policy/checks.py
