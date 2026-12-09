#!/usr/bin/env bash
# Prover (round 4): PM-2 fact collection inside the exact sandbox of packaging/dashboard/tgos-status.service (the unit
# that writes the dashboard's boot-time snapshot), compared with plain root. Runs in the tgos-lab WSL distro (systemd
# 262) as a transient unit r4prover-pm2-probe; touches no VM, no verifier, nothing of the lead's.
# usage (tgos-lab, root): bash pm2_collect_probe.sh
set -u
REPO=/srv/tgos-lab/repo
HERE=$REPO/evidence/fixes/round4/prover
UNIT=r4prover-pm2-probe
echo "# $(date -u +%FT%TZ) collectors.py sha256 $(sha256sum $REPO/src/tgos/status/collectors.py | cut -c1-16); systemd $(systemctl --version | head -1)"
echo "# sandbox properties copied from packaging/dashboard/tgos-status.service:"
PROPS=$(sed -n '/^\[Service\]/,/^\[Install\]/p' $REPO/packaging/dashboard/tgos-status.service \
  | grep -E '^(NoNewPrivileges|PrivateNetwork|RestrictAddressFamilies|PrivateTmp|ProtectHome|ProtectSystem|ProtectKernelModules|ProtectKernelTunables|ProtectControlGroups|ProtectClock|ProtectHostname|RestrictNamespaces|RestrictRealtime|RestrictSUIDSGID|LockPersonality|SystemCallArchitectures|DevicePolicy|DeviceAllow|UMask)=')
echo "$PROPS" | sed 's/^/#   /'
ARGS=()
while IFS= read -r line; do ARGS+=(-p "$line"); done <<<"$PROPS"
echo; echo "## A. plain root (no sandbox)"
PYTHONPATH=$REPO/src python3 -I -c "import sys; sys.path.insert(0, '$REPO/src'); exec(open('$HERE/pm2_collect_probe.py').read())"
echo; echo "## B. transient unit with tgos-status.service's sandbox"
systemctl reset-failed $UNIT 2>/dev/null
systemd-run --quiet --wait --pipe --unit=$UNIT "${ARGS[@]}" -E PYTHONPATH=$REPO/src \
  python3 -I -c "import sys; sys.path.insert(0, '$REPO/src'); exec(open('$HERE/pm2_collect_probe.py').read())"
echo "# transient unit exit: $?"
systemctl reset-failed $UNIT 2>/dev/null; true
