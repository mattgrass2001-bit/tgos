#!/usr/bin/env bash
# Round 4, protocol engineer: a private test tree = the frozen pre-round-4 snapshot + ONLY the protocol engineer's files
# from the shared repo, so the protocol fixes can be tested while other engineers edit their own files concurrently.
# usage (tgos-lab, root): bash evidence/fixes/round4/protocol/mktree.sh [DEST]   (default /srv/tgos-lab/r4-protocol/tree)
set -euo pipefail
SNAP=/srv/tgos-lab/snap/pre-r4-20261203
REPO=/srv/tgos-lab/repo
DEST="${1:-/srv/tgos-lab/r4-protocol/tree}"
MINE=(src/tgos/tpm/ekcert.py src/tgos/verifier/service.py src/tgos/evidence.py src/tgos/cli.py src/tgos/agent/agent.py
      src/tgos/dashboard/model.py src/tgos/dashboard/sources.py src/tgos/dashboard/app.py src/tgos/dashboard/__main__.py
      src/tgos/dashboard/helper.py src/tgos/dashboard/actions.py lab/verifier-start.sh lab/deploy-tgos.sh
      tests/test_dashboard_model.py tests/test_protocol_hardening.py tests/test_round4_protocol.py)
rm -rf "$DEST"
mkdir -p "$DEST"
for d in src tests image lab data tools packaging bench; do
  cp -a "$SNAP/$d" "$DEST/$d"
done
find "$DEST" -name __pycache__ -type d -prune -exec rm -rf {} +
for f in "${MINE[@]}"; do
  if [[ -f "$REPO/$f" ]]; then install -D -m 0644 "$REPO/$f" "$DEST/$f"; fi
done
chmod 0755 "$DEST/lab/verifier-start.sh"
echo "private tree $DEST: snapshot $SNAP + ${#MINE[@]} protocol files from $REPO"
for f in "${MINE[@]}"; do cmp -s "$SNAP/$f" "$DEST/$f" 2>/dev/null || echo "  changed vs snapshot: $f"; done
