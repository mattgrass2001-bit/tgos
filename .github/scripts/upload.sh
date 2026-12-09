#!/usr/bin/env bash
# Upload the image that build.sh has exported and compared, without a signature: no PC accepts it like this. Environment: NAME, OWNER, RUN, TOKEN.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
skopeo_box -e TOKEN -e OWNER --entrypoint bash "$SKOPEO_IMAGE" -ec \
  'printf %s "$TOKEN" | skopeo login --authfile /tmp/auth.json -u "$OWNER" --password-stdin "$1" >/dev/null
   skopeo copy --authfile /tmp/auth.json --preserve-digests --retry-times 3 --quiet "oci:/oci/$2:$3" "docker://$1/$OWNER/$2:build-$4"' upload "$REGISTRY" "$NAME" "$VER" "$RUN"
echo "uploaded $REGISTRY/$OWNER/$NAME:build-$RUN"
