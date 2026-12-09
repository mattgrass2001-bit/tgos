#!/usr/bin/env bash
# Runs in the tool container of sign.sh. Environment: registry.sh's, and RUN, VER, SIGNING_KEY, D_tgos, D_nvidia, KEYS_NOW, BEFORE, KEYS_BEFORE.
umask 077
head -n 1 <<<"$SIGNING_KEY" | tr -d '\r\n' >/keys/pass
tail -n +2 <<<"$SIGNING_KEY" | tr -d '\r' >/keys/private
unset SIGNING_KEY
source /registry.sh
skopeo generate-sigstore-key --output-prefix /keys/other --passphrase-file /keys/pass >/dev/null
OTHER="[\"$(base64 -w0 /keys/other.pub)\"]"
sign() {  # sign NAME DIGEST
  local ref="$REGISTRY/$OWNER/$1"
  is_digest "$2" || return 1
  [[ "$(skopeo inspect --authfile "$AUTH" --no-tags --format '{{.Digest}}' "docker://$ref:build-$RUN")" == "$2" ]] || { echo "$ref: the uploaded image is not the tested one" >&2; return 1; }
  skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet --sign-by-sigstore-private-key /keys/private --sign-passphrase-file /keys/pass "docker://$ref@$2" "docker://$ref:$VER" || return 1
  echo "$ref:$VER signed ($2)"
  accepts "$KEYS_NOW" "$1:$VER" || { echo "$ref:$VER is refused by the keys that this version ships: is the secret another key?" >&2; return 1; }
  echo "$ref:$VER is accepted by a PC with $VER"
  if [[ -n "$BEFORE" ]]; then
    accepts "$KEYS_BEFORE" "$1:$VER" || { echo "$ref:$VER is refused by every PC that runs $BEFORE, because it does not know the key. Sign it with a key that $BEFORE ships" >&2; return 1; }
    echo "$ref:$VER is accepted by a PC with $BEFORE"
  fi
  if accepts "$OTHER" "$1:$VER" 2>/keys/err; then echo "$ref:$VER is also accepted with a key that did not sign it: the check does not work" >&2; return 1; fi
  echo "$ref:$VER is refused with another key"
}
sign tgos "$D_tgos" || exit 1
sign tgos-nvidia "$D_nvidia" || exit 1
