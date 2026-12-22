#!/usr/bin/env bash
# A take-back image for the lab (KI-09, D-088): the code of an older release tag, built on that tag's own Bazzite base, but dated FLOOR by the date floor of today's
# lab/image-build.sh. It is pushed, signed with the lab update key, as the lab registry's tgos:VERSION-floor, for the take-back step of lab/layered-update-test.sh.
# Written in a cloud container without the lab; it ran once in the lab on 2026-12-15, unchanged (E-200, VIRTUAL, for v0.1.7).
#
#   lab/takeback-image.sh OLD-TAG FLOOR        e.g. lab/takeback-image.sh v0.1.7 2026-12-07T04:44:02Z (0.1.8's later image date, build-and-test.md "Publishing a version")
#
# Only the date differs from OLD-TAG's own build: the tag's lab/image-build.sh gets the floor block of today's lab/image-build.sh, copied word for word after its
# SOURCE_DATE_EPOCH line, with IMAGE_DATE_FLOOR=FLOOR; nothing else of the tag is changed. (Tags before the floor have no lab/bases.sh setting for it.) The build runs in a
# git worktree of OLD-TAG, which is removed afterwards. Evidence: evidence/M5/takeback/OLD-TAG/.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need git podman skopeo python3
OLD="${1:?OLD-TAG, like v0.1.7}"; FLOOR="${2:?FLOOR, like 2026-12-07T04:44:02Z}"; VER="${OLD#v}"
[[ "$OLD" =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || die "OLD-TAG must be a release tag like v0.1.7: '$OLD'"
[[ "$FLOOR" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z$ ]] || die "FLOOR must be a date like 2026-12-07T04:44:02Z: '$FLOOR'"
REG=registry.tgos.lab:5000; KEYS="$LAB_KEYS/image-signing"; TAG=localhost/tgos:takeback-$VER
EV="$REPO/evidence/M5/takeback/$OLD"; mkdir -p "$EV"
BLOCK=$(sed -n '/^# The image.s date is its base.s creation time, unless/,/^fi$/p' "$REPO/lab/image-build.sh")
[[ $(grep -c '^fi$' <<<"$BLOCK") == 1 && "$BLOCK" == *'SDE=$FLOOR'* ]] || die "the floor block of lab/image-build.sh was not found"
WT=$(mktemp -d "$LAB_ROOT/tmp/takeback.XXXXXX" 2>/dev/null || mktemp -d); rmdir "$WT"
cleanup() { git -C "$REPO" worktree remove --force "$WT" 2>/dev/null || true; }
trap cleanup EXIT
{
echo "=== $(date -u +%FT%TZ) take-back image: $OLD on its own base, dated $FLOOR"
git -C "$REPO" worktree add --detach "$WT" "$OLD" 2>&1 | tail -1
echo "worktree at $(git -C "$WT" rev-parse HEAD) ($OLD)"
python3 -I - "$WT/lab/image-build.sh" "$FLOOR" "$BLOCK" <<'PY'
import sys
path, floor, block = sys.argv[1:]
text = open(path).read()
anchor = 'SDE=$(date -u -d "$CREATED" +%s)\n'
assert text.count(anchor) == 1, "the SOURCE_DATE_EPOCH line of the tag's lab/image-build.sh was not found once"
open(path, "w").write(text.replace(anchor, anchor + f'IMAGE_DATE_FLOOR="{floor}"   # lab/takeback-image.sh\n' + block + "\n"))
PY
echo "--- the only change to $OLD (git diff in the worktree):"
git -C "$WT" diff --stat; git -C "$WT" diff
echo "--- build"
(cd "$WT" && LAB_ROOT="$LAB_ROOT" bash lab/image-build.sh --tag "$TAG" --evidence "$EV/build") 2>&1 | tail -25
created=$(podman image inspect "$TAG" --format '{{.Created.UTC.Format "2006-01-02T15:04:05Z"}}')
version=$(podman image inspect "$TAG" --format '{{ index .Labels "io.tgos.version" }}')
echo "image: $TAG  created $created  io.tgos.version $version  id $(podman image inspect "$TAG" --format '{{.Id}}')"
[[ "$created" == "$FLOOR" ]] || die "the image is dated $created, not $FLOOR"
[[ "$version" == "$VER" ]] || die "the image says version $version, not $VER"
echo "--- pushed, signed with the lab update key, as $REG/tgos:$VER-floor"
skopeo copy --quiet --dest-tls-verify=false --dest-compress-format zstd --dest-compress-level 3 \
  --sign-by-sigstore-private-key "$KEYS/tgos-lab-updates.private" --sign-passphrase-file "$KEYS/tgos-lab-updates.pass" "containers-storage:$TAG" "docker://$REG/tgos:$VER-floor"
skopeo inspect --tls-verify=false --format '{{.Digest}} {{.Created.UTC.Format "2006-01-02T15:04:05Z"}}' "docker://$REG/tgos:$VER-floor"
} 2>&1 | tee "$EV/takeback-image.txt"
exit "${PIPESTATUS[0]}"
