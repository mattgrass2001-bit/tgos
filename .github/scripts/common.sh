# Shared by the scripts of the workflow "TGOS image". The tools (podman, skopeo, Python) come from the Bazzite image that TGOS is built on: it is pinned by digest, it is needed here
# anyway, and its versions are those of the lab, so that the build and its digest are reproducible. (The tags of podman's own images move, and the old digests disappear.)
set -euo pipefail
REGISTRY=ghcr.io
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
source "$REPO/lab/bases.sh"
TOOLS="$DESKTOP_BASE"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
[[ "$VER" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || { echo "no version in src/tgos/__init__.py" >&2; exit 1; }
# the bigger one of the machine's two disks
WORK=/mnt/tgos; [[ $(df --output=avail / | tail -1) -gt $(df --output=avail /mnt | tail -1) ]] && WORK=/var/tgos
sudo mkdir -p "$WORK/storage" "$WORK/work" "$WORK/tmp" "$WORK/oci"         # real folders: podman cannot put its overlays on the overlay of a container
tested() { python3 -I "$REPO/tools/tested-images.py" show "$VER" "$1"; }      # tested NAME: the digest that passed the release test, or nothing
tool_box() { docker run --rm -v "$WORK/oci:/oci" "$@"; }         # tool_box DOCKER-OPTIONS "$TOOLS" COMMAND. Without sudo: it would drop the environment that "-e NAME" passes on
