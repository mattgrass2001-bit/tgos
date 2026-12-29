# Shared by the two scripts that run in the tool container with the registry. Nothing from the images is executed. Environment: OWNER, REGISTRY, TOKEN.
set -euo pipefail
umask 077
AUTH=/keys/auth.json
printf %s "$TOKEN" | skopeo login --authfile "$AUTH" -u "$OWNER" --password-stdin "$REGISTRY" >/dev/null
unset TOKEN
printf 'docker:\n  %s/%s:\n    use-sigstore-attachments: true\n' "$REGISTRY" "$OWNER" >/etc/containers/registries.d/tgos.yaml
is_digest() { [[ "$1" =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "not a digest: '$1'" >&2; return 1; }; }
# what skopeo says when it refuses an image for its signatures. "Source image rejected" alone is not enough: skopeo 1.25.1 says "Source image rejected: reading manifest ...: 503 Service Unavailable", too,
# when the registry does not give it the signatures.
AGAIN='Start this job again ("Re-run failed jobs")'
REFUSAL='Source image rejected: [A-Za-z ]*[Ss]ignature'
# accepts KEYS NAME:TAG [quietly]: load the image as a PC does that has these public keys (a JSON list) and the rule of TGOS. It fails if the signature is missing or another one, and gives skopeo's reason,
# unless it was asked "quietly". After any other error nobody knows whether such a PC takes the image, and no key is to blame. So the whole job ends here then, wherever this was asked.
accepts() {
  local said
  [[ "$1" != "[]" ]] || { echo "release/tested-images.json of this commit does not have the keys of such a PC" >&2; return 1; }
  printf '{"default":[{"type":"reject"}],"transports":{"docker":{"%s/%s":[{"type":"sigstoreSigned","keyDatas":%s,"signedIdentity":{"type":"matchRepository"}}]}}}' "$REGISTRY" "$OWNER" "$1" >/keys/policy.json
  # --remove-signatures: the rule is checked on the image that is read. The copy in the folder needs no signature, and skopeo cannot write one there: without the flag
  # it stops with "Pushing signatures for OCI images is not supported" after the check has passed (the first real run, 2026-12-09; lab/github-scripts-test.sh).
  said=$(skopeo --policy /keys/policy.json copy --authfile "$AUTH" --preserve-digests --retry-times 3 --remove-signatures --quiet "docker://$REGISTRY/$OWNER/$2" "oci:/oci/check:${2//:/-}" 2>&1 >/dev/null) && return 0
  said="${said:-status $?}"
  # the last line counts: the ones before it are the tries that skopeo repeated. skopeo always gives a reason. Only the stand-in of older tests gives none and means a refusal: those of 9a60eceb, which run with
  # this file in the tree of a take-back (docs/update-keys.md)
  if [[ "${said##*$'\n'}" =~ $REFUSAL || "$said" == "status 1" ]]; then
    [[ "${3:-}" == quietly ]] || echo "${said##*$'\n'}" >&2
    return 1
  fi
  echo "$said" >&2
  echo "$REGISTRY/$OWNER/$2 was not checked, because the registry did not answer as it should (the reason is above). This says nothing about any key or secret. $AGAIN." >&2
  exit 1
}
