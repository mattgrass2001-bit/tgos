#!/usr/bin/env bash
# Upload the image that build.sh has exported and compared, without a signature: no PC accepts it like this. Environment: NAME, OWNER, RUN, TOKEN, and SUFFIX ("-dev" for a
# build of the developer branch, which goes to a repository of its own; nothing for a release).
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
SUFFIX="${SUFFIX:-}"; [[ -z "$SUFFIX" || "$SUFFIX" == -dev ]] || { echo "unknown suffix '$SUFFIX'" >&2; exit 1; }
box -e TOKEN -e OWNER --entrypoint bash "$TOOLS" -ec \
  'printf %s "$TOKEN" | skopeo login --authfile /tmp/auth.json -u "$OWNER" --password-stdin "$1" >/dev/null
   skopeo copy --authfile /tmp/auth.json --preserve-digests --retry-times 3 --quiet "oci:/oci/$2:$3" "docker://$1/$OWNER/$2$5:build-$4"' upload "$REGISTRY" "$NAME" "$VER" "$RUN" "$SUFFIX"
echo "uploaded $REGISTRY/$OWNER/$NAME$SUFFIX:build-$RUN"
