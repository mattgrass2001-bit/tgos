#!/bin/bash
# Check 1: Universal Blue's signature over the new bases, done again with my own key copy, policy and commands.
# Two independent ways: (a) containers/image (skopeo) with a policy that trusts only the OLD desktop base's ublue-os.pub
# - the same rule bootc/podman apply; (b) openssl over the cosign payload fetched from ghcr.io by hand.
# Network: ghcr.io only (manifests, the .sig objects; the bases are stored, so (a) reuses every layer).
source "$(dirname "$0")/common.sh"
S="$W/sig"; rm -rf "$S"; mkdir -p "$S"
legend
echo
echo "=== 1. the trust anchor: ublue-os.pub from the OLD desktop base (pinned in lab/bases.sh, base of 0.1.2..0.1.7)"
show grep -n DESKTOP_BASE= "$REPO/lab/bases.sh"; grep -n 'DESKTOP_BASE=' "$REPO/lab/bases.sh"
M=$(podman image mount "$OLD_DESKTOP")
cp "$M/etc/pki/containers/ublue-os.pub" "$S/anchor.pub"
cp "$M/etc/pki/containers/ublue-os-backup.pub" "$S/anchor-backup.pub"
podman image unmount "$OLD_DESKTOP" >/dev/null
( cd "$S" && sha256sum anchor.pub anchor-backup.pub )
openssl pkey -pubin -in "$S/anchor.pub" -noout -text 2>&1 | head -2
echo "sha256 of the key in DER form (Rekor's key id form):"
openssl pkey -pubin -in "$S/anchor.pub" -outform DER | sha256sum
echo
echo "=== 2. a key made here for the negative check (private half deleted at once)"
skopeo generate-sigstore-key --output-prefix "$S/negkey" --passphrase-file <(echo x) >/dev/null 2>&1
rm -f "$S/negkey.private"; ls "$S" | sed 's/^/  /'
cat > "$S/rd.yaml" <<'EOF'
docker:
  ghcr.io/ublue-os:
    use-sigstore-attachments: true
