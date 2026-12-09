# Shared by the scripts of the workflow "TGOS image". The tools are pinned by digest and have the same versions as the lab's: with them the build and its digest are reproducible.
set -euo pipefail
PODMAN_IMAGE=quay.io/podman/stable@sha256:59580634d8b5e22e47b01d75bf435756303d9ceb8d084d1286ad02e94b2701da   # v6.2.1
SKOPEO_IMAGE=quay.io/skopeo/stable@sha256:6bf19d1338db4333162b89ea3506e9a58d6bc5da7a0528cbbf3191d580626e0b   # v1.25.1
REGISTRY=ghcr.io
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
[[ "$VER" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "no version in src/tgos/__init__.py" >&2; exit 1; }
# the bigger one of the machine's two disks
WORK=/mnt/tgos; [[ $(df --output=avail / | tail -1) -gt $(df --output=avail /mnt | tail -1) ]] && WORK=/var/tgos
sudo mkdir -p "$WORK/storage" "$WORK/work" "$WORK/oci"
tested() { python3 -I "$REPO/tools/tested-images.py" show "$VER" "$1"; }      # tested NAME: the digest that passed the release test, or nothing
skopeo_box() { sudo docker run --rm -i -v "$WORK/oci:/oci" "$@"; }
