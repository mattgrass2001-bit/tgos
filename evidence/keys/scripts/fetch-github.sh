#!/usr/bin/env bash
# fetch-github.sh LABEL OWNER/REPO REF PATH [PATH...]
# Second-source fetch: download files from a GitHub repository at a given ref (branch, tag or commit) over HTTPS,
# record the commit the ref resolved to (GitHub REST API) and the git blob SHA-1 of each file, then describe any
# certificates. Files land in a fresh directory under $KEYSRC/<LABEL>/.
source "$(dirname "$0")/fetch-lib.sh"
[[ $# -ge 4 ]] || die "usage: $0 LABEL OWNER/REPO REF PATH [PATH...]"
label=$1 repo=$2 ref=$3
shift 3
d=$(fresh_dir "$label" "$(echo "$repo" | tr '/' '_')-$(echo "$ref" | tr '/' '_' | cut -c1-40)")
log "repository https://github.com/$repo ref=$ref"
log "fresh directory: $d"
dl "https://api.github.com/repos/$repo/commits/$ref" "$d/commit.json"
$PY -c 'import json,sys; c=json.load(open(sys.argv[1])); print("    resolved commit:", c["sha"], c["commit"]["committer"]["date"], "-", c["commit"]["message"].splitlines()[0][:100])' "$d/commit.json"
sha=$($PY -c 'import json,sys; print(json.load(open(sys.argv[1]))["sha"])' "$d/commit.json")
for p in "$@"; do
  out="$d/$(echo "$p" | tr '/' '_')"
  dl "https://raw.githubusercontent.com/$repo/$sha/$p" "$out"
  log "    git blob sha1 of $p: $(git hash-object "$out" 2>/dev/null || printf 'blob %s\0' "$(stat -c %s "$out")" | cat - "$out" | sha1sum | cut -d' ' -f1)"
  if $PY "$REPO/tools/wellknown_keys.py" describe "$out" >"$out.describe" 2>&1; then sed 's/^/    /' "$out.describe"; else log "    (not a certificate)"; fi
done
echo "RESULT_DIR=$d"
