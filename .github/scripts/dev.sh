#!/usr/bin/env bash
# Publish the build of the developer branch: both images, signed, as NAME-dev:latest and NAME-dev:gCOMMIT. No release test has run on them, and release/tested-images.json is
# asked for public keys only. Only PCs whose owners chose the developer builds follow these addresses. A signature names its repository, so no PC accepts such an image under tgos or
# tgos-nvidia, and this script writes to no name without "-dev".
#
# The developer builds have a key of their own, the secret TGOS_DEV_SIGNING_KEY, as soon as data/update-source.json names its public half: no PC accepts that key for a tested version
# (D-360). Until then, and besides it from then on, TGOS_SIGNING_KEY signs them: PCs with 0.1.6 to 0.1.10, or with a developer build older than the new key, know only that one (D-363).
# Only the newest commit of the branch is published.
# Environment: OWNER, RUN, SHA, TOKEN, DEV_SIGNING_KEY, SIGNING_KEY (each: first line the passphrase, the rest the private key; one of them may be empty).
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
OWN=$(python3 -I -c 'import json, sys; print(len(json.load(open(sys.argv[1]))["dev"].get("keys", [])))' "$REPO/data/update-source.json")
[[ "$OWN" == 0 || -n "${DEV_SIGNING_KEY:-}" ]] || { echo "this source ships a key for the developer builds, and the secret TGOS_DEV_SIGNING_KEY is missing in the settings of this repository (docs/update-keys.md)" >&2; exit 1; }
[[ "$OWN" != 0 || -n "${SIGNING_KEY:-}" ]] || { echo "the secret TGOS_SIGNING_KEY is missing in the settings of this repository" >&2; exit 1; }
[[ "$OWN" != 0 ]] || unset DEV_SIGNING_KEY                  # no PC knows it yet
# KEYS_FIRST: the keys of 0.1.10. ONLY_WAY is 1 until a tested version with other keys is out, whose number is lower than this source's: until then the newest developer build is the only way by which a PC with
# 0.1.6 to 0.1.10 gets to the new keys if TGOS_SIGNING_KEY is lost, so "latest" must not move to a build that such a PC refuses (D-363). That a version was tested is not enough, because it may never be
# published: its signatures have to be here, too. sign.sh gives it no number without them.
KEYS_FIRST=$(python3 -I -c 'import json, sys; print(json.dumps(json.load(open(sys.argv[1]))["0.1.10"]["keys"]))' "$REPO/release/tested-images.json")
ONLY_WAY=$(python3 -I -c 'import json, os, sys
n = lambda v: tuple(map(int, v.split(".")))
print(int(not any(json.dumps(e["keys"]) != sys.argv[2] and n(v) < n(sys.argv[3]) and os.path.isfile(f"{sys.argv[4]}/{v}.json") for v, e in json.load(open(sys.argv[1])).items())))' \
  "$REPO/release/tested-images.json" "$KEYS_FIRST" "$VER" "$REPO/release/signatures")
if [[ -z "${SIGNING_KEY:-}" ]]; then
  GONE='The secret TGOS_SIGNING_KEY is gone. PCs with 0.1.6 to 0.1.10 cannot take this build, and no later tested version either (docs/update-keys.md, "When something goes wrong").'
  [[ "$ONLY_WAY" == 0 ]] || { echo "$GONE Nothing was published: the newest developer build stays the one that those PCs can take, until a tested version with other keys than 0.1.10 is out." >&2; exit 1; }
  echo "::warning::$GONE"
fi
[[ "${SHA:-}" =~ ^[0-9a-f]{40}$ ]] || { echo "no commit: '${SHA:-}'" >&2; exit 1; }
# An old run that is repeated has old images. PCs that follow the developer builds would take them for the newest, because all builds have one version number (D-488).
repo="https://github.com/${GITHUB_REPOSITORY:-$OWNER/tgos}" tip=""
for try in 1 2 3; do
  tip=$(git ls-remote "$repo" refs/heads/dev | cut -f1) && [[ -n "$tip" ]] && break
  (( try == 3 )) || sleep $((try * 10))
done
[[ -n "$tip" ]] || { echo "::error::$repo did not say which commit of dev is the newest. Nothing was published. Start this job again with 'Re-run failed jobs'." >&2; exit 1; }
[[ "$tip" == "$SHA" ]] || {
  echo "::error::This run built $SHA, and the newest commit of dev is $tip. Nothing was published. If this run was started again, it has stopped the run of the newest commit when that one was still building: look, and start that one again." >&2; exit 1; }
box -e TOKEN -e OWNER -e DEV_SIGNING_KEY -e SIGNING_KEY -e RUN -e COMMIT="g${SHA:0:7}" -e REGISTRY="$REGISTRY" -e KEYS_NOW="$(list shipped-dev)" -e KEYS_FIRST="$KEYS_FIRST" -e ONLY_WAY="$ONLY_WAY" \
  -v "$REPO/.github/scripts/registry.sh:/registry.sh:ro" -v "$REPO/.github/scripts/dev-in-container.sh:/run.sh:ro" --tmpfs /keys:mode=0700 --entrypoint bash "$TOOLS" /run.sh
{ echo "### Developer build published: NO release test has run on it"; echo "- \`$REGISTRY/$OWNER/tgos-dev:latest\` (also \`:g${SHA:0:7}\`)"; echo "- \`$REGISTRY/$OWNER/tgos-nvidia-dev:latest\`"
  echo; echo "A PC follows it after \`ujust tgos-updates dev\`, and goes back to the tested versions with \`ujust tgos-updates\`."; } >>"$GITHUB_STEP_SUMMARY"
