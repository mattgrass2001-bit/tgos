#!/usr/bin/env bash
# Build one image like the lab does (lab/image-build.sh, no network during the build) and compare its digest with the tested one. Environment: NAME, VARIANT, MUST_MATCH,
# and for a build of the developer branch DEV=1 and SHA: such a build names its commit in its build id (BUILD_ID in /etc/os-release), a release is "release".
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
BUILD_ID=release; [[ "${DEV:-0}" == 1 ]] && BUILD_ID="dev-g${SHA:0:7}"
box --privileged -v "$WORK/storage:/var/lib/containers" -v "$WORK/work:/work" -v "$WORK/tmp:/var/tmp" -v "$REPO:/repo:ro" -e NAME -e VARIANT -e VER="$VER" -e BUILD_ID="$BUILD_ID" \
  --entrypoint bash "$TOOLS" /repo/.github/scripts/build-in-container.sh
echo "exporting the image"
sudo rm -rf "$WORK/oci/$NAME"
box --privileged -v "$WORK/storage:/var/lib/containers" -v "$REPO/.github/scripts/storage.conf:/etc/containers/storage.conf:ro" --entrypoint skopeo "$TOOLS" \
  copy --quiet "containers-storage:localhost/$NAME:$VER" "oci:/oci/$NAME:$VER"
digest=$(python3 -I -c 'import json, sys; print(json.load(open(sys.argv[1]))["manifests"][0]["digest"])' "$WORK/oci/$NAME/index.json")
want=$(tested "$NAME")
{ echo "### $NAME $VER"; echo "- built on GitHub: \`$digest\`"; echo "- tested in the lab: \`${want:-not recorded}\`"; } | tee -a "$GITHUB_STEP_SUMMARY"
if [[ "$digest" == "$want" ]]; then
  echo "- **identical**" | tee -a "$GITHUB_STEP_SUMMARY"
else
  echo "- **not the tested image**" | tee -a "$GITHUB_STEP_SUMMARY"
  python3 -I "$REPO/tools/describe-image.py" "$WORK/oci/$NAME"           # for the comparison with the same text from the lab
  [[ "$MUST_MATCH" == 1 ]] && { echo "GitHub's build is not the image that passed the release test: nothing is published" >&2; exit 1; }
fi
exit 0
