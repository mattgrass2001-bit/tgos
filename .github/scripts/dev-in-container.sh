#!/usr/bin/env bash
# Runs in the tool container of dev.sh. Environment: registry.sh's, and RUN, COMMIT, KEYS_NOW, KEYS_FIRST (those of 0.1.10; without them only KEYS_NOW counts), ONLY_WAY (1: "latest"
# moves only to a build that a PC with KEYS_FIRST takes, see dev.sh), and DEV_SIGNING_KEY, SIGNING_KEY or both.
umask 077
KEYS_FIRST="${KEYS_FIRST:-$KEYS_NOW}" ONLY_WAY="${ONLY_WAY:-1}"
WITH=()
for name in DEV_SIGNING_KEY SIGNING_KEY; do
  [[ -n "${!name:-}" ]] || continue
  text="${!name}"
  if [[ "$name" == DEV_SIGNING_KEY ]]; then              # it may have been pasted by hand: empty lines before it and spaces around its passphrase, which has none, do no harm
    text="${text#"${text%%[![:space:]]*}"}"; first="${text%%$'\n'*}"
    text="${first%"${first##*[![:space:]]}"}${text#"$first"}"
  fi                                                     # never so for TGOS_SIGNING_KEY: a space may belong to its passphrase
  head -n 1 <<<"$text" | tr -d '\r\n' >"/keys/$name.pass"
  tail -n +2 <<<"$text" | tr -d '\r' >"/keys/$name.private"
  WITH+=("$name")
done
unset DEV_SIGNING_KEY SIGNING_KEY text first
source /registry.sh
GUIDE='docs/update-keys.md, "When something goes wrong"'
[[ "$COMMIT" =~ ^g[0-9a-f]{7}$ ]] || { echo "no commit: '$COMMIT'" >&2; exit 1; }
(( ${#WITH[@]} )) || { echo "no key" >&2; exit 1; }
echo "a passphrase for a key that signs nothing" >/keys/other-pass
skopeo generate-sigstore-key --output-prefix /keys/other --passphrase-file /keys/other-pass >/dev/null
OTHER="[\"$(base64 -w0 /keys/other.pub)\"]"
publish() {  # publish NAME: sign what this run has uploaded as NAME-dev:build-RUN, under the names NAME-dev:COMMIT and NAME-dev:latest
  local ref="$REGISTRY/$OWNER/$1-dev" digest key other
  digest=$(skopeo inspect --authfile "$AUTH" --no-tags --format '{{.Digest}}' "docker://$ref:build-$RUN") || { echo "$ref:build-$RUN is not there" >&2; return 1; }
  is_digest "$digest" || return 1
  for key in "${WITH[@]}"; do                            # the signatures belong to the digest: each round adds one, and "latest" moves only when all are there and good
    skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet --sign-by-sigstore-private-key "/keys/$key.private" --sign-passphrase-file "/keys/$key.pass" "docker://$ref@$digest" "docker://$ref:$COMMIT" ||
      { echo "$ref: nothing was signed with the secret TGOS_$key (the reason is above). What to do: $GUIDE." >&2
        [[ "$key" == SIGNING_KEY && "${#WITH[@]}" == 2 && "$ONLY_WAY" == 0 ]] || { echo "$ref:latest has not moved" >&2; return 1; }; }     # else the check below says it once more, as a warning
  done
  accepts "$KEYS_NOW" "$1-dev:$COMMIT" || { echo "$ref:$COMMIT is refused by the keys that this source ships: is the secret another key ($GUIDE)? $ref:latest has not moved." >&2; return 1; }
  if accepts "$OTHER" "$1-dev:$COMMIT" quietly; then echo "$ref:$COMMIT is also accepted with a key that did not sign it: the check does not work" >&2; return 1; fi
  if [[ " ${WITH[*]} " == *" SIGNING_KEY "* && "$KEYS_FIRST" != "$KEYS_NOW" ]] && ! accepts "$KEYS_FIRST" "$1-dev:$COMMIT"; then     # nobody else would notice before the next version
    other="The secret TGOS_SIGNING_KEY is not the key that PCs with 0.1.6 to 0.1.10 know, so they refuse $1-dev:$COMMIT. Did somebody replace it ($GUIDE)?"
    [[ "$ONLY_WAY" == 0 ]] || { echo "$other $ref:latest has not moved: it stays the build that those PCs can take, until a tested version with other keys than 0.1.10 is out." >&2; return 1; }
    echo "::warning::$other"
  fi
  # --remove-signatures, here and wherever a copy only gives a name: the signatures belong to the digest and are there already. Without the flag skopeo writes their list once more, and an old answer of the
  # registry could shorten it after the checks.
  skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --remove-signatures --quiet "docker://$ref@$digest" "docker://$ref:latest" || return 1
  [[ "$(skopeo inspect --authfile "$AUTH" --no-tags --format '{{.Digest}}' "docker://$ref:latest")" == "$digest" ]] || { echo "$ref:latest is another image than the one just published" >&2; return 1; }
  echo "$ref:latest and $ref:$COMMIT are $digest, signed with ${WITH[*]}, and a PC with this source accepts them"
}
publish tgos || exit 1
publish tgos-nvidia || exit 1
