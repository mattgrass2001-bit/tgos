#!/usr/bin/env bash
# Give a published version to all PCs: they follow the tag "stable". Forward after a new version was tried, or back if one turned out to be bad. It needs no signing key.
# Environment: VERSION, OWNER, TOKEN.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "'$VERSION' is not a version number like 0.1.6" >&2; exit 1; }
for n in tgos tgos-nvidia; do [[ -n "$(list show "$VERSION" "$n")" ]] || { echo "$VERSION has not passed the release test: it is not in release/tested-images.json" >&2; exit 1; }; done
KEYS=$(python3 -I -c 'import json, sys; print(json.dumps({v: e["keys"] for v, e in json.load(open(sys.argv[1])).items()}))' "$REPO/release/tested-images.json")
SIGNATURES="$(mktemp -d)/signatures.json"
signatures "$VERSION" "$SIGNATURES"
LEFT=[]; [[ ! -s "$SIGNATURES" ]] || LEFT=$(python3 -I -c 'import json, sys; print(json.dumps(json.load(open(sys.argv[1])).get("leaves_behind", [])))' "$SIGNATURES")     # whose PCs get no update anymore, on purpose
box -e TOKEN -e OWNER -e VERSION="$VERSION" -e REGISTRY="$REGISTRY" -e D_tgos="$(list show "$VERSION" tgos)" -e D_nvidia="$(list show "$VERSION" tgos-nvidia)" -e KEYS="$KEYS" -e LEFT="$LEFT" \
  -v "$REPO/.github/scripts/registry.sh:/registry.sh:ro" -v "$REPO/.github/scripts/stable-in-container.sh:/run.sh:ro" --tmpfs /keys:mode=0700 --entrypoint bash "$TOOLS" /run.sh
{ echo "### \`stable\` is now $VERSION"; echo
  echo "PCs with an earlier version get it with their next daily update. A PC with a later version keeps that one, unless it has 0.1.10 or an earlier version (D-304)."; } >>"$GITHUB_STEP_SUMMARY"
