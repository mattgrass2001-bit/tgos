#!/usr/bin/env bash
# Runs in the tool container of stable.sh. Environment: registry.sh's, and VERSION, D_tgos, D_nvidia, KEYS (JSON: version -> its public keys), LEFT (JSON: the versions that the file with
# the signatures of VERSION leaves behind on purpose; without it none).
source /registry.sh
keys() { python3 -I -c 'import json, os, sys; print(json.dumps(json.loads(os.environ["KEYS"]).get(sys.argv[1], [])))' "$1"; }
older_keys() { python3 -I -c 'import json, os
n = lambda v: tuple(map(int, v.split(".")))
groups, left = {}, set(json.loads(os.environ.get("LEFT") or "[]"))
for v, k in json.loads(os.environ["KEYS"]).items():
    if n(v) < n(os.environ["VERSION"]): groups.setdefault(json.dumps(k), []).append(v)
for g in sorted((sorted(g, key=n) for g in groups.values()), key=lambda g: n(g[-1])): print(g[-1], "left" if set(g) <= left else "", sep="\t")'; }     # of each group with the same keys the newest version before VERSION
left() { python3 -I -c 'import json, os, sys; sys.exit(sys.argv[1] not in json.loads(os.environ.get("LEFT") or "[]"))' "$1"; }
DATE='{{.Created.Unix}} {{.Created.UTC.Format "2006-01-02T15:04:05Z"}}'
newest() { [[ "$(printf '%s\n' "$1" "$2" | sort -V | tail -1)" == "$2" ]]; }          # newest A B: B is A or a later number
older() {  # older REF NOW: only a warning. rpm-ostree, which updates a PC with local changes such as added packages, refuses an image dated before the one the PC runs (KI-09)
  local new="" old=""
  new=$(skopeo inspect --no-creds --no-tags --format "$DATE" "docker://$1:$VERSION") && old=$(skopeo inspect --authfile "$AUTH" --no-tags --format "$DATE" "docker://$1:stable") || true
  if ! [[ "$new" =~ ^[0-9]+\ [0-9TZ:-]+$ && "$old" =~ ^[0-9]+\ [0-9TZ:-]+$ ]]; then
    echo "::warning::The image dates of $1:$VERSION and $1:stable could not be read, so it is not known whether PCs with added packages take $VERSION (KI-09)."; return 0
  fi
  echo "$1: image date of $VERSION ${new#* }, of $2 ${old#* }"
  (( ${new%% *} >= ${old%% *} )) || echo "::warning::$1:$VERSION is dated ${new#* }, before $2 (${old#* }). PCs with added packages (local rpm-ostree changes) refuse an older image and stay on $2 (KI-09). To take them back too, build the version with IMAGE_DATE_FLOOR in lab/bases.sh (D-088)."
}
check() {  # check NAME DIGEST: can a PC load this version from the registry, without a login, and does it accept the signature?
  local ref="$REGISTRY/$OWNER/$1" got now
  is_digest "$2" || return 1
  got=$(skopeo inspect --no-creds --no-tags --format '{{.Digest}}' "docker://$ref:$VERSION") || {
    echo "PCs cannot read $ref: the package is still private, or the version was never published." >&2
    echo "On GitHub open the package, 'Package settings', 'Change visibility', 'Public'. Then run this again." >&2; return 1; }
  [[ "$got" == "$2" ]] || { echo "$ref:$VERSION is not the tested image ($got)" >&2; return 1; }
  accepts "$(keys "$VERSION")" "$1:$VERSION" || { echo "$ref:$VERSION has no valid signature" >&2; return 1; }
  now=$(skopeo inspect --authfile "$AUTH" --no-tags --format '{{index .Labels "io.tgos.version"}}' "docker://$ref:stable" 2>/dev/null) || now=""
  if [[ -n "$now" ]]; then
    if ! accepts "$(keys "$now")" "$1:$VERSION"; then
      if left "$now"; then
        echo "::warning::PCs with $now refuse $1:$VERSION, as its signatures file says on purpose. They get no update anymore, and their owners need the way by hand (docs/update-keys.md)."
      elif newest "$now" "$VERSION" || newest "$now" 0.1.10; then
        echo "PCs with $now would refuse $ref:$VERSION" >&2; return 1
      else
        echo "::warning::PCs with $now trust other keys and refuse $1:$VERSION. They keep $now, as they would anyway."       # a way back past a change of keys must stay open (D-360)
      fi
    fi
    older "$ref" "$now"
    newest "$now" "$VERSION" || newest "$now" 0.1.10 ||        # PCs with 0.1.10 or an earlier version do go back
      echo "::warning::$1:$VERSION has a lower number than $now. It stops $now from spreading, but a PC that already runs $now keeps it: an older version does not come by itself (D-304). To take those PCs back, publish the older content as a new version with a higher number (D-088)."
  fi
  while IFS=$'\t' read -r v named; do                 # whoever is cut off from updates by this. On purpose, or on the way back from a bad version, it is a warning
    [[ -n "$v" ]] && ! accepts "$(keys "$v")" "$1:$VERSION" || continue
    [[ -n "$named" ]] || { [[ -n "$now" ]] && ! newest "$now" "$VERSION"; } ||
      { echo "PCs with $v would refuse $ref:$VERSION, and its signatures file does not say that this is on purpose (sign --leave-behind)" >&2; return 1; }
    echo "::warning::PCs with $v refuse $1:$VERSION: as long as it is stable, they get no update."
  done < <(older_keys)
  echo "$ref: ${now:-nothing} -> $VERSION is possible"
}
check tgos "$D_tgos" || exit 1
check tgos-nvidia "$D_nvidia" || exit 1
for n in tgos tgos-nvidia; do                       # only now, when both are good. --remove-signatures: this copy only gives the name (see dev-in-container.sh)
  skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --remove-signatures --quiet "docker://$REGISTRY/$OWNER/$n:$VERSION" "docker://$REGISTRY/$OWNER/$n:stable"
  echo "$REGISTRY/$OWNER/$n:stable is now $VERSION"
done
