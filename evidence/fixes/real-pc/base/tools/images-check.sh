#!/usr/bin/env bash
# One of the build's checks on whole images: images-check.sh REPO udev-check|rollback-check. 0.1.7 and its base, both new bases as they come, and both trial images of 0.1.8.
REPO=${1:?}; CHECK=${2:?}; source "$REPO/lab/bases.sh"
echo "# $(date -u +%Y-%m-%dT%H:%M:%SZ) VIRTUAL: image/build/$CHECK.py of the work tree in a container of each image; exit 1 stops a build"
while read -r image what; do
  echo; echo "## $what: $image ($(podman image inspect "$image" --format '{{.Id}}' | cut -c1-12), Bazzite $(podman image inspect "$image" --format '{{index .Labels "org.opencontainers.image.version"}}'))"
  podman run --rm --network=none -v "$REPO:/repo:ro" "$image" python3 -B "/repo/image/build/$CHECK.py" 2>&1 | grep -v "INFO Not using native diff" | cut -c1-420; echo "exit ${PIPESTATUS[0]}"
done <<EOT
ghcr.io/ublue-os/bazzite@sha256:b0c3d9928a0214c65283747ab9d92f8165ba71a80a8920a6398e9b0d77e6cf1d the base of 0.1.7
localhost/tgos:0.1.7 TGOS 0.1.7
$DESKTOP_BASE the new base, desktop
$NVIDIA_BASE the new base, NVIDIA
localhost/tgos:0.1.8-wip the trial image, desktop
localhost/tgos-nvidia:0.1.8-wip the trial image, NVIDIA
EOT
