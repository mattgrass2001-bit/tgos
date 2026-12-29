#!/usr/bin/env bash
# Runs in the tool container of dev.sh. Environment: registry.sh's, and RUN, COMMIT, KEYS_NOW, KEYS_FIRST (those of 0.1.10), and DEV_SIGNING_KEY, SIGNING_KEY or both.
umask 077
WITH=()
for name in DEV_SIGNING_KEY SIGNING_KEY; do
  [[ -n "${!name:-}" ]] || continue
  head -n 1 <<<"${!name}" | tr -d '\r\n' >"/keys/$name.pass"
  tail -n +2 <<<"${!name}" | tr -d '\r' >"/keys/$name.private"
  WITH+=("$name")
done
unset DEV_SIGNING_KEY SIGNING_KEY
source /registry.sh
[[ "$COMMIT" =~ ^g[0-9a-f]{7}$ ]] || { echo "no commit: '$COMMIT'" >&2; exit 1; }
(( ${#WITH[@]} )) || { echo "no key" >&2; exit 1; }
echo "a passphrase for a key that signs nothing" >/keys/other-pass
skopeo generate-sigstore-key --output-prefix /keys/other --passphrase-file /keys/other-pass >/dev/null
OTHER="[\"$(base64 -w0 /keys/other.pub)\"]"
publish() {  # publish NAME: sign what this run has uploaded as NAME-dev:build-RUN, under the names NAME-dev:COMMIT and NAME-dev:latest
  local ref="$REGISTRY/$OWNER/$1-dev" digest tag key
  digest=$(skopeo inspect --authfile "$AUTH" --no-tags --format '{{.Digest}}' "docker://$ref:build-$RUN") || { echo "$ref:build-$RUN is not there" >&2; return 1; }
  is_digest "$digest" || return 1
  for key in "${WITH[@]}"; do                            # the signatures belong to the digest: each round adds one, and "latest" moves only when all are there
    skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet --sign-by-sigstore-private-key "/keys/$key.private" --sign-passphrase-file "/keys/$key.pass" "docker://$ref@$digest" "docker://$ref:$COMMIT" || return 1
  done
  skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet "docker://$ref@$digest" "docker://$ref:latest" || return 1
  accepts "$KEYS_NOW" "$1-dev:latest" || { echo "$ref:latest is refused by the keys that this source ships: is the secret another key?" >&2; return 1; }
  if accepts "$OTHER" "$1-dev:latest" 2>/keys/err; then echo "$ref:latest is also accepted with a key that did not sign it: the check does not work" >&2; return 1; fi
  if [[ " ${WITH[*]} " == *" SIGNING_KEY "* && "$KEYS_FIRST" != "$KEYS_NOW" ]] && ! accepts "$KEYS_FIRST" "$1-dev:latest" 2>/keys/err; then     # nobody else would notice before the next version
    echo "::warning::The secret TGOS_SIGNING_KEY is not the key that PCs with 0.1.6 to 0.1.10 know, so they refuse $1-dev:latest. Did somebody replace it (docs/update-keys.md, \"When something goes wrong\")?"
  fi
  echo "$ref:latest and $ref:$COMMIT are $digest, signed with ${WITH[*]}, and a PC with this source accepts them"
}
publish tgos || exit 1
publish tgos-nvidia || exit 1
