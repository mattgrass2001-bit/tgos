# Shared by the two scripts that run in the tool container with the registry. Nothing from the images is executed. Environment: OWNER, REGISTRY, TOKEN.
set -euo pipefail
umask 077
AUTH=/keys/auth.json
printf %s "$TOKEN" | skopeo login --authfile "$AUTH" -u "$OWNER" --password-stdin "$REGISTRY" >/dev/null
unset TOKEN
printf 'docker:\n  %s/%s:\n    use-sigstore-attachments: true\n' "$REGISTRY" "$OWNER" >/etc/containers/registries.d/tgos.yaml
is_digest() { [[ "$1" =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "not a digest: '$1'" >&2; return 1; }; }
accepts() {  # accepts KEYS NAME:TAG: load the image as a PC does that has these public keys (a JSON list) and the rule of TGOS. It fails if the signature is missing or another one
  printf '{"default":[{"type":"reject"}],"transports":{"docker":{"%s/%s":[{"type":"sigstoreSigned","keyDatas":%s,"signedIdentity":{"type":"matchRepository"}}]}}}' "$REGISTRY" "$OWNER" "$1" >/keys/policy.json
  # --remove-signatures: the rule is checked on the image that is read. The copy in the folder needs no signature, and skopeo cannot write one there: without the flag
  # it stops with "Pushing signatures for OCI images is not supported" after the check has passed (the first real run, 2026-12-09; lab/github-scripts-test.sh).
  skopeo --policy /keys/policy.json copy --authfile "$AUTH" --preserve-digests --remove-signatures --quiet "docker://$REGISTRY/$OWNER/$2" "oci:/oci/check:${2//:/-}"
}
