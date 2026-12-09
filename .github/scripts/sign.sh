#!/usr/bin/env bash
# The only step that has the signing key. It signs the digests in release/tested-images.json and nothing else, checks the result like a PC does, and then moves "stable" to them.
# Environment: OWNER, RUN, TAG, TOKEN, SIGNING_KEY (first line: passphrase; the rest: private key).
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
[[ "$TAG" == "v$VER" ]] || { echo "the tag $TAG does not fit the version $VER" >&2; exit 1; }
[[ -n "${SIGNING_KEY:-}" ]] || { echo "the secret TGOS_SIGNING_KEY is missing in the settings of this repository" >&2; exit 1; }
for n in tgos tgos-nvidia; do [[ -n "$(tested "$n")" ]] || { echo "release/tested-images.json has no $n $VER" >&2; exit 1; }; done
skopeo_box -e TOKEN -e OWNER -e SIGNING_KEY -e RUN -e VER="$VER" -e REGISTRY="$REGISTRY" -e D_tgos="$(tested tgos)" -e D_nvidia="$(tested tgos-nvidia)" \
  -v "$REPO/.github/scripts/sign-in-container.sh:/sign.sh:ro" -v "$REPO/image/files/etc/pki/containers/tgos-updates.pub:/tgos-updates.pub:ro" \
  --tmpfs /keys:mode=0700 --entrypoint bash "$SKOPEO_IMAGE" /sign.sh
{ echo "### Published"; echo "- \`$REGISTRY/$OWNER/tgos:$VER\` and \`:stable\`"; echo "- \`$REGISTRY/$OWNER/tgos-nvidia:$VER\` and \`:stable\`"; } >>"$GITHUB_STEP_SUMMARY"
