#!/usr/bin/env bash
# Skeptic (round 3, PROTO-3): does the REAL dashboard code path trust $TGOS_RUN_DIR/status.json and label a forged
# verdict "Root status helper"? This reproduces the installed launcher (packaging/dashboard/launcher.py.in):
#   #!python3 -I ; sys.path.insert(0, <dir>) ; from tgos.dashboard.__main__ import main ; sys.exit(main())
# -I (isolated) ignores PYTHON* env vars (incl. PYTHONPATH) and user site, but does NOT clear application env vars
# like TGOS_RUN_DIR, and sources.RUN_DIR is bound at import from os.environ. We run --dump-model (no GTK). Faithful:
# run unprivileged (drop to 'nobody' when it can read the tree), with the exact same -I + sys.path.insert bootstrap.
set -u
REPO="${TGOS_TREE:-/srv/tgos-lab/repo}"   # round 4: the tree under test (was the old frozen repo copy)
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"   # round 4: this folder
ATT=$(mktemp -d /tmp/proto3-attacker-run.XXXXXX)
BOOT="import sys; sys.path.insert(0, '$REPO/src'); from tgos.dashboard.__main__ import main; sys.exit(main())"
EXTRACT="import json,sys; m=json.load(sys.stdin); s=m.get('source',{}); v=m.get('verdict',{}); \
print('  status source kind  =', repr(s.get('kind'))); print('  status source label =', repr(s.get('label'))); \
print('  status source path  =', repr(s.get('path'))); print('  verdict tile state  =', repr(v.get('state'))); \
print('  verdict tile label  =', repr(v.get('label')))"

echo "# $(date -u +%FT%TZ) tgos $(PYTHONPATH=$REPO/src python3 -c 'import tgos; print(tgos.__version__)'), sources.py sha256 $(sha256sum $REPO/src/tgos/dashboard/sources.py | cut -c1-16)"
echo "# launcher shebang (packaging): $(head -1 $REPO/packaging/dashboard/launcher.py.in) -> -I keeps TGOS_RUN_DIR; bootstrap = sys.path.insert then import"
python3 "$HERE/proto3_make_forged_status.py" "$ATT"
chmod 755 "$ATT"; chmod 644 "$ATT/status.json"

AS=(); WHO="$(id -un) (root)"
if id nobody >/dev/null 2>&1 && runuser -u nobody -- python3 -I -c "import sys;sys.path.insert(0,'$REPO/src');import tgos" 2>/dev/null; then
  AS=(runuser -u nobody --); WHO="unprivileged user 'nobody'"
fi
echo "# dashboard run as: $WHO"

echo; echo "## FORGED: TGOS_RUN_DIR -> the attacker's own status.json"
"${AS[@]}" env TGOS_RUN_DIR="$ATT" python3 -I -c "$BOOT" --dump-model --now 9999999999 2>"$ATT/err" \
  | python3 -c "$EXTRACT" || { echo "  (dump failed)"; sed 's/^/  /' "$ATT/err"; }

echo; echo "## ROUND 4: the same forged dir WITH the explicit testing flag --testing-env-run-dir"
"${AS[@]}" env TGOS_RUN_DIR="$ATT" python3 -I -c "$BOOT" --dump-model --testing-env-run-dir --now 9999999999 2>"$ATT/err" \
  | python3 -c "$EXTRACT" || { echo "  (dump failed: an older tree has no such flag)"; sed 's/^/  /' "$ATT/err" | tail -2; }

echo; echo "## CONTROL: no override (the real root-owned /run/tgos/status.json)"
"${AS[@]}" python3 -I -c "$BOOT" --dump-model --now 9999999999 2>"$ATT/err" \
  | python3 -c "$EXTRACT" || { echo "  (dump failed)"; sed 's/^/  /' "$ATT/err"; }

echo; echo "# the trusted-looking snapshot is owned by the caller, never root:"
ls -l "$ATT/status.json"
rm -rf "$ATT"; echo "# cleaned up $ATT"
