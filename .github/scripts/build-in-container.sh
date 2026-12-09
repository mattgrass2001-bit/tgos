#!/usr/bin/env bash
# Runs in a container of the Bazzite image on GitHub's machine, as root. The rules in that image require Universal Blue's signature for the base image that podman loads here. Environment: NAME, VARIANT, VER, BUILD_ID.
set -euo pipefail
cp /repo/.github/scripts/storage.conf /etc/containers/storage.conf
podman --version
export LAB_ROOT=/work
source /repo/lab/bases.sh
args=(); [[ "$VARIANT" == nvidia-open ]] && args=(--base "$NVIDIA_BASE" --variant nvidia-open)
bash /repo/lab/image-build.sh --tag "localhost/$NAME:$VER" --build-id "${BUILD_ID:-release}" --evidence /work/evidence "${args[@]}"
python3 -I /repo/lab/release_judge.py build /work/evidence
echo "image id: $(podman image inspect "localhost/$NAME:$VER" --format '{{.Id}}')"
podman image inspect "localhost/$NAME:$VER" --format '{{range .RootFS.Layers}}{{println .}}{{end}}' | tail -3
