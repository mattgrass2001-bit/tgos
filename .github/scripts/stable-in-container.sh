#!/usr/bin/env bash
# Runs in the tool container of stable.sh. Environment: registry.sh's, and VERSION, D_tgos, D_nvidia, KEYS (JSON: version -> its public keys).
source /registry.sh
keys() { python3 -I -c 'import json, os, sys; print(json.dumps(json.loads(os.environ["KEYS"]).get(sys.argv[1], [])))' "$1"; }
check() {  # check NAME DIGEST: can a PC load this version from the registry, without a login, and does it accept the signature?
  local ref="$REGISTRY/$OWNER/$1" got now
  is_digest "$2" || return 1
  got=$(skopeo inspect --no-creds --no-tags --format '{{.Digest}}' "docker://$ref:$VERSION") || {
    echo "PCs cannot read $ref: the package is still private, or the version was never published." >&2
    echo "On GitHub open the package, 'Package settings', 'Change visibility', 'Public'. Then run this again." >&2; return 1; }
  [[ "$got" == "$2" ]] || { echo "$ref:$VERSION is not the tested image ($got)" >&2; return 1; }
  accepts "$(keys "$VERSION")" "$1:$VERSION" || { echo "$ref:$VERSION has no valid signature" >&2; return 1; }
  now=$(skopeo inspect --authfile "$AUTH" --no-tags --format '{{index .Labels "io.tgos.version"}}' "docker://$ref:stable" 2>/dev/null) || now=""
  if [[ -n "$now" ]]; then
    accepts "$(keys "$now")" "$1:$VERSION" || { echo "PCs with $now would refuse $ref:$VERSION" >&2; return 1; }
  fi
  echo "$ref: ${now:-nothing} -> $VERSION is possible"
}
check tgos "$D_tgos" || exit 1
check tgos-nvidia "$D_nvidia" || exit 1
for n in tgos tgos-nvidia; do                       # only now, when both are good
  skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet "docker://$REGISTRY/$OWNER/$n:$VERSION" "docker://$REGISTRY/$OWNER/$n:stable"
  echo "$REGISTRY/$OWNER/$n:stable is now $VERSION"
done
