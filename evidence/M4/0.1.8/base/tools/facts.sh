#!/usr/bin/env bash
# TGOS 0.1.8 base move: identity facts of the four Bazzite bases, after tools/verify.sh (VIRTUAL lab; changes nothing in the project).
# What the registry and the lab's storage say (digest, labels, created), and the key files inside each image (podman image mount: read-only, nothing
# of the images is run).
#   bash tools/facts.sh     in the lab, as root  ->  logs/facts.txt
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
for c in skopeo podman jq sha256sum openssl; do command -v "$c" >/dev/null || { echo "missing $c" >&2; exit 1; }; done
OUT="$LOGS/facts.txt"
FMT='Id {{.Id}}
Digest {{.Digest}}
RepoTags {{.RepoTags}}
RepoDigests {{.RepoDigests}}
Created {{.Created}}
Size {{.Size}}
Layers {{len .RootFS.Layers}}
label org.opencontainers.image.version {{index .Labels "org.opencontainers.image.version"}}
label ostree.linux {{index .Labels "ostree.linux"}}
label org.opencontainers.image.created {{index .Labels "org.opencontainers.image.created"}}
label org.opencontainers.image.revision {{index .Labels "org.opencontainers.image.revision"}}'
ORDER=(old-desktop new-desktop old-nvidia new-nvidia)
WANT=(etc/containers/policy.json etc/pki/akmods/certs/akmods-ublue.der usr/share/ublue-os/image-info.json)

