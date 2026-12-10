#!/usr/bin/env bash
# Runs in the tool container of dev.sh. Environment: registry.sh's, and RUN, COMMIT, SIGNING_KEY, KEYS_NOW.
umask 077
head -n 1 <<<"$SIGNING_KEY" | tr -d '\r\n' >/keys/pass
tail -n +2 <<<"$SIGNING_KEY" | tr -d '\r' >/keys/private
unset SIGNING_KEY
source /registry.sh
[[ "$COMMIT" =~ ^g[0-9a-f]{7}$ ]] || { echo "no commit: '$COMMIT'" >&2; exit 1; }
skopeo generate-sigstore-key --output-prefix /keys/other --passphrase-file /keys/pass >/dev/null
OTHER="[\"$(base64 -w0 /keys/other.pub)\"]"
publish() {  # publish NAME: sign what this run has uploaded as NAME-dev:build-RUN, under the names NAME-dev:COMMIT and NAME-dev:latest
  local ref="$REGISTRY/$OWNER/$1-dev" digest tag
  digest=$(skopeo inspect --authfile "$AUTH" --no-tags --format '{{.Digest}}' "docker://$ref:build-$RUN") || { echo "$ref:build-$RUN is not there" >&2; return 1; }
  is_digest "$digest" || return 1
  for tag in "$COMMIT" latest; do
    skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet --sign-by-sigstore-private-key /keys/private --sign-passphrase-file /keys/pass "docker://$ref@$digest" "docker://$ref:$tag" || return 1
  done
  accepts "$KEYS_NOW" "$1-dev:latest" || { echo "$ref:latest is refused by the keys that this source ships: is the secret another key?" >&2; return 1; }
  if accepts "$OTHER" "$1-dev:latest" 2>/keys/err; then echo "$ref:latest is also accepted with a key that did not sign it: the check does not work" >&2; return 1; fi
  echo "$ref:latest and $ref:$COMMIT are $digest, signed, and a PC with this source accepts them"
}
publish tgos || exit 1
publish tgos-nvidia || exit 1
