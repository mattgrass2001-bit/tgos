#!/usr/bin/env bash
# The helper `ujust tgos-updates` of an image against the real bootc, ostree and rpm-ostree daemon of that image (VIRTUAL: containers of the image).
# Reading the helper found less than running it: this test goes through the guide's ways with the real programs (lab/helper-harness.sh) and judges what the
# boot menu would hold afterwards (fourth review of 0.1.6, REV4-R5; the fifth review added the scenarios after "dev").
#
#   lab/image-helper-test.sh IMAGE [--tree] [--only SCENARIO] [--out FILE]
#
#   --tree           take the helper, tgos-failed-updates and the update data from this working tree instead of the image (to try a change before the image is built)
#   --only SCENARIO  one scenario
#   --out FILE       evidence file (default: evidence/M4/VERSION/helper.txt; with --tree or --only $LAB_ROOT/build/helper-try.txt, so that a try never replaces
#                    the evidence of a release)
#
# One container per scenario, never two at once, 300 MB and 15 minutes each, no network. RESULT: PASS only if every scenario ran to its end, no judged fact failed,
# and each scenario judged at least its number of facts in MIN (a scenario that skips its checks must not pass). With --tree or --only the RESULT line says that it
# is not a release result.
source "$(dirname "${BASH_SOURCE[0]}")/lib.sh"
need podman
SCENARIOS=(story answers newest third pinned images local dev story2 words nvidia devask devplain followmenu devhold dev2 devback place2 sameimage twice kargs kargsheld cancelled nodaemon rootpolicy pending local2 back)
# The facts that each scenario judges when it runs to its end. One number per scenario (fifth review, HARN-9): with one total for all, a scenario that lost facts
# passed as long as another one had gained as many.
declare -A MIN=(
  [story]=18 [answers]=21 [newest]=6 [third]=6 [pinned]=4 [images]=12 [local]=9 [dev]=18
  [story2]=10 [words]=6 [nvidia]=20 [devask]=8 [devplain]=8 [followmenu]=11 [devhold]=4 [dev2]=8 [devback]=7 [place2]=4 [sameimage]=7 [twice]=4
  [kargs]=13 [kargsheld]=5 [cancelled]=9 [nodaemon]=4 [rootpolicy]=3 [pending]=5 [local2]=7 [back]=4
)
IMAGE=""; TREE=0; ONLY=""; OUT=""
while [[ $# -gt 0 ]]; do
  case "$1" in
    --tree) TREE=1; shift ;;
    --only) ONLY="${2:?}"; shift 2 ;;
    --out) OUT="${2:?}"; shift 2 ;;
    -h|--help) sed -n '2,15p' "$0"; exit 0 ;;
    -*) die "unknown option $1" ;;
    *) IMAGE="$1"; shift ;;
  esac
done
[[ -n "$IMAGE" ]] || die "usage: image-helper-test.sh IMAGE [--tree] [--only SCENARIO] [--out FILE]"
podman image exists "$IMAGE" || die "no image $IMAGE"
for s in "${SCENARIOS[@]}"; do [[ -n "${MIN[$s]:-}" ]] || die "scenario $s has no number of facts in MIN"; done
VER=$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO/src/tgos/__init__.py")
# A try is not a release result: without --out it must not replace the evidence of the release (fifth review, HARN-7)
if [[ -z "$OUT" ]]; then
  if (( TREE )) || [[ -n "$ONLY" ]]; then OUT="$LAB_ROOT/build/helper-try.txt"; else OUT="$REPO/evidence/M4/$VER/helper.txt"; fi
fi
[[ -z "$ONLY" ]] || SCENARIOS=("$ONLY")
mounts=()
if (( TREE )); then
  # mounted at /x, and the harness copies them into place: the normal user who runs the recipe cannot read a file mounted from /mnt/c (fifth review, HARN-3)
  mounts=(-v "$REPO/image/files/usr/share/ublue-os/just/60-custom.just:/x/60-custom.just:ro" -v "$REPO/data/update-source.json:/x/update-source.json:ro"
          -v "$REPO/image/files/usr/libexec/tgos/tgos-failed-updates:/x/tgos-failed-updates:ro")
fi
mkdir -p "$(dirname "$OUT")"
declare -A OK BAD END
{
  echo "# The helper ujust tgos-updates of $IMAGE (id $(podman image inspect "$IMAGE" --format '{{.Id}}' | cut -c1-12))$( (( TREE )) && echo ", with the helper of the working tree") against the real bootc, ostree and rpm-ostree daemon"
  echo "# $(date -Is), lab/image-helper-test.sh; VIRTUAL: one container of the image per scenario, test images with a fake kernel"
  for s in "${SCENARIOS[@]}"; do
    echo; echo "=================== scenario $s"
    # podman's --timeout ends the container: a plain timeout only stops podman's client, and the scenario runs on, because bash, the first process in the container,
    # does nothing on TERM (fifth review, HARN-6). The outer timeout is for a podman that hangs itself.
    timeout -k 30 960 nice -n 10 podman run --rm -i --timeout 900 --network=none --memory=300m --cap-add=SYS_ADMIN --tmpfs /sysroot --tmpfs /boot --tmpfs /var/tmp \
      "${mounts[@]}" "$IMAGE" bash -s "$s" <"$REPO/lab/helper-harness.sh" >"$OUT.part" 2>&1 || echo "+++ FAILED: scenario $s ended with status $?" >>"$OUT.part"
    cat "$OUT.part"
    OK[$s]=$(grep -c '^+++ ok' "$OUT.part" || true); BAD[$s]=$(grep -c '^+++ FAILED' "$OUT.part" || true); END[$s]=$(grep -cx "##### end of $s" "$OUT.part" || true)
  done
  rm -f "$OUT.part"
} >"$OUT.new" 2>&1
ok=0; failed=0; ended=0; counts=""; short=""
for s in "${SCENARIOS[@]}"; do
  min=${MIN[$s]:-1}
  ok=$(( ok + OK[$s] )); failed=$(( failed + BAD[$s] )); ended=$(( ended + END[$s] )); counts+=" $s ${OK[$s]}/$min"
  (( BAD[$s] == 0 && END[$s] == 1 && OK[$s] >= min )) || short+=" $s"
done
grep '^+++ FAILED' "$OUT.new" | cut -c1-300 || true
echo "facts per scenario (judged/at least):$counts" >>"$OUT.new"
label=RESULT
if (( TREE )) || [[ -n "$ONLY" ]]; then
  # "|| true": under set -e an assignment takes the status of its last command substitution, and a false test there stopped the run (independent check of d1f3d5d)
  label="RESULT ($( [[ -n "$ONLY" ]] && echo "one scenario, " || true )$( (( TREE )) && echo "the helper of the working tree, " || true )not a release result)"
fi
if [[ -z "$short" ]]; then
  echo "$label: PASS ($ok facts in $ended scenarios, each with at least its number)" | tee -a "$OUT.new"; rc=0
else
  echo "$label: FAIL ($failed facts failed, $ok passed, $ended of ${#SCENARIOS[@]} scenarios ran to the end; not passed:$short)" | tee -a "$OUT.new"; rc=1
fi
mv "$OUT.new" "$OUT"
echo "evidence: $OUT"
exit "$rc"
