#!/usr/bin/env bash
# A developer build with this checkout's own files over it, for a change that has no published build yet. LAB ONLY, on one of GitHub's machines.
#
#   lab/github/this-checkout.sh PARENT IMAGE      IMAGE = PARENT and one layer: the parts of image/build/build.sh that copy TGOS's files, link its units and
#                                                 build its initramfs, with its name in the image's own list (K-10), run by a container of PARENT. What a change takes
#                                                 away from the image stays in it.
set -euo pipefail
PARTS=(2 3 5 7 7c 8b)                                               # sections of build.sh; the others change the base or need its state before TGOS

parts() {  # the sections, as they stand in build.sh
  echo 'set -euxo pipefail; CTX=/ctx REPORT_DIR=/usr/share/tgos/build BOOT_BEFORE="" TGOS_VARIANT=desktop BASE_IMAGE=tgos-dev TGOS_IMAGE_VERSION=this-checkout; boot_path_digest() { :; }'
  echo 'rm /usr/lib/systemd/system/tgos-status.service'               # section 5 looks at every tgos unit; this one comes with section 7
  local p; for p in "${PARTS[@]}"; do sed -n "/^# --- $p\. /,/^# --- /{/^# --- [^$p]/!p}" "$1/image/build/build.sh" | grep . || { echo "build.sh has no section $p" >&2; return 1; }; done
}

if [[ ${1:-} == parts ]]; then parts "$2"; exit; fi
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
dir=$(mktemp -d); trap 'rm -rf "$dir"' EXIT
mkdir "$dir/ctx"; cp -r "$repo"/{image,src,data,packaging} "$dir/ctx/"
parts "$repo" >"$dir/ctx/parts.sh"
cat >"$dir/Containerfile" <<EOF
FROM $1
RUN --mount=type=bind,source=ctx,target=/ctx --mount=type=tmpfs,target=/run --mount=type=tmpfs,target=/tmp --mount=type=tmpfs,target=/var/tmp bash /ctx/parts.sh
EOF
podman build -q --network=none --pull=never --timestamp "$(podman image inspect "$1" --format '{{.Created.Unix}}')" -t "$2" "$dir"
