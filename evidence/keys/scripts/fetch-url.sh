#!/usr/bin/env bash
# fetch-url.sh LABEL URL [URL...]
# Second-source fetch of individual files from an official HTTPS location (distribution VCS, vendor PKI repository)
# into a fresh directory, then describe any certificates.
source "$(dirname "$0")/fetch-lib.sh"
[[ $# -ge 2 ]] || die "usage: $0 LABEL URL [URL...]"
label=$1
shift
d=$(fresh_dir "$label" files)
log "fresh directory: $d"
i=0
for u in "$@"; do
  i=$((i + 1))
  name=$(basename "${u%%\?*}")
  out="$d/$i-$(printf '%s' "$name" | tr -c 'A-Za-z0-9._-' '_')"
  dl "$u" "$out"
  if $PY "$REPO/tools/wellknown_keys.py" describe "$out" >"$out.describe" 2>&1; then sed 's/^/    /' "$out.describe"; else log "    (not a certificate)"; fi
done
echo "RESULT_DIR=$d"
