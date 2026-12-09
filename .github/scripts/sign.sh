#!/usr/bin/env bash
# The only step that has the signing key. It signs the digests in release/tested-images.json and nothing else, and checks the result like a PC with this version and like one with the
# version before it. No PC gets the new version by this: that is the separate job "give a version to all PCs".
# Environment: OWNER, RUN, TAG, TOKEN, SIGNING_KEY (first line: passphrase; the rest: private key).
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
[[ "$TAG" == "v$VER" ]] || { echo "the tag $TAG does not fit the version $VER" >&2; exit 1; }
[[ -n "${SIGNING_KEY:-}" ]] || { echo "the secret TGOS_SIGNING_KEY is missing in the settings of this repository" >&2; exit 1; }
for n in tgos tgos-nvidia; do [[ -n "$(tested "$n")" ]] || { echo "release/tested-images.json has no $n $VER" >&2; exit 1; }; done
BEFORE=$(list before "$VER")
box -e TOKEN -e OWNER -e SIGNING_KEY -e RUN -e VER="$VER" -e REGISTRY="$REGISTRY" -e D_tgos="$(tested tgos)" -e D_nvidia="$(tested tgos-nvidia)" \
  -e KEYS_NOW="$(list keys "$VER")" -e BEFORE="$BEFORE" -e KEYS_BEFORE="$(list keys "${BEFORE:-none}")" \
  -v "$REPO/.github/scripts/registry.sh:/registry.sh:ro" -v "$REPO/.github/scripts/sign-in-container.sh:/run.sh:ro" --tmpfs /keys:mode=0700 --entrypoint bash "$TOOLS" /run.sh
{ echo "### Signed and published"; echo "- \`$REGISTRY/$OWNER/tgos:$VER\`"; echo "- \`$REGISTRY/$OWNER/tgos-nvidia:$VER\`"
  echo; echo "No PC installs it by itself yet. Try it, then run this workflow by hand with the version $VER to give it to all PCs."; } >>"$GITHUB_STEP_SUMMARY"
