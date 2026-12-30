#!/usr/bin/env bash
# Runs in the tool container of sign.sh. Environment: registry.sh's, and RUN, VER, D_tgos, D_nvidia, PCS (JSON, newest first: [[versions that trust the same keys], keys]), and
# signatures in /signatures.json (made by hand, D-360), or SIGNING_KEY, or both: then the key signs along for the PCs that know no other (D-363).
umask 077
HAND=0; [[ ! -s /signatures.json ]] || HAND=1
KEY=0; [[ -z "${SIGNING_KEY:-}" ]] || KEY=1
(( HAND || KEY )) || { echo "no signatures and no key" >&2; exit 1; }
if (( KEY )); then
  head -n 1 <<<"$SIGNING_KEY" | tr -d '\r\n' >/keys/pass
  tail -n +2 <<<"$SIGNING_KEY" | tr -d '\r' >/keys/private
fi
unset SIGNING_KEY
source /registry.sh
echo "a passphrase for a key that signs nothing" >/keys/other-pass
skopeo generate-sigstore-key --output-prefix /keys/other --passphrase-file /keys/other-pass >/dev/null
OTHER="[\"$(base64 -w0 /keys/other.pub)\"]"
pcs() { python3 -I -c 'import json, os
signed = open("/signatures.json").read()
left = set(json.loads(signed).get("leaves_behind", []) if signed else []) - {os.environ["VER"]}     # versions whose PCs get no update anymore, on purpose (docs/update-keys.md); never this one
for versions, keys in json.loads(os.environ["PCS"]): print(" ".join(versions), json.dumps(keys), "left" if set(versions) <= left else "", sep="\t")'; }
by_hand() {  # by_hand NAME DIGEST: the signatures of /signatures.json next to the image
  local ref="$REGISTRY/$OWNER/$1" list="${2/:/-}.sig" dir="/keys/list-$1" new="" said
  if said=$(skopeo inspect --authfile "$AUTH" --retry-times 3 --raw "docker://$ref:$list" 2>&1 >/dev/null); then
    skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet "docker://$ref:$list" "dir:$dir" || return 1
  elif [[ "$said" == *"manifest unknown"* || "${said:-status $?}" == "status 1" ]]; then     # there is no list yet (without a reason: only the stand-in of older tests, as in registry.sh)
    new=EMPTY
  else
    echo "$said" >&2
    echo "$ref: the registry did not say whether $2 has signatures already (the reason is above), and a new list would take them away. Nothing was published under the number $VER. Start this job again (\"Re-run failed jobs\")." >&2
    return 1
  fi
  python3 -I /attach.py /signatures.json "$1" "$2" "$dir" $new || return 1
  skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet "dir:$dir" "docker://$ref:$list" || return 1
}
judge() {  # judge NAME TAG: does a PC of every version take what is there, and does a key that did not sign count for nothing?
  local ref="$REGISTRY/$OWNER/$1" versions keys left
  while IFS=$'\t' read -r versions keys left; do
    accepts "$keys" "$1:$2" || { [[ -n "$left" ]] && echo "::warning::$1:$VER is refused by every PC that runs ${versions// /, }, as its signatures file says on purpose." && continue
       echo "$ref:$VER is refused by every PC that runs ${versions// /, }: none of the keys that such a PC trusts has signed it. Those PCs would never get an update again" >&2; return 1; }
    echo "$ref:$VER is accepted by a PC with ${versions// /, }"
  done < <(pcs)
  if accepts "$OTHER" "$1:$2" quietly; then echo "$ref:$VER is also accepted with a key that did not sign it: the check does not work" >&2; return 1; fi
  echo "$ref:$VER is refused with another key"
}
WITH_KEY=(--sign-by-sigstore-private-key /keys/private --sign-passphrase-file /keys/pass)
ready() {  # ready NAME DIGEST: the upload is the tested image. What is signed by hand gets all its signatures now, under the name of the upload, and is judged there
  local ref="$REGISTRY/$OWNER/$1"
  is_digest "$2" || return 1
  [[ "$(skopeo inspect --authfile "$AUTH" --no-tags --format '{{.Digest}}' "docker://$ref:build-$RUN")" == "$2" ]] || { echo "$ref: the uploaded image is not the tested one" >&2; return 1; }
  (( HAND )) || return 0
  by_hand "$1" "$2" || return 1
  if (( KEY )); then skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet "${WITH_KEY[@]}" --sign-identity "$ref:$VER" "docker://$ref@$2" "docker://$ref:build-$RUN" ||
    { echo "$ref: nothing was signed with the secret TGOS_SIGNING_KEY (the reason is above). The stick and its signatures are not the reason. Nothing was published under the number $VER." \
           "Do not replace that secret: docs/update-keys.md, \"When something goes wrong\"." >&2; return 1; }; fi
  judge "$1" "build-$RUN" || { echo "Nothing was published under the number $VER." >&2; return 1; }
}
publish() {  # publish NAME DIGEST
  local ref="$REGISTRY/$OWNER/$1" how=("${WITH_KEY[@]}") by="with the key in the secret"
  if (( HAND )); then how=(--remove-signatures); (( KEY )) && by="by hand and $by" || by="by hand"; fi     # all signatures are there already: this copy only gives the number (see dev-in-container.sh)
  skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet "${how[@]}" "docker://$ref@$2" "docker://$ref:$VER" || return 1
  echo "$ref:$VER is $2, signed $by"
  (( HAND )) || judge "$1" "$VER"
}
[[ "$(pcs | head -1)" == *"$VER"* ]] || { echo "the list of the versions before has no $VER" >&2; exit 1; }
if (( HAND )); then                                     # the number gets public only when both images are good for every PC
  ready tgos "$D_tgos" && ready tgos-nvidia "$D_nvidia" && publish tgos "$D_tgos" && publish tgos-nvidia "$D_nvidia" || exit 1
else                                                    # a version with the keys of 0.1.10, signed by the secret alone
  ready tgos "$D_tgos" && publish tgos "$D_tgos" && ready tgos-nvidia "$D_nvidia" && publish tgos-nvidia "$D_nvidia" || exit 1
fi
