#!/usr/bin/env bash
# Follow-up checks on dash-fc45: (1) why pkcheck --detail returned 127 for an unprivileged caller, (2) polkit loaded the
# TGOS rule without errors, (3) the dashboard's mode-switch command without a terminal and without an auth agent.
set -uo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)"
ssh_() { "$REPO/lab/vm-ssh.sh" dash-fc45 "$@"; }
echo "== (1) pkcheck with --detail as unprivileged user"
ssh_ 'pkcheck --action-id org.freedesktop.systemd1.manage-units --process $$ --detail unit tgos-status.service --detail verb start; echo "exit=$?"'
echo "== (1b) same query as root on behalf of the unprivileged process (root may pass details)"
ssh_ 'sleep 30 & P=$!; sudo pkcheck --action-id org.freedesktop.systemd1.manage-units --process $P --detail unit tgos-status.service --detail verb start; echo "exit=$? (remote SSH session: rule requires local+active)"; kill $P'
echo "== (2) polkit journal: rule files loaded, no script errors"
ssh_ 'sudo journalctl -u polkit -b --no-pager -o cat | grep -iE "loading rules|finished loading|error|tgos" | tail -6'
echo "== (3) dashboard mode-switch command, no controlling terminal, no authentication agent (like a desktop without agent)"
ssh_ 'setsid python3 - </dev/null <<PY
import subprocess, sys
sys.path.insert(0, "/usr/local/lib/tgos/src")
from tgos.dashboard import actions as act
argv = act.mode_command("/usr/local/bin/tgos", "protected", act.mode_helper())
p = subprocess.run(argv, capture_output=True, text=True, timeout=60, stdin=subprocess.DEVNULL)
print("argv:", " ".join(argv), "| exit:", p.returncode, "| stderr:", p.stderr.strip()[:300])
print("dashboard message:", act.interpret_mode("protected", act.CommandResult(argv, p.returncode, p.stdout, p.stderr)).message)
PY'
echo "== (4) tgos mode CLI present in the deployed tree (image agent): read-only status"
ssh_ 'sudo tgos mode status 2>&1 | head -5; echo "exit=$?"'
