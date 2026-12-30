#!/usr/bin/env bash
# A developer build with this checkout's own files over it, for a change that has no published build yet. LAB ONLY, on one of GitHub's machines.
#
#   lab/github/this-checkout.sh PARENT IMAGE      IMAGE = PARENT and one layer: the parts of image/build/build.sh that copy TGOS's files, link its units and
#                                                 build its initramfs, with its name in the image's own list (K-10), run by a container of PARENT. What a change takes
#                                                 away from the image stays in it.
#   lab/github/this-checkout.sh build BASE IMAGE REF   IMAGE = the whole of image/Containerfile on BASE, the image of a Bazzite base in this machine's storage, whose pinned
#                                                 reference is REF. The build is GitHub's own except for the dates and the digest of the result.
set -euo pipefail
PARTS=(2 3 5 7 7c 7d 8b)                                               # sections of build.sh; the others change the base or need its state before TGOS

parts() {  # the sections, as they stand in build.sh
  echo 'set -euxo pipefail; CTX=/ctx REPORT_DIR=/usr/share/tgos/build BOOT_BEFORE="" RECORDS_BEFORE="" TGOS_VARIANT=desktop BASE_IMAGE=tgos-dev TGOS_IMAGE_VERSION=this-checkout; boot_path_digest() { :; }; records_digest() { :; }'
  echo 'rm -f /usr/lib/systemd/system/{,*.wants/}tgos-status{,-after-sleep}.service'      # section 5 stops at a unit with [Install] and links in /usr only; these come with section 7
  local part; for part in xwayland/packages.sh apps/packages.sh rpm-list.sh; do [[ ! -e "$1/packaging/$part" ]] || echo "KEEP_NEWER=1 bash /ctx/packaging/$part"; done
  local p; for p in "${PARTS[@]}"; do sed -n "/^# --- $p\. /,/^# --- /{/^# --- [^$p]/!p}" "$1/image/build/build.sh" | grep . || { echo "build.sh has no section $p" >&2; return 1; }; done
}

if [[ ${1:-} == parts ]]; then parts "$2"; exit; fi
repo=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
[[ ! -e "$repo/packaging/apps" ]] || bash "$repo/packaging/apps/fetch.sh"
dir=$(mktemp -d); trap 'rm -rf "$dir"' EXIT
mkdir "$dir/ctx"; cp -r "$repo"/{image,src,data,packaging} "$dir/ctx/"
[[ ! -e $dir/ctx/packaging/look/build/fetch.sh ]] || bash "$dir/ctx/packaging/look/build/fetch.sh" "$dir/ctx/packaging/look/build/fetched"      # for the compile step, which has no network
if [[ ${1:-} == build ]]; then
  version=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$repo/src/tgos/__init__.py")
  label() { podman image inspect "$2" --format "{{ index .Labels \"org.opencontainers.image.$1\" }}"; }
  podman build -q --network=none --pull=never --layers=false -f "$repo/image/Containerfile" --timestamp "$(podman image inspect "$2" --format '{{.Created.Unix}}')" \
    --build-arg BASE_IMAGE="$2" --build-arg BASE_NAME="${4%@*}" --build-arg BASE_DIGEST="${4#*@}" --build-arg BASE_VERSION="$(label version "$2")" --build-arg BASE_REVISION="$(label revision "$2")" \
    --build-arg TGOS_VERSION="$version" --build-arg TGOS_IMAGE_VERSION="$(label version "$2")-tgos.$version" --build-arg TGOS_BUILD_ID=this-build -t "$3" "$dir/ctx"
  exit
fi
parts "$repo" >"$dir/ctx/parts.sh"
cat >"$dir/Containerfile" <<EOF
FROM $1 AS compiled
RUN --mount=type=bind,source=ctx,target=/ctx --mount=type=tmpfs,target=/tmp if [ -e /ctx/packaging/look/build/run.sh ]; then bash /ctx/packaging/look/build/run.sh /ctx/packaging/look/build/fetched /out; else mkdir /out; fi
FROM $1
RUN --mount=type=bind,source=ctx,target=/ctx --mount=type=bind,from=compiled,source=/out,target=/compiled --mount=type=tmpfs,target=/run --mount=type=tmpfs,target=/tmp --mount=type=tmpfs,target=/var/tmp bash /ctx/parts.sh
EOF
podman build -q --network=none --pull=never --layers=false --timestamp "$(podman image inspect "$1" --format '{{.Created.Unix}}')" -t "$2" "$dir"
