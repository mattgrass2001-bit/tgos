#!/usr/bin/bash
# stage-kernels.sh IMAGE... : vmlinuz, System.map and config of each image's kernel into /srv/tgos-lab/kernels/KVER/, vmlinux extracted from vmlinuz
# (as the kernel's scripts/extract-vmlinux does: the first compressed stream in vmlinuz whose output is an ELF file). Read-only on the images.
set -euo pipefail
for img in "$@"; do
  m=$(podman image mount "$img"); trap 'podman image unmount "$img" >/dev/null 2>&1 || true' EXIT
  for kd in "$m"/usr/lib/modules/*/; do
    k=$(basename "$kd"); [[ -f "$kd/vmlinuz" ]] || continue
    d=/srv/tgos-lab/kernels/$k; mkdir -p "$d"
    for f in vmlinuz System.map config; do [[ -f "$kd/$f" ]] && cp "$kd/$f" "$d/$f"; done
    python3 -I - "$d/vmlinuz" "$d/vmlinux" <<'PY'
import subprocess, sys
data = open(sys.argv[1], "rb").read()
tools = [(b"\x28\xb5\x2f\xfd", ["zstd", "-dc"]), (b"\xfd7zXZ\x00", ["xz", "-dc"]), (b"\x1f\x8b\x08", ["gzip", "-dc"]), (b"\x02!L\x18", ["lz4", "-dc"]), (b"BZh", ["bzip2", "-dc"])]
for magic, cmd in tools:
    pos = data.find(magic)
    while pos != -1:
        r = subprocess.run(cmd, input=data[pos:], capture_output=True)
        if r.stdout[:4] == b"\x7fELF":
            open(sys.argv[2], "wb").write(r.stdout); print(f"vmlinux: {' '.join(cmd)} at offset {pos}, {len(r.stdout)} bytes"); sys.exit(0)
        pos = data.find(magic, pos + 1)
sys.exit("no compressed ELF found in " + sys.argv[1])
PY
    echo "== $k from $img ($(podman image inspect "$img" --format '{{.Id}}' | cut -c1-12))"; (cd "$d" && sha256sum vmlinuz vmlinux System.map config 2>/dev/null)
  done
  podman image unmount "$img" >/dev/null; trap - EXIT
done
