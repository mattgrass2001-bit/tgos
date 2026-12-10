#!/usr/bin/env bash
# TGOS 0.1.8 base move: a second look at Universal Blue's signatures of the four bases, without containers/image (VIRTUAL lab; changes nothing in the
# project). Download each signature object (ghcr.io/ublue-os/NAME:sha256-DIGEST.sig, cosign's format), show the signed statement, verify the ECDSA
# signature with openssl against the keys that tools/verify.sh copied from the old desktop base, and decode the Rekor entry that cosign attached.
# Needs tools/verify.sh first ($W/old-keys, $W/test-key.pub).
#   bash tools/payload.sh     in the lab, as root  ->  logs/payload.txt
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"
for c in skopeo jq sha256sum openssl base64; do command -v "$c" >/dev/null || { echo "missing $c" >&2; exit 1; }; done
[[ -f "$K1" && -f "$K2" && -f "$W/test-key.pub" ]] || { echo "run tools/verify.sh first" >&2; exit 1; }
OUT="$LOGS/payload.txt"
der256() { openssl pkey -pubin -in "$1" -outform DER 2>/dev/null | sha256sum | cut -d' ' -f1; }   # sha256 of a public key in DER form
ann() { jq -r ".layers[$2].annotations[\"$3\"] // empty" "$1"; }                                 # ann MANIFEST LAYER NAME

main() {
echo "# tools/payload.sh, $(date -u +%Y-%m-%dT%H:%M:%SZ), lab $(uname -n), $(openssl version)"
section "0. the keys"
local k
for k in "$K1" "$K2" "$W/test-key.pub"; do echo "$k: sha256(DER) $(der256 "$k"), $(openssl pkey -pubin -in "$k" -noout -text 2>/dev/null | head -1)"; done
echo "the lab's only Rekor key: $REKOR_KEY from $(rpm -qf "$REKOR_KEY"), $(openssl pkey -pubin -in "$REKOR_KEY" -noout -text 2>/dev/null | head -1),"
echo "  sha256(DER) = the ID of its Rekor log: $(der256 "$REKOR_KEY")"

local ref n repo dig hex d nl i ldig p b body sig
for ref in "${ALL[@]}"; do
  n=$(name "$ref"); repo=${ref%@*}; dig=${ref#*@}; hex=${dig#sha256:}; d="$W/sig/$n"
  section "$n  $ref"
  rm -rf "$d"; mkdir -p "$d"
  show skopeo inspect --raw "docker://$repo:sha256-$hex.sig"
  skopeo inspect --raw "docker://$repo:sha256-$hex.sig" >"$d/manifest.json"
  echo "the signature object: sha256 $(sha256sum <"$d/manifest.json" | cut -d' ' -f1)"
  jq -c '{config: .config.digest, layers: [.layers[] | {mediaType, digest, size, annotations: (.annotations | keys)}]}' "$d/manifest.json"
  echo "(download only: the lab's own policy accepts anything here, the checks are the lines below)"
  run skopeo copy --quiet "docker://$repo:sha256-$hex.sig" "dir:$d/blobs"
  nl=$(jq '.layers | length' "$d/manifest.json")
  for ((i = 0; i < nl; i++)); do
    ldig=$(jq -r ".layers[$i].digest" "$d/manifest.json"); p=$(ls "$d/blobs/${ldig#sha256:}"* | head -1)
    echo; echo "signature $((i + 1)) of $nl: payload blob $ldig"
    echo "sha256 of the payload file: $(sha256sum <"$p" | cut -d' ' -f1)"
    echo "the signed statement, as stored:"; cat "$p"; echo
    if [[ "$(jq -r '.critical.image["docker-manifest-digest"]' "$p")" == "$dig" ]]; then echo "+++ ok: it names the pinned digest"; else echo "+++ FAILED: it names another digest"; fi
    if [[ "$(jq -r '.critical.identity["docker-reference"]' "$p")" == "$repo" ]]; then echo "+++ ok: it names the repository $repo"; else echo "+++ FAILED: it names another repository"; fi
    sig=$(ann "$d/manifest.json" "$i" dev.cosignproject.cosign/signature)
    base64 -d <<<"$sig" >"$d/sig-$i.der"
    echo "the signature (annotation dev.cosignproject.cosign/signature): $sig"
    for k in "$K1" "$K2" "$W/test-key.pub"; do
      local out rc=0
      show openssl dgst -sha256 -verify "$k" -signature "$d/sig-$i.der" "$p"
      out=$(openssl dgst -sha256 -verify "$k" -signature "$d/sig-$i.der" "$p" 2>"$d/openssl.err") || rc=$?
      echo "$out (exit status $rc)"
      if [[ -s "$d/openssl.err" ]]; then sed 's/^/    stderr: /' "$d/openssl.err" | cut -c1-220; fi
    done
    b=$(ann "$d/manifest.json" "$i" dev.sigstore.cosign/bundle)
    if [[ -z "$b" ]]; then echo "no Rekor entry attached"; continue; fi
    body=$(jq -r .Payload.body <<<"$b" | base64 -d)
    jq -r .spec.signature.publicKey.content <<<"$body" | base64 -d >"$d/rekor-entry-key-$i.pem"
    echo "Rekor entry attached by cosign (annotation dev.sigstore.cosign/bundle): log ID $(jq -r .Payload.logID <<<"$b"), log index $(jq -r .Payload.logIndex <<<"$b"),"
    echo "  integrated $(date -u -d "@$(jq -r .Payload.integratedTime <<<"$b")" +%Y-%m-%dT%H:%M:%SZ) (integratedTime $(jq -r .Payload.integratedTime <<<"$b"))"
    echo "  body: $(jq -r '"\(.kind) \(.apiVersion), hash \(.spec.data.hash.algorithm):\(.spec.data.hash.value)"' <<<"$body")"
    if [[ "$(jq -r .spec.data.hash.value <<<"$body")" == "${ldig#sha256:}" ]]; then echo "+++ ok: the entry's hash is the payload's sha256"; else echo "+++ FAILED: the entry's hash is not the payload's"; fi
    if [[ "$(jq -r .spec.signature.content <<<"$body")" == "$sig" ]]; then echo "+++ ok: the entry holds the same signature"; else echo "+++ FAILED: the entry holds another signature"; fi
    echo "  the entry's public key: sha256(DER) $(der256 "$d/rekor-entry-key-$i.pem") (ublue-os.pub: $(der256 "$K1"), ublue-os-backup.pub: $(der256 "$K2"))"
    if [[ "$(jq -r .Payload.logID <<<"$b")" == "$(der256 "$REKOR_KEY")" ]]; then echo "  the lab's Rekor key is the key of this log"
    else echo "  the lab's Rekor key is the key of another log, so Rekor's own signature over the entry (SignedEntryTimestamp) is not checked here"; fi
  done
done
}

main >"$OUT" 2>&1
grep -E '^\+\+\+ FAILED|^Verified OK|^Verification failure|^signature [0-9]|^Error' "$OUT" | sort | uniq -c || true
