#!/usr/bin/env bash
# TGOS 0.1.8 base move, plan step "fetch and authenticate the new bases" (VIRTUAL lab; changes nothing in the project):
# pull the two new Bazzite bases by digest into the lab's podman storage, and check Universal Blue's signature of the two new AND the two old bases
# with the keys that the OLD desktop base ships in /etc/pki/containers, under Bazzite's own rule for ghcr.io/ublue-os.
#
#   bash tools/verify.sh [--dry-run]     in the lab, as root  ->  logs/verify.txt   (--dry-run: the old bases only, into $W/dry-run.txt)
#
# One check = `skopeo copy --policy P --registries.d D docker://REF containers-storage:REF`. skopeo evaluates the policy before it copies anything, so a
# refused image never reaches the storage, and the first accepted check of a new base IS its pull: no unchecked byte of it enters the storage. For an
# image that is already stored, an accepted check reuses every layer (it downloads only the signature and the config).
#   --remove-signatures  the storage keeps no signature, as after a plain `podman pull` in this lab (its registries.d fetches none for ghcr.io)
#   --preserve-digests   fail rather than store a changed manifest
# Kept from skopeo --debug: the lines of the policy decision (policy section, signature lookup, "Requirement 0: allowed/denied", "Overall") and of the
# commit, then the error, the exit status and the number of blobs downloaded.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
for c in skopeo podman jq sha256sum; do command -v "$c" >/dev/null || { echo "missing $c" >&2; exit 1; }; done
DRY=0; [[ "${1:-}" == --dry-run ]] && DRY=1
if (( DRY )); then OUT="$W/dry-run.txt"; IMAGES=("$OLD_DESKTOP" "$OLD_NVIDIA"); else OUT="$LOGS/verify.txt"; IMAGES=("${ALL[@]}"); fi
[[ $DRY == 1 || ! -e "$OUT" ]] || { echo "$OUT exists: the first run is the evidence (move it away to run again)" >&2; exit 1; }
KEEP='Using registries.d directory|Reading registries signature storage|Sigstore attachments: using|IsRunningImageAllowed|policy section|Reading /var/lib/containers/sigstore|Looking for sigstore attachments|sigstore attachment|Requirement [0-9]|Overall:|^Error|level=(error|fatal)|setting image creation date|added name'
MATCH='{"type":"matchRepository"}'
OKS=0; BAD=0; LAST=""

mkpolicy() {  # mkpolicy FILE KEYS(json list) IDENTITY(json): default reject, one sigstoreSigned rule for ghcr.io/ublue-os
  jq -n --argjson keys "$2" --argjson ident "$3" \
    '{default: [{type: "reject"}], transports: {docker: {"ghcr.io/ublue-os": [{type: "sigstoreSigned", keyPaths: $keys, signedIdentity: $ident}]}}}' >"$1"
  echo "$(basename "$1"): $(jq -c . "$1")"
}

stored() { if podman image exists "$1"; then echo "in the lab's storage: yes"; else echo "in the lab's storage: no"; fi; }

check() {  # check WHAT EXPECT POLICY REGISTRIES.D REF [DEST]    EXPECT: accepted | refused | either
  local what=$1 expect=$2 pol=$3 rd=$4 ref=$5 dest=${6:-containers-storage:$5} rc=0 t0=$SECONDS got
  echo; echo "--- [$(name "$ref")] $what (expected: $expect)"
  show skopeo --debug --policy "$pol" --registries.d "$rd" copy --quiet --preserve-digests --remove-signatures "docker://$ref" "$dest"
  skopeo --debug --policy "$pol" --registries.d "$rd" copy --quiet --preserve-digests --remove-signatures "docker://$ref" "$dest" >"$W/check.log" 2>&1 || rc=$?
  grep -E "$KEEP" "$W/check.log" | sed -E 's#^[0-9/]+ [0-9:]+ (DEBUG )?##; s#^#    #' | cut -c1-400 || true
  echo "    blobs downloaded: $(grep -c 'Downloading /v2/' "$W/check.log" || true); layers checked for reuse: $(grep -c 'Checking if we can reuse blob' "$W/check.log" || true)"
  if (( rc == 0 )); then got=accepted; else got=refused; fi
  echo "    exit status $rc after $((SECONDS - t0)) s: $got"
  LAST=$got
  if [[ $expect == either ]]; then echo "+++ result: $(name "$ref") $what: $got"
  elif [[ $got == "$expect" ]]; then echo "+++ ok: $(name "$ref") $what: $got"; OKS=$((OKS + 1))
  else echo "+++ FAILED: $(name "$ref") $what: $got, expected $expect"; BAD=$((BAD + 1)); fi
}

