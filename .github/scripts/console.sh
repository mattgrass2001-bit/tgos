#!/usr/bin/env bash
# Use console mode's screens in the image that build.sh has built, with that image's own Qt (lab/console/screens.py): first the cases on a PC that is made up, then console mode and every page of its
# settings with KDE's own parts, which a new base can change. The unit tests run the same cases with the Qt of a Python package. No screen is needed. Environment: NAME.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
out=$(mktemp)
box --privileged -v "$WORK/storage:/var/lib/containers" -v "$WORK/tmp:/var/tmp" -v "$REPO:/repo:ro" -v "$REPO/.github/scripts/storage.conf:/etc/containers/storage.conf:ro" \
  --entrypoint podman "$TOOLS" run --rm --network none -v /repo:/repo:ro --user 1000:1000 --entrypoint bash "localhost/$NAME:$VER" \
  -c 'for how in "" --kde; do timeout 180 python3 -I -B /repo/lab/console/screens.py --qml /usr/share/tgos/console $how || exit 1; done' 2>&1 | tee "$out" && code=0 || code=$?
{ echo "### The screens of console mode"; echo '```'; cat "$out"; echo '```'; } >>"$GITHUB_STEP_SUMMARY"
exit "$code"