main() {
echo "# tools/facts.sh, $(date -u +%Y-%m-%dT%H:%M:%SZ), lab $(uname -n), $(skopeo --version), podman $(podman version --format '{{.Client.Version}}')"
local ref n

section "1. the registry: manifest and config as ghcr.io serves them now"
for ref in "${ALL[@]}"; do
  n=$(name "$ref"); echo; echo "--- $n  $ref"
  show skopeo inspect --raw "docker://$ref"
  skopeo inspect --raw "docker://$ref" >"$W/manifest-$n.json"
  local m; m=$(sha256sum <"$W/manifest-$n.json" | cut -d' ' -f1)
  if [[ "sha256:$m" == "${ref#*@}" ]]; then echo "+++ ok: sha256 of the manifest is the pinned digest"; else echo "+++ FAILED: sha256 of the manifest is $m"; fi
  jq -c '{mediaType, config: .config.digest, layers: (.layers | length), layer_bytes: ([.layers[].size] | add)}' "$W/manifest-$n.json"
  show skopeo inspect --no-tags "docker://$ref"
  skopeo inspect --no-tags "docker://$ref" | jq '{Name, Digest, Created, Architecture, Os, Labels}'
done

section "2. the lab's storage (podman image inspect)"
for ref in "${ALL[@]}"; do
  n=$(name "$ref"); echo; echo "--- $n  $ref"
  show podman image inspect "$ref" --format "$FMT"
  podman image inspect "$ref" --format "$FMT"
  local id dg tags cfg created
  id=$(podman image inspect "$ref" --format '{{.Id}}'); dg=$(podman image inspect "$ref" --format '{{.Digest}}')
  tags=$(podman image inspect "$ref" --format '{{len .RepoTags}}'); cfg=$(jq -r .config.digest "$W/manifest-$n.json")
  if [[ "$dg" == "${ref#*@}" ]]; then echo "+++ ok: the stored manifest digest is the pinned digest"; else echo "+++ FAILED: the stored digest $dg is not the pinned one"; fi
  if [[ "sha256:$id" == "$cfg" ]]; then echo "+++ ok: the image id is the config digest of the manifest"; else echo "+++ FAILED: image id $id, config $cfg"; fi
  if [[ "$tags" == 0 ]]; then echo "+++ ok: no tag (lab/image-build.sh needs the base to have no name but its digest)"; else echo "+++ FAILED: the base has $tags tags"; fi
  created=$(podman image inspect "$ref" --format '{{index .Labels "org.opencontainers.image.created"}}')
  if [[ -n "$created" ]]; then
    echo "SOURCE_DATE_EPOCH as lab/image-build.sh computes it: date -u -d \"$created\" +%s = $(date -u -d "$created" +%s) = $(date -u -d "@$(date -u -d "$created" +%s)" +%Y-%m-%dT%H:%M:%SZ)"
  else echo "+++ FAILED: no label org.opencontainers.image.created (lab/image-build.sh would use today's date)"; fi
done

section "3. files in the images (podman image mount: read-only; nothing in the images is run)"
for ref in "${ALL[@]}"; do
  n=$(name "$ref"); echo; echo "--- $n  $ref"
  rm -rf "$W/files/$n" "$W/files/$n.modules"; mkdir -p "$W/files/$n"
  show podman image mount "$ref"; M=$(podman image mount "$ref"); echo "$M"
  local rc=0 p
  { run ls -la "$M/etc/pki/containers" "$M/etc/containers/registries.d" "$M/etc/pki/akmods/certs" "$M/usr/lib/modules" &&
    echo "symbolic links among them (none expected): $(find "$M/etc/pki/containers" "$M/etc/containers/registries.d" "$M/etc/containers/policy.json" "$M/etc/pki/akmods/certs" -type l | wc -l)" &&
    (cd "$M" && cp -P --parents -t "$W/files/$n" etc/pki/containers/* etc/containers/registries.d/*) &&
    for p in "${WANT[@]}"; do if [[ -e "$M/$p" ]]; then (cd "$M" && cp -P --parents -t "$W/files/$n" "$p"); else echo "absent in $n: /$p"; fi; done &&
    ls "$M/usr/lib/modules" >"$W/files/$n.modules"; } || rc=$?
  run podman image unmount "$ref"
  (( rc == 0 )) || { echo "copying from $n failed ($rc)"; exit 1; }
  echo "copied into $W/files/$n: /etc/pki/containers/*, /etc/containers/registries.d/*, ${WANT[*]/#//}"
  (cd "$W/files/$n" && run sha256sum $(find . -type f | sort))
  echo "kernel folders in /usr/lib/modules: $(tr '\n' ' ' <"$W/files/$n.modules")"
  echo "policy.json default: $(jq -c '.default' "$W/files/$n/etc/containers/policy.json"), docker scopes: $(jq -c '.transports.docker | keys' "$W/files/$n/etc/containers/policy.json")"
  echo "policy.json rule for ghcr.io/ublue-os: $(jq -c '.transports.docker["ghcr.io/ublue-os"]' "$W/files/$n/etc/containers/policy.json")"
  [[ -f "$W/files/$n/usr/share/ublue-os/image-info.json" ]] && echo "/usr/share/ublue-os/image-info.json: $(jq -c . "$W/files/$n/usr/share/ublue-os/image-info.json")"
  run openssl x509 -inform DER -in "$W/files/$n/etc/pki/akmods/certs/akmods-ublue.der" -noout -subject -serial -enddate -fingerprint -sha256
done

section "4. the same files? (sha256, first 16 hex digits; 'absent' = the image has no such file)"
local files f v
files=$(cd "$W/files" && find . -type f -path './*/*' | cut -d/ -f3- | sort -u)
printf '%-44s %-17s %-17s %-17s %-17s\n' file "${ORDER[@]}"
for f in $files; do
  local row=()
  for v in "${ORDER[@]}"; do if [[ -f "$W/files/$v/$f" ]]; then row+=("$(sha256sum <"$W/files/$v/$f" | cut -c1-16)"); else row+=(absent); fi; done
  printf '%-44s %-17s %-17s %-17s %-17s\n' "$f" "${row[@]}"
done
echo
echo "each image's two Universal Blue keys, byte for byte, against the copies that verify.sh checked the signatures with ($W/old-keys, from the old desktop base; cmp prints nothing when equal):"
for v in "${ORDER[@]}"; do for f in ublue-os.pub ublue-os-backup.pub; do run cmp "$W/old-keys/$f" "$W/files/$v/etc/pki/containers/$f"; done; done
echo
echo "the kernel and module key of each image (/etc/pki/akmods/certs/akmods-ublue.der) against TGOS's pinned copy:"
run openssl x509 -in "$REPO/data/wellknown-keys/universal-blue-ksign-20240711.pem" -noout -subject -fingerprint -sha256
for v in "${ORDER[@]}"; do echo "$v: $(openssl x509 -inform DER -in "$W/files/$v/etc/pki/akmods/certs/akmods-ublue.der" -noout -fingerprint -sha256)"; done
}

main >"$OUT" 2>&1
grep -E '^\+\+\+|^etc/|^usr/' "$OUT" || true