main() {
echo "# tools/verify.sh$( ((DRY)) && echo ' --dry-run'), $(date -u +%Y-%m-%dT%H:%M:%SZ), lab $(uname -n), $(skopeo --version), podman $(podman version --format '{{.Client.Version}}')"

section "0. the lab before the checks"
run df -h /var/lib/containers
for ref in "${IMAGES[@]}"; do echo "$(name "$ref") $ref: $(stored "$ref")"; done
echo "skopeo also reads signatures from this local folder (its built-in default, the line 'Reading /var/lib/containers/sigstore/...' below); it holds no file:"
run find /var/lib/containers/sigstore
echo "no mirror or rewrite for ghcr.io in the lab's registries configuration:"
run grep -rn ghcr /etc/containers/registries.conf.d /usr/share/containers/registries.conf /usr/share/containers/registries.conf.d
echo "what 0.1.7 is built on:"
run grep -n BASE "$REPO/lab/bases.sh"
for t in localhost/tgos:0.1.7 localhost/tgos-nvidia:0.1.7; do echo "$t label io.tgos.base.image = $(podman image inspect "$t" --format '{{index .Labels "io.tgos.base.image"}}' 2>&1)"; done

section "1. the keys, the rule and the registries.d of the OLD desktop base $OLD_DESKTOP"
rm -rf "$W/old-keys" "$W/rd-ublue" "$W/rd-none" "$W"/p-*.json "$W"/test-key.* "$W/old-policy.json"
mkdir -p "$W/old-keys" "$W/rd-ublue" "$W/rd-none"
show podman image mount "$OLD_DESKTOP"; M=$(podman image mount "$OLD_DESKTOP"); echo "$M"
local rc=0
{ run ls -la "$M/etc/pki/containers" "$M/etc/containers/registries.d" "$M/etc/containers/policy.json" &&
  cp -a "$M/etc/pki/containers/." "$W/old-keys/" && cp "$M/etc/containers/registries.d/ublue-os.yaml" "$W/rd-ublue/" &&
  cp "$M/etc/containers/policy.json" "$W/old-policy.json"; } || rc=$?
run podman image unmount "$OLD_DESKTOP"
(( rc == 0 )) || { echo "copying from the old base failed ($rc)"; exit 1; }
echo "copied: $M/etc/pki/containers/* -> $W/old-keys/, $M/etc/containers/registries.d/ublue-os.yaml -> $W/rd-ublue/, $M/etc/containers/policy.json -> $W/old-policy.json"
(cd "$W/old-keys" && run sha256sum -- *)
run sha256sum "$W/old-policy.json" "$W/rd-ublue/ublue-os.yaml"
for f in "$W/old-keys/"* "$W/rd-ublue/ublue-os.yaml"; do echo "--- $f"; cat "$f"; echo; done
echo "--- the old base's policy.json: default, docker scopes, and its rule for ghcr.io/ublue-os"
jq -c '.default' "$W/old-policy.json"; jq -c '.transports.docker | keys' "$W/old-policy.json"; jq -c '.transports.docker["ghcr.io/ublue-os"]' "$W/old-policy.json"

section "2. the policies of the checks"
head -c 32 /dev/urandom | base64 >"$W/test-key.pass"
run skopeo generate-sigstore-key --output-prefix "$W/test-key" --passphrase-file "$W/test-key.pass"
rm -f "$W/test-key.private" "$W/test-key.pass"
echo "(a key pair made for this test; its private half and passphrase were deleted at once, so it never signed anything)"
mkpolicy "$W/p-old-keys.json" "[\"$K1\",\"$K2\"]" "$MATCH"
mkpolicy "$W/p-main-key.json" "[\"$K1\"]" "$MATCH"
mkpolicy "$W/p-backup-key.json" "[\"$K2\"]" "$MATCH"
mkpolicy "$W/p-test-key.json" "[\"$W/test-key.pub\"]" "$MATCH"
for repo in ghcr.io/ublue-os/bazzite ghcr.io/ublue-os/bazzite-nvidia-open; do
  mkpolicy "$W/p-only-${repo##*/}.json" "[\"$K1\",\"$K2\"]" "{\"type\":\"exactRepository\",\"dockerRepository\":\"$repo\"}"
done
sed "s#/etc/pki/containers/#$W/old-keys/#g" "$W/old-policy.json" >"$W/p-bazzite-own.json"
echo "p-bazzite-own.json = the old base's own policy.json with its key folder moved to the copy:"
run diff "$W/old-policy.json" "$W/p-bazzite-own.json"
echo "registries.d folders: rd-ublue = the old base's ublue-os.yaml (fetch sigstore attachments for ghcr.io/ublue-os); rd-none = empty (no attachments are fetched)"
run ls -la "$W/rd-ublue" "$W/rd-none"

section "3. the checks"
local ref n own other main backup used0
for ref in "${IMAGES[@]}"; do
  n=$(name "$ref"); own=$(own_repo "$ref"); other=$(other_repo "$ref")
  echo; echo "########## $n  $ref"
  echo "before: $(stored "$ref")"
  check "a key made for this test" refused "$W/p-test-key.json" "$W/rd-ublue" "$ref"
  echo "after the refusal: $(stored "$ref")"
  used0=$(df -B1 --output=used /var/lib/containers | tail -1)
  check "the old base's two keys, Bazzite's rule (matchRepository)" accepted "$W/p-old-keys.json" "$W/rd-ublue" "$ref"
  echo "after: $(stored "$ref"); the lab disk use grew by $(( ($(df -B1 --output=used /var/lib/containers | tail -1) - used0) / 1000000 )) MB"
  run podman image inspect "$ref" --format 'Id={{.Id}} Digest={{.Digest}} RepoTags={{.RepoTags}} RepoDigests={{.RepoDigests}}'
  check "the old base's own policy.json (key folder moved)" accepted "$W/p-bazzite-own.json" "$W/rd-ublue" "$ref"
  check "only ublue-os.pub" either "$W/p-main-key.json" "$W/rd-ublue" "$ref"; main=$LAST
  check "only ublue-os-backup.pub" either "$W/p-backup-key.json" "$W/rd-ublue" "$ref"; backup=$LAST
  echo "+++ signed with: ublue-os.pub: $main, ublue-os-backup.pub: $backup"
  check "the two keys, only for the identity $own (exactRepository)" accepted "$W/p-only-${own##*/}.json" "$W/rd-ublue" "$ref"
  check "the two keys, only for the identity $other (exactRepository)" refused "$W/p-only-${other##*/}.json" "$W/rd-ublue" "$ref"
  check "the two keys, no signature lookup (registries.d without ublue-os.yaml)" refused "$W/p-old-keys.json" "$W/rd-none" "$ref"
done

if (( ! DRY )); then
  section "4. an image of ghcr.io/ublue-os that nobody signed: the signature object of the new desktop base"
  local hex=${NEW_DESKTOP#*@sha256:}
  rm -rf "$W/unsigned-object"
  check "an unsigned image of the namespace (to a folder, not to the storage)" refused "$W/p-old-keys.json" "$W/rd-ublue" "${NEW_DESKTOP%@*}:sha256-$hex.sig" "dir:$W/unsigned-object"
fi

section "5. the lab after the checks"
run df -h /var/lib/containers
for ref in "${IMAGES[@]}"; do echo "$(name "$ref") $ref: $(stored "$ref")"; done
echo; echo "RESULT: $OKS checks as expected, $BAD not as expected"
}

main >"$OUT" 2>&1
grep -E '^\+\+\+ (FAILED|signed)|^RESULT' "$OUT" || true
