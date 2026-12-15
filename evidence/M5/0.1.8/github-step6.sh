#!/usr/bin/bash
# Publishing step 6 (VIRTUAL, GitHub's real registry): the old version's LAB-unattended ISO, made from the PUBLISHED 0.1.7 (by its tested digest, with TGOS's
# signature checked) with v0.1.7's own lab/image-iso.sh; then, from the release checkout (/work/tgos, ec446e5):
#   lab/github-update-test.sh OLD-ISO --by-itself   and   lab/github-nvidia-test.sh
set -euo pipefail
OLD=ghcr.io/mattgrass2001-bit/tgos@sha256:2f3b51216dadbe918aed5335729beeba2026ec08b0cd77e66478d166a19b3822   # release/tested-images.json, 0.1.7
V17=/srv/tgos-lab/work/v017-checkout
echo "##### $(date -u +%T) the published 0.1.7, by its tested digest, only with a signature of one of TGOS's keys (release/tested-images.json)"
d=$(mktemp -d); mkdir -p "$d/registries.d"
python3 -I - "$d" <<'PY'
import base64, json, sys, pathlib
d = pathlib.Path(sys.argv[1]); keys = json.load(open("/work/tgos/release/tested-images.json"))["0.1.7"]["keys"]
paths = []
for i, k in enumerate(keys):
    p = d / f"key{i}.pub"; p.write_bytes(base64.b64decode(k)); paths.append(str(p))
json.dump({"default": [{"type": "reject"}], "transports": {"docker": {"ghcr.io/mattgrass2001-bit": [{"type": "sigstoreSigned", "keyPaths": paths, "signedIdentity": {"type": "matchRepository"}}]},
           "containers-storage": {"": [{"type": "insecureAcceptAnything"}]}}}, open(d / "policy.json", "w"))
(d / "registries.d" / "tgos.yaml").write_text("docker:\n  ghcr.io/mattgrass2001-bit:\n    use-sigstore-attachments: true\n")
print("keys:", len(paths))
PY
skopeo --policy "$d/policy.json" --registries.d "$d/registries.d" copy --quiet --retry-times 3 --remove-signatures "docker://$OLD" containers-storage:localhost/tgos-published:0.1.7
rm -rf "$d"
echo "localhost/tgos-published:0.1.7: $(podman image inspect localhost/tgos-published:0.1.7 --format '{{ index .Labels "org.opencontainers.image.version" }} {{.Id}}')"
echo "##### $(date -u +%T) v0.1.7's lab/image-iso.sh --iso-unattended --image localhost/tgos-published:0.1.7"
ls /srv/tgos-lab/images/tgos/*-tgos.0.1.7-x86_64-LAB-unattended.iso >/dev/null 2>&1 && echo "the old ISO is there already" || ( cd "$V17" && bash lab/image-iso.sh --iso-unattended --image localhost/tgos-published:0.1.7 )
ISO=$(ls -t /srv/tgos-lab/images/tgos/*-tgos.0.1.7-x86_64-LAB-unattended.iso | head -1); echo "old ISO: $ISO"
cd /work/tgos
echo "##### $(date -u +%T) lab/github-update-test.sh $ISO --by-itself"
bash lab/github-update-test.sh "$ISO" --by-itself
echo "##### $(date -u +%T) lab/github-nvidia-test.sh"
bash lab/github-nvidia-test.sh
