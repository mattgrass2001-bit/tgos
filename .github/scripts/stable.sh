#!/usr/bin/env bash
# Give a published version to all PCs: they follow the tag "stable". Forward after a new version was tried, or back if one turned out to be bad. It needs no signing key.
# Environment: VERSION, OWNER, TOKEN, and BACK_FROM to go back: the version that "stable" gives now (D-488).
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "'$VERSION' is not a version number like 0.1.6" >&2; exit 1; }
[[ -z "${BACK_FROM:=}" || "$BACK_FROM" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "'$BACK_FROM' is not a version number like 0.1.6" >&2; exit 1; }
[[ -z "$BACK_FROM" || "$BACK_FROM" != "$VERSION" && "$(printf '%s\n' "$VERSION" "$BACK_FROM" | sort -V | tail -1)" == "$BACK_FROM" ]] || {
  echo "back_from is only for the way back, and $BACK_FROM is no later version than $VERSION" >&2; exit 1; }
for n in tgos tgos-nvidia; do [[ -n "$(list show "$VERSION" "$n")" ]] || { echo "$VERSION has not passed the release test: it is not in release/tested-images.json" >&2; exit 1; }; done
KEYS=$(python3 -I -c 'import json, sys; print(json.dumps({v: e["keys"] for v, e in json.load(open(sys.argv[1])).items()}))' "$REPO/release/tested-images.json")
SIGNATURES="$(mktemp -d)/signatures.json"
signatures "$VERSION" "$SIGNATURES"
LEFT=[]; [[ ! -s "$SIGNATURES" ]] || LEFT=$(python3 -I -c 'import json, sys; print(json.dumps(json.load(open(sys.argv[1])).get("leaves_behind", [])))' "$SIGNATURES")     # whose PCs get no update anymore, on purpose
box -e TOKEN -e OWNER -e VERSION="$VERSION" -e BACK_FROM="$BACK_FROM" -e ATTEMPT="${GITHUB_RUN_ATTEMPT:-1}" -e REGISTRY="$REGISTRY" -e D_tgos="$(list show "$VERSION" tgos)" -e D_nvidia="$(list show "$VERSION" tgos-nvidia)" -e KEYS="$KEYS" -e LEFT="$LEFT" \
  -v "$REPO/.github/scripts/registry.sh:/registry.sh:ro" -v "$REPO/.github/scripts/stable-in-container.sh:/run.sh:ro" --tmpfs /keys:mode=0700 --entrypoint bash "$TOOLS" /run.sh
{ echo "### \`stable\` is now $VERSION"; echo
  echo "PCs with an earlier version get it with their next daily update. A PC with a later version keeps that one, unless it has 0.1.10 or an earlier version (D-304)."; echo
  if [[ -n "$BACK_FROM" ]]; then echo "Left to do now: put the word \"withdrawn\" into the name of $BACK_FROM's release, or PCs say that a newer version does not reach them (D-396). Today also what docs/build-and-test.md says below \"A withdrawn version\": the notes, the release page, README, the guide and the help page, or people go on downloading its installer."
  else echo "Left to do today (docs/build-and-test.md, \"Publishing a version\", steps 7 to 10): the update test, \`main\`, the release page with the installer, README and the guide."; fi
} >>"$GITHUB_STEP_SUMMARY"