EOF
mkdir -p "$S/rd"; mv "$S/rd.yaml" "$S/rd/ublue.yaml"
mkpol() {  # mkpol FILE KEY IDENTITY_JSON
  jq -n --arg k "$2" --argjson id "$3" '{default:[{type:"reject"}],transports:{docker:{"ghcr.io/ublue-os":[{type:"sigstoreSigned",keyPath:$k,signedIdentity:$id}]}}}' > "$1"
}
vf() {  # openssl's last output line and its exit status (a failed check prints provider noise first)
  local out rc=0; out=$(openssl dgst -sha256 -verify "$1" -signature "$2" "$3" 2>&1) || rc=$?
  echo "$(printf '%s\n' "$out" | tail -1) (exit status $rc)"
}
mkpol "$S/p-anchor.json" "$S/anchor.pub" '{"type":"matchRepository"}'
mkpol "$S/p-neg.json" "$S/negkey.pub" '{"type":"matchRepository"}'
echo "policy p-anchor.json:"; jq -c . "$S/p-anchor.json"
echo
for n in new-desktop new-nvidia old-desktop old-nvidia; do
  ref=${REF[$n]}; repo=${ref%@*}; dig=${ref#*@sha256:}
  echo "=================== $n  $ref"
  echo "--- 3a. the manifest ghcr.io serves now, and the stored image"
  skopeo inspect --raw "docker://$ref" > "$S/$n.manifest.json"
  got=$(sha256sum < "$S/$n.manifest.json" | cut -d' ' -f1)
  echo "sha256(manifest from ghcr.io) = $got"; [ "$got" = "$dig" ] && echo "+++ ok: equals the pinned digest" || echo "!!! DIFFERENT from the pin"
  cfg=$(jq -r .config.digest "$S/$n.manifest.json"); nl=$(jq '.layers|length' "$S/$n.manifest.json")
  echo "manifest: config $cfg, $nl layers"
  podman image inspect "$ref" --format 'stored: Id={{.Id}} Digest={{.Digest}} RepoTags={{.RepoTags}} version={{index .Labels "org.opencontainers.image.version"}} ostree.linux={{index .Labels "ostree.linux"}} created-label={{index .Labels "org.opencontainers.image.created"}} revision={{index .Labels "org.opencontainers.image.revision"}}'
  sid=$(podman image inspect "$ref" --format '{{.Id}}')
  [ "sha256:$sid" = "$cfg" ] && echo "+++ ok: stored image id = config digest of the served manifest" || echo "!!! stored id differs from the manifest's config"
  echo "--- 3b. the signature object (cosign attachment), fetched by hand"
  skopeo inspect --raw "docker://$repo:sha256-$dig.sig" > "$S/$n.sig.json"
  jq -c '{mediaType, layers: [.layers[] | {mediaType, digest, size}]}' "$S/$n.sig.json"
  nsig=$(jq '.layers|length' "$S/$n.sig.json"); echo "signature layers: $nsig"
  rm -rf "$S/$n.sigobj"; skopeo copy --quiet "docker://$repo:sha256-$dig.sig" "dir:$S/$n.sigobj"
  i=0
  while [ $i -lt "$nsig" ]; do
    ld=$(jq -r ".layers[$i].digest" "$S/$n.sig.json"); lh=${ld#sha256:}
    cp "$S/$n.sigobj/$lh" "$S/$n.payload.$i"
    ph=$(sha256sum < "$S/$n.payload.$i" | cut -d' ' -f1)
    [ "$ph" = "$lh" ] && echo "+++ ok: payload $i hashes to its layer digest $lh" || echo "!!! payload $i hash $ph != $lh"
    echo "payload $i: $(cat "$S/$n.payload.$i")"
    jq -r ".layers[$i].annotations[\"dev.cosignproject.cosign/signature\"]" "$S/$n.sig.json" | base64 -d > "$S/$n.sig.$i.der"
    echo "signature $i: $(stat -c %s "$S/$n.sig.$i.der") bytes DER"
    printf '  openssl, anchor ublue-os.pub:        '; vf "$S/anchor.pub" "$S/$n.sig.$i.der" "$S/$n.payload.$i"
    printf '  openssl, anchor ublue-os-backup.pub: '; vf "$S/anchor-backup.pub" "$S/$n.sig.$i.der" "$S/$n.payload.$i"
    printf '  openssl, key made here:              '; vf "$S/negkey.pub" "$S/$n.sig.$i.der" "$S/$n.payload.$i"
    pref=$(jq -r '.critical.identity["docker-reference"]' "$S/$n.payload.$i"); pdig=$(jq -r '.critical.image["docker-manifest-digest"]' "$S/$n.payload.$i"); ptyp=$(jq -r '.critical.type' "$S/$n.payload.$i")
    [ "$pref" = "$repo" ] && echo "+++ ok: payload names the repository $pref" || echo "!!! payload names $pref, not $repo"
    [ "$pdig" = "sha256:$dig" ] && echo "+++ ok: payload names exactly the pinned digest" || echo "!!! payload digest $pdig"
    echo "payload type: $ptyp"
    i=$((i+1))
  done
  echo "--- 3c. containers/image (skopeo $(skopeo --version | cut -d' ' -f3)) with my policy; the image is stored, so layers are reused"
  for pol in p-neg p-anchor; do
    show skopeo --debug --policy "$S/$pol.json" --registries.d "$S/rd" copy --quiet --preserve-digests --remove-signatures "docker://$ref" "containers-storage:$ref"
    t0=$(date +%s); rc=0
    skopeo --debug --policy "$S/$pol.json" --registries.d "$S/rd" copy --quiet --preserve-digests --remove-signatures "docker://$ref" "containers-storage:$ref" > "$S/$n.$pol.log" 2>&1 || rc=$?
    { grep -E 'Requirement 0|Overall|Source image rejected|signature verification|Found a sigstore|Fetching sigstore' "$S/$n.$pol.log" || true; } | sed -E 's/^time="[^"]*" level=[a-z]+ msg="//; s/"$//; s/^/    /'
    echo "    exit status $rc after $(( $(date +%s) - t0 )) s; blob GETs: $(grep -cE 'GET https://ghcr.io/v2/.*/blobs/' "$S/$n.$pol.log" || true)"
  done
  podman image inspect "$ref" --format 'after: Id={{.Id}} RepoTags={{.RepoTags}}'
  echo
done
echo "=== the keys in each base's /etc/pki/containers (are they still the anchor?)"
mount_all; trap umount_all EXIT
for n in "${NAMES[@]}"; do
  for f in ublue-os.pub ublue-os-backup.pub; do
    printf '%-12s %-20s %s ' "$n" "$f" "$(sha256sum < "${MNT[$n]}/etc/pki/containers/$f" | cut -c1-16)"
    cmp -s "${MNT[$n]}/etc/pki/containers/$f" "$S/anchor${f#ublue-os}" && echo "cmp anchor: same" || echo "cmp anchor: DIFFERENT"
  done
  printf '%-12s policy.json rule for ghcr.io/ublue-os: ' "$n"; jq -c '.transports.docker["ghcr.io/ublue-os"]' "${MNT[$n]}/etc/containers/policy.json"
done
echo "=== done $(date -u +%H:%M:%SZ)"
