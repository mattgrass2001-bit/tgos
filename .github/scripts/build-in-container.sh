#!/usr/bin/env bash
# Runs in the podman container on GitHub's machine, as root. Environment: NAME, VARIANT, VER, BUILD_ID.
set -euo pipefail
cp /repo/.github/scripts/storage.conf /etc/containers/storage.conf
dnf -y -q install python3 tar diffutils findutils which >/dev/null
podman --version
export LAB_ROOT=/work
source /repo/lab/bases.sh
args=(); [[ "$VARIANT" == nvidia-open ]] && args=(--base "$NVIDIA_BASE" --variant nvidia-open)
bash /repo/lab/image-build.sh --tag "localhost/$NAME:$VER" --build-id "${BUILD_ID:-release}" --evidence /work/evidence "${args[@]}"
python3 -I /repo/lab/release_judge.py build /work/evidence
echo "image id: $(podman image inspect "localhost/$NAME:$VER" --format '{{.Id}}')"
podman image inspect "localhost/$NAME:$VER" --format '{{range .RootFS.Layers}}{{println .}}{{end}}' | tail -3
