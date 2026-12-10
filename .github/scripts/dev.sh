#!/usr/bin/env bash
# Publish the build of the developer branch: both images, signed, as NAME-dev:latest and NAME-dev:gCOMMIT. No release test has run on them, and release/tested-images.json is
# not asked. Only PCs whose owners chose the developer builds follow these addresses. A signature names its repository, so no PC accepts such an image under tgos or
# tgos-nvidia, and this script writes to no name without "-dev".
# Environment: OWNER, RUN, SHA, TOKEN, SIGNING_KEY (first line: passphrase; the rest: private key).
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
[[ -n "${SIGNING_KEY:-}" ]] || { echo "the secret TGOS_SIGNING_KEY is missing in the settings of this repository" >&2; exit 1; }
[[ "${SHA:-}" =~ ^[0-9a-f]{40}$ ]] || { echo "no commit: '${SHA:-}'" >&2; exit 1; }
box -e TOKEN -e OWNER -e SIGNING_KEY -e RUN -e COMMIT="g${SHA:0:7}" -e REGISTRY="$REGISTRY" -e KEYS_NOW="$(list shipped)" \
  -v "$REPO/.github/scripts/registry.sh:/registry.sh:ro" -v "$REPO/.github/scripts/dev-in-container.sh:/run.sh:ro" --tmpfs /keys:mode=0700 --entrypoint bash "$TOOLS" /run.sh
{ echo "### Developer build published: NO release test has run on it"; echo "- \`$REGISTRY/$OWNER/tgos-dev:latest\` (also \`:g${SHA:0:7}\`)"; echo "- \`$REGISTRY/$OWNER/tgos-nvidia-dev:latest\`"
  echo; echo "A PC follows it after \`ujust tgos-updates dev\`, and goes back to the tested versions with \`ujust tgos-updates\`."; } >>"$GITHUB_STEP_SUMMARY"
