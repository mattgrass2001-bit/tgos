#!/usr/bin/env bash
# Runs in the skopeo container of sign.sh. Nothing from the images is executed here.
set -euo pipefail
umask 077
head -n 1 <<<"$SIGNING_KEY" | tr -d '\r\n' >/keys/pass
tail -n +2 <<<"$SIGNING_KEY" | tr -d '\r' >/keys/private
unset SIGNING_KEY
AUTH=/keys/auth.json
printf %s "$TOKEN" | skopeo login --authfile "$AUTH" -u "$OWNER" --password-stdin "$REGISTRY" >/dev/null
unset TOKEN
printf 'docker:\n  %s/%s:\n    use-sigstore-attachments: true\n' "$REGISTRY" "$OWNER" >/etc/containers/registries.d/tgos.yaml
policy() {  # policy KEYFILE: accept only images of this account that are signed with KEYFILE
  printf '{"default":[{"type":"reject"}],"transports":{"docker":{"%s/%s":[{"type":"sigstoreSigned","keyPath":"%s","signedIdentity":{"type":"matchRepository"}}]}}}' "$REGISTRY" "$OWNER" "$1"
}
policy /tgos-updates.pub >/keys/policy.json
skopeo generate-sigstore-key --output-prefix /keys/other --passphrase-file /keys/pass >/dev/null
policy /keys/other.pub >/keys/wrong.json
sign() {  # sign NAME DIGEST
  local ref="$REGISTRY/$OWNER/$1"
  [[ "$2" =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "not a digest: $2" >&2; return 1; }
  [[ "$(skopeo inspect --authfile "$AUTH" --no-tags --format '{{.Digest}}' "docker://$ref:build-$RUN")" == "$2" ]] || { echo "$ref: the uploaded image is not the tested one" >&2; return 1; }
  skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet --sign-by-sigstore-private-key /keys/private --sign-passphrase-file /keys/pass "docker://$ref@$2" "docker://$ref:$VER"
  echo "$ref:$VER signed ($2)"
  skopeo --policy /keys/policy.json copy --authfile "$AUTH" --preserve-digests --quiet "docker://$ref:$VER" "oci:/oci/check:$1"
  echo "$ref:$VER is accepted with the key that TGOS ships"
  if skopeo --policy /keys/wrong.json copy --authfile "$AUTH" --preserve-digests --quiet "docker://$ref:$VER" "oci:/oci/check:$1-wrong" 2>/keys/err; then
    echo "$ref:$VER is also accepted with another key: the check does not work" >&2; return 1
  fi
  echo "$ref:$VER is refused with another key"
}
sign tgos "$D_tgos"
sign tgos-nvidia "$D_nvidia"
for n in tgos tgos-nvidia; do                       # only now, when both are good
  skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet "docker://$REGISTRY/$OWNER/$n:$VER" "docker://$REGISTRY/$OWNER/$n:stable"
  echo "$REGISTRY/$OWNER/$n:stable is now $VER"
done
