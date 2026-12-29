#!/usr/bin/env bash
# Publish the tested images under their version, with the project's signatures, and check the result like the PCs of this version and of every version before it. Only the digests in
# release/tested-images.json, nothing else. No PC gets the new version by this: that is the separate job "give a version to all PCs".
#
# The signatures are made by hand where the keys are, and GitHub has none of these (D-360): `tools/update-keys.py sign VERSION DIGEST DIGEST` writes release/signatures/VERSION.json, which holds nothing secret.
# This step takes that file from the tagged commit, or else from today's dev or main, so that a run that came too early only has to be started again ("Re-run failed jobs").
# PCs with 0.1.6 to 0.1.10 do not know the keys made by hand. For them the first main key, the secret TGOS_SIGNING_KEY, signs along when the file asks for it ("github_signs_for", D-363).
# NEVER delete or replace that secret: GitHub cannot give it back. Without the file, that key alone signs a version that ships the same keys as 0.1.10.
# Environment: OWNER, RUN, TAG, TOKEN, SIGNING_KEY (may be empty; first line: passphrase, the rest: private key).
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
[[ "$TAG" == "v$VER" ]] || { echo "the tag $TAG does not fit the version $VER" >&2; exit 1; }
for n in tgos tgos-nvidia; do [[ -n "$(tested "$n")" ]] || { echo "release/tested-images.json has no $n $VER" >&2; exit 1; }; done
FILE="release/signatures/$VER.json"; SIGNATURES="$(mktemp -d)/signatures.json"
if [[ -f "$REPO/$FILE" ]]; then
  cp "$REPO/$FILE" "$SIGNATURES"; echo "the signatures come from this commit"
else
  for branch in dev main; do
    git -C "$REPO" fetch --quiet --depth 1 "https://github.com/${GITHUB_REPOSITORY:-$OWNER/tgos}" "refs/heads/$branch" && git -C "$REPO" show "FETCH_HEAD:$FILE" >"$SIGNATURES" 2>/dev/null &&
      { echo "the signatures come from the branch $branch"; break; }
    : >"$SIGNATURES"
  done
fi
if [[ -s "$SIGNATURES" ]]; then
  ALONG=$(python3 -I -c 'import json, sys; print(" ".join(json.load(open(sys.argv[1])).get("github_signs_for", [])))' "$SIGNATURES")
  if [[ -z "$ALONG" ]]; then
    unset SIGNING_KEY
  elif [[ -z "${SIGNING_KEY:-}" ]]; then
    echo "PCs with $ALONG take $VER only with a signature of the secret TGOS_SIGNING_KEY, and this repository does not have it. Nothing was published. If it is lost for good: docs/update-keys.md, \"When something goes wrong\"." >&2
    exit 1
  fi
elif [[ -z "${SIGNING_KEY:-}" || "$(list keys "$VER")" != "$(list keys 0.1.10)" ]]; then     # a version with other keys than 0.1.10 cannot be signed with the secret: its own PCs refuse that key
  [[ "$(list keys "$VER")" != "$(list keys 0.1.10)" ]] || echo "The secret TGOS_SIGNING_KEY, which could sign this version, is not in this repository." >&2
  echo "$VER is not signed yet: $FILE is neither in this commit nor on dev or main. Make it with 'update-keys.py sign $VER' from the working stick (docs/update-keys.md), commit it to dev, and start this job again ('Re-run failed jobs')." >&2
  exit 1
fi
chmod 0644 "$SIGNATURES"
box -e TOKEN -e OWNER -e SIGNING_KEY -e RUN -e VER="$VER" -e REGISTRY="$REGISTRY" -e D_tgos="$(tested tgos)" -e D_nvidia="$(tested tgos-nvidia)" -e PCS="$(list pcs "$VER")" \
  -v "$SIGNATURES:/signatures.json:ro" -v "$REPO/.github/scripts/attach.py:/attach.py:ro" \
  -v "$REPO/.github/scripts/registry.sh:/registry.sh:ro" -v "$REPO/.github/scripts/sign-in-container.sh:/run.sh:ro" --tmpfs /keys:mode=0700 --entrypoint bash "$TOOLS" /run.sh
{ echo "### Signed and published"; echo "- \`$REGISTRY/$OWNER/tgos:$VER\`"; echo "- \`$REGISTRY/$OWNER/tgos-nvidia:$VER\`"
  echo; echo "No PC installs it by itself yet. Try it, then run this workflow by hand with the version $VER to give it to all PCs."; } >>"$GITHUB_STEP_SUMMARY"
