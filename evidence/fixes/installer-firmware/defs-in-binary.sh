#!/usr/bin/env bash
# E-270: are the files of image/installer/bib-defs (TGOS's lines taken out) the definitions inside the pinned bootc-image-builder?
#
#   evidence/fixes/installer-firmware/defs-in-binary.sh WORKDIR     (WORKDIR: an empty folder with about 300 MB free)
#
# Downloads the pinned image's layer that holds /usr/bin/bootc-image-builder from quay.io (anonymous; checked against its digest), reads the
# version that the binary was built with, and looks for each file's exact bytes in the binary (go:embed keeps files as they are).
# Nothing from the image is run. The digest is the one of lab/image-iso.sh.
set -euo pipefail
W="${1:?WORKDIR}"; mkdir -p "$W"; W=$(cd "$W" && pwd)
REPO=$(cd "$(dirname "${BASH_SOURCE[0]}")/../../.." && pwd)
BIB=$(sed -n 's/^BIB=quay.io\/centos-bootc\/bootc-image-builder@\(sha256:[0-9a-f]*\)$/\1/p' "$REPO/lab/image-iso.sh")
[[ -n "$BIB" ]] || { echo "no pinned digest in lab/image-iso.sh" >&2; exit 1; }
API=https://quay.io/v2/centos-bootc/bootc-image-builder
TOKEN=$(curl -sf "https://quay.io/v2/auth?service=quay.io&scope=repository:centos-bootc/bootc-image-builder:pull" | python3 -I -c 'import json,sys; print(json.load(sys.stdin)["token"])')
curl -sf -H "Authorization: Bearer $TOKEN" -H 'Accept: application/vnd.docker.distribution.manifest.v2+json, application/vnd.oci.image.manifest.v1+json' \
  "$API/manifests/$BIB" -o "$W/manifest.json"
echo "pinned image: quay.io/centos-bootc/bootc-image-builder@$BIB"
echo "manifest sha256: $(sha256sum "$W/manifest.json" | cut -d' ' -f1) (must be the pinned digest)"
[[ "sha256:$(sha256sum "$W/manifest.json" | cut -d' ' -f1)" == "$BIB" ]] || { echo "the manifest is not the pinned one" >&2; exit 1; }
found=""
for layer in $(python3 -I -c 'import json,sys; [print(l["digest"]) for l in json.load(open(sys.argv[1]))["layers"]]' "$W/manifest.json"); do
  f="$W/layer-${layer#sha256:}.tgz"
  curl -sfL -H "Authorization: Bearer $TOKEN" "$API/blobs/$layer" -o "$f"
  [[ "sha256:$(sha256sum "$f" | cut -d' ' -f1)" == "$layer" ]] || { echo "layer $layer does not match its digest" >&2; exit 1; }
  if tar -tzf "$f" usr/bin/bootc-image-builder >/dev/null 2>&1; then
    tar -xzf "$f" -C "$W" usr/bin/bootc-image-builder; found="$layer"; break
  fi
done
[[ -n "$found" ]] || { echo "no layer holds usr/bin/bootc-image-builder" >&2; exit 1; }
echo "usr/bin/bootc-image-builder (the entry point; usr/bin/image-builder is a hard link to it) from layer $found, sha256 $(sha256sum "$W/usr/bin/bootc-image-builder" | cut -d' ' -f1)"
python3 -I - "$W/usr/bin/bootc-image-builder" "$REPO/image/installer/bib-defs" "$BIB" <<'PY'
import hashlib, re, sys
from pathlib import Path
binary, defs = Path(sys.argv[1]).read_bytes(), Path(sys.argv[2])
m = re.search(rb"-X 'main\.version=([0-9.]+)'", binary)
print("built as image-builder", m.group(1).decode() if m else "(version not found)")
print("override switch in the binary: yamldir", b"yamldir" in binary, "| IMAGE_BUILDER_EXPERIMENTAL", b"IMAGE_BUILDER_EXPERIMENTAL" in binary,
      "| warning text", b"WARNING: using experimental override dir %q" in binary)
known = ["fedora/imagetypes.yaml", "bootc-generic/imagetypes.yaml", "rhel-7/imagetypes.yaml", "rhel-8/imagetypes.yaml", "rhel-9/imagetypes.yaml",
         "rhel-10/imagetypes.yaml", "rhivos-2/imagetypes.yaml", "rhivos-core-2/imagetypes.yaml", "eln-11/_shared.yaml", "eln-11/disk.yaml",
         "fedora/_shared.yaml", "bootc-generic/_shared.yaml"]
inbin = [k for k in known if k.encode() in binary]
print("definition files named in the binary (of a list of known names):", " ".join(inbin))
print("of these, not in bib-defs (other distributions):", " ".join(k for k in inbin if not (defs / k).exists()))
pin = next(l for l in (defs / "UPSTREAM.sha256").read_text().splitlines() if l.startswith("# pinned: "))
print("UPSTREAM.sha256 names the pinned image:", sys.argv[3] in pin)
bad = 0 if sys.argv[3] in pin else 1
for line in (defs / "UPSTREAM.sha256").read_text().splitlines():
    if not line or line.startswith("#"):
        continue
    want, name = line.split("  ", 1)
    kept = b"".join(l for l in (defs / name).read_bytes().splitlines(keepends=True) if b"# TGOS" not in l)
    ok_hash = hashlib.sha256(kept).hexdigest() == want
    n = binary.count(kept)
    bad += not (ok_hash and n == 1)
    print(f"{name}: {len(kept)} bytes, sha256 {'as UPSTREAM.sha256' if ok_hash else 'NOT as UPSTREAM.sha256'}, found in the binary {n} time(s)")
print("RESULT:", "every file is the pinned binary's own copy" if not bad else f"{bad} problem(s)")
sys.exit(1 if bad else 0)
PY
