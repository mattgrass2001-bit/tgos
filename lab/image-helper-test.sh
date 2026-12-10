#!/usr/bin/env bash
# The helper `ujust tgos-updates` of an image against the real bootc, ostree and rpm-ostree daemon of that image (VIRTUAL: containers of the image).
# Reading the helper found less than running it: this test goes through the guide's ways with the real programs (lab/helper-harness.sh) and judges what the
# boot menu would hold afterwards (fourth review of 0.1.6, REV4-R5).
#
#   lab/image-helper-test.sh IMAGE [--tree] [--only SCENARIO] [--out FILE]
#
#   --tree           take the helper and the update data from this working tree instead of the image (to try a change before the image is built)
#   --only SCENARIO  one scenario; the result is then not a release result
#   --out FILE       evidence file (default: evidence/M4/VERSION/helper.txt)
#
# One container per scenario, never two at once, 300 MB each, no network. RESULT: PASS only if every scenario ran to its end, no judged fact failed, and at
# least MIN facts were judged (a scenario that skips its checks must not pass).
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman
SCENARIOS=(story answers newest third pinned images local dev)
MIN=85
IMAGE=""; TREE=0; ONLY=""; OUT=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --tree) TREE=1; shift ;;
    --only) ONLY="${2:?}"; shift 2 ;;
    --out) OUT="${2:?}"; shift 2 ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    -*) die "unknown option $1" ;;
    *) IMAGE="$1"; shift ;;
  esac
done
[[ -n "$IMAGE" ]] || die "usage: image-helper-test.sh IMAGE [--tree] [--only SCENARIO] [--out FILE]"
podman image exists "$IMAGE" || die "no image $IMAGE"
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
OUT="${OUT:-$REPO/evidence/M4/$VER/helper.txt}"
[[ -z "$ONLY" ]] || SCENARIOS=("$ONLY")
mounts=()
if (( TREE )); then
  mounts=(-v "$REPO/image/files/usr/share/ublue-os/just/60-custom.just:/usr/share/ublue-os/just/60-custom.just:ro" -v "$REPO/data/update-source.json:/usr/lib/tgos/data/update-source.json:ro")
fi
mkdir -p "$(dirname "$OUT")"
{
  echo "# The helper ujust tgos-updates of $IMAGE (id $(podman image inspect "$IMAGE" --format '{{.Id}}' | cut -c1-12))$( (( TREE )) && echo ", with the helper of the working tree") against the real bootc, ostree and rpm-ostree daemon"
  echo "# $(date -Is), lab/image-helper-test.sh; VIRTUAL: one container of the image per scenario, test images with a fake kernel"
  for s in "${SCENARIOS[@]}"; do
    echo; echo "=================== scenario $s"
    timeout 900 nice -n 10 podman run --rm -i --network=none --memory=300m --cap-add=SYS_ADMIN --tmpfs /sysroot --tmpfs /boot --tmpfs /var/tmp "${mounts[@]}" \
      "$IMAGE" bash -s "$s" <"$REPO/lab/helper-harness.sh" 2>&1 || echo "+++ FAILED: scenario $s ended with status $?"
  done
} >"$OUT.new" 2>&1
ok=$(grep -c '^+++ ok' "$OUT.new" || true); failed=$(grep -c '^+++ FAILED' "$OUT.new" || true); ended=0
for s in "${SCENARIOS[@]}"; do grep -q "^##### end of $s\$" "$OUT.new" && ended=$((ended + 1)); done
grep '^+++ FAILED' "$OUT.new" | cut -c1-300 || true
if [[ -n "$ONLY" ]]; then
  echo "one scenario only: $ok facts passed, $failed failed, ran to the end: $ended (not a release result)" | tee -a "$OUT.new"; rc=$(( failed > 0 || ended == 0 ))
elif (( failed == 0 && ended == ${#SCENARIOS[@]} && ok >= MIN )); then
  echo "RESULT: PASS ($ok facts in $ended scenarios)" | tee -a "$OUT.new"; rc=0
else
  echo "RESULT: FAIL ($failed facts failed, $ok passed (at least $MIN expected), $ended of ${#SCENARIOS[@]} scenarios ran to the end)" | tee -a "$OUT.new"; rc=1
fi
mv "$OUT.new" "$OUT"
exit "$rc"
