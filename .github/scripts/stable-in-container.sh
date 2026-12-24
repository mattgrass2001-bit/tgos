#!/usr/bin/env bash
# Runs in the tool container of stable.sh. Environment: registry.sh's, and VERSION, D_tgos, D_nvidia, KEYS (JSON: version -> its public keys), BACK_FROM (empty, or the version that
# "stable" gives now and that is to be taken back) and ATTEMPT (more than 1: GitHub repeats a run from before).
source /registry.sh
keys() { python3 -I -c 'import json, os, sys; print(json.dumps(json.loads(os.environ["KEYS"]).get(sys.argv[1], [])))' "$1"; }
older_keys() { python3 -I -c 'import json, os
n = lambda v: tuple(map(int, v.split(".")))
groups = {}                                          # keys: the newest version up to VERSION that trusts them
for v, k in json.loads(os.environ["KEYS"]).items():
    if n(v) < n(os.environ["VERSION"]): groups[json.dumps(k)] = max(v, groups.get(json.dumps(k), v), key=n)
print(*sorted(groups.values(), key=n), sep="\n")'; }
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
gives() {  # gives NAME: the version that "stable" gives now, or nothing as long as there is no "stable". Every other answer stops the run: the checks below would be left out (RL-33)
  local try
  for try in 1 2 3; do
    if skopeo inspect --authfile "$AUTH" --no-tags --format '{{index .Labels "io.tgos.version"}}' "docker://$REGISTRY/$OWNER/$1:stable" >/keys/now 2>/keys/err; then
      grep -xE '[0-9]+\.[0-9]+\.[0-9]+' /keys/now || { echo "$1:stable does not say which version it is. Nothing was moved." >&2; return 1; }
      return 0
    fi
    ! grep -q "manifest unknown" /keys/err || return 0
    (( try == 3 )) || sleep $((try * 10))
  done
  echo "The registry does not say what $1:stable gives now: $(tail -n 1 /keys/err | cut -c1-300)" >&2
  echo "Nothing was moved. Start a new run later." >&2; return 1
}
check() {  # check NAME DIGEST NOW: can a PC load this version from the registry, without a login, and does it accept the signature?
  local ref="$REGISTRY/$OWNER/$1" got now="$3"
  is_digest "$2" || return 1
  got=$(skopeo inspect --no-creds --no-tags --format '{{.Digest}}' "docker://$ref:$VERSION") || {
    echo "PCs cannot read $ref: the package is still private, or the version was never published." >&2
    echo "On GitHub open the package, 'Package settings', 'Change visibility', 'Public'. Then run this again." >&2; return 1; }
  [[ "$got" == "$2" ]] || { echo "$ref:$VERSION is not the tested image ($got)" >&2; return 1; }
  accepts "$(keys "$VERSION")" "$1:$VERSION" || { echo "$ref:$VERSION has no valid signature" >&2; return 1; }
  if [[ -n "$now" ]]; then
    # An old run that is repeated, or one on an old commit, must not take the newest version away from the PCs (D-488)
    [[ "$(keys "$now")" != "[]" ]] || {
      echo "$ref:stable gives $now, and the list of tested versions of this commit does not know that version: the commit is older. Nothing was moved." >&2
      echo "Start a new run on the branch dev or on the tag v$now." >&2; return 1; }
    newest "$now" "$VERSION" || [[ "$BACK_FROM" == "$now" ]] || {
      echo "$ref:stable gives $now, and $VERSION is an earlier version. Nothing was moved." >&2
      echo "To take $now back, start a new run with $VERSION as the version and $now in the field 'back_from'." >&2; return 1; }
    if ! accepts "$(keys "$now")" "$1:$VERSION"; then
      if newest "$now" "$VERSION" || newest "$now" 0.1.10; then echo "PCs with $now would refuse $ref:$VERSION" >&2; return 1; fi
      echo "::warning::PCs with $now trust other keys and refuse $1:$VERSION. They keep $now, as they would anyway."       # a way back past a change of keys must stay open (D-360)
    fi
    older "$ref" "$now"
    newest "$now" "$VERSION" || newest "$now" 0.1.10 ||        # PCs with 0.1.10 or an earlier version do go back
      echo "::warning::$1:$VERSION has a lower number than $now. It stops $now from spreading, but a PC that already runs $now keeps it: an older version does not come by itself (D-304). To take those PCs back, publish the older content as a new version with a higher number (D-088)."
  fi
  while read -r v; do                                # whoever is cut off from updates by this, on purpose or not, is named once more before PCs follow it
    [[ -z "$v" ]] || accepts "$(keys "$v")" "$1:$VERSION" 2>/dev/null || echo "::warning::PCs with $v refuse $1:$VERSION: as long as it is stable, they get no update."
  done < <(older_keys)
  echo "$ref: ${now:-nothing} -> $VERSION is possible"
}
now_tgos=$(gives tgos) || exit 1
now_nvidia=$(gives tgos-nvidia) || exit 1
# A repeated run may only finish what its first try began: one edition gives VERSION already and the other does not.
if (( ATTEMPT > 1 )) && [[ "$now_tgos" != "$VERSION" && "$now_nvidia" != "$VERSION" ]]; then
  echo "This is a run from before, started again. Since then \"stable\" can have moved: it gives ${now_tgos:-nothing} (desktop) and ${now_nvidia:-nothing} (NVIDIA). Nothing was moved." >&2
  echo "Start a new run with \"Run workflow\" instead, if $VERSION is the version that all PCs are to get now." >&2; exit 1
fi
check tgos "$D_tgos" "$now_tgos" || exit 1
check tgos-nvidia "$D_nvidia" "$now_nvidia" || exit 1
move() {  # move NAME
  skopeo copy --authfile "$AUTH" --preserve-digests --retry-times 3 --quiet "docker://$REGISTRY/$OWNER/$1:$VERSION" "docker://$REGISTRY/$OWNER/$1:stable"
}
again="Start a new run with the same fields: it moves both editions."
move tgos || { echo "::error::The registry failed before anything was moved. $again" >&2; exit 1; }          # only now, when both are good
echo "$REGISTRY/$OWNER/tgos:stable is now $VERSION"
move tgos-nvidia || { echo "::error::The registry failed halfway: PCs with the desktop edition get $VERSION, and PCs with the NVIDIA edition still get ${now_nvidia:-nothing}. $again" >&2; exit 1; }
echo "$REGISTRY/$OWNER/tgos-nvidia:stable is now $VERSION"
