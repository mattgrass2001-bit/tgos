#!/usr/bin/env bash
# Runs in a container of the Bazzite image on GitHub's machine, as root. lab/image-build.sh brings the base in with the rule of lab/bases.sh: only with Universal Blue's signature (lab/ublue-os.pub). Environment: NAME, VARIANT, VER, BUILD_ID.
set -euo pipefail
cp /repo/.github/scripts/storage.conf /etc/containers/storage.conf
podman --version
export LAB_ROOT=/work
source /repo/lab/bases.sh
args=(); [[ "$VARIANT" == nvidia-open ]] && args=(--base "$NVIDIA_BASE" --variant nvidia-open)
bash /repo/lab/image-build.sh --tag "localhost/$NAME:$VER" --build-id "${BUILD_ID:?}" --evidence /work/evidence "${args[@]}"
# Only for the first build of 0.1.10's content with the new keys: its lines for data/reference/boot-files.json, which need the size of the initramfs, and whether the module files are the listed ones. The next commit takes this out again.
root=$(podman image mount "localhost/$NAME:$VER"); base=$DESKTOP_BASE; [[ "$VARIANT" == nvidia-open ]] && base=$NVIDIA_BASE
cp /repo/data/reference/{boot-files,kernel-modules}.json /tmp/
python3 -I /repo/tools/bootfiles.py --file /tmp/boot-files.json add --image "$NAME" --release "$VER" --base "$base" --root "$root"
python3 -I /repo/tools/kernelmodules.py add --root "$root" --image "$NAME" --release "$VER" --list /tmp/kernel-modules.json
python3 -I - "$VER" <<'EOF_LINES'
import json, sys
for f, k in (("boot-files", "entries"), ("kernel-modules", "kernels")):
    old, new = (json.load(open(p + f + ".json"))[k] for p in ("/repo/data/reference/", "/tmp/"))
    print("LINES", f, len(old), len(new), json.dumps([{a: b for a, b in e.items() if len(json.dumps(b)) < 500} for e in new if sys.argv[1] in e["releases"]]))
    print("LINES", f, "the older ones are unchanged:", [{**e, "releases": 0} for e in old] == [{**e, "releases": 0} for e in new][:len(old)])
EOF_LINES
podman image unmount "localhost/$NAME:$VER" >/dev/null
python3 -I /repo/lab/release_judge.py build /work/evidence
grep -hE '^(root-programs|bootupd-record|udev-check|modules-check|kernel-check|own-name|quiet-start|packaging/xwayland|xwayland-check|windows): ' /work/build/logs/image-build-*.log /work/evidence/windows.txt || true      # what the image's own checks counted
echo "image id: $(podman image inspect "localhost/$NAME:$VER" --format '{{.Id}}')"
podman image inspect "localhost/$NAME:$VER" --format '{{range .RootFS.Layers}}{{println .}}{{end}}' | tail -3
