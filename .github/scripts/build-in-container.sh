#!/usr/bin/env bash
# Runs in a container of the Bazzite image on GitHub's machine, as root. lab/image-build.sh brings the base in with the rule of lab/bases.sh: only with Universal Blue's signature (lab/ublue-os.pub). Environment: NAME, VARIANT, VER, BUILD_ID.
set -euo pipefail
cp /repo/.github/scripts/storage.conf /etc/containers/storage.conf
podman --version
export LAB_ROOT=/work
source /repo/lab/bases.sh
args=(); [[ "$VARIANT" == nvidia-open ]] && args=(--base "$NVIDIA_BASE" --variant nvidia-open)
bash /repo/lab/image-build.sh --tag "localhost/$NAME:$VER" --build-id "${BUILD_ID:?}" --evidence /work/evidence "${args[@]}"
python3 -I /repo/lab/release_judge.py build /work/evidence
<<<<<<< HEAD
grep -hE '^(root-programs|bootupd-record|udev-check|modules-check|own-name|quiet-start|packaging/xwayland|xwayland-check|windows): ' /work/build/logs/image-build-*.log /work/evidence/windows.txt || true      # what the image's own checks counted
=======
grep -hE '^(root-programs|bootupd-record|udev-check|modules-check|kernel-check|own-name|quiet-start|windows): ' /work/build/logs/image-build-*.log /work/evidence/windows.txt || true      # what the image's own checks counted
>>>>>>> origin/dev
echo "image id: $(podman image inspect "localhost/$NAME:$VER" --format '{{.Id}}')"
podman image inspect "localhost/$NAME:$VER" --format '{{range .RootFS.Layers}}{{println .}}{{end}}' | tail -3
